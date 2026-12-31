# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Where the buttons of the RadarLink window are (mixed into the App class of radarlink_gui). Only the arrangement: to
move, regroup or rename the groups change the lists SIDE and BARS here; what a button does is not touched.

* side - buttons left and right of the radar, which uses the full height (wide displays)
* bars - buttons above and below the radar (square displays)
* full - only the radar (its own menu line is in radarlink_basic)

The window takes the arrangement that makes the radar largest. Every button exists once, in self.w; its parent is the
window itself, so that it can be put into any panel."""
from tkinter import ttk

GAP = "gap"                                                # the free space between the upper and the lower buttons
SIDE = {
    "basic": {"left": ["site", "dev", "run", "snap", GAP, "op", "addr", "login", "about"],
              "right": ["state", "time", "stats", "msg", GAP, "add", "mark", "range", "table", "alert", "view", ("zo", "zi"), "fit", "full"]},
    "admin": {"left": ["site", "dev", "run", "snap", "web", "panel", "save", "apply", GAP, "op", "addr", "out", "about"],
              "right": ["state", "time", "stats", "msg", GAP, "add", "mark", "range", "table", "alert", "view", ("zo", "zi"), "fit", "full", "preview"]},
}
BARS = {
    "basic": {"top": ["dev", "run", "add", "mark", "snap", "full", "op"], "top_right": ["state", "login", "about"],
              "low": ["zo", "zi", "fit", "range", "zoom", "table", "alert", "view", "tip"], "low_right": ["preview"]},
    "admin": {"top": ["start", "stop", "apply", "save", "web", "snap", "panel", "full", "op", "out"], "top_right": ["state"],
              "low": ["zo", "zi", "fit", "range", "mark", "zoom", "table", "alert", "view", "tip"], "low_right": ["preview"]},
}
PANEL_W = 172                                              # width of a side panel
BAR_H = 104                                                # height of the bars above and below
TABLE_SIDE = {"#0": 52, "name": 84, "brg": 52, "dist": 58, "spd": 50, "crs": 50, "cpa": 50, "state": 64}
TABLE_BARS = {"#0": 75, "name": 110, "type": 75, "ident": 70, "brg": 70, "dist": 75, "spd": 70, "crs": 65, "cpa": 65, "tcpa": 70, "state": 80, "note": 110}
SHORT = {"brg": "Brg (°)", "dist": "Rng (NM)", "spd": "Spd (kn)", "crs": "Crs (°)", "cpa": "CPA"}


def side_better(w, h, ratio, side_now=False):
    """True when the radar (width / height = ratio) is larger with side panels in a window of w x h."""
    a, b = min((w - 2 * PANEL_W) / ratio, h), min(w / ratio, h - BAR_H)
    return a > b * (0.97 if side_now else 1.03)


class LayoutUI:
    def init_layout(self):
        """Called when all buttons are made (self.w)."""
        self.left_bar, self.right_bar = ttk.Frame(self, padding=6), ttk.Frame(self, padding=6)
        self.top_bar, self.zoom_bar, self.status_bar = ttk.Frame(self, padding=6), ttk.Frame(self, padding=(4, 0)), ttk.Frame(self, padding=(6, 2))
        for p in (self.left_bar, self.right_bar):
            p.width = ttk.Frame(p, width=PANEL_W - 12, height=1)
            p.gap = ttk.Frame(p)
        self.zoom_row = ttk.Frame(self)
        self.side, self._look = True, None
        self.extra = {"alarm": False, "hint": False, "ho": False, "table": False}
        self.heads = {c: self.tv_trk.heading(c, "text") for c in self.tv_trk.cget("columns")}
        self.bind("<Configure>", lambda e: self.fit_layout() if e.widget is self else None, add="+")

    def picture_ratio(self):
        g = self.g
        if g and g.out_size[0]:
            return g.out_size[0] / g.out_size[1]
        return 1.0 if self.v["area_mode"].get() == "circle" else 1.25

    def fit_layout(self):
        """Another arrangement when the window or the picture has got another shape. Called often, does little."""
        if not self.full and self._look and self.winfo_height() > 200:
            side = side_better(self.winfo_width(), self.winfo_height(), self.picture_ratio(), self.side)
            if side != self.side:
                self.side = side
                self.arrange()
            elif self.side:
                self.table_rows()

    def show_bars(self):
        """The buttons that belong to the mode."""
        self._look = (self.mode, self.full)
        self.arrange()

    def arrange(self):
        for w in (*self.w.values(), self.left_bar, self.right_bar, self.top_bar, self.zoom_bar, self.status_bar, self.body, self.zoom_row,
                  self.alarm_bar, self.trk_hint, self.lbl_ho, self.trk_frame,
                  self.left_bar.width, self.left_bar.gap, self.right_bar.width, self.right_bar.gap):
            w.pack_forget()
        self.right.config(padding=0 if self.full or self.side else (4, 2))
        if not self.full:
            (self.arrange_side if self.side else self.arrange_bars)()
        self.body.pack(fill="both", expand=True)
        self.table_look()
        for key in self.extra:
            self.pack_extra(key)
        self.show_address()

    def put(self, key, where, side_style, **pack):
        w = self.w[key]
        if w.winfo_class() == "TButton":
            w.config(style="Side.TButton" if side_style else "Big.TButton" if self.mode == "basic" and where is self.top_bar else "TButton")
        w.pack(in_=where, **pack)
        w.lift()                                           # above the panel it is put into

    def arrange_side(self):
        want = SIDE[self.mode]
        self.left_bar.pack(side="left", fill="y"); self.right_bar.pack(side="right", fill="y")
        for bar, keys in ((self.left_bar, want["left"]), (self.right_bar, want["right"])):
            bar.width.pack(side="top")
            low = keys[keys.index(GAP) + 1:]
            for key in reversed(low):                      # from the bottom up: they keep their place when space is short
                if isinstance(key, tuple):
                    self.zoom_row.pack(in_=bar, side="bottom", fill="x", pady=2); self.zoom_row.lift()
                    for k in key:
                        self.put(k, self.zoom_row, True, side="left", fill="x", expand=True)
                else:
                    self.put(key, bar, True, side="bottom", fill="x", pady=2)
            for key in keys[:keys.index(GAP)]:
                self.put(key, bar, True, side="top", fill="x", pady=2)
            bar.gap.pack(side="top", fill="both", expand=True)

    def arrange_bars(self):
        want = BARS[self.mode]
        self.top_bar.pack(side="top", fill="x")
        self.status_bar.pack(side="bottom", fill="x")
        self.zoom_bar.pack(side="bottom", fill="x", pady=(2, 0))
        for bar, keys, right in ((self.top_bar, want["top"], want["top_right"]), (self.zoom_bar, want["low"], want["low_right"]),
                                 (self.status_bar, ["addr", "stats"], ["msg"])):
            for key in right:
                self.put(key, bar, False, side="right", padx=2)
            for key in keys:
                self.put(key, bar, False, side="left", padx=2)

    # ---- things that come and go: alert message, hint, handover, tracks table
    def show_extra(self, key, on):
        on = bool(on)
        if self.extra[key] != on:
            self.extra[key] = on
            self.pack_extra(key)

    def pack_extra(self, key):
        w = {"alarm": self.alarm_bar, "hint": self.trk_hint, "ho": self.lbl_ho, "table": self.trk_frame}[key]
        w.pack_forget()
        if not self.extra[key] or self.full:
            self.wrap_texts(); self.table_rows()
            return
        if self.side:
            first = key in ("alarm", "hint")               # these must be seen: they get their space before all others
            w.pack(in_=self.right_bar, side="top", fill="x", pady=3, **({"after": self.right_bar.width} if first else {"before": self.right_bar.gap}))
            self.table_rows()
        elif key in ("alarm", "hint"):
            w.pack(in_=self.right, side="top", fill="x", before=self.canvas)
        else:
            w.pack(in_=self.right, side="bottom", fill="x", pady=(2, 0), before=self.canvas)
        w.lift()
        self.wrap_texts()

    def wrap_texts(self):
        """Texts in a side panel get lines that fit; the panel is wider while the tracks table is open."""
        w = (sum(TABLE_SIDE.values()) if self.extra["table"] else PANEL_W - 14) if self.side else 900
        for x in (self.alarm_txt, self.trk_hint, self.lbl_ho, self.lbl_stats, self.lbl_msg):
            x.config(wraplength=w - 8)
        self.lbl_site.config(wraplength=PANEL_W - 16)

    def table_rows(self):
        used = (590 if self.mode == "basic" else 640) + 80 * self.extra["alarm"] + 40 * self.extra["hint"]
        n = max(2, min(16, (self.winfo_height() - used) // 20 + 3)) if self.side else 4
        if int(self.tv_trk.cget("height")) != n:
            self.tv_trk.config(height=n)

    def table_look(self):
        cols = TABLE_SIDE if self.side else TABLE_BARS
        self.tv_trk.config(displaycolumns=[c for c in cols if c != "#0"])
        for c, w in cols.items():
            self.tv_trk.column(c, width=w, minwidth=30, stretch=c == ("name" if self.side else "note"))
            if c != "#0":
                self.tv_trk.heading(c, text=SHORT.get(c, self.heads[c]) if self.side else self.heads[c])
        self.table_rows()
        self.tv_trk.pack_forget(); self.trk_buttons.pack_forget()
        self.tv_trk.pack(side="top" if self.side else "left", fill="x", expand=True)
        self.trk_buttons.pack(side="top" if self.side else "left", fill="x" if self.side else "y", padx=0 if self.side else 4, pady=3 if self.side else 0)
        for i, b in enumerate(self.trk_buttons.winfo_children()):
            n = 3 if self.side else 2
            b.grid(row=i // n, column=i % n, padx=1, pady=1, sticky="ew")
        for i in range(3):
            self.trk_buttons.columnconfigure(i, weight=1 if self.side else 0)
        for x in self.alarm_bar.winfo_children():
            if x.winfo_manager() and x is not self.alarm_txt:
                x.pack_configure(side="left" if self.side else "right")
        self.alarm_txt.pack_configure(side="top" if self.side else "left")
        self.wrap_texts()
