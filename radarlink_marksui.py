#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Window part of the labels: drawing groups, places and guard zones on the picture, and their dialogs.

Mixed into the main window (radarlink_gui.App). Shapes being drawn are canvas items, so they follow the mouse
at once. While one is drawn, self.trk_mode is "shape" (circle or ellipse), "corners" (guard zone) or "place".
"""
import math
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import radarlink_marks as rmk
import radarlink_operators as rops
import radarlink_tracks as rtrk
from radarlink_basic import APP

WHO = "radar PC"
GRAB = 16                    # screen pixels round a handle that can be caught (fingers are wide)
HINTS = {"shape": "Draw across the echoes. Then drag the points to change size and angle, the middle to move it",
         "corners": "Click the corners of the guard zone, then press Done",
         "place": "Click the place on the picture (Esc: cancel)"}


class MarksUI:
    def init_marks_ui(self):
        self.shape = None                                    # being drawn: x, y, a, b, ang in picture pixels
        self.shape_for = ""                                  # "group", "zone" or the id of a group drawn again
        self.shape_grab = None
        self.corners = []
        self.spots = {}                                      # where the labels were on the last picture
        f = self.shape_bar = tk.Frame(self.canvas, bg="#10241a")
        self.btn_done = tk.Button(f, text="✓ Done", command=self.mark_done, font=("Segoe UI", 12, "bold"), bg="#1a7f37", fg="white",
                                  activebackground="#2f9a50", activeforeground="white", bd=0, padx=16, pady=5)
        self.btn_done.pack(fill="x", padx=2, pady=2)
        tk.Button(f, text="Cancel", command=self.cancel_mode, font=("Segoe UI", 12), bg="#1b3a2a", fg="#dff5e6", bd=0,
                  activebackground="#2f6a4a", activeforeground="white", padx=12, pady=5).pack(fill="x", padx=2, pady=2)
        self.canvas.bind("<Return>", lambda e: self.mark_done() if self.trk_mode in ("shape", "corners") else None)

    # ---------- the Mark menu
    def mark_menu(self):
        if not self.tracker or self.g.clean_frame is None:
            messagebox.showinfo(APP, "There is no radar picture yet."); return
        big = ("Segoe UI", 12)
        m = tk.Menu(self, tearoff=0, font=big)
        m.add_command(label="Group of targets…", command=lambda: self.shape_start("group"))
        m.add_command(label="Place (buoy, rock, harbour)…", command=lambda: self.mark_start("place"))
        m.add_command(label="Guard zone, round…", command=lambda: self.shape_start("zone"))
        m.add_command(label="Guard zone with corners…", command=lambda: self.mark_start("corners"))
        m.add_separator()
        lab = tk.Menu(m, tearoff=0, font=big)
        self.lab_vars = {}
        for k, text in rmk.LABEL_FIELDS.items():
            v = self.lab_vars[k] = tk.BooleanVar(value=k in self.lists["label_fields"])
            lab.add_checkbutton(label=text, variable=v, command=self.labels_changed)
        m.add_cascade(label="Choose labels", menu=lab)
        m.add_command(label="Places and guard zones…", command=self.marks_dialog)
        m.add_command(label="Save track history (CSV)…", command=self.history_save)
        m.tk_popup(*self.winfo_pointerxy())

    def labels_changed(self):
        self.lists["label_fields"] = [k for k in rmk.LABEL_FIELDS if self.lab_vars[k].get()]
        self.apply_live(("label_fields",), "Labels")

    # ---------- drawing
    def mark_start(self, mode):
        self.cancel_mode()
        if not self.tracker or self.g.clean_frame is None:
            messagebox.showinfo(APP, "There is no radar picture yet."); return
        self.trk_mode = mode
        self.trk_hint.config(text=HINTS[mode], font=("Segoe UI", 11, "bold"))
        if not self.full:
            self.trk_hint.pack(side="top", fill="x", before=self.canvas)
        self.canvas.config(cursor="crosshair")
        self.canvas.focus_set()
        if mode != "place":
            self.shape_bar.place(x=8, rely=0.5, anchor="w")       # beside the round picture

    def shape_start(self, what, shape=None):
        self.mark_start("shape")
        if self.trk_mode == "shape":
            self.shape_for, self.shape = what, shape
            self.draw_shape()

    def marks_cancel(self):
        self.shape, self.shape_for, self.shape_grab, self.corners = None, "", None, []
        self.shape_bar.place_forget()
        self.canvas.delete("shape")

    def to_canvas(self, x, y):
        fw, fh, s, cx, cy, _ = self.view
        return self.canvas.winfo_width() / 2 + (x - cx) * s, self.canvas.winfo_height() / 2 + (y - cy) * s

    def to_picture(self, x, y):
        """As canvas_to_picture, but also beside the picture."""
        fw, fh, s, cx, cy, _ = self.view
        return cx + (x - self.canvas.winfo_width() / 2) / s, cy + (y - self.canvas.winfo_height() / 2) / s

    def handles(self):
        g = self.shape
        s, c = math.sin(math.radians(g["ang"])), math.cos(math.radians(g["ang"]))
        return {"a": (g["x"] + g["a"] * s, g["y"] - g["a"] * c), "-a": (g["x"] - g["a"] * s, g["y"] + g["a"] * c),
                "b": (g["x"] + g["b"] * c, g["y"] + g["b"] * s), "-b": (g["x"] - g["b"] * c, g["y"] - g["b"] * s)}

    def mark_press(self, e):
        """True when the press belongs to the shape being drawn (and does not move the picture)."""
        self.shape_grab = None
        if self.trk_mode != "shape" or not self.view:
            return False
        p = self.to_picture(e.x, e.y)
        if self.shape is None:
            self.shape_grab = ("new", p)
            return True
        near = min((math.hypot(*(u - v for u, v in zip(self.to_canvas(*h), (e.x, e.y)))), k) for k, h in self.handles().items())
        g = self.shape
        if near[0] <= GRAB:
            self.shape_grab = (near[1], p)
        elif rmk.ellipse_level({"a": g["a"], "b": g["b"], "ang": g["ang"]}, p[0] - g["x"], g["y"] - p[1]) <= 1:
            self.shape_grab = ("move", (p[0] - g["x"], p[1] - g["y"]))
        return self.shape_grab is not None

    def mark_drag(self, e):
        if not self.shape_grab:
            return False
        how, p0 = self.shape_grab
        x, y = self.to_picture(e.x, e.y)
        g = self.shape
        if how == "new":
            a, b = abs(x - p0[0]) / 2, abs(y - p0[1]) / 2
            if e.state & 1:                                  # Shift: a circle
                a = b = max(a, b)
            self.shape = {"x": (x + p0[0]) / 2, "y": (y + p0[1]) / 2, "a": max(b, 1), "b": max(a, 1), "ang": 0.0}
        elif how == "move":
            g["x"], g["y"] = x - p0[0], y - p0[1]
        else:
            dx, dy = x - g["x"], y - g["y"]
            if how[0] == "-":
                dx, dy = -dx, -dy
            d = math.hypot(dx, dy)
            if d > 3:
                key = how[-1]
                g[key] = d
                g["ang"] = (math.degrees(math.atan2(dx, -dy)) - (90 if key == "b" else 0)) % 360
        self.draw_shape()
        return True

    def mark_release(self, e):
        """True when the release was for a mark and is dealt with."""
        if self.trk_mode == "shape":
            if self.shape_grab and self.shape_grab[0] == "new" and self.shape and min(self.shape["a"], self.shape["b"]) * self.view[2] < 8:
                self.shape = None                            # only a touch: try again
                self.draw_shape()
            self.shape_grab = None
            return True
        if self.trk_mode not in ("corners", "place") or self.dragged:
            return False
        pt = self.canvas_to_picture(e.x, e.y)
        if not pt:
            self.set_status("That point is outside the picture"); return True
        if self.trk_mode == "corners":
            if len(self.corners) < rmk.MAX_POINTS:
                self.corners.append(pt)
                self.draw_shape()
            return True
        self.cancel_mode()
        name = simpledialog.askstring(APP, "Name of the place:", parent=self)
        if name:
            self.trk_do(lambda k: k.place_add(pt[0], pt[1], name, WHO))
        return True

    def draw_shape(self):
        c = self.canvas
        c.delete("shape")
        if not self.view:
            return
        if self.shape:
            pts = [self.to_canvas(*p) for p in rmk.ellipse_px(self.shape, 60)]
            c.create_polygon([v for p in pts for v in p], outline="white", fill="", width=2, tags="shape")
            for x, y in (self.to_canvas(*h) for h in self.handles().values()):
                c.create_oval(x - 7, y - 7, x + 7, y + 7, fill="white", outline="#1a7f37", width=2, tags="shape")
        pts = [self.to_canvas(*p) for p in self.corners]
        if len(pts) > 1:
            c.create_line([v for p in pts + (pts[:1] if len(pts) > 2 else []) for v in p], fill="white", width=2, tags="shape")
        for x, y in pts:
            c.create_oval(x - 5, y - 5, x + 5, y + 5, fill="white", tags="shape")

    def mark_done(self):
        mode, g, what, pts = self.trk_mode, self.shape, self.shape_for, self.corners
        if mode == "shape" and not g:
            self.set_status("Draw the shape on the picture first"); return
        if mode == "corners" and len(pts) < 3:
            self.set_status("A guard zone needs at least 3 corners"); return
        self.cancel_mode()
        if mode == "corners" or what == "zone":
            zid = self.trk_do(lambda k: k.zone_add(pts if mode == "corners" else rmk.ellipse_px(g, 36), who=WHO))
            if zid:
                self.zone_form(zid, new=True)
        elif what == "group":
            shape = (g["x"], g["y"], g["a"], g["b"], g["ang"])
            duty = rops.public(self.operators.duty)
            try:
                gid = self.tracker.group_add(*shape, who=WHO, operator=duty)
            except ValueError as e:
                if "no echo" not in str(e):
                    messagebox.showerror(APP, str(e)); return
                if not messagebox.askyesno(APP, "There is no echo inside the shape.\n\nMark it as a fixed area (fishing ground, anchorage)?"):
                    return
                gid = self.trk_do(lambda k: k.group_add(*shape, kind="fixed", who=WHO, operator=duty))
            self._trk_ver = -1
            if gid:
                self.mark_form(gid, new=True)
        else:
            self.trk_do(lambda k: k.group_shape(what, g["x"], g["y"], g["a"], g["b"], g["ang"], WHO))

    # ---------- what is under the mouse
    def mark_near(self, x, y):
        """Group or place under the mouse (tracks are looked for first, see trk_near)."""
        if not self.tracker or not self.view:
            return None
        px, py = self.to_picture(x, y)
        marks = self.g.marks(trail=False)
        for p in marks["places"]:
            if math.hypot(p["x"] - px, p["y"] - py) * self.view[2] < 15:
                return p
        inside = [g for g in marks["groups"] if rmk.ellipse_level(g, px - g["x"], g["y"] - py) <= 1.05]
        return min(inside, key=lambda g: g["a"] * g["b"]) if inside else None

    def known(self, tid):
        """Present data of a track or group."""
        if not self.g or not tid:
            return None
        return next((t for t in self.g.track_list(trail=False) + self.g.marks(trail=False)["groups"] if t["id"] == tid), None)

    def add_mark_menu(self, m, d):
        """Entries of the right-click menu for a group or place."""
        if "kind" in d:
            m.add_command(label=f"{d['id']} {d['name']} ({rtrk.state_text(d)})", state="disabled")
            m.add_command(label="Label…", command=lambda: self.mark_form(d["id"]))
            m.add_command(label="Move, resize or turn…", command=lambda: self.trk_reclick(d["id"]))
            if d["state"] != "tracking":
                m.add_command(label="Confirm", command=lambda: self.trk_do(lambda k: k.confirm(d["id"], WHO)))
            m.add_command(label="Delete group", command=lambda: self.trk_drop(d["id"]))
        else:
            m.add_command(label=f"{d['id']} {d['name']}", state="disabled")
            m.add_command(label="Rename place…", command=lambda: self.place_rename(d))
            m.add_command(label="Delete place", command=lambda: self.mark_delete(d["id"], d["name"]))

    def place_rename(self, d):
        name = simpledialog.askstring(APP, "Name of the place:", initialvalue=d["name"], parent=self)
        if name:
            self.trk_do(lambda k: k.mark_edit(d["id"], WHO, name=name))

    def mark_delete(self, mid, name, parent=None):
        if messagebox.askyesno(APP, f"Delete {name} ({mid})?", parent=parent or self):
            self.trk_do(lambda k: k.mark_drop(mid, WHO))

    # ---------- dialogs
    def form(self, title, new=None):
        d = tk.Toplevel(self); d.title(title); d.transient(self); d.resizable(False, False)
        f = ttk.Frame(d, padding=14); f.pack()
        msg = ttk.Label(f, text="", foreground="#c62828", wraplength=340)
        return d, f, msg

    def run_form(self, d, f, msg, row, save, discard=None, first=None):
        """Buttons at the bottom; waits until the dialog is closed. Esc leaves things as they are."""
        msg.grid(row=row, column=0, columnspan=2, sticky="w")
        bf = ttk.Frame(f); bf.grid(row=row + 1, column=0, columnspan=2, sticky="e", pady=(10, 0))

        def ok(_=None):
            try:
                save()
            except ValueError as e:
                msg.config(text=str(e)); return
            self._trk_ver = -1
            d.destroy()

        if discard:
            ttk.Button(bf, text="Remove it again", command=lambda: (d.destroy(), discard())).pack(side="left", padx=(0, 20))
        ttk.Button(bf, text="Save", command=ok).pack(side="left", padx=4)
        ttk.Button(bf, text="Close" if discard else "Cancel", command=d.destroy).pack(side="left")
        d.bind("<Return>", ok); d.bind("<Escape>", lambda e: d.destroy())
        self.place_dialog(d)
        d.grab_set()
        if first:
            first.focus_set(); first.select_range(0, "end")
        self.wait_window(d)

    def mark_form(self, tid, new=False):
        """Name, type, identity and note of a track or group."""
        t, k = self.known(tid), self.tracker
        if not t:
            return
        group = "kind" in t
        d, f, msg = self.form(f"{'New ' if new else ''}{'group' if group else 'track'} {tid}".capitalize() if new else f"{tid} {t['name']}")
        fnt = ("Segoe UI", 12)
        names, idents = list(rmk.TYPES.values()), list(rmk.IDENTITIES.values())
        v = {"name": tk.StringVar(value="" if new and t["name"] == tid else t["name"]), "type": tk.StringVar(value=rmk.TYPES[t["type"]]),
             "identity": tk.StringVar(value=rmk.IDENTITIES[t["identity"]]), "note": tk.StringVar(value=t["note"])}
        row = 0
        for key, text, values in (("name", "Name", None), ("type", "Type", names), ("identity", "Identity", idents), ("note", "Note", None)):
            ttk.Label(f, text=text).grid(row=row, column=0, sticky="w")
            w = (ttk.Combobox(f, textvariable=v[key], values=values, state="readonly", width=24, font=fnt) if values else
                 ttk.Entry(f, textvariable=v[key], width=26, font=fnt))
            w.grid(row=row, column=1, pady=4, padx=(10, 0), sticky="w")
            first = w if key == "name" else first
            row += 1
        if group:
            v["kind"] = tk.StringVar(value=t["kind"])
            v["count"] = tk.StringVar(value=t["count"] if t["count_by"] == "operator" else "")
            ttk.Label(f, text="Targets").grid(row=row, column=0, sticky="w")
            cf = ttk.Frame(f); cf.grid(row=row, column=1, sticky="w", padx=(10, 0), pady=4)
            ttk.Entry(cf, textvariable=v["count"], width=6, font=fnt).pack(side="left")
            ttk.Label(cf, text="empty: counted by RadarLink", foreground="#555").pack(side="left", padx=6)
            kf = ttk.Frame(f); kf.grid(row=row + 1, column=1, sticky="w", padx=(10, 0))
            ttk.Radiobutton(kf, text="Follows its echoes", variable=v["kind"], value="moving").pack(anchor="w")
            ttk.Radiobutton(kf, text="Stays in place", variable=v["kind"], value="fixed").pack(anchor="w")
            row += 2

        def save():
            more = {"count": v["count"].get().strip() or None, "kind": v["kind"].get()} if group else {}
            pick = lambda table, key: next(i for i, text in table.items() if text == v[key].get())
            k.edit(tid, v["name"].get(), v["note"].get(), WHO, pick(rmk.TYPES, "type"), pick(rmk.IDENTITIES, "identity"), **more)

        self.run_form(d, f, msg, row, save, (lambda: self.trk_do(lambda q: q.drop(tid, WHO))) if new else None, first)

    def zone_form(self, zid, new=False, parent=None):
        z = next((z for z in self.g.marks(trail=False)["zones"] if z["id"] == zid), None)
        if not z:
            return
        d, f, msg = self.form(f"{'New guard' if new else 'Guard'} zone {zid}")
        name, mode, on = tk.StringVar(value=z["name"]), tk.StringVar(value=z["mode"]), tk.BooleanVar(value=z["on"])
        ttk.Label(f, text="Name").grid(row=0, column=0, sticky="w")
        e = ttk.Entry(f, textvariable=name, width=26, font=("Segoe UI", 12)); e.grid(row=0, column=1, pady=4, padx=(10, 0))
        ttk.Radiobutton(f, text="Alert when a track or group enters", variable=mode, value="enter").grid(row=1, column=1, sticky="w", padx=(10, 0))
        ttk.Radiobutton(f, text="Alert when a track or group leaves", variable=mode, value="leave").grid(row=2, column=1, sticky="w", padx=(10, 0))
        ttk.Checkbutton(f, text="Switched on", variable=on).grid(row=3, column=1, sticky="w", padx=(10, 0), pady=(4, 0))
        ttk.Label(f, text="Ships without a track give no alert.", foreground="#555").grid(row=4, column=1, sticky="w", padx=(10, 0))
        k = self.tracker
        self.run_form(d, f, msg, 5, lambda: k.mark_edit(zid, WHO, name.get(), mode.get(), on.get()),
                      (lambda: self.trk_do(lambda q: q.mark_drop(zid, WHO))) if new else None, e)

    def marks_dialog(self):
        """List of the places and guard zones."""
        d = tk.Toplevel(self); d.title("Places and guard zones"); d.transient(self); d.resizable(False, False)
        f = ttk.Frame(d, padding=12); f.pack()
        tv = ttk.Treeview(f, columns=("name", "what"), height=10, selectmode="browse")
        for c, t, w in (("#0", "Id", 60), ("name", "Name", 190), ("what", "", 220)):
            tv.heading(c, text=t, anchor="w"); tv.column(c, width=w, anchor="w")
        tv.grid(row=0, column=0)
        found = {}

        def load():
            found.clear(); tv.delete(*tv.get_children())
            m = self.g.marks(trail=False) if self.g else {"zones": [], "places": []}
            for z in m["zones"]:
                found[z["id"]] = z
                tv.insert("", "end", iid=z["id"], text=z["id"], values=(z["name"], f"Guard zone, {'entering' if z['mode'] == 'enter' else 'leaving'}"
                                                                        + ("" if z["on"] else " (off)")))
            for p in m["places"]:
                found[p["id"]] = p
                tv.insert("", "end", iid=p["id"], text=p["id"], values=(p["name"], f"Place, {p['brg']:.0f}° {p['dist']:.2f} NM"))

        def picked(delete=False):
            s = tv.selection()
            if not s or not self.tracker:
                return
            m = found[s[0]]
            if delete:
                self.mark_delete(m["id"], m["name"], d)
            elif "mode" in m:
                self.zone_form(m["id"])
            else:
                self.place_rename(m)
            if d.winfo_exists():
                load(); d.grab_set()

        bf = ttk.Frame(f); bf.grid(row=1, column=0, sticky="e", pady=(8, 0))
        ttk.Button(bf, text="Change…", command=picked).pack(side="left", padx=4)
        ttk.Button(bf, text="Delete", command=lambda: picked(True)).pack(side="left", padx=4)
        ttk.Button(bf, text="Close", command=d.destroy).pack(side="left", padx=4)
        d.bind("<Escape>", lambda e: d.destroy()); tv.bind("<Double-Button-1>", lambda e: picked())
        load(); self.place_dialog(d); d.grab_set()

    def history_save(self):
        if not self.tracker:
            return
        p = filedialog.asksaveasfilename(parent=self, title="Save the track history", defaultextension=".csv", filetypes=[("Excel (CSV)", "*.csv")],
                                         initialfile=time.strftime("track_history_%Y%m%d_%H%M%S.csv"))
        if p:
            try:
                with open(p, "wb") as f:
                    f.write(self.tracker.history.export())
                self.set_status(f"History saved: {p}")
            except OSError as e:
                messagebox.showerror(APP, f"The file could not be saved: {e}")
