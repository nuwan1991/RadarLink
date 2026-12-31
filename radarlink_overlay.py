#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""
Picture processing done on the radar PC (it reduces bandwidth):
  * capture area: full picture, box, or circle (outside filled black)
  * data boxes: small areas of the full picture, re-sent only when they change
  * geometry of the radar circle in the sent picture (overlay + OceanEye)
  * optional burn-in of the target overlay and data boxes (option B)
"""
import functools, math, threading, time

import cv2
import numpy as np

AREA_MODES = ("full", "box", "circle")
ORIENTATIONS = ("N", "H", "C")          # North-up, Head-up, Course-up
CORNERS = ("auto", "tl", "tr", "bl", "br")
MAX_BOXES = 8

_mask_cache = {}


def _circle_mask(r):
    m = _mask_cache.get(r)
    if m is None:
        m = np.zeros((2 * r, 2 * r), np.uint8)
        cv2.circle(m, (r, r), r, 255, -1, cv2.LINE_AA)
        m = m < 128                       # True = outside the circle
        if len(_mask_cache) > 8:
            _mask_cache.clear()
        _mask_cache[r] = m
    return m


def _crop_padded(frame, x, y, w, h):
    """Crop x,y,w,h; parts outside the frame come out black."""
    fh, fw = frame.shape[:2]
    out = np.zeros((h, w, 3), frame.dtype)
    sx0, sy0, sx1, sy1 = max(x, 0), max(y, 0), min(x + w, fw), min(y + h, fh)
    if sx1 > sx0 and sy1 > sy0:
        out[sy0 - y:sy1 - y, sx0 - x:sx1 - x] = frame[sy0:sy1, sx0:sx1]
    return out


@functools.lru_cache(maxsize=400)
def _letters(text, size, thick):
    """(height above the line, margin, letters, letters with edge); labels stay the same for many pictures."""
    (w, h), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, size, thick)
    e = thick + 2
    m = np.zeros((h + base + 2 * e, w + 2 * e), np.uint8)
    cv2.putText(m, text, (e, h + e), cv2.FONT_HERSHEY_SIMPLEX, size, 255, thick, cv2.LINE_AA)
    return h, e, m, cv2.dilate(m, np.ones((3, 3), np.uint8))


def outlined(img, text, at, size, col, thick=1):
    """Text with a dark edge, in place. The edge is grown from the letters themselves: text drawn again with a thicker
    pen is wider in newer OpenCV versions, so it would not lie behind the letters."""
    h, e, m, edge = _letters(text, round(float(size), 3), thick)
    x0, y0 = int(at[0]) - e, int(at[1]) - h - e
    x1, y1 = max(x0, 0), max(y0, 0)
    part = img[y1:y0 + m.shape[0] if y0 + m.shape[0] > 0 else 0, x1:x0 + m.shape[1] if x0 + m.shape[1] > 0 else 0]
    if not part.size:
        return
    cut = np.s_[y1 - y0:y1 - y0 + part.shape[0], x1 - x0:x1 - x0 + part.shape[1]]
    edge, m = edge[cut].astype(np.uint16)[..., None], m[cut].astype(np.uint16)[..., None]
    part[:] = (part * (255 - edge) // 255 * (255 - m) + np.array(col, np.uint32) * m) // 255


def area_origin(a):
    """Top-left of the sent area in capture pixels and its kind."""
    mode = getattr(a, "area_mode", "full")
    if mode == "circle":
        cx, cy, r = a.circle
        return cx - r, cy - r
    if mode == "box":
        return a.crop_box[0], a.crop_box[1]
    return 0, 0


def apply_area(frame, a):
    """Return the picture to send (before scaling)."""
    mode = getattr(a, "area_mode", "full")
    if mode == "circle":
        cx, cy, r = a.circle
        r = max(int(r), 8)
        out = _crop_padded(frame, cx - r, cy - r, 2 * r, 2 * r)
        out[_circle_mask(r)] = 0
        return out
    if mode == "box":
        x, y, w, h = a.crop_box
        out = frame[max(y, 0):y + h, max(x, 0):x + w]
        return out if out.size else frame
    return frame


def output_geometry(a, out_w, out_h):
    """Radar circle (centre, radius) in pixels of the sent picture, plus calibration."""
    s = a.scale or 1.0
    cx, cy, r = a.circle
    if a.area_mode == "circle":
        ocx = ocy = r
    else:
        x0, y0 = area_origin(a)
        ocx, ocy = cx - x0, cy - y0
    return {"width": out_w, "height": out_h,
            "cx": round(ocx * s, 1), "cy": round(ocy * s, 1), "r": round(r * s, 1),
            "range_nm": a.range_nm, "orientation": a.orientation, "north_corr": a.north_corr,
            "range_source": "manual"}


# ------------------------------------------------------------------ data boxes
class BoxWatcher:
    """Keeps a PNG of each data box and a version number that only increases when
    a box's content really changes (above a noise threshold)."""

    def __init__(self):
        self.cond = threading.Condition()
        self.version = 0
        self.boxes = {}          # id -> {"v", "png", "img", "meta"}
        self._sig = None
        self._last_check = 0.0

    def configure(self, boxes):
        sig = repr(boxes)
        if sig == self._sig:
            return
        with self.cond:
            self._sig = sig
            self.boxes = {}
            self.version += 1        # tells viewers to reload the list
            self.cond.notify_all()

    def update(self, frame, boxes, threshold, interval=0.5):
        now = time.time()
        if not boxes or now - self._last_check < interval:
            return
        self._last_check = now
        self.configure(boxes)
        changed = False
        for b in boxes:
            x, y, w, h = b["x"], b["y"], b["w"], b["h"]
            if w < 4 or h < 4:
                continue
            img = _crop_padded(frame, x, y, w, h)
            old = self.boxes.get(b["id"])
            if old is not None and old["img"].shape == img.shape:
                diff = cv2.absdiff(old["img"], img)
                # mean difference ignores capture noise; the max check catches small text changes
                if float(diff.mean()) < threshold and (diff.max(axis=2) > 60).mean() < 0.002:
                    continue
            ok, png = cv2.imencode(".png", img, [cv2.IMWRITE_PNG_COMPRESSION, 6])
            if not ok:
                continue
            with self.cond:
                self.version += 1
                self.boxes[b["id"]] = {"v": self.version, "png": png.tobytes(), "img": img, "meta": b}
                changed = True
        if changed:
            with self.cond:
                self.cond.notify_all()

    def changes(self, since, wait=0.0):
        with self.cond:
            if wait and self.version <= since:
                self.cond.wait(timeout=wait)
            items = [{"id": k, "v": d["v"], "w": d["img"].shape[1], "h": d["img"].shape[0],
                      "label": d["meta"].get("label", ""), "corner": d["meta"].get("corner", "auto"),
                      "zoom": d["meta"].get("zoom", 1.0)}
                     for k, d in self.boxes.items() if d["v"] > since]
            return self.version, items, sorted(self.boxes)

    def png(self, box_id):
        with self.cond:
            d = self.boxes.get(box_id)
            return d["png"] if d else None

    def images(self):
        with self.cond:
            return [(d["meta"], d["img"]) for d in self.boxes.values()]


