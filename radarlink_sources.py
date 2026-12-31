# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Picture sources: where the radar picture comes from. No windows or buttons here (those are in radarlink_sourceui).

A source has a name, a kind and its own picture settings (area, circle, range, position ...). Kinds:

* card     - a USB capture card (OpenCV), as always
* window   - one window of this PC, for example the VNC window with a remote radar. Other windows on top of it are
             not seen. It must not be minimised.
* display  - a whole display of this PC
* area     - a marked part of the displays

The administrator prepares the sources at the PC; an operator only picks a name. They cannot be made or chosen from the
web, so that nobody can look at the screen of this PC from outside.

The settings in use are the ordinary ones (circle_cx, range_nm ...). remember() writes them back into the source in use,
select() gives those of another source. Without any source RadarLink uses the capture card as before.
"""
import os, sys, time, uuid

import cv2
import numpy as np

import radarlink_overlay as ov
import radarlink_tracks as rtrk

KINDS = {"card": "Capture card", "window": "One window", "display": "Whole display", "area": "Marked area"}
SCREEN = ("window", "display", "area")
MAX_SOURCES = 20
# the settings that belong to a source: a different radar has a different circle, range, position ...
KEYS = {"width": int, "height": int, "mjpg": bool, "area_mode": str, "crop_x": int, "crop_y": int, "crop_w": int, "crop_h": int,
        "circle_cx": int, "circle_cy": int, "circle_r": int, "range_nm": float, "orientation": str, "north_corr": float,
        "site_lat": float, "site_lon": float, "boxes": list, "ignore_areas": list}
BROWSERS = ("chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "brave.exe", "iexplore.exe")
SIZE_LIMIT = 8192


# ================================================================= the list of sources
def new_id():
    return uuid.uuid4().hex[:8]


def find(sources, sid):
    return next((s for s in sources or [] if s["id"] == sid), None) if sid else None


def validate(value):
    """A clean copy of the list; ValueError with plain words when something is wrong."""
    if not isinstance(value, list) or len(value) > MAX_SOURCES:
        raise ValueError(f"At most {MAX_SOURCES} picture sources")
    out, ids, names = [], set(), set()
    for s in value:
        if not isinstance(s, dict) or s.get("kind") not in KINDS:
            raise ValueError("Invalid picture source")
        name = " ".join(str(s.get("name", "")).split())[:40]
        if not name:
            raise ValueError("Give the picture source a name")
        if name.lower() in names:
            raise ValueError(f"There is already a picture source '{name}'")
        names.add(name.lower())
        sid = str(s.get("id") or new_id())[:16]
        if sid in ids:
            sid = new_id()
        ids.add(sid)
        c = {"id": sid, "name": name, "kind": s["kind"], "set": clean_set(s.get("set"))}
        try:
            if c["kind"] == "card":
                c.update(device=min(20, max(0, int(s.get("device", 0)))), device_name=str(s.get("device_name", ""))[:120])
            elif c["kind"] == "window":
                c.update(title=str(s.get("title", ""))[:300], exe=str(s.get("exe", ""))[:120], cls=str(s.get("cls", ""))[:200])
                if not c["title"] and not c["exe"]:
                    raise ValueError(f"Choose a window for '{name}'")
            elif c["kind"] == "display":
                c["display"] = max(0, int(s.get("display", 0)))
            else:
                box = [int(v) for v in s.get("box") or []]
                if len(box) != 4 or box[2] < 64 or box[3] < 64 or max(box[2:]) > SIZE_LIMIT:
                    raise ValueError(f"Mark the area for '{name}' (at least 64 x 64)")
                c["box"] = box
        except TypeError:
            raise ValueError(f"Invalid picture source '{name}'")
        out.append(c)
    return out


def clean_set(d):
    """Only known settings with usable values; what is missing keeps the present value."""
    out = {}
    for k, typ in KEYS.items():
        v = d.get(k) if isinstance(d, dict) else None
        if v is None:
            continue
        try:
            if k == "boxes":
                v = ov.validate_boxes(v)
            elif k == "ignore_areas":
                v = rtrk.validate_areas(v)
            elif k == "area_mode" and v not in ov.AREA_MODES or k == "orientation" and v not in ov.ORIENTATIONS:
                continue
            else:
                v = typ(v)
        except (TypeError, ValueError):
            continue
        out[k] = v
    return out


def settings_of(cfg):
    """The settings of a source, taken from the settings in use."""
    return clean_set({k: cfg[k] for k in KEYS if k in cfg})


def remember(sources, sid, cfg):
    """The list with the settings in use written into the source in use."""
    out = []
    for s in sources or []:
        if s["id"] == sid:
            fixed = ("width", "height", "mjpg") if s["kind"] in SCREEN else ()      # the size it was set up with stays
            s = dict(s, set={**s.get("set", {}), **{k: v for k, v in settings_of(cfg).items() if k not in fixed}})
            if s["kind"] == "card" and "device" in cfg:
                if int(cfg["device"]) != s.get("device"):
                    s["device_name"] = ""
                s["device"] = int(cfg["device"])
        out.append(s)
    return out


def select(source):
    """The settings to use for this source (for radarlink_server.apply_settings)."""
    out = {k: v for k, v in source.get("set", {}).items()}
    if source["kind"] == "card":
        out["device"] = card_index(source)
    return out


def card_index(source):
    """The number of the capture card. Numbers change with the USB socket and the PC, so the name goes first."""
    import radarlink_devices as rdev
    n, name = int(source.get("device", 0)), source.get("device_name")
    if name:
        names = rdev.list_names()
        if names and not (n < len(names) and names[n] == name) and names.count(name) == 1:
            return names.index(name)
    return n


def words(source):
    """Short text of what the source takes the picture from."""
    k = source["kind"]
    if k == "card":
        return source.get("device_name") or f"Capture device {source.get('device', 0)}"
    if k == "window":
        return f"Window: {source.get('title') or source.get('exe')}"
    if k == "display":
        return f"Display {source.get('display', 0) + 1}"
    return "Area {2} x {3} at {0}, {1}".format(*source["box"])


def problem(source):
    """'' when the source can be used on this PC now, else what is missing, in plain words."""
    if source["kind"] == "card":
        import radarlink_devices as rdev
        names, n = rdev.list_names(), card_index(source)
        if source.get("device_name") and names and source["device_name"] not in names:
            return f"The capture device '{source['device_name']}' is not connected."
        return "" if not names or n < len(names) else f"Capture device {n} is not connected."
    cap = ScreenCap(source)
    cap.release()
    return cap.error


# ================================================================= frozen picture
class StillWatch:
    """Finds a picture that no longer changes: the remote radar stopped or the connection hangs, while the last picture
    is still shown. Small noise of a capture card does not count as a change."""
    EVERY_S, STEP, PIXELS = 1.0, 24, 4

    def __init__(self):
        self.ref, self.since, self.t = None, time.time(), 0.0

    def reset(self):
        self.ref, self.since = None, time.time()

    def look(self, frame, now=None):
        now = time.time() if now is None else now
        if 0 <= now - self.t < self.EVERY_S:
            return
        self.t = now
        h, w = frame.shape[:2]
        k = min(1.0, 640 / max(w, h))
        small = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if k < 1:
            small = cv2.resize(small, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        if self.ref is None or self.ref.shape != small.shape or np.count_nonzero(cv2.absdiff(small, self.ref) > self.STEP) >= self.PIXELS:
            self.ref, self.since = small, now

    def seconds(self, now=None):
        """How long the picture has been the same."""
        return max(0.0, (time.time() if now is None else now) - self.since) if self.ref is not None else 0.0


# ================================================================= Windows: windows, displays, pictures of them
WIN = sys.platform.startswith("win")
if WIN:
    import ctypes
    from ctypes import wintypes as wt
    _u, _g, _k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("gdi32"), ctypes.WinDLL("kernel32")
    _ENUMW = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    _ENUMM = ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)

    class _BMI(ctypes.Structure):
        _fields_ = [("size", wt.DWORD), ("w", wt.LONG), ("h", wt.LONG), ("planes", wt.WORD), ("bits", wt.WORD), ("comp", wt.DWORD),
                    ("image", wt.DWORD), ("xp", wt.LONG), ("yp", wt.LONG), ("used", wt.DWORD), ("imp", wt.DWORD), ("pal", wt.DWORD * 3)]

    for lib, name, res, args in (
            (_u, "EnumWindows", wt.BOOL, (_ENUMW, wt.LPARAM)), (_u, "IsWindow", wt.BOOL, (wt.HWND,)),
            (_u, "IsHungAppWindow", wt.BOOL, (wt.HWND,)), (_u, "IsWindowVisible", wt.BOOL, (wt.HWND,)), (_u, "IsIconic", wt.BOOL, (wt.HWND,)),
            (_u, "GetWindowTextW", ctypes.c_int, (wt.HWND, wt.LPWSTR, ctypes.c_int)),
            (_u, "GetClassNameW", ctypes.c_int, (wt.HWND, wt.LPWSTR, ctypes.c_int)),
            (_u, "GetWindowThreadProcessId", wt.DWORD, (wt.HWND, ctypes.POINTER(wt.DWORD))),
            (_u, "GetClientRect", wt.BOOL, (wt.HWND, ctypes.POINTER(wt.RECT))),
            (_u, "ClientToScreen", wt.BOOL, (wt.HWND, ctypes.POINTER(wt.POINT))),
            (_u, "GetAncestor", wt.HWND, (wt.HWND, wt.UINT)), (_u, "WindowFromPoint", wt.HWND, (wt.POINT,)),
            (_u, "PrintWindow", wt.BOOL, (wt.HWND, wt.HDC, wt.UINT)), (_u, "GetDC", wt.HDC, (wt.HWND,)),
            (_u, "ReleaseDC", ctypes.c_int, (wt.HWND, wt.HDC)),
            (_u, "EnumDisplayMonitors", wt.BOOL, (wt.HDC, ctypes.POINTER(wt.RECT), _ENUMM, wt.LPARAM)),
            (_g, "CreateCompatibleDC", wt.HDC, (wt.HDC,)), (_g, "DeleteDC", wt.BOOL, (wt.HDC,)),
            (_g, "CreateDIBSection", wt.HBITMAP, (wt.HDC, ctypes.POINTER(_BMI), wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD)),
            (_g, "SelectObject", wt.HGDIOBJ, (wt.HDC, wt.HGDIOBJ)), (_g, "DeleteObject", wt.BOOL, (wt.HGDIOBJ,)),
            (_g, "GdiFlush", wt.BOOL, ()),
            (_g, "BitBlt", wt.BOOL, (wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HDC, ctypes.c_int, ctypes.c_int, wt.DWORD)),
            (_k, "OpenProcess", wt.HANDLE, (wt.DWORD, wt.BOOL, wt.DWORD)), (_k, "CloseHandle", wt.BOOL, (wt.HANDLE,)),
            (_k, "QueryFullProcessImageNameW", wt.BOOL, (wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)))):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = res, args


class real_pixels:
    """Within this block Windows gives real pixels, not scaled ones (125 %, 150 % displays)."""

    def __enter__(self):
        self.old = None
        try:
            f = _u.SetThreadDpiAwarenessContext
            f.restype, f.argtypes = ctypes.c_void_p, (ctypes.c_void_p,)
            self.old = f(ctypes.c_void_p(-4)) or f(ctypes.c_void_p(-3))
        except (AttributeError, NameError):              # Windows before 10
            pass

    def __exit__(self, *_):
        if self.old:
            _u.SetThreadDpiAwarenessContext(ctypes.c_void_p(self.old))


def _title(h):
    b = ctypes.create_unicode_buffer(512)
    _u.GetWindowTextW(h, b, 512)
    return b.value.strip()


def _exe(pid):
    p = _k.OpenProcess(0x1000, False, pid)               # only the name
    if not p:
        return ""
    try:
        b, n = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
        return os.path.basename(b.value).lower() if _k.QueryFullProcessImageNameW(p, 0, b, ctypes.byref(n)) else ""
    finally:
        _k.CloseHandle(p)


def _client(h):
    """(x, y, w, h) of the inside of a window on the displays."""
    r, p = wt.RECT(), wt.POINT(0, 0)
    if not _u.GetClientRect(h, ctypes.byref(r)) or not _u.ClientToScreen(h, ctypes.byref(p)):
        return 0, 0, 0, 0
    return p.x, p.y, r.right, r.bottom


def list_windows():
    """Windows that can be captured: [{hwnd, title, exe, cls, min}], without those of RadarLink itself."""
    if not WIN:
        return []
    out, own = [], os.getpid()

    def each(h, _):
        pid, c = wt.DWORD(), ctypes.create_unicode_buffer(256)
        _u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        # own windows first of all: asking for their title waits until the RadarLink window has time to answer
        title = _title(h) if pid.value != own and _u.IsWindowVisible(h) else ""
        if title:
            _u.GetClassNameW(h, c, 256)
            small = bool(_u.IsIconic(h))
            if c.value not in ("Progman", "WorkerW", "Shell_TrayWnd") and (small or min(_client(h)[2:]) >= 64):
                exe = _exe(pid.value)
                if exe not in ("textinputhost.exe", "applicationframehost.exe") or c.value == "ApplicationFrameWindow":
                    out.append({"hwnd": int(h), "title": title, "exe": exe, "cls": c.value, "min": small})
        return True
    with real_pixels():
        _u.EnumWindows(_ENUMW(each), 0)
    return sorted(out, key=lambda w: w["title"].lower())


def list_displays():
    """[(x, y, w, h)] of the displays, from left to right."""
    if not WIN:
        return []
    out = []

    def each(_m, _dc, r, _):
        r = r.contents
        out.append((r.left, r.top, r.right - r.left, r.bottom - r.top))
        return True
    with real_pixels():
        _u.EnumDisplayMonitors(None, None, _ENUMM(each), 0)
    return sorted(out)


def pick_window(source, windows):
    """The window meant by a source: the same title, else the only window of that program (a viewer may change its title).
    Browsers only by title: another tab is another content."""
    exe = [w for w in windows if not source.get("exe") or w["exe"] == source["exe"]]
    same = [w for w in exe if w["title"] == source.get("title")]
    if same:
        return next((w for w in same if not w["min"]), same[0])
    if source.get("exe") and source["exe"] not in BROWSERS:
        like = [w for w in exe if w["cls"] == source.get("cls")] or exe
        if len(like) == 1:
            return like[0]
    return None


class _Paper:
    """A picture in memory Windows can draw on."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.dc = _g.CreateCompatibleDC(None)
        b = _BMI(size=ctypes.sizeof(_BMI), w=w, h=-h, planes=1, bits=32)
        p = ctypes.c_void_p()
        self.bmp = _g.CreateDIBSection(self.dc, ctypes.byref(b), 0, ctypes.byref(p), None, 0)
        if not self.dc or not self.bmp:
            self.close()
            raise OSError("no memory for the picture")
        self.old = _g.SelectObject(self.dc, self.bmp)
        self.px = np.ctypeslib.as_array(ctypes.cast(p, ctypes.POINTER(ctypes.c_ubyte)), (h, w, 4))

    def picture(self):
        _g.GdiFlush()
        return cv2.cvtColor(self.px, cv2.COLOR_BGRA2BGR)

    def close(self):
        self.px = None
        if getattr(self, "bmp", None):
            if getattr(self, "old", None):
                _g.SelectObject(self.dc, self.old)
            _g.DeleteObject(self.bmp)
        if self.dc:
            _g.DeleteDC(self.dc)
        self.dc = self.bmp = None


