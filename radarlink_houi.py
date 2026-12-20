#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Window part of the handover between sites (radarlink_handover.py): pairing in the System tab, Hand over on a
track, and expected targets on the picture with Accept and Reject. Mixed into the main window (radarlink_gui.App)."""
import math
import socket
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

import cv2

import radarlink_handover as rho
import radarlink_marks as rmk
import radarlink_operators as rops
from radarlink_basic import APP

WHO = "radar PC"
COLOUR = "#ff9f1a"


class HandoverUI:
    # ---- System tab
    def build_handover(self, t, r, cfg):
        ttk.Separator(t).grid(row=r, column=0, columnspan=3, sticky="ew", pady=8); r += 1
        ttk.Label(t, text="Handover between sites", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self.check(t, r, "Hand over tracks to other radar sites and take them from them", "ho_on", cfg); r += 1
        self.row_entry(t, r, "Answer within (min)", "ho_wait_min", cfg, 6); r += 1
        self.row_entry(t, r, "This site's address", "ho_url", cfg, 26); r += 1
        self.note(t, r, "Only for sites that reach this one directly on the internal network, e.g. "
                        f"{self.ho_my_url()}. Sites using the operations room relay need nothing here."); r += 1
        ttk.Button(t, text="Apply", command=self.ho_apply).grid(row=r, column=0, sticky="w", pady=4); r += 1
        self.tv_ho = ttk.Treeview(t, columns=("state",), height=4, selectmode="browse")
        self.tv_ho.heading("#0", text="Site"); self.tv_ho.column("#0", width=110, stretch=False)
        self.tv_ho.heading("state", text="Connection and state"); self.tv_ho.column("state", width=230)
        self.tv_ho.grid(row=r, column=0, columnspan=3, sticky="ew"); r += 1
        bf = ttk.Frame(t); bf.grid(row=r, column=0, columnspan=3, sticky="w", pady=2); r += 1
        for txt, cmd in (("Invite a site…", self.ho_invite), ("Enter a code…", self.ho_enter), ("Change…", self.ho_edit),
                         ("Remove", self.ho_remove)):
            ttk.Button(bf, text=txt, command=cmd).pack(side="left", padx=(0, 4))
        self.note(t, r, "Pairing: press Invite a site here and give the code to the other site's admin, who enters it "
                        "with Enter a code. Each pair of sites has its own key; every handover message is encrypted with "
                        "it, also through the relay. Needs at both sites: the radar's position, north, range and a correct "
                        "clock."); r += 1
        self.ho_list()
        return r

    def ho_my_url(self):
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except OSError:
            ip = "192.168.1.10"
        return f"{'https' if self.v['https_on'].get() else 'http'}://{ip}:{self.v['port'].get()}"

    def ho_sites_now(self):
        return self.g.a.ho_sites if self.g else self.lists["ho_sites"]

    def ho_set_sites(self, sites, what):
        sites = rho.validate_sites(sites)
        self.lists["ho_sites"] = [dict(s) for s in sites]
        if self.g:
            self.g.a.ho_sites = sites
        self.save_cfg(quiet=True)
        if what:
            self.sec(what[0], what[1])
        if "ho_sites" in self.lost_keys:
            self.lost_keys.remove("ho_sites")
        self.ho_list()

    def ho_apply(self):
        cfg = self.save_cfg(quiet=True)
        if not cfg:
            return
        if self.g:
            self.g.a.ho_on, self.g.a.ho_url = bool(cfg["ho_on"]), cfg["ho_url"]
            self.apply_live(("ho_wait_min",), "Handover settings")
        else:
            self.set_status("Handover settings saved")

    def ho_list(self):
        tv = getattr(self, "tv_ho", None)
        if not tv:
            return
        ho = self.stats.get("handover") if self.g and self.stats else None
        live = {s["id"]: s for s in ho.screen(None, None)["sites"]} if ho else {}
        rows = []                                             # one row per saved site, in the same order: the buttons go by row
        for s in self.ho_sites_now():
            p = live.get(s["id"]) or {}
            rows.append(dict(s, name=s["name"] or p.get("name") or "(waiting for the other site)", link=p.get("link", ""),
                             error=p.get("error", ""), clock_s=p.get("clock_s")))
        sel = tv.selection()
        tv.delete(*tv.get_children())
        for i, s in enumerate(rows):
            text = "key lost: pair this site again" if not s["key"] else rho.site_text(s)
            tv.insert("", "end", iid=str(i), text=s["name"], values=(text,))
        if sel and tv.exists(sel[0]):
            tv.selection_set(sel[0])

    def ho_selected(self):
        sel = self.tv_ho.selection()
        if not sel:
            messagebox.showinfo(APP, "Select a site in the list first."); return None
        sites = [dict(s) for s in self.ho_sites_now()]
        i = int(sel[0])
        return (sites, i) if i < len(sites) else None

    def ho_invite(self):
        if not self.need_admin():
            return
        if len(self.ho_sites_now()) >= rho.MAX_SITES:
            messagebox.showinfo(APP, f"At most {rho.MAX_SITES} sites."); return
        direct = messagebox.askyesnocancel(APP, "Can the other site reach this site directly on the internal network?\n\n"
                                                "Yes: directly (this site's address goes into the code)\n"
                                                "No: through the operations room relay")
        if direct is None:
            return
        url = ""
        if direct:
            url = simpledialog.askstring(APP, "This site's address, as the other site reaches it:",
                                         initialvalue=self.v["ho_url"].get() or self.ho_my_url(), parent=self)
            if not url:
                return
            self.v["ho_url"].set(url.strip())
        code, entry = rho.make_invite(self.site_id, self.v["site_name"].get(), url.strip() if url else "")
        entry["path"] = "direct" if direct else "relay"
        self.ho_set_sites(self.ho_sites_now() + [entry], ("handover invitation made", "path " + entry["path"]))
        d = tk.Toplevel(self); d.title("Handover invitation"); d.transient(self); d.resizable(False, False)
        ttk.Label(d, text="Give this code to the other site's admin (Enter a code…). It contains the key for the two sites:\n"
                          "send it only to them. It works once.", wraplength=420, justify="left").pack(padx=12, pady=(10, 4), anchor="w")
        tx = tk.Text(d, width=56, height=5, wrap="char", font=("Consolas", 10)); tx.insert("1.0", code); tx.configure(state="disabled")
        tx.pack(padx=12, pady=4)

        def copy():
            self.clipboard_clear(); self.clipboard_append(code); self.set_status("Code copied")
        bf = ttk.Frame(d); bf.pack(pady=(2, 10))
        ttk.Button(bf, text="Copy", command=copy).pack(side="left", padx=4)
        ttk.Button(bf, text="Close", command=d.destroy).pack(side="left", padx=4)
        self.ho_invite_win = d

    def ho_enter(self):
        if not self.need_admin():
            return
        code = simpledialog.askstring(APP, "Paste the code from the other site (it starts with RLH1-):", parent=self)
        if not code:
            return
        try:
            e = rho.read_invite(code)
        except ValueError as ex:
            messagebox.showerror(APP, str(ex)); return
        if e["id"] == self.site_id:
            messagebox.showerror(APP, "That code was made at this site."); return
        sites = [s for s in self.ho_sites_now() if s["id"] != e["id"]]
        self.ho_set_sites(sites + [e], ("handover site paired", f"{e['name']} ({e['id']}), path {e['path']}"))
        ho = self.stats.get("handover") if self.g and self.stats else None
        if ho:
            ho.hello(e["id"])
        messagebox.showinfo(APP, f"{e['name']} added ({'directly at ' + e['url'] if e['path'] == 'direct' else 'through the operations room relay'})."
                                 + ("" if self.v["ho_on"].get() else "\n\nTurn on handover above and press Apply to use it."))

    def ho_edit(self):
        if not self.need_admin():
            return
        got = self.ho_selected()
        if not got:
            return
        sites, i = got
        s = sites[i]
        d = tk.Toplevel(self); d.title(f"Handover site {s['name']}"); d.transient(self); d.grab_set(); d.resizable(False, False)
        f = ttk.Frame(d, padding=10); f.pack()
        path, url = tk.StringVar(value=s["path"]), tk.StringVar(value=s["url"])
        snd, rcv = tk.BooleanVar(value=s["send"]), tk.BooleanVar(value=s["receive"])
        ttk.Radiobutton(f, text="Through the operations room relay", value="relay", variable=path).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(f, text="Directly, at this address:", value="direct", variable=path).grid(row=1, column=0, sticky="w")
        ttk.Entry(f, textvariable=url, width=30).grid(row=1, column=1, sticky="w")
        ttk.Checkbutton(f, text="May hand over to this site", variable=snd).grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Checkbutton(f, text="May take handovers from this site", variable=rcv).grid(row=3, column=0, columnspan=2, sticky="w")

        def ok():
            s.update(path=path.get(), url=url.get().strip(), send=snd.get(), receive=rcv.get())
            try:
                self.ho_set_sites(sites, ("handover site changed", f"{s['name']}: path {s['path']}, send {s['send']}, receive {s['receive']}"))
            except ValueError as e:
                messagebox.showerror(APP, str(e), parent=d); return
            d.destroy()
        bf = ttk.Frame(f); bf.grid(row=4, column=0, columnspan=2, pady=(8, 0))
        ttk.Button(bf, text="Save", command=ok).pack(side="left", padx=4)
        ttk.Button(bf, text="Cancel", command=d.destroy).pack(side="left", padx=4)

    def ho_remove(self):
        if not self.need_admin():
            return
        got = self.ho_selected()
        if not got:
            return
        sites, i = got
        name = sites[i]["name"] or "the invited site"
        if messagebox.askyesno(APP, f"Remove {name}? Handovers to and from it stop; to use it again, pair the sites again."):
            gone = sites.pop(i)
            self.ho_set_sites(sites, ("handover site removed", f"{name} ({gone['id'] or 'invitation'})"))

    def need_admin(self):
        return getattr(self, "mode", "admin") == "admin"

    # ---- on the picture
    def ho_state(self):
        """What the handover desk shows now (picture positions included), or None."""
        ho = self.stats.get("handover") if self.g and self.stats else None
        if not ho or not self.g.a.ho_on or not self.g.out_size[0]:
            return None
        geom = self.g.geometry()
        hub = self.stats.get("hub")
        own = hub.state.snapshot_targets()[1] if hub else {}
        return ho.screen(geom, own, self.g.track_list(trail=False))

    def ho_draw(self, frame, st):
        """Expected targets: a broken circle round the predicted position, and RadarLink's suggested echo."""
        exp = [h for h in st["incoming"] if h["state"] == "expected" and h.get("x") is not None]
        if not exp:
            return frame
        img = frame.copy()
        h_, w_ = img.shape[:2]
        s = max(w_, h_) / 800.0
        col, th = rmk.bgr(COLOUR), max(1, int(round(1.5 * s)))
        for h in exp:
            r = h["r"]
            pts = [(h["x"] + r * math.sin(a / 24 * 2 * math.pi), h["y"] - r * math.cos(a / 24 * 2 * math.pi)) for a in range(24)]
            rmk._dashed(img, pts, col, th, 6 * s, 4 * s)
            if h.get("sx") is not None:
                q = 7 * s
                cv2.rectangle(img, (int(h["sx"] - q), int(h["sy"] - q)), (int(h["sx"] + q), int(h["sy"] + q)), col, th, cv2.LINE_AA)
            m, sec = divmod(max(0, h.get("left_s") or 0), 60)
            txt = f"{h['name']} from {h['from_name']} {m}:{sec:02d}"
            p = (int(h["x"] - r), int(h["y"] + r + 14 * s))
            cv2.putText(img, txt, p, cv2.FONT_HERSHEY_SIMPLEX, 0.42 * s, (0, 0, 0), max(1, int(s)) + 2, cv2.LINE_AA)
            cv2.putText(img, txt, p, cv2.FONT_HERSHEY_SIMPLEX, 0.42 * s, col, max(1, int(s)), cv2.LINE_AA)
        return img

    def ho_near(self, x, y):
        """Expected target under the mouse (canvas point)."""
        st = getattr(self, "_ho_st", None)
        if not st or not self.view:
            return None
        s, cx, cy = self.view[2], self.view[3], self.view[4]
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        for h in st["incoming"]:
            if h["state"] != "expected" or h.get("x") is None:
                continue
            hx, hy = cw / 2 + (h["x"] - cx) * s, ch / 2 + (h["y"] - cy) * s
            if math.hypot(hx - x, hy - y) <= max(14, h["r"] * s + 6):
                return h
        return None

    def ho_menu(self, m, h, pt):
        m.add_command(label=f"Handover: {h['name']} from {h['from_name']} ({h['common']})", state="disabled")
        if h.get("note"):
            m.add_command(label=f"Note: {h['note']}", state="disabled")
        if h.get("sx") is not None:
            m.add_command(label="Accept on the suggested echo", command=lambda: self.ho_accept(h["hid"]))
        if pt:
            m.add_command(label="Accept on the echo here", command=lambda: self.ho_accept(h["hid"], pt))
        m.add_command(label="Reject…", command=lambda: self.ho_reject(h["hid"], h["name"]))

    def ho_track_menu(self, m, t):
        """'Hand over to' on a track's menu."""
        st = getattr(self, "_ho_st", None)
        if not st:
            return
        sites = [s for s in st["sites"] if s["send"] and not s["pending"]]
        if not sites:
            return
        sub = tk.Menu(m, tearoff=0)
        for s in sites:
            sub.add_command(label=s["name"] + ("" if s["link"] != "down" else "  (no link: sent later)"),
                            command=lambda s=s: self.ho_offer(t["id"], s["id"]))
        m.add_cascade(label="Hand over to", menu=sub)
        for h in st["outgoing"]:
            if h["tid"] == t["id"] and h["state"] in ("sending", "offered"):
                m.add_command(label=f"Withdraw handover to {h['to_name']}", command=lambda h=h: self.ho_do(lambda ho: ho.cancel(h["hid"], self.ho_who())))

    def ho_offer_sel(self):
        tid = self.trk_selected()
        if not tid:
            return
        m = tk.Menu(self, tearoff=0)
        self.ho_track_menu(m, {"id": tid})
        if m.index("end") is None:
            messagebox.showinfo(APP, "No site to hand over to. Pair a site and turn on handover (System tab)."); return
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def ho_who(self):
        return getattr(self, "admin_name", None) or WHO

    def ho_do(self, fn):
        ho = self.stats.get("handover") if self.g and self.stats else None
        if not ho:
            return None
        try:
            return fn(ho)
        except ValueError as e:
            messagebox.showerror(APP, str(e))
            return None

    def ho_offer(self, tid, sid):
        if self.ho_do(lambda ho: ho.offer(tid, sid, self.ho_who(), rops.public(self.operators.duty))):
            self.set_status(f"{tid} offered, waiting for the other site")

    def ho_accept(self, hid, pt=None):
        op = rops.public(self.operators.duty)
        tid = self.ho_do(lambda ho: ho.accept(hid, self.ho_who(), op, *(pt if pt else (None, None))))
        if tid:
            self.set_status(f"Accepted as {tid}")

    def ho_reject(self, hid, name):
        why = simpledialog.askstring(APP, f"Why is {name} rejected? (the other site is told)", parent=self)
        if why and why.strip():
            self.ho_do(lambda ho: ho.reject(hid, self.ho_who(), why.strip()))

    def ho_text(self, st):
        """One line about open handovers and suggestions, above the track list."""
        if not st:
            return ""
        parts = []
        state = {"sending": "waiting to send", "offered": "waiting for answer"}
        for h in st["outgoing"]:
            if h["state"] in state:
                parts.append(f"{h['tid']} {h['name']} → {h['to_name']}: {state[h['state']]}" + (" (link down)" if h.get("wait") else ""))
        for h in st["incoming"]:
            if h["state"] == "expected":
                parts.append(f"{h['name']} expected from {h['from_name']}: right-click it to accept")
        for s in st["suggest"]:
            parts.append(s["text"])
        return " · ".join(parts[:4])
