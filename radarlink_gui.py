#!/usr/bin/env python3
"""
RadarLink GUI - configure the capture card, preview the radar picture,
and start/stop streaming to the remote location.
Settings are stored in radarlink_config.json next to this script.
"""
import argparse, base64, json, os, socket, subprocess, sys, threading, time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import cv2
import radarlink_server as rs
import radarlink_serial as rser

APP = "RadarLink"
HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "radarlink_config.json")

DEFAULTS = {
    "device": 0, "width": 1280, "height": 1024, "mjpg": False,
    "fps": 5.0, "quality": 75, "scale": 1.0, "timestamp": True,
    "crop_on": False, "crop_x": 0, "crop_y": 0, "crop_w": 1024, "crop_h": 1024,
    "host": "0.0.0.0", "port": 8080, "auth": True, "user": "radar", "password": "changeme",
    "save_on": False, "save_dir": os.path.join(HERE, "radar_log"), "save_every": 60.0,
    "autostart": False, "verbose": False,
    "serial_on": False, "serial_port": "", "serial_baud": 38400, "nmea_port": 10110,
}
RESOLUTIONS = ["640x480", "800x600", "1024x768", "1280x720", "1280x1024",
               "1366x768", "1600x1200", "1920x1080"]


def local_ips():
    ips = set()
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not ip.startswith("127."):
                ips.add(ip)
    except OSError:
        pass
    try:  # address of the default route
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80)); ips.add(s.getsockname()[0]); s.close()
    except OSError:
        pass
    return sorted(ips) or ["127.0.0.1"]


