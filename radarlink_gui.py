#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""
RadarLink GUI - configure the capture card, preview the radar picture,
and start/stop streaming to the remote location.
Settings are stored in radarlink_config.json next to this script.
"""
import gc
import argparse, json, os, subprocess, sys, threading, time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog


def cannot_start(e):
    """A part of the program could not be loaded (often: a processor without the functions it needs)."""
    import platform
    if not {"--check-files", "--install-update", "--ai-example"} & set(sys.argv[1:]):
        root = tk.Tk(); root.withdraw()
        messagebox.showerror("RadarLink", "RadarLink cannot start on this PC, because a part of it could not be loaded.\n\n"
                             f"Processor: {platform.processor() or 'unknown'}\nWindows: {platform.version()}\n\n"
                             "RadarLink needs 64-bit Windows 10 or later and a processor with SSE3 (about 2006 or later). If this PC has "
                             "both, the copy may be damaged: copy or install RadarLink again.\n\n"
                             f"Details: {(str(e).strip() or type(e).__name__).splitlines()[-1][:300]}")
    sys.exit(1)


try:
    import cv2
except (ImportError, RuntimeError, OSError) as e:
    cannot_start(e)
import numpy as np
import radarlink_files as rfiles
import radarlink_about as about
import radarlink_addr as raddr
import radarlink_control as rctl
import radarlink_accounts as racc
import radarlink_basic as rbasic
import radarlink_oceaneye as roe
import radarlink_operators as rops
import radarlink_overlay as ov
import radarlink_tls as rtls
import radarlink_record as rrec
import radarlink_release as rrelease
import radarlink_server as rs
import radarlink_serial as rser
import radarlink_sources as rsrc
import radarlink_sourceui as rsrcui
import radarlink_splash as rsplash
import radarlink_marks as rmk
import radarlink_marksui as rmarksui
import radarlink_aiui as raiui
import radarlink_live as rlive
import radarlink_handover as rho
import radarlink_houi as rhoui
import radarlink_layout as rlayout
import radarlink_secui as rsecui
import radarlink_security as rsec
import radarlink_tracks as rtrk
import radarlink_transferui as rtransferui
import radarlink_vcam as vcam
import radarlink_viewui as rviewui

APP = about.APP_NAME
HERE = rfiles.HERE
CONFIG = os.path.join(HERE, "radarlink_config.json")

DEFAULTS = {
    "device": 0, "width": 1280, "height": 1024, "mjpg": False,
    "fps": 5.0, "quality": 75, "scale": 1.0, "timestamp": True, "tz_offset_h": 5.5, "tz_label": "",
    "vcam_on": False, "vcam_source": "full", "vcam_fps": 10.0, "png_on": False, "png_colours": 16,
    "area_mode": "full", "crop_x": 0, "crop_y": 0, "crop_w": 1024, "crop_h": 1024,
    "circle_cx": 640, "circle_cy": 512, "circle_r": 500, "box_threshold": 3.0,
    "host": "0.0.0.0", "port": 8080, "auth": True, "https_on": True,          # HTTPS on for new installations
    "relay_on": False, "relay_host": "", "relay_port": 8700, "relay_key": "", "relay_fp": "",
    "relay_share": False, "link_max": "high", "data_limit_gb": 0.0,
    "ho_on": False, "ho_wait_min": 15, "ho_url": "",
    "rec_on": True, "rec_interval": 30, "rec_max_gb": 5.0, "rec_dir": os.path.join(HERE, "recordings"),
    "autostart": False, "verbose": False, "basic_on": True,
    "serial_on": False, "serial_port": "", "serial_baud": 38400, "nmea_port": 10110,
    "range_nm": 6.0, "orientation": "N", "north_corr": 0.0, "rsd_auto": True,
    "vector_min": 6.0, "cpa_nm": 0.5, "tcpa_min": 20.0, "labels": True,
    "burn_overlay": False, "burn_boxes": False,
    "trk_min_sat": 60, "trk_min_val": 70, "trk_max_kn": 50.0, "trk_coast_s": 30.0, "trk_trail_min": 10.0,
    "alert_pc": "off", "alert_oper": "off", "alert_view": "off",
    "frozen_on": True, "frozen_s": 60, "alarms_to_oceaneye": False, "oe_on": True, "ai_on": False, "ai_min_sure": 50,
    "login_idle_min": 30, "login_max_h": 12, "op_pin": False, "rec_encrypt": False, "short_pw": False,
    "site_name": "Radar site", "site_lat": 0.0, "site_lon": 0.0,
    "control_on": False, "control_port": "", "control_baud": 9600, "control_bytesize": 8,
    "control_parity": "none", "control_stopbits": 1.0, "control_flow": "none",
    "control_line_ending": "CRLF", "control_password": "", "control_idle_min": 30.0,
}
LISTS = {"sources": [], "boxes": [], "ignore_areas": [], "label_fields": list(rmk.LABEL_DEFAULT), "control_commands": [], "png_palette": [], "oe_keys": [], "users": [], "ho_sites": []}          # list settings (not shown as single fields)
RESOLUTIONS = ["640x480", "800x600", "1024x768", "1280x720", "1280x1024",
               "1366x768", "1600x1200", "1920x1080"]
AREA_KEYS = ("area_mode", "crop_x", "crop_y", "crop_w", "crop_h", "circle_cx", "circle_cy", "circle_r",
             "box_threshold")
TRACK_KEYS = ("trk_min_sat", "trk_min_val", "trk_max_kn", "trk_coast_s", "trk_trail_min", "alert_pc", "alert_oper", "alert_view")
OVERLAY_KEYS = ("range_nm", "orientation", "north_corr", "rsd_auto", "vector_min", "cpa_nm", "tcpa_min",
                "labels", "burn_overlay", "burn_boxes", "site_name", "site_lat", "site_lon")


def photo_image(master, size):
    """Designer photo as a Tk image of `size` x `size` pixels."""
    img = cv2.imdecode(np.frombuffer(about.photo_png(), np.uint8), cv2.IMREAD_COLOR)
    return rsplash.tk_image(master, cv2.resize(img, (size, size), interpolation=cv2.INTER_AREA))


def alarm_beep():
    try:
        import winsound
        winsound.Beep(880, 180); winsound.Beep(880, 180)
    except (ImportError, RuntimeError):
        pass


class App(rlayout.LayoutUI, rsrcui.SourceUI, rtransferui.TransferUI, rbasic.BasicScreen, rmarksui.MarksUI, raiui.AIUI, rsecui.SecUI, rhoui.HandoverUI, rviewui.ViewUI, tk.Tk):
    def __init__(self):
        super().__init__()
        gc.disable()                                          # done in tick(), see clean_up()
        self._gc_t = time.time()
        self.g = self.srv = self.stats = None
        self.withdraw()                                       # shown when the opening screen closes
        self.title(f"{about.APP_NAME} - {about.TAGLINE}")
        rsplash.set_icon(self, app_id=None if getattr(sys, "frozen", False) else "RadarLink.Site")
        h = max(600, min(760, self.winfo_screenheight() - 110))                           # also fits 1366 x 768
        self.geometry(f"1200x{h}+{max(0, (self.winfo_screenwidth() - 1200) // 2)}+"
                      f"{max(0, (self.winfo_screenheight() - h - 80) // 2)}")
        self.minsize(1080, 600)
        self.loading = {"settings": False, "window": False, "start": False, "failed": ""}
        self.prog_checked = False
        rsplash.make_folder(HERE)
        self.splash = rsplash.Splash(self, HERE, self.load_steps, self.splash_closed)
        self.operators = rops.OperatorBook(HERE)
        self.preview_img = None
        self.v = {}
        cfg = dict(DEFAULTS)
        cfg.update(LISTS)
        self.new_here = not os.path.exists(CONFIG)            # the first start on this PC
        cfg.update(self.load_cfg())
        if not cfg.get("users") and cfg.get("user"):          # settings from v1: one user, plain password
            pw = cfg.get("password") or racc.DEFAULT_PASSWORD
            try:
                cfg["users"] = [racc.make_user(cfg["user"], pw, "admin", default=pw == racc.DEFAULT_PASSWORD)]
            except ValueError:
                cfg["users"] = []
        self.lists = {k: list(cfg.get(k) or []) for k in LISTS}
        self.source_id = str(cfg.get("source") or "")
        self.check_sources(cfg)
        self.lists["ho_sites"] = rho.saved_sites(self.lists["ho_sites"])   # an incomplete entry must not stop the program
        self.lost_keys = getattr(self, "lost_keys", [])
        self.panel_open = bool(cfg.get("panel_open", True))
        self.init_view(cfg)
        self.site_id = cfg.get("site_id") or roe.new_site_id()      # fixed identity of this site for OceanEye
        self.ai_appr = cfg.get("ai_approved") if isinstance(cfg.get("ai_approved"), dict) else {}   # set only here, by an admin
        self.rec_keys = rsec.keys_from_text(cfg.get("rec_key"))       # recording keys, the present one first
        self.seclog = rsec.SecurityLog.at(os.path.join(HERE, "security_log.csv"))
        self.zoom, self.view_c, self.view = 1.0, None, None   # preview zoom (1 = whole picture), centre, mapping
        self.loading["settings"] = True
        self.splash.pump()
        self.build(cfg)
        self.build_basic()
        self.set_mode("basic" if self.basic_allowed() else "admin")
        self.loading["window"] = True
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(300, self.tick)
        self.will_start = bool(cfg["autostart"] or "--start" in sys.argv)
        if self.will_start:
            self.after(50, self.auto_start)                   # behind the opening screen, never waiting for it
        rrelease.clean_leftovers()
        threading.Thread(target=self.check_program, args=(True,), daemon=True).start()

    # ---------- opening screen ----------
    def load_steps(self):
        """The real start-up steps for the loading bar, and a problem to show (or '')."""
        ld, g = self.loading, self.g
        steps = [("Loading settings", ld["settings"]), ("Checking program files", self.prog_checked),
                 ("Opening the window", ld["window"])]
        if getattr(self, "will_start", True):
            steps += [("Connecting capture device", bool(g and g.connected)),
                      ("Starting stream", bool(g and g.last_frame_time))]
        problem = ld["failed"]
        if g and not g.connected and time.time() - ld["start"] > 5:
            problem = "Capture device not found"
        elif g and g.connected and not g.last_frame_time and time.time() - ld["start"] > 8:
            problem = "No picture from the capture device"
        return steps, problem

    def auto_start(self):
        self.loading["start"] = time.time()
        self.start()
        if not self.g:
            self.loading["failed"] = "Streaming could not start"

    def splash_closed(self):
        self.deiconify(); self.lift()
        if self.lost_keys:
            self.after(800, lambda: messagebox.showwarning(APP, "These settings were protected on another PC and must be "
                       "entered again (an admin, in the settings):\n\n" + "\n".join("- " + rsecui.LOST_NAMES[k] for k in self.lost_keys)
                       + ("\n\nFor encrypted recordings: Recording tab, Enter a recovery key." if "rec_key" in self.lost_keys else "")))
        self.after(100, self.focus_force)
        if self.new_here:
            self.after(400, self.welcome)

    # ---------- config ----------
    def load_cfg(self):
        try:
            with open(CONFIG) as f:
                cfg = json.load(f)
        except (OSError, ValueError):
            return {}
        if "area_mode" not in cfg:                       # settings from older versions
            cfg["area_mode"] = "box" if cfg.get("crop_on") else "full"
        cfg.setdefault("https_on", False)                # older sites keep their setting (new ones start with HTTPS)
        lost = rsec.unprotect_cfg(cfg)                     # keys are protected by Windows for this PC
        if "rec_key" in lost:
            cfg["rec_encrypt"] = False                     # no key here: nothing can be encrypted until one is entered
        self.lost_keys = sorted(set(getattr(self, "lost_keys", [])) | set(lost))   # until entered again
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
            self.lists["ho_sites"] = [dict(s) for s in self.g.a.ho_sites]   # a site may have been paired meanwhile
        cfg.update({k: list(v) for k, v in self.lists.items()})
        self.lists["sources"] = cfg["sources"] = rsrc.remember(self.lists["sources"], self.source_id, cfg)   # they belong to the source in use
        cfg["source"] = self.source_id
        cfg["panel_open"] = self.panel_open
        cfg["view"] = dict(self.view_before or self.view_on)
        cfg["site_id"] = self.site_id
        cfg["ai_approved"] = dict(self.ai_appr)
        cfg["rec_key"] = rsec.keys_to_text(self.rec_keys)
        cfg["rec_encrypt"] = bool(self.var_enc.get()) if hasattr(self, "var_enc") else bool(cfg.get("rec_encrypt"))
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
        old = dict(full)
        full.update(cfg)
        if hasattr(self, "seclog"):
            self.sec_saved(old, full)
        full = rsec.protect_cfg(full)
        full["crop_on"] = cfg["area_mode"] == "box"
        full.pop("user", None); full.pop("password", None)      # v1 plain password - now only hashes are kept
        tmp = CONFIG + ".tmp"
        with open(tmp, "w") as f:
            json.dump(full, f, indent=2)
        os.replace(tmp, CONFIG)

    def to_args(self, c):
        a = argparse.Namespace(**{k: c[k] for k in DEFAULTS if k not in ("auth", "autostart", "basic_on")})
        a.crop = [c["crop_x"], c["crop_y"], c["crop_w"], c["crop_h"]] if c["area_mode"] == "box" else None
        a.crop_box = [c["crop_x"], c["crop_y"], c["crop_w"], c["crop_h"]]
        a.circle = [c["circle_cx"], c["circle_cy"], c["circle_r"]]
        a.boxes = list(c["boxes"])
        a.sources, a.source = [dict(x) for x in c["sources"]], self.source_id
        a.ignore_areas = list(c["ignore_areas"])
        a.label_fields = list(c["label_fields"])
        a.control_commands = list(c["control_commands"])
        a.png_palette = list(c["png_palette"])
        a.oe_keys = list(c["oe_keys"])
        a.ho_sites = [dict(s) for s in c["ho_sites"]]
        a.site_id = self.site_id
        a.ai_approved = dict(self.ai_appr)
        a.rec_keys = list(self.rec_keys)
        a.config_path = CONFIG
        a.users = list(c["users"]) if c["auth"] else []
        a.user = None
        a.operators = self.operators
        return a

    # ---------- UI helpers ----------
    def settings_tab(self, nb, text):
        """A settings tab that scrolls when it is taller than the window (small screens)."""
        outer = ttk.Frame(nb); nb.add(outer, text=text)
        cv = tk.Canvas(outer, highlightthickness=0, bd=0, bg=ttk.Style(self).lookup("TFrame", "background") or self.cget("bg"))
        sb = ttk.Scrollbar(outer, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        inner = ttk.Frame(cv, padding=8)
        cv.create_window(0, 0, window=inner, anchor="nw")

        def fit(_=None):
            w, h = inner.winfo_reqwidth(), inner.winfo_reqheight()
            cv.configure(scrollregion=(0, 0, w, h), width=w)
            need = h > cv.winfo_height() > 1
            if need and not sb.winfo_ismapped():
                sb.pack(side="right", fill="y", before=cv)
            elif not need and sb.winfo_ismapped():
                sb.pack_forget(); cv.yview_moveto(0)
        inner.bind("<Configure>", fit); cv.bind("<Configure>", fit)
        outer.bind("<Enter>", lambda e: setattr(self, "_wheel_tab", (cv, sb)))
        outer.bind("<Leave>", lambda e: setattr(self, "_wheel_tab", None))
        if not getattr(self, "_wheel_bound", False):
            self._wheel_bound = True

            def wheel(e):
                ws = getattr(self, "_wheel_tab", None)
                if ws and ws[1].winfo_ismapped() and str(e.widget).startswith(str(ws[0])):
                    ws[0].yview_scroll(-1 if e.delta > 0 else 1, "units")
            self.bind_all("<MouseWheel>", wheel, add="+")
        return inner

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

    def row_choice(self, t, r, label, key, cfg, names, width=20):
        """A list that shows words and stores the value they stand for. names: {value: words}"""
        var = self.var(key, cfg)
        if var.get() not in names:
            var.set(next(iter(names)))
        ttk.Label(t, text=label).grid(row=r, column=0, sticky="w")
        cb = ttk.Combobox(t, width=width, values=list(names.values()), state="readonly")
        cb.grid(row=r, column=1, columnspan=2, sticky="w", pady=1)
        show = lambda *_: cb.set(names.get(var.get(), ""))
        cb.bind("<<ComboboxSelected>>", lambda _: var.set(list(names)[cb.current()]))
        var.trace_add("write", show); show()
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

        style.configure("Big.TButton", font=("Segoe UI", 11), padding=(9, 8), width=0)
        style.configure("Side.TButton", font=("Segoe UI", 10), padding=(6, 3), width=0)
        mk = lambda text, cmd: ttk.Button(self, text=text, command=cmd)
        W = self.w = {}                                       # every button of the window; where they are: radarlink_layout
        self.btn_start = W["start"] = mk("▶ Start streaming", self.start)
        self.btn_stop = W["stop"] = mk("■ Stop", self.stop); self.btn_stop.config(state="disabled")
        W["apply"] = mk("Apply and restart", self.apply)
        W["save"] = mk("Save settings", self.save_cfg)
        W["web"] = mk("Open web viewer", self.open_browser)
        W["snap"] = mk("Snapshot ▾", self.snapshot_menu)
        self.btn_panel = W["panel"] = mk("", self.toggle_panel)
        W["full"] = mk("⛶ Full screen", lambda: self.toggle_full(True))
        self.lbl_state = W["state"] = tk.Label(self, text="  STOPPED  ", bg="#777", fg="white", font=("Segoe UI", 11, "bold"), pady=6)
        self.lbl_site = W["site"] = ttk.Label(self, text="", font=("Segoe UI", 12, "bold"))
        self.lbl_time = W["time"] = ttk.Label(self, text="", font=("Segoe UI", 10))
        W["addr"] = self.build_address(self)
        self.lbl_stats = W["stats"] = ttk.Label(self, text="", justify="left")
        self.lbl_msg = W["msg"] = ttk.Label(self, text=about.COPYRIGHT, foreground="#555", justify="left")

        self.body = body = ttk.PanedWindow(self, orient="horizontal"); body.pack(fill="both", expand=True)
        self.left = left = ttk.Frame(body, padding=4); body.add(left, weight=0)
        right = self.right = ttk.Frame(body, padding=(4, 2)); body.add(right, weight=1)

        nb = ttk.Notebook(left); nb.pack(fill="both", expand=True)
        for part in (self.build_capture, self.build_stream, self.build_recording, self.build_network,
                     self.build_system, self.build_serial, self.build_overlay, self.build_ai, self.build_oceaneye, self.build_control):
            part(nb, cfg)
            self.splash.pump()                                # keeps the opening screen moving
        self.build_about(nb)

        # --- Preview (right): fills the window; zoom/pan change only this view, never the picture sent
        W["zo"], W["zi"] = mk("−", lambda: self.zoom_by(1 / 1.25)), mk("+", lambda: self.zoom_by(1.25))
        W["fit"] = mk("Fit", self.zoom_fit)
        self.btn_range = W["range"] = mk("Range", self.range_menu)
        W["mark"] = mk("Mark ▾", self.mark_menu)
        self.lbl_zoom = W["zoom"] = ttk.Label(self, text="100%", width=6, anchor="e")
        self.view_buttons()
        self.show_preview = tk.BooleanVar(value=True)
        W["preview"] = ttk.Checkbutton(self, text="Show preview", variable=self.show_preview)
        self.preview_overlay = tk.BooleanVar(value=True)
        W["tip"] = ttk.Label(self, text="Wheel: zoom · Drag: move · Right-click: tracks", foreground="#666")
        self.alarm_bar = tk.Frame(self, bg="#8a1010")
        self.alarm_txt = tk.Label(self.alarm_bar, bg="#8a1010", fg="white", font=("Segoe UI", 10, "bold"),
                                  justify="left", anchor="w")
        self.alarm_txt.pack(side="left", fill="x", expand=True, padx=6, pady=3)
        self.btn_check = ttk.Button(self.alarm_bar, text="Check range ▾", command=self.range_menu)
        ttk.Button(self.alarm_bar, text="✕ Silence", command=self.close_alarms).pack(side="right", padx=4, pady=2)
        self.trk_frame = ttk.Frame(self)
        cols = ("name", "type", "ident", "brg", "dist", "spd", "crs", "cpa", "tcpa", "state", "note")
        self.tv_trk = ttk.Treeview(self.trk_frame, columns=cols, height=4, selectmode="browse")
        self.tv_trk.heading("#0", text="No."); self.tv_trk.column("#0", stretch=False)
        for c, txt in zip(cols, ("Name", "Type", "Identity", "Bearing (°)", "Range (NM)", "Speed (kn)", "Course (°)", "CPA (NM)", "TCPA (min)", "State", "Note")):
            self.tv_trk.heading(c, text=txt); self.tv_trk.column(c, anchor="w")
        self.tv_trk.tag_configure("alarm", foreground="#b36b00"); self.tv_trk.tag_configure("danger", foreground="#c62828")
        tb = self.trk_buttons = ttk.Frame(self.trk_frame)
        for txt, cmd in (("Label…", self.trk_rename), ("✕ Close", lambda: self.view_set("table", False)), ("Reposition", self.trk_reclick),
                         ("Confirm", self.trk_confirm), ("Hand over…", self.ho_offer_sel), ("Delete", self.trk_drop)):
            ttk.Button(tb, text=txt, width=11, command=cmd)
        self.trk_hint = ttk.Label(self, text="", foreground="#b36b00", justify="left")
        self.lbl_ho = ttk.Label(self, text="", foreground="#a85d00", justify="left")
        self._ho_st = None
        self.trk_mode = None                      # None | "add" | "area" | track id to re-click
        self.area_pts = []                        # ignore area being drawn: NM east / north
        self.canvas = tk.Canvas(right, bg="black", highlightthickness=0, cursor="fleur")
        self.canvas.pack(fill="both", expand=True)
        self.init_marks_ui()
        self.canvas.bind("<ButtonPress-3>", self.on_menu)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.cv_img = self.canvas.create_image(0, 0, anchor="nw")
        self.cv_txt = self.canvas.create_text(0, 0, fill="#9f9", font=("Segoe UI", 12), justify="center")
        self.preview_text("Not streaming\n\nPress ▶ Start")
        self.canvas.bind("<MouseWheel>", self.on_wheel)
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<Double-Button-1>", lambda e: None if self.trk_mode == "area" else self.zoom_fit())
        self.canvas.bind("<Configure>", lambda e: self.preview_text())
        self.bind("<F11>", lambda e: self.toggle_full())
        self.bind("<Escape>", lambda e: self.cancel_mode() if self.trk_mode else self.toggle_full(False))
        for k, f in (("<plus>", 1.25), ("<KP_Add>", 1.25), ("<minus>", 0.8), ("<KP_Subtract>", 0.8)):
            self.canvas.bind(k, lambda e, f=f: self.zoom_by(f))
        self.canvas.bind("<Key-0>", lambda e: self.zoom_fit())
        self.show_panel(self.panel_open)

    # ---------- settings panel and preview view ----------
    def show_panel(self, show, keep=False):
        """keep=True hides or shows the panel without changing the admin's own choice."""
        if not keep:
            self.panel_open = show
        panes = self.body.panes()
        if show and str(self.left) not in map(str, panes):
            self.body.insert(0, self.left, weight=0)
        elif not show and str(self.left) in map(str, panes):
            self.body.forget(self.left)
        self.btn_panel.config(text="◀ Hide settings" if show else "⚙ Settings ▶")

    def cancel_mode(self):
        self.trk_mode = None
        self.area_pts = []
        self.marks_cancel()
        self.show_extra("hint", False); self.canvas.config(cursor="fleur")

    def toggle_panel(self):
        self.show_panel(not self.panel_open)

    def preview_text(self, text=None):
        if text is not None:
            self.canvas.itemconfigure(self.cv_txt, text=text, width=max(160, self.canvas.winfo_width() - 16))
            if text:
                self.canvas.itemconfigure(self.cv_img, image="")
        self.canvas.coords(self.cv_txt, self.canvas.winfo_width() // 2, self.canvas.winfo_height() // 2)

    def zoom_fit(self):
        self.zoom, self.view_c = 1.0, None

    def zoom_by(self, f, at=None):
        """Zoom the preview by f, keeping the picture point under 'at' (canvas x, y) in place."""
        if not self.view:
            return
        fw, fh, s, cx, cy, fit = self.view
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        mx, my = at if at else (cw / 2, ch / 2)
        px, py = cx + (mx - cw / 2) / s, cy + (my - ch / 2) / s        # picture point under the mouse
        self.zoom = min(16.0, max(1.0, self.zoom * f))
        s2 = fit * self.zoom
        self.view_c = (px - (mx - cw / 2) / s2, py - (my - ch / 2) / s2)
        self.lbl_zoom.config(text=f"{self.zoom * 100:.0f}%")

    def on_wheel(self, e):
        self.zoom_by(1.25 if e.delta > 0 else 0.8, (e.x, e.y))

    def on_press(self, e):
        self.canvas.focus_set()
        self.dragged = False
        self.drag0 = None if self.mark_press(e) else (e.x, e.y, self.view_c)

    def on_release(self, e):
        if self.mark_release(e):
            return
        if self.trk_mode and not self.dragged:
            pt = self.canvas_to_picture(e.x, e.y)
            if self.trk_mode == "area":
                geom, own = self.tracker._now_geom() if self.tracker else (None, None)
                if pt and geom and len(self.area_pts) < rtrk.MAX_POINTS:
                    self.area_pts.append(rtrk.px_to_en(pt[0], pt[1], geom, own))
                return
            mode, self.trk_mode = self.trk_mode, None
            self.show_extra("hint", False); self.canvas.config(cursor="fleur")
            if not pt:
                self.set_status("That point is outside the picture")
            if pt:
                self.trk_do(lambda t: self.trk_new(t, pt) if mode == "add"
                            else t.move(mode, pt[0], pt[1], who="radar PC"))

    # ---------- manual tracks (the radar PC operator) ----------
    @property
    def tracker(self):
        return self.g.tracker if self.g else None

    def trk_do(self, fn):
        if not self.tracker:
            messagebox.showinfo(APP, "Start streaming first."); return
        try:
            return fn(self.tracker)
        except ValueError as e:
            messagebox.showerror(APP, str(e))
        finally:
            self._trk_ver = -1

    def trk_new(self, tracker, pt):
        """The track starts at once, where the echo was clicked; then it can be labelled."""
        tid = tracker.add(pt[0], pt[1], who="radar PC", operator=rops.public(self.operators.duty))
        self._trk_ver = -1
        self.mark_form(tid, new=True)
        return tid

    def trk_near(self, x, y):
        """Track under the mouse (within 15 screen pixels)."""
        if not self.tracker or not self.view:
            return None
        s, cx, cy = self.view[2], self.view[3], self.view[4]
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        best = None
        for t in self.g.track_list():
            d = ((cw / 2 + (t["x"] - cx) * s - x) ** 2 + (ch / 2 + (t["y"] - cy) * s - y) ** 2) ** 0.5
            if d < 15 and (best is None or d < best[0]):
                best = (d, t)
        return best[1] if best else None

    # ---------- range (entered by the operator when the radar does not send it) ----------
    RANGES = (0.125, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 32, 36, 48, 64, 72, 96)

    def range_menu(self):
        if not self.g or not self.g.out_size[0]:
            messagebox.showinfo(APP, "There is no radar picture yet."); return
        geom = self.g.geometry()
        now, m = geom["range_nm"], tk.Menu(self, tearoff=0, font=("Segoe UI", 12))
        if self.tracker and self.tracker.held:
            m.add_command(label=f"{now:g} NM is correct", command=lambda: self.trk_do(lambda k: k.range_ok("radar PC")))
            m.add_separator()
        if geom.get("range_source") == "RSD":
            m.add_command(label=f"{now:g} NM, sent by the radar", state="disabled")
        else:
            for i, nm in enumerate(self.RANGES):
                m.add_command(label=("● " if abs(nm - now) < 0.001 else "    ") + f"{nm:g} NM", columnbreak=i == 10,
                              command=lambda nm=nm: self.range_set(nm))
            m.add_separator()
            m.add_command(label="    Other…", command=self.range_other)
        x, y = self.winfo_pointerxy()
        m.tk_popup(x, y)

    def range_other(self):
        nm = simpledialog.askfloat(APP, "Present radar range (NM):", parent=self, minvalue=0.05, maxvalue=120)
        if nm:
            self.range_set(nm)

    def range_set(self, nm):
        if not self.g:
            return
        try:
            rs.set_range(self.g.a, self.g, self.stats["hub"], self.stats, nm, "radar PC")
        except ValueError as e:
            messagebox.showerror(APP, str(e)); return
        self.v["range_nm"].set(nm)
        self.seen_version = self.stats["version"]
        self.set_status(f"Range set to {nm:g} NM")

    def show_range(self):
        g = self.g
        geom = g.geometry() if g and g.out_size[0] else None
        text = "Range ▾" if not geom else f"Range {geom['range_nm']:g} NM" + (" (radar)" if geom.get("range_source") == "RSD" else " ▾")
        if g and g.tracker and g.tracker.held:               # tracks wait for the range; also seen while alerts are off
            text = "⚠ " + text
        if self.btn_range.cget("text") != text:
            self.btn_range.config(text=text)

    # ---------- ignore areas (admin) ----------
    def area_draw(self):
        if not self.tracker or self.g.clean_frame is None:
            messagebox.showinfo(APP, "Start streaming first: the area is drawn on the radar picture."); return
        if len(self.lists["ignore_areas"]) >= rtrk.MAX_AREAS:
            messagebox.showinfo(APP, f"At most {rtrk.MAX_AREAS} areas to ignore."); return
        self.trk_mode, self.area_pts = "area", []
        self.trk_hint.config(text="Click the corners of the area, then right-click to finish (Esc: cancel)", font=("Segoe UI", 10, "bold"))
        self.show_extra("hint", True)
        self.canvas.config(cursor="crosshair")

    def area_finish(self):
        pts = self.area_pts
        self.cancel_mode()
        if len(pts) < 3:
            messagebox.showinfo(APP, "An area needs at least 3 corners."); return
        name = simpledialog.askstring(APP, "Name of the area to ignore:", initialvalue=f"Area {len(self.lists['ignore_areas']) + 1}", parent=self)
        if name is not None:
            self.area_save(self.lists["ignore_areas"] + [{"name": name, "pts": pts}])

    def area_delete(self):
        sel = self.lb_areas.curselection()
        if not sel:
            messagebox.showinfo(APP, "Select an area in the list first."); return
        areas = list(self.lists["ignore_areas"])
        if messagebox.askyesno(APP, f"Delete the area '{areas[sel[0]]['name']}'?"):
            del areas[sel[0]]
            self.area_save(areas)

    def area_black(self):
        sel = self.lb_areas.curselection()
        if not sel:
            messagebox.showinfo(APP, "Select an area in the list first."); return
        areas = [dict(a) for a in self.lists["ignore_areas"]]
        a = areas[sel[0]]
        if a.pop("black", False) is False:
            if not messagebox.askyesno(APP, f"Black out the area '{a['name']}' in the radar picture?\n\nNobody will see echoes inside it: not on any "
                                            "screen, in recordings or in OceanEye. Recordings made meanwhile cannot show them later.\n\n"
                                            "The area moves when the range set in RadarLink is wrong.", icon="warning"):
                return
            a["black"] = True
        self.area_save(areas)
        self.lb_areas.selection_set(sel[0])

    def area_save(self, areas):
        try:
            self.lists["ignore_areas"] = rtrk.validate_areas(areas)
        except ValueError as e:
            messagebox.showerror(APP, str(e)); return
        self.show_areas()
        self.apply_live(("ignore_areas",), "Areas to ignore")

    def show_areas(self):
        self.lb_areas.delete(0, "end")
        for a in self.lists["ignore_areas"]:
            self.lb_areas.insert("end", f"{a['name']}  ({len(a['pts'])} corners)" + ("  - blacked out" if a.get("black") else ""))

    def draw_admin_areas(self, frame):
        """The ignore areas and the one being drawn, on the admin's own preview only."""
        if self.mode != "admin" or self.full or not (self.lists["ignore_areas"] or self.area_pts):
            return frame
        geom, own = self.tracker._now_geom()
        if not geom:
            return frame
        frame = rtrk.draw_areas(frame.copy(), self.lists["ignore_areas"], geom, own)
        pts = [tuple(int(v) for v in rtrk.en_to_px(e, n, geom, own)) for e, n in self.area_pts]
        for i, p in enumerate(pts):
            cv2.circle(frame, p, 4, (255, 255, 255), -1)
            if i:
                cv2.line(frame, pts[i - 1], p, (255, 255, 255), 1, cv2.LINE_AA)
        return frame

    def on_menu(self, e):
        if not self.tracker:
            return
        if self.trk_mode == "area":
            self.area_finish(); return
        if self.trk_mode in ("shape", "corners"):
            self.mark_done(); return
        pt = self.canvas_to_picture(e.x, e.y)
        m = tk.Menu(self, tearoff=0)
        t = self.trk_near(e.x, e.y)
        hx = None if t else self.ho_near(e.x, e.y)
        if hx:
            self.ho_menu(m, hx, pt)
            m.tk_popup(e.x_root, e.y_root)
            return
        sugg = None if t else self.ai_near(e.x, e.y)
        if sugg:
            self.ai_menu(m, sugg)
            m.tk_popup(e.x_root, e.y_root)
            return
        mark = None if t else self.mark_near(e.x, e.y)
        if mark:
            self.add_mark_menu(m, mark)
            m.add_separator()
        if t:
            m.add_command(label=f"{t['id']} {t['name']} ({rtrk.state_text(t)})", state="disabled")
            m.add_command(label="Label…", command=lambda: self.trk_rename(t["id"]))
            m.add_command(label="Reposition (then click where it is)", command=lambda: self.trk_reclick(t["id"]))
            if t["state"] != "tracking":
                m.add_command(label="Confirm", command=lambda: self.trk_do(lambda k: k.confirm(t["id"], "radar PC")))
            self.ho_track_menu(m, t)
            m.add_command(label="Delete track", command=lambda: self.trk_drop(t["id"]))
        elif pt:
            m.add_command(label="New track here…", command=lambda: self.trk_do(
                lambda k: self.trk_new(k, pt)))
            for a in self.g.track_list():
                if a["state"] != "tracking":
                    m.add_command(label=f"Move {a['id']} {a['name']} here",
                                  command=lambda a=a: self.trk_do(lambda k: k.move(a["id"], pt[0], pt[1], "radar PC")))
        else:
            return
        m.tk_popup(e.x_root, e.y_root)

    def trk_selected(self, tid=None):
        if tid:
            return tid
        sel = self.tv_trk.selection()
        if not sel:
            messagebox.showinfo(APP, "Select a track in the list first."); return None
        return sel[0]

    def trk_rename(self, tid=None):
        tid = self.trk_selected(tid)
        if tid:
            self.mark_form(tid)

    def trk_reclick(self, tid=None):
        tid = self.trk_selected(tid)
        g = self.known(tid)
        if g and "kind" in g:                                # a group: draw it again, starting from its present shape
            self.shape_start(tid, {k: g[k] for k in ("x", "y", "a", "b", "ang")})
        elif tid:
            self.cancel_mode()
            self.trk_mode = tid
            self.trk_hint.config(text=f"Click where {tid} is now (Esc cancels)")
            if not self.full:
                self.show_extra("hint", True)
            self.canvas.config(cursor="crosshair")

    def trk_confirm(self):
        tid = self.trk_selected()
        if tid:
            self.trk_do(lambda k: k.confirm(tid, "radar PC"))

    def trk_drop(self, tid=None):
        tid = self.trk_selected(tid)
        if tid and messagebox.askyesno(APP, f"Drop {'group' if tid[0] == 'G' else 'track'} {tid}?"):
            self.trk_do(lambda k: k.drop(tid, "radar PC"))

    def trk_silence(self):
        self.trk_do(lambda k: k.silence("radar PC"))

    def show_tracks(self):
        """Track list, alarm bar and alarm sound."""
        trk = self.tracker
        if not trk:
            self.show_extra("alarm", False); self.show_extra("table", False); self.show_extra("ho", False); self.btn_table.config(text="Tracks"); return
        if getattr(self, "_trk_ver", None) != trk.version or time.time() - getattr(self, "_trk_t", 0) > 2:
            self._trk_ver, self._trk_t = trk.version, time.time()
            tracks, groups = self.g.track_list(trail=False), self.g.marks(trail=False)["groups"]
            alarms = self.open_alarms(trk.snapshot()[1]) if self.alert_msg else []
            n = len(tracks) + len(groups)
            self.btn_table.config(text=f"Tracks ({n})" if n else "Tracks")
            f = lambda v, d=1: "-" if v is None else f"{v:.{d}f}"
            sel = self.tv_trk.selection()
            self.tv_trk.delete(*self.tv_trk.get_children())
            parent = {i: g["id"] for g in groups[::-1] for i in g["tracks"]}
            for t in groups + tracks:
                tag = "alarm" if t["state"] != "tracking" else "danger" if t["danger"] else ""
                note = ", ".join(v for v in (((rmk.targets_text(t) + (" targets" if t["count"] else "")) if "kind" in t else ""), t["note"]) if v)
                self.tv_trk.insert(parent.get(t["id"], ""), "end", iid=t["id"], text=t["id"], open=True, tags=(tag,), values=(
                    t["name"], rmk.TYPES[t["type"]], rmk.IDENTITIES[t["identity"]], f(t["brg"]), f(t["dist"], 2), f(t["spd"]), f(t["crs"]), f(t["cpa"], 2),
                    f(t["tcpa"]), rtrk.state_text(t), note))
            if sel and self.tv_trk.exists(sel[0]):
                self.tv_trk.selection_set(sel[0])
            hot = self.ho_text(self._ho_st)
            self.lbl_ho.config(text=hot)
            self.show_extra("ho", hot)
            self.show_extra("table", bool(tracks or groups) and self.view_on["table"])
            if alarms:
                lines = rtrk.alarm_lines(alarms)
                self.alarm_txt.config(text="\n".join(lines[:5] + ([f"and {len(lines) - 5} more"] if len(lines) > 5 else [])))
                ring = any(a["active"] and not a["acked"] for a in alarms)
                for w in (self.alarm_bar, self.alarm_txt):
                    w.config(bg="#8a1010" if ring else "#7a5a10")
                if trk.held and not self.btn_check.winfo_manager():
                    self.btn_check.pack(side="left" if self.side else "right", padx=4, pady=2)
                elif not trk.held:
                    self.btn_check.pack_forget()
            self.show_extra("alarm", alarms)
            self._ring = self.alert_snd and any(a["active"] and not a["acked"] for a in alarms)
        if getattr(self, "_ring", False) and time.time() - getattr(self, "_beep_t", 0) > 2.5:
            self._beep_t = time.time()
            threading.Thread(target=alarm_beep, daemon=True).start()

    def on_drag(self, e):
        if self.mark_drag(e):
            return
        if not self.view or not getattr(self, "drag0", None):
            return
        if abs(e.x - self.drag0[0]) + abs(e.y - self.drag0[1]) > 4:
            self.dragged = True
        x0, y0, c0 = self.drag0
        fw, fh, s, cx, cy, _ = self.view
        c0 = c0 or (cx, cy)
        self.view_c = (c0[0] - (e.x - x0) / s, c0[1] - (e.y - y0) / s)

    def canvas_to_picture(self, x, y):
        """Canvas point -> picture pixel (for clicking echoes later); None outside the picture."""
        if not self.view:
            return None
        fw, fh, s, cx, cy, _ = self.view
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        px, py = cx + (x - cw / 2) / s, cy + (y - ch / 2) / s
        return (px, py) if 0 <= px < fw and 0 <= py < fh else None

    # --- Capture tab
    def build_capture(self, nb, cfg):
        t = self.settings_tab(nb, "Capture")
        r = self.build_sources(t, 0)
        ttk.Label(t, text="Capture device").grid(row=r, column=0, sticky="w")
        self.cb_dev = ttk.Combobox(t, width=8, textvariable=self.var("device", cfg),
                                   values=[str(i) for i in range(10)])
        self.cb_dev.grid(row=r, column=1, sticky="w")
        ttk.Button(t, text="Search", command=self.detect).grid(row=r, column=2, padx=4); r += 1
        self.lbl_detect = ttk.Label(t, text="", foreground="#555", wraplength=280)
        self.lbl_detect.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Label(t, text="Resolution").grid(row=r, column=0, sticky="w", pady=(6, 0))
        self.cb_res = ttk.Combobox(t, width=12, values=RESOLUTIONS, state="readonly")
        self.cb_res.set(f"{cfg['width']}x{cfg['height']}")
        self.cb_res.bind("<<ComboboxSelected>>", self.on_res)
        self.cb_res.grid(row=r, column=1, columnspan=2, sticky="w", pady=(6, 0)); r += 1
        for lbl, key in (("Width", "width"), ("Height", "height")):
            self.row_entry(t, r, lbl, key, cfg, 8); r += 1
        self.check(t, r, "MJPG mode (USB 2.0 capture devices at high resolution)", "mjpg", cfg); r += 1
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1

        ttk.Label(t, text="Picture area sent to viewers", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        af = ttk.Frame(t); af.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        av = self.var("area_mode", cfg)
        for text, val in (("Full picture", "full"), ("Rectangle", "box"), ("Radar circle", "circle")):
            ttk.Radiobutton(af, text=text, value=val, variable=av).pack(side="left", padx=(0, 8))
        bf = ttk.Frame(t); bf.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Label(bf, text="Rectangle").grid(row=0, column=0, sticky="w")
        for i, (lbl, key) in enumerate((("X", "crop_x"), ("Y", "crop_y"), ("W", "crop_w"), ("H", "crop_h"))):
            ttk.Label(bf, text=lbl).grid(row=0, column=1 + i * 2, padx=(6, 2))
            ttk.Entry(bf, width=5, textvariable=self.var(key, cfg)).grid(row=0, column=2 + i * 2)
        ttk.Label(bf, text="Radar circle").grid(row=1, column=0, sticky="w", pady=(4, 0))
        for i, (lbl, key) in enumerate((("CX", "circle_cx"), ("CY", "circle_cy"), ("R", "circle_r"))):
            ttk.Label(bf, text=lbl).grid(row=1, column=1 + i * 2, padx=(6, 2), pady=(4, 0))
            ttk.Entry(bf, width=5, textvariable=self.var(key, cfg)).grid(row=1, column=2 + i * 2, pady=(4, 0))
        self.row_entry(t, r, "Data box sensitivity", "box_threshold", cfg, 6); r += 1
        bb = ttk.Frame(t); bb.grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1
        ttk.Button(bb, text="Apply picture area", command=lambda: self.apply_live(AREA_KEYS, "Picture area")
                   ).pack(side="left")
        ttk.Button(bb, text="Draw on the web page…", command=lambda: self.open_browser("/settings")).pack(side="left", padx=4)
        self.lbl_boxes = ttk.Label(t, text="", foreground="#555", wraplength=300, justify="left")
        self.lbl_boxes.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.show_boxes()
        self.note(t, r, "All values in pixels (W: width, H: height, CX and CY: centre, R: radius). Radar circle sends only the round picture "
                        "and needs the least data. The areas can also be drawn on the web Settings page."); r += 1
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        self.check(t, r, "Warn when the radar picture stops changing", "frozen_on", cfg); r += 1
        self.row_entry(t, r, "After (seconds, 10 to 3600)", "frozen_s", cfg, 6)
        ttk.Button(t, text="Apply", command=lambda: self.apply_live(("frozen_on", "frozen_s"), "Picture warning")).grid(row=r, column=2, sticky="w")

    # --- Stream tab
    def build_stream(self, nb, cfg):
        t = self.settings_tab(nb, "Stream")
        r = 0
        self.scale_row(t, r, "Frame rate (fps)", "fps", cfg, 0.2, 25, 0.2); r += 1
        self.scale_row(t, r, "Picture quality (JPEG)", "quality", cfg, 10, 100, 1); r += 1
        self.scale_row(t, r, "Picture size (0.2 to 1)", "scale", cfg, 0.2, 1.0, 0.05); r += 1
        self.check(t, r, "Show time on video (VLC, recordings and other software)", "timestamp", cfg); r += 1
        tz = ttk.Frame(t); tz.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Label(tz, text="Time zone: UTC +").pack(side="left")
        ttk.Entry(tz, width=5, textvariable=self.var("tz_offset_h", cfg)).pack(side="left", padx=2)
        ttk.Label(tz, text="h  label").pack(side="left")
        ttk.Entry(tz, width=6, textvariable=self.var("tz_label", cfg)).pack(side="left", padx=2)
        ttk.Button(tz, text="Apply", command=lambda: self.apply_live(("tz_offset_h", "tz_label"), "Time zone")
                   ).pack(side="left", padx=4)
        self.note(t, r, "Sri Lanka: 5.5. The label is optional and is shown after the time. Frame rate, quality, size and time change at once "
                        "while streaming."); r += 1
        pf = ttk.LabelFrame(t, text="Presets", padding=6)
        pf.grid(row=r, column=0, columnspan=3, sticky="ew", pady=6)
        for i, (name, fps, q, sc) in enumerate((("Local network", 10, 80, 1.0),
                                                 ("Standard", 5, 75, 1.0),
                                                 ("Satellite link", 1, 50, 0.6))):
            ttk.Button(pf, text=name, command=lambda f=fps, q=q, s=sc: self.preset(f, q, s)
                       ).grid(row=0, column=i, padx=3)
        r += 1
        pg = ttk.LabelFrame(t, text="High-clarity picture for the web", padding=6)
        pg.grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        ttk.Checkbutton(pg, text="High-clarity picture (PNG)", variable=self.var("png_on", cfg, tk.BooleanVar)
                        ).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(pg, text="Up to").grid(row=1, column=0, sticky="w")
        ttk.Combobox(pg, width=4, textvariable=self.var("png_colours", cfg), state="readonly",
                     values=["4", "8", "16", "32", "64"]).grid(row=1, column=1, sticky="w")
        ttk.Label(pg, text="colours").grid(row=1, column=2, sticky="w")
        bf = ttk.Frame(pg); bf.grid(row=2, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Button(bf, text="Apply", command=lambda: self.apply_live(("png_on", "png_colours"), "Picture format")
                   ).pack(side="left")
        ttk.Button(bf, text="Refresh colours", command=self.relearn).pack(side="left", padx=4)
        self.lbl_png = ttk.Label(pg, text="", foreground="#333", wraplength=290, justify="left")
        self.lbl_png.grid(row=3, column=0, columnspan=4, sticky="w", pady=(4, 0))
        vf = ttk.LabelFrame(t, text="Virtual camera", padding=6)
        vf.grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        ttk.Checkbutton(vf, text="Offer the picture to other software on this PC", variable=self.var("vcam_on", cfg, tk.BooleanVar)
                        ).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(vf, text="Picture").grid(row=1, column=0, sticky="w")
        ttk.Combobox(vf, width=24, textvariable=self.var("vcam_source", cfg), state="readonly",
                     values=list(vcam.SOURCES)).grid(row=1, column=1, columnspan=3, sticky="w")
        ttk.Label(vf, text="Frame rate").grid(row=2, column=0, sticky="w")
        ttk.Entry(vf, width=5, textvariable=self.var("vcam_fps", cfg)).grid(row=2, column=1, sticky="w")
        ttk.Button(vf, text="Apply", command=self.apply_vcam).grid(row=2, column=2, padx=4)
        self.lbl_vcam = ttk.Label(vf, text="", foreground="#333", wraplength=290, justify="left")
        self.lbl_vcam.grid(row=3, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Label(vf, text="Full: the whole captured picture. Sent: the picture sent to viewers. "
                           "In the other software choose the camera \"OBS Virtual Camera\". "
                           "Needs OBS Studio installed.", foreground="#555", wraplength=290, justify="left"
                  ).grid(row=4, column=0, columnspan=4, sticky="w", pady=(4, 0))

    # --- Network tab
    def build_network(self, nb, cfg):
        t = self.settings_tab(nb, "Network")
        r = 0
        ttk.Label(t, text="Listen address").grid(row=r, column=0, sticky="w")
        ttk.Combobox(t, width=16, textvariable=self.var("host", cfg),
                     values=["0.0.0.0"] + self.addr[0] + self.addr[1]).grid(row=r, column=1, sticky="w"); r += 1
        self.note(t, r, "0.0.0.0 = all addresses, IPv4 + IPv6"); r += 1
        self.row_entry(t, r, "Port", "port", cfg, 8); r += 1
        self.check(t, r, "Require sign-in (users below)", "auth", cfg); r += 1
        self.tv_users = ttk.Treeview(t, columns=("role",), height=4, selectmode="browse")
        self.tv_users.heading("#0", text="User"); self.tv_users.column("#0", width=150, stretch=False)
        self.tv_users.heading("role", text="Role"); self.tv_users.column("role", width=150, stretch=False)
        self.tv_users.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        bf = ttk.Frame(t); bf.grid(row=r, column=0, columnspan=3, sticky="w", pady=2); r += 1
        ttk.Button(bf, text="Add user…", command=self.user_add).pack(side="left")
        ttk.Button(bf, text="Password…", command=self.user_password).pack(side="left", padx=3)
        ttk.Button(bf, text="Role…", command=self.user_role).pack(side="left")
        ttk.Button(bf, text="Delete", command=self.user_delete).pack(side="left", padx=3)
        self.lbl_users = ttk.Label(t, text="", foreground="#a33", wraplength=320, justify="left")
        self.lbl_users.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.note(t, r, "Viewer: live picture, playback and export. Operator: also tracks, alerts and remote control. "
                        "Administrator: also the settings."); r += 1
        r = self.build_security(t, r, cfg)
        self.check(t, r, "Use HTTPS (encrypted connection)", "https_on", cfg); r += 1
        cf = ttk.Frame(t); cf.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Button(cf, text="New certificate", command=self.cert_new).pack(side="left")
        ttk.Button(cf, text="Copy fingerprint", command=lambda: self.copy(self.cert_fp)).pack(side="left", padx=3)
        self.lbl_cert = ttk.Label(t, text="", foreground="#555", wraplength=320, justify="left")
        self.lbl_cert.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Label(t, text="Web addresses for viewers", foreground="#555").grid(row=r, column=0, columnspan=2, sticky="w", pady=(10, 0)); r += 1
        self.txt_urls = tk.Text(t, height=7, width=46, relief="flat", bg=self.cget("bg"))
        self.txt_urls.grid(row=r, column=0, columnspan=2, sticky="w"); r += 1
        self.check(t, r, "Basic screen for ordinary users (settings need an administrator)", "basic_on", cfg); r += 1
        self.lbl_basic = ttk.Label(t, text="", foreground="#555", wraplength=320, justify="left")
        self.lbl_basic.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.v["basic_on"].trace_add("write", lambda *_: self.basic_changed())
        for k in ("host", "port", "https_on"):
            self.v[k].trace_add("write", lambda *_: self.show_urls())
        self.v["https_on"].trace_add("write", lambda *_: self.show_sec())
        self.v["auth"].trace_add("write", lambda *_: self.show_users())
        self.show_urls(); self.show_users(); self.show_cert(); self.show_sec()

    # users and roles (web logins)
    def user_dialog(self, title, name=None, role=None, ask_pw=True):
        d = tk.Toplevel(self); d.title(title); d.transient(self); d.resizable(False, False)
        f = ttk.Frame(d, padding=10); f.pack()
        vn, vp, vq, vr = tk.StringVar(value=name or ""), tk.StringVar(), tk.StringVar(), tk.StringVar(value=role or "viewer")
        r = 0
        ttk.Label(f, text="User name").grid(row=r, column=0, sticky="w")
        en = ttk.Entry(f, textvariable=vn, width=22, state="normal" if name is None else "disabled")
        en.grid(row=r, column=1, pady=2); r += 1
        if ask_pw:
            ttk.Label(f, text="Password").grid(row=r, column=0, sticky="w")
            ep = ttk.Entry(f, textvariable=vp, width=22, show="•"); ep.grid(row=r, column=1, pady=2); r += 1
            ttk.Label(f, text="Repeat the password").grid(row=r, column=0, sticky="w")
            ttk.Entry(f, textvariable=vq, width=22, show="•").grid(row=r, column=1, pady=2); r += 1
        if role is not None or name is None:
            ttk.Label(f, text="Role").grid(row=r, column=0, sticky="w")
            ttk.Combobox(f, textvariable=vr, values=racc.ROLES, state="readonly", width=19).grid(row=r, column=1, pady=2); r += 1
        out = {}

        def ok():
            try:
                n = racc.check_name(vn.get())
                if ask_pw:
                    if vp.get() != vq.get():
                        raise ValueError("The two passwords are not the same")
                    racc.check_password(vp.get(), short=self.short_pw())
                out.update(name=n, password=vp.get(), role=vr.get())
                d.destroy()
            except ValueError as e:
                messagebox.showerror(APP, str(e), parent=d)
        bf = ttk.Frame(f); bf.grid(row=r, column=0, columnspan=2, pady=(8, 0), sticky="e")
        ttk.Button(bf, text=title.rstrip("…") if title == "Add user" else "Save", command=ok).pack(side="left", padx=3)
        ttk.Button(bf, text="Cancel", command=d.destroy).pack(side="left")
        d.bind("<Return>", lambda e: ok())
        (en if name is None else (ep if ask_pw else d)).focus_set()
        d.grab_set(); self.wait_window(d)
        return out or None

    def basic_changed(self):
        if hasattr(self, "mode"):
            self.show_mode_note()
            if not self.full:
                self.show_bars()

    def user_selected(self):
        sel = self.tv_users.selection()
        if not sel:
            messagebox.showinfo(APP, "Select a user in the list first."); return None
        return next((u for u in self.lists["users"] if u["name"] == sel[0]), None)

    def users_changed(self, msg):
        self.sec("users changed", msg)
        if self.g and self.v["auth"].get():
            self.g.a.users = list(self.lists["users"])       # takes effect at once, no restart
        self.save_cfg(quiet=True)
        self.show_users(); self.basic_changed(); self.set_status(msg)

    def user_add(self):
        if len(self.lists["users"]) >= racc.MAX_USERS:
            messagebox.showerror(APP, f"At most {racc.MAX_USERS} users"); return
        r = self.user_dialog("Add user")
        if not r:
            return
        if any(u["name"].lower() == r["name"].lower() for u in self.lists["users"]):
            messagebox.showerror(APP, f"There is already a user '{r['name']}'"); return
        self.lists["users"].append(racc.make_user(r["name"], r["password"], r["role"]))
        self.users_changed(f"User '{r['name']}' added ({r['role']})")

    def user_password(self):
        u = self.user_selected()
        r = u and self.user_dialog(f"New password for {u['name']}", name=u["name"])
        if r:
            racc.set_password(u, r["password"])
            self.users_changed(f"Password of '{u['name']}' changed")

    def user_role(self):
        u = self.user_selected()
        r = u and self.user_dialog(f"Role of {u['name']}", name=u["name"], role=u["role"], ask_pw=False)
        if r:
            u["role"] = r["role"]
            self.users_changed(f"'{u['name']}' is now {u['role']}")

    def user_delete(self):
        u = self.user_selected()
        if u and messagebox.askyesno(APP, f"Delete user '{u['name']}'?"):
            self.lists["users"] = [x for x in self.lists["users"] if x is not u]
            self.users_changed(f"User '{u['name']}' deleted")

    def show_users(self):
        sel = self.tv_users.selection()
        self.tv_users.delete(*self.tv_users.get_children())
        for u in self.lists["users"]:
            self.tv_users.insert("", "end", iid=u["name"], text=u["name"],
                                 values=(u["role"] + ("  (default password)" if u.get("default") else ""),))
        if sel and self.tv_users.exists(sel[0]):
            self.tv_users.selection_set(sel[0])
        warn = []
        if not self.v["auth"].get():
            warn.append("Sign-in is off: anyone who can reach this PC can watch and change settings.")
        elif not self.lists["users"]:
            warn.append("Sign-in is on but there are no users. Add one, otherwise sign-in stays off.")
        weak = [u["name"] for u in self.lists["users"] if u.get("default")]
        if weak:
            warn.append(f"Change the default password of: {', '.join(weak)}")
        self.lbl_users.config(text="\n".join(warn))

    def scheme(self):
        return "https" if self.v["https_on"].get() else "http"

    def cert_paths(self):
        a = self.g.a if self.g else None
        d = os.path.join(HERE, "certs")
        return (getattr(a, "cert_path", None) or os.path.join(d, "radarlink.crt"),
                getattr(a, "key_path", None) or os.path.join(d, "radarlink.key"))

    def show_cert(self):
        info = rtls.cert_info(self.cert_paths()[0])
        self.cert_fp = info["fingerprint"] if info else ""
        if not info:
            txt = "No certificate yet. One is made when HTTPS starts."
        else:
            txt = (f"Certificate valid to {info['expires']} for {', '.join(info['names'][:6])}"
                   f"{' …' if len(info['names']) > 6 else ''}\nFingerprint {info['fingerprint'][:23]}…")
            if self.cert_misses():
                txt = f"⚠ The certificate does not list {self.cert_misses()}: press New certificate, then Apply and restart.\n" + txt
        self.lbl_cert.config(text=txt)

    def cert_new(self):
        if not messagebox.askyesno(APP, "Make a new self-signed certificate for this PC's current names and "
                                        "addresses? Browsers will warn once more, and OceanEye must be given "
                                        "the new fingerprint. It is used after Apply and restart."):
            return
        cert, key = self.cert_paths()
        try:
            rtls.make_self_signed(cert, key, ips=rtls.local_addresses())
        except (OSError, RuntimeError) as e:
            messagebox.showerror(APP, str(e)); return
        self.show_cert(); self.set_status("New certificate made. Press Apply and restart to use it")

    # --- Archive / system tab
    def build_system(self, nb, cfg):
        t = self.settings_tab(nb, "System")
        r = self.build_transfer(t, 0)
        self.check(t, r, "Start streaming automatically when RadarLink opens", "autostart", cfg); r += 1
        if sys.platform.startswith("win"):
            ttk.Button(t, text="Run RadarLink when Windows starts", command=self.add_startup
                       ).grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1
        self.check(t, r, "Detailed web log (console)", "verbose", cfg); r += 1
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=8); r += 1
        ttk.Label(t, text="Connection to the operations room", font=("Segoe UI", 9, "bold")
                  ).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.check(t, r, "Connect out to a RadarLink Relay (for sites that cannot be reached directly)",
                   "relay_on", cfg); r += 1
        self.row_entry(t, r, "Relay address", "relay_host", cfg, 26); r += 1
        self.row_entry(t, r, "Relay port", "relay_port", cfg, 8); r += 1
        self.row_entry(t, r, "Site key", "relay_key", cfg, 26, show="•"); r += 1
        ttk.Label(t, text="Fingerprint").grid(row=r, column=0, sticky="w")
        ttk.Entry(t, width=26, textvariable=self.var("relay_fp", cfg), state="readonly").grid(row=r, column=1, sticky="w")
        ttk.Button(t, text="Forget", width=7, command=self.relay_forget).grid(row=r, column=2, sticky="w"); r += 1
        self.check(t, r, "Let the relay share one copy of the live picture with all its viewers", "relay_share", cfg); r += 1
        self.note(t, r, "Saves data when several operations room viewers watch this site. The relay PC can then see the "
                        "pictures and what viewers send through it, sign-ins too, and browsers show the relay's "
                        "certificate. Viewers still sign in to this site."); r += 1
        ttk.Button(t, text="Apply and restart", command=self.apply).grid(row=r, column=0, sticky="w", pady=4); r += 1
        self.lbl_relay = ttk.Label(t, text="", wraplength=320, justify="left")
        self.lbl_relay.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.note(t, r, "The relay runs on the operations room PC (RadarLink Relay; 'Add site…' gives the key). "
                        "This site then needs no port forwarding or firewall change. The fingerprint is learned "
                        "on the first connection; a different relay certificate is refused until you press "
                        "Forget."); r += 1
        r = self.build_link(t, r, cfg)
        r = self.build_handover(t, r, cfg)
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=8); r += 1
        ttk.Label(t, text=f"Program and updates  (version {about.VERSION})", font=("Segoe UI", 9, "bold")
                  ).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.lbl_prog = ttk.Label(t, text="Checking the program files…", wraplength=320, justify="left")
        self.lbl_prog.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        bf = ttk.Frame(t); bf.grid(row=r, column=0, columnspan=3, sticky="w", pady=2); r += 1
        ttk.Button(bf, text="Check files now", command=lambda: threading.Thread(
            target=self.check_program, daemon=True).start()).pack(side="left")
        ttk.Button(bf, text="Install update from file…", command=self.update_from_file).pack(side="left", padx=4)
        self.btn_undo = ttk.Button(bf, text="Undo last update", command=self.update_undo)
        self.btn_undo.pack(side="left")
        of = ttk.Frame(t); of.grid(row=r, column=0, columnspan=3, sticky="w", pady=2); r += 1
        self.btn_offer = ttk.Button(of, text="Get update from operations room", command=self.update_from_relay,
                                    state="disabled")
        self.btn_offer.pack(side="left")
        self.lbl_offer = ttk.Label(of, text="", foreground="#555"); self.lbl_offer.pack(side="left", padx=6)
        self.note(t, r, "Updates are signed by the designer; RadarLink refuses any file that is not. "
                        "Settings, users, recordings and certificates are kept. The program restarts to finish."); r += 1
        self.prog_busy = False

    # ---------- program files check and updates ----------
    def check_program(self, first=False):
        res = rrelease.check_now()
        self.prog_checked = True
        self.after(0, self.show_program, res, first)

    def show_program(self, res, first=False):
        st = res["state"]
        col = {"ok": "#1a7f37", "source": "#555", "single": "#555"}.get(st, "#c62828")
        self.lbl_prog.config(text=rrelease.describe(res), foreground=col)
        if st == "modified":
            print("[!]", rrelease.describe(res), flush=True)
            if first:
                messagebox.showwarning(APP, rrelease.describe(res) + "\n\nRadarLink keeps running, but this "
                                       "copy may have been changed. Reinstall it from the designer's installer.")
        prev = rrelease.previous_version()
        self.btn_undo.config(text=f"Undo last update (back to {prev})" if prev else "Undo last update",
                             state="normal" if prev and rrelease.frozen() else "disabled")

    def show_offer(self):
        link = self.stats.get("relay") if self.g and self.stats else None
        offer = link.offer if link and link.state == "connected" else None
        if offer and rrelease.vtuple(offer["version"]) > rrelease.vtuple(about.VERSION):
            self.lbl_offer.config(text=f"Operations room offers version {offer['version']} ({offer['size'] / 1e6:.0f} MB)",
                                  foreground="#1a5")
            self.btn_offer.config(state="normal" if not self.prog_busy else "disabled")
        else:
            self.lbl_offer.config(text="", foreground="#555")
            self.btn_offer.config(state="disabled")

    def _can_update(self):
        if not rrelease.frozen():
            messagebox.showinfo(APP, "This copy runs from the Python source. Updates are for the installed "
                                     "program (RadarLink.exe)."); return False
        if rrelease.single_file():
            messagebox.showinfo(APP, "This is the single-file copy. To update it, close RadarLink and replace the "
                                     "exe file with the new one. Settings and recordings stay."); return False
        if self.prog_busy:
            return False
        return True

    def update_from_file(self):
        if not self._can_update():
            return
        path = filedialog.askopenfilename(title="RadarLink update package",
                                          filetypes=[("RadarLink update", "*" + rrelease.PACKAGE_EXT)])
        if path:
            self._run_update(lambda say: path)

    def update_from_relay(self):
        link = self.stats.get("relay") if self.g and self.stats else None
        if not link or not link.offer or not self._can_update():
            return
        if not messagebox.askyesno(APP, f"Download RadarLink {link.offer['version']} from the operations room and "
                                        "install it?"):
            return
        dest = os.path.join(HERE, "updates", f"RadarLink-{link.offer['version']}{rrelease.PACKAGE_EXT}")

        def fetch(say):
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            return link.download_update(dest, lambda got, n: say(f"Downloading… {got * 100 // n}%"))
        self._run_update(fetch)

    def _run_update(self, get_package):
        self.prog_busy = True

        def say(text):
            self.after(0, lambda: self.lbl_prog.config(text=text, foreground="#1a5"))

        def work():
            try:
                path = get_package(say)
                say("Checking the signature and installing… (about a minute)")
                old, new = rrelease.install_update(path)
                self.after(0, self._updated, f"RadarLink {new} is installed (was {old or 'unknown'}).")
            except (rrelease.ReleaseError, OSError, ValueError, ConnectionError) as e:
                self.after(0, self._update_failed, str(e))
        threading.Thread(target=work, daemon=True).start()

    def _update_failed(self, err):
        self.prog_busy = False
        messagebox.showerror(APP, f"The update was not installed:\n{err}")
        threading.Thread(target=self.check_program, daemon=True).start()

    def _updated(self, msg):
        self.prog_busy = False
        threading.Thread(target=self.check_program, daemon=True).start()
        if messagebox.askyesno(APP, msg + "\n\nRestart RadarLink now to use it?" +
                               ("\n(Streaming stops for a few seconds and starts again.)" if self.g else "")):
            self.restart_program()

    def update_undo(self):
        prev = rrelease.previous_version()
        if not prev or not self._can_update():
            return
        if not messagebox.askyesno(APP, f"Go back to RadarLink {prev}? Settings and recordings are kept."):
            return
        try:
            cur, back = rrelease.undo_update()
        except (rrelease.ReleaseError, OSError) as e:
            messagebox.showerror(APP, str(e)); return
        self._updated(f"RadarLink {back} is back in place (was {cur}).")

    def restart_program(self):
        was_running = bool(self.g)
        try:
            self.write_cfg(self.collect())
        except (ValueError, OSError):
            pass
        if self.g:
            rs.stop_server(self.g, self.srv); self.g = None
        self.destroy()
        rrelease.restart_program(["--start"] if was_running else [])

    def relay_forget(self):
        if messagebox.askyesno(APP, "Forget the relay's fingerprint? The next connection learns it again - "
                                    "only do this if the relay's certificate was changed on purpose."):
            self.v["relay_fp"].set("")
            if self.g:
                self.g.a.relay_fp = ""
            self.save_cfg(quiet=True)

    def show_relay(self):
        link = self.stats.get("relay") if self.g and self.stats else None
        if not self.v["relay_on"].get():
            txt, col = "Off", "#555"
        elif not link or not link.a.relay_on:
            txt, col = "Press Apply and restart to connect", "#a60"
        else:
            st = link.status()
            if st["fingerprint"] and st["fingerprint"] != self.v["relay_fp"].get():
                self.v["relay_fp"].set(st["fingerprint"]); self.save_cfg(quiet=True)   # learned on first use
            if st["state"] == "connected":
                txt = (f"Connected to {st['relay']} since {time.strftime('%H:%M', time.localtime(st['since']))}"
                       f" · {st['tunnels']} open · {st['mb_out']} MB sent")
                col = "#1a7f37"
            else:
                txt, col = f"{st['state'].capitalize()} {st['relay']}" + (f" - {st['error']}" if st["error"] else ""), "#a33"
        self.lbl_relay.config(text=txt, foreground=col)

    def build_link(self, t, r, cfg):
        """Link settings and data used, for viewers through the relay or from outside the local network."""
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=8); r += 1
        ttk.Label(t, text="Remote connections", font=("Segoe UI", 9, "bold")
                  ).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        keyv = self.var("link_max", cfg)
        shown = tk.StringVar(value=rlive.NAMES.get(keyv.get(), "High"))
        ttk.Label(t, text="Best picture quality").grid(row=r, column=0, sticky="w")
        ttk.Combobox(t, width=10, textvariable=shown, state="readonly", values=[rlive.NAMES[k] for k in rlive.LEVELS]
                     ).grid(row=r, column=1, sticky="w", pady=1); r += 1
        back = {v: k for k, v in rlive.NAMES.items()}
        shown.trace_add("write", lambda *_: keyv.set(back.get(shown.get(), "high")))
        keyv.trace_add("write", lambda *_: shown.get() != rlive.NAMES.get(keyv.get()) and shown.set(rlive.NAMES.get(keyv.get(), "High")))
        self.row_entry(t, r, "Monthly data limit (GB)", "data_limit_gb", cfg, 8); r += 1
        ttk.Button(t, text="Apply", command=lambda: self.apply_live(("link_max", "data_limit_gb"), "Remote connection settings")
                   ).grid(row=r, column=0, sticky="w", pady=4); r += 1
        self.lbl_data = ttk.Label(t, text="", wraplength=320, justify="left")
        self.lbl_data.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.note(t, r, "Web viewers get only the changed parts of the picture. Each viewer can choose High, Medium, "
                        "Low or Data only (tracks and labels, no picture); viewers outside this network get no "
                        "better than the best picture set here. Limit 0 = none; from 75 % of it the picture steps "
                        "down to Medium, from 90 % Low, from 100 % Data only. VLC and OceanEye keep the full stream."); r += 1
        return r

    def show_data(self):
        lbl = getattr(self, "lbl_data", None)
        meter = self.stats.get("meter") if self.g and self.stats else None
        if not lbl:
            return
        if not meter:
            lbl.config(text="Data used is shown while streaming", foreground="#555"); return
        s = rlive.summary(self.g.a, meter)
        txt = f"Data used: {s['today_mb']} MB today, {s['month_mb'] / 1000:.2f} GB this month"
        if s["limit_gb"]:
            txt += f" (limit {s['limit_gb']:g} GB)"
        if s["cap"] != s["link_max"]:
            txt += f". Picture lowered to {s['cap_name']}"
        lbl.config(text=txt, foreground="#a60" if s["cap"] != s["link_max"] else "#1a7f37")

    # --- Recording tab
    def build_recording(self, nb, cfg):
        t = self.settings_tab(nb, "Recording")
        r = 0
        self.check(t, r, "Record the radar picture", "rec_on", cfg); r += 1
        ttk.Label(t, text="One picture every").grid(row=r, column=0, sticky="w")
        f = ttk.Frame(t); f.grid(row=r, column=1, columnspan=2, sticky="w"); r += 1
        iv, names = self.var("rec_interval", cfg), {rrec.interval_text(i): i for i in rrec.INTERVALS}
        cb = ttk.Combobox(f, width=11, state="readonly", values=list(names)); cb.pack(side="left")

        def show(*_):                                         # also when it is changed on the web page
            try:
                cb.set(rrec.interval_text(int(iv.get())))
            except (ValueError, tk.TclError):
                pass
        cb.bind("<<ComboboxSelected>>", lambda _: iv.set(names[cb.get()]))
        iv.trace_add("write", show); show()
        ttk.Label(t, text="Storage limit").grid(row=r, column=0, sticky="w")
        f = ttk.Frame(t); f.grid(row=r, column=1, columnspan=2, sticky="w"); r += 1
        ttk.Entry(f, width=6, textvariable=self.var("rec_max_gb", cfg)).pack(side="left")
        ttk.Label(f, text="GB (the oldest pictures are deleted first)").pack(side="left", padx=4)
        ttk.Button(t, text="Apply", command=lambda: self.apply_live(("rec_on", "rec_interval", "rec_max_gb"), "Recording")
                   ).grid(row=r, column=0, sticky="w", pady=4); r += 1
        ttk.Label(t, text="Folder").grid(row=r, column=0, sticky="w")
        ttk.Entry(t, width=26, textvariable=self.var("rec_dir", cfg)).grid(row=r, column=1, sticky="w")
        ttk.Button(t, text="…", width=3, command=self.pick_dir).grid(row=r, column=2); r += 1
        self.note(t, r, "A new folder applies after Apply and restart."); r += 1
        r = self.build_rec_crypto(t, r, cfg)
        bf = ttk.Frame(t); bf.grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1
        ttk.Button(bf, text="Open playback…", command=lambda: self.open_browser("/playback")).pack(side="left")
        ttk.Button(bf, text="Open folder", command=self.open_archive).pack(side="left", padx=4)
        self.lbl_rec = ttk.Label(t, text="", foreground="#333", wraplength=300, justify="left")
        self.lbl_rec.grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1
        self.note(t, r, "Pictures are stored as sent (capture area applied, PNG when the high-clarity picture is on) with the "
                        "targets. Playback and clip export (MP4 / GIF, with the credit strip) are on the web "
                        "playback page."); r += 1

    def show_rec(self):
        rec = self.stats.get("recorder") if self.g and self.stats else None
        if not rec or time.time() - getattr(self, "_rec_t", 0) < 2:
            if not rec:
                self.lbl_rec.config(text="Recording starts when streaming starts.")
            return
        self._rec_t = time.time()
        st = rec.status()
        txt = (f"{'Recording' if st['on'] else 'Not recording'} - every {st['interval']} s\n"
               f"{st['count']} pictures, {st['bytes'] / 1024 ** 3:.2f} of {st['max_bytes'] / 1024 ** 3:.1f} GB "
               f"({st['used_pct']}%)")
        if st["oldest_local"]:
            txt += f"\nFrom {st['oldest_local']} to {st['newest_local']} {st['tz_label']}"
        if st["covers_days"]:
            txt += f"\nThe limit holds about {st['covers_days']} days at this rate"
        if st["error"]:
            txt += "\n" + st["error"]
        self.lbl_rec.config(text=txt)

    # --- OceanEye tab
    def build_oceaneye(self, nb, cfg):
        t = self.settings_tab(nb, "OceanEye")
        r = 0
        self.check(t, r, "OceanEye interface on (/oe/v1/, access key needed)", "oe_on", cfg); r += 1
        self.check(t, r, "Send track alerts to OceanEye", "alarms_to_oceaneye", cfg); r += 1
        ttk.Button(t, text="Apply", command=self.apply_oe).grid(row=r, column=0, sticky="w", pady=4); r += 1
        f = ttk.Frame(t); f.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Label(f, text="Site ID").pack(side="left")
        ttk.Label(f, text=self.site_id, font=("Consolas", 9)).pack(side="left", padx=6)
        ttk.Button(f, text="Copy", command=lambda: self.copy(self.site_id)).pack(side="left")
        ttk.Label(t, text="Access keys", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=3, sticky="w", pady=(8, 0)); r += 1
        self.tv_keys = ttk.Treeview(t, columns=("state", "created", "used"), height=4, selectmode="browse")
        for c, txt, w in (("#0", "Name", 110), ("state", "State", 45), ("created", "Created (UTC)", 120),
                          ("used", "Last used", 110)):
            self.tv_keys.heading(c, text=txt); self.tv_keys.column(c, width=w, stretch=False)
        self.tv_keys.grid(row=r, column=0, columnspan=3, sticky="ew"); r += 1
        bf = ttk.Frame(t); bf.grid(row=r, column=0, columnspan=3, sticky="w", pady=2); r += 1
        ttk.Button(bf, text="New key…", command=self.key_new).pack(side="left")
        ttk.Button(bf, text="Turn on or off", command=self.key_toggle).pack(side="left", padx=3)
        ttk.Button(bf, text="Delete", command=self.key_delete).pack(side="left")
        self.lbl_oe = ttk.Label(t, text="", foreground="#333", wraplength=300, justify="left")
        self.lbl_oe.grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1
        self.note(t, r, "Give each OceanEye installation its own key. It is shown only once when made; "
                        "OceanEye sends it as the header X-RadarLink-Key. Turn a key off to block it at once. "
                        "API description: docs/oceaneye_api.md"); r += 1
        self.show_keys()

    def copy(self, text):
        self.clipboard_clear(); self.clipboard_append(text)
        self.set_status("Copied to the clipboard")

    def apply_oe(self):
        self.apply_live(("alarms_to_oceaneye",), "OceanEye settings")
        if self.g:
            self.g.a.oe_on = bool(self.v["oe_on"].get())

    def keys_changed(self):
        if self.g:
            self.g.a.oe_keys = list(self.lists["oe_keys"])
        self.save_cfg(quiet=True)
        self.show_keys()

    def key_new(self):
        name = simpledialog.askstring(APP, "Name for this key (for example 'OceanEye operations room'):", parent=self)
        if name is None:
            return
        if len(self.lists["oe_keys"]) >= roe.MAX_KEYS:
            messagebox.showerror(APP, f"At most {roe.MAX_KEYS} keys"); return
        own = None
        if self.short_pw():
            while True:
                own = simpledialog.askstring(APP, f"Type the key (at least {roe.SHORT_KEY} characters, trial).\n"
                                                  "Leave it empty for a long random key.", parent=self)
                if own is None:
                    return
                if not own:
                    break
                try:
                    roe.check_own_key(own, self.lists["oe_keys"]); break
                except ValueError as e:
                    messagebox.showerror(APP, str(e), parent=self)
        rec, key = roe.new_key(name, own or None)
        self.lists["oe_keys"].append(rec)
        self.sec("OceanEye key made", rec["name"])
        self.keys_changed()
        d = tk.Toplevel(self); d.title(APP); d.transient(self); d.grab_set()
        ttk.Label(d, text=f"Access key '{rec['name']}': copy it now. It is not shown again.",
                  padding=8).pack(anchor="w")
        e = ttk.Entry(d, width=46, font=("Consolas", 10)); e.insert(0, key); e.config(state="readonly")
        e.pack(padx=8, fill="x")
        bf = ttk.Frame(d, padding=8); bf.pack(fill="x")
        ttk.Button(bf, text="Copy", command=lambda: self.copy(key)).pack(side="left")
        ttk.Button(bf, text="Close", command=d.destroy).pack(side="right")

    def key_selected(self):
        sel = self.tv_keys.selection()
        if not sel:
            messagebox.showinfo(APP, "Select a key in the list first."); return None
        return next((k for k in self.lists["oe_keys"] if k["id"] == sel[0]), None)

    def key_toggle(self):
        k = self.key_selected()
        if k:
            k["enabled"] = not k.get("enabled", True)
            self.sec("OceanEye key turned " + ("on" if k["enabled"] else "off"), k["name"])
            self.keys_changed()
            self.set_status(f"Key '{k['name']}' turned {'on' if k['enabled'] else 'off'}")

    def key_delete(self):
        k = self.key_selected()
        if k and messagebox.askyesno(APP, f"Delete key '{k['name']}'? OceanEye using it loses access."):
            self.lists["oe_keys"] = [x for x in self.lists["oe_keys"] if x is not k]
            self.sec("OceanEye key deleted", k["name"])
            self.keys_changed()

    def show_keys(self):
        usage = self.stats.get("oe_usage") if self.g and self.stats else None
        sel = self.tv_keys.selection()
        self.tv_keys.delete(*self.tv_keys.get_children())
        for k in self.lists["oe_keys"]:
            u = usage.last.get(k["id"]) if usage else None
            used = time.strftime("%H:%M:%S", time.localtime(u[0])) + f" {u[1]}" if u else "-"
            self.tv_keys.insert("", "end", iid=k["id"], text=k["name"],
                                values=("on" if k.get("enabled", True) else "OFF", k["created"][:19].replace("T", " "), used))
        if sel and self.tv_keys.exists(sel[0]):
            self.tv_keys.selection_set(sel[0])
        port = self.v["port"].get() if "port" in self.v else "8080"
        txt = f"OceanEye connects to {self.scheme()}://<this PC>:{port}{roe.PREFIX}/info"
        if not self.lists["oe_keys"]:
            txt += "\nNo keys yet. OceanEye cannot connect until you make one."
        if usage and usage.refused:
            tr, client, why = usage.refused[-1]
            txt += f"\nRefused: {len(usage.refused)} (last {time.strftime('%H:%M:%S', time.localtime(tr))} from {client})"
        self.lbl_oe.config(text=txt)

    # --- Serial (radar NMEA data) tab
    def build_serial(self, nb, cfg):
        t = self.settings_tab(nb, "Serial")
        r = 0
        self.check(t, r, "Read radar serial data (NMEA)", "serial_on", cfg); r += 1
        ttk.Label(t, text="Serial port").grid(row=r, column=0, sticky="w")
        self.cb_port = ttk.Combobox(t, width=10, textvariable=self.var("serial_port", cfg))
        self.cb_port.grid(row=r, column=1, sticky="w")
        ttk.Button(t, text="Search", command=self.find_ports).grid(row=r, column=2, padx=4); r += 1
        self.lbl_ports = ttk.Label(t, text="", foreground="#555", wraplength=280)
        self.lbl_ports.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.row_combo(t, r, "Baud rate", "serial_baud", cfg, [str(b) for b in rser.BAUD_RATES], readonly=False); r += 1
        self.row_entry(t, r, "NMEA TCP port", "nmea_port", cfg, 8); r += 1
        ttk.Button(t, text="Apply serial settings", command=self.apply_serial
                   ).grid(row=r, column=0, columnspan=3, sticky="w", pady=6); r += 1
        self.lbl_serial = ttk.Label(t, text="", foreground="#333", wraplength=300, justify="left")
        self.lbl_serial.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.note(t, r, "Radar output is usually 38400 baud (IEC 61162-2) or 4800 (IEC 61162-1). "
                        "Read-only: nothing is ever sent on this port. A TCP port change needs Apply and restart.")
        if not rser.HAVE_SERIAL:
            self.lbl_serial.config(text="pyserial is not installed. Run install.bat")

    # --- Targets and site tab
    def build_overlay(self, nb, cfg):
        t = self.settings_tab(nb, "Overlay")
        r = 0
        ttk.Label(t, text="Radar targets and range", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.row_entry(t, r, "Range (NM)", "range_nm", cfg, 8); r += 1
        self.check(t, r, "Use the range and orientation sent by the radar (RSD)", "rsd_auto", cfg); r += 1
        self.row_combo(t, r, "Orientation", "orientation", cfg, list(ov.ORIENTATIONS), 5); r += 1
        self.note(t, r, "N: North-up, H: Head-up, C: Course-up"); r += 1
        self.row_entry(t, r, "North correction (°)", "north_corr", cfg, 8); r += 1
        self.row_entry(t, r, "Speed vector (min)", "vector_min", cfg, 8); r += 1
        self.row_entry(t, r, "Collision warning: CPA below (NM)", "cpa_nm", cfg, 8); r += 1
        self.row_entry(t, r, "TCPA below (min)", "tcpa_min", cfg, 8); r += 1
        self.check(t, r, "Show labels", "labels", cfg); r += 1
        self.check(t, r, "Show tracks and labels on video (VLC and other software)", "burn_overlay", cfg); r += 1
        self.check(t, r, "Show data boxes on video", "burn_boxes", cfg); r += 1
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        ttk.Label(t, text="Tracking", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.row_entry(t, r, "Minimum echo colour strength", "trk_min_sat", cfg, 6); r += 1
        self.row_entry(t, r, "Minimum echo brightness", "trk_min_val", cfg, 6); r += 1
        self.row_entry(t, r, "Highest speed (kn)", "trk_max_kn", cfg, 6); r += 1
        self.row_entry(t, r, "Lost target alert after (s)", "trk_coast_s", cfg, 6); r += 1
        self.row_entry(t, r, "Trail (min, 0: off)", "trk_trail_min", cfg, 6); r += 1
        ttk.Label(t, text="Alerts at the start", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=3, sticky="w", pady=(6, 0)); r += 1
        for label, key in (("Radar PC", "alert_pc"), ("Web operators", "alert_oper"), ("Web viewers", "alert_view")):
            self.row_choice(t, r, label, key, cfg, rviewui.ALERT_TEXT); r += 1
        self.note(t, r, "How alerts start at each sign-in and each start of RadarLink. Every user can then turn them on or off "
                        "for their own screen."); r += 1
        ttk.Button(t, text="Apply tracking", command=lambda: self.apply_live(TRACK_KEYS, "Tracking")
                   ).grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1
        self.note(t, r, "Right-click an echo on the preview to start a track. Without an echo it goes on as "
                        "'estimated', and the lost target alert comes after the time above (5 to 120 s)."); r += 1
        ttk.Label(t, text="Areas to ignore (land, fixed objects)").grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.lb_areas = tk.Listbox(t, height=3, exportselection=False)
        self.lb_areas.grid(row=r, column=0, columnspan=3, sticky="ew"); r += 1
        af = ttk.Frame(t); af.grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1
        ttk.Button(af, text="Draw area", command=self.area_draw).pack(side="left")
        ttk.Button(af, text="Black out / show", command=self.area_black).pack(side="left", padx=(4, 0))
        ttk.Button(af, text="Delete", command=self.area_delete).pack(side="left", padx=4)
        self.note(t, r, "Echoes inside these areas are not followed. Set the radar circle and the range first. "
                        "Black out: the area is black on every screen, in recordings and in OceanEye."); r += 1
        self.show_areas()
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        ttk.Label(t, text="Site", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.row_entry(t, r, "Site name", "site_name", cfg, 22); r += 1
        self.row_entry(t, r, "Antenna latitude", "site_lat", cfg, 12); r += 1
        self.row_entry(t, r, "Antenna longitude", "site_lon", cfg, 12); r += 1
        ttk.Button(t, text="Apply targets and site", command=lambda: self.apply_live(OVERLAY_KEYS, "Targets and site")
                   ).grid(row=r, column=0, columnspan=3, sticky="w", pady=6); r += 1
        self.note(t, r, "The radar circle (Capture tab) sets where targets are drawn. "
                        "They are an aid only. Not for navigation.")

    # --- Remote control tab
    def build_control(self, nb, cfg):
        t = self.settings_tab(nb, "Control")
        r = 0
        self.check(t, r, "Use a control port (to the radar keyboard)", "control_on", cfg); r += 1
        ttk.Label(t, text="Port").grid(row=r, column=0, sticky="w")
        self.cb_cport = ttk.Combobox(t, width=10, textvariable=self.var("control_port", cfg))
        self.cb_cport.grid(row=r, column=1, sticky="w")
        ttk.Button(t, text="Search", command=self.find_ports).grid(row=r, column=2, padx=4); r += 1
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
        self.row_entry(t, r, "Turn off after (min)", "control_idle_min", cfg, 6); r += 1
        ttk.Button(t, text="Open control port", command=self.apply_control
                   ).grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1

        self.remote_var = tk.BooleanVar(value=False)
        self.chk_remote = tk.Checkbutton(t, text="Allow remote control (this session only)",
                                         variable=self.remote_var, command=self.toggle_remote,
                                         fg="#b71c1c", font=("Segoe UI", 9, "bold"))
        self.chk_remote.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1

        ttk.Label(t, text="Commands (only these can be sent from the web)", font=("Segoe UI", 9, "bold")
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

        ttk.Label(t, text="Test terminal (this PC only)", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=3, sticky="w", pady=(8, 0)); r += 1
        tf = ttk.Frame(t); tf.grid(row=r, column=0, columnspan=3, sticky="ew"); r += 1
        self.term_fmt = tk.StringVar(value="ascii")
        ttk.Combobox(tf, width=5, textvariable=self.term_fmt, values=["ascii", "hex"], state="readonly").pack(side="left")
        self.term_txt = tk.StringVar()
        e = ttk.Entry(tf, width=22, textvariable=self.term_txt); e.pack(side="left", padx=3)
        e.bind("<Return>", lambda _: self.term_send())
        ttk.Button(tf, text="Send", command=self.term_send).pack(side="left")
        self.txt_ctl = tk.Text(t, height=7, width=44, font=("Consolas", 8), state="disabled")
        self.txt_ctl.grid(row=r, column=0, columnspan=3, sticky="ew", pady=4); r += 1
        self.note(t, r, "Remote control also needs: sign-in turned on (Network tab), a control password, "
                        "and the switch above. Every command is logged to control_log.csv. "
                        "Never use the radar data port for control.")

    # --- About & help tab
    def build_about(self, nb):
        t = self.settings_tab(nb, "About")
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
        ttk.Button(bf, text="Open Help", command=lambda: self.open_browser("/about")).pack(side="left")
        ttk.Button(bf, text="Show start screen", command=lambda: rsplash.Splash(self, HERE, seconds=6)).pack(side="left", padx=4)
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
            self.set_status(f"{what} saved. Used when streaming starts"); return
        try:
            rs.apply_settings(self.g.a, self.g, self.stats["hub"], self.stats, {k: cfg[k] for k in keys})
            self.seen_version = self.stats["version"]
            self.set_status(f"{what} applied")
        except ValueError as e:
            messagebox.showerror(APP, str(e))

    def relearn(self):
        if not self.g:
            self.lists["png_palette"] = []; self.save_cfg(quiet=True)
            self.set_status("The colours are refreshed when streaming starts"); return
        self.g.a.png_palette = []
        self.set_status("The colours are refreshed from the next picture")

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
            self.set_status("Virtual camera settings saved. Used when streaming starts"); return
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
            if not self.splash.closed:
                self.splash.close()                           # it stays on top and would cover the message
            messagebox.showerror(APP, f"The web server cannot start on port {cfg['port']}:\n{e}")
            return
        self.operators.log("stream started", f"device {cfg['device']}, port {cfg['port']}")
        self.remote_var.set(False)
        self.btn_start.config(state="disabled"); self.btn_stop.config(state="normal")
        self.set_status(f"Streaming on port {cfg['port']}")

    def stop(self):
        if not self.g:
            return
        g, srv = self.g, self.srv
        self.g = self.srv = None
        self.operators.log("stream stopped")
        if self.trk_mode:
            self.cancel_mode()
        self.remote_var.set(False)
        threading.Thread(target=rs.stop_server, args=(g, srv), daemon=True).start()
        self.btn_start.config(state="normal"); self.btn_stop.config(state="disabled")
        self.preview_img = None
        self.view = None
        self.preview_text("Not streaming\n\nPress ▶ Start")
        self.set_status("Stopped")

    def apply(self):
        running = self.g is not None
        self.stop()
        if running:
            self.after(1500, self.start)   # give the device/port time to release
        else:
            self.save_cfg()

    def show_urls(self):
        self.txt_urls.config(state="normal"); self.txt_urls.delete("1.0", "end")
        self.txt_urls.insert("1.0", "\n".join(self.urls()))
        self.txt_urls.config(state="disabled")
        self.show_address()

    def open_browser(self, path="/"):
        import webbrowser
        if not self.g and path != "/":
            messagebox.showinfo(APP, "Start streaming first. The web pages are available only while streaming.")
            return
        webbrowser.open(f"{self.scheme()}://127.0.0.1:{self.v['port'].get()}{path}")

    def pick_dir(self):
        d = filedialog.askdirectory(initialdir=self.v["rec_dir"].get() or HERE)
        if d:
            self.v["rec_dir"].set(d)

    def open_archive(self):
        d = self.v["rec_dir"].get()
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
                              if ports else "No serial ports found. Is the USB serial adapter plugged in?")
        usb = [p for p, d in ports if "usb" in d.lower()]    # the radar adapter, not Bluetooth etc.
        if usb and not self.v["serial_port"].get():
            self.v["serial_port"].set(usb[0])

    def apply_serial(self):
        cfg = self.save_cfg(quiet=True)
        if not cfg:
            return
        if not self.g:
            self.set_status("Serial settings saved. Used when streaming starts"); return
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
            self.set_status("Control settings saved. Used when streaming starts"); return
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
            if not (self.v["auth"].get() and self.g and self.g.a.users):
                problems.append("sign-in is off (Network tab, then Apply)")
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
        self.set_status("Remote control is allowed" if on else "Remote control is off")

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
                              if b else "Data boxes: none (add them on the web Settings page)")

    def sync_from_web(self):
        """Settings changed on the web page: copy them into the window."""
        a = self.g.a
        for k, v in rs.current_settings(a).items():
            if k in self.v:
                self.v[k].set(v)
        self.lists["boxes"] = list(a.boxes)
        self.lists["sources"], self.source_id = [dict(x) for x in a.sources], a.source
        self.show_sources()
        self.show_boxes()
        self.lists["ignore_areas"] = list(a.ignore_areas)
        self.lists["label_fields"] = list(a.label_fields)
        self.show_areas()
        self.cb_res.set(f"{a.width}x{a.height}")
        self.set_status("Settings changed from the web page")

    def show_serial(self):
        hub = self.stats.get("hub") if self.g and self.stats else None
        if not hub or time.time() - getattr(self, "_serial_t", 0) < 1:
            return
        self._serial_t = time.time()
        st = hub.status()
        if not st["enabled"]:
            txt = "Serial data: off"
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
    def clean_up(self):
        """Python's clean-up of closed dialogs must run in this thread. In another thread it waits for the window,
        and if that thread holds a lock the window is waiting for, both stand still for ever."""
        full = time.time() - self._gc_t > 30
        if full:
            self._gc_t = time.time()
        gc.collect(2 if full else 0)

    def tick(self):
        self.clean_up()
        g = self.g
        if g and self.stats.get("version", 0) != getattr(self, "seen_version", 0):
            self.seen_version = self.stats["version"]
            self.sync_from_web()
        self.show_serial()
        self.show_control()
        self.show_vcam()
        self.show_png()
        self.show_rec()
        self.show_tracks()
        self.show_range()
        self.show_ai()
        self.show_address()
        self.watch_address()
        ok = False
        if time.time() - getattr(self, "_oe_t", 0) > 3:
            self._oe_t = time.time(); self.show_relay(); self.show_offer(); self.show_data(); self.ho_list()
            if self.g and [dict(s) for s in self.g.a.ho_sites] != self.lists["ho_sites"]:
                self.save_cfg(quiet=True)                     # a site was paired while running
            if g:
                self.show_keys()
        if g:
            ok = g.connected and g.last_frame_time and time.time() - g.last_frame_time < 5
            still = g.frozen() if ok else 0
            self.lbl_state.config(text="  NOT CHANGING  " if still else "  LIVE  " if ok else "  NO SIGNAL  ",
                                  bg="#b36b00" if still else "#1a7f37" if ok else "#c62828")
            self.tell_still(still)
            w, h = g.resolution
            ow, oh = g.out_size
            age = time.time() - g.last_frame_time if g.last_frame_time else 0
            kb = len(g.jpeg) / 1024 if g.jpeg else 0
            mbps = kb * 8 * g.fps / 1024
            self.lbl_stats.config(text=f"{g.fps:.1f} fps  ·  Delay {age:.1f} s  ·  Viewers: {self.stats['clients'] + rs.live_viewers(self.stats.get('live_seen', {}))}"
                                  if self.mode == "basic" or self.side and self.winfo_height() < 660 else
                                       f"{g.fps:.1f} fps  ·  Delay {age:.1f} s  ·  Viewers: {self.stats['clients']}\nInput {w}x{h}, sent {ow}x{oh}\n"
                                       f"{kb:.0f} KB, {mbps:.2f} Mbit/s per viewer" if self.side else
                                       f"Input {w}x{h} → sent {ow}x{oh} | {g.fps:.1f} fps | frame {kb:.0f} KB "
                                       f"(≈{mbps:.2f} Mbit/s per viewer) | viewers {self.stats['clients']} "
                                       f"| age {age:.1f}s")
            if (self.full or self.show_preview.get()) and g.frame is not None:
                frame = g.frame
                if self.preview_overlay.get():
                    frame = self.preview_frame(g, frame)
                self._ho_st = self.ho_state()
                if self.preview_overlay.get() and self._ho_st:
                    frame = self.ho_draw(frame, self._ho_st)
                if g.tracker:
                    frame = self.draw_admin_areas(frame)
                self.draw(frame, self.fs_compose(ok) if self.full else None)
                if self.trk_mode in ("shape", "corners"):
                    self.draw_shape()
            elif self.full:
                self.fs_compose(ok)
            if g.frame is None:                               # started, but no picture yet
                n = self.device_name()
                self.preview_text((n if "not found" in n else f"Waiting for a picture from {n}") + "\n\n" +
                                  (g.problem or "Check the cable, or choose another " + ("radar picture" if self.lists["sources"] else "capture device")))
        else:
            if self.full:
                self.fs_compose(False)
            self.lbl_state.config(text="  STOPPED  ", bg="#777")
            self.lbl_stats.config(text="")
        self.lbl_site.config(text=self.v["site_name"].get() or APP)
        self.lbl_time.config(text=rs.local_time(time.time(), g.a) if g else time.strftime("%Y-%m-%d %H:%M:%S"))
        self.fit_layout()
        self.tick_basic(ok)
        self.after(200, self.tick)

    def draw(self, frame, areas=None):
        """Show the visible part of the picture at the current zoom (only this preview is affected)."""
        cw = max(self.canvas.winfo_width(), 100); ch = max(self.canvas.winfo_height(), 100)
        fh, fw = frame.shape[:2]
        fit = min(cw / fw, ch / fh)
        s = fit * self.zoom                                   # screen pixels per picture pixel
        cx, cy = self.view_c or (fw / 2, fh / 2)
        hw, hh = cw / (2 * s), ch / (2 * s)                   # half the visible size, in picture pixels
        cx = fw / 2 if hw * 2 >= fw else min(max(cx, hw), fw - hw)   # keep the picture on screen
        cy = fh / 2 if hh * 2 >= fh else min(max(cy, hh), fh - hh)
        if self.view_c:
            self.view_c = (cx, cy)
        self.view = (fw, fh, s, cx, cy, fit)
        x0, y0 = max(0, int(cx - hw)), max(0, int(cy - hh))
        x1, y1 = min(fw, int(cx + hw) + 1), min(fh, int(cy + hh) + 1)
        part = frame[y0:y1, x0:x1]
        dw, dh = max(1, round((x1 - x0) * s)), max(1, round((y1 - y0) * s))
        img = cv2.resize(part, (dw, dh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_NEAREST)
        left, top = round(cw / 2 + (x0 - cx) * s), round(ch / 2 + (y0 - cy) * s)
        if areas is not None:                                 # full screen: darker boxes behind the data
            self.fs_darken(img, [(a - left, b - top, c - left, d - top, col) for a, b, c, d, col in areas])
        self.preview_img = rsplash.tk_image(self, img)
        self.canvas.itemconfigure(self.cv_img, image=self.preview_img)
        self.canvas.coords(self.cv_img, left, top)
        self.canvas.itemconfigure(self.cv_txt, text="")
        self.lbl_zoom.config(text=f"{self.zoom * 100:.0f}%")

    def on_close(self):
        if self.g and not messagebox.askyesno(APP, "Streaming is running. Stop it and close RadarLink?"):
            return
        try:
            self.write_cfg(self.collect())
        except (ValueError, OSError):
            pass
        if self.g:
            self.operators.log("stream stopped", "RadarLink closed")
            rs.stop_server(self.g, self.srv)
        self.destroy()


def uninstall_dialog():
    root = tk.Tk(); root.withdraw()
    folder = rrelease.program_dir()
    if not rrelease.frozen() or rrelease.single_file():
        messagebox.showinfo(APP, "Uninstall applies to the installed program."); return
    if not messagebox.askyesno(APP, f"Remove RadarLink from this PC?\n\n{folder}\n\nSettings, users, "
                                    "recordings and certificates in that folder are kept; delete them yourself "
                                    "if they are no longer needed."):
        return
    rrelease.uninstall(folder)
    messagebox.showinfo(APP, "RadarLink has been removed.")


if __name__ == "__main__" and "--ai-example" in sys.argv[1:]:
    import radarlink_ai
    radarlink_ai.example_main()                         # the example AI program (see radarlink_ai); nothing else
elif __name__ == "__main__":
    print(f"{about.CREDIT}  v{about.VERSION}\n{about.COPYRIGHT_ASCII}")
    if "--check-files" in sys.argv[1:] or "--install-update" in sys.argv[1:]:
        rrelease.helper_main(sys.argv[1:])            # short-lived helper process (see radarlink_release)
    elif "--relay" in sys.argv[1:]:                     # the same program runs the operations room relay
        import radarlink_relay as rrel
        rrel.main([x for x in sys.argv[1:] if x != "--relay"])
    elif "--uninstall" in sys.argv[1:]:
        uninstall_dialog()
    else:
        App().mainloop()
