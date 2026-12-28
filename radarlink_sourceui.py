# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Picture sources in the window (mixed into the App class of radarlink_gui):

* operator       - picks a name in the menu, nothing else
* administrator  - Capture tab: the list, and the dialog to add or change a source with a test picture

What a source is and how the screen is captured: radarlink_sources."""
import sys, threading, time
import tkinter as tk
from tkinter import ttk, messagebox

import cv2

import radarlink_about as about
import radarlink_devices as rdev
import radarlink_overlay as ov
import radarlink_server as rs
import radarlink_sources as rsrc
import radarlink_splash as rsplash

APP = about.APP_NAME
STILL_TEXT = "Radar picture is not changing. Check the connection."


class SourceUI:
    # ================================================================= the source in use
    def check_sources(self, cfg):
        """At the start: a usable list, and one source in use when there are any."""
        try:
            self.lists["sources"] = rsrc.validate(self.lists["sources"])
        except ValueError as e:
            print(f"[!] {e} - picture sources left out")
            self.lists["sources"] = []
        src = self.source()
        if not src and self.lists["sources"]:
            src = self.lists["sources"][0]
            self.source_id = src["id"]
            cfg.update(rsrc.select(src))
        elif src and src["kind"] == "card":
            cfg["device"] = rsrc.card_index(src)              # the number may have changed with the USB socket
        elif not src:
            self.source_id = ""

    def source(self):
        return rsrc.find(self.lists["sources"], self.source_id)

    def source_menu(self):
        m = tk.Menu(self, tearoff=0, font=("Segoe UI", 12))
        for s in self.lists["sources"]:
            m.add_command(label=f"{'●' if s['id'] == self.source_id else '   '}  {s['name']}", command=lambda i=s["id"]: self.use_source(i))
        m.tk_popup(self.bb_dev.winfo_rootx(), self.bb_dev.winfo_rooty() + self.bb_dev.winfo_height())

    def use_source(self, sid, again=False):
        """Take the radar picture from another source. again: the source in use was changed by the administrator."""
        src = rsrc.find(self.lists["sources"], sid)
        if not src or sid == self.source_id and not again:
            return False
        n = len(self.tracker.tracks) + len(self.tracker.groups) if self.tracker else 0
        if n and not messagebox.askyesno(APP, f"Change the radar picture to {src['name']}?\n\n{n} track{'s' if n > 1 else ''} of the present picture will end."):
            return False
        if not again and not self.save_cfg(quiet=True):       # the present settings stay with the present source
            return False
        self.cancel_mode()
        if self.g:
            a = self.g.a
            a.sources = [dict(s) for s in self.lists["sources"]]
            if again:
                a.source = ""
            try:
                rs.select_source(a, self.g, self.stats["hub"], self.stats, sid, self.admin_name or "radar PC")
            except ValueError as e:
                messagebox.showerror(APP, str(e)); return False
            self.seen_version = self.stats["version"]
            self.sync_from_web()
            self.zoom_fit(); self.view = None
        else:
            self.source_id = sid
            for k, v in rsrc.select(rsrc.find(self.lists["sources"], sid)).items():
                if k in self.v:
                    self.v[k].set(v)
                elif k in self.lists:
                    self.lists[k] = list(v)
            self.lists["png_palette"] = []
            self.show_sources(); self.show_boxes(); self.show_areas()
            self.save_cfg(quiet=True)
            self.operators.log("picture source changed", src["name"])
        self.set_status(f"Radar picture: {src['name']}")
        return True

    def tell_still(self, seconds):
        """The warning that the picture no longer changes (called from tick)."""
        was, self._still = getattr(self, "_still", False), bool(seconds)
        if self._still and not was:
            self.operators.log("radar picture is not changing")
        if self._still:
            self.set_status("⚠ " + STILL_TEXT)
        elif was:
            self.set_status("")

    # ================================================================= Capture tab
    def build_sources(self, t, r):
        ttk.Label(t, text="Radar pictures", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.lb_src = tk.Listbox(t, height=4, width=44, exportselection=False, activestyle="none")
        self.lb_src.grid(row=r, column=0, columnspan=3, sticky="ew"); r += 1
        self.lb_src.bind("<Double-Button-1>", lambda _: self.source_edit())
        b = ttk.Frame(t); b.grid(row=r, column=0, columnspan=3, sticky="w", pady=3); r += 1
        for text, cmd in (("Add…", self.source_add), ("Change…", self.source_edit), ("Use", self.source_use), ("Delete", self.source_delete)):
            ttk.Button(b, text=text, width=9, command=cmd).pack(side="left", padx=(0, 3))
        self.note(t, r, "A capture card, a window (VNC), a display or a part of it, each with its own name, centre, range and position. "
                        "Operators choose only the name."); r += 1
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        self.lbl_src = ttk.Label(t, text="", font=("Segoe UI", 9, "bold"), wraplength=300, justify="left")
        self.lbl_src.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.show_sources()
        return r

    def show_sources(self):
        self.lb_src.delete(0, "end")
        for s in self.lists["sources"]:
            self.lb_src.insert("end", f"{'●' if s['id'] == self.source_id else '   '} {s['name']}   ({rsrc.words(s)})")
        if not self.lists["sources"]:
            self.lb_src.insert("end", "Only the capture device below")
        src = self.source()
        self.lbl_src.config(text=f"Settings of the picture in use: {src['name']}" + (
            "\nIt comes from the screen: the capture device is not used." if src["kind"] in rsrc.SCREEN else "") if src else "Capture device")

    def source_selected(self):
        sel = self.lb_src.curselection()
        if not sel or not self.lists["sources"]:
            messagebox.showinfo(APP, "Select a radar picture in the list first." if self.lists["sources"] else "Press Add… first."); return None
        return self.lists["sources"][sel[0]]

    def source_use(self):
        s = self.source_selected()
        if s:
            self.use_source(s["id"])

    def source_delete(self):
        s = self.source_selected()
        if not s:
            return
        if s["id"] == self.source_id and len(self.lists["sources"]) > 1:
            messagebox.showinfo(APP, f"'{s['name']}' is in use. Use another radar picture first."); return
        if messagebox.askyesno(APP, f"Delete the radar picture '{s['name']}' with its settings?"):
            if s["id"] == self.source_id:
                self.source_id = ""
            self.sources_changed([x for x in self.lists["sources"] if x["id"] != s["id"]])

    def sources_changed(self, sources):
        self.lists["sources"] = sources
        if self.g:
            self.g.a.sources, self.g.a.source = [dict(x) for x in sources], self.source_id
            if not self.source_id:
                self.g.reopen()                               # back to the capture device of the settings
        self.save_cfg(quiet=True)
        self.show_sources()

    def source_add(self):
        cfg = self.save_cfg(quiet=True)
        if cfg:
            SourceDialog(self, None, cfg)

    def source_edit(self):
        s = self.source_selected()
        cfg = self.save_cfg(quiet=True) if s else None
        if cfg:
            SourceDialog(self, rsrc.find(self.lists["sources"], s["id"]), cfg)

    def source_saved(self, src, old):
        """From the dialog. ValueError: tell the person."""
        lst = [dict(x) for x in self.lists["sources"]]
        if not lst and not old:                               # the capture device used so far stays, as the first source
            cfg = self.collect()
            names, n = rdev.list_names(), int(cfg["device"])
            lst.append({"id": rsrc.new_id(), "name": "Capture card" if src["name"].lower() != "capture card" else "Capture device", "kind": "card", "device": n,
                        "device_name": names[n] if n < len(names) else "", "set": rsrc.settings_of(cfg)})
            first = lst[0]["id"]
        else:
            first = None
        lst = rsrc.validate([src if x["id"] == src["id"] else x for x in lst] if old else lst + [src])
        if first:
            self.source_id = first
        live = old and src["id"] == self.source_id
        if not live:
            self.sources_changed(lst); return
        new = rsrc.find(lst, src["id"])
        same = all(new.get(k) == old.get(k) for k in ("kind", "title", "exe", "cls", "display", "box", "device", "device_name"))
        self.lists["sources"] = lst
        if same and self.g:                                   # only numbers changed: the tracks go on
            a = self.g.a
            a.source_busy = True
            try:
                a.sources = [dict(x) for x in lst]
                rs.apply_settings(a, self.g, self.stats["hub"], self.stats, rsrc.select(new))
            finally:
                a.source_busy = False
            rs.save_config(a)
            self.seen_version = self.stats["version"]
            self.sync_from_web()
        elif not self.use_source(src["id"], again=True):
            self.lists["sources"] = [old if x["id"] == old["id"] else x for x in lst]
        self.show_sources()


class SourceDialog(tk.Toplevel):
    """Add or change one source: what to capture, a test picture, and the circle marked on it with the mouse."""
    PW, PH = 520, 416

    def __init__(self, app, src, cfg):
        super().__init__(app)
        self.app, self.src, self.pic, self.k, self.wins = app, src, None, 1.0, []
        self.title("Change radar picture" if src else "Add radar picture"); self.transient(app); self.resizable(False, False)
        s = src or {"id": rsrc.new_id(), "name": "", "kind": "window", "set": {}}
        st = {**rsrc.settings_of(cfg), **s["set"]}
        if not src:
            st.update(area_mode="circle", boxes=[], ignore_areas=[], circle_cx=0, circle_cy=0, circle_r=0)
        self.sid, self.st = s["id"], st
        self.box = list(s.get("box") or [])
        self.size = (st.get("width"), st.get("height")) if src else (0, 0)
        f = ttk.Frame(self, padding=12); f.pack(side="left", fill="y")
        self.v = {k: tk.StringVar(value=v) for k, v in dict(
            name=s["name"], cx=st["circle_cx"], cy=st["circle_cy"], r=st["circle_r"], range_nm=f"{st['range_nm']:g}", orientation=st["orientation"],
            lat=st["site_lat"], lon=st["site_lon"]).items()}
        self.kind = tk.StringVar(value=rsrc.KINDS[s["kind"]])
        self.round = tk.BooleanVar(value=st["area_mode"] == "circle")
        self.pick = tk.StringVar()
        r = 0

        def row(label, w):
            nonlocal r
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=2)
            w.grid(row=r, column=1, columnspan=3, sticky="ew", pady=2, padx=(8, 0)); r += 1
            return w
        first = row("Name", ttk.Entry(f, textvariable=self.v["name"], width=34))
        cb = row("Take from", ttk.Combobox(f, textvariable=self.kind, values=list(rsrc.KINDS.values()), state="readonly"))
        cb.bind("<<ComboboxSelected>>", lambda _: self.kind_changed())
        self.lbl_pick = ttk.Label(f, text=""); self.lbl_pick.grid(row=r, column=0, sticky="w")
        self.cb_pick = ttk.Combobox(f, textvariable=self.pick, state="readonly", width=40)
        self.cb_pick.grid(row=r, column=1, columnspan=3, sticky="ew", padx=(8, 0), pady=2); r += 1
        self.cb_pick.bind("<<ComboboxSelected>>", lambda _: self.forget_picture())
        bf = ttk.Frame(f); bf.grid(row=r, column=1, columnspan=3, sticky="w", padx=(8, 0), pady=4); r += 1
        ttk.Button(bf, text="Test picture", command=self.test).pack(side="left")
        ttk.Button(bf, text="Refresh list", command=self.fill).pack(side="left", padx=4)
        ttk.Separator(f).grid(row=r, column=0, columnspan=4, sticky="ew", pady=6); r += 1
        c = ttk.Frame(f)
        for i, (t, k) in enumerate((("X", "cx"), ("Y", "cy"), ("Radius", "r"))):
            ttk.Label(c, text=t).grid(row=0, column=2 * i, padx=(0 if not i else 8, 3))
            ttk.Entry(c, textvariable=self.v[k], width=6).grid(row=0, column=2 * i + 1)
        row("Radar centre", c)
        ttk.Checkbutton(f, text="Send only the round radar picture", variable=self.round).grid(row=r, column=1, columnspan=3, sticky="w", padx=(8, 0)); r += 1
        g = ttk.Frame(f)
        ttk.Entry(g, textvariable=self.v["range_nm"], width=8).pack(side="left")
        ttk.Label(g, text="NM").pack(side="left", padx=4)
        ttk.Combobox(g, textvariable=self.v["orientation"], values=list(ov.ORIENTATIONS), state="readonly", width=4).pack(side="left", padx=(8, 4))
        ttk.Label(g, text="up").pack(side="left")
        row("Range", g)
        p = ttk.Frame(f)
        ttk.Entry(p, textvariable=self.v["lat"], width=11).pack(side="left"); ttk.Entry(p, textvariable=self.v["lon"], width=11).pack(side="left", padx=6)
        row("Latitude, longitude", p)
        self.msg = ttk.Label(f, text="", wraplength=380, justify="left", foreground="#555"); self.msg.grid(row=r, column=0, columnspan=4, sticky="w", pady=8); r += 1
        b = ttk.Frame(f); b.grid(row=r, column=0, columnspan=4, sticky="e")
        ttk.Button(b, text="Save", command=self.save).pack(side="left", padx=4)
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="left")
        right = ttk.Frame(self, padding=(0, 12, 12, 12)); right.pack(side="left")
        self.cv = tk.Canvas(right, width=self.PW, height=self.PH, bg="black", highlightthickness=0, cursor="crosshair"); self.cv.pack()
        self.what = tk.StringVar(value="circle")
        mf = ttk.Frame(right); mf.pack(anchor="w", pady=(4, 0))
        self.rb = [ttk.Radiobutton(mf, text=t, value=v, variable=self.what) for t, v in (
            ("Drag a box round the radar", "box"), ("Click the radar centre, then its edge", "circle"))]
        self.clicks = []
        self.cv.bind("<ButtonPress-1>", self.press); self.cv.bind("<B1-Motion>", self.drag); self.cv.bind("<ButtonRelease-1>", self.release)
        for k in ("cx", "cy", "r"):
            self.v[k].trace_add("write", lambda *_: self.draw_marks())
        self.bind("<Escape>", lambda _: self.destroy())
        self.kind_changed(s)
        app.place_dialog(self); first.focus_set(); self.grab_set()

    # ---- what to capture
    def k_now(self):
        return next(k for k, t in rsrc.KINDS.items() if t == self.kind.get())

    def kind_changed(self, s=None):
        k = self.k_now()
        self.lbl_pick.config(text={"card": "Device", "window": "Window"}.get(k, "Display"))
        for b in self.rb:
            b.pack_forget()
        for b in (self.rb if k == "area" else self.rb[1:]):
            b.pack(side="left", padx=(0, 10))
        self.what.set("box" if k == "area" and not self.box else "circle")
        self.fill(s)
        self.say({"window": "The window may be behind others, but not minimised. Press Test picture.",
                  "area": "Press Test picture, then drag a box round the radar."}.get(k, "Press Test picture."))
        if not s:
            self.forget_picture()

    def fill(self, s=None):
        """The devices, windows or displays that can be chosen now."""
        s, k, was = s or self.src or {}, self.k_now(), self.pick.get()
        if k == "card":
            names = rdev.list_names()
            self.wins = list(range(len(names))) or list(range(4))
            texts = [f"{n}  (device {i})" for i, n in enumerate(names)] or [f"Device {i}" for i in self.wins]
            now = rsrc.card_index(s) if s.get("kind") == "card" else 0
        elif k == "window":
            self.wins = rsrc.list_windows()
            texts = [w["title"][:70] + (f"   ({w['exe']})" if w["exe"] else "") + ("   [minimised]" if w["min"] else "") for w in self.wins]
            w = rsrc.pick_window(s, self.wins) if s.get("kind") == "window" else None
            now = self.wins.index(w) if w else -1
        else:
            self.wins = rsrc.list_displays()
            texts = [f"Display {i + 1}   ({d[2]} x {d[3]})" for i, d in enumerate(self.wins)]
            now = s.get("display", 0) if s.get("kind") == "display" else 0
            if k == "area" and self.box:
                now = next((i for i, (x, y, w, h) in enumerate(self.wins) if x <= self.box[0] < x + w and y <= self.box[1] < y + h), 0)
        self.cb_pick.config(values=texts)
        if was in texts:
            self.pick.set(was)
        else:
            self.pick.set(texts[now] if 0 <= now < len(texts) else "")

    def target(self):
        """The source as chosen now, without its settings."""
        k, i = self.k_now(), self.cb_pick.current()
        out = {"id": self.sid, "name": self.v["name"].get(), "kind": k, "set": {}}
        if i < 0 and k == "window" and self.src and self.src["kind"] == "window":
            return dict(out, **{x: self.src[x] for x in ("title", "exe", "cls")})      # not open now: stays as it was
        if i < 0 or i >= len(self.wins):
            raise ValueError("Choose a window from the list." if k == "window" else "Choose what to capture from the list.")
        if k == "card":
            names = rdev.list_names()
            out.update(device=i, device_name=names[i] if i < len(names) else "")
        elif k == "window":
            out.update({x: self.wins[i][x] for x in ("title", "exe", "cls")})
        elif k == "display":
            out["display"] = i
        else:
            out["box"] = self.box
        return out

    # ---- test picture
    def say(self, text, bad=False):
        self.msg.config(text=text, foreground="#c62828" if bad else "#555")

    def forget_picture(self):
        self.pic = None; self.cv.delete("all")

    def test(self, crop=False):
        """crop: the marked area alone; else, for an area, the whole display to mark it on."""
        try:
            t = self.target()
        except ValueError as e:
            self.say(str(e), True); return
        self.whole = t["kind"] == "area" and not crop
        if self.whole:
            self.origin = self.wins[self.cb_pick.current()][:2]
            t = {"kind": "display", "display": self.cb_pick.current()}
        self.say("Taking a picture…")
        out, g = [], self.app.g

        def work():
            if t["kind"] != "card":
                out.append(rsrc.picture(t)); return
            if g and g.connected and g.raw is not None and not (g.source() and g.source()["kind"] in rsrc.SCREEN) and g.a.device == t["device"]:
                out.append((g.raw.copy(), "")); return
            cap = cv2.VideoCapture(t["device"], cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY)
            try:
                w, h = self.st.get("width") or 1280, self.st.get("height") or 1024
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, w); cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
                ok, f = False, None
                for _ in range(8):
                    ok, f = cap.read() if cap.isOpened() else (False, None)
                out.append((f, "") if ok else (None, "No picture from this capture device. Check the cable."))
            finally:
                cap.release()

        def wait():
            if not self.winfo_exists():
                return
            if not out:
                self.after(80, wait); return
            self.show(*out[0])
        threading.Thread(target=work, daemon=True).start()
        wait()

    def show(self, pic, why):
        self.pic = pic
        self.cv.delete("all")
        if pic is None:
            self.say(why, True); return
        h, w = pic.shape[:2]
        self.k = min(self.PW / w, self.PH / h)
        self.img = rsplash.tk_image(self, cv2.resize(pic, (max(1, int(w * self.k)), max(1, int(h * self.k))), interpolation=cv2.INTER_AREA))
        self.cv.create_image(0, 0, anchor="nw", image=self.img)
        if self.whole:
            self.what.set("box")
            self.say("Drag a box round the radar with the mouse.")
        else:
            old = self.size
            self.size = (w, h)
            if old[0] and old != self.size and self.src:
                self.say(f"The picture is now {w} x {h} (before {old[0]} x {old[1]}). Mark the centre and the edge again.", True)
            else:
                self.say(f"{w} x {h}. Click the centre of the radar, then a point on its edge.")
            self.what.set("circle")
        self.clicks = []
        self.draw_marks()

    # ---- marking with the mouse
    def draw_marks(self):
        self.cv.delete("m")
        if self.pic is None:
            return
        k = self.k
        if self.whole:
            if self.box:
                x, y = self.box[0] - self.origin[0], self.box[1] - self.origin[1]
                self.cv.create_rectangle(x * k, y * k, (x + self.box[2]) * k, (y + self.box[3]) * k, outline="#ffc04d", width=2, tags="m")
            return
        try:
            cx, cy, r = (float(self.v[x].get()) * k for x in ("cx", "cy", "r"))
        except ValueError:
            return
        if cx or cy:
            self.cv.create_line(cx - 8, cy, cx + 8, cy, fill="#ffc04d", width=2, tags="m"); self.cv.create_line(cx, cy - 8, cx, cy + 8, fill="#ffc04d", width=2, tags="m")
            self.cv.create_oval(cx - r, cy - r, cx + r, cy + r, outline="#ffc04d", width=2, tags="m")

    def press(self, e):
        if self.pic is None:
            return
        self.start = (e.x, e.y)
        if self.what.get() == "circle" and not self.whole:
            x, y = e.x / self.k, e.y / self.k
            if len(self.clicks) != 1:
                self.clicks = [(x, y)]
                self.v["cx"].set(round(x)); self.v["cy"].set(round(y)); self.v["r"].set(0)
                self.say("Now click a point on the edge of the radar circle.")
            else:
                self.set_radius(x, y); self.clicks = []
                self.say("Check the circle. Enter the range and position, then press Save.")

    def set_radius(self, x, y):
        cx, cy = self.clicks[0]
        self.v["r"].set(round(((x - cx) ** 2 + (y - cy) ** 2) ** 0.5))

    def drag(self, e):
        if self.pic is not None and self.whole and self.what.get() == "box":
            h, w = self.pic.shape[:2]
            xs = sorted(min(max(0, v / self.k), w) for v in (self.start[0], e.x)); ys = sorted(min(max(0, v / self.k), h) for v in (self.start[1], e.y))
            self.box = [int(xs[0]) + self.origin[0], int(ys[0]) + self.origin[1], int(xs[1] - xs[0]), int(ys[1] - ys[0])]
            self.draw_marks()

    def release(self, e):
        if self.pic is not None and self.whole and self.what.get() == "box" and self.box:
            if min(self.box[2:]) < 64:
                self.box = []; self.draw_marks(); self.say("The box is too small. Drag it round the whole radar.", True); return
            self.test(crop=True)                              # now the centre, on the picture of the area alone

    # ---- save
    def save(self):
        try:
            src = self.target()
            num = {}
            for k, words, lo, hi in (("cx", "Radar centre X", -8192, 8192), ("cy", "Radar centre Y", -8192, 8192), ("r", "Radius", 0, 8192), ("range_nm", "Range", 0.05, 120),
                                     ("lat", "Latitude", -90, 90), ("lon", "Longitude", -180, 180)):
                try:
                    num[k] = float(self.v[k].get().replace(",", "."))
                except ValueError:
                    raise ValueError(f"{words} must be a number.")
                if not lo <= num[k] <= hi:
                    raise ValueError(f"{words} must be between {lo:g} and {hi:g}.")
            if num["r"] < 8:
                raise ValueError("Press Test picture, then click the radar centre and a point on its edge.")
            if not self.size[0]:
                raise ValueError("Press Test picture first.")
            src["set"] = {**self.st, "width": int(self.size[0]), "height": int(self.size[1]), "circle_cx": round(num["cx"]), "circle_cy": round(num["cy"]), "circle_r": round(num["r"]),
                          "range_nm": num["range_nm"], "orientation": self.v["orientation"].get(), "site_lat": num["lat"], "site_lon": num["lon"],
                          "area_mode": "circle" if self.round.get() else "full" if self.st["area_mode"] == "circle" else self.st["area_mode"]}
            self.app.source_saved(src, self.src)
        except ValueError as e:
            self.say(str(e), True); return
        self.destroy()
        self.app.set_status(f"Radar picture '{src['name']}' saved")
