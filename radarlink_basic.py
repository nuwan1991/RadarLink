# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""The everyday side of the RadarLink window (mixed into the App class of radarlink_gui):

* basic screen  - what an ordinary user sees: capture device, start / stop, add track, snapshot,
                  full screen, operator, about. It uses the settings made by the admin.
* administrator sign-in   - shows every setting. Same user list as the web pages. Back to basic on log out or
                  after 10 minutes without use.
* operator      - number, rank and name of the person on duty; optional, with an amber reminder.
* full screen   - only the picture and one menu line at the top that hides itself; the user chooses what is written over it.

The basic screen is used only once an admin with an own password exists, so nobody can be locked out.
It keeps ordinary users away from the settings; it does not protect against someone who may edit the files
of this Windows account.
"""
import base64, threading, time
import tkinter as tk
from tkinter import ttk, messagebox

import cv2
import numpy as np

import radarlink_about as about
import radarlink_accounts as racc
import radarlink_devices as rdev
import radarlink_operators as rops
import radarlink_server as rs
import radarlink_tracks as rtrk

APP = about.APP_NAME
ADMIN_IDLE_S = 600
LINE_HIDE_S = 5
AMBER_BG, RED_BG, GREEN_BG = "#b36b00", "#c62828", "#1a7f37"
FS_FONT = ("Segoe UI", 13)
FS_BOLD = ("Segoe UI", 13, "bold")


def cut(text, n):
    return text if len(text) <= n else text[:n - 1] + "…"


class BasicScreen:
    # ================================================================= basic bar
    def build_basic(self):
        """The bar of the basic screen (the admin toolbar takes its place after the administrator sign-in)."""
        ttk.Style(self).configure("Big.TButton", font=("Segoe UI", 11), padding=(9, 8), width=0)
        bar = self.basic_bar = ttk.Frame(self, padding=6)
        big = lambda text, cmd: ttk.Button(bar, text=text, command=cmd, style="Big.TButton")
        self.bb_dev = big("Capture device ▾", self.device_menu); self.bb_dev.pack(side="left")
        self.bb_run = big("▶ Start", self.toggle_run); self.bb_run.pack(side="left", padx=(5, 0))
        self.bb_add = big("+ Track", self.trk_add_mode); self.bb_add.pack(side="left", padx=(5, 0))
        self.bb_mark = big("Mark ▾", self.mark_menu); self.bb_mark.pack(side="left", padx=(5, 0))
        big("Snapshot ▾", self.snapshot_menu).pack(side="left", padx=(5, 0))
        big("⛶ Full screen", lambda: self.toggle_full(True)).pack(side="left", padx=(5, 0))
        self.bb_op = tk.Button(bar, font=("Segoe UI", 11), padx=9, pady=6, relief="groove", command=self.operator_dialog)
        self.bb_op.pack(side="left", padx=(5, 0))
        self.bb_state = tk.Label(bar, text=" STOPPED ", bg="#777", fg="white", font=("Segoe UI", 11, "bold"), pady=6)
        self.bb_state.pack(side="right")
        big("Administrator sign-in", self.admin_login).pack(side="right", padx=(0, 6))
        big("About", self.about_dialog).pack(side="right", padx=(0, 5))
        self.op_bg = self.bb_op.cget("bg")

        # the admin toolbar gets the operator and a way back
        self.ab_op = tk.Button(self.top_bar, relief="groove", padx=6, pady=1, command=self.operator_dialog)
        self.ab_op.pack(side="left", padx=(4, 0))
        self.ab_out = ttk.Button(self.top_bar, text="Sign out", command=self.logout_pressed)

        self.auth = racc.Authenticator(lambda: self.lists["users"],
                                       lambda ev, user, addr, how: self.seclog.add("admin " + ev + " at the radar PC", user, "radar PC"))
        self.mode, self.admin_name = "admin", ""
        self.last_use = time.time()
        for ev in ("<KeyPress>", "<ButtonPress>", "<Motion>", "<MouseWheel>"):
            self.bind_all(ev, self.used, add="+")
        self.dev_names = []
        self.closed_alarms = set()
        self.full = False
        self.build_fs_line()
        self.refresh_names()

    def used(self, _=None):
        self.last_use = time.time()

    def own_admins(self):
        """Admins with a password of their own."""
        return [u for u in racc.admins(self.lists["users"]) if not u.get("default")]

    def basic_allowed(self):
        return bool(self.v["basic_on"].get()) and bool(self.own_admins())

    def set_mode(self, mode):
        self.mode = mode
        basic = mode == "basic"
        if not self.full:
            self.show_bars()
        if basic:
            self.show_panel(False, keep=True)
        else:
            self.show_panel(self.panel_open)
        self.show_mode_note()
        self.alerts_reset()
        self.show_address()
        if not basic:
            self.tell_address()

    def show_bars(self):
        """The bar that belongs to the mode, above the picture."""
        (self.top_bar if self.mode == "basic" else self.basic_bar).pack_forget()
        (self.basic_bar if self.mode == "basic" else self.top_bar).pack(side="top", fill="x", before=self.body)
        if self.mode == "admin":
            self.ab_out.pack(side="left", padx=4)
        else:
            self.ab_out.pack_forget()

    def show_mode_note(self):
        if not self.v["basic_on"].get():
            t = "Off: this window always shows every setting."
        elif self.own_admins():
            t = "On: RadarLink opens in the basic screen; settings need the administrator sign-in."
        else:
            t = "Waiting: press Sign out to set your own administrator password. Until then every setting is shown."
        self.lbl_basic.config(text=t)

    # ================================================================= administrator sign-in
    def admin_login(self):
        if self.mode == "admin":
            return
        d = tk.Toplevel(self); d.title("Administrator sign-in"); d.transient(self); d.resizable(False, False)
        f = ttk.Frame(d, padding=14); f.pack()
        vn, vp = tk.StringVar(), tk.StringVar()
        ttk.Label(f, text="User name").grid(row=0, column=0, sticky="w")
        en = ttk.Entry(f, textvariable=vn, width=26, font=("Segoe UI", 11)); en.grid(row=0, column=1, pady=3, padx=(8, 0))
        ttk.Label(f, text="Password").grid(row=1, column=0, sticky="w")
        ep = ttk.Entry(f, textvariable=vp, width=26, show="•", font=("Segoe UI", 11)); ep.grid(row=1, column=1, pady=3, padx=(8, 0))
        msg = ttk.Label(f, text="", foreground="#c62828", wraplength=300); msg.grid(row=2, column=0, columnspan=2, sticky="w")
        bf = ttk.Frame(f); bf.grid(row=3, column=0, columnspan=2, sticky="e", pady=(8, 0))
        result = []

        def work(header):                                 # checking takes a moment; the picture keeps moving
            result.append(self.auth.login(header, "radar PC"))

        def wait():
            if not d.winfo_exists():
                return
            if not result:
                d.after(50, wait); return
            user, why = result.pop()
            if user and user["role"] == "admin":
                d.destroy()
                self.admin_name = user["name"]
                self.used(); self.set_mode("admin")
                self.operators.log("administrator sign-in", user["name"])
                self.set_status(f"Signed in as {user['name']}"); return
            msg.config(text="Too many wrong passwords. Try again in 5 minutes." if why == "locked" else
                       "This account is not an administrator." if user else "Wrong user name or password.")
            ok.config(state="normal"); vp.set(""); ep.focus_set()

        def go(_=None):
            if str(ok.cget("state")) == "disabled":
                return
            ok.config(state="disabled"); msg.config(text="")
            h = "Basic " + base64.b64encode(f"{vn.get().strip()}:{vp.get()}".encode()).decode()
            threading.Thread(target=work, args=(h,), daemon=True).start()
            wait()
        ok = ttk.Button(bf, text="Sign in", command=go); ok.pack(side="left", padx=4)
        ttk.Button(bf, text="Cancel", command=d.destroy).pack(side="left")
        d.bind("<Return>", go); d.bind("<Escape>", lambda e: d.destroy())
        self.place_dialog(d); en.focus_set(); d.grab_set()

    def logout_pressed(self):
        """Log out; the first time this also sets the admin password, as nobody could log in again without one."""
        if not self.own_admins():
            u = next(iter(racc.admins(self.lists["users"])), None)
            if not messagebox.askyesno(APP, "Before the first sign-out, set your own administrator password. You will need it to "
                                            "open the settings again.\n\nSet it now?"):
                return
            r = self.user_dialog(f"Administrator password for user '{u['name']}'" if u else "Add the administrator",
                                 name=u["name"] if u else None, role=None if u else "admin")
            if not r:
                return
            if u:
                racc.set_password(u, r["password"])
            elif r["role"] != "admin" or any(x["name"].lower() == r["name"].lower() for x in self.lists["users"]):
                messagebox.showerror(APP, "Use a new user name and the role admin (administrator)."); return
            else:
                self.lists["users"].append(racc.make_user(r["name"], r["password"], "admin"))
            self.users_changed("Administrator password set")
        if not self.v["basic_on"].get():
            if not messagebox.askyesno(APP, "The basic screen is turned off. Turn it on and sign out?"):
                return
            self.v["basic_on"].set(True)
        self.admin_logout()

    def admin_logout(self, idle=False):
        """Back to the basic screen. Like closing the window, this saves the settings shown."""
        if self.mode != "admin" or not self.basic_allowed():
            return
        for w in self.winfo_children():                   # e.g. "Add user" left open by the admin
            if isinstance(w, tk.Toplevel):
                w.destroy()
        try:
            self.write_cfg(self.collect())
        except (ValueError, OSError):                     # something half typed: back to the saved settings
            saved = self.load_cfg()
            for k, var in self.v.items():
                if k in saved:
                    var.set(saved[k])
        self.operators.log("admin logout", self.admin_name + (" (10 minutes without use)" if idle else ""))
        self.sec("admin log out at the radar PC", "10 minutes without use" if idle else "")
        self.admin_name = ""
        self.set_mode("basic")
        self.set_status("Administrator signed out after 10 minutes without use" if idle else "Administrator signed out")

    # ================================================================= capture device
    def refresh_names(self):
        """Device names in the background (they change when a card is plugged in or out)."""
        def work():
            names = rdev.list_names()
            try:
                self.after(0, done, names)
            except (RuntimeError, tk.TclError):
                pass                                       # window closed meanwhile

        def done(names):
            self.dev_names = names
            self._names_t = time.time()
        self._names_t = time.time()
        threading.Thread(target=work, daemon=True).start()

    def device_no(self):
        try:
            return int(self.v["device"].get())
        except ValueError:
            return 0

    def device_name(self, i=None):
        i = self.device_no() if i is None else i
        return self.dev_names[i] if 0 <= i < len(self.dev_names) else f"Device {i} not found" if self.dev_names else f"Device {i}"

    def device_menu(self):
        names = rdev.list_names()
        self.dev_names = names
        m = tk.Menu(self, tearoff=0, font=("Segoe UI", 12))
        cur = self.device_no()
        for i, n in enumerate(names):
            m.add_command(label=f"{'●' if i == cur else '   '}  {n}   (device {i})", command=lambda i=i: self.use_device(i))
        if not names:
            m.add_command(label="No capture device found. Check the USB cable.", state="disabled")
        m.tk_popup(self.bb_dev.winfo_rootx(), self.bb_dev.winfo_rooty() + self.bb_dev.winfo_height())

    def use_device(self, i):
        old = self.device_no()
        if i == old:
            return
        self.v["device"].set(str(i))
        if self.g:                                        # only the capture device is re-opened
            if not self.save_cfg(quiet=True):
                return
            try:
                rs.apply_settings(self.g.a, self.g, self.stats["hub"], self.stats, {"device": i})
                self.seen_version = self.stats["version"]
            except ValueError as e:
                messagebox.showerror(APP, str(e)); return
        else:
            self.lists["png_palette"] = []                # other picture: learn the colours again
            if not self.save_cfg(quiet=True):
                return
            self.operators.log("capture device changed", f"device {old} to {i}")
        self.set_status(f"Capture device: {self.device_name(i)}")

    # ================================================================= start / stop, tracks
    def toggle_run(self):
        if not self.g:
            self.start()
        elif messagebox.askyesno(APP, "Stop streaming? Viewers lose the picture and recording stops."):
            self.stop()

    def trk_add_mode(self):
        """The next click on the picture starts a new track (click the button again, or Esc, to cancel)."""
        if self.trk_mode == "add":
            self.cancel_mode(); return
        if not self.tracker or self.g.clean_frame is None:
            messagebox.showinfo(APP, "There is no radar picture yet."); return
        self.cancel_mode()
        self.trk_mode = "add"
        self.canvas.config(cursor="crosshair")
        self.trk_hint.config(text="Touch the target on the picture to start a track (Esc: cancel)", font=("Segoe UI", 12, "bold"))
        if not self.full:
            self.trk_hint.pack(side="top", fill="x", before=self.canvas)

    # ================================================================= alert message
    def open_alarms(self, alarms):
        """The alarms whose message has not been closed here. A new alarm has a new id, so it shows again."""
        self.closed_alarms &= {a["id"] for a in alarms}
        return [a for a in alarms if a["id"] not in self.closed_alarms]

    def close_alarms(self):
        """Close the alert message: silences it and takes it off this screen. The track stays marked."""
        if not self.tracker:
            return
        self.closed_alarms |= {a["id"] for a in self.tracker.snapshot()[1]}
        self.trk_silence()
        self._trk_ver = -1

    # ================================================================= operator on duty
    def show_operator(self):
        op = self.operators.duty
        text = (cut(rops.short(op), 24) + " ▾") if op else "⚠ No operator ▾"
        for b in (self.bb_op, self.ab_op):
            if b.cget("text") != text:
                b.config(text=text, bg=self.op_bg if op else AMBER_BG, fg="black" if op else "white",
                         activebackground=self.op_bg if op else "#d08418")

    def operator_dialog(self):
        d = tk.Toplevel(self); d.title("Operator on duty"); d.transient(self); d.resizable(False, False)
        f = ttk.Frame(d, padding=12); f.pack()
        ttk.Style(self).configure("Op.Treeview", rowheight=30, font=("Segoe UI", 11))
        tv = ttk.Treeview(f, columns=("rank", "name"), height=8, selectmode="browse", style="Op.Treeview")
        for c, t, w in (("#0", "Number", 130), ("rank", "Rank", 110), ("name", "Name", 260)):
            tv.heading(c, text=t, anchor="w"); tv.column(c, width=w, anchor="w")
        sb = ttk.Scrollbar(f, command=tv.yview); tv.config(yscrollcommand=sb.set)
        tv.grid(row=0, column=0, sticky="nsew"); sb.grid(row=0, column=1, sticky="ns")
        info = ttk.Label(f, text="", foreground="#555", wraplength=500, justify="left")
        info.grid(row=1, column=0, sticky="w", pady=(6, 0))

        def load(select=None):
            tv.delete(*tv.get_children())
            duty = self.operators.duty
            for o in self.operators.all():
                tv.insert("", "end", iid=o["number"], text=o["number"], values=(
                    o["rank"], o["name"] + ("   (on duty)" if duty and duty["number"] == o["number"] else "")))
            kids = tv.get_children()
            pick = select or (duty["number"] if duty else kids[0] if kids else None)
            if pick and tv.exists(pick):
                tv.selection_set(pick); tv.focus(pick); tv.see(pick)
            info.config(text=self.operators.error or (
                "Select your name, or press New operator the first time." if kids else
                "No operators saved yet. Press New operator."))

        def chosen():
            s = tv.selection()
            if not s:
                info.config(text="Select an operator in the list first.")
            return s[0] if s else None

        def run(fn):
            try:
                return fn()
            except (ValueError, OSError) as e:
                messagebox.showerror(APP, str(e), parent=d)

        def use(_=None):
            n = chosen()
            duty = self.operators.duty
            if n and not (duty and duty["number"] == n) and not self.pin_check(d, n):
                return
            if n and run(lambda: self.operators.select(n)):
                self.show_operator(); self.set_status(f"Operator on duty: {rops.short(self.operators.duty)}"); d.destroy()

        def nobody():
            run(lambda: self.operators.select(None)); self.show_operator(); d.destroy()

        def new():
            op = self.operator_form(d)
            if op and self.pin_needed() and not self.pin_check(d, op["number"]):
                load(op["number"]); return
            if op:
                run(lambda: self.operators.select(op["number"]))
                self.show_operator(); self.set_status(f"Operator on duty: {rops.short(op)}"); d.destroy()

        def edit():
            n = chosen()
            if n and self.mode != "admin" and not self.pin_check(d, n):
                return
            o = next((x for x in self.operators.all() if x["number"] == n), None)
            if o and self.operator_form(d, o):
                self.show_operator(); load(n)

        def delete():
            n = chosen()
            if n and messagebox.askyesno(APP, f"Delete operator number {n} from the list? Old recordings keep the name.",
                                         parent=d):
                run(lambda: self.operators.delete(n)); load()
        bf = ttk.Frame(f); bf.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Button(bf, text="Select", style="Big.TButton", command=use).pack(side="left")
        ttk.Button(bf, text="New operator…", style="Big.TButton", command=new).pack(side="left", padx=5)
        ttk.Button(bf, text="Edit…", style="Big.TButton", command=edit).pack(side="left")
        if self.mode == "admin":
            ttk.Button(bf, text="Delete", style="Big.TButton", command=delete).pack(side="left", padx=(5, 0))
            if self.pin_needed():
                ttk.Button(bf, text="Clear PIN", style="Big.TButton", command=lambda: self.pin_reset(d, chosen())).pack(side="left", padx=(5, 0))
        ttk.Button(bf, text="No operator", style="Big.TButton", command=nobody).pack(side="left", padx=5)
        tv.bind("<Double-Button-1>", lambda e: use() if tv.identify_row(e.y) else None)
        d.bind("<Escape>", lambda e: d.destroy()); tv.bind("<Return>", use)
        load(); self.place_dialog(d); tv.focus_set(); d.grab_set()

    def operator_form(self, parent, o=None):
        """New operator, or correct rank / name of o. Returns the saved operator or None."""
        d = tk.Toplevel(parent); d.title("Edit operator" if o else "New operator"); d.transient(parent)
        d.resizable(False, False)
        f = ttk.Frame(d, padding=14); f.pack()
        o0 = o or {"number": "", "rank": "", "name": ""}
        vs = {k: tk.StringVar(value=o0[k]) for k in ("number", "rank", "name")}
        fnt = ("Segoe UI", 12)
        ttk.Label(f, text="Number").grid(row=0, column=0, sticky="w")
        en = ttk.Entry(f, textvariable=vs["number"], width=28, font=fnt, state="disabled" if o else "normal")
        ttk.Label(f, text="Rank").grid(row=1, column=0, sticky="w")
        er = ttk.Combobox(f, textvariable=vs["rank"], values=rops.RANKS, width=26, font=fnt)
        ttk.Label(f, text="Name").grid(row=2, column=0, sticky="w")
        ea = ttk.Entry(f, textvariable=vs["name"], width=28, font=fnt)
        for i, e in enumerate((en, er, ea)):
            e.grid(row=i, column=1, pady=4, padx=(10, 0))
        msg = ttk.Label(f, text="Pick the rank from the list or type it.", foreground="#555", wraplength=340)
        msg.grid(row=3, column=0, columnspan=2, sticky="w")
        out = []

        def save(_=None):
            try:
                a = [vs[k].get() for k in ("number", "rank", "name")]
                out.append(self.operators.edit(*a) if o else self.operators.add(*a)); d.destroy()
            except (ValueError, OSError) as e:
                msg.config(text=str(e), foreground="#c62828")
        bf = ttk.Frame(f); bf.grid(row=4, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(bf, text="Save" if o else "Save and select", style="Big.TButton", command=save).pack(side="left", padx=5)
        ttk.Button(bf, text="Cancel", style="Big.TButton", command=d.destroy).pack(side="left")
        d.bind("<Return>", save); d.bind("<Escape>", lambda e: d.destroy())
        self.place_dialog(d); (er if o else en).focus_set(); d.grab_set(); self.wait_window(d)
        if parent.winfo_exists():
            parent.grab_set()
        return out[0] if out else None

    # ================================================================= about, dialogs
    def about_dialog(self):
        d = tk.Toplevel(self); d.title(f"About {APP}"); d.transient(self); d.geometry("560x600")
        t = tk.Text(d, wrap="word", font=("Segoe UI", 10), relief="flat", padx=14, pady=10, bg=self.cget("bg"))
        sc = ttk.Scrollbar(d, command=t.yview); t.config(yscrollcommand=sc.set)
        ttk.Button(d, text="Close", command=d.destroy).pack(side="bottom", pady=8)
        sc.pack(side="right", fill="y"); t.pack(fill="both", expand=True)
        t.tag_config("h", font=("Segoe UI", 11, "bold"), foreground="#2e7d32", spacing1=8)
        t.tag_config("big", font=("Segoe UI", 15, "bold"), foreground="#2e7d32")
        t.image_create("end", image=self.about_photo); t.insert("end", "\n")
        t.insert("end", f"{APP}  v{about.VERSION}\n", "big")
        t.insert("end", f"{about.DESIGNED_BY}\n{about.ROLE}\n" + "".join(f"{k}: {v}\n" for k, v in about.CONTACT) + f"{about.COPYRIGHT}\n")
        for title, paras in about.GUIDE:
            t.insert("end", title + "\n", "h")
            t.insert("end", "\n\n".join(paras) + "\n")
        t.insert("end", "\n" + about.NOT_FOR_NAVIGATION)
        t.config(state="disabled")
        d.bind("<Escape>", lambda e: d.destroy())
        self.place_dialog(d)

    def place_dialog(self, d):
        """Centre a dialog on the window (and above it in full screen)."""
        d.update_idletasks()
        w, h = max(d.winfo_width(), d.winfo_reqwidth()), max(d.winfo_height(), d.winfo_reqheight())
        x = self.winfo_rootx() + (self.winfo_width() - w) // 2
        y = self.winfo_rooty() + (self.winfo_height() - h) // 3
        d.geometry(f"+{max(0, x)}+{max(0, y)}")

    # ================================================================= full screen
    def build_fs_line(self):
        """The menu line at the top of the full screen; it hides after a few seconds."""
        ln = self.fs_line = tk.Frame(self.canvas, bg="#10241a")
        self.fs_btn = {}
        for key, text, cmd in (("add", "+ Track", self.trk_add_mode), ("mark", "Mark", self.mark_menu), ("range", "Range", self.range_menu), ("silence", "Silence", self.close_alarms),
                               ("out", " − ", lambda: self.zoom_by(1 / 1.25)), ("fit", "Fit", self.zoom_fit),
                               ("in", " + ", lambda: self.zoom_by(1.25)), ("view", "Show / Hide", self.view_menu),
                               ("op", "Operator", self.operator_dialog), ("exit", "Exit full screen", lambda: self.toggle_full(False))):
            b = tk.Button(ln, text=text, command=cmd, font=("Segoe UI", 12), bg="#1b3a2a", fg="#dff5e6", bd=0,
                          activebackground="#2f6a4a", activeforeground="white", padx=14, pady=5)
            self.fs_btn[key] = b
        self.fs_buttons()
        self.fs_x = tk.Button(self.canvas, text="✕", command=self.close_alarms, font=("Segoe UI", 12, "bold"), bd=0,
                              bg="#8a1010", fg="white", activebackground="#c62828", activeforeground="white", padx=10)
        self.fs_awake = 0.0
        self.canvas.bind("<Motion>", self.fs_wake, add="+")
        self.canvas.bind("<ButtonPress-1>", self.fs_wake, add="+")

    def fs_buttons(self):
        """The buttons in their order; Silence only while alerts are on. Narrower on a small screen."""
        small = self.winfo_screenwidth() < 1100
        for b in self.fs_btn.values():
            b.pack_forget()
        for key, b in self.fs_btn.items():
            b.config(font=("Segoe UI", 10 if small else 12), padx=7 if small else 14)
            if key != "silence" or self.alert_msg:
                b.pack(side="left", padx=1 if small else 2, pady=2)

    def fs_wake(self, e=None):
        at = self.winfo_pointerxy()
        if e is not None and str(getattr(e, "type", "")) == "Motion" and at == getattr(self, "fs_at", None):
            return                                         # the picture changed under a mouse that stands still
        self.fs_at = at
        self.fs_awake = time.time()
        if self.full and not self.fs_line.winfo_ismapped():
            self.fs_line.place(relx=0.5, y=0, anchor="n")

    def toggle_full(self, on=None):
        on = not self.full if on is None else bool(on)
        if on == self.full:
            return
        self.full = on
        self.attributes("-fullscreen", on)
        if on:
            for w in (self.top_bar, self.basic_bar, self.status_bar, self.zoom_bar, self.trk_frame, self.alarm_bar,
                      self.trk_hint):
                w.pack_forget()
            self.show_panel(False, keep=True)
            self.right.config(padding=0)
            self.canvas.focus_set()
            self.fs_wake()
        else:
            self.fs_line.place_forget(); self.fs_x.place_forget()
            self.canvas.delete("fs")
            self.right.config(padding=(4, 2))
            self.status_bar.pack(fill="x", side="bottom", before=self.body)
            self.zoom_bar.pack(fill="x", side="bottom", pady=(2, 0), before=self.canvas)
            self.show_bars()
            self.show_panel(self.panel_open and self.mode == "admin", keep=True)
            if self.trk_mode:
                self.trk_hint.pack(side="top", fill="x", before=self.canvas)
            self._trk_ver = -1                             # track list and alarms are shown again at once
        self.zoom_fit()

    def fs_texts(self, ok):
        """[(corner, [(text, colour), ...])] written over the full-screen picture, as chosen in Show / Hide.
        A lost signal and "Alerts off" always show."""
        g, out = self.g, []
        op = self.operators.duty
        tracks = g.marks(trail=False)["groups"] + g.track_list(trail=False) if g and g.tracker else []
        alarms = self.open_alarms(g.tracker.snapshot()[1]) if g and g.tracker and self.alert_msg else []
        state = ("LIVE", "#6ee08f") if ok else ("NO SIGNAL", "#ff7b7b") if g else ("STOPPED", "#ffc04d")
        quiet = [] if self.alert_msg else [("Alerts off", "#ffc04d")]
        if not self.view_on["info"] and (quiet or not ok):
            out.append(("ne", ([] if ok else [state]) + quiet))
        if self.view_on["info"]:
            out.append(("nw", [(self.v["site_name"].get() or APP, "#dff5e6"),
                               (f"Operator: {rops.short(op)}", "#dff5e6") if op else ("⚠ No operator selected", "#ffc04d")]))
            now = rs.local_time(time.time(), g.a) if g else time.strftime("%Y-%m-%d %H:%M:%S")
            out.append(("ne", [(now, "#ffffff"), state] + quiet))
            if g:
                geom = g.geometry() if g.out_size[0] else {}
                own = g.hub.state.snapshot_targets()[1] if g.hub else {}
                rows = [f"Range {geom.get('range_nm', g.a.range_nm):g} NM"
                        + ("" if geom.get("range_source") == "RSD" else " (set by hand)")]
                num = lambda v, d=1: "-" if v is None else f"{v:.{d}f}"
                if own:
                    crs = own.get("crs") if own.get("crs") is not None else own.get("cog")
                    spd = own.get("spd") if own.get("spd") is not None else own.get("sog")
                    rows.append(f"Own ship  heading {num(own.get('hdg'))}°  course {num(crs)}°  {num(spd)} kn")
                    if own.get("lat") is not None and own.get("lon") is not None:
                        rows.append(f"Position {own['lat']:.4f}, {own['lon']:.4f}")
                    if own.get("age_s", 0) > 10:
                        rows.append(f"Own ship data is {own['age_s']:.0f} s old")
                out.append(("sw", [(r, "#dff5e6") for r in rows]))
        if self.view_on["list"] and tracks:
            num = lambda v, d=1: "-" if v is None else f"{v:.{d}f}"
            rows = []
            for t in tracks[:12]:
                col = "#ffc04d" if t["state"] != "tracking" else "#ff7b7b" if t["danger"] else "#8fd8ff"
                s = (f"{cut(t['name'], 14)}{' (' + str(t['count']) + ')' if 'kind' in t else ''}   {num(t['brg'])}°  {num(t['dist'], 2)} NM   {num(t['spd'])} kn  "
                     f"{num(t['crs'])}°   CPA {num(t['cpa'], 2)} / {num(t['tcpa'])} min")
                rows.append((s + ("" if t["state"] == "tracking" and t["quality"] != "estimated" else f"   {t['state'].upper() if t['state'] != 'tracking' else 'EST'}"), col))
            if len(tracks) > 12:
                rows.append((f"and {len(tracks) - 12} more", "#dff5e6"))
            out.append(("se", rows))
        top = [(line, "#ffffff") for line in rtrk.alarm_lines(alarms)[:4]]
        if top:
            ring = any(a["active"] and not a["acked"] for a in alarms)
            out.append(("alarm" if ring else "quiet", top))
        if self.trk_mode:
            out.append(("hint", [(self.trk_hint.cget("text"), "#ffc04d")]))
        return out

    def fs_compose(self, ok):
        """Write the texts on the canvas; returns the areas to darken: [(x0, y0, x1, y1, BGR or None)]."""
        c = self.canvas
        c.delete("fs")
        cw, ch, areas = c.winfo_width(), c.winfo_height(), []
        top = self.fs_line.winfo_reqheight() + 10 if self.fs_line.winfo_ismapped() else 10      # below the menu line
        y_top, foot = top, 10
        low = 40 if self.g and self.g.a.timestamp else foot                                       # above the time in the video
        close_at = None
        for corner, rows in self.fs_texts(ok):
            font = FS_BOLD if corner in ("alarm", "quiet", "hint") else FS_FONT
            items = [c.create_text(0, i * 24, anchor="nw", text=t, fill=col, font=font, tags="fs")
                     for i, (t, col) in enumerate(rows)]
            w = max(c.bbox(i)[2] for i in items)
            h = c.bbox(items[-1])[3]
            mid = corner in ("alarm", "quiet", "hint")
            x = (cw - w) // 2 if mid else 18 if corner[1] == "w" else cw - w - 18
            y = y_top if mid else top + 2 if corner[0] == "n" else ch - h - (low if corner[1] == "w" else foot)
            if mid:
                y_top += h + 18
            if corner in ("alarm", "quiet"):
                close_at = (x + w + 8, y - 5, h + 10, "#8a1010" if corner == "alarm" else "#5a3a10")
            for i in items:
                c.move(i, x, y)
            areas.append((x - 8, y - 5, x + w + 8, y + h + 5,
                          (16, 16, 138) if corner == "alarm" else (16, 58, 90) if corner == "quiet" else None))
        if close_at:                                       # close button at the end of the alert message
            self.fs_x.config(bg=close_at[3])
            self.fs_x.place(x=close_at[0], y=close_at[1], height=close_at[2])
        else:
            self.fs_x.place_forget()
        return areas

    @staticmethod
    def fs_darken(img, areas):
        """Half-transparent boxes behind the texts."""
        h, w = img.shape[:2]
        for x0, y0, x1, y1, col in areas:
            part = img[max(0, int(y0)):min(h, int(y1)), max(0, int(x0)):min(w, int(x1))]
            if part.size:
                part[:] = np.array(col, np.uint8) if col else (part * 0.35).astype(np.uint8)

    # ================================================================= regular update (called from tick)
    def tick_basic(self, ok):
        self.show_operator()
        run = "■ Stop" if self.g else "▶ Start"
        if self.bb_run.cget("text") != run:
            self.bb_run.config(text=run)
        self.bb_state.config(text=f" {self.lbl_state.cget('text').strip()} ", bg=self.lbl_state.cget("bg"))
        name = cut(self.device_name(), 22) + " ▾"
        if self.bb_dev.cget("text") != name:
            self.bb_dev.config(text=name)
        if time.time() - self._names_t > 10:
            self.refresh_names()
        if self.mode == "admin" and time.time() - self.last_use > ADMIN_IDLE_S and self.basic_allowed():
            self.admin_logout(idle=True)
        if self.mode == "basic" and not self.basic_allowed():      # cannot happen from the basic screen itself
            self.set_mode("admin")
        if self.full:
            if self.fs_line.winfo_ismapped() and time.time() - self.fs_awake > LINE_HIDE_S and not self.trk_mode:
                x, y = self.winfo_pointerxy()
                if not (self.fs_line.winfo_rootx() <= x <= self.fs_line.winfo_rootx() + self.fs_line.winfo_width()
                        and self.fs_line.winfo_rooty() <= y <= self.fs_line.winfo_rooty() + self.fs_line.winfo_height()):
                    self.fs_line.place_forget()
