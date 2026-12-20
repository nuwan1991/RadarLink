# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Opening screen: radar sweep with thin points and a loading bar that follows the real start-up steps.

The look can be replaced without any change to the program. Files are searched first in the `splash`
folder next to RadarLink, then in the program's own assets/splash folder (the standard design):

    animation.mp4 or animation.gif     replaces the radar sweep
    background.png or background.jpg   own picture behind the radar sweep

A missing or damaged file is skipped, so RadarLink always opens. The points are decoration, not targets.
"""
import base64, math, os, random, sys, time
import tkinter as tk

import cv2
import numpy as np

import radarlink_about as about

W, H = 960, 540
CX, CY, R = W // 2, 228, 140
TURN = 2.5                         # seconds per sweep
MIN_S, MAX_S = 3.4, 10.0
BG = (12, 19, 7)                   # BGR
GREEN, AMBER, TEXT, DIM = "#5fe08b", "#ffc04d", "#eafff2", "#9cc9ae"

README = """RadarLink opening screen - your own design

Put one of these files in this folder; it is used the next time RadarLink opens:

  animation.mp4 or animation.gif    your own animation (replaces the radar sweep)
  background.png or background.jpg  your own picture, with the radar sweep on top

Size 1280 x 720 (wide), 3-5 seconds, no sound, under about 10 MB.
Keep the lowest fifth plain and dark: the loading bar, name, version and copyright go there.
For a background only, leave the middle clear for the radar circle.
Remove the file to get the radar sweep back.
"""


def assets_dir():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets")


def make_folder(home):
    """The folder for the user's own design, with a short explanation in it."""
    try:
        d = os.path.join(home, "splash")
        p = os.path.join(d, "README.txt")
        if not os.path.exists(p):
            os.makedirs(d, exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(README)
    except OSError:
        pass


def fit(img):
    """Fill the W x H screen (edges are cut when the shape differs)."""
    h, w = img.shape[:2]
    k = max(W / w, H / h)
    img = cv2.resize(img, (max(W, round(w * k)), max(H, round(h * k))),
                     interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
    y, x = (img.shape[0] - H) // 2, (img.shape[1] - W) // 2
    return img[y:y + H, x:x + W].copy()


def read_image(path):
    try:                                                         # imdecode: any folder name works
        img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
        return fit(img) if img is not None else None
    except (OSError, ValueError, cv2.error):
        return None


class Movie:
    """The user's animation: frames by time, repeating."""

    def __init__(self, path):
        self.cap = cv2.VideoCapture(path)
        ok, f = self.cap.read() if self.cap.isOpened() else (False, None)
        if not ok or f is None:
            self.cap.release()
            raise ValueError("not a readable animation")
        fps = self.cap.get(cv2.CAP_PROP_FPS)
        self.fps = fps if 1 <= fps <= 120 else 25.0
        self.n, self.loop_t, self.img = 0, 0.0, fit(f)

    def frame(self, t):
        want = int((t - self.loop_t) * self.fps)
        got = None
        for _ in range(min(want - self.n, 30)):
            ok, f = self.cap.read()
            if not ok or f is None:                              # end: start again
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                self.n, self.loop_t = 0, t
                break
            self.n += 1
            got = f
        if got is not None:
            self.img = fit(got)
        return self.img

    def close(self):
        self.cap.release()


class Sweep:
    """The built-in radar scope."""

    def __init__(self, background=None):
        self.back = np.full((H, W, 3), BG, np.uint8) if background is None else background
        if background is not None:                               # quiet area for the bar and the names
            self.back[H * 4 // 5:] = (self.back[H * 4 // 5:] * 0.35).astype(np.uint8)
        scope = self.back.copy()
        cv2.circle(scope, (CX, CY), R, (6, 10, 3), -1, cv2.LINE_AA)
        self.back = cv2.addWeighted(scope, 1.0 if background is None else 0.75, self.back,
                                    0.0 if background is None else 0.25, 0)
        for k in range(1, 5):
            cv2.circle(self.back, (CX, CY), R * k // 4, (88, 138, 60) if k == 4 else (45, 74, 27), 1, cv2.LINE_AA)
        for g in range(0, 360, 10):
            a, n = math.radians(g), 7 if g % 30 == 0 else 4
            p = [(round(CX + math.sin(a) * r), round(CY - math.cos(a) * r)) for r in (R, R + n)]
            cv2.line(self.back, *p, (88, 138, 60), 1, cv2.LINE_AA)
        y, x = np.mgrid[-R:R + 1, -R:R + 1]
        self.angle = np.arctan2(x, -y) % (2 * np.pi)             # 0 = up, clockwise
        self.inside = x * x + y * y < (R - 1) ** 2
        self.points = self._points()

    @staticmethod
    def _points():
        """(angle, radius, brightness, turn it first shows): coastline, a few contacts, sea clutter."""
        rnd = random.Random(11)
        p = [(3.5 + i * 0.0135, 0.76 + 0.07 * math.sin(i * 0.21) + 0.035 * rnd.random(), 0.9, 0) for i in range(95)]
        p += [(0.5 + i * 0.017, 0.87 + 0.04 * math.sin(i * 0.4) + 0.02 * rnd.random(), 0.8, 0) for i in range(38)]
        for a, r, n in ((0.9, 0.42, 0), (2.1, 0.63, 0), (5.6, 0.5, 0), (1.5, 0.74, 1), (2.9, 0.33, 1), (0.2, 0.6, 1),
                        (4.3, 0.46, 2), (5.9, 0.8, 2)):
            p += [(a + (k - 2) * 0.014, r + 0.006 * rnd.random(), 1.0, n) for k in range(5)]
        p += [(rnd.random() * 2 * math.pi, 0.05 + 0.17 * rnd.random(), 0.6, 0) for _ in range(45)]
        return [(a, round(CX + math.sin(a) * r * R), round(CY - math.cos(a) * r * R), b, n) for a, r, b, n in p]

    def frame(self, t):
        total = t / TURN * 2 * math.pi
        ang = total % (2 * math.pi)
        img = self.back.copy()
        roi = img[CY - R:CY + R + 1, CX - R:CX + R + 1]
        behind = (ang - self.angle) % (2 * np.pi)                # soft trail behind the sweep line
        trail = np.where(self.inside & (behind < min(total, 1.0)), (1 - behind) ** 2 * 0.28, 0)[..., None]
        roi[:] = (roi * (1 - trail) + np.array((120, 220, 70)) * trail).astype(np.uint8)
        for a, x, y, bright, first in self.points:
            since = total - a - first * 2 * math.pi
            if since < 0:
                continue
            age = (since % (2 * math.pi)) / (2 * math.pi)        # 0 = just swept
            k = max(0.07, (1 - age) ** 1.8) * bright
            col = np.array((235, 255, 225) if age < 0.04 else (140, 235, 95))
            img[y, x] = (img[y, x] * (1 - k) + col * k).astype(np.uint8)
            for dy, dx in ((0, 1), (1, 0)):                      # thin, but more than a single screen dot
                q = k if bright >= 1.0 else k * 0.6
                img[y + dy, x + dx] = (img[y + dy, x + dx] * (1 - q) + col * q).astype(np.uint8)
        end = (round(CX + math.sin(ang) * R), round(CY - math.cos(ang) * R))
        cv2.line(img, (CX, CY), end, (174, 240, 141), 1, cv2.LINE_AA)
        return img

    def close(self):
        pass


def load_design(home):
    """The user's own animation or background if there is a readable one, else the radar sweep."""
    for d in (os.path.join(home, "splash"), os.path.join(assets_dir(), "splash")):
        for n in ("animation.mp4", "animation.gif"):
            p = os.path.join(d, n)
            if os.path.isfile(p):
                try:
                    return Movie(p)
                except (ValueError, cv2.error) as e:
                    print(f"[!] Opening screen: {p}: {e}")
        for n in ("background.png", "background.jpg"):
            p = os.path.join(d, n)
            if os.path.isfile(p):
                img = read_image(p)
                if img is not None:
                    return Sweep(img)
                print(f"[!] Opening screen: {p} is not a readable picture")
    return Sweep()


def tk_image(master, img):
    """BGR picture -> Tk image (PPM, no compression step)."""
    h, w = img.shape[:2]
    return tk.PhotoImage(master=master, data=b"P6 %d %d 255\n" % (w, h) + cv2.cvtColor(img, cv2.COLOR_BGR2RGB).tobytes())


def main_display():
    """(left, top, right, bottom) of the main display without the taskbar, as Windows has it now; None elsewhere."""
    if not sys.platform.startswith("win"):
        return None
    try:
        import ctypes
        from ctypes import wintypes
        r = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0) and r.right > r.left and r.bottom > r.top:
            return r.left, r.top, r.right, r.bottom
    except (OSError, AttributeError, ImportError):
        pass
    return None


class Splash(tk.Toplevel):
    """steps() -> (list of (text, done), problem text). Closes when every step is done (or after 10 s),
    or on a click; then on_close is called once."""

    def __init__(self, master, home, steps=None, on_close=None, seconds=MIN_S):
        super().__init__(master)
        self.steps, self.on_close, self.seconds = steps, on_close, seconds
        self.t0 = time.time()
        self.shown, self.ready_at, self.closed = 0.0, None, False
        self.overrideredirect(True)
        self.config(bg="#07130c")
        try:
            self.design = load_design(home)
            self.design.frame(0)
        except Exception as e:                                   # a design file must never stop RadarLink
            print(f"[!] Opening screen: {type(e).__name__}: {e}")
            self.design = Sweep()
        c = self.c = tk.Canvas(self, width=W, height=H, highlightthickness=1, highlightbackground="#1f5a35", bg="#07130c")
        c.pack()
        self.img = None
        self.im = c.create_image(1, 1, anchor="nw")
        if isinstance(self.design, Sweep):
            c.create_text(W // 2, 26, text=about.APP_NAME, font=("Segoe UI", 20, "bold"), fill="#8df0ae")
            c.create_text(W // 2, 52, text=about.TAGLINE, font=("Segoe UI", 10), fill=DIM)
            for t, dx, dy in (("000", 0, -17), ("090", 22, 0), ("180", 0, 17), ("270", -22, 0)):
                s = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
                c.create_text(CX + s[0] * R + dx, CY + s[1] * R + dy, text=t, font=("Segoe UI", 8), fill=DIM)
        self.x0, self.x1, y = W // 2 - 230, W // 2 + 230, 436
        self.t_step = c.create_text(self.x0, y - 12, anchor="w", font=("Segoe UI", 10), fill=TEXT)
        self.t_pct = c.create_text(self.x1, y - 12, anchor="e", font=("Segoe UI", 10), fill=TEXT)
        c.create_rectangle(self.x0, y, self.x1, y + 3, fill="#173a25", width=0)
        self.bar = c.create_rectangle(self.x0, y, self.x0, y + 3, fill=GREEN, width=0)
        self.photo = tk_image(self, self._photo())
        pic = c.create_image(0, 490, image=self.photo)                       # photo and texts: centred as one group
        texts = [c.create_text(0, 481, anchor="w", text=about.DESIGNED_BY, font=("Segoe UI", 11, "bold"), fill=TEXT),
                 c.create_text(0, 502, anchor="w", text=f"Version {about.VERSION}  ·  {about.COPYRIGHT}",
                               font=("Segoe UI", 8), fill=DIM)]
        ph, gap, tw = self.photo.width(), 12, max(c.bbox(i)[2] - c.bbox(i)[0] for i in texts)
        left = (W - ph - gap - tw) // 2
        c.move(pic, left + ph // 2, 0)
        for i in texts:
            c.move(i, left + ph + gap, 0)
        self.drawn, self.at = 0.0, None
        self.centre()
        self.attributes("-topmost", True)
        c.bind("<Button-1>", lambda _: self.close())
        self.bind("<Escape>", lambda _: self.close())
        self.tick()

    @staticmethod
    def _photo():
        """Designer photo in a small circle."""
        n = 48
        p = cv2.imdecode(np.frombuffer(about.photo_png(), np.uint8), cv2.IMREAD_COLOR)
        p = cv2.resize(p, (n, n), interpolation=cv2.INTER_AREA)
        mask = np.zeros((n * 4, n * 4), np.uint8)
        cv2.circle(mask, (n * 2, n * 2), n * 2 - 4, 255, -1)
        m = cv2.resize(mask, (n, n), interpolation=cv2.INTER_AREA)[..., None] / 255
        out = (p * m + np.array(BG) * (1 - m)).astype(np.uint8)
        cv2.circle(out, (n // 2, n // 2), n // 2 - 1, (88, 138, 60), 1, cv2.LINE_AA)
        return out

    def centre(self):
        """In the middle of the main display. Looked at again while it shows: when RadarLink starts with Windows, the
        display may get its final size (or scaling) a moment later."""
        area = main_display() or (0, 0, self.winfo_screenwidth(), self.winfo_screenheight())
        if area != self.at:
            self.at = area
            x0, y0, x1, y1 = area
            self.geometry(f"{W + 2}x{H + 2}+{x0 + (x1 - x0 - W) // 2}+{y0 + (y1 - y0 - H) // 2}")

    def tick(self):
        if not self.closed:
            self.centre()
        if self.draw():
            took = time.time() - self.drawn                       # slow PC: always leave time for the rest
            self.after(max(33, int(took * 1500)), self.tick)

    def pump(self):
        """Show the next picture while RadarLink is busy starting. (Not update(): on a slow PC that would
        not return before the animation ends.)"""
        if not self.closed and time.time() - self.drawn > 0.04:
            self.draw()
        self.update_idletasks() if not self.closed else None

    def draw(self):
        """One picture; False when the opening screen is closed."""
        if self.closed:
            return False
        self.drawn = time.time()
        t = time.time() - self.t0
        try:
            self.img = tk_image(self, self.design.frame(t))
        except Exception as e:
            print(f"[!] Opening screen: {type(e).__name__}: {e}")
            self.design = Sweep()
        else:
            self.c.itemconfigure(self.im, image=self.img)
        steps, problem = self.steps() if self.steps else ([], "")
        waiting = [s for s, ok in steps if not ok]
        done = (len(steps) - len(waiting)) / len(steps) if steps else 1.0
        ready = not waiting or bool(problem)
        if ready and self.ready_at is None:
            self.ready_at = t
        goal = min(done, t / max(0.1, self.seconds - 0.5))        # the bar never runs ahead of the real steps
        self.shown += (goal - self.shown) * 0.25
        if goal >= 1 and self.shown > 0.985:
            self.shown = 1.0
        shown_all = self.shown >= 1.0
        text = problem or ("Ready" if shown_all else waiting[0] if waiting else
                           steps[min(len(steps) - 1, int(self.shown * len(steps)))][0] if steps else "Loading")
        col = AMBER if problem else GREEN
        self.c.itemconfigure(self.t_step, text=text, fill=AMBER if problem else TEXT)
        self.c.itemconfigure(self.t_pct, text="" if problem else f"{self.shown * 100:.0f}%")
        self.c.itemconfigure(self.bar, fill=col)
        self.c.coords(self.bar, self.x0, 436, self.x0 + (self.x1 - self.x0) * self.shown, 439)
        hold = 2.0 if problem else 0.0
        if t > MAX_S or (ready and t > self.seconds and t > self.ready_at + hold):
            self.close()
            return False
        return True

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            self.design.close()
        finally:
            self.destroy()
            if self.on_close:
                self.on_close()


# ---------------------------------------------------------------- program icon
def set_icon(win, name="icon.png", app_id=None):
    """Window and taskbar icon from assets/<name>. app_id: own taskbar button when run from Python."""
    if app_id and sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        except (OSError, AttributeError):
            pass
    try:
        img = cv2.imdecode(np.fromfile(os.path.join(assets_dir(), name), np.uint8), cv2.IMREAD_UNCHANGED)
        icons = []
        for n in (256, 64, 48, 40, 32, 24, 20, 16):
            ok, png = cv2.imencode(".png", cv2.resize(img, (n, n), interpolation=cv2.INTER_AREA))
            icons.append(tk.PhotoImage(master=win, data=base64.b64encode(png.tobytes())))
        win.iconphoto(True, *icons)
        win._rl_icons = icons                                    # keep them alive
    except (OSError, ValueError, AttributeError, cv2.error, tk.TclError) as e:
        print(f"[!] Icon not set: {e}")