def validate_boxes(value):
    if not isinstance(value, list) or len(value) > MAX_BOXES:
        raise ValueError(f"boxes must be a list of at most {MAX_BOXES}")
    out = []
    for i, b in enumerate(value):
        if not isinstance(b, dict):
            raise ValueError("each box must be an object")
        try:
            box = {"id": str(b.get("id") or f"b{i + 1}")[:16],
                   "label": str(b.get("label", ""))[:40],
                   "x": int(b["x"]), "y": int(b["y"]), "w": int(b["w"]), "h": int(b["h"]),
                   "corner": str(b.get("corner", "auto")), "zoom": float(b.get("zoom", 1.0))}
        except (KeyError, TypeError, ValueError):
            raise ValueError("each box needs numeric x, y, w, h")
        if box["corner"] not in CORNERS:
            raise ValueError(f"corner must be one of {', '.join(CORNERS)}")
        if not (4 <= box["w"] <= 4096 and 4 <= box["h"] <= 4096 and 0.25 <= box["zoom"] <= 4):
            raise ValueError("box size 4-4096 px, zoom 0.25-4")
        if not box["id"].replace("_", "").replace("-", "").isalnum():
            raise ValueError("box id may only contain letters, digits, - and _")
        out.append(box)
    if len({b["id"] for b in out}) != len(out):
        raise ValueError("box ids must be unique")
    return out


# ------------------------------------------------------------------ overlay
def target_angle(t, own, orientation):
    """Screen angle (degrees clockwise from picture-up) of a target's bearing."""
    brg = t.get("brg")
    if brg is None:
        return None
    hdg = own.get("hdg")
    crs = own.get("crs") if own.get("crs") is not None else own.get("cog")
    true_brg = brg if t.get("brg_ref", "T") != "R" else (brg + hdg if hdg is not None else None)
    if true_brg is None:
        return None
    if orientation == "H":
        return None if hdg is None else true_brg - hdg
    if orientation == "C":
        return None if crs is None else true_brg - crs
    return true_brg


def _screen_course(course, own, orientation):
    if course is None:
        return None
    if orientation == "H":
        return None if own.get("hdg") is None else course - own["hdg"]
    if orientation == "C":
        c = own.get("crs") if own.get("crs") is not None else own.get("cog")
        return None if c is None else course - c
    return course


