#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""The AI tab of the RadarLink window (admin), and accepting or rejecting AI suggestions on the picture."""
import datetime, os, subprocess, sys, threading, time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import radarlink_ai as rai
import radarlink_operators as rops
from radarlink_basic import APP

HERE = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else rai.__file__))

STATES = {"off": "Off", "missing": "No AI in the folder", "unapproved": "Waiting for approval", "error": "Fault",
          "waiting": "Waiting for a picture", "running": "Running", "slow": "Running, slow"}


class AIUI:
    """Mixin for the RadarLink window (App)."""

    def ai_folder_path(self):
        return self.g.a.ai_dir if self.g else rai.ai_folder(HERE)

    def build_ai(self, nb, cfg):
        t = self.settings_tab(nb, "AI")
        r = 0
        self.check(t, r, "Show AI suggestions", "ai_on", cfg); r += 1
        ttk.Label(t, text="When at least").grid(row=r, column=0, sticky="w")
        f = ttk.Frame(t); f.grid(row=r, column=1, columnspan=2, sticky="w"); r += 1
        ttk.Entry(f, width=5, textvariable=self.var("ai_min_sure", cfg)).pack(side="left")
        ttk.Label(f, text="% sure").pack(side="left", padx=4)
        ttk.Button(t, text="Apply", command=lambda: self.apply_live(("ai_on", "ai_min_sure"), "AI")).grid(row=r, column=0, sticky="w", pady=4); r += 1
        self.lbl_ai = ttk.Label(t, text="", foreground="#333", wraplength=300, justify="left")
        self.lbl_ai.grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1
        bf = ttk.Frame(t); bf.grid(row=r, column=0, columnspan=3, sticky="w", pady=2); r += 1
        ttk.Button(bf, text="Approve…", command=self.ai_approve).pack(side="left")
        ttk.Button(bf, text="Open folder", command=self.ai_open).pack(side="left", padx=4)
        ttk.Button(bf, text="Put example", command=self.ai_example).pack(side="left")
        self.note(t, r, "The AI only suggests targets (dashed square). An operator accepts or rejects each one "
                        "(right-click). Tracking never depends on it.\n\nPut the AI in the folder, then Approve. "
                        "When any file in it changes, the AI stops until it is approved again. A program can do "
                        "anything this Windows user can: approve only AIs you trust."); r += 1
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        ttk.Label(t, text="Recordings (this PC's time)").grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        today = datetime.date.today().isoformat()
        self.ai_from, self.ai_to = tk.StringVar(value=f"{today} 00:00"), tk.StringVar(value=f"{today} 23:59")
        for label, v in (("From", self.ai_from), ("To", self.ai_to)):
            ttk.Label(t, text=label).grid(row=r, column=0, sticky="w")
            ttk.Entry(t, width=17, textvariable=v).grid(row=r, column=1, columnspan=2, sticky="w", pady=1); r += 1
        bf = ttk.Frame(t); bf.grid(row=r, column=0, columnspan=3, sticky="w", pady=4); r += 1
        self.btn_ai_test = ttk.Button(bf, text="Test AI on them", command=self.ai_test)
        self.btn_ai_test.pack(side="left")
        self.btn_ai_export = ttk.Button(bf, text="Export training data…", command=self.ai_export)
        self.btn_ai_export.pack(side="left", padx=4)
        self.lbl_ai_job = ttk.Label(t, text="", foreground="#333", wraplength=300, justify="left")
        self.lbl_ai_job.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.note(t, r, "Test: the AI looks at the recorded pictures; live tracks are not touched. "
                        "Training data: the pictures with the operators' tracks. Ships nobody tracked are missing, "
                        "so check them by eye before training."); r += 1
        self.ai_job = None

    # ---- approval
    def ai_approved(self):
        return self.g.a.ai_approved if self.g else self.ai_appr

    def ai_approve(self):
        folder = self.ai_folder_path()
        try:
            m = rai.read_manifest(folder)
            h, files, size = rai.folder_hash(folder)
            if m["kind"] == "onnx":
                rai.OnnxEngine(m)                           # RadarLink checks the model can be read
        except (OSError, rai.AIError) as e:
            messagebox.showerror(APP, f"The AI cannot be approved:\n\n{e}\n\nFolder: {folder}"); return
        what = (f"Model file {os.path.basename(m['model'])}" if m["kind"] == "onnx"
                else "Own program: " + " ".join(m["command"]))
        if not messagebox.askyesno(APP, f"Approve this AI?\n\n{m['name']} {m['version']}\n{what}\n"
                                        f"{files} files, {size / 1024 ** 2:.1f} MB\n\n{m['note']}\n\n"
                                        "Approve only an AI from someone you trust.", icon="warning"):
            return
        self.ai_appr = {"hash": h, "name": m["name"], "version": m["version"], "time": int(time.time())}
        if self.g:
            self.g.a.ai_approved = dict(self.ai_appr)
        self.save_cfg(quiet=True)
        if self.tracker:
            self.tracker.note("radar PC", f"AI {m['name']} {m['version']} approved")
        self.sec("AI approved", f"{m['name']} {m['version']}, {what}")
        self.set_status(f"AI {m['name']} {m['version']} approved")

    def ai_open(self):
        d = self.ai_folder_path()
        os.makedirs(d, exist_ok=True)
        if sys.platform.startswith("win"):
            os.startfile(d)
        else:
            subprocess.Popen(["xdg-open", d])

    def ai_example(self):
        d = self.ai_folder_path()
        if os.path.exists(os.path.join(d, rai.MANIFEST)) and not messagebox.askyesno(
                APP, f"There is already an AI in\n{d}\n\nReplace its {rai.MANIFEST} with the example?"):
            return
        rai.write_example(d)
        self.set_status("Example AI put in the AI folder - approve it to try it")

    def show_ai(self):
        if time.time() - getattr(self, "_ai_t", 0) < 1:
            return
        self._ai_t = time.time()
        if not self.g or not self.g.ai:
            appr = self.ai_appr
            self.lbl_ai.config(text="Starts with streaming." + (f"\nApproved: {appr.get('name')} {appr.get('version')}" if appr else ""))
            return
        st = self.g.ai.status()
        txt = f"{STATES.get(st['state'], st['state'])}: {st['text']}"
        if st["state"] in ("running", "slow"):
            txt += f"\n{st['count']} suggestion(s) now"
        self.lbl_ai.config(text=txt, foreground="#a00" if st["state"] in ("error", "unapproved") else "#333")

    # ---- suggestions on the picture
    def ai_near(self, x, y):
        if not self.g or not self.g.ai or not self.view or not self.g.a.ai_on:
            return None
        s, cx, cy = self.view[2], self.view[3], self.view[4]
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        for a in self.g.ai_out()["suggestions"]:
            if abs(cw / 2 + (a["x"] - cx) * s - x) < max(12, a["w"] * s / 2 + 4) and abs(ch / 2 + (a["y"] - cy) * s - y) < max(12, a["h"] * s / 2 + 4):
                return a
        return None

    def ai_menu(self, m, a):
        m.add_command(label=f"AI suggestion {a['id']} ({a['sure']} % sure)", state="disabled")
        m.add_command(label="Accept: start a track…", command=lambda: self.ai_accept(a["id"]))
        m.add_command(label="Reject", command=lambda: self.trk_do(lambda k: self.g.ai_reject(a["id"], "radar PC")))

    def ai_accept(self, sid):
        tid = self.trk_do(lambda k: self.g.ai_accept(sid, "radar PC", rops.public(self.operators.duty)))
        if tid:
            self.mark_form(tid, new=True)

    # ---- recordings
    def ai_times(self):
        out = []
        for v in (self.ai_from, self.ai_to):
            try:
                out.append(datetime.datetime.strptime(v.get().strip(), "%Y-%m-%d %H:%M").timestamp())
            except ValueError:
                raise ValueError("Write the times like 2026-12-18 14:30")
        if out[1] <= out[0]:
            raise ValueError("'To' must be after 'From'")
        return out[0], out[1] + 59

    def ai_job_run(self, name, work):
        if self.ai_job:
            messagebox.showinfo(APP, "Wait until the running job is finished."); return
        self.ai_job = {"name": name, "text": f"{name}: starting", "done": None}
        for b in (self.btn_ai_test, self.btn_ai_export):
            b.state(["disabled"])

        def go():
            job = self.ai_job
            try:
                job["done"] = ("ok", work(lambda i, n: job.update(text=f"{name}: {i} of {n} pictures")))
            except Exception as e:
                job["done"] = ("error", str(e))
        threading.Thread(target=go, daemon=True).start()
        self.after(300, self.ai_job_check)

    def ai_job_check(self):
        job = self.ai_job
        if not job:
            return
        self.lbl_ai_job.config(text=job["text"])
        if not job["done"]:
            self.after(300, self.ai_job_check); return
        self.ai_job = None
        for b in (self.btn_ai_test, self.btn_ai_export):
            b.state(["!disabled"])
        kind, val = job["done"]
        if kind == "error":
            self.lbl_ai_job.config(text=f"{job['name']}: stopped")
            messagebox.showerror(APP, f"{job['name']} stopped:\n\n{val}")
        else:
            val()

    def ai_rec_dir(self):
        return self.g.a.rec_dir if self.g else self.v["rec_dir"].get()

    def ai_test(self):
        try:
            t0, t1 = self.ai_times()
            appr = self.ai_approved() or {}
            folder = self.ai_folder_path()
            if appr.get("hash") != rai.folder_hash(folder)[0]:
                raise ValueError("Approve the AI first (its files are new or changed).")
        except (ValueError, OSError, rai.AIError) as e:
            messagebox.showerror(APP, str(e)); return
        rec, sure, keys = self.ai_rec_dir(), int(self.v["ai_min_sure"].get() or 50), self.rec_keys_now()

        def work(progress):
            n = len(rai.recorded(rec, t0, t1, keys))
            if not n:
                raise ValueError("No recorded pictures in that time")
            rep, csv_text = rai.test_on_recordings(folder, rec, t0, t1, sure, max(1, n // 2000), progress, keys=keys)

            def show():
                self.lbl_ai_job.config(text=f"Test: {rep['pictures']} pictures done")
                msg = (f"{rep['name']} {rep['version']} on {rep['pictures']} recorded pictures:\n\n"
                       f"Tracked ships found by the AI: {rep['found']} of {rep['tracks']}\n"
                       f"AI suggestions where there was no track: {rep['not_a_track']}\n"
                       f"(some may be real ships nobody tracked)\n"
                       f"Time per picture: {rep['ms_mean']} ms on average, {rep['ms_max']} ms at most\n\n"
                       "Save the details for Excel?")
                if messagebox.askyesno(APP, msg):
                    p = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="ai_test.csv", filetypes=[("CSV", "*.csv")])
                    if p:
                        with open(p, "w", encoding="utf-8-sig", newline="") as f:
                            f.write(csv_text)
            return show
        self.ai_job_run("Test", work)

    def ai_export(self):
        try:
            t0, t1 = self.ai_times()
        except ValueError as e:
            messagebox.showerror(APP, str(e)); return
        out = filedialog.askdirectory(title="Empty folder for the training data")
        if not out:
            return
        if os.listdir(out) and not messagebox.askyesno(APP, "That folder is not empty. Add the training data to it?"):
            return
        rec, keys = self.ai_rec_dir(), self.rec_keys_now()

        def work(progress):
            n = rai.export_training(rec, t0, t1, out, progress=progress, keys=keys)
            if not n:
                raise ValueError("No recorded pictures with tracks in that time")

            def show():
                self.lbl_ai_job.config(text=f"Training data: {n} pictures saved")
                messagebox.showinfo(APP, f"{n} pictures with their tracks saved in\n{out}\n\n"
                                         "Ships nobody tracked are not labelled. Check every picture before training.")
            return show
        self.ai_job_run("Training data", work)
