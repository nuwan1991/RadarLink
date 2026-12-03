#!/usr/bin/env python3
"""
RadarLink - Radar Picture Capture & IP Transmit Server
For Furuno FAR-2157 (or any radar) video via USB capture card (UVC "camera").

Captures frames with OpenCV and serves them over HTTP:
  /           live web viewer
  /stream     MJPEG live stream (works in browser, VLC, OpenCV)
  /snapshot   single JPEG of latest frame
  /status     JSON status
Optional: saves periodic snapshots to disk (log/archive).
"""
import argparse, base64, datetime, json, os, socket, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2


class Grabber(threading.Thread):
    """Continuously reads the capture card; auto-reconnects on failure."""

    def __init__(self, args):
        super().__init__(daemon=True)
        self.a = args
        self.lock = threading.Lock()
        self.cond = threading.Condition(self.lock)
        self.jpeg = None
        self.frame_id = 0
        self.connected = False
        self.last_frame_time = 0.0
        self.fps = 0.0
        self.frame = None          # latest processed frame (for local preview)
        self.resolution = (0, 0)
        self.stop_event = threading.Event()

    def stop(self):
        self.stop_event.set()
        with self.cond:
            self.cond.notify_all()

    def open(self):
        backend = cv2.CAP_ANY
        if sys.platform.startswith("win"):
            backend = cv2.CAP_DSHOW
        elif sys.platform.startswith("linux"):
            backend = cv2.CAP_V4L2
        cap = cv2.VideoCapture(self.a.device, backend)
        if self.a.width and self.a.height:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.a.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.a.height)
        if self.a.mjpg:
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def run(self):
        interval = 1.0 / self.a.fps
        last_save = 0.0
        while not self.stop_event.is_set():
            cap = self.open()
            if not cap.isOpened():
                print(f"[!] Cannot open capture device {self.a.device}, retrying in 3s")
                self.connected = False
                self.stop_event.wait(3)
                continue
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            print(f"[+] Capture device {self.a.device} opened at {w}x{h}")
            self.connected = True
            self.resolution = (w, h)
            fails, t_prev, last_sent = 0, time.time(), 0.0
            while not self.stop_event.is_set():
                ok, frame = cap.read()
                if not ok or frame is None:
                    fails += 1
                    if fails > 30:
                        print("[!] Lost video signal, reconnecting...")
                        break
                    time.sleep(0.05)
                    continue
                fails = 0
                now = time.time()
                if now - last_sent < interval:
                    continue  # keep draining the buffer, but throttle output
                last_sent = now
                interval = 1.0 / max(self.a.fps, 0.1)   # settings may change live
                if self.a.crop:
                    x, y, cw, ch = self.a.crop
                    frame = frame[y:y + ch, x:x + cw]
                if self.a.scale != 1.0:
                    frame = cv2.resize(frame, None, fx=self.a.scale, fy=self.a.scale,
                                       interpolation=cv2.INTER_AREA)
                if self.a.timestamp:
                    ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
                    cv2.putText(frame, ts, (10, frame.shape[0] - 10),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3, cv2.LINE_AA)
                    cv2.putText(frame, ts, (10, frame.shape[0] - 10),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
                ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, self.a.quality])
                if not ok:
                    continue
                data = buf.tobytes()
                with self.cond:
                    self.jpeg = data
                    self.frame = frame
                    self.frame_id += 1
                    dt = now - t_prev
                    self.fps = 0.9 * self.fps + 0.1 * (1.0 / dt if dt > 0 else 0)
                    self.last_frame_time = now
                    t_prev = now
                    self.cond.notify_all()
                if self.a.save_dir and now - last_save >= self.a.save_every:
                    last_save = now
                    self.save(data)
            cap.release()
            self.connected = False
            self.stop_event.wait(1)

    def save(self, data):
        d = datetime.datetime.utcnow()
        folder = os.path.join(self.a.save_dir, d.strftime("%Y-%m-%d"))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, d.strftime("radar_%H%M%S.jpg")), "wb") as f:
            f.write(data)

    def wait_frame(self, last_id, timeout=5.0):
        with self.cond:
            self.cond.wait_for(lambda: self.frame_id != last_id, timeout=timeout)
            return self.frame_id, self.jpeg


