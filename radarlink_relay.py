#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Outward connection: radar sites connect OUT to a relay on the ops room PC.

Sites on Starlink (or behind any router) cannot be reached from outside. With the outward connection
the site opens the connection itself, so it needs no port forwarding, firewall rule or admin rights.

    radar site (RadarLink)  ── encrypted, outward ──▶  ops room PC (RadarLink Relay, port 8700)
                                                           │
    ops room viewers / OceanEye ── http(s)://<ops room PC>:<site port>/  (one port per site, e.g. 8101)

* Each site gets a key at the relay (Add site…). The key is entered at the site with the relay's
  address. The relay keeps only a hash of it, and a site can be turned off or deleted at any time.
* The link is TLS. The site checks the relay's certificate by its fingerprint. The fingerprint is
  learned on the first connection, and any later change is refused.
* Everything a viewer sends is passed to the site unchanged. Site login, roles, HTTPS and OceanEye keys
  all work exactly as on the internal network.

* Updates: the relay can offer a signed RadarLink update package to its sites. A site downloads it only
  when someone at the site presses the button, and checks the designer's signature itself, so the relay
  cannot change what is installed.

Run the relay window:   python radarlink_relay.py
Run it without window:  python radarlink_relay.py --nogui
"""
import argparse, hashlib, hmac, json, os, secrets, shutil, socket, ssl, sys, threading, time

import radarlink_about as about
import radarlink_release as rrel
import radarlink_tls as rtls

PROTO = "radarlink-relay"
PROTO_VERSION = 1
DEFAULT_RELAY_PORT = 8700
FIRST_SITE_PORT = 8101
PING_S, DEAD_S = 20, 65
PAIR_TIMEOUT_S = 15
MAX_TUNNELS = 64
MAX_LINE = 4096
HERE = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))


# ---------------------------------------------------------------- shared helpers
def _hash(key):
    return hashlib.sha256(key.encode()).hexdigest()


def send_msg(sock, obj, lock=None):
    data = (json.dumps(obj) + "\n").encode()
    if lock:
        with lock:
            sock.sendall(data)
    else:
        sock.sendall(data)


def read_msg(f):
    line = f.readline(MAX_LINE + 1)
    if not line:
        raise ConnectionError("connection closed")
    if len(line) > MAX_LINE:
        raise ValueError("message too long")
    return json.loads(line)


def fingerprint(sock):
    der = sock.getpeercert(binary_form=True)
    fp = hashlib.sha256(der).hexdigest().upper()
    return ":".join(fp[i:i + 2] for i in range(0, len(fp), 2))


def pipe(a, b, counter=None, linger=30):
    """Copy bytes both ways. When one side finishes cleanly, only that direction is closed (half-close)
    so the last bytes still on their way are not lost; the other direction gets `linger` seconds to
    finish. On an error both are closed at once."""
    def close_all():
        for s in (a, b):
            try:
                s.close()
            except OSError:
                pass

    def run(src, dst, idx):
        try:
            while True:
                data = src.recv(65536)
                if not data:
                    break
                dst.sendall(data)
                if counter is not None:
                    counter[idx] += len(data)
        except (OSError, ValueError):
            close_all(); return
        try:
            socket.socket.shutdown(dst, socket.SHUT_WR)   # plain TCP half-close, also for TLS sockets
        except (OSError, ValueError):
            close_all(); return
        if not finishing.is_set():                         # first direction done: the other one gets `linger` s
            finishing.set()
            w = threading.Timer(linger, close_all); w.daemon = True; w.start()
    finishing = threading.Event()
    t = threading.Thread(target=run, args=(b, a, 1), daemon=True)
    t.start()
    run(a, b, 0)
    t.join()
    close_all()


def client_context():
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE            # self-signed: checked by fingerprint instead
    return ctx


# ---------------------------------------------------------------- site side
class SiteLink:
    """Runs at the radar site: keeps an outward connection to the relay and serves tunnels from it."""

    def __init__(self, a, local_port, on_pin=None):
        self.a = a
        self.local_port = local_port
        self.on_pin = on_pin                   # called with a new fingerprint learned on first use
        self.state, self.error, self.since = "off", "", None
        self.tunnels, self.total = 0, 0
        self.bytes = [0, 0]
        self._stop = threading.Event()
        self._ctl = None
        self.lock = threading.Lock()
        self.offer = None                      # update offered by the relay: {version, sha256, size}

    def start(self):
        if self.a.relay_on:
            threading.Thread(target=self.run, daemon=True, name="relay-link").start()
        return self

    def stop(self):
        self._stop.set()
        c = self._ctl
        if c:
            try:
                c.close()
            except OSError:
                pass

    def status(self):
        a = self.a
        return {"on": bool(a.relay_on), "relay": f"{a.relay_host}:{a.relay_port}" if a.relay_host else "",
                "state": self.state, "error": self.error, "since": self.since, "tunnels": self.tunnels,
                "connections": self.total, "mb_out": round(self.bytes[1] / 1e6, 1),
                "mb_in": round(self.bytes[0] / 1e6, 1), "fingerprint": a.relay_fp or "",
                "update": self.offer}

    def _connect(self):
        a = self.a
        raw = socket.create_connection((a.relay_host, int(a.relay_port)), timeout=15)
        try:
            s = client_context().wrap_socket(raw, server_hostname=a.relay_host)
        except (OSError, ssl.SSLError):
            raw.close(); raise
        fp = fingerprint(s)
        if a.relay_fp and not hmac.compare_digest(fp, a.relay_fp.upper()):
            s.close()
            raise PermissionError("the relay's certificate has changed - if that is expected, clear the "
                                  "fingerprint at this site and connect again")
        if not a.relay_fp:
            a.relay_fp = fp
            if self.on_pin:
                self.on_pin(fp)
        return s

    def run(self):
        wait = 2
        while not self._stop.is_set():
            try:
                self.state, self.error = "connecting", ""
                self.serve()
                wait = 2
            except PermissionError as e:
                self.error = str(e); wait = 60
            except (OSError, ValueError, ConnectionError, ssl.SSLError) as e:
                self.error = str(e) or type(e).__name__
            self.state, self.since = "retrying", None
            if self._stop.wait(wait):
                break
            wait = min(wait * 2, 30)
        self.state = "off"

    def serve(self):
        a = self.a
        s = self._connect()
        self._ctl = s
        lock = threading.Lock()
        try:
            send_msg(s, {"hello": PROTO, "v": PROTO_VERSION, "key": a.relay_key, "site_id": a.site_id,
                         "name": a.site_name, "app": about.VERSION}, lock)
            f = s.makefile("rb")
            s.settimeout(DEAD_S)
            r = read_msg(f)
            if not r.get("ok"):
                raise PermissionError(f"relay refused: {r.get('error', 'unknown reason')}")
            self.state, self.since, self.error = "connected", time.time(), ""
            self.offer = _offer(r.get("update"))
            while not self._stop.is_set():
                m = read_msg(f)
                if "update" in m:
                    self.offer = _offer(m["update"])
                elif "ping" in m:
                    send_msg(s, {"pong": m["ping"]}, lock)
                elif "open" in m:
                    if self.tunnels >= MAX_TUNNELS:
                        continue
                    threading.Thread(target=self.tunnel, args=(str(m["open"]),), daemon=True).start()
        finally:
            self._ctl = None
            try:
                s.close()
            except OSError:
                pass

    def download_update(self, dest, progress=None):
        """Fetch the offered update package into `dest`. Its signature is checked when it is installed."""
        offer = self.offer
        if not offer:
            raise ValueError("the ops room relay offers no update")
        s = self._connect()
        try:
            s.settimeout(30)
            send_msg(s, {"getupdate": offer["sha256"], "key": self.a.relay_key})
            f = s.makefile("rb")
            r = read_msg(f)
            if not r.get("ok"):
                raise ValueError(r.get("error", "the relay refused"))
            size = int(r["size"])
            if size != offer["size"] or size > rrel.MAX_PACKAGE:
                raise ValueError("unexpected package size")
            h, got = hashlib.sha256(), 0
            tmp = dest + ".part"
            with open(tmp, "wb") as out:
                while got < size:
                    block = f.read(min(1 << 20, size - got))
                    if not block:
                        raise ConnectionError("download interrupted")
                    out.write(block); h.update(block); got += len(block)
                    if progress:
                        progress(got, size)
            if h.hexdigest() != offer["sha256"]:
                os.remove(tmp)
                raise ValueError("download damaged (checksum differs)")
            os.replace(tmp, dest)
            return dest
        finally:
            try:
                s.close()
            except OSError:
                pass

    def tunnel(self, token):
        a = self.a
        with self.lock:
            self.tunnels += 1; self.total += 1
        try:
            host = a.host if a.host not in ("", "0.0.0.0", "::") else "127.0.0.1"
            local = socket.create_connection((host.strip("[]"), self.local_port), timeout=10)
            local.settimeout(None)
            try:
                s = self._connect()
            except OSError:
                local.close(); raise
            send_msg(s, {"data": token, "key": a.relay_key})
            s.settimeout(None)
            pipe(s, local, self.bytes)
        except (OSError, ValueError, PermissionError, ssl.SSLError):
            pass
        finally:
            with self.lock:
                self.tunnels -= 1


def _offer(u):
    try:
        return {"version": str(u["version"])[:20], "sha256": str(u["sha256"]).lower()[:64], "size": int(u["size"])}
    except (TypeError, KeyError, ValueError):
        return None


# ---------------------------------------------------------------- relay side (ops room)
def new_site(name, port):
    key = "rls_" + secrets.token_urlsafe(24)
    rec = {"id": secrets.token_hex(3), "name": " ".join(str(name or "Site").split())[:40], "hash": _hash(key),
           "port": int(port), "enabled": True,
           "created": time.strftime("%Y-%m-%d %H:%M", time.gmtime())}
    return rec, key


class SiteState:
    def __init__(self, rec):
        self.rec = rec
        self.ctl, self.lock = None, threading.Lock()
        self.info, self.addr, self.since, self.seen = {}, "", None, 0
        self.pending = {}                       # token -> [viewer socket, event, data socket]
        self.tunnels, self.total, self.bytes = 0, 0, [0, 0]
        self.listener, self.listen_error = None, ""


class Relay:
    def __init__(self, cfg_path):
        self.cfg_path = cfg_path
        self.cfg = self.load()
        self.sites = {}                          # id -> SiteState
        self.lock = threading.Lock()
        self.stop_ev = threading.Event()
        self.listener = None
        self.log = []

    # settings
    def load(self):
        try:
            with open(self.cfg_path) as f:
                c = json.load(f)
        except (OSError, ValueError):
            c = {}
        c.setdefault("bind", "0.0.0.0"); c.setdefault("relay_port", DEFAULT_RELAY_PORT)
        c.setdefault("sites", [])
        c.setdefault("cert_path", os.path.join(HERE, "certs", "relay.crt"))
        c.setdefault("key_path", os.path.join(HERE, "certs", "relay.key"))
        c.setdefault("update", None)
        return c

    def save(self):
        tmp = self.cfg_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.cfg, f, indent=2)
        os.replace(tmp, self.cfg_path)

    def note(self, text):
        self.log.append((time.time(), text))
        del self.log[:-200]
        print(time.strftime("%H:%M:%S"), text, flush=True)

    # start / stop
    def start(self):
        c = self.cfg
        if not (os.path.exists(c["cert_path"]) and os.path.exists(c["key_path"])):
            rtls.make_self_signed(c["cert_path"], c["key_path"], ips=rtls.local_addresses(), cn="RadarLink Relay")
        self.ctx = rtls.server_context(c["cert_path"], c["key_path"])
        self.cert = rtls.cert_info(c["cert_path"])
        self.listener = self._listen(c["bind"], int(c["relay_port"]))
        threading.Thread(target=self._accept_sites, daemon=True, name="relay-sites").start()
        threading.Thread(target=self._pinger, daemon=True, name="relay-ping").start()
        for rec in c["sites"]:
            self.open_site(rec)
        self.note(f"Relay listening for sites on port {c['relay_port']}")
        return self

    def stop(self):
        self.stop_ev.set()
        for st in list(self.sites.values()):
            self.close_site(st.rec["id"])
        if self.listener:
            self.listener.close()

    def _listen(self, bind, port):
        if bind in ("", "0.0.0.0", "::") and socket.has_ipv6:
            try:
                s = socket.create_server(("::", port), family=socket.AF_INET6, dualstack_ipv6=True, backlog=128)
                return s
            except (OSError, ValueError):
                pass
        return socket.create_server(("0.0.0.0" if bind in ("", "::") else bind, port), backlog=128)

    # per-site viewer ports
    def open_site(self, rec):
        st = self.sites.get(rec["id"]) or SiteState(rec)
        st.rec = rec
        self.sites[rec["id"]] = st
        if st.listener or not rec.get("enabled", True):
            return
        try:
            st.listener = self._listen(self.cfg["bind"], int(rec["port"]))
            st.listen_error = ""
            threading.Thread(target=self._accept_viewers, args=(st, st.listener), daemon=True).start()
        except OSError as e:
            st.listen_error = f"port {rec['port']}: {e}"
            self.note(f"[{rec['name']}] cannot listen on {st.listen_error}")

    def close_site(self, sid):
        st = self.sites.get(sid)
        if not st:
            return
        if st.listener:
            try:
                st.listener.close()
            except OSError:
                pass
            st.listener = None
        if st.ctl:
            try:
                st.ctl.close()
            except OSError:
                pass

    def add_site(self, name):
        used = {s["port"] for s in self.cfg["sites"]} | {int(self.cfg["relay_port"])}
        port = FIRST_SITE_PORT
        while port in used:
            port += 1
        rec, key = new_site(name, port)
        self.cfg["sites"].append(rec); self.save(); self.open_site(rec)
        self.note(f"Site '{rec['name']}' added on port {port}")
        return rec, key

    def set_enabled(self, sid, on):
        rec = next(r for r in self.cfg["sites"] if r["id"] == sid)
        rec["enabled"] = bool(on); self.save()
        if on:
            self.open_site(rec)
        else:
            self.close_site(sid)

    def offer(self):
        u = self.cfg.get("update")
        return {k: u[k] for k in ("version", "sha256", "size")} if u and os.path.exists(u.get("file", "")) else None

    def publish_update(self, path):
        """Offer a signed update package to all sites (checked here too, so a bad file is caught early)."""
        man = rrel.open_package(path)
        d = os.path.join(HERE, "updates")
        os.makedirs(d, exist_ok=True)
        dest = os.path.join(d, f"RadarLink-{man['version']}{rrel.PACKAGE_EXT}")
        if os.path.abspath(path) != os.path.abspath(dest):
            shutil.copyfile(path, dest + ".tmp"); os.replace(dest + ".tmp", dest)
        old = self.cfg.get("update")
        self.cfg["update"] = {"version": man["version"], "sha256": rrel.sha256_file(dest),
                              "size": os.path.getsize(dest), "file": dest}
        self.save()
        if old and old.get("file") != dest:
            try:
                os.remove(old["file"])
            except OSError:
                pass
        self._push_offer()
        self.note(f"Offering RadarLink {man['version']} to the sites")
        return man["version"]

    def withdraw_update(self):
        old = self.cfg.get("update")
        self.cfg["update"] = None; self.save()
        if old:
            try:
                os.remove(old["file"])
            except OSError:
                pass
        self._push_offer()

    def _push_offer(self):
        for st in list(self.sites.values()):
            c = st.ctl
            if c:
                try:
                    send_msg(c, {"update": self.offer()}, st.lock)
                except OSError:
                    pass

    def _send_update(self, s, rec, want, ip):
        u = self.cfg.get("update")
        try:
            if not rec or not rec.get("enabled", True):
                time.sleep(1); send_msg(s, {"ok": False, "error": "unknown site key"}); return
            if not u or u["sha256"] != str(want).lower() or not os.path.exists(u["file"]):
                send_msg(s, {"ok": False, "error": "that update is no longer offered"}); return
            s.settimeout(120)
            send_msg(s, {"ok": True, "size": u["size"]})
            with open(u["file"], "rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    s.sendall(block)
            self.note(f"[{rec['name']}] downloaded update {u['version']} ({ip})")
        except (OSError, ssl.SSLError):
            pass
        finally:
            try:
                s.close()
            except OSError:
                pass

    def delete_site(self, sid):
        self.close_site(sid)
        self.cfg["sites"] = [r for r in self.cfg["sites"] if r["id"] != sid]
        self.sites.pop(sid, None); self.save()

    def _accept_viewers(self, st, listener):
        while not self.stop_ev.is_set():
            try:
                v, addr = listener.accept()
            except OSError:
                return
            threading.Thread(target=self._viewer, args=(st, v, addr), daemon=True).start()

    def _viewer(self, st, v, addr):
        name = st.rec["name"]
        if not st.ctl or st.tunnels >= MAX_TUNNELS:
            self._refuse(v, f"Site '{name}' is not connected to the relay right now" if not st.ctl
                         else f"Site '{name}' is busy")
            return
        token = secrets.token_urlsafe(18)
        slot = [v, threading.Event(), None]
        st.pending[token] = slot
        try:
            send_msg(st.ctl, {"open": token}, st.lock)
        except OSError:
            st.pending.pop(token, None); self._refuse(v, f"Site '{name}' connection lost"); return
        ok = slot[1].wait(PAIR_TIMEOUT_S)
        st.pending.pop(token, None)
        if not ok or not slot[2]:
            self._refuse(v, f"Site '{name}' did not answer in time"); return
        st.tunnels += 1; st.total += 1
        try:
            pipe(v, slot[2], st.bytes)
        finally:
            st.tunnels -= 1

    def _refuse(self, v, text):
        """Plain HTTP viewers get a short page; anything else (e.g. HTTPS) is just closed."""
        try:
            v.settimeout(3)
            first = v.recv(1, socket.MSG_PEEK)
            if first and first[0] != 0x16:
                body = (f"<html><body style='font-family:sans-serif'><h3>RadarLink Relay</h3><p>{text}.</p>"
                        f"<p>It reconnects by itself when its link is back.</p></body></html>").encode()
                v.sendall(b"HTTP/1.0 503 Service Unavailable\r\nContent-Type: text/html; charset=utf-8\r\n"
                          b"Retry-After: 10\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body)
        except OSError:
            pass
        try:
            v.close()
        except OSError:
            pass

    # site connections
    def _accept_sites(self):
        while not self.stop_ev.is_set():
            try:
                raw, addr = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self._site_conn, args=(raw, addr), daemon=True).start()

    def _find(self, key):
        h = _hash(str(key or ""))
        hit = None
        for rec in self.cfg["sites"]:
            if hmac.compare_digest(rec["hash"], h):
                hit = rec
        return hit

    def _site_conn(self, raw, addr):
        ip = addr[0].removeprefix("::ffff:")
        try:
            raw.settimeout(15)
            s = self.ctx.wrap_socket(raw, server_side=True)
            f = s.makefile("rb")
            m = read_msg(f)
        except (OSError, ValueError, ssl.SSLError):
            try:
                raw.close()
            except OSError:
                pass
            return
        rec = self._find(m.get("key"))
        if "getupdate" in m:
            self._send_update(s, rec, m["getupdate"], ip); return
        if "data" in m:                                    # a tunnel for a waiting viewer
            st = self.sites.get(rec["id"]) if rec else None
            slot = st.pending.get(str(m["data"])) if st else None
            if not slot or slot[2]:
                s.close(); return
            s.settimeout(None)
            slot[2] = s; slot[1].set()
            return
        if m.get("hello") != PROTO:
            s.close(); return
        if not rec or not rec.get("enabled", True):
            self.note(f"Refused a site from {ip}: {'site turned off' if rec else 'unknown key'}")
            time.sleep(1)
            try:
                send_msg(s, {"ok": False, "error": "site turned off at the relay" if rec else "unknown site key"})
            except OSError:
                pass
            s.close(); return
        st = self.sites.get(rec["id"])
        if not st:
            s.close(); return
        old = st.ctl
        st.ctl, st.lock = s, threading.Lock()
        if old:
            try:
                old.close()
            except OSError:
                pass
        st.info = {k: str(m.get(k, ""))[:60] for k in ("site_id", "name", "app")}
        st.addr, st.since, st.seen = ip, time.time(), time.time()
        send_msg(s, {"ok": True, "v": PROTO_VERSION, "port": rec["port"], "update": self.offer()}, st.lock)
        self.note(f"[{rec['name']}] connected from {ip} ({st.info.get('name')})")
        try:
            s.settimeout(DEAD_S)
            while not self.stop_ev.is_set():
                read_msg(f)                                # pongs
                st.seen = time.time()
        except (OSError, ValueError, ssl.SSLError):
            pass
        finally:
            if st.ctl is s:
                st.ctl, st.since = None, None
                self.note(f"[{rec['name']}] disconnected")
            try:
                s.close()
            except OSError:
                pass

    def _pinger(self):
        while not self.stop_ev.wait(PING_S):
            for st in list(self.sites.values()):
                c = st.ctl
                if c:
                    try:
                        send_msg(c, {"ping": int(time.time())}, st.lock)
                    except OSError:
                        try:
                            c.close()
                        except OSError:
                            pass

    def status(self):
        out = []
        for rec in self.cfg["sites"]:
            st = self.sites.get(rec["id"])
            out.append({"id": rec["id"], "name": rec["name"], "port": rec["port"], "enabled": rec.get("enabled", True),
                        "connected": bool(st and st.ctl), "since": st.since if st else None,
                        "addr": st.addr if st else "", "site": st.info if st else {},
                        "tunnels": st.tunnels if st else 0,
                        "mb": round(sum(st.bytes) / 1e6, 1) if st else 0,
                        "error": st.listen_error if st else ""})
        return out


# ---------------------------------------------------------------- relay window
def run_gui(relay):
    import tkinter as tk
    from tkinter import ttk, messagebox, simpledialog, filedialog
    import webbrowser
    app = tk.Tk(); app.title("RadarLink Relay"); app.geometry("820x430")
    import radarlink_splash as rsplash
    rsplash.set_icon(app, "icon_relay.png", app_id="RadarLink.Relay")
    top = ttk.Frame(app, padding=8); top.pack(fill="x")
    ttk.Label(top, text="RadarLink Relay - ops room", font=("Segoe UI", 12, "bold")).pack(side="left")
    ttk.Label(top, text=about.CREDIT, foreground="#1a7f37").pack(side="right")
    info = ttk.Label(app, padding=(8, 0), justify="left"); info.pack(fill="x")
    cols = ("port", "state", "site", "from", "viewers", "mb")
    tv = ttk.Treeview(app, columns=cols, height=10, selectmode="browse")
    for c, t, w in (("#0", "Site", 150), ("port", "Port", 55), ("state", "State", 150), ("site", "Site says", 150),
                    ("from", "From", 120), ("viewers", "Links", 50), ("mb", "MB", 60)):
        tv.heading(c, text=t); tv.column(c, width=w, stretch=c == "#0")
    tv.pack(fill="both", expand=True, padx=8, pady=6)
    bf = ttk.Frame(app, padding=8); bf.pack(fill="x")

    def sel():
        s = tv.selection()
        if not s:
            messagebox.showinfo("RadarLink Relay", "Select a site first."); return None
        return s[0]

    def copy(text):
        app.clipboard_clear(); app.clipboard_append(text)

    def add():
        name = simpledialog.askstring("RadarLink Relay", "Name of the site (for example 'Galle radar'):", parent=app)
        if name is None:
            return
        rec, key = relay.add_site(name)
        addrs = [ip for ip in rtls.local_addresses() if ":" not in ip] or ["<this PC>"]
        text = (f"At the radar site, open RadarLink > System > Outward connection and enter:\n\n"
                f"Relay address:  {addrs[0]}   (or this PC's Tailscale / public address)\n"
                f"Relay port:     {relay.cfg['relay_port']}\n"
                f"Site key:       {key}\n\n"
                f"Fingerprint (to check):\n{relay.cert['fingerprint']}\n\n"
                f"Viewers here then open  http://{addrs[0]}:{rec['port']}/  (https:// if the site uses HTTPS).\n"
                f"The key is shown only now.")
        d = tk.Toplevel(app); d.title("Site added"); d.transient(app)
        t = tk.Text(d, width=78, height=13, font=("Consolas", 9)); t.insert("1.0", text); t.config(state="disabled")
        t.pack(padx=8, pady=8)
        b = ttk.Frame(d, padding=(8, 0, 8, 8)); b.pack(fill="x")
        ttk.Button(b, text="Copy key", command=lambda: copy(key)).pack(side="left")
        ttk.Button(b, text="Copy all", command=lambda: copy(text)).pack(side="left", padx=4)
        ttk.Button(b, text="Close", command=d.destroy).pack(side="right")
        refresh()

    def toggle():
        sid = sel()
        if sid:
            rec = next(r for r in relay.cfg["sites"] if r["id"] == sid)
            relay.set_enabled(sid, not rec.get("enabled", True)); refresh()

    def delete():
        sid = sel()
        if sid:
            rec = next(r for r in relay.cfg["sites"] if r["id"] == sid)
            if messagebox.askyesno("RadarLink Relay", f"Delete site '{rec['name']}'? It can no longer connect."):
                relay.delete_site(sid); refresh()

    def open_site(scheme):
        sid = sel()
        if sid:
            rec = next(r for r in relay.cfg["sites"] if r["id"] == sid)
            webbrowser.open(f"{scheme}://127.0.0.1:{rec['port']}/")

    ttk.Button(bf, text="Add site…", command=add).pack(side="left")
    ttk.Button(bf, text="Open (http)", command=lambda: open_site("http")).pack(side="left", padx=4)
    ttk.Button(bf, text="Open (https)", command=lambda: open_site("https")).pack(side="left")
    ttk.Button(bf, text="Turn on/off", command=toggle).pack(side="left", padx=4)
    ttk.Button(bf, text="Delete", command=delete).pack(side="left")
    ttk.Button(bf, text="Copy fingerprint", command=lambda: copy(relay.cert["fingerprint"])).pack(side="right")

    def publish():
        path = filedialog.askopenfilename(title="RadarLink update package", parent=app,
                                          filetypes=[("RadarLink update", "*" + rrel.PACKAGE_EXT)])
        if not path:
            return
        try:
            v = relay.publish_update(path)
        except (rrel.ReleaseError, OSError) as e:
            messagebox.showerror("RadarLink Relay", f"Not offered: {e}"); return
        messagebox.showinfo("RadarLink Relay", f"RadarLink {v} is now offered to the sites. Each site installs "
                                               "it when someone there presses 'Get update from ops room'.")
        refresh()

    def withdraw():
        if relay.offer() and messagebox.askyesno("RadarLink Relay", "Stop offering the update to the sites?"):
            relay.withdraw_update(); refresh()
    uf = ttk.Frame(app, padding=(8, 0, 8, 8)); uf.pack(fill="x")
    ttk.Button(uf, text="Offer update to sites…", command=publish).pack(side="left")
    ttk.Button(uf, text="Stop offering", command=withdraw).pack(side="left", padx=4)
    upd = ttk.Label(uf, foreground="#555"); upd.pack(side="left", padx=6)

    def refresh():
        s = tv.selection()
        tv.delete(*tv.get_children())
        for x in relay.status():
            if not x["enabled"]:
                state = "turned off"
            elif x["error"]:
                state = x["error"]
            elif x["connected"]:
                state = "connected " + time.strftime("%d %b %H:%M", time.localtime(x["since"]))
            else:
                state = "waiting for site"
            says = x["site"].get("name", "") + (f" (v{x['site']['app']})" if x["site"].get("app") else "")
            tv.insert("", "end", iid=x["id"], text=x["name"], values=(
                x["port"], state, says, x["addr"], x["tunnels"], x["mb"]))
        if s and tv.exists(s[0]):
            tv.selection_set(s[0])
        on = sum(1 for x in relay.status() if x["connected"])
        info.config(text=f"Sites connect to this PC on port {relay.cfg['relay_port']}  ·  {on} of "
                         f"{len(relay.cfg['sites'])} sites connected  ·  addresses: "
                         f"{', '.join(ip for ip in rtls.local_addresses() if ':' not in ip)}\n"
                         f"Fingerprint {relay.cert['fingerprint'][:47]}…   ·   This PC must accept incoming "
                         f"connections on port {relay.cfg['relay_port']} and the site ports.")
        o = relay.offer()
        upd.config(text=f"Offering RadarLink {o['version']} ({o['size'] / 1e6:.0f} MB)" if o else "No update offered")

    def tick():
        refresh(); app.after(2000, tick)
    tick()
    app.protocol("WM_DELETE_WINDOW", lambda: (relay.stop(), app.destroy()))
    app.mainloop()


def main(argv=None):
    p = argparse.ArgumentParser(description="RadarLink Relay - radar sites connect out to this ops room PC")
    p.add_argument("--config", default=os.path.join(HERE, "relay_config.json"))
    p.add_argument("--port", type=int, help="port the sites connect to (default 8700)")
    p.add_argument("--nogui", action="store_true", help="run without a window")
    a = p.parse_args(argv)
    print(f"{about.CREDIT}  v{about.VERSION} - Relay\n{about.COPYRIGHT_ASCII}")
    relay = Relay(a.config)
    if a.port:
        relay.cfg["relay_port"] = a.port
    if not os.path.exists(a.config):
        relay.save()
    try:
        relay.start()
    except OSError as e:
        print(f"[!] Cannot start the relay: {e}"); sys.exit(1)
    print(f"[+] Fingerprint: {relay.cert['fingerprint']}")
    if a.nogui:
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            relay.stop()
    else:
        run_gui(relay)


if __name__ == "__main__":
    main()
