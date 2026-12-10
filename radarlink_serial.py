#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""
RadarLink serial module - reads NMEA 0183 / IEC 61162 data from the radar
(tracked targets TTM/TLL, own ship OSD, AIS !VDM, position, heading ...)
through a USB-serial adapter and shares it:

  * NMEA over TCP (default port 10110) - raw sentences, one per line, for
    OpenCPN, ECDIS viewers, or any NMEA-over-TCP client (read-only)
  * HTTP (via radarlink_server):  /api/targets  /api/nmea  /nmea/raw

The serial line is only read, never written to, so it cannot affect the radar.
The port name may also be a pyserial URL (e.g. socket://host:port, loop://)
which is handy for testing without hardware.
"""
import collections, socket, socketserver, sys, threading, time

try:
    import serial
    import serial.tools.list_ports
    HAVE_SERIAL = True
except ImportError:          # pyserial not installed: serial features disabled
    serial = None
    HAVE_SERIAL = False

BAUD_RATES = [4800, 9600, 19200, 38400, 57600, 115200]
TARGET_TIMEOUT = 120          # seconds without an update before a target is dropped


def list_ports():
    """[(device, description), ...] of serial ports on this computer."""
    if not HAVE_SERIAL:
        return []
    return [(p.device, p.description or p.device) for p in serial.tools.list_ports.comports()]


def checksum_ok(line):
    """True if the sentence has a valid *hh checksum, None if it has none."""
    if "*" not in line:
        return None
    body, _, cs = line[1:].rpartition("*")
    calc = 0
    for ch in body:
        calc ^= ord(ch)
    try:
        return calc == int(cs[:2], 16)
    except ValueError:
        return False


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _latlon(v, hemi):
    """NMEA ddmm.mmmm + hemisphere -> signed decimal degrees."""
    try:
        dot = v.index(".")
        deg = int(v[:dot - 2]); mins = float(v[dot - 2:])
        val = deg + mins / 60.0
        return -val if hemi in ("S", "W") else val
    except (ValueError, AttributeError):
        return None


class NmeaState:
    """Keeps recent sentences and the parsed picture (targets, own ship)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.cond = threading.Condition(self.lock)
        self.recent = collections.deque(maxlen=300)    # (seq, time, line)
        self.latest = {}                               # sentence type -> line
        self.targets = {}                              # number -> dict
        self.own = {}
        self.radar = {}                                # from RSD: range_nm, rotation
        self.seq = 0
        self.total = 0
        self.bad = 0
        self.last_time = 0.0
        self._rate_t, self._rate_n, self.rate = time.time(), 0, 0.0

    def add(self, line):
        now = time.time()
        ok = checksum_ok(line)
        with self.cond:
            self.total += 1
            if ok is False:
                self.bad += 1
            self.seq += 1
            self.recent.append((self.seq, now, line))
            self.last_time = now
            body = line.split("*")[0]
            f = body.split(",")
            stype = f[0][3:] if len(f[0]) >= 6 else f[0][1:]     # $RATTM -> TTM
            self.latest[f[0][1:]] = line
            if ok is not False:
                try:
                    self._parse(stype, f, now)
                except (IndexError, ValueError):
                    pass
            self._rate_n += 1
            if now - self._rate_t >= 2:
                self.rate = self._rate_n / (now - self._rate_t)
                self._rate_t, self._rate_n = now, 0
            self.cond.notify_all()

    def _parse(self, stype, f, now):
        if stype == "TTM" and len(f) >= 13:
            num = f[1].lstrip("0") or "0"
            if f[12] == "L":                          # lost target
                self.targets.pop(num, None); return
            t = self.targets.setdefault(num, {"num": num})
            t.update({
                "dist": _f(f[2]), "brg": _f(f[3]), "brg_ref": f[4] or "",
                "spd": _f(f[5]), "crs": _f(f[6]), "crs_ref": f[7] or "",
                "cpa": _f(f[8]), "tcpa": _f(f[9]), "units": f[10] or "N",
                "name": f[11], "status": {"T": "tracking", "Q": "acquiring"}.get(f[12], f[12]),
                "acq": {"A": "auto", "M": "manual", "R": "reported"}.get(f[15], "") if len(f) > 15 else "",
                "time": now})
        elif stype == "TLL" and len(f) >= 10:
            num = f[1].lstrip("0") or "0"
            if f[8] == "L":
                self.targets.pop(num, None); return
            t = self.targets.setdefault(num, {"num": num})
            t.update({"lat": _latlon(f[2], f[3]), "lon": _latlon(f[4], f[5]),
                      "name": f[6] or t.get("name", ""), "time": now})
        elif stype == "OSD" and len(f) >= 10:
            self.own.update({"hdg": _f(f[1]), "crs": _f(f[3]), "spd": _f(f[5]),
                             "spd_units": f[9], "time": now})
        elif stype == "RSD" and len(f) >= 14:
            rng = _f(f[11])
            if rng:
                rng *= {"K": 1 / 1.852, "S": 0.868976}.get(f[12], 1.0)
                self.radar.update({"range_nm": rng, "time": now})
            if f[13] in ("N", "H", "C"):
                self.radar.update({"rotation": f[13], "time": now})
        elif stype in ("HDT", "THS") and len(f) >= 2:
            self.own.update({"hdg": _f(f[1]), "time": now})
        elif stype == "RMC" and len(f) >= 9 and f[2] == "A":
            self.own.update({"lat": _latlon(f[3], f[4]), "lon": _latlon(f[5], f[6]),
                             "sog": _f(f[7]), "cog": _f(f[8]), "time": now})
        elif stype == "GGA" and len(f) >= 7 and f[6] not in ("", "0"):
            self.own.update({"lat": _latlon(f[2], f[3]), "lon": _latlon(f[4], f[5]), "time": now})

    def snapshot_targets(self):
        now = time.time()
        with self.lock:
            for k in [k for k, t in self.targets.items() if now - t.get("time", 0) > TARGET_TIMEOUT]:
                del self.targets[k]
            out = []
            for t in self.targets.values():
                d = dict(t); d["age_s"] = round(now - d.pop("time", now), 1); out.append(d)
            own = dict(self.own)
            if own:
                own["age_s"] = round(now - own.pop("time", now), 1)
        out.sort(key=lambda t: (t["dist"] is None, t.get("dist") or 0))
        return out, own

    def radar_info(self, max_age=30):
        """Latest RSD range/orientation, or {} if none recently."""
        with self.lock:
            r = dict(self.radar)
        if not r or time.time() - r.get("time", 0) > max_age:
            return {}
        r.pop("time", None)
        return r

    def lines_since(self, seq):
        with self.lock:
            return [(s, line) for s, _, line in self.recent if s > seq]

    def wait(self, seq, timeout=5.0):
        with self.cond:
            self.cond.wait_for(lambda: self.seq != seq, timeout=timeout)
            return self.seq


class _TcpHandler(socketserver.BaseRequestHandler):
    def handle(self):
        hub = self.server.hub
        hub.tcp_clients += 1
        self.request.settimeout(10)
        seq = hub.state.seq                      # only new sentences
        try:
            while not hub.stop_event.is_set():
                new_seq = hub.state.wait(seq, timeout=2)
                if new_seq == seq:
                    continue
                lines = hub.state.lines_since(seq)
                seq = new_seq
                if lines:
                    self.request.sendall("".join(l + "\r\n" for _, l in lines).encode("ascii", "replace"))
        except OSError:
            pass
        finally:
            hub.tcp_clients -= 1


class _TcpServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = not sys.platform.startswith("win")   # Windows would allow port sharing
    address_family = socket.AF_INET6

    def server_bind(self):
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except (AttributeError, OSError):
            pass
        super().server_bind()


class _TcpServer4(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = not sys.platform.startswith("win")   # Windows would allow port sharing


def _ipv6_works():
    try:
        socket.socket(socket.AF_INET6, socket.SOCK_STREAM).close()
        return True
    except OSError:
        return False


class SerialHub:
    """Serial reader thread + NMEA TCP share. restart() changes port/baud live."""

    def __init__(self, port, baud=38400, tcp_port=10110, enabled=True):
        self.port, self.baud, self.tcp_port, self.enabled = port, int(baud), int(tcp_port), enabled
        self.state = NmeaState()
        self.stop_event = threading.Event()
        self.connected = False
        self.error = "" if HAVE_SERIAL else "pyserial not installed (pip install pyserial)"
        self.tcp_clients = 0
        self._reader = None
        self._reader_stop = None
        self._tcp = None

    # ---- lifecycle
    def start(self):
        self._start_reader()
        return self

    def _ensure_tcp(self):
        """Open the NMEA TCP share the first time serial is enabled."""
        if self._tcp or not self.tcp_port or self.stop_event.is_set():
            return
        try:
            try:
                self._tcp = _TcpServer(("::", self.tcp_port), _TcpHandler)
            except OSError:
                if socket.has_ipv6 and _ipv6_works():
                    raise                                  # e.g. port already in use
                self._tcp = _TcpServer4(("0.0.0.0", self.tcp_port), _TcpHandler)
            self._tcp.hub = self
            threading.Thread(target=self._tcp.serve_forever, daemon=True).start()
            print(f"[+] NMEA TCP share on port {self.tcp_port}")
        except OSError as e:
            self.error = f"NMEA TCP port {self.tcp_port}: {e}"
            print(f"[!] {self.error}")

    def _start_reader(self):
        if not (self.enabled and self.port and HAVE_SERIAL):
            self.connected = False
            return
        self._ensure_tcp()
        self._reader_stop = threading.Event()
        self._reader = threading.Thread(target=self._read_loop,
                                        args=(self.port, self.baud, self._reader_stop), daemon=True)
        self._reader.start()

    def _stop_reader(self):
        if self._reader_stop:
            self._reader_stop.set()
        if self._reader:
            self._reader.join(timeout=3)
        self._reader = self._reader_stop = None
        self.connected = False

    def restart(self, port=None, baud=None, enabled=None):
        self._stop_reader()
        if port is not None:
            self.port = port
        if baud is not None:
            self.baud = int(baud)
        if enabled is not None:
            self.enabled = enabled
        if HAVE_SERIAL:
            self.error = ""
        self._start_reader()

    def stop(self):
        self.stop_event.set()
        self._stop_reader()
        if self._tcp:
            self._tcp.shutdown(); self._tcp.server_close(); self._tcp = None

    # ---- reader
    def _read_loop(self, port, baud, stop):
        buf = b""
        while not stop.is_set() and not self.stop_event.is_set():
            try:
                ser = serial.serial_for_url(port, baudrate=baud, timeout=0.5)
            except (serial.SerialException, ValueError, OSError) as e:
                self.connected = False
                self.error = f"Cannot open {port}: {e}"
                stop.wait(3)
                continue
            print(f"[+] Serial {port} opened at {baud} baud")
            self.connected, self.error = True, ""
            try:
                while not stop.is_set() and not self.stop_event.is_set():
                    chunk = ser.read(ser.in_waiting or 1)
                    if not chunk:
                        continue
                    buf += chunk
                    if len(buf) > 8192:                   # garbage / wrong baud rate
                        buf = buf[-1024:]
                    while b"\n" in buf:
                        raw, buf = buf.split(b"\n", 1)
                        line = raw.strip().decode("ascii", "replace")
                        if line[:1] in ("$", "!") and len(line) > 6:
                            self.state.add(line)
            except (serial.SerialException, OSError) as e:
                self.error = f"{port}: {e}"
                print(f"[!] Serial error: {e}, reconnecting...")
            finally:
                try:
                    ser.close()
                except Exception:
                    pass
                self.connected = False
            stop.wait(2)

    # ---- info
    def status(self):
        s = self.state
        return {
            "enabled": bool(self.enabled and self.port), "available": HAVE_SERIAL,
            "port": self.port, "baud": self.baud, "connected": self.connected,
            "error": self.error, "sentences": s.total, "bad_checksum": s.bad,
            "rate": round(s.rate, 1) if s.last_time and time.time() - s.last_time < 5 else 0.0,
            "age_s": round(time.time() - s.last_time, 1) if s.last_time else -1,
            "tcp_port": self.tcp_port, "tcp_clients": self.tcp_clients,
            "types": sorted(s.latest.keys()),
        }
