#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""
Remote control output: sends commands to the radar through a SEPARATE serial
port (the radar data input stays read-only).

Safeguards:
  * remote control works only while enabled locally on the radar PC (window),
    and switches itself off after an idle period
  * it requires the web login AND a separate control password
  * only commands defined on the radar PC can be sent (never free text remotely)
  * rate limited; every command is written to control_log.csv
The local test terminal (window only) can send raw text/hex for working out the
radar's command format.
"""
import collections, csv, datetime, hmac, os, threading, time

try:
    import serial
    HAVE_SERIAL = True
except ImportError:
    serial = None
    HAVE_SERIAL = False

PARITY = {"none": "N", "even": "E", "odd": "O", "mark": "M", "space": "S"}
LINE_ENDINGS = {"none": b"", "CR": b"\r", "LF": b"\n", "CRLF": b"\r\n"}
MIN_INTERVAL = 0.3        # seconds between remote commands
MAX_PER_MINUTE = 60


def encode(data, fmt, line_ending="none"):
    """Command text -> bytes. fmt 'hex' accepts '1B 41 0D' or '1b410d'."""
    if fmt == "hex":
        h = "".join(data.replace(",", " ").split())
        if len(h) % 2 or not h:
            raise ValueError("hex data needs an even number of hex digits")
        try:
            return bytes.fromhex(h)
        except ValueError:
            raise ValueError("invalid hex data")
    return data.encode("latin-1", "replace") + LINE_ENDINGS.get(line_ending, b"")


def validate_commands(value):
    if not isinstance(value, list) or len(value) > 200:
        raise ValueError("commands must be a list (max 200)")
    out = []
    for c in value:
        name = str(c.get("name", "")).strip()[:40]
        fmt = c.get("format", "ascii")
        data = str(c.get("data", ""))[:500]
        if not name or fmt not in ("ascii", "hex"):
            raise ValueError("each command needs a name and format ascii/hex")
        encode(data, fmt)                                   # raises on bad hex
        out.append({"name": name, "data": data, "format": fmt})
    if len({c["name"] for c in out}) != len(out):
        raise ValueError("command names must be unique")
    return out


class ControlPort:
    def __init__(self, log_path):
        self.log_path = log_path
        self.lock = threading.Lock()
        self.ser = None
        self.cfg = {}
        self.error = "" if HAVE_SERIAL else "pyserial not installed"
        self.rx = collections.deque(maxlen=200)          # (utc, text)
        self.log = collections.deque(maxlen=100)         # recent log rows
        self.remote_enabled = False
        self.last_remote = 0.0
        self.recent = collections.deque()                # times of remote commands
        self._rx_stop = None

    # ---- port
    def open(self, cfg):
        """cfg: control_port, control_baud, control_bytesize, control_parity,
        control_stopbits, control_flow, control_line_ending"""
        self.close()
        self.cfg = dict(cfg)
        if not cfg.get("control_port") or not HAVE_SERIAL:
            return False
        try:
            flow = cfg.get("control_flow", "none")
            s = serial.serial_for_url(
                cfg["control_port"], baudrate=int(cfg.get("control_baud", 9600)),
                bytesize=int(cfg.get("control_bytesize", 8)),
                parity=PARITY.get(cfg.get("control_parity", "none"), "N"),
                stopbits=float(cfg.get("control_stopbits", 1)),
                rtscts=flow == "rtscts", xonxoff=flow == "xonxoff", timeout=0.3, write_timeout=2)
        except (serial.SerialException, ValueError, OSError) as e:
            self.error = f"Cannot open {cfg['control_port']}: {e}"
            return False
        with self.lock:
            self.ser, self.error = s, ""
        self._rx_stop = threading.Event()
        threading.Thread(target=self._rx_loop, args=(s, self._rx_stop), daemon=True).start()
        return True

    def close(self):
        if self._rx_stop:
            self._rx_stop.set()
        with self.lock:
            if self.ser:
                try:
                    self.ser.close()
                except Exception:
                    pass
            self.ser = None

    @property
    def is_open(self):
        return self.ser is not None

    def _rx_loop(self, s, stop):
        buf = b""
        while not stop.is_set():
            try:
                chunk = s.read(s.in_waiting or 1)
            except (serial.SerialException, OSError, TypeError, AttributeError) as e:
                if not stop.is_set():
                    self.error = f"Control port error: {e}"
                break
            if not chunk:
                if buf:                                     # flush a partial reply after a pause
                    self.rx.append((_utc(), _show(buf))); buf = b""
                continue
            buf += chunk
            while b"\n" in buf or b"\r" in buf:
                i = min(x for x in (buf.find(b"\n"), buf.find(b"\r")) if x >= 0)
                line, buf = buf[:i], buf[i + 1:]
                if line:
                    self.rx.append((_utc(), _show(line)))

    # ---- sending
    def _write(self, payload, source, user, label):
        with self.lock:
            if not self.ser:
                raise RuntimeError("Control port is not open")
            try:
                self.ser.write(payload)
                self.ser.flush()
                result = "sent"
            except (serial.SerialException, OSError) as e:
                result = f"error: {e}"
        self._log(source, user, label, payload, result)
        if result != "sent":
            raise RuntimeError(result)

    def send_local(self, data, fmt):
        """Window test terminal: raw text or hex, local only."""
        payload = encode(data, fmt, self.cfg.get("control_line_ending", "none"))
        self._write(payload, "local", "radar PC", f"raw {fmt}")
        return payload

    def send_remote(self, name, commands, client, user, idle_minutes):
        """Remote command by name. Raises PermissionError / ValueError / RuntimeError."""
        now = time.time()
        self.check_idle(idle_minutes)
        if not self.remote_enabled:
            raise PermissionError("Remote control is not enabled on the radar PC")
        cmd = next((c for c in commands if c["name"] == name), None)
        if cmd is None:
            raise ValueError("Unknown command")
        while self.recent and now - self.recent[0] > 60:
            self.recent.popleft()
        if (self.recent and now - self.recent[-1] < MIN_INTERVAL) or len(self.recent) >= MAX_PER_MINUTE:
            raise PermissionError("Too many commands - slow down")
        self.recent.append(now)
        self.last_remote = now
        payload = encode(cmd["data"], cmd["format"], self.cfg.get("control_line_ending", "none"))
        self._write(payload, f"remote {client}", user, name)
        return payload

    def refused(self, client, user, name, reason):
        self._log(f"remote {client}", user or "", str(name)[:40], b"", "refused: " + reason)

    def check_idle(self, idle_minutes):
        if self.remote_enabled and idle_minutes and time.time() - self.last_remote > idle_minutes * 60:
            self.remote_enabled = False
            self._log("system", "", "remote control auto-disabled (idle)", b"", "")

    def set_remote(self, on):
        self.remote_enabled = bool(on)
        self.last_remote = time.time()
        self._log("local", "radar PC", "remote control " + ("ENABLED" if on else "disabled"), b"", "")

    # ---- log
    def _log(self, source, user, label, payload, result):
        row = [_utc(), source, user, label, payload.hex(" ").upper(), result]
        self.log.append(row)
        try:
            new = not os.path.exists(self.log_path)
            with open(self.log_path, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["utc", "source", "user", "command", "bytes_hex", "result"])
                w.writerow(row)
        except OSError:
            pass

    def status(self, idle_minutes):
        self.check_idle(idle_minutes)
        left = None
        if self.remote_enabled and idle_minutes:
            left = max(0, int(idle_minutes * 60 - (time.time() - self.last_remote)))
        return {"available": HAVE_SERIAL, "open": self.is_open, "port": self.cfg.get("control_port", ""),
                "remote_enabled": self.remote_enabled, "idle_left_s": left, "error": self.error,
                "rx": [{"utc": t, "text": x} for t, x in list(self.rx)[-30:]],
                "log": [dict(zip(["utc", "source", "user", "command", "bytes", "result"], r))
                        for r in list(self.log)[-30:]]}


def check_password(given, expected):
    return bool(expected) and hmac.compare_digest(str(given).encode(), str(expected).encode())


def _utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _show(b):
    text = b.decode("latin-1")
    if all(32 <= ord(ch) < 127 or ch == "\t" for ch in text):
        return text
    return "HEX " + b.hex(" ").upper()
