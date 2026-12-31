# RadarLink - screen pictures for the technician manual
"""Takes the screen pictures of the manual again, for example after a new version changed a screen.

    python docs/manual/make_pictures.py

It copies the program to a temporary folder and runs it there with a made-up radar, made-up users and an example
address, so no real site, setting or person is in a picture. The present RadarLink settings are not touched.
The pictures go to docs/manual/pictures. Takes about a minute; leave the mouse alone meanwhile."""
import glob, json, os, shutil, subprocess, sys, tempfile, threading, time

ME = os.path.abspath(__file__)
OUT = os.path.join(os.path.dirname(ME), "pictures")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(ME)))
PORT, IP, NAME = 8097, "192.168.10.20", "Nuwan Bandara"


def start():
    """In the program folder: make the copy and run this file again inside it."""
    sys.path.insert(0, ROOT)
    import radarlink_about as about
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        for f in glob.glob(os.path.join(ROOT, "*.py")) + [os.path.join(ROOT, "LICENSE")]:
            with open(f, encoding="utf-8") as s:
                text = s.read().replace(about.DESIGNER, NAME)
            with open(os.path.join(t, os.path.basename(f)), "w", encoding="utf-8") as d:
                d.write(text)
        shutil.copytree(os.path.join(ROOT, "assets"), os.path.join(t, "assets"))
        code = subprocess.run([sys.executable, ME, "--in", t], cwd=t).returncode
    sys.exit(code)


def example_settings(folder):
    import radarlink_accounts as racc
    users = [racc.make_user(n, "example-only-1", r) for n, r in (("admin", "admin"), ("operator", "operator"), ("viewer", "viewer"))]
    with open(os.path.join(folder, "radarlink_config.json"), "w") as f:
        json.dump(dict(device=1, width=1280, height=1024, area_mode="circle", circle_cx=640, circle_cy=512, circle_r=480,
                       host="127.0.0.1", port=PORT, auth=True, https_on=False, users=users, basic_on=True, site_name="Example site",
                       site_lat=6.9, site_lon=79.8, range_nm=6.0, rsd_auto=False, rec_on=True, nmea_port=0), f)


