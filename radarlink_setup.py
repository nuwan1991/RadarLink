#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""RadarLink installer (built as RadarLink-Setup-<version>.exe with the signed program package inside).

Installs for the current Windows user (no administrator needed) into
%LOCALAPPDATA%\\Programs\\RadarLink by default, adds Start menu / desktop shortcuts (RadarLink and
RadarLink Relay) and a "Programs and Features" entry. The firewall rule is optional and is the only
step that asks for administrator rights. Installing over an existing copy keeps its settings, users,
recordings and certificates.

    RadarLink-Setup.exe                      the installer window
    RadarLink-Setup.exe --silent [--dir D] [--no-desktop] [--no-startmenu] [--firewall]
"""
import argparse, os, subprocess, sys, threading

import radarlink_release as rel

DESIGNER = "LCDR (L) WKMND Bandara"
CREDIT = f"RadarLink by {DESIGNER}"
PACKAGE_NAME = "RadarLink-update.rlu"


def bundled(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def default_dir():
    return rel.registered_folder() or os.path.join(
        os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "Programs", "RadarLink")


def running_copies():
    try:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {rel.EXE_NAME}", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                             ).stdout
        return out.count(rel.EXE_NAME)
    except OSError:
        return 0


def do_install(pkg, folder, desktop, start_menu, firewall, say):
    old, new = rel.install_package(pkg, folder, allow_older=True, progress=say)
    say("Adding shortcuts…")
    ok, err = rel.make_shortcuts(folder, desktop=desktop, start_menu=start_menu)
    notes = [] if ok else [f"Shortcuts could not be made: {err}"]
    fw_ok = False
    if firewall:
        say("Firewall rule (Windows asks for administrator permission)…")
        fw_ok, err = rel.firewall_rule(folder, add=True)
        if not fw_ok:
            notes.append("The firewall rule was not added (permission refused or not available). Viewers on "
                         "the network may be blocked until it is added - run the installer again or allow "
                         "RadarLink when Windows asks.")
    rel.register(folder, new, firewall=fw_ok)
    return old, new, notes


def gui(pkg, man):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    app = tk.Tk(); app.title(f"RadarLink {man['version']} setup"); app.geometry("560x470"); app.resizable(False, False)
    try:
        app.iconbitmap(bundled("radarlink.ico"))
    except tk.TclError:
        pass                                                      # only the picture is missing
    hdr = tk.Frame(app, bg="#0b1f12"); hdr.pack(fill="x")
    tk.Label(hdr, text="RadarLink", font=("Segoe UI", 20, "bold"), fg="#7CFC9A", bg="#0b1f12").pack(pady=(12, 0))
    tk.Label(hdr, text=f"Radar Capture & Remote Monitoring  ·  version {man['version']}", fg="#cfe", bg="#0b1f12"
             ).pack()
    tk.Label(hdr, text=CREDIT, fg="#9c9", bg="#0b1f12").pack(pady=(0, 10))
    body = ttk.Frame(app, padding=12); body.pack(fill="both", expand=True)
    lic = tk.Text(body, height=8, wrap="word", font=("Segoe UI", 8))
    try:
        with open(bundled("LICENSE.txt"), encoding="utf-8") as f:
            lic.insert("1.0", f.read())
    except OSError:
        lic.insert("1.0", f"(c) 2026 {DESIGNER}. All rights reserved.")
    lic.config(state="disabled"); lic.pack(fill="x")
    agree = tk.BooleanVar(value=False)
    ttk.Checkbutton(body, text="I accept the licence terms", variable=agree).pack(anchor="w", pady=(4, 6))
    row = ttk.Frame(body); row.pack(fill="x")
    ttk.Label(row, text="Install to").pack(side="left")
    folder = tk.StringVar(value=default_dir())
    ttk.Entry(row, textvariable=folder, width=52).pack(side="left", padx=4)
    ttk.Button(row, text="…", width=3, command=lambda: folder.set(
        filedialog.askdirectory(initialdir=folder.get()) or folder.get())).pack(side="left")
    old = rel.installed_version(folder.get())
    desk, start = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
    fw = tk.BooleanVar(value=not old)
    run_after = tk.BooleanVar(value=True)
    ttk.Checkbutton(body, text="Desktop shortcut", variable=desk).pack(anchor="w", pady=(6, 0))
    ttk.Checkbutton(body, text="Start menu shortcuts (RadarLink and RadarLink Relay)", variable=start).pack(anchor="w")
    ttk.Checkbutton(body, text="Allow incoming connections in Windows Firewall (asks for administrator permission;"
                               " not needed for the outward connection)", variable=fw).pack(anchor="w")
    ttk.Checkbutton(body, text="Open RadarLink when finished", variable=run_after).pack(anchor="w")
    status = ttk.Label(body, text=(f"Version {old} is installed there - its settings, users and recordings are kept."
                                   if old else "Settings, recordings and certificates are kept in the same folder."),
                       foreground="#555", wraplength=520)
    status.pack(anchor="w", pady=(6, 0))
    bar = ttk.Frame(app, padding=(12, 0, 12, 12)); bar.pack(fill="x")
    btn = ttk.Button(bar, text="Install"); btn.pack(side="right")
    ttk.Button(bar, text="Cancel", command=app.destroy).pack(side="right", padx=6)

    def say(t):
        app.after(0, lambda: status.config(text=t, foreground="#1a5"))

    def finished(result, err):
        if err:
            btn.config(state="normal")
            status.config(text=f"Not installed: {err}", foreground="#a33"); return
        old_v, new_v, notes = result
        msg = (f"RadarLink {new_v} is installed in\n{folder.get()}" +
               (f"\n(updated from {old_v})" if old_v else "") + ("\n\n" + "\n".join(notes) if notes else ""))
        messagebox.showinfo("RadarLink setup", msg)
        if run_after.get():
            subprocess.Popen([os.path.join(folder.get(), rel.EXE_NAME)], cwd=folder.get(), close_fds=True)
        app.destroy()

    def go():
        if not agree.get():
            messagebox.showinfo("RadarLink setup", "Please read and accept the licence terms first."); return
        while running_copies():
            if not messagebox.askretrycancel("RadarLink setup", "RadarLink is running. Close it (and the "
                                             "RadarLink Relay), then press Retry."):
                return
        btn.config(state="disabled")
        args = (pkg, os.path.abspath(folder.get()), desk.get(), start.get(), fw.get(), say)

        def work():
            try:
                r = do_install(*args); app.after(0, finished, r, None)
            except (rel.ReleaseError, OSError) as e:
                app.after(0, finished, None, str(e))
        threading.Thread(target=work, daemon=True).start()
    btn.config(command=go)
    app.mainloop()


def main():
    p = argparse.ArgumentParser(description="RadarLink setup")
    p.add_argument("--package", help=argparse.SUPPRESS)          # testing: install a package from disk
    p.add_argument("--silent", action="store_true")
    p.add_argument("--dir")
    p.add_argument("--no-desktop", action="store_true")
    p.add_argument("--no-startmenu", action="store_true")
    p.add_argument("--firewall", action="store_true")
    a = p.parse_args()
    pkg = a.package or bundled(PACKAGE_NAME)
    try:
        man = rel.open_package(pkg)
    except rel.ReleaseError as e:
        if a.silent:
            print(f"[!] {e}"); sys.exit(2)
        import tkinter.messagebox as mb
        mb.showerror("RadarLink setup", f"This installer is damaged and cannot be used:\n{e}"); sys.exit(2)
    if a.silent:
        folder = os.path.abspath(a.dir or default_dir())
        if running_copies():
            print("[!] RadarLink is running - close it first"); sys.exit(3)
        try:
            old, new, notes = do_install(pkg, folder, not a.no_desktop, not a.no_startmenu, a.firewall, print)
        except (rel.ReleaseError, OSError) as e:
            print(f"[!] Not installed: {e}"); sys.exit(1)
        print(f"[+] RadarLink {new} installed in {folder}" + (f" (was {old})" if old else ""))
        for n in notes:
            print("[!]", n)
    else:
        gui(pkg, man)


if __name__ == "__main__":
    main()