class ScreenCap:
    """Stands in for cv2.VideoCapture, for a window, a display or a marked area of this PC."""

    def __init__(self, source, rate=lambda: 5.0):
        self.s, self.rate = source, rate                 # rate(): pictures per second that are needed
        self.paper, self.hwnd, self.error, self.next = None, None, "", 0.0
        self.by_copy = False                             # the window does not draw itself for us: copied from the display
        want = source.get("set") or {}
        self.want = (want.get("width") or 0, want.get("height") or 0)
        self.size, self.first = (0, 0), None
        self.first = self._grab()
        if self.first is not None:
            self.size = self.first.shape[1::-1]

    # ---- like cv2.VideoCapture
    def isOpened(self):
        return self.first is not None

    def get(self, prop):
        return {cv2.CAP_PROP_FRAME_WIDTH: self.size[0], cv2.CAP_PROP_FRAME_HEIGHT: self.size[1]}.get(prop, 0)

    def set(self, *_):
        return False

    def read(self):
        wait = self.next - time.time()
        if 0 < wait < 5:
            time.sleep(wait)
        self.next = time.time() + 1.0 / min(15.0, max(2.0, self.rate()))
        f = self._grab()
        return f is not None, f

    def release(self):
        if self.paper:
            self.paper.close()
        self.paper = None

    # ---- the picture
    def _grab(self):
        if not WIN:
            self.error = "Screen capture works only on Windows."
            return None
        try:
            with real_pixels():
                f = self._window() if self.s["kind"] == "window" else self._display()
        except OSError as e:
            self.error = f"The screen could not be captured ({e})."
            return None
        return self._fit(f) if f is not None else None

    def _fit(self, f):
        """Always the size the source was set up with: centre and range stay right when the window is scaled."""
        h, w = f.shape[:2]
        W, H = self.want
        if W and H and (w, h) != (W, H):
            if abs(w / h - W / H) > 0.02 * W / H:
                self.error = (f"The {'window' if self.s['kind'] == 'window' else 'display'} has another shape ({w} x {h}) than when it was set up "
                              f"({W} x {H}). Give it the old size, or set the source up again.")
                return None
            f = cv2.resize(f, (W, H), interpolation=cv2.INTER_AREA if w > W else cv2.INTER_LINEAR)
        self.error = ""
        return f

    def _on(self, w, h):
        if not self.paper or (self.paper.w, self.paper.h) != (w, h):
            self.release()
            self.paper = _Paper(w, h)
        return self.paper

    def _copy(self, x, y, w, h):
        p, dc = self._on(w, h), _u.GetDC(None)
        try:
            return p.picture() if _g.BitBlt(p.dc, 0, 0, w, h, dc, x, y, 0x00CC0020) else None
        finally:
            _u.ReleaseDC(None, dc)

    def _display(self):
        screens = list_displays()
        if self.s["kind"] == "display":
            n = self.s.get("display", 0)
            if n >= len(screens):
                self.error = f"Display {n + 1} is not connected."
                return None
            box = screens[n]
        else:
            box = self.s["box"]
            if not any(box[0] < x + w and x < box[0] + box[2] and box[1] < y + h and y < box[1] + box[3] for x, y, w, h in screens):
                self.error = "The marked area is not on a connected display."
                return None
        f = self._copy(*box)
        if f is None:
            self.error = "Windows does not give the picture of the display now (locked or signed out?)."
        return f

    def _window(self):
        name = self.s.get("title") or self.s.get("exe")
        if not self.hwnd or not _u.IsWindow(self.hwnd) or (self.s.get("exe") in BROWSERS and _title(self.hwnd) != self.s.get("title")):
            w = pick_window(self.s, list_windows())
            self.hwnd = w["hwnd"] if w else None
        if not self.hwnd:
            self.error = f"The window '{name}' is not open."
            return None
        if _u.IsIconic(self.hwnd):
            self.error = f"The window '{name}' is minimised. Open it; it may be behind other windows."
            return None
        if _u.IsHungAppWindow(self.hwnd):                 # asking it for a picture would wait without end
            self.error = f"The window '{name}' does not answer."
            return None
        x, y, w, h = _client(self.hwnd)
        if not (64 <= w <= SIZE_LIMIT and 64 <= h <= SIZE_LIMIT):
            self.error = f"The window '{name}' is too small."
            return None
        if not self.by_copy:
            p = self._on(w, h)
            p.px[:] = 0
            if _u.PrintWindow(self.hwnd, p.dc, 3):       # 1 = without title and frame, 2 = also what the graphics card draws
                f = p.picture()
                if f[::7, ::7].any():
                    return f
        # some programs do not draw themselves for others: copy the place on the display, only while nothing covers it
        if self._covered(x, y, w, h):
            self.error = f"The window '{name}' cannot be captured while it is covered. Keep it in front, or use a whole display."
            return None
        f = self._copy(x, y, w, h)
        self.by_copy = f is not None and bool(f[::7, ::7].any())
        return f

    def _covered(self, x, y, w, h):
        for i in range(5):
            for j in range(5):
                at = _u.WindowFromPoint(wt.POINT(x + 4 + (w - 9) * i // 4, y + 4 + (h - 9) * j // 4))
                if not at or _u.GetAncestor(at, 2) != self.hwnd:
                    return True
        return False


def picture(source):
    """One picture of a screen source at its own size, for setting it up: (picture or None, what is wrong)."""
    cap = ScreenCap(dict(source, set={}))
    f, e = cap.first, cap.error
    cap.release()
    return f, e



if __name__ == "__main__":
    for d in list_displays():
        print("display", d)
    for x in list_windows():
        print(x["exe"], "|", x["cls"], "|", x["title"][:40], "| minimised" if x["min"] else "")
