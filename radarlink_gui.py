#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""
RadarLink GUI - configure the capture card, preview the radar picture,
and start/stop streaming to the remote location.
Settings are stored in radarlink_config.json next to this script.
"""
import argparse, base64, json, os, socket, subprocess, sys, threading, time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

import cv2
import radarlink_about as about
import radarlink_control as rctl
import radarlink_overlay as ov
import radarlink_server as rs
import radarlink_serial as rser
import radarlink_vcam as vcam

APP = about.APP_NAME
HERE = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))  # exe: its own folder
CONFIG = os.path.join(HERE, "radarlink_config.json")

DEFAULTS = {
    "device": 0, "width": 1280, "height": 1024, "mjpg": False,
    "fps": 5.0, "quality": 75, "scale": 1.0, "timestamp": True, "tz_offset_h": 5.5, "tz_label": "SLST",
    "vcam_on": False, "vcam_source": "full", "vcam_fps": 10.0, "png_on": False, "png_colours": 16,
    "area_mode": "full", "crop_x": 0, "crop_y": 0, "crop_w": 1024, "crop_h": 1024,
    "circle_cx": 640, "circle_cy": 512, "circle_r": 500, "box_threshold": 3.0,
    "host": "0.0.0.0", "port": 8080, "auth": True, "user": "radar", "password": "changeme",
    "save_on": False, "save_dir": os.path.join(HERE, "radar_log"), "save_every": 60.0,
    "autostart": False, "verbose": False,
    "serial_on": False, "serial_port": "", "serial_baud": 38400, "nmea_port": 10110,
    "range_nm": 6.0, "orientation": "N", "north_corr": 0.0, "rsd_auto": True,
    "vector_min": 6.0, "cpa_nm": 0.5, "tcpa_min": 20.0, "labels": True,
    "burn_overlay": False, "burn_boxes": False,
    "site_name": "Radar site", "site_lat": 0.0, "site_lon": 0.0,
    "control_on": False, "control_port": "", "control_baud": 9600, "control_bytesize": 8,
    "control_parity": "none", "control_stopbits": 1.0, "control_flow": "none",
    "control_line_ending": "CRLF", "control_password": "", "control_idle_min": 30.0,
}
LISTS = {"boxes": [], "control_commands": [], "png_palette": []}          # list settings (not shown as single fields)
RESOLUTIONS = ["640x480", "800x600", "1024x768", "1280x720", "1280x1024",
               "1366x768", "1600x1200", "1920x1080"]
AREA_KEYS = ("area_mode", "crop_x", "crop_y", "crop_w", "crop_h", "circle_cx", "circle_cy", "circle_r",
             "box_threshold")
OVERLAY_KEYS = ("range_nm", "orientation", "north_corr", "rsd_auto", "vector_min", "cpa_nm", "tcpa_min",
                "labels", "burn_overlay", "burn_boxes", "site_name", "site_lat", "site_lon")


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


def photo_image(master, size):
    """Designer photo as a Tk image of about `size` pixels."""
    img = tk.PhotoImage(master=master, data=base64.b64encode(about.photo_png()))
    k = max(1, round(img.width() / size))
    return img.subsample(k, k) if k > 1 else img


class Splash(tk.Toplevel):
    """Designer credit shown for a few seconds at start (click to close)."""

    def __init__(self, master, seconds=3):
        super().__init__(master)
        self.overrideredirect(True)
        self.configure(bg="#0b1f12")
        self.photo = photo_image(self, 128)
        f = tk.Frame(self, bg="#0b1f12", padx=26, pady=20, highlightthickness=2, highlightbackground="#2e7d32")
        f.pack()
        tk.Label(f, text=about.APP_NAME, font=("Segoe UI", 26, "bold"), fg="#9f9", bg="#0b1f12").pack()
        tk.Label(f, text=about.TAGLINE, font=("Segoe UI", 11), fg="#cfe", bg="#0b1f12").pack()
        tk.Label(f, image=self.photo, bg="#0b1f12").pack(pady=12)
        tk.Label(f, text=about.DESIGNED_BY, font=("Segoe UI", 13, "bold"), fg="white", bg="#0b1f12").pack()
        tk.Label(f, text=f"Version {about.VERSION}", font=("Segoe UI", 9), fg="#9c9", bg="#0b1f12").pack(pady=(6, 0))
        tk.Label(f, text=about.COPYRIGHT, font=("Segoe UI", 9), fg="#9c9", bg="#0b1f12").pack()
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        self.geometry(f"+{(self.winfo_screenwidth() - w) // 2}+{(self.winfo_screenheight() - h) // 3}")
        self.attributes("-topmost", True)
        for wdg in [self, f] + list(f.winfo_children()):
            wdg.bind("<Button-1>", lambda _: self.close())
        self.after(int(seconds * 1000), self.close)

    def close(self):
        if self.winfo_exists():
            self.destroy()


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{about.CREDIT} - Radar Capture & Remote Monitoring")
        self.geometry("1200x760")
        self.minsize(950, 640)
        self.g = self.srv = self.stats = None
        self.preview_img = None
        self.v = {}
        cfg = dict(DEFAULTS)
        cfg.update(LISTS)
        cfg.update(self.load_cfg())
        self.lists = {k: list(cfg.get(k) or []) for k in LISTS}
        self.build(cfg)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(300, self.tick)
        Splash(self)
        if cfg["autostart"]:
            self.after(500, self.start)

    # ---------- config ----------
    def load_cfg(self):
        try:
            with open(CONFIG) as f:
                cfg = json.load(f)
        except (OSError, ValueError):
            return {}
        if "area_mode" not in cfg:                       # settings from older versions
            cfg["area_mode"] = "box" if cfg.get("crop_on") else "full"
        return cfg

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
        if cfg["circle_r"] < 8 or cfg["range_nm"] <= 0:
            raise ValueError("Circle radius must be at least 8 and range greater than 0")
        if self.g:                                  # the palette is learned by the running server
            self.lists["png_palette"] = list(self.g.a.png_palette)
        cfg.update({k: list(v) for k, v in self.lists.items()})
        return cfg

    def save_cfg(self, quiet=False):
        try:
            cfg = self.collect()
        except ValueError as e:
            messagebox.showerror(APP, str(e)); return None
        self.write_cfg(cfg)
        if not quiet:
            self.set_status("Settings saved")
        return cfg

    def write_cfg(self, cfg):
        full = self.load_cfg()                 # keep anything this window does not show
        full.update(cfg)
        full["crop_on"] = cfg["area_mode"] == "box"
        tmp = CONFIG + ".tmp"
        with open(tmp, "w") as f:
            json.dump(full, f, indent=2)
        os.replace(tmp, CONFIG)

    def to_args(self, c):
        a = argparse.Namespace(**{k: c[k] for k in DEFAULTS if k not in ("auth", "save_on", "autostart")})
        a.crop = [c["crop_x"], c["crop_y"], c["crop_w"], c["crop_h"]] if c["area_mode"] == "box" else None
        a.crop_box = [c["crop_x"], c["crop_y"], c["crop_w"], c["crop_h"]]
        a.circle = [c["circle_cx"], c["circle_cy"], c["circle_r"]]
        a.boxes = list(c["boxes"])
        a.control_commands = list(c["control_commands"])
        a.png_palette = list(c["png_palette"])
        a.config_path = CONFIG
        a.user = c["user"] if c["auth"] and c["user"] else None
        a.save_dir = c["save_dir"] if c["save_on"] else None
        return a

    # ---------- UI helpers ----------
    def var(self, key, cfg, kind=tk.StringVar):
        v = kind(value=cfg[key]); self.v[key] = v; return v

    def row_entry(self, t, r, label, key, cfg, width=10, **kw):
        ttk.Label(t, text=label).grid(row=r, column=0, sticky="w")
        e = ttk.Entry(t, width=width, textvariable=self.var(key, cfg), **kw)
        e.grid(row=r, column=1, sticky="w", pady=1)
        return e

    def row_combo(self, t, r, label, key, cfg, values, width=10, readonly=True):
        ttk.Label(t, text=label).grid(row=r, column=0, sticky="w")
        cb = ttk.Combobox(t, width=width, textvariable=self.var(key, cfg), values=values,
                          state="readonly" if readonly else "normal")
        cb.grid(row=r, column=1, sticky="w", pady=1)
        return cb

    def check(self, t, r, text, key, cfg, col=0, span=3):
        ttk.Checkbutton(t, text=text, variable=self.var(key, cfg, tk.BooleanVar)
                        ).grid(row=r, column=col, columnspan=span, sticky="w", pady=1)

    def note(self, t, r, text, span=3):
        ttk.Label(t, text=text, foreground="#555", wraplength=300, justify="left"
                  ).grid(row=r, column=0, columnspan=span, sticky="w", pady=4)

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
        tk.Label(top, text=about.CREDIT + "   ", fg="#2e7d32", font=("Segoe UI", 9, "bold")).pack(side="right")

        body = ttk.PanedWindow(self, orient="horizontal"); body.pack(fill="both", expand=True)
        left = ttk.Frame(body, padding=4); body.add(left, weight=0)
        right = ttk.Frame(body, padding=4); body.add(right, weight=1)

        nb = ttk.Notebook(left); nb.pack(fill="both", expand=True)
        self.build_capture(nb, cfg)
        self.build_stream(nb, cfg)
        self.build_network(nb, cfg)
        self.build_system(nb, cfg)
        self.build_serial(nb, cfg)
        self.build_overlay(nb, cfg)
        self.build_control(nb, cfg)
        self.build_about(nb)

        # --- Preview + status (right)
        pv = ttk.LabelFrame(right, text="Preview", padding=2); pv.pack(fill="both", expand=True)
        self.canvas = tk.Label(pv, bg="black", fg="#9f9", text="Not streaming\n\nPress ▶ Start streaming",
                               font=("Segoe UI", 12))
        self.canvas.pack(fill="both", expand=True)
        pr = ttk.Frame(right); pr.pack(fill="x")
        self.show_preview = tk.BooleanVar(value=True)
        ttk.Checkbutton(pr, text="Show preview (untick to save CPU)", variable=self.show_preview).pack(side="left")
        self.preview_overlay = tk.BooleanVar(value=True)
        ttk.Checkbutton(pr, text="Target overlay in preview", variable=self.preview_overlay).pack(side="left", padx=10)

        sb = ttk.Frame(self, padding=(6, 2)); sb.pack(fill="x", side="bottom")
        self.lbl_stats = ttk.Label(sb, text="")
        self.lbl_stats.pack(side="left")
        self.lbl_msg = ttk.Label(sb, text=about.COPYRIGHT, foreground="#555")
        self.lbl_msg.pack(side="right")

    # --- Capture tab
    def build_capture(self, nb, cfg):
        t = ttk.Frame(nb, padding=8); nb.add(t, text="Capture")
        r = 0
        ttk.Label(t, text="Capture device").grid(row=r, column=0, sticky="w")
        self.cb_dev = ttk.Combobox(t, width=8, textvariable=self.var("device", cfg),
                                   values=[str(i) for i in range(10)])
        self.cb_dev.grid(row=r, column=1, sticky="w")
        ttk.Button(t, text="Detect", command=self.detect).grid(row=r, column=2, padx=4); r += 1
        self.lbl_detect = ttk.Label(t, text="", foreground="#555", wraplength=280)
        self.lbl_detect.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Label(t, text="Resolution preset").grid(row=r, column=0, sticky="w", pady=(6, 0))
        self.cb_res = ttk.Combobox(t, width=12, values=RESOLUTIONS, state="readonly")
        self.cb_res.set(f"{cfg['width']}x{cfg['height']}")
        self.cb_res.bind("<<ComboboxSelected>>", self.on_res)
        self.cb_res.grid(row=r, column=1, columnspan=2, sticky="w", pady=(6, 0)); r += 1
        for lbl, key in (("Width", "width"), ("Height", "height")):
            self.row_entry(t, r, lbl, key, cfg, 8); r += 1
        self.check(t, r, "Request MJPG from card (USB 2.0 / high res)", "mjpg", cfg); r += 1
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1

        ttk.Label(t, text="Area sent to viewers", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        af = ttk.Frame(t); af.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        av = self.var("area_mode", cfg)
        for text, val in (("Full picture", "full"), ("Box", "box"), ("Circle", "circle")):
            ttk.Radiobutton(af, text=text, value=val, variable=av).pack(side="left", padx=(0, 8))
        bf = ttk.Frame(t); bf.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Label(bf, text="Box").grid(row=0, column=0, sticky="w")
        for i, (lbl, key) in enumerate((("X", "crop_x"), ("Y", "crop_y"), ("W", "crop_w"), ("H", "crop_h"))):
            ttk.Label(bf, text=lbl).grid(row=0, column=1 + i * 2, padx=(6, 2))
            ttk.Entry(bf, width=5, textvariable=self.var(key, cfg)).grid(row=0, column=2 + i * 2)
        ttk.Label(bf, text="Circle").grid(row=1, column=0, sticky="w", pady=(4, 0))
        for i, (lbl, key) in enumerate((("CX", "circle_cx"), ("CY", "circle_cy"), ("R", "circle_r"))):
            ttk.Label(bf, text=lbl).grid(row=1, column=1 + i * 2, padx=(6, 2), pady=(4, 0))
            ttk.Entry(bf, width=5, textvariable=self.var(key, cfg)).grid(row=1, column=2 + i * 2, pady=(4, 0))
        self.row_entry(t, r, "Data box threshold", "box_threshold", cfg, 6); r += 1
        bb = ttk.Frame(t); bb.grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1
        ttk.Button(bb, text="Apply capture area", command=lambda: self.apply_live(AREA_KEYS, "Capture area")
                   ).pack(side="left")
        ttk.Button(bb, text="Area editor (web)…", command=lambda: self.open_browser("/settings")).pack(side="left", padx=4)
        self.lbl_boxes = ttk.Label(t, text="", foreground="#555", wraplength=300, justify="left")
        self.lbl_boxes.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.show_boxes()
        self.note(t, r, "Circle = only the radar circle is sent (outside black) - least bandwidth. "
                        "Draw the box, circle and data boxes on the picture in the web editor.")

    # --- Stream tab
    def build_stream(self, nb, cfg):
        t = ttk.Frame(nb, padding=8); nb.add(t, text="Stream")
        r = 0
        self.scale_row(t, r, "Frame rate (fps)", "fps", cfg, 0.2, 25, 0.2); r += 1
        self.scale_row(t, r, "JPEG quality", "quality", cfg, 10, 100, 1); r += 1
        self.scale_row(t, r, "Scale", "scale", cfg, 0.2, 1.0, 0.05); r += 1
        self.check(t, r, "Burn the time into the video (VLC, snapshots, virtual camera 'sent')", "timestamp", cfg); r += 1
        tz = ttk.Frame(t); tz.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Label(tz, text="Time zone  UTC +").pack(side="left")
        ttk.Entry(tz, width=5, textvariable=self.var("tz_offset_h", cfg)).pack(side="left", padx=2)
        ttk.Label(tz, text="h  label").pack(side="left")
        ttk.Entry(tz, width=6, textvariable=self.var("tz_label", cfg)).pack(side="left", padx=2)
        ttk.Button(tz, text="Apply", command=lambda: self.apply_live(("tz_offset_h", "tz_label"), "Time zone")
                   ).pack(side="left", padx=4)
        self.note(t, r, "Sri Lanka = 5.5 h, SLST. Frame rate, quality, scale and timestamp apply live while streaming."); r += 1
        pf = ttk.LabelFrame(t, text="Bandwidth presets", padding=6)
        pf.grid(row=r, column=0, columnspan=3, sticky="ew", pady=6)
        for i, (name, fps, q, sc) in enumerate((("LAN / fast", 10, 80, 1.0),
                                                 ("Normal", 5, 75, 1.0),
                                                 ("VSAT / slow", 1, 50, 0.6))):
            ttk.Button(pf, text=name, command=lambda f=fps, q=q, s=sc: self.preset(f, q, s)
                       ).grid(row=0, column=i, padx=3)
        r += 1
        pg = ttk.LabelFrame(t, text="Web live view picture", padding=6)
        pg.grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        ttk.Checkbutton(pg, text="Few-colour PNG (smaller, exact colours)", variable=self.var("png_on", cfg, tk.BooleanVar)
                        ).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(pg, text="Up to").grid(row=1, column=0, sticky="w")
        ttk.Combobox(pg, width=4, textvariable=self.var("png_colours", cfg), state="readonly",
                     values=["4", "8", "16", "32", "64"]).grid(row=1, column=1, sticky="w")
        ttk.Label(pg, text="colours").grid(row=1, column=2, sticky="w")
        bf = ttk.Frame(pg); bf.grid(row=2, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Button(bf, text="Apply", command=lambda: self.apply_live(("png_on", "png_colours"), "Picture format")
                   ).pack(side="left")
        ttk.Button(bf, text="Re-learn colours", command=self.relearn).pack(side="left", padx=4)
        self.lbl_png = ttk.Label(pg, text="", foreground="#333", wraplength=290, justify="left")
        self.lbl_png.grid(row=3, column=0, columnspan=4, sticky="w", pady=(4, 0))
        vf = ttk.LabelFrame(t, text="Virtual camera (for other software on this PC)", padding=6)
        vf.grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        ttk.Checkbutton(vf, text="Output the picture as a virtual camera", variable=self.var("vcam_on", cfg, tk.BooleanVar)
                        ).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(vf, text="Picture").grid(row=1, column=0, sticky="w")
        ttk.Combobox(vf, width=24, textvariable=self.var("vcam_source", cfg), state="readonly",
                     values=list(vcam.SOURCES)).grid(row=1, column=1, columnspan=3, sticky="w")
        ttk.Label(vf, text="Frame rate").grid(row=2, column=0, sticky="w")
        ttk.Entry(vf, width=5, textvariable=self.var("vcam_fps", cfg)).grid(row=2, column=1, sticky="w")
        ttk.Button(vf, text="Apply", command=self.apply_vcam).grid(row=2, column=2, padx=4)
        self.lbl_vcam = ttk.Label(vf, text="", foreground="#333", wraplength=290, justify="left")
        self.lbl_vcam.grid(row=3, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Label(vf, text="full = whole capture picture, like the capture card; sent = the picture sent to "
                           "viewers. In the other software choose the camera \"OBS Virtual Camera\". "
                           "Needs OBS Studio installed.", foreground="#555", wraplength=290, justify="left"
                  ).grid(row=4, column=0, columnspan=4, sticky="w", pady=(4, 0))

    # --- Network tab
    def build_network(self, nb, cfg):
        t = ttk.Frame(nb, padding=8); nb.add(t, text="Network")
        r = 0
        ttk.Label(t, text="Listen address").grid(row=r, column=0, sticky="w")
        ttk.Combobox(t, width=16, textvariable=self.var("host", cfg),
                     values=["0.0.0.0"] + local_ips() + public_ipv6()).grid(row=r, column=1, sticky="w"); r += 1
        self.note(t, r, "0.0.0.0 = all addresses, IPv4 + IPv6"); r += 1
        self.row_entry(t, r, "Port", "port", cfg, 8); r += 1
        self.check(t, r, "Require login", "auth", cfg); r += 1
        self.row_entry(t, r, "User", "user", cfg, 16); r += 1
        self.row_entry(t, r, "Password", "password", cfg, 16, show="•"); r += 1
        ttk.Label(t, text="Remote viewers open:", foreground="#555").grid(row=r, column=0, columnspan=2, sticky="w", pady=(10, 0)); r += 1
        self.txt_urls = tk.Text(t, height=7, width=46, relief="flat", bg=self.cget("bg"))
        self.txt_urls.grid(row=r, column=0, columnspan=2, sticky="w"); r += 1
        for k in ("host", "port"):
            self.v[k].trace_add("write", lambda *_: self.show_urls())
        self.show_urls()

    # --- Archive / system tab
    def build_system(self, nb, cfg):
        t = ttk.Frame(nb, padding=8); nb.add(t, text="System")
        r = 0
        self.check(t, r, "Save snapshots to disk", "save_on", cfg); r += 1
        ttk.Label(t, text="Folder").grid(row=r, column=0, sticky="w")
        ttk.Entry(t, width=26, textvariable=self.var("save_dir", cfg)).grid(row=r, column=1, sticky="w")
        ttk.Button(t, text="…", width=3, command=self.pick_dir).grid(row=r, column=2); r += 1
        self.row_entry(t, r, "Every (seconds)", "save_every", cfg, 8); r += 1
        ttk.Button(t, text="Open archive folder", command=self.open_archive).grid(row=r, column=0, columnspan=2, sticky="w", pady=6); r += 1
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        self.check(t, r, "Start streaming automatically when RadarLink opens", "autostart", cfg); r += 1
        if sys.platform.startswith("win"):
            ttk.Button(t, text="Run RadarLink when Windows starts", command=self.add_startup
                       ).grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1
        self.check(t, r, "Verbose HTTP log (console)", "verbose", cfg); r += 1

    # --- Serial (radar NMEA data) tab
    def build_serial(self, nb, cfg):
        t = ttk.Frame(nb, padding=8); nb.add(t, text="Serial")
        r = 0
        self.check(t, r, "Read radar serial data (NMEA)", "serial_on", cfg); r += 1
        ttk.Label(t, text="Serial port").grid(row=r, column=0, sticky="w")
        self.cb_port = ttk.Combobox(t, width=10, textvariable=self.var("serial_port", cfg))
        self.cb_port.grid(row=r, column=1, sticky="w")
        ttk.Button(t, text="Find", command=self.find_ports).grid(row=r, column=2, padx=4); r += 1
        self.lbl_ports = ttk.Label(t, text="", foreground="#555", wraplength=280)
        self.lbl_ports.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.row_combo(t, r, "Baud rate", "serial_baud", cfg, [str(b) for b in rser.BAUD_RATES], readonly=False); r += 1
        self.row_entry(t, r, "NMEA TCP port", "nmea_port", cfg, 8); r += 1
        ttk.Button(t, text="Apply serial settings", command=self.apply_serial
                   ).grid(row=r, column=0, columnspan=3, sticky="w", pady=6); r += 1
        self.lbl_serial = ttk.Label(t, text="", foreground="#333", wraplength=300, justify="left")
        self.lbl_serial.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.note(t, r, "Radar output is usually 38400 baud (IEC 61162-2) or 4800 (IEC 61162-1). "
                        "Read-only: nothing is ever sent on this port. A TCP port change needs Apply (restart).")
        if not rser.HAVE_SERIAL:
            self.lbl_serial.config(text="pyserial is not installed - run install.bat")

    # --- Overlay & site tab
    def build_overlay(self, nb, cfg):
        t = ttk.Frame(nb, padding=8); nb.add(t, text="Overlay")
        r = 0
        ttk.Label(t, text="Target overlay calibration", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.row_entry(t, r, "Range (NM)", "range_nm", cfg, 8); r += 1
        self.check(t, r, "Follow the radar's range/orientation (RSD)", "rsd_auto", cfg); r += 1
        self.row_combo(t, r, "Orientation", "orientation", cfg, list(ov.ORIENTATIONS), 5); r += 1
        self.note(t, r, "N = North-up, H = Head-up, C = Course-up"); r += 1
        self.row_entry(t, r, "North correction (°)", "north_corr", cfg, 8); r += 1
        self.row_entry(t, r, "Vector length (min)", "vector_min", cfg, 8); r += 1
        self.row_entry(t, r, "Danger CPA < (NM)", "cpa_nm", cfg, 8); r += 1
        self.row_entry(t, r, "and TCPA < (min)", "tcpa_min", cfg, 8); r += 1
        self.check(t, r, "Target labels", "labels", cfg); r += 1
        self.check(t, r, "Burn overlay into the video (VLC, snapshots)", "burn_overlay", cfg); r += 1
        self.check(t, r, "Burn data boxes into the video", "burn_boxes", cfg); r += 1
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        ttk.Label(t, text="Site (for OceanEye)", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.row_entry(t, r, "Site name", "site_name", cfg, 22); r += 1
        self.row_entry(t, r, "Antenna latitude", "site_lat", cfg, 12); r += 1
        self.row_entry(t, r, "Antenna longitude", "site_lon", cfg, 12); r += 1
        ttk.Button(t, text="Apply overlay & site", command=lambda: self.apply_live(OVERLAY_KEYS, "Overlay & site")
                   ).grid(row=r, column=0, columnspan=3, sticky="w", pady=6); r += 1
        self.note(t, r, "The radar circle (Capture tab) sets where the overlay is drawn. "
                        "The overlay is an aid only - not for navigation.")

    # --- Remote control tab
    def build_control(self, nb, cfg):
        t = ttk.Frame(nb, padding=8); nb.add(t, text="Control")
        r = 0
        self.check(t, r, "Use a control output port (to the radar keyboard)", "control_on", cfg); r += 1
        ttk.Label(t, text="Port").grid(row=r, column=0, sticky="w")
        self.cb_cport = ttk.Combobox(t, width=10, textvariable=self.var("control_port", cfg))
        self.cb_cport.grid(row=r, column=1, sticky="w")
        ttk.Button(t, text="Find", command=self.find_ports).grid(row=r, column=2, padx=4); r += 1
        self.row_combo(t, r, "Baud", "control_baud", cfg, [str(b) for b in rser.BAUD_RATES], readonly=False); r += 1
        pf = ttk.Frame(t); pf.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        for i, (lbl, key, vals, w) in enumerate((("Bits", "control_bytesize", ["7", "8"], 3),
                                                  ("Parity", "control_parity", list(rctl.PARITY), 6),
                                                  ("Stop", "control_stopbits", ["1.0", "1.5", "2.0"], 4))):
            ttk.Label(pf, text=lbl).pack(side="left", padx=(0 if i == 0 else 6, 2))
            ttk.Combobox(pf, width=w, textvariable=self.var(key, cfg), values=vals, state="readonly").pack(side="left")
        pf = ttk.Frame(t); pf.grid(row=r, column=0, columnspan=3, sticky="w", pady=2); r += 1
        ttk.Label(pf, text="Flow").pack(side="left", padx=(0, 2))
        ttk.Combobox(pf, width=8, textvariable=self.var("control_flow", cfg), values=["none", "rtscts", "xonxoff"],
                     state="readonly").pack(side="left")
        ttk.Label(pf, text="Line end").pack(side="left", padx=(6, 2))
        ttk.Combobox(pf, width=6, textvariable=self.var("control_line_ending", cfg), values=list(rctl.LINE_ENDINGS),
                     state="readonly").pack(side="left")
        self.row_entry(t, r, "Control password", "control_password", cfg, 16, show="•"); r += 1
        self.row_entry(t, r, "Auto-off after (min)", "control_idle_min", cfg, 6); r += 1
        ttk.Button(t, text="Open / re-open control port", command=self.apply_control
                   ).grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1

        self.remote_var = tk.BooleanVar(value=False)
        self.chk_remote = tk.Checkbutton(t, text="ALLOW REMOTE CONTROL from the web (this session only)",
                                         variable=self.remote_var, command=self.toggle_remote,
                                         fg="#b71c1c", font=("Segoe UI", 9, "bold"))
        self.chk_remote.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1

        ttk.Label(t, text="Commands (only these can be sent remotely)", font=("Segoe UI", 9, "bold")
                  ).grid(row=r, column=0, columnspan=3, sticky="w", pady=(8, 0)); r += 1
        self.tv_cmd = ttk.Treeview(t, columns=("fmt", "data"), height=5, selectmode="browse")
        self.tv_cmd.heading("#0", text="Name"); self.tv_cmd.heading("fmt", text="Format"); self.tv_cmd.heading("data", text="Data")
        self.tv_cmd.column("#0", width=100); self.tv_cmd.column("fmt", width=50); self.tv_cmd.column("data", width=140)
        self.tv_cmd.grid(row=r, column=0, columnspan=3, sticky="ew"); r += 1
        cb = ttk.Frame(t); cb.grid(row=r, column=0, columnspan=3, sticky="w", pady=2); r += 1
        ttk.Button(cb, text="Add", command=self.cmd_add).pack(side="left")
        ttk.Button(cb, text="Edit", command=self.cmd_edit).pack(side="left", padx=3)
        ttk.Button(cb, text="Delete", command=self.cmd_del).pack(side="left")
        ttk.Button(cb, text="Send selected", command=self.cmd_send).pack(side="left", padx=3)
        self.show_commands()

        ttk.Label(t, text="Test terminal (local only)", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=3, sticky="w", pady=(8, 0)); r += 1
        tf = ttk.Frame(t); tf.grid(row=r, column=0, columnspan=3, sticky="ew"); r += 1
        self.term_fmt = tk.StringVar(value="ascii")
        ttk.Combobox(tf, width=5, textvariable=self.term_fmt, values=["ascii", "hex"], state="readonly").pack(side="left")
        self.term_txt = tk.StringVar()
        e = ttk.Entry(tf, width=22, textvariable=self.term_txt); e.pack(side="left", padx=3)
        e.bind("<Return>", lambda _: self.term_send())
        ttk.Button(tf, text="Send", command=self.term_send).pack(side="left")
        self.txt_ctl = tk.Text(t, height=7, width=44, font=("Consolas", 8), state="disabled")
        self.txt_ctl.grid(row=r, column=0, columnspan=3, sticky="ew", pady=4); r += 1
        self.note(t, r, "Remote control also needs: login turned on (Network tab), a control password, "
                        "and the ALLOW switch above. Every command is logged to control_log.csv. "
                        "Never use the radar data port for control.")

    # --- About & help tab
    def build_about(self, nb):
        t = ttk.Frame(nb, padding=8); nb.add(t, text="About")
        self.about_photo = photo_image(self, 110)
        head = ttk.Frame(t); head.pack(fill="x")
        tk.Label(head, image=self.about_photo, bd=1, relief="solid").pack(side="left")
        info = ttk.Frame(head, padding=(10, 0)); info.pack(side="left", fill="x")
        ttk.Label(info, text=f"{about.APP_NAME}  v{about.VERSION}", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        ttk.Label(info, text=about.DESIGNER, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(4, 0))
        ttk.Label(info, text=about.ROLE, foreground="#555").pack(anchor="w")
        for k, v in about.CONTACT:
            ttk.Label(info, text=f"{k}: {v}").pack(anchor="w")
        ttk.Label(t, text=about.COPYRIGHT, foreground="#555").pack(anchor="w", pady=(6, 0))
        bf = ttk.Frame(t); bf.pack(fill="x", pady=4)
        ttk.Button(bf, text="Web help page", command=lambda: self.open_browser("/about")).pack(side="left")
        ttk.Button(bf, text="Show splash", command=lambda: Splash(self, 6)).pack(side="left", padx=4)
        txt = tk.Text(t, wrap="word", height=18, width=44, font=("Segoe UI", 9), relief="flat", bg=self.cget("bg"))
        sc = ttk.Scrollbar(t, command=txt.yview); txt.config(yscrollcommand=sc.set)
        sc.pack(side="right", fill="y"); txt.pack(fill="both", expand=True)
        txt.tag_config("h", font=("Segoe UI", 10, "bold"), foreground="#2e7d32", spacing1=8)
        for title, paras in about.GUIDE:
            txt.insert("end", title + "\n", "h")
            for p in paras:
                txt.insert("end", p + "\n\n")
        txt.insert("end", about.NOT_FOR_NAVIGATION)
        txt.config(state="disabled")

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

    def apply_live(self, keys, what):
        """Apply a group of settings to the running server (validated like the web page)."""
        cfg = self.save_cfg(quiet=True)
        if not cfg:
            return
        if not self.g:
            self.set_status(f"{what} saved - applies when streaming starts"); return
        try:
            rs.apply_settings(self.g.a, self.g, self.stats["hub"], self.stats, {k: cfg[k] for k in keys})
            self.seen_version = self.stats["version"]
            self.set_status(f"{what} applied")
        except ValueError as e:
            messagebox.showerror(APP, str(e))

    def relearn(self):
        if not self.g:
            self.lists["png_palette"] = []; self.save_cfg(quiet=True)
            self.set_status("Colours will be learned when streaming starts"); return
        self.g.a.png_palette = []
        self.set_status("Colours will be learned again from the next picture")

    def show_png(self):
        g = self.g
        if not g:
            self.lbl_png.config(text=""); return
        if not g.a.png_on:
            self.lbl_png.config(text=f"Off - JPEG frame {len(g.clean_jpeg or b'') / 1024:.0f} KB"); return
        jk, pk = len(g.clean_jpeg or b"") / 1024, len(g.png or b"") / 1024
        self.lbl_png.config(text=f"{len(g.a.png_palette)} colours | PNG {pk:.0f} KB vs JPEG {jk:.0f} KB"
                                 + (f" ({100 * pk / jk:.0f}%)" if jk else ""))

    def apply_vcam(self):
        cfg = self.save_cfg(quiet=True)
        if not cfg:
            return
        if not 1 <= cfg["vcam_fps"] <= 30:
            messagebox.showerror(APP, "Virtual camera frame rate must be 1-30"); return
        if not self.g:
            self.set_status("Virtual camera settings saved - they apply when streaming starts"); return
        a, cam = self.g.a, self.stats["vcam"]
        a.vcam_on, a.vcam_source, a.vcam_fps = cfg["vcam_on"], cfg["vcam_source"], cfg["vcam_fps"]
        if cfg["vcam_on"]:
            if not cam.running:
                cam.start_cam()
            self.set_status("Virtual camera on")
        else:
            cam.stop(); self.set_status("Virtual camera off")

    def show_vcam(self):
        cam = self.stats.get("vcam") if self.g and self.stats else None
        if not cam:
            txt = "Not running (start streaming)" if self.v["vcam_on"].get() else "Off"
        else:
            st = cam.status()
            if st["running"]:
                txt = f"ON: '{st['device']}' {st['size'][0]}x{st['size'][1]}"
            elif self.g.a.vcam_on:
                txt = st["error"] or "Starting..."
            else:
                txt = "Off" + (f" - {st['error']}" if not st["available"] else "")
        if not vcam.HAVE_VCAM and not txt.endswith("install.bat)"):
            txt += "\npyvirtualcam is not installed (run install.bat)"
        self.lbl_vcam.config(text=txt)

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
        except (OSError, ValueError) as e:
            self.g = None
            messagebox.showerror(APP, f"Cannot start server on port {cfg['port']}:\n{e}")
            return
        self.remote_var.set(False)
        self.btn_start.config(state="disabled"); self.btn_stop.config(state="normal")
        self.set_status(f"Streaming on port {cfg['port']}")

    def stop(self):
        if not self.g:
            return
        g, srv = self.g, self.srv
        self.g = self.srv = None
        self.remote_var.set(False)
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

    def open_browser(self, path="/"):
        import webbrowser
        if not self.g and path != "/":
            messagebox.showinfo(APP, "Start streaming first - the web pages are served by the running server.")
            return
        webbrowser.open(f"http://127.0.0.1:{self.v['port'].get()}{path}")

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
        if getattr(sys, "frozen", False):                # packaged RadarLink.exe
            cmd = f'start "" "{sys.executable}"'
        else:
            exe = sys.executable.replace("python.exe", "pythonw.exe")
            cmd = f'start "" "{exe}" "{os.path.join(HERE, "radarlink_gui.py")}"'
        path = os.path.join(startup, "RadarLink.bat")
        try:
            with open(path, "w") as f:
                f.write(f'@echo off\ncd /d "{HERE}"\n{cmd}\n')
        except OSError as e:
            messagebox.showerror(APP, str(e)); return
        self.v["autostart"].set(True); self.save_cfg(quiet=True)
        messagebox.showinfo(APP, "RadarLink will open and start streaming when Windows starts.\n"
                                 f"(To undo, delete {path})")

    def find_ports(self):
        ports = rser.list_ports()
        names = [p for p, _ in ports]
        self.cb_port.config(values=names); self.cb_cport.config(values=names)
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

    # ---------- remote control ----------
    def control(self):
        return self.stats.get("control") if self.g and self.stats else None

    def apply_control(self):
        cfg = self.save_cfg(quiet=True)
        if not cfg:
            return
        if cfg["control_on"] and cfg["control_port"] and cfg["control_port"] == cfg["serial_port"] and cfg["serial_on"]:
            messagebox.showerror(APP, "The control port must not be the radar data port."); return
        ctl = self.control()
        if not ctl:
            self.set_status("Control settings saved - they apply when streaming starts"); return
        a = self.g.a
        for k in rs.CONTROL_KEYS + ["control_on"]:
            setattr(a, k, cfg[k])
        if cfg["control_on"]:
            ok = ctl.open(rs.control_cfg(a))
            self.set_status("Control port open" if ok else ctl.error)
        else:
            ctl.close(); self.remote_var.set(False); ctl.remote_enabled = False
            self.set_status("Control port closed")

    def toggle_remote(self):
        ctl = self.control()
        on = self.remote_var.get()
        if on:
            problems = []
            if not ctl or not ctl.is_open:
                problems.append("the control port is not open (streaming must be running)")
            if not (self.v["auth"].get() and self.g and self.g.a.user):
                problems.append("login is off (Network tab, then Apply)")
            if not self.v["control_password"].get():
                problems.append("no control password is set")
            if not self.lists["control_commands"]:
                problems.append("no commands are defined")
            if problems:
                self.remote_var.set(False)
                messagebox.showwarning(APP, "Remote control cannot be allowed:\n- " + "\n- ".join(problems)); return
            self.g.a.control_password = self.v["control_password"].get()
            self.g.a.control_idle_min = float(self.v["control_idle_min"].get() or 30)
        if ctl:
            ctl.set_remote(on)
        self.set_status("Remote control ALLOWED" if on else "Remote control disabled")

    def show_commands(self):
        self.tv_cmd.delete(*self.tv_cmd.get_children())
        for i, c in enumerate(self.lists["control_commands"]):
            self.tv_cmd.insert("", "end", iid=str(i), text=c["name"], values=(c["format"], c["data"]))

    def cmd_dialog(self, c=None):
        c = c or {"name": "", "format": "ascii", "data": ""}
        name = simpledialog.askstring(APP, "Command name (shown on the web buttons):", initialvalue=c["name"], parent=self)
        if not name:
            return None
        fmt = simpledialog.askstring(APP, "Format: ascii or hex", initialvalue=c["format"], parent=self)
        if fmt not in ("ascii", "hex"):
            messagebox.showerror(APP, "Format must be ascii or hex"); return None
        data = simpledialog.askstring(APP, "Data to send (hex e.g. 1B 41 0D; ascii gets the line ending):",
                                      initialvalue=c["data"], parent=self)
        if data is None:
            return None
        return {"name": name.strip(), "format": fmt, "data": data}

    def save_commands(self, cmds):
        try:
            cmds = rctl.validate_commands(cmds)
        except ValueError as e:
            messagebox.showerror(APP, str(e)); return
        self.lists["control_commands"] = cmds
        if self.g:
            self.g.a.control_commands = list(cmds)
        self.save_cfg(quiet=True); self.show_commands()

    def cmd_add(self):
        c = self.cmd_dialog()
        if c:
            self.save_commands(self.lists["control_commands"] + [c])

    def cmd_edit(self):
        sel = self.tv_cmd.selection()
        if sel:
            i = int(sel[0]); cmds = list(self.lists["control_commands"])
            c = self.cmd_dialog(cmds[i])
            if c:
                cmds[i] = c; self.save_commands(cmds)

    def cmd_del(self):
        sel = self.tv_cmd.selection()
        if sel and messagebox.askyesno(APP, "Delete this command?"):
            cmds = list(self.lists["control_commands"]); del cmds[int(sel[0])]; self.save_commands(cmds)

    def cmd_send(self):
        sel = self.tv_cmd.selection()
        if sel:
            c = self.lists["control_commands"][int(sel[0])]
            self.local_send(c["data"], c["format"])

    def term_send(self):
        self.local_send(self.term_txt.get(), self.term_fmt.get())

    def local_send(self, data, fmt):
        ctl = self.control()
        if not ctl or not ctl.is_open:
            messagebox.showinfo(APP, "Open the control port first (streaming must be running)."); return
        try:
            payload = ctl.send_local(data, fmt)
            self.set_status(f"Sent {payload.hex(' ').upper()}")
        except (ValueError, RuntimeError) as e:
            messagebox.showerror(APP, str(e))

    def show_control(self):
        ctl = self.control()
        if time.time() - getattr(self, "_ctl_t", 0) < 1:
            return
        self._ctl_t = time.time()
        if not ctl:
            txt = "Control: not running (start streaming)"
        else:
            st = ctl.status(self.g.a.control_idle_min)
            if self.remote_var.get() and not st["remote_enabled"]:
                self.remote_var.set(False)                       # auto-disabled after idle time
            txt = (f"Port {st['port'] or '-'}: {'OPEN' if st['open'] else 'closed'}"
                   f"{' - ' + st['error'] if st['error'] else ''} | remote "
                   f"{'ALLOWED' if st['remote_enabled'] else 'off'}"
                   + (f" ({st['idle_left_s'] // 60} min left)" if st["idle_left_s"] is not None else "") +
                   "\n-- replies --\n" + "\n".join(f"{x['utc'][11:]} {x['text']}" for x in st["rx"][-6:]) +
                   "\n-- log --\n" + "\n".join(f"{x['utc'][11:]} {x['source']} {x['command']} {x['result']}"
                                                for x in st["log"][-6:]))
        if txt != getattr(self, "_ctl_txt", None):
            self._ctl_txt = txt
            self.txt_ctl.config(state="normal"); self.txt_ctl.delete("1.0", "end")
            self.txt_ctl.insert("1.0", txt); self.txt_ctl.config(state="disabled")

    # ---------- web sync / status ----------
    def show_boxes(self):
        b = self.lists["boxes"]
        self.lbl_boxes.config(text=(f"Data boxes: {len(b)} - " + ", ".join(x.get('label') or x['id'] for x in b))
                              if b else "Data boxes: none (add them in the web area editor)")

    def sync_from_web(self):
        """Settings changed on the web page: copy them into the window."""
        a = self.g.a
        for k, v in rs.current_settings(a).items():
            if k in self.v:
                self.v[k].set(v)
        self.lists["boxes"] = list(a.boxes)
        self.show_boxes()
        self.cb_res.set(f"{a.width}x{a.height}")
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
            rinfo = hub.state.radar_info()
            txt = (f"Serial {st['port']} @ {st['baud']}: {'CONNECTED' if st['connected'] else 'not connected'}\n"
                   f"{st['sentences']} sentences ({st['bad_checksum']} bad), {st['rate']}/s, "
                   f"{len(targets)} targets\nTypes: {' '.join(st['types']) or '-'}\n"
                   f"NMEA TCP port {st['tcp_port']}: {st['tcp_clients']} clients"
                   + (f"\nRadar (RSD): {rinfo.get('range_nm', 0):g} NM {rinfo.get('rotation', '')}-up" if rinfo else "")
                   + (f"\n{st['error']}" if st['error'] else ""))
        self.lbl_serial.config(text=txt)

    # ---------- periodic update ----------
    def tick(self):
        g = self.g
        if g and self.stats.get("version", 0) != getattr(self, "seen_version", 0):
            self.seen_version = self.stats["version"]
            self.sync_from_web()
        self.show_serial()
        self.show_control()
        self.show_vcam()
        self.show_png()
        if g:
            ok = g.connected and g.last_frame_time and time.time() - g.last_frame_time < 5
            self.lbl_state.config(text="  LIVE  " if ok else "  NO SIGNAL  ",
                                  bg="#1a7f37" if ok else "#c62828")
            w, h = g.resolution
            ow, oh = g.out_size
            age = time.time() - g.last_frame_time if g.last_frame_time else 0
            kb = len(g.jpeg) / 1024 if g.jpeg else 0
            mbps = kb * 8 * g.fps / 1024
            self.lbl_stats.config(text=f"Input {w}x{h} → sent {ow}x{oh} | {g.fps:.1f} fps | frame {kb:.0f} KB "
                                       f"(≈{mbps:.2f} Mbit/s per viewer) | viewers {self.stats['clients']} "
                                       f"| age {age:.1f}s")
            if self.show_preview.get() and g.frame is not None:
                frame = g.frame
                hub = self.stats.get("hub")
                if self.preview_overlay.get() and hub and not g.a.burn_overlay and g.out_size[0]:
                    targets, own = hub.state.snapshot_targets()
                    if targets:
                        frame = ov.draw_overlay(frame.copy(), targets, own, g.geometry(), g.a)
                self.draw(frame)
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
            self.write_cfg(self.collect())
        except (ValueError, OSError):
            pass
        if self.g:
            rs.stop_server(self.g, self.srv)
        self.destroy()


if __name__ == "__main__":
    print(f"{about.CREDIT}  v{about.VERSION}\n{about.COPYRIGHT_ASCII}")
    App().mainloop()
