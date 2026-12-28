# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Export and import of the settings in the window (mixed into the App class of radarlink_gui), and the first start.
What is in the file and how it is checked: radarlink_transfer."""
import os, subprocess, sys, threading, time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import radarlink_about as about
import radarlink_files as rfiles
import radarlink_release as rrelease
import radarlink_server as rs
import radarlink_transfer as rtransfer

APP = about.APP_NAME
HERE = rfiles.HERE
CONFIG = os.path.join(HERE, "radarlink_config.json")
TYPES = [("RadarLink settings", "*.txt"), ("All files", "*.*")]


def all_defaults():
    import radarlink_gui as rgui                              # (already loaded; it imports this file)
    main = sys.modules.get("__main__")
    src = main if hasattr(main, "LISTS") else rgui
    return {**src.DEFAULTS, **src.LISTS}


class TransferUI:
    # ================================================================= System tab
    def build_transfer(self, t, r):
        ttk.Label(t, text="Settings of this site as a file", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        b = ttk.Frame(t); b.grid(row=r, column=0, columnspan=3, sticky="w", pady=2); r += 1
        ttk.Button(b, text="Export settings…", command=self.export_settings).pack(side="left")
        ttk.Button(b, text="Import settings…", command=self.import_settings).pack(side="left", padx=4)
        self.btn_back = ttk.Button(t, text="", command=self.settings_back)
        self.btn_back.grid(row=r, column=0, columnspan=3, sticky="w", pady=2); r += 1
        self.show_back()
        self.note(t, r, "One text file for a pen drive, WhatsApp or email, to install the same site again or to set up another one. It is not encrypted: "
                        "keep it in a safe place. Not in the file: relay site key, control password, recording keys and handover keys."); r += 1
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=8); r += 1
        return r

    def show_back(self):
        t = rtransfer.can_restore(HERE)
        self.btn_back.config(text="Go back to previous settings" + (time.strftime(" (%Y-%m-%d %H:%M)", time.localtime(t)) if t else ""), state="normal" if t else "disabled")

    def export_settings(self):
        cfg = self.save_cfg(quiet=True)
        if not cfg:
            return
        path = filedialog.asksaveasfilename(title="Export settings", defaultextension=".txt", initialfile=rtransfer.file_name(cfg), filetypes=TYPES)
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(rtransfer.export_text(cfg, all_defaults()))
        except OSError as e:
            messagebox.showerror(APP, f"The file could not be written:\n{e}"); return
        self.sec("settings exported", os.path.basename(path))
        messagebox.showinfo(APP, f"Settings saved in:\n{path}\n\nThe file is not encrypted. Keep it in a safe place, and give it only to the person who installs the site.")

    # ================================================================= import
    def import_settings(self):
        path = filedialog.askopenfilename(title="Import settings", filetypes=TYPES)
        if not path:
            return
        try:
            pkg = rtransfer.read(path)
        except ValueError as e:
            messagebox.showerror(APP, str(e)); return
        self.import_dialog(pkg, os.path.basename(path))

    def import_dialog(self, pkg, name):
        """Password of an administrator in the file, then what is in it, then Import."""
        d = tk.Toplevel(self); d.title("Import settings"); d.transient(self); d.resizable(False, False)
        f = ttk.Frame(d, padding=16); f.pack()
        ttk.Label(f, text=name, font=("Segoe UI", 10, "bold"), wraplength=460).pack(anchor="w")
        box = ttk.Frame(f); box.pack(fill="x", pady=(10, 0))
        msg = ttk.Label(f, text="", foreground="#c62828", wraplength=460); msg.pack(anchor="w", pady=(6, 0))
        bf = ttk.Frame(f); bf.pack(anchor="e", pady=(12, 0))
        ok = ttk.Button(bf, text="Next"); ok.pack(side="left", padx=4)
        ttk.Button(bf, text="Cancel", command=d.destroy).pack(side="left")
        same = tk.BooleanVar(value=True)

        def second():
            for w in box.winfo_children():
                w.destroy()
            msg.config(text="")
            g = ttk.Frame(box); g.pack(fill="x")
            for i, (k, v) in enumerate(rtransfer.summary(pkg)):
                ttk.Label(g, text=k, foreground="#555").grid(row=i, column=0, sticky="nw", pady=1, padx=(0, 14))
                ttk.Label(g, text=v, wraplength=340, justify="left").grid(row=i, column=1, sticky="w", pady=1)
            if pkg["settings"] is not None:
                for text, val in (("The same site (new or repaired computer)", True), ("Another site: keep the set-up, enter name and position afterwards", False)):
                    ttk.Radiobutton(box, text=text, value=val, variable=same).pack(anchor="w", pady=(10 if val else 2, 0))
            ttk.Label(box, text="RadarLink starts again after the import. The present settings are kept; 'Go back to previous settings' (System tab) brings them back.",
                      foreground="#555", wraplength=460, justify="left").pack(anchor="w", pady=(10, 0))
            ok.config(text="Import", command=go, state="normal"); d.bind("<Return>", lambda _: None)
            self.place_dialog(d)

        def go():
            ok.config(state="disabled")
            d.destroy()
            self.import_now(pkg, same.get(), name)

        def check(_=None):
            if str(ok.cget("state")) == "disabled":
                return
            ok.config(state="disabled"); msg.config(text="")
            out, word = [], pw.get()
            threading.Thread(target=lambda: out.append(rtransfer.admin_ok(pkg, word)), daemon=True).start()

            def wait():
                if not d.winfo_exists():
                    return
                if not out:
                    d.after(50, wait); return
                if out[0]:
                    second(); return
                ok.config(state="normal"); pw.set(""); e.focus_set()
                msg.config(text="Wrong password. Enter the password of an administrator of the site this file was made at.")
            wait()
        if rtransfer.needs_password(pkg):
            pw = tk.StringVar()
            ttk.Label(box, text="Administrator password of this file").pack(anchor="w")
            e = ttk.Entry(box, textvariable=pw, show="•", width=34, font=("Segoe UI", 11)); e.pack(anchor="w", pady=4)
            ok.config(command=check); d.bind("<Return>", check); e.focus_set()
        else:
            second()
        d.bind("<Escape>", lambda _: d.destroy())
        self.place_dialog(d); d.grab_set()
        return d

    def import_now(self, pkg, same, name):
        running = self.stop_quietly()
        defaults = all_defaults()
        present = {**defaults, **self.load_cfg()}
        new = rtransfer.merge(present, pkg, same, defaults)
        try:
            rtransfer.backup(HERE, CONFIG)
            rtransfer.save_credit(pkg["credit"])
            if pkg["settings"] is not None:
                self.write_cfg(new)
        except OSError as e:
            messagebox.showerror(APP, f"The settings could not be written:\n{e}")
            self.start_again(running); return
        self.sec("settings imported", name)
        todo = rtransfer.missing(new) if pkg["settings"] is not None else []
        messagebox.showinfo(APP, "The settings are imported." + ("\n\nStill to do:\n- " + "\n- ".join(todo) if todo else "") + "\n\nRadarLink starts again now.")
        self.start_again(running)

    def settings_back(self):
        if not messagebox.askyesno(APP, "Go back to the settings before the last import? RadarLink starts again."):
            return
        running = self.stop_quietly()
        try:
            rtransfer.restore(HERE, CONFIG)
            self.sec("previous settings restored")
        except (OSError, ValueError) as e:
            messagebox.showerror(APP, str(e))
        self.start_again(running)

    def stop_quietly(self):
        """Nothing may write the settings file after this, except the import."""
        g, self.g = self.g, None
        if g:
            rs.stop_server(g, self.srv)
        return bool(g)

    def start_again(self, running):
        """Close without saving what the window shows, and open RadarLink again."""
        self.destroy()
        args = ["--start"] if running else []
        if rrelease.frozen():
            rrelease.restart_program(args)
        else:
            subprocess.Popen([sys.executable, os.path.join(HERE, "radarlink_gui.py"), *args], cwd=HERE, close_fds=True)

    # ================================================================= first start
    def welcome(self):
        """The first start on this PC: import the settings, or set up by hand."""
        self.new_here = False
        d = tk.Toplevel(self); d.title("Welcome to RadarLink"); d.transient(self); d.resizable(False, False)
        f = ttk.Frame(d, padding=22); f.pack()
        ttk.Label(f, text="Welcome to RadarLink", font=("Segoe UI", 15, "bold")).pack(anchor="w")
        ttk.Label(f, text="This computer has no settings yet.", foreground="#555").pack(anchor="w", pady=(2, 14))

        def pick(cmd):
            d.destroy()
            if cmd:
                self.after(50, cmd)
        for text, note, cmd in (("Import settings…", "You have a RadarLink settings file and the administrator password.", self.import_settings),
                                ("Set up by hand", "Choose the capture device or window, and enter the site yourself.", None)):
            ttk.Button(f, text=text, style="Big.TButton", command=lambda c=cmd: pick(c)).pack(fill="x", pady=(4, 0))
            ttk.Label(f, text=note, foreground="#555", wraplength=360).pack(anchor="w", pady=(2, 10))
        self.place_dialog(d); d.grab_set()
        return d
