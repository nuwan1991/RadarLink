#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Live picture for the web page with less data: only the changed parts of the picture are sent.

The picture is cut into 16 x 16 squares. A square is sent again only when it has changed since it was
last sent. A full picture is sent when a viewer starts, after any gap, and whenever the changes sent
since the last full picture add up to more than a full picture (so a new viewer never needs more than
about two full pictures to start).

Link settings: High, Medium, Low and Data only (tracks and labels, no picture). Each one is made once
for all viewers, so ten viewers cost the radar PC no more work than one.

Data used (today and this month) is counted for viewers outside the local network and through the
relay. An optional monthly limit steps the link setting down: Medium from 75 %, Low from 90 %,
Data only from 100 %.

Message format (several in one answer):  [u32 header length][header JSON][u32 picture length][picture]
"""
import json, os, struct, threading, time
from datetime import date

import cv2
import numpy as np

LEVELS = ("high", "medium", "low", "data")
NAMES = {"high": "High", "medium": "Medium", "low": "Low", "data": "Data only"}
TILE = 16
MAX_KEY_S = 60                  # a full picture at least this often (clears any slow drift)
IDLE_S = 30                     # a level nobody asked for in this time is no longer made
KEEP = 400                      # most messages kept per level since its last full picture
STEPS = ((1.0, "data"), (0.9, "low"), (0.75, "medium"))


def level_params(a, level):
    """(pictures per second, JPEG quality, scale) of a link setting."""
    fps, q = max(0.1, float(a.fps)), int(a.quality)
    if level == "high":
        return fps, q, 1.0
    if level == "medium":
        return min(fps, 1.0), min(q, 55), 1.0
    return min(fps, 0.5), min(q, 40), 0.6


def lower(a, b):
    """The lower of two link settings."""
    return a if LEVELS.index(a) >= LEVELS.index(b) else b


def pack(header, pic):
    h = json.dumps(header, separators=(",", ":")).encode()
    return struct.pack(">I", len(h)) + h + struct.pack(">I", len(pic)) + pic


def unpack(data):
    """Messages of one answer -> [(header, picture bytes)] (used by tests and the desktop viewer)."""
    out, i = [], 0
    while i < len(data):
        n = struct.unpack_from(">I", data, i)[0]; i += 4
        h = json.loads(data[i:i + n]); i += n
        m = struct.unpack_from(">I", data, i)[0]; i += 4
        out.append((h, data[i:i + m])); i += m
    return out


def runs(idx):
    """Sorted tile numbers -> [start, count, start, count, ...]."""
    out = []
    for i in idx:
        if out and out[-2] + out[-1] == i:
            out[-1] += 1
        else:
            out += [int(i), 1]
    return out


class Msg:
    __slots__ = ("seq", "key", "blob", "id", "t")

    def __init__(self, gen, level, seq, key, blob, t):
        self.seq, self.key, self.blob, self.t = seq, key, blob, t
        self.id = f"{gen}.{level}.{seq}"


class Level:
    def __init__(self, name):
        self.name = name
        self.msgs = []            # the last full picture and the changes after it
        self.seq = 0
        self.sent = None          # the picture as last sent, square by square (what the viewers have)
        self.shape = None
        self.last_t = 0.0
        self.key_t = 0.0
        self.since_key = 0        # bytes of changes since the last full picture
        self.asked = 0.0


class LiveEncoder:
    """Makes the live messages from the grabber's clean picture, one set per link setting in use."""

    def __init__(self, grabber, a):
        self.g, self.a = grabber, a
        self.gen = format(int(time.time() * 1000) % 0xFFFFFFFF, "x")
        self.levels = {n: Level(n) for n in LEVELS[:3]}
        self.cond = threading.Condition()
        self.stop_event = threading.Event()
        self.thread = None
        self.made = {n: [0, 0] for n in LEVELS[:3]}   # messages and bytes made (for the measurement)

    def start(self):
        self.thread = threading.Thread(target=self.run, daemon=True, name="live")
        self.thread.start()
        return self

    def stop(self):
        self.stop_event.set()
        with self.cond:
            self.cond.notify_all()

    # ---- making messages
    def run(self):
        last = -1
        while not self.stop_event.is_set():
            g = self.g
            with g.cond:
                g.cond.wait_for(lambda: g.frame_id != last or g.stop_event.is_set(), timeout=1.0)
                fid, frame, t = g.frame_id, g.clean_frame, g.last_frame_time
            if g.stop_event.is_set():
                return
            same, last = fid == last, fid
            if same or frame is None:                         # (last is set also without a picture: wait for the next one)
                continue
            now = time.time()
            for lv in self.levels.values():
                if now - lv.asked > IDLE_S:
                    if lv.msgs:
                        with self.cond:
                            lv.msgs, lv.sent = [], None
                    continue
                fps = level_params(self.a, lv.name)[0]
                if now - lv.last_t < 1.0 / fps - 0.02:
                    continue
                lv.last_t = now
                try:
                    self.make(lv, frame, t)
                except (cv2.error, ValueError) as e:
                    print(f"[!] Live picture error: {e}")

    def make(self, lv, frame, t):
        _, q, scale = level_params(self.a, lv.name)
        img = frame
        if scale != 1.0:
            img = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        h, w = img.shape[:2]
        full = {"W": frame.shape[1], "H": frame.shape[0]}             # the viewer draws at this size
        rows, cols = -(-h // TILE), -(-w // TILE)
        pad = np.zeros((rows * TILE, cols * TILE, 3), np.uint8)
        pad[:h, :w] = img[:, :, :3]
        now = time.time()
        key = (lv.sent is None or lv.shape != (w, h) or not lv.msgs or now - lv.key_t > MAX_KEY_S)
        if not key:
            d = cv2.absdiff(pad, lv.sent).max(axis=2)
            hit = (d > (28 if lv.name == "high" else 36)).reshape(rows, TILE, cols, TILE).sum(axis=(1, 3))
            changed = np.flatnonzero(hit.ravel() >= 2)
            if len(changed) > 0.6 * rows * cols:
                key = True
        if key:
            pic = self.encode(img, q, lv.name)
            header = {"l": lv.name, "s": lv.seq + 1, "k": 1, "w": w, "h": h, **full, "T": TILE, "t": round(t, 3), "g": self.gen}
            lv.sent, lv.shape, lv.key_t, lv.since_key = pad.copy(), (w, h), now, 0
        else:
            if not len(changed):
                return                                       # nothing changed: nothing is sent
            per = min(len(changed), max(1, 1024 // TILE))
            mrows = -(-len(changed) // per)
            mos = np.zeros((mrows * TILE, per * TILE, 3), np.uint8)
            src = pad.reshape(rows, TILE, cols, TILE, 3)
            for j, i in enumerate(changed):
                r, c = divmod(int(i), cols)
                mr, mc = divmod(j, per)
                mos[mr * TILE:(mr + 1) * TILE, mc * TILE:(mc + 1) * TILE] = src[r, :, c, :]
                lv.sent[r * TILE:(r + 1) * TILE, c * TILE:(c + 1) * TILE] = src[r, :, c, :]
            pic = self.encode(mos, q, lv.name)
            header = {"l": lv.name, "s": lv.seq + 1, "k": 0, "w": w, "h": h, **full, "T": TILE, "c": per,
                      "r": runs(changed), "t": round(t, 3), "g": self.gen}
        blob = pack(header, pic)
        m = Msg(self.gen, lv.name, lv.seq + 1, bool(key), blob, t)
        self.made[lv.name][0] += 1; self.made[lv.name][1] += len(blob)
        with self.cond:
            lv.seq += 1
            if key:
                lv.msgs = [m]
            else:
                lv.msgs.append(m)
                lv.since_key += len(blob)
                if lv.since_key > len(lv.msgs[0].blob) or len(lv.msgs) > KEEP:
                    lv.key_t = 0                             # next picture is a full one
            self.cond.notify_all()

    def encode(self, img, q, level):
        if level == "high" and self.a.png_on:
            try:
                return self.g.palette(img).png(img)
            except (ValueError, cv2.error):
                pass
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, int(q)])
        if not ok:
            raise ValueError("JPEG encoding failed")
        return buf.tobytes()

    # ---- serving
    def get(self, level, gen, since, wait=10.0):
        """Messages a viewer needs after message `since` of `gen` at `level`: the changes after it, or the
        last full picture and the changes after that. Waits up to `wait` seconds for something new."""
        lv = self.levels[level]
        lv.asked = time.time()

        def ready():
            ms = lv.msgs
            if not ms:
                return []
            if gen == self.gen and ms[0].seq <= since:
                return [m for m in ms if m.seq > since]
            return list(ms)
        end = time.time() + wait
        with self.cond:
            while True:
                got = ready()
                left = end - time.time()
                if got or left <= 0 or self.stop_event.is_set():
                    return got
                self.cond.wait(min(left, 1.0))
                lv.asked = time.time()


# ---------------------------------------------------------------- data used
class DataMeter:
    """Bytes sent to and received from viewers outside the local network or through the relay,
    by day, kept in data_use.json (about two months)."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.days = {}
        self.dirty = False
        self.saved = time.time()
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f).get("days", {})
            self.days = {str(k): int(v) for k, v in d.items() if isinstance(v, (int, float))}
        except (OSError, ValueError, AttributeError):
            pass

    def add(self, n):
        if n <= 0:
            return
        k = date.today().isoformat()
        with self.lock:
            self.days[k] = self.days.get(k, 0) + int(n)
            self.dirty = True
        if time.time() - self.saved > 60:
            self.save()

    def save(self):
        with self.lock:
            if not self.dirty:
                return
            keep = sorted(self.days)[-70:]
            self.days = {k: self.days[k] for k in keep}
            data, self.dirty, self.saved = {"days": dict(self.days)}, False, time.time()
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def today(self):
        with self.lock:
            return self.days.get(date.today().isoformat(), 0)

    def month(self):
        p = date.today().isoformat()[:7]
        with self.lock:
            return sum(v for k, v in self.days.items() if k.startswith(p))


def cap(a, meter):
    """Highest link setting for viewers outside the local network: the admin's setting, stepped down
    as this month's data use nears the limit. Returns (level, reason)."""
    top = a.link_max if a.link_max in LEVELS else "high"
    lim = float(a.data_limit_gb or 0)
    if lim > 0 and meter:
        used = meter.month() / 1e9 / lim
        for frac, lv in STEPS:
            if used >= frac:
                low = lower(top, lv)
                return low, (f"this month's data is at {used * 100:.0f} % of the {lim:g} GB limit" if low != top else "")
    return top, ""


def summary(a, meter):
    lv, why = cap(a, meter)
    return {"cap": lv, "cap_name": NAMES[lv], "why": why, "link_max": a.link_max,
            "limit_gb": float(a.data_limit_gb or 0),
            "today_mb": round(meter.today() / 1e6, 1) if meter else 0,
            "month_mb": round(meter.month() / 1e6, 1) if meter else 0}


class Counted:
    """Wraps a handler's rfile or wfile, adding the bytes that pass to a counter."""

    def __init__(self, f, add):
        self._f, self._add = f, add

    def write(self, b):
        n = self._f.write(b)
        self._add(len(b))
        return n

    def read(self, *a):
        b = self._f.read(*a)
        self._add(len(b))
        return b

    def readline(self, *a):
        b = self._f.readline(*a)
        self._add(len(b))
        return b

    def readinto(self, b):
        n = self._f.readinto(b)
        self._add(n or 0)
        return n

    def __getattr__(self, k):
        return getattr(self._f, k)