def run(folder):
    sys.path.insert(0, folder)
    example_settings(folder)
    import ctypes
    from ctypes import wintypes as W
    import cv2, numpy as np

    class Radar:                                              # the made-up radar picture
        def __init__(self, dev, *_): self.ok = dev == 1
        def isOpened(self): return self.ok
        def set(self, *_): return True
        def get(self, p): return {3: 1280, 4: 1024}.get(p, 0)
        def release(self): pass
        def read(self):
            time.sleep(0.05)
            f = np.full((1024, 1280, 3), (40, 18, 10), np.uint8)
            cv2.circle(f, (640, 512), 480, (22, 12, 6), -1)
            for r in (160, 320, 480):
                cv2.circle(f, (640, 512), r, (90, 130, 80), 1, cv2.LINE_AA)
            land = np.array([(1010, 300), (1060, 380), (1095, 500), (1080, 640), (1030, 760), (1000, 700), (1035, 590), (1020, 470), (985, 380)])
            cv2.fillPoly(f, [land], (40, 150, 190))
            a = time.time() * 2
            cv2.line(f, (640, 512), (int(640 + 480 * np.sin(a)), int(512 - 480 * np.cos(a))), (120, 200, 110), 2, cv2.LINE_AA)
            k = (time.time() % 1000) * 0.3
            for x, y in ((760 + k % 60, 330), (470, 690), (820, 640), (520, 300)):
                cv2.circle(f, (int(x), int(y)), 7, (0, 220, 255), -1)
            return self.ok, f
    cv2.VideoCapture = Radar
    import radarlink_devices, radarlink_addr, radarlink_server as rs, radarlink_accounts as racc
    radarlink_devices.list_names = lambda: ["Integrated Camera", "USB Video"]
    radarlink_addr.find = lambda *_: ([IP], [])
    radarlink_addr.default_ip = lambda *_: IP
    import base64, tkinter as tk
    import tkinter.messagebox as mb
    for n in ("askyesno", "showinfo", "showerror", "showwarning"):
        setattr(mb, n, lambda *a, **k: True)
    web = [False]                                             # signed in on the web pages, without typing
    parse = rs.BaseHTTPRequestHandler.parse_request

    def signed_in(self):
        ok = parse(self)
        if ok and web[0] and not self.headers.get("Authorization"):
            self.headers["Authorization"] = "Basic " + base64.b64encode(b"admin:example-only-1").decode()
        return ok
    rs.BaseHTTPRequestHandler.parse_request = signed_in
    import radarlink_gui as G

    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    for fn in (u.GetDC, u.GetAncestor, g.CreateCompatibleDC, g.CreateCompatibleBitmap, g.SelectObject):
        fn.restype = ctypes.c_void_p
    H = ctypes.c_void_p
    u.GetAncestor.argtypes = [H, W.UINT]; u.GetDC.argtypes = [H]; u.PrintWindow.argtypes = [H, H, W.UINT]; u.ReleaseDC.argtypes = [H, H]
    u.GetWindowRect.argtypes = [H, H]
    g.CreateCompatibleDC.argtypes = [H]; g.CreateCompatibleBitmap.argtypes = [H, ctypes.c_int, ctypes.c_int]; g.SelectObject.argtypes = [H, H]
    g.GetDIBits.argtypes = [H, H, W.UINT, W.UINT, H, H, W.UINT]; g.DeleteObject.argtypes = [H]; g.DeleteDC.argtypes = [H]

    def shot(w, name):
        save(name, grab(w))

    def grab(w):
        """One widget (or window) as a picture; other windows in front do not matter."""
        top = w.winfo_toplevel(); w.update(); time.sleep(0.15); w.update()
        h = u.GetAncestor(top.winfo_id(), 2); r = W.RECT(); u.GetWindowRect(h, ctypes.byref(r)); ww, hh = r.right - r.left, r.bottom - r.top
        dc = u.GetDC(None); m = g.CreateCompatibleDC(dc); bm = g.CreateCompatibleBitmap(dc, ww, hh); old = g.SelectObject(m, bm)
        u.PrintWindow(h, m, 2)
        hd = np.zeros(10, np.int32); hd[0], hd[1], hd[2], hd[3] = 40, ww, -hh, 1 | (32 << 16); buf = np.zeros((hh, ww, 4), np.uint8)
        g.SelectObject(m, old); g.GetDIBits(m, bm, 0, hh, buf.ctypes.data, hd.ctypes.data, 0)
        g.DeleteObject(bm); g.DeleteDC(m); u.ReleaseDC(None, dc)
        x, y = w.winfo_rootx() - r.left, w.winfo_rooty() - r.top
        pic = buf[y:y + w.winfo_height(), x:x + w.winfo_width(), :3]
        return pic

    def save(name, pic):
        cv2.imencode(".png", pic, [cv2.IMWRITE_PNG_COMPRESSION, 9])[1].tofile(os.path.join(OUT, name + ".png")); print("  ", name, pic.shape[1], "x", pic.shape[0], flush=True)

    def page(name, path, size, auth):
        """A web page, by a hidden Edge."""
        web[0] = auth
        to = os.path.join(folder, name + ".png")
        exe = next(p for p in EDGE if os.path.exists(p))
        for _ in range(4):                                    # again when the radar picture was not there yet
            take(exe, to, path, size)
            pic = cv2.imdecode(np.fromfile(to, np.uint8), cv2.IMREAD_COLOR)
            if not auth or pic[200:500, 500:900].max(axis=(1, 2)).mean() > 100:
                break
        save(name, pic)

    def take(exe, to, path, size):
        if os.path.exists(to): os.remove(to)
        subprocess.run([exe, "--headless", "--disable-gpu", f"--user-data-dir={os.path.join(folder, 'edge')}", "--hide-scrollbars", "--timeout=6000",
                        f"--window-size={size[0]},{size[1]}", f"--screenshot={to}", f"http://127.0.0.1:{PORT}{path}"], capture_output=True, timeout=60)
        for _ in range(20):
            if os.path.exists(to): break
            time.sleep(0.3)

    G.App.ho_my_url = lambda self: f"https://{IP}:8080"
    app = G.App()
    fails = []

    def whole(inner):
        """A settings tab from top to bottom, also when it is longer than the window."""
        view, need = inner.master, inner.winfo_height()
        seen = min(view.winfo_height(), app.winfo_screenheight() - view.winfo_rooty() - 60)
        out = np.full((need, inner.winfo_width(), 3), 240, np.uint8)
        for y in sorted({*range(0, need, seen), max(0, need - 1)}):
            view.yview_moveto(y / need)
            app.update(); time.sleep(0.2)
            at = view.winfo_rooty() - inner.winfo_rooty()
            pic = grab(view)[:seen, :inner.winfo_width()]
            pic = pic[:need - at]; out[at:at + len(pic), :pic.shape[1]] = pic
        return out

    def label_y(inner, text):
        return next(w.winfo_y() for w in inner.winfo_children() if w.winfo_class() == "TLabel" and str(w.cget("text")).startswith(text))

    def tab(text):
        nb = next(w for w in app.left.winfo_children() if w.winfo_class() == "TNotebook")
        i = next(i for i in range(nb.index("end")) if nb.tab(i, "text") == text)
        nb.select(i)
        outer = nb.nametowidget(nb.tabs()[i])
        inner = outer.winfo_children()[0].winfo_children()[0]
        return inner

    def script():
        while not app.splash.closed:
            yield 0.3
        app.geometry("1366x705+0+0")
        if not app.g: app.toggle_run()
        while not (app.g and app.g.clean_frame is not None):
            yield 0.3
        app.show_address(); yield 1.5
        app.tracker.add(310, 658, "Boat 1", who="example"); app.tracker.add(660, 608, "Boat 2", who="example"); yield 12
        shot(app, "main_screen")
        app.admin_login(); d = app.winfo_children()[-1]; yield 0.4; shot(d, "admin_sign_in"); d.destroy()
        for name, path, size, auth in (("web_sign_in", "/", (900, 560), False), ("web_live", "/", (1366, 705), True), ("web_playback", "/playback", (1366, 705), True)):
            t = threading.Thread(target=page, args=(name, path, size, auth), daemon=True); t.start()
            while t.is_alive():
                yield 0.1
        web[0] = False
        app.admin_name = "admin"; app.set_mode("admin"); app.show_panel(True); yield 1.2
        shot(app, "admin_screen")
        app.lists["sources"] = []
        app.v["host"].set("0.0.0.0"); app.v["https_on"].set(True); app.v["port"].set("8080"); app.v["rec_dir"].set(r"C:\RadarLink\recordings")
        app.show_urls(); app.show_users()
        app.v["nmea_port"].set("10110")
        for text, name, cuts in (("Capture", "tab_capture", []), ("Stream", "tab_stream", []), ("Recording", "tab_recording", []),
                                 ("Network", "tab_network", []), ("Serial", "tab_serial", []),
                                 ("System", "tab_system", ["Connection to the operations room", "Remote connections", "Handover between sites", "Program and updates"]),
                                 ("Overlay", "tab_overlay", ["Tracking", "Areas to ignore", "Site", "The radar circle (Capture tab)"])):
            inner = tab(text); yield 0.8
            pic = whole(inner)
            if text == "Stream":                              # frame rate, time and presets are enough
                pic = pic[:sorted(w.winfo_y() for w in inner.winfo_children() if w.winfo_class() == "TLabelframe")[1] - 4]
            if text == "Network":                             # its last note does not fit the window
                pic = pic[:app.lbl_basic.winfo_y() - 2]
            ys = [0] + [label_y(inner, c) - 3 for c in cuts] + [len(pic)]
            for i in range(len(ys) - 1):
                if (text, i) in (("System", 4), ("Overlay", 4)):   # "Python source", not so at a site; a last note
                    continue
                save(name + (f"_{i + 1}" if cuts else ""), pic[ys[i]:ys[i + 1]])
        app.v["host"].set("127.0.0.1"); app.v["port"].set(str(PORT)); app.v["https_on"].set(False)

        def later():                                          # user_dialog waits until it is closed
            d = app.grab_current().winfo_toplevel(); shot(d, "add_user"); d.destroy()
        app.after(500, later); app.user_dialog("Add user"); yield 0.3
        import radarlink_sourceui as rsui
        d = rsui.SourceDialog(app, None, app.collect()); d.v["name"].set("Radar 1")
        d.kind.set("Capture card"); d.kind_changed(); d.pick.set(d.cb_pick.cget("values")[1]); d.test(); yield 2
        for k, v in (("cx", 640), ("cy", 512), ("r", 480)): d.v[k].set(v)
        d.draw_marks(); yield 0.5; shot(d, "add_picture"); d.destroy()
        d = app.welcome(); yield 0.4; shot(d, "first_start"); d.destroy()
        import radarlink_transfer as rt, radarlink_transferui as rtui
        p = os.path.join(folder, "RadarLink settings - Example site.txt")
        with open(p, "w", encoding="utf-8") as f: f.write(rt.export_text(dict(app.collect(), port=8080, https_on=True), rtui.all_defaults(), credit=False))
        pkg = rt.read(p); need, rt.needs_password = rt.needs_password, lambda _: False
        d = app.import_dialog(pkg, os.path.basename(p)); yield 0.4; shot(d, "import_settings"); d.destroy(); rt.needs_password = need

    gen = script()

    def step():
        try:
            app.after(int(next(gen) * 1000), step)
        except StopIteration:
            app.on_close()
        except Exception:
            import traceback; traceback.print_exc(); fails.append(1); app.on_close()
    app.after(200, step); app.mainloop()

    # the installer window, from its source; nothing is installed because the button is never pressed
    import radarlink_setup as rset
    rset.default_dir = lambda: r"C:\Users\Radar\AppData\Local\Programs\RadarLink"
    rset.bundled = lambda n: os.path.join(folder, "LICENSE" if n == "LICENSE.txt" else n)
    main = tk.Tk.mainloop

    def picture(self, n=0):
        self.after(700, lambda: (shot(self, "setup"), self.destroy())); main(self)
    tk.Tk.mainloop = tk.Misc.mainloop = picture
    main = main if main is not picture else tk.Misc.mainloop
    import radarlink_about as about
    rset.gui(None, {"version": about.VERSION})
    sys.exit(1 if fails else 0)


EDGE = [os.path.join(os.environ.get(v, ""), p) for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")
        for p in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe")]

if __name__ == "__main__":
    run(sys.argv[2]) if sys.argv[1:2] == ["--in"] else start()
