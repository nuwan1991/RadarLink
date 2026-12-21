#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Security parts of the RadarLink window: sign-in time limits, warnings, security log, encrypted recordings,
operator PIN."""
import os, subprocess, sys, time
import tkinter as tk
from tkinter import ttk, messagebox

import radarlink_security as rsec
from radarlink_basic import APP

# settings whose change is written to the security log when saved in the window
WATCH = ("auth", "https_on", "basic_on", "op_pin", "short_pw", "rec_encrypt", "login_idle_min", "login_max_h", "host", "port",
         "relay_on", "relay_host", "relay_share", "link_max", "data_limit_gb", "ho_on", "ho_url", "oe_on", "control_on", "ai_on",
         "rec_on", "rec_dir", "alert_pc", "alert_oper", "alert_view")
SECRET_NAMES = {"relay_key": "relay site key", "control_password": "control password", "rec_key": "recording keys"}
LOST_NAMES = dict(SECRET_NAMES, ho_sites="handover keys (pair those sites again, System tab)")


class SecUI:
    """Mixin for the RadarLink window (App)."""

    def sec(self, event, detail=""):
        """Write to the security log as the person at the radar PC."""
        self.seclog.add(event, self.admin_name or "radar PC", "radar PC", detail)

    def sec_saved(self, old, new):
        """Settings were written: log what changed among the important ones, and changed keys (not their value)."""
        changed = [f"{k}={new.get(k)}" for k in WATCH if k in new and old.get(k) != new.get(k)]
        if changed:
            self.sec("settings changed", ", ".join(changed))
        for k, name in SECRET_NAMES.items():
            if k in new and (old.get(k) or "") != (new.get(k) or ""):
                self.sec(f"{name} changed")
                if new.get(k) and k in self.lost_keys:
                    self.lost_keys.remove(k)
                    self.show_sec()

    # ---- Network tab
    def build_security(self, t, r, cfg):
        ttk.Label(t, text="End web sign-in after").grid(row=r, column=0, sticky="w")
        f = ttk.Frame(t); f.grid(row=r, column=1, columnspan=2, sticky="w"); r += 1
        ttk.Entry(f, width=5, textvariable=self.var("login_idle_min", cfg)).pack(side="left")
        ttk.Label(f, text="min without use, or").pack(side="left", padx=3)
        ttk.Entry(f, width=4, textvariable=self.var("login_max_h", cfg)).pack(side="left")
        ttk.Label(f, text="h").pack(side="left", padx=3)
        ttk.Button(f, text="Apply", command=lambda: self.apply_live(("login_idle_min", "login_max_h"), "Sign-in limits")
                   ).pack(side="left", padx=4)
        self.check(t, r, "Operators need a PIN to go on duty", "op_pin", cfg); r += 1
        self.check(t, r, "Short passwords (trial): 4-character passwords, own OceanEye keys", "short_pw", cfg); r += 1
        bf = ttk.Frame(t); bf.grid(row=r, column=0, columnspan=3, sticky="w", pady=2); r += 1
        ttk.Button(bf, text="Security log", command=self.seclog_open).pack(side="left")
        self.lbl_sec = ttk.Label(t, text="", foreground="#c62828", wraplength=320, justify="left", font=("Segoe UI", 9, "bold"))
        self.lbl_sec.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.v["op_pin"].trace_add("write", lambda *_: self.op_pin_changed())
        self.v["short_pw"].trace_add("write", lambda *_: self.short_pw_changed())
        self.v["auth"].trace_add("write", lambda *_: self.show_sec())         # HTTPS: traced in build_network
        return r

    def op_pin_changed(self):
        on = bool(self.v["op_pin"].get())
        if self.g:
            self.g.a.op_pin = on
        self.save_cfg(quiet=True)
        self.set_status("Operators now need a PIN" if on else "Operator PIN turned off")

    def short_pw(self):
        return bool("short_pw" in self.v and self.v["short_pw"].get())

    def short_pw_changed(self):
        self.save_cfg(quiet=True); self.show_sec()
        self.set_status("Short passwords allowed (trial)" if self.short_pw() else
                        "Passwords need 8 characters again (passwords already set keep working)")

    def sec_warnings(self):
        w = []
        if not self.v["auth"].get() or not self.lists["users"]:
            w.append("⚠ Sign-in is off: anyone on the network can watch and change settings.")
        if not self.v["https_on"].get():
            w.append("⚠ HTTPS is off: pictures and passwords cross the network unencrypted.")
        if self.short_pw():
            w.append("⚠ Short passwords (trial) is on: before real use, turn it off and set long passwords and keys.")
        if self.lost_keys:
            w.append("⚠ Enter again (settings came from another PC): " + ", ".join(LOST_NAMES[k] for k in self.lost_keys) + ".")
        return w

    def show_sec(self):
        if hasattr(self, "lbl_sec"):
            self.lbl_sec.config(text="\n".join(self.sec_warnings()))

    def seclog_open(self):
        p = self.seclog.path
        if not os.path.exists(p):
            messagebox.showinfo(APP, "Nothing has been written to the security log yet."); return
        if sys.platform.startswith("win"):
            os.startfile(p)
        else:
            subprocess.Popen(["xdg-open", p])

    # ---- encrypted recordings (Recording tab)
    def build_rec_crypto(self, t, r, cfg):
        self.var_enc = tk.BooleanVar(value=bool(cfg.get("rec_encrypt")))
        ttk.Checkbutton(t, text="Encrypt new recordings", variable=self.var_enc, command=self.rec_encrypt_toggle
                        ).grid(row=r, column=0, columnspan=3, sticky="w", pady=(6, 0)); r += 1
        bf = ttk.Frame(t); bf.grid(row=r, column=0, columnspan=3, sticky="w", pady=2); r += 1
        ttk.Button(bf, text="Enter a recovery key…", command=self.rec_recovery_enter).pack(side="left")
        self.lbl_enc = ttk.Label(t, text="", foreground="#555", wraplength=300, justify="left")
        self.lbl_enc.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.show_enc()
        return r

    def rec_keys_now(self):
        return list(self.rec_keys)

    def show_enc(self):
        if not hasattr(self, "lbl_enc"):
            return
        if self.var_enc.get():
            t = "New pictures are encrypted. Playback works on this PC; elsewhere the recovery key is needed."
        elif self.rec_keys:
            t = "New pictures are not encrypted. Older encrypted ones still play on this PC."
        else:
            t = "Off. Anyone who can open the folder can see the pictures."
        if len(self.rec_keys) > 1:
            t += f"\n{len(self.rec_keys)} keys known on this PC."
        self.lbl_enc.config(text=t)

    def rec_apply(self):
        self.save_cfg(quiet=True)
        if self.g:
            self.g.a.rec_keys = list(self.rec_keys)
            self.g.a.rec_encrypt = bool(self.var_enc.get())
        self.show_enc()

    def rec_encrypt_toggle(self):
        on = bool(self.var_enc.get())
        if on and not self.rec_keys:
            key = rsec.new_rec_key()
            if not self.show_recovery(key):
                self.var_enc.set(False); return
            self.rec_keys.insert(0, key)
            self.sec("recording encryption key made")
        self.rec_apply()
        self.sec("recording encryption " + ("on" if on else "off"))
        self.set_status("New recordings are encrypted" if on else "New recordings are not encrypted")

    def show_recovery(self, key):
        """Shows the recovery key once; True when the admin confirms it is written down."""
        d = tk.Toplevel(self); d.title("Recovery key"); d.transient(self); d.resizable(False, False)
        f = ttk.Frame(d, padding=14); f.pack()
        ttk.Label(f, text="Write this recovery key down and keep it in a safe place.", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(f, text="Encrypted recordings can only be opened on this PC, or elsewhere with this key. "
                          "It is shown only now. If it is lost and this PC fails, the recordings are lost.",
                  wraplength=460, justify="left").pack(anchor="w", pady=(4, 8))
        e = ttk.Entry(f, width=66, font=("Consolas", 11)); e.insert(0, rsec.recovery_text(key)); e.config(state="readonly")
        e.pack(fill="x")
        done, ok = tk.BooleanVar(), []
        ttk.Checkbutton(f, text="I have written the recovery key down", variable=done).pack(anchor="w", pady=8)
        bf = ttk.Frame(f); bf.pack(fill="x")
        ttk.Button(bf, text="Copy", command=lambda: self.copy(rsec.recovery_text(key))).pack(side="left")

        def go():
            if not done.get():
                messagebox.showinfo(APP, "Tick the box once the key is written down.", parent=d); return
            ok.append(True); d.destroy()
        ttk.Button(bf, text="Turn on encryption", command=go).pack(side="right")
        ttk.Button(bf, text="Cancel", command=d.destroy).pack(side="right", padx=4)
        self.place_dialog(d); d.grab_set(); self.wait_window(d)
        return bool(ok)

    def rec_recovery_enter(self):
        from tkinter import simpledialog
        text = simpledialog.askstring(APP, "Recovery key (52 letters and digits):", parent=self)
        if not text:
            return
        try:
            key = rsec.key_from_recovery(text)
        except ValueError as e:
            messagebox.showerror(APP, str(e)); return
        if key in self.rec_keys:
            messagebox.showinfo(APP, "This key is already known on this PC."); return
        self.rec_keys.append(key)
        self.rec_apply()
        self.sec("recording recovery key entered")
        messagebox.showinfo(APP, "Recordings encrypted with this key can now be played on this PC.")

    # ---- operator PIN (basic screen)
    def pin_needed(self):
        return bool(self.v["op_pin"].get())

    def pin_ask(self, parent, title, text, twice=False):
        """Asks for a PIN (hidden). Returns it, or None."""
        d = tk.Toplevel(parent); d.title(title); d.transient(parent); d.resizable(False, False)
        f = ttk.Frame(d, padding=14); f.pack()
        ttk.Label(f, text=text, wraplength=320, justify="left", font=("Segoe UI", 11)).grid(row=0, column=0, columnspan=2, sticky="w")
        vs = [tk.StringVar(), tk.StringVar()]
        es = []
        for i in range(2 if twice else 1):
            ttk.Label(f, text="PIN" if i == 0 else "Repeat the PIN").grid(row=1 + i, column=0, sticky="w", pady=4)
            e = ttk.Entry(f, textvariable=vs[i], show="•", width=12, font=("Segoe UI", 14)); e.grid(row=1 + i, column=1, sticky="w", padx=8)
            es.append(e)
        msg = ttk.Label(f, text="", foreground="#c62828"); msg.grid(row=3, column=0, columnspan=2, sticky="w")
        out = []

        def ok(_=None):
            p = vs[0].get().strip()
            if twice:
                if p != vs[1].get().strip():
                    msg.config(text="The two PINs are not the same"); return
                try:
                    rsec.make_pin(p)
                except ValueError as e:
                    msg.config(text=str(e)); return
            out.append(p); d.destroy()
        bf = ttk.Frame(f); bf.grid(row=4, column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(bf, text="Continue", style="Big.TButton", command=ok).pack(side="left", padx=4)
        ttk.Button(bf, text="Cancel", style="Big.TButton", command=d.destroy).pack(side="left")
        d.bind("<Return>", ok); d.bind("<Escape>", lambda e: d.destroy())
        self.place_dialog(d); es[0].focus_set(); d.grab_set(); self.wait_window(d)
        if parent.winfo_exists():
            parent.grab_set()
        return out[0] if out else None

    def pin_check(self, parent, number):
        """True when PINs are off, or the operator gives the right PIN (or sets one the first time)."""
        if not self.pin_needed():
            return True
        o = self.operators.get(number)
        if not o:
            return False
        if not self.operators.has_pin(number):
            p = self.pin_ask(parent, "New PIN", f"{o['rank']} {o['name']}: choose your PIN (4 to 8 digits). "
                                                "You will need it each time you go on duty.", twice=True)
            if not p:
                return False
            self.operators.set_pin(number, p)
            self.sec("operator PIN set", f"No. {number}")
            return True
        p = self.pin_ask(parent, "PIN", f"{o['rank']} {o['name']}: your PIN")
        if p is None:
            return False
        try:
            ok = self.operators.check_pin(number, p)
        except ValueError as e:
            messagebox.showerror(APP, str(e), parent=parent); return False
        if not ok:
            self.sec("operator PIN wrong", f"No. {number}")
            messagebox.showerror(APP, "Wrong PIN.", parent=parent)
        return ok

    def pin_reset(self, parent, number):
        if number and messagebox.askyesno(APP, f"Clear the PIN of operator number {number}? "
                                               "The operator chooses a new one when going on duty next.", parent=parent):
            self.operators.clear_pin(number)
            self.sec("operator PIN cleared", f"No. {number}")
