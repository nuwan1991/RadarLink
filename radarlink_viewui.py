#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""What a user chooses for the screen of the radar PC, without the admin (mixed into the App class of radarlink_gui):

* Show / Hide   - tracks table, track list in full screen, labels, site and operator; kept after a restart.
* alerts        - message and sound on this screen. They start as the admin chose (off when new) at each start and
                  at each admin sign-in and sign-out. Hidden alerts stay in the tracks and in the logs.
* web address   - the address viewers open, with a copy button and a QR code; it follows a change of the IP address.
* snapshot      - with the labels of the display, or the radar picture only.
"""
import base64, copy, os, threading, time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import cv2

import radarlink_about as about
import radarlink_addr as raddr
import radarlink_operators as rops
import radarlink_overlay as ov
import radarlink_marks as rmk
import radarlink_record as rrec
import radarlink_server as rs
import radarlink_tls as rtls

APP = about.APP_NAME
VIEW = {"table": ("Tracks table", True), "list": ("Track list (full screen)", False),
        "labels": ("Labels beside targets", True), "info": ("Site, time and operator (full screen)", True)}
ALERT_TEXT = {"off": "Off", "message": "Message only", "full": "Message and sound"}
ADDR_EVERY_S = 15


def short_url(url):
    return url.split("://", 1)[-1]


BLACK_NOTE = "Area blacked out"


class ViewUI:
    # ================================================================= what is shown on this screen
    def init_view(self, cfg):
        saved = cfg.get("view") if isinstance(cfg.get("view"), dict) else {}
        self.view_on = {k: bool(saved.get(k, d)) for k, (_, d) in VIEW.items()}
        self.view_before = None                               # what was shown before "Clean picture"
        self.alert_msg = self.alert_snd = False
        self.addr = raddr.find()
        self._addr_new, self._addr_t, self._addr_busy = None, time.time(), False
        self.addr_note = ""                                   # for the admin, after a change of the address

    def view_buttons(self):
        """Tracks table, alerts, Show / Hide."""
        self.btn_table = self.w["table"] = ttk.Button(self, text="Tracks", command=lambda: self.view_set("table", not self.view_on["table"]))
        self.btn_alert = self.w["alert"] = tk.Button(self, text="Alerts off", relief="groove", font=("Segoe UI", 10), padx=6, pady=2, command=self.alerts_toggle)
        self.w["view"] = ttk.Button(self, text="Show / Hide ▾", command=self.view_menu)
        self.alert_bg = self.btn_alert.cget("bg")

    def view_set(self, key, on):
        self.view_on[key] = bool(on)
        self.view_before = None
        self.view_changed()

    def view_clean(self):
        """Everything off with one press; the next press brings back what was shown."""
        if self.view_before:
            self.view_on, self.view_before = dict(self.view_before), None
        else:
            self.view_before = dict(self.view_on)
            self.view_on = {k: False for k in self.view_on}
            self.alerts_set(False, False)
        self.view_changed()

    def view_changed(self):
        self._trk_ver = -1                                    # table and messages are brought up to date at once
        if self.mode == "basic":
            self.save_cfg(quiet=True)                         # (an admin's unfinished changes are not saved by this)

    def view_menu(self):
        m = tk.Menu(self, tearoff=0, font=("Segoe UI", 12))
        self._view_vars = {}
        m.add_checkbutton(label="Tracks and marks on the picture", variable=self.preview_overlay)
        for key, (text, _) in VIEW.items():
            v = self._view_vars[key] = tk.BooleanVar(value=self.view_on[key])
            m.add_checkbutton(label=text, variable=v, command=lambda k=key, v=v: self.view_set(k, v.get()))
        m.add_separator()
        a, b = tk.BooleanVar(value=self.alert_msg), tk.BooleanVar(value=self.alert_snd)
        self._view_vars["alert"] = (a, b)
        m.add_checkbutton(label="Alert messages", variable=a, command=lambda: self.alerts_set(a.get(), self.alert_snd and a.get()))
        m.add_checkbutton(label="Alert sound", variable=b, command=lambda: self.alerts_set(self.alert_msg or b.get(), b.get()))
        m.add_separator()
        m.add_command(label="Restore the display" if self.view_before else "Clean picture", command=self.view_clean)
        m.tk_popup(*self.winfo_pointerxy())

    # ================================================================= alerts on this screen
    def alerts_reset(self):
        """As the admin chose: at the start and at each admin sign-in and sign-out."""
        level = self.v["alert_pc"].get()
        self.alerts_set(level in ("message", "full"), level == "full")

    def alerts_set(self, message, sound):
        self.alert_msg, self.alert_snd = bool(message), bool(sound and message)
        self._trk_ver = -1
        text = "Alerts on" if self.alert_snd else "Alerts on (no sound)" if self.alert_msg else "Alerts off"
        self.btn_alert.config(text=text, bg=self.alert_bg if self.alert_msg else "#ffe0a3")
        if hasattr(self, "fs_btn"):
            self.fs_buttons()

    def alerts_toggle(self):
        self.alerts_set(not self.alert_msg, not self.alert_msg)

    # ================================================================= labels and snapshot
    def label_now(self):
        """The label fields to draw on this screen; None = no labels."""
        return self.g.a.label_fields if self.view_on["labels"] else None

    def overlay_args(self):
        """The settings for drawing radar targets on this screen."""
        if self.view_on["labels"]:
            return self.g.a
        a = copy.copy(self.g.a); a.labels = False
        return a

    def snapshot_menu(self):
        if not self.g or self.g.clean_frame is None:
            messagebox.showinfo(APP, "There is no radar picture yet. Start the stream first."); return
        m = tk.Menu(self, tearoff=0, font=("Segoe UI", 12))
        m.add_command(label="With tracks and labels…", command=lambda: self.snapshot(True))
        m.add_command(label="Radar picture only…", command=lambda: self.snapshot(False))
        m.tk_popup(*self.winfo_pointerxy())

    def snapshot(self, labels=True):
        g = self.g
        frame, t = (g.snapshot_frame(labels), g.last_frame_time) if g else (None, 0)
        if frame is None:
            messagebox.showinfo(APP, "There is no radar picture yet. Start the stream first."); return
        data = rrec.credited_jpeg(frame, rrec.with_note(rs.local_time(t, g.a), g.blacked()), operator=rops.strip_text(self.operators.duty))
        name = rrec.local_dt(t, g.a.tz_offset_h).strftime("radar_%Y%m%d_%H%M%S") + ("_labels" if labels else "") + ".jpg"
        fn = filedialog.asksaveasfilename(defaultextension=".jpg", initialfile=name, filetypes=[("JPEG picture", "*.jpg")])
        if fn and data:
            with open(fn, "wb") as f:
                f.write(data)
            self.set_status(f"Snapshot saved: {os.path.basename(fn)}")

    # ================================================================= web address
    def build_address(self, parent):
        """The web address: in full in the status line, or only the button in a side panel."""
        f = self.addr_bar = ttk.Frame(parent)
        self.lbl_addr = ttk.Label(f, text="", font=("Segoe UI", 10))
        self.btn_addr_copy = ttk.Button(f, text="Copy", width=6, command=lambda: self.copy_address())
        self.btn_addr = ttk.Button(f, text="Web address…", command=self.address_dialog)
        self.btn_addr.pack(side="left", fill="x", expand=True)
        return f

    def urls(self):
        """Links for viewers, the best first."""
        return raddr.urls(self.addr, self.v["host"].get(), self.v["port"].get(), self.v["https_on"].get())

    def copy_address(self, url=None):
        self.clipboard_clear(); self.clipboard_append(url or self.urls()[0])
        self.set_status("Web address copied")

    def show_address(self):
        """Ordinary users see the address in the status line; the admin has the Network tab as well."""
        if not hasattr(self, "lbl_addr") or "https_on" not in self.v:
            return
        self.lbl_addr.config(text="Web address:  " + self.urls()[0] + ("" if self.g else "  (not streaming)"))
        basic = getattr(self, "mode", "admin") == "basic" and not getattr(self, "side", False)
        self.btn_addr.config(style="Side.TButton" if getattr(self, "side", False) else "TButton")
        if basic and not self.lbl_addr.winfo_manager():
            self.lbl_addr.pack(side="left", before=self.btn_addr)
            self.btn_addr_copy.pack(side="left", padx=6, before=self.btn_addr)
            self.btn_addr.config(text="Show…")
        elif not basic and self.lbl_addr.winfo_manager():
            self.lbl_addr.pack_forget(); self.btn_addr_copy.pack_forget()
            self.btn_addr.config(text="Web address…")

    def address_dialog(self):
        urls = self.urls()
        d = tk.Toplevel(self); d.title("Web address"); d.transient(self); d.resizable(False, False)
        f = ttk.Frame(d, padding=18); f.pack()
        ttk.Label(f, text="Open this address on a computer or phone in the same network:").pack(anchor="w")
        e = ttk.Entry(f, font=("Segoe UI", 18, "bold"), width=max(26, len(urls[0]) + 1), justify="center")
        e.insert(0, urls[0]); e.config(state="readonly"); e.pack(pady=(8, 6))
        ok, png = cv2.imencode(".png", raddr.qr(urls[0], 230))
        d.qr = tk.PhotoImage(master=d, data=base64.b64encode(png.tobytes()))
        tk.Label(f, image=d.qr, bg="white").pack(pady=4)
        ttk.Label(f, text="Point a phone camera at the code to open the address.", foreground="#555").pack()
        if not self.g:
            ttk.Label(f, text="Not streaming: the page opens only after Start is pressed.", foreground="#b36b00",
                      font=("Segoe UI", 10, "bold")).pack(pady=(8, 0))
        if len(urls) > 1:
            ttk.Label(f, text="Other addresses of this PC", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(12, 0))
            for u in urls[1:6]:
                r = ttk.Frame(f); r.pack(fill="x")
                ttk.Label(r, text=u).pack(side="left")
                ttk.Button(r, text="Copy", width=6, command=lambda u=u: self.copy_address(u)).pack(side="right")
        if self.v["https_on"].get():
            ttk.Label(f, text="The browser may warn about the certificate, because RadarLink makes its own. Continue only when the "
                              "address is the one shown here.", foreground="#555", wraplength=430, justify="left").pack(anchor="w", pady=(12, 0))
        ttk.Label(f, text="A user name and password are still needed to sign in." if self.v["auth"].get() and self.lists["users"] else
                  "Sign-in is off: anyone in the network can open this address.", foreground="#555").pack(anchor="w", pady=(4, 0))
        b = ttk.Frame(f); b.pack(fill="x", pady=(14, 0))
        ttk.Button(b, text="Close", command=d.destroy).pack(side="right")
        ttk.Button(b, text="Copy address", command=lambda: self.copy_address(urls[0])).pack(side="right", padx=6)
        d.bind("<Escape>", lambda _: d.destroy())
        self.place_dialog(d)

    # ---------- a change of the IP address
    def watch_address(self):
        """Called from tick: looks for a new address in the background, and shows it."""
        new, self._addr_new = self._addr_new, None
        if new and new != self.addr:
            old, self.addr = self.addr, new
            self.show_urls(); self.show_cert()
            if new[0][0] != old[0][0] and new[0] != ["127.0.0.1"]:
                url = self.urls()[0]
                self.set_status(f"The network address has changed. New web address: {url}")
                self.sec("network address changed", f"{old[0][0]} to {new[0][0]}")
                self.addr_note = (f"The network address of this PC has changed.\n\nNew web address:\n{url}\n\n"
                                  "Tell the viewers, and change bookmarks, VLC, OceanEye and handover addresses that use the old one."
                                  + ("\n\nThe certificate does not list the new address. Press New certificate in the Network tab, then "
                                     "Apply and restart." if self.cert_misses() else ""))
                if self.mode == "admin":
                    self.tell_address()
        if not self._addr_busy and time.time() - self._addr_t > ADDR_EVERY_S:
            self._addr_busy = True

            def look():
                try:
                    self._addr_new = raddr.find()
                finally:
                    self._addr_t, self._addr_busy = time.time(), False
            threading.Thread(target=look, daemon=True).start()

    def tell_address(self):
        """The admin is told once: at the change, or at the next sign-in."""
        note, self.addr_note = self.addr_note, ""
        if note:
            self.after(200, lambda: messagebox.showinfo(APP, note))

    def cert_misses(self):
        """The main address when the certificate does not list it ('' = all right, or HTTPS is off)."""
        if not self.v["https_on"].get():
            return ""
        info = rtls.cert_info(self.cert_paths()[0])
        ip = self.addr[0][0]
        return ip if info and ip != "127.0.0.1" and ip not in info["names"] else ""

    # ================================================================= drawing the preview
    def preview_frame(self, g, frame):
        """The picture of this screen with targets, tracks and labels as chosen."""
        hub = self.stats.get("hub")
        if hub and not g.a.burn_overlay and g.out_size[0]:
            targets, own = hub.state.snapshot_targets()
            if targets:
                frame = ov.draw_overlay(frame.copy(), targets, own, g.geometry(), self.overlay_args())
        if g.tracker and not g.a.burn_overlay:
            tl, marks = g.track_list(), g.marks()
            if tl or any(marks.values()):
                frame = rmk.draw_marks(frame.copy(), tl, marks, self.label_now(), self.spots)
        if g.ai and g.a.ai_on:
            sugg = g.ai_out()["suggestions"]
            if sugg:
                frame = rmk.draw_suggestions(frame.copy(), sugg)
        notes = g.black_notes()
        if notes:                                                # always shown: black there does not mean no ships
            frame = frame.copy()
            fs = max(0.4, g.out_size[0] / 2000)
            for x, y in notes:
                w = cv2.getTextSize(BLACK_NOTE, cv2.FONT_HERSHEY_SIMPLEX, fs, 1)[0][0]
                cv2.putText(frame, BLACK_NOTE, (int(max(2, min(x - w / 2, g.out_size[0] - w - 2))), y), cv2.FONT_HERSHEY_SIMPLEX, fs, (170, 170, 170), 1, cv2.LINE_AA)
        return frame