def public_ipv6():
    """Global IPv6 addresses usable by remote viewers (skips Windows' daily-changing
    'Temporary' privacy addresses, link-local fe80:: and private fd00::/8)."""
    ips = []
    if sys.platform.startswith("win"):
        try:
            out = subprocess.run(["netsh", "interface", "ipv6", "show", "addresses"],
                                 capture_output=True, text=True, timeout=5,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            for line in out.splitlines():
                parts = line.split()
                if len(parts) >= 5 and parts[0] in ("Dhcp", "Public") and parts[1] == "Preferred":
                    ip = parts[-1].split("%")[0]
                    if ip[:1] in ("2", "3") and ip not in ips:
                        ips.append((0 if parts[0] == "Dhcp" else 1, ip))  # Dhcp = most stable
            ips = [ip for _, ip in sorted(ips)]
        except (OSError, subprocess.SubprocessError):
            pass
    if not ips:
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET6):
                ip = info[4][0].split("%")[0]
                if ip[:1] in ("2", "3") and ip not in ips:
                    ips.append(ip)
        except OSError:
            pass
    return ips


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP} - Radar Capture & Stream")
        self.geometry("1150x720")
        self.minsize(900, 600)
        self.g = self.srv = self.stats = None
        self.preview_img = None
        self.v = {}
        cfg = dict(DEFAULTS)
        cfg.update(self.load_cfg())
        self.build(cfg)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(300, self.tick)
        if cfg["autostart"]:
            self.after(500, self.start)

    # ---------- config ----------
    def load_cfg(self):
        try:
            with open(CONFIG) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def collect(self):
        cfg = {}
        for k, var in self.v.items():
            val = var.get()
            d = DEFAULTS[k]
            try:
                if isinstance(d, bool):
                    val = bool(val)
                elif isinstance(d, int):
                    val = int(float(val))
                elif isinstance(d, float):
                    val = float(val)
            except ValueError:
                raise ValueError(f"Invalid value for '{k}': {val!r}")
            cfg[k] = val
        if not 1 <= cfg["quality"] <= 100:
            raise ValueError("JPEG quality must be 1-100")
        if cfg["fps"] <= 0 or cfg["scale"] <= 0:
            raise ValueError("Frame rate and scale must be greater than 0")
        return cfg

    def save_cfg(self, quiet=False):
        try:
            cfg = self.collect()
        except ValueError as e:
            messagebox.showerror(APP, str(e)); return None
        with open(CONFIG, "w") as f:
            json.dump(cfg, f, indent=2)
        if not quiet:
            self.set_status("Settings saved")
        return cfg

    def to_args(self, c):
        return argparse.Namespace(
            device=c["device"], width=c["width"], height=c["height"], mjpg=c["mjpg"],
            fps=c["fps"], quality=c["quality"], scale=c["scale"], timestamp=c["timestamp"],
            crop=[c["crop_x"], c["crop_y"], c["crop_w"], c["crop_h"]] if c["crop_on"] else None,
            crop_box=[c["crop_x"], c["crop_y"], c["crop_w"], c["crop_h"]],
            serial_on=c["serial_on"], serial_port=c["serial_port"], serial_baud=c["serial_baud"],
            nmea_port=c["nmea_port"], config_path=CONFIG,
            host=c["host"], port=c["port"],
            user=c["user"] if c["auth"] and c["user"] else None, password=c["password"],
            save_dir=c["save_dir"] if c["save_on"] else None, save_every=c["save_every"],
            verbose=c["verbose"])

    # ---------- UI ----------
    def var(self, key, cfg, kind=tk.StringVar):
        v = kind(value=cfg[key]); self.v[key] = v; return v

    def build(self, cfg):
        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        elif "clam" in style.theme_names():
            style.theme_use("clam")

        top = ttk.Frame(self, padding=6); top.pack(fill="x")
        self.btn_start = ttk.Button(top, text="▶ Start streaming", command=self.start)
        self.btn_start.pack(side="left")
        self.btn_stop = ttk.Button(top, text="■ Stop", command=self.stop, state="disabled")
        self.btn_stop.pack(side="left", padx=4)
        ttk.Button(top, text="Apply (restart)", command=self.apply).pack(side="left", padx=4)
        ttk.Button(top, text="Save settings", command=self.save_cfg).pack(side="left", padx=4)
        ttk.Button(top, text="Open web viewer", command=self.open_browser).pack(side="left", padx=4)
        ttk.Button(top, text="Snapshot…", command=self.snapshot).pack(side="left", padx=4)
        self.lbl_state = tk.Label(top, text="  STOPPED  ", bg="#777", fg="white",
                                  font=("Segoe UI", 10, "bold"))
        self.lbl_state.pack(side="right")

        body = ttk.PanedWindow(self, orient="horizontal"); body.pack(fill="both", expand=True)
        left = ttk.Frame(body, padding=4); body.add(left, weight=0)
        right = ttk.Frame(body, padding=4); body.add(right, weight=1)

        nb = ttk.Notebook(left); nb.pack(fill="both", expand=True)

        # --- Capture tab
        t = ttk.Frame(nb, padding=8); nb.add(t, text="Capture")
        r = 0
        ttk.Label(t, text="Capture device").grid(row=r, column=0, sticky="w")
        self.cb_dev = ttk.Combobox(t, width=8, textvariable=self.var("device", cfg),
                                   values=[str(i) for i in range(10)])
        self.cb_dev.grid(row=r, column=1, sticky="w")
        ttk.Button(t, text="Detect", command=self.detect).grid(row=r, column=2, padx=4); r += 1
        self.lbl_detect = ttk.Label(t, text="", foreground="#555", wraplength=260)
        self.lbl_detect.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Label(t, text="Resolution preset").grid(row=r, column=0, sticky="w", pady=(8, 0))
        self.cb_res = ttk.Combobox(t, width=12, values=RESOLUTIONS, state="readonly")
        self.cb_res.set(f"{cfg['width']}x{cfg['height']}")
        self.cb_res.bind("<<ComboboxSelected>>", self.on_res)
        self.cb_res.grid(row=r, column=1, columnspan=2, sticky="w", pady=(8, 0)); r += 1
        for lbl, key in (("Width", "width"), ("Height", "height")):
            ttk.Label(t, text=lbl).grid(row=r, column=0, sticky="w")
            ttk.Entry(t, width=8, textvariable=self.var(key, cfg)).grid(row=r, column=1, sticky="w"); r += 1
        ttk.Checkbutton(t, text="Request MJPG from card (USB 2.0 / high res)",
                        variable=self.var("mjpg", cfg, tk.BooleanVar)).grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        ttk.Checkbutton(t, text="Crop region (pixels of capture)",
                        variable=self.var("crop_on", cfg, tk.BooleanVar)).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        cf = ttk.Frame(t); cf.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        for i, (lbl, key) in enumerate((("X", "crop_x"), ("Y", "crop_y"), ("W", "crop_w"), ("H", "crop_h"))):
            ttk.Label(cf, text=lbl).grid(row=0, column=i * 2, padx=(0 if i == 0 else 6, 2))
            ttk.Entry(cf, width=6, textvariable=self.var(key, cfg)).grid(row=0, column=i * 2 + 1)
        ttk.Label(t, text="Tip: crop to the radar circle to save bandwidth.",
                  foreground="#555").grid(row=r, column=0, columnspan=3, sticky="w", pady=4)

        # --- Stream tab
        t = ttk.Frame(nb, padding=8); nb.add(t, text="Stream")
        r = 0
        self.scale_row(t, r, "Frame rate (fps)", "fps", cfg, 0.2, 25, 0.2); r += 1
        self.scale_row(t, r, "JPEG quality", "quality", cfg, 10, 100, 1); r += 1
        self.scale_row(t, r, "Scale", "scale", cfg, 0.2, 1.0, 0.05); r += 1
        ttk.Checkbutton(t, text="Overlay UTC timestamp",
                        variable=self.var("timestamp", cfg, tk.BooleanVar)).grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1
        ttk.Label(t, text="Frame rate, quality, scale and timestamp\napply live while streaming.",
                  foreground="#555").grid(row=r, column=0, columnspan=3, sticky="w", pady=6); r += 1
        pf = ttk.LabelFrame(t, text="Bandwidth presets", padding=6)
        pf.grid(row=r, column=0, columnspan=3, sticky="ew", pady=6)
        for i, (name, fps, q, sc) in enumerate((("LAN / fast", 10, 80, 1.0),
                                                 ("Normal", 5, 75, 1.0),
                                                 ("VSAT / slow", 1, 50, 0.6))):
            ttk.Button(pf, text=name, command=lambda f=fps, q=q, s=sc: self.preset(f, q, s)
                       ).grid(row=0, column=i, padx=3)

        # --- Network tab
        t = ttk.Frame(nb, padding=8); nb.add(t, text="Network")
        r = 0
        ttk.Label(t, text="Listen address").grid(row=r, column=0, sticky="w")
        ttk.Combobox(t, width=16, textvariable=self.var("host", cfg),
                     values=["0.0.0.0"] + local_ips() + public_ipv6()).grid(row=r, column=1, sticky="w"); r += 1
        ttk.Label(t, text="0.0.0.0 = all addresses, IPv4 + IPv6", foreground="#555"
                  ).grid(row=r, column=0, columnspan=2, sticky="w"); r += 1
        ttk.Label(t, text="Port").grid(row=r, column=0, sticky="w")
        ttk.Entry(t, width=8, textvariable=self.var("port", cfg)).grid(row=r, column=1, sticky="w"); r += 1
        ttk.Checkbutton(t, text="Require login",
                        variable=self.var("auth", cfg, tk.BooleanVar)).grid(row=r, column=0, columnspan=2, sticky="w", pady=(8, 0)); r += 1
        ttk.Label(t, text="User").grid(row=r, column=0, sticky="w")
        ttk.Entry(t, width=16, textvariable=self.var("user", cfg)).grid(row=r, column=1, sticky="w"); r += 1
        ttk.Label(t, text="Password").grid(row=r, column=0, sticky="w")
        ttk.Entry(t, width=16, show="•", textvariable=self.var("password", cfg)).grid(row=r, column=1, sticky="w"); r += 1
        ttk.Label(t, text="Remote viewers open:", foreground="#555").grid(row=r, column=0, columnspan=2, sticky="w", pady=(10, 0)); r += 1
        self.txt_urls = tk.Text(t, height=7, width=46, relief="flat", bg=self.cget("bg"))
        self.txt_urls.grid(row=r, column=0, columnspan=2, sticky="w"); r += 1
        for k in ("host", "port"):
            self.v[k].trace_add("write", lambda *_: self.show_urls())
        self.show_urls()

        # --- Archive / system tab
        t = ttk.Frame(nb, padding=8); nb.add(t, text="Archive & System")
        r = 0
        ttk.Checkbutton(t, text="Save snapshots to disk",
                        variable=self.var("save_on", cfg, tk.BooleanVar)).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Label(t, text="Folder").grid(row=r, column=0, sticky="w")
        ttk.Entry(t, width=26, textvariable=self.var("save_dir", cfg)).grid(row=r, column=1, sticky="w")
        ttk.Button(t, text="…", width=3, command=self.pick_dir).grid(row=r, column=2); r += 1
        ttk.Label(t, text="Every (seconds)").grid(row=r, column=0, sticky="w")
        ttk.Entry(t, width=8, textvariable=self.var("save_every", cfg)).grid(row=r, column=1, sticky="w"); r += 1
        ttk.Button(t, text="Open archive folder", command=self.open_archive).grid(row=r, column=0, columnspan=2, sticky="w", pady=6); r += 1
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        ttk.Checkbutton(t, text="Start streaming automatically when RadarLink opens",
                        variable=self.var("autostart", cfg, tk.BooleanVar)).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        if sys.platform.startswith("win"):
            ttk.Button(t, text="Run RadarLink when Windows starts", command=self.add_startup
                       ).grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1
        ttk.Checkbutton(t, text="Verbose HTTP log (console)",
                        variable=self.var("verbose", cfg, tk.BooleanVar)).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1

        # --- Serial (radar NMEA data) tab
        t = ttk.Frame(nb, padding=8); nb.add(t, text="Serial")
        r = 0
        ttk.Checkbutton(t, text="Read radar serial data (NMEA)",
                        variable=self.var("serial_on", cfg, tk.BooleanVar)).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Label(t, text="Serial port").grid(row=r, column=0, sticky="w")
        self.cb_port = ttk.Combobox(t, width=10, textvariable=self.var("serial_port", cfg))
        self.cb_port.grid(row=r, column=1, sticky="w")
        ttk.Button(t, text="Find", command=self.find_ports).grid(row=r, column=2, padx=4); r += 1
        self.lbl_ports = ttk.Label(t, text="", foreground="#555", wraplength=260)
        self.lbl_ports.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Label(t, text="Baud rate").grid(row=r, column=0, sticky="w")
        ttk.Combobox(t, width=10, textvariable=self.var("serial_baud", cfg),
                     values=[str(b) for b in rser.BAUD_RATES]).grid(row=r, column=1, sticky="w"); r += 1
        ttk.Label(t, text="NMEA TCP port").grid(row=r, column=0, sticky="w")
        ttk.Entry(t, width=8, textvariable=self.var("nmea_port", cfg)).grid(row=r, column=1, sticky="w"); r += 1
        ttk.Button(t, text="Apply serial settings", command=self.apply_serial
                   ).grid(row=r, column=0, columnspan=3, sticky="w", pady=6); r += 1
        self.lbl_serial = ttk.Label(t, text="", foreground="#333", wraplength=280, justify="left")
        self.lbl_serial.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Label(t, text="Radar output is usually 38400 baud (IEC 61162-2) or 4800 (IEC 61162-1). "
                          "Read-only: nothing is ever sent to the radar. A TCP port change needs Apply (restart).",
                  foreground="#555", wraplength=280, justify="left").grid(row=r, column=0, columnspan=3, sticky="w", pady=6)
        if not rser.HAVE_SERIAL:
            self.lbl_serial.config(text="pyserial is not installed - run install.bat")

        # --- Preview + status (right)
        pv = ttk.LabelFrame(right, text="Preview", padding=2); pv.pack(fill="both", expand=True)
        self.canvas = tk.Label(pv, bg="black", fg="#9f9", text="Not streaming\n\nPress ▶ Start streaming",
                               font=("Segoe UI", 12))
        self.canvas.pack(fill="both", expand=True)
        self.show_preview = tk.BooleanVar(value=True)
        ttk.Checkbutton(right, text="Show preview (untick to save CPU)",
                        variable=self.show_preview).pack(anchor="w")

        sb = ttk.Frame(self, padding=(6, 2)); sb.pack(fill="x", side="bottom")
        self.lbl_stats = ttk.Label(sb, text="")
        self.lbl_stats.pack(side="left")
        self.lbl_msg = ttk.Label(sb, text="Ready", foreground="#555")
        self.lbl_msg.pack(side="right")

    def scale_row(self, parent, r, label, key, cfg, lo, hi, step):
        var = self.var(key, cfg, tk.DoubleVar)
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w")
        val = ttk.Label(parent, width=5)
        val.grid(row=r, column=2)

        def upd(*_):
            try:
                x = round(round(var.get() / step) * step, 2)
            except tk.TclError:
                return
            val.config(text=f"{x:g}")
            self.live_update()
        ttk.Scale(parent, from_=lo, to=hi, variable=var, length=150).grid(row=r, column=1, pady=3)
        var.trace_add("write", upd)        # also fires when the web page changes the value
        upd()

    # ---------- actions ----------
    def set_status(self, msg):
        self.lbl_msg.config(text=msg)

    def on_res(self, _=None):
        w, h = self.cb_res.get().split("x")
        self.v["width"].set(w); self.v["height"].set(h)

    def preset(self, fps, q, sc):
        self.v["fps"].set(fps); self.v["quality"].set(q); self.v["scale"].set(sc)
        self.live_update()

    def live_update(self):
        """Push live-changeable settings into the running grabber."""
        if not self.g:
            return
        try:
            a = self.g.a
            a.fps = max(0.1, float(self.v["fps"].get()))
            a.quality = int(float(self.v["quality"].get()))
            a.scale = max(0.1, round(float(self.v["scale"].get()), 2))
            a.timestamp = bool(self.v["timestamp"].get())
        except (ValueError, tk.TclError):
            pass

    def detect(self):
        self.lbl_detect.config(text="Searching for capture devices…")

        def work():
            found = []
            for i in range(8):
                if self.g and self.g.a.device == i:
                    found.append(f"{i}: in use (streaming)"); continue
                backend = cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY
                cap = cv2.VideoCapture(i, backend)
                if cap.isOpened():
                    ok, f = cap.read()
                    found.append(f"{i}: {f.shape[1]}x{f.shape[0]}" if ok else f"{i}: no signal")
                cap.release()
            txt = "Found → " + ", ".join(found) if found else "No capture devices found"
            self.after(0, lambda: self.lbl_detect.config(text=txt))
            if found:
                self.after(0, lambda: self.cb_dev.config(values=[s.split(":")[0] for s in found]))
        threading.Thread(target=work, daemon=True).start()

    def start(self):
        if self.g:
            return
        cfg = self.save_cfg(quiet=True)
        if not cfg:
            return
        try:
            self.g, self.srv, self.stats = rs.start_server(self.to_args(cfg))
            self.seen_version = 0
        except OSError as e:
            self.g = None
            messagebox.showerror(APP, f"Cannot start server on port {cfg['port']}:\n{e}")
            return
        self.btn_start.config(state="disabled"); self.btn_stop.config(state="normal")
        self.set_status(f"Streaming on port {cfg['port']}")

    def stop(self):
        if not self.g:
            return
        g, srv = self.g, self.srv
        self.g = self.srv = None
        threading.Thread(target=rs.stop_server, args=(g, srv), daemon=True).start()
        self.btn_start.config(state="normal"); self.btn_stop.config(state="disabled")
        self.canvas.config(image="", text="Not streaming\n\nPress ▶ Start streaming")
        self.preview_img = None
        self.set_status("Stopped")

    def apply(self):
        running = self.g is not None
        self.stop()
        if running:
            self.after(1500, self.start)   # give the device/port time to release
        else:
            self.save_cfg()

    def urls(self):
        host = self.v["host"].get()
        port = self.v["port"].get()
        hosts = local_ips() + public_ipv6() if host in ("0.0.0.0", "::", "") else [host.strip("[]")]
        return [f"http://[{h}]:{port}/" if ":" in h else f"http://{h}:{port}/" for h in hosts]

    def show_urls(self):
        self.txt_urls.config(state="normal"); self.txt_urls.delete("1.0", "end")
        self.txt_urls.insert("1.0", "\n".join(self.urls()))
        self.txt_urls.config(state="disabled")

    def open_browser(self):
        import webbrowser
        port = self.v["port"].get()
        webbrowser.open(f"http://127.0.0.1:{port}/")

    def snapshot(self):
        if not self.g or self.g.jpeg is None:
            messagebox.showinfo(APP, "No picture yet - start streaming first."); return
        fn = filedialog.asksaveasfilename(defaultextension=".jpg",
                                          initialfile=time.strftime("radar_%Y%m%d_%H%M%S.jpg"),
                                          filetypes=[("JPEG", "*.jpg")])
        if fn:
            with open(fn, "wb") as f:
                f.write(self.g.jpeg)
            self.set_status(f"Saved {os.path.basename(fn)}")

    def pick_dir(self):
        d = filedialog.askdirectory(initialdir=self.v["save_dir"].get() or HERE)
        if d:
            self.v["save_dir"].set(d)

    def open_archive(self):
        d = self.v["save_dir"].get()
        os.makedirs(d, exist_ok=True)
        if sys.platform.startswith("win"):
            os.startfile(d)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", d])

    def add_startup(self):
        startup = os.path.join(os.environ.get("APPDATA", ""),
                               r"Microsoft\Windows\Start Menu\Programs\Startup")
        exe = sys.executable.replace("python.exe", "pythonw.exe")
        path = os.path.join(startup, "RadarLink.bat")
        try:
            with open(path, "w") as f:
                f.write(f'@echo off\ncd /d "{HERE}"\nstart "" "{exe}" "{os.path.join(HERE, "radarlink_gui.py")}"\n')
        except OSError as e:
            messagebox.showerror(APP, str(e)); return
        self.v["autostart"].set(True); self.save_cfg(quiet=True)
        messagebox.showinfo(APP, "RadarLink will open and start streaming when Windows starts.\n"
                                 f"(To undo, delete {path})")

    def find_ports(self):
        ports = rser.list_ports()
        self.cb_port.config(values=[p for p, _ in ports])
        self.lbl_ports.config(text="Found → " + ", ".join(f"{p} ({d})" for p, d in ports)
                              if ports else "No serial ports found - is the USB-serial adapter plugged in?")
        usb = [p for p, d in ports if "usb" in d.lower()]    # the radar adapter, not Bluetooth etc.
        if usb and not self.v["serial_port"].get():
            self.v["serial_port"].set(usb[0])

    def apply_serial(self):
        cfg = self.save_cfg(quiet=True)
        if not cfg:
            return
        if not self.g:
            self.set_status("Serial settings saved - they apply when streaming starts"); return
        if cfg["nmea_port"] != self.g.a.nmea_port:
            self.apply(); return                      # TCP port change needs a full restart
        try:
            rs.apply_settings(self.g.a, self.g, self.stats["hub"], self.stats,
                              {k: cfg[k] for k in ("serial_on", "serial_port", "serial_baud")})
            self.seen_version = self.stats["version"]
            self.set_status("Serial settings applied")
        except ValueError as e:
            messagebox.showerror(APP, str(e))

    def sync_from_web(self):
        """Settings changed on the web page: copy them into the window."""
        for k, v in rs.current_settings(self.g.a).items():
            if k in self.v:
                self.v[k].set(v)
        self.cb_res.set(f"{self.g.a.width}x{self.g.a.height}")
        self.set_status("Settings changed from the web page")

    def show_serial(self):
        hub = self.stats.get("hub") if self.g and self.stats else None
        if not hub or time.time() - getattr(self, "_serial_t", 0) < 1:
            return
        self._serial_t = time.time()
        st = hub.status()
        if not st["enabled"]:
            txt = "Serial: disabled"
        else:
            targets, _ = hub.state.snapshot_targets()
            txt = (f"Serial {st['port']} @ {st['baud']}: {'CONNECTED' if st['connected'] else 'not connected'}\n"
                   f"{st['sentences']} sentences ({st['bad_checksum']} bad), {st['rate']}/s, "
                   f"{len(targets)} targets\nTypes: {' '.join(st['types']) or '-'}\n"
                   f"NMEA TCP port {st['tcp_port']}: {st['tcp_clients']} clients"
                   + (f"\n{st['error']}" if st['error'] else ""))
        self.lbl_serial.config(text=txt)

    # ---------- periodic update ----------
    def tick(self):
        g = self.g
        if g and self.stats.get("version", 0) != getattr(self, "seen_version", 0):
            self.seen_version = self.stats["version"]
            self.sync_from_web()
        self.show_serial()
        if g:
            ok = g.connected and g.last_frame_time and time.time() - g.last_frame_time < 5
            self.lbl_state.config(text="  LIVE  " if ok else "  NO SIGNAL  ",
                                  bg="#1a7f37" if ok else "#c62828")
            w, h = g.resolution
            age = time.time() - g.last_frame_time if g.last_frame_time else 0
            kb = len(g.jpeg) / 1024 if g.jpeg else 0
            mbps = kb * 8 * g.fps / 1024
            self.lbl_stats.config(text=f"Input {w}x{h} | {g.fps:.1f} fps | frame {kb:.0f} KB "
                                       f"(≈{mbps:.2f} Mbit/s per viewer) | viewers {self.stats['clients']} "
                                       f"| age {age:.1f}s")
            if self.show_preview.get() and g.frame is not None:
                self.draw(g.frame)
        else:
            self.lbl_state.config(text="  STOPPED  ", bg="#777")
            self.lbl_stats.config(text="")
        self.after(200, self.tick)

    def draw(self, frame):
        cw = max(self.canvas.winfo_width(), 100); ch = max(self.canvas.winfo_height(), 100)
        h, w = frame.shape[:2]
        k = min(cw / w, ch / h)
        img = cv2.resize(frame, (max(1, int(w * k)), max(1, int(h * k))), interpolation=cv2.INTER_AREA)
        ok, png = cv2.imencode(".png", img, [cv2.IMWRITE_PNG_COMPRESSION, 0])
        if ok:
            self.preview_img = tk.PhotoImage(data=base64.b64encode(png.tobytes()))
            self.canvas.config(image=self.preview_img, text="")

    def on_close(self):
        if self.g and not messagebox.askyesno(APP, "Streaming is running. Stop and exit?"):
            return
        try:
            cfg = self.collect()
            with open(CONFIG, "w") as f:
                json.dump(cfg, f, indent=2)
        except (ValueError, OSError):
            pass
        if self.g:
            rs.stop_server(self.g, self.srv)
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