VIEWER = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RadarLink</title><style>
body{margin:0;background:#000;color:#9f9;font-family:sans-serif;text-align:center}
img{max-width:100vw;max-height:92vh;object-fit:contain}
#s{padding:6px;font-size:14px}a{color:#9cf}</style></head><body>
<div id="s"><b>RadarLink</b> live view &middot; <a href="/snapshot" target="_blank">snapshot</a> &middot; <span id="st"></span></div>
<img id="v" src="/stream">
<script>
setInterval(async()=>{try{const r=await fetch('/status');const j=await r.json();
document.getElementById('st').textContent=(j.connected?'SIGNAL OK':'NO SIGNAL')+' | '+j.fps.toFixed(1)+' fps | age '+j.age_s.toFixed(1)+'s | viewers '+j.clients;}
catch(e){document.getElementById('st').textContent='connection lost';}},2000);
document.getElementById('v').onerror=function(){setTimeout(()=>{this.src='/stream?'+Date.now()},2000)};
</script></body></html>"""


def make_handler(grabber, args, stats):
    auth_token = None
    if args.user:
        auth_token = "Basic " + base64.b64encode(f"{args.user}:{args.password}".encode()).decode()

    class H(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):
            if args.verbose:
                super().log_message(fmt, *a)

        def check_auth(self):
            if auth_token and self.headers.get("Authorization") != auth_token:
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="RadarLink"')
                self.end_headers()
                return False
            return True

        def do_GET(self):
            if not self.check_auth():
                return
            path = self.path.split("?")[0]
            if path == "/":
                body = VIEWER.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers(); self.wfile.write(body)
            elif path == "/snapshot":
                _, jpg = grabber.wait_frame(-1, 0)
                if not jpg:
                    self.send_error(503, "No frame yet"); return
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(jpg)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers(); self.wfile.write(jpg)
            elif path == "/status":
                body = json.dumps({
                    "connected": grabber.connected,
                    "fps": grabber.fps,
                    "age_s": time.time() - grabber.last_frame_time if grabber.last_frame_time else -1,
                    "clients": stats["clients"],
                }).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers(); self.wfile.write(body)
            elif path == "/stream":
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                stats["clients"] += 1
                last = -1
                try:
                    while not grabber.stop_event.is_set():
                        fid, jpg = grabber.wait_frame(last)
                        if jpg is None or fid == last:
                            continue
                        last = fid
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n")
                        self.wfile.write(f"Content-Length: {len(jpg)}\r\n\r\n".encode())
                        self.wfile.write(jpg); self.wfile.write(b"\r\n")
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    stats["clients"] -= 1
            else:
                self.send_error(404)
    return H


def list_devices(maxn=10):
    print("Probing capture devices...")
    for i in range(maxn):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            ok, f = cap.read()
            print(f"  device {i}: {'OK ' + str(f.shape[1]) + 'x' + str(f.shape[0]) if ok else 'opens, no frame'}")
        cap.release()


class DualStackServer(ThreadingHTTPServer):
    """Listens on IPv6 and IPv4 at once (IPv4 clients arrive as ::ffff:a.b.c.d)."""
    address_family = socket.AF_INET6

    def server_bind(self):
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except (AttributeError, OSError):
            pass
        super().server_bind()


class IPv6Server(ThreadingHTTPServer):
    address_family = socket.AF_INET6


def make_server(host, port, handler):
    """'0.0.0.0', '::' or '' = all addresses, IPv4 + IPv6 (falls back to IPv4 only
    if IPv6 is unavailable). Any other address = listen on that address only."""
    if host in ("", "0.0.0.0", "::"):
        if socket.has_ipv6:
            try:
                return DualStackServer(("::", port), handler)
            except OSError as e:
                print(f"[!] IPv6 not available ({e}); listening on IPv4 only")
        return ThreadingHTTPServer(("0.0.0.0", port), handler)
    if ":" in host:
        return IPv6Server((host.strip("[]"), port), handler)
    return ThreadingHTTPServer((host, port), handler)


def start_server(a):
    """Start capture + HTTP server in background threads. Returns (grabber, httpd, stats)."""
    g = Grabber(a); g.start()
    stats = {"clients": 0}
    srv = make_server(a.host, a.port, make_handler(g, a, stats))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return g, srv, stats


def stop_server(g, srv):
    g.stop()
    srv.shutdown()
    srv.server_close()


def main():
    p = argparse.ArgumentParser(description="RadarLink: radar capture -> IP stream server")
    p.add_argument("--device", type=int, default=0, help="capture card index (see --list)")
    p.add_argument("--list", action="store_true", help="list capture devices and exit")
    p.add_argument("--width", type=int, default=1280); p.add_argument("--height", type=int, default=1024)
    p.add_argument("--mjpg", action="store_true", help="request MJPG from card (helps USB2 cards at high res)")
    p.add_argument("--fps", type=float, default=5, help="output frame rate (radar ~ 1-10 is plenty)")
    p.add_argument("--quality", type=int, default=75, help="JPEG quality 1-100")
    p.add_argument("--scale", type=float, default=1.0, help="resize factor to save bandwidth, e.g. 0.75")
    p.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"), help="crop region")
    p.add_argument("--timestamp", action="store_true", help="overlay UTC timestamp")
    p.add_argument("--host", default="0.0.0.0", help="0.0.0.0 = all IPv4 + IPv6 addresses"); p.add_argument("--port", type=int, default=8080)
    p.add_argument("--user"); p.add_argument("--password", default="")
    p.add_argument("--save-dir", help="folder for periodic snapshots")
    p.add_argument("--save-every", type=float, default=60, help="seconds between saved snapshots")
    p.add_argument("--verbose", action="store_true")
    a = p.parse_args()
    if a.list:
        list_devices(); return

    g = Grabber(a); g.start()
    stats = {"clients": 0}
    srv = make_server(a.host, a.port, make_handler(g, a, stats))
    srv.daemon_threads = True
    where = "all IPv4 + IPv6 addresses" if srv.address_family == socket.AF_INET6 and a.host in ("", "0.0.0.0", "::") else a.host
    print(f"[+] RadarLink serving on port {a.port} ({where})  (stream: /stream, snapshot: /snapshot)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.")


if __name__ == "__main__":
    main()