def nm_factor(t):
    """TTM distances/speeds are in the target's units: N = NM, K = km, S = statute miles."""
    return {"K": 1 / 1.852, "S": 0.868976}.get(t.get("units") or "N", 1.0)


def target_style(t, a):
    if t.get("status") == "acquiring" or t.get("age_s", 0) > 30:
        return "stale"
    cpa, tcpa = t.get("cpa"), t.get("tcpa")
    if cpa is not None:
        cpa *= nm_factor(t)
    if cpa is not None and tcpa is not None and cpa < a.cpa_nm and 0 < tcpa < a.tcpa_min:
        return "danger"
    return "normal"


def project(targets, own, geom, a):
    """Targets -> list of dicts with screen x, y, vector end vx, vy and style."""
    out = []
    rng = geom["range_nm"] or 0
    if rng <= 0 or geom["r"] <= 0:
        return out
    k = geom["r"] / rng                                   # pixels per NM
    for t in targets:
        ang = target_angle(t, own, geom["orientation"])
        if ang is None or t.get("dist") is None:
            continue
        f = nm_factor(t)
        dist = t["dist"] * f
        ang = math.radians(ang + geom["north_corr"])
        x = geom["cx"] + dist * k * math.sin(ang)
        y = geom["cy"] - dist * k * math.cos(ang)
        p = {"num": t.get("num"), "name": t.get("name", ""), "x": x, "y": y, "vx": x, "vy": y,
             "style": target_style(t, a)}
        crs = _screen_course(t.get("crs"), own, geom["orientation"])
        if crs is not None and t.get("spd"):
            L = t["spd"] * f * a.vector_min / 60.0 * k
            c = math.radians(crs + geom["north_corr"])
            p["vx"], p["vy"] = x + L * math.sin(c), y - L * math.cos(c)
        out.append(p)
    return out


COLOURS = {"normal": (80, 255, 80), "danger": (40, 40, 255), "stale": (160, 160, 160)}


def draw_overlay(img, targets, own, geom, a, steady=False):
    """Burn the target overlay into a picture (option B)."""
    s = max(img.shape[1], img.shape[0]) / 800.0
    th = max(1, int(round(1.5 * s)))
    blink = steady or int(time.time() * 2) % 2 == 0
    for p in project(targets, own, geom, a):
        col = COLOURS[p["style"]]
        if p["style"] == "danger" and not blink:
            col = (0, 0, 180)
        x, y = int(p["x"]), int(p["y"])
        cv2.circle(img, (x, y), max(5, int(7 * s)), col, th, cv2.LINE_AA)
        if (p["vx"], p["vy"]) != (p["x"], p["y"]):
            cv2.line(img, (x, y), (int(p["vx"]), int(p["vy"])), col, th, cv2.LINE_AA)
        if a.labels:
            label = f"{p['num']} {p['name']}".strip()
            cv2.putText(img, label, (x + int(9 * s), y - int(6 * s)), cv2.FONT_HERSHEY_SIMPLEX,
                        0.45 * s, col, th, cv2.LINE_AA)
    return img


def place_boxes(boxes, out_w, out_h):
    """Corner placement shared by burn-in (Python) and the viewer (same rules in JS):
    auto boxes go round the corners tl, tr, bl, br in order; boxes stack inward."""
    order = ["tl", "tr", "bl", "br"]
    stacks = {c: 0 for c in order}
    placed = []
    auto_i = 0
    for meta, w, h in boxes:
        c = meta.get("corner", "auto")
        if c == "auto":
            c = order[auto_i % 4]; auto_i += 1
        bw, bh = int(w * meta.get("zoom", 1.0)), int(h * meta.get("zoom", 1.0))
        off = stacks[c]
        x = 4 if c in ("tl", "bl") else out_w - bw - 4
        y = 4 + off if c in ("tl", "tr") else out_h - bh - 4 - off
        stacks[c] += bh + 4
        placed.append((meta, x, y, bw, bh))
    return placed


def burn_boxes(img, images):
    oh, ow = img.shape[:2]
    for meta, x, y, bw, bh in place_boxes([(m, i.shape[1], i.shape[0]) for m, i in images], ow, oh):
        src = next(i for m, i in images if m is meta)
        patch = cv2.resize(src, (bw, bh), interpolation=cv2.INTER_AREA if bw < src.shape[1] else cv2.INTER_LINEAR)
        x0, y0 = max(x, 0), max(y, 0)
        x1, y1 = min(x + bw, ow), min(y + bh, oh)
        if x1 > x0 and y1 > y0:
            img[y0:y1, x0:x1] = patch[y0 - y:y1 - y, x0 - x:x1 - x]
            cv2.rectangle(img, (x0, y0), (x1 - 1, y1 - 1), (90, 90, 90), 1)
    return img
