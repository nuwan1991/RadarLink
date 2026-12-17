#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Manual tracks: an operator marks an echo on the picture, RadarLink follows it.

Every update (about once a second) each track looks for its echo near where it should be:
  * found, alone, at a believable speed  -> position, course, speed, CPA/TCPA updated
  * nothing there for a few scans         -> LOST     alarm
  * two or more echoes close together     -> CONFUSED alarm (position held)
  * echo further away than its speed allows -> JUMPING alarm (position held)
Alarms sound until the operator re-clicks the echo (move), confirms, drops the track or silences it.
Positions are in pixels of the picture as sent (capture area applied).
"""
import json, math, os, threading, time

import cv2
import numpy as np

STATES = ("tracking", "lost", "confused", "jumping")
ALARM_TEXT = {"lost": "Track lost - no echo where expected",
              "confused": "Track confused - echoes close together",
              "jumping": "Track jumped - echo moved further than its speed allows"}
MAX_TRACKS = 50
HISTORY_S = 90           # seconds of positions used for course and speed
LOST_MISSES = 3          # updates without an echo ...
LOST_SECONDS = 6         # ... and at least this long -> lost
UPDATE_S = 1.0


def _clean_text(v, n):
    return " ".join(str(v or "").split())[:n]


# ---------------------------------------------------------------- picture geometry
def nm_per_px(geom):
    return geom["range_nm"] / geom["r"] if geom and geom.get("r") and geom.get("range_nm") else None


def _ref(own, orientation):
    if orientation == "H":
        return own.get("hdg")
    if orientation == "C":
        return own.get("crs") if own.get("crs") is not None else own.get("cog")
    return 0.0


def px_to_polar(x, y, geom, own):
    """Picture point -> (true bearing deg, distance NM) from the radar, or (None, None)."""
    k = nm_per_px(geom)
    ref = _ref(own, geom.get("orientation", "N"))
    if not k or ref is None:
        return None, None
    dx, dy = x - geom["cx"], y - geom["cy"]
    screen = math.degrees(math.atan2(dx, -dy))
    return (screen - geom.get("north_corr", 0) + ref) % 360, math.hypot(dx, dy) * k


def screen_to_true(angle, geom, own):
    ref = _ref(own, geom.get("orientation", "N"))
    return None if ref is None else (angle - geom.get("north_corr", 0) + ref) % 360


def true_to_screen(angle, geom, own):
    ref = _ref(own, geom.get("orientation", "N"))
    return None if ref is None else angle + geom.get("north_corr", 0) - ref


def offset_latlon(lat, lon, brg, dist_nm):
    """Flat-earth offset (fine within radar range)."""
    if lat is None or lon is None or (lat == 0 and lon == 0):
        return None, None
    a = math.radians(brg)
    dlat = dist_nm * math.cos(a) / 60.0
    dlon = dist_nm * math.sin(a) / (60.0 * max(0.01, math.cos(math.radians(lat))))
    return round(lat + dlat, 6), round(lon + dlon, 6)


# ---------------------------------------------------------------- echoes
def echo_mask(img, min_sat, min_val):
    """Echo pixels: coloured and bright enough (leaves out the dark background, grey range rings
    and white text). With min_sat 0, brightness alone is used."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    m = hsv[..., 2] >= min_val
    if min_sat > 0:
        m &= hsv[..., 1] >= min_sat
    return m.astype(np.uint8)


def find_echoes(frame, x, y, radius, min_sat, min_val):
    """Echo blobs within radius of (x, y): list of (cx, cy, area, distance)."""
    h, w = frame.shape[:2]
    R = int(radius) + 2
    x0, y0, x1, y1 = max(0, int(x) - R), max(0, int(y) - R), min(w, int(x) + R + 1), min(h, int(y) + R + 1)
    if x1 <= x0 or y1 <= y0:
        return []
    m = echo_mask(frame[y0:y1, x0:x1], min_sat, min_val)
    n, _, st, cen = cv2.connectedComponentsWithStats(m, connectivity=8)
    out = []
    for i in range(1, n):
        cx, cy = cen[i][0] + x0, cen[i][1] + y0
        d = math.hypot(cx - x, cy - y)
        if d <= radius:
            out.append((cx, cy, int(st[i][cv2.CC_STAT_AREA]), d))
    out.sort(key=lambda e: e[3])
    return out


# ---------------------------------------------------------------- tracker
class Tracker(threading.Thread):
    def __init__(self, grabber, args, path=None):
        super().__init__(daemon=True)
        self.g, self.a, self.path = grabber, args, path
        self.lock = threading.Lock()
        self.tracks = {}             # id -> dict
        self.alarms = []             # dicts: id, track, kind, text, t, active, acked
        self.next_no = 1
        self.version = 0
        self.size = None             # picture size the positions belong to
        self.stop_event = threading.Event()
        self.log = []                # recent operator actions
        self.load()

    # ---- persistence (positions are re-checked after a restart)
    def load(self):
        if not self.path:
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return
        self.next_no = int(d.get("next_no", 1))
        self.size = tuple(d["size"]) if d.get("size") else None
        for t in d.get("tracks", []):
            t.update(history=[], misses=0, vx=0.0, vy=0.0, state="tracking", seen=time.time())
            self.tracks[t["id"]] = t

    def save(self):
        if not self.path:
            return
        keep = ("id", "name", "note", "x", "y", "area", "created", "by", "operator")
        d = {"next_no": self.next_no, "size": list(self.size) if self.size else None,
             "tracks": [{k: t.get(k) for k in keep} for t in self.tracks.values()]}
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def stop(self):
        self.stop_event.set()

    # ---- operator actions (callers check the operator's rights)
    def _changed(self):
        self.version += 1
        self.save()

    def _note(self, who, text):
        self.log.append((time.time(), who or "-", text))
        del self.log[:-200]

    def add(self, x, y, name="", note="", who="", operator=None):
        frame = self.g.clean_frame
        if frame is None:
            raise ValueError("No picture yet")
        h, w = frame.shape[:2]
        if not (0 <= x < w and 0 <= y < h):
            raise ValueError("That point is outside the picture")
        with self.lock:
            if len(self.tracks) >= MAX_TRACKS:
                raise ValueError(f"At most {MAX_TRACKS} tracks")
            e = self._snap(frame, x, y)
            tid = f"T{self.next_no}"
            self.next_no += 1
            now = time.time()
            self.tracks[tid] = {
                "id": tid, "name": _clean_text(name, 24) or tid, "note": _clean_text(note, 120),
                "x": e[0], "y": e[1], "area": e[2], "created": now, "by": who or "",
                "operator": operator,              # on duty at the radar PC when added there
                "state": "tracking", "seen": now, "misses": 0, "history": [(now, e[0], e[1])],
                "vx": 0.0, "vy": 0.0}
            self.size = (w, h)
            self._note(who, f"added {tid} {name}".strip())
            self._changed()
            return tid

    def _snap(self, frame, x, y):
        """Centre on the echo at the clicked point (if any) -> (x, y, area)."""
        a = self.a
        for sat in (a.trk_min_sat, 0):
            es = find_echoes(frame, x, y, 12, sat, a.trk_min_val)
            if es:
                cx, cy, area, _ = es[0]
                return float(cx), float(cy), max(1, area)
        return float(x), float(y), 6

    def move(self, tid, x, y, who=""):
        frame = self.g.clean_frame
        with self.lock:
            t = self._get(tid)
            ex, ey, area = self._snap(frame, x, y) if frame is not None else (x, y, t["area"])
            now = time.time()
            t.update(x=ex, y=ey, area=area, state="tracking", seen=now, misses=0,
                     history=[(now, ex, ey)], vx=0.0, vy=0.0)
            self._resolve(tid)
            self._note(who, f"moved {tid}")
            self._changed()

    def edit(self, tid, name=None, note=None, who=""):
        with self.lock:
            t = self._get(tid)
            if name is not None:
                t["name"] = _clean_text(name, 24) or tid
            if note is not None:
                t["note"] = _clean_text(note, 120)
            self._note(who, f"renamed {tid} {t['name']}")
            self._changed()

    def confirm(self, tid, who=""):
        """Operator says the track is right: alarm cleared, the nearest echo is accepted."""
        frame = self.g.clean_frame
        with self.lock:
            t = self._get(tid)
            if frame is not None:
                es = find_echoes(frame, t["x"], t["y"], self._radius(t, 3.0), self.a.trk_min_sat, self.a.trk_min_val)
                if es:
                    now = time.time()
                    t.update(x=float(es[0][0]), y=float(es[0][1]), seen=now, misses=0)
                    t["history"].append((now, t["x"], t["y"]))
            t["state"] = "tracking"
            self._resolve(tid)
            self._note(who, f"confirmed {tid}")
            self._changed()

    def drop(self, tid, who=""):
        with self.lock:
            self._get(tid)
            del self.tracks[tid]
            self._resolve(tid)
            self._note(who, f"dropped {tid}")
            self._changed()

    def silence(self, who=""):
        with self.lock:
            for al in self.alarms:
                al["acked"] = True
            self.alarms = [al for al in self.alarms if al["active"]]
            self._note(who, "silenced alarms")
            self.version += 1

    def _get(self, tid):
        t = self.tracks.get(tid)
        if not t:
            raise ValueError(f"No track {tid}")
        return t

    def _resolve(self, tid):
        self.alarms = [al for al in self.alarms if al["track"] != tid]

    # ---- following the echoes
    def _radius(self, t, k=1.0):
        """Furthest the echo can be (pixels), at the top speed, since it was last seen."""
        geom = self.g.geometry() if self.g.out_size[0] else None
        npp = nm_per_px(geom) or 0.01
        dt = max(1.0, time.time() - t["seen"])
        return k * max(20.0, self.a.trk_max_kn / 3600.0 * dt / npp + 10)

    @staticmethod
    def _expected(t, dt):
        """How far (pixels) from the predicted position the echo may normally be."""
        return max(10.0, 1.5 * math.sqrt(t["area"]) + 6, math.hypot(t["vx"], t["vy"]) * dt * 0.5 + 10)

    def run(self):
        last_id = -1
        while not self.stop_event.is_set():
            fid, _, _ = self.g.wait_frame(last_id, timeout=2.0)
            if self.stop_event.is_set():
                break
            if fid == last_id or self.g.clean_frame is None:
                continue
            last_id = fid
            try:
                self.update(self.g.clean_frame)
            except (cv2.error, ValueError, KeyError) as e:
                print(f"[!] Tracking error: {e}")
            self.stop_event.wait(UPDATE_S)

    def update(self, frame):
        h, w = frame.shape[:2]
        now = time.time()
        a = self.a
        with self.lock:
            if not self.tracks:
                self.size = (w, h)
                return
            if self.size and self.size != (w, h):           # capture area or scale changed
                for t in self.tracks.values():
                    self._set_state(t, "lost", now)
                self.size = (w, h)
                self.version += 1
                return
            changed = False
            for t in self.tracks.values():
                dt = now - t["seen"]
                px, py = t["x"] + t["vx"] * dt, t["y"] + t["vy"] * dt
                ok_r = self._expected(t, dt)
                es = [e for e in find_echoes(frame, px, py, max(2.5 * ok_r, self._radius(t)), a.trk_min_sat, a.trk_min_val)
                      if t["area"] / 6 <= e[2] <= t["area"] * 6 + 60]
                if not es:
                    t["misses"] += 1
                    if t["misses"] >= LOST_MISSES and now - t["seen"] >= LOST_SECONDS:
                        changed |= self._set_state(t, "lost", now)
                    continue
                best = es[0]
                if best[3] > ok_r:                               # only echoes further than it can have moved
                    t["misses"] += 1
                    if t["state"] != "lost":
                        changed |= self._set_state(t, "jumping", now)
                    continue
                # confused: another echo about as close as the best one (cannot tell which is ours)
                if len(es) > 1 and es[1][3] <= 0.6 * ok_r and es[1][3] - best[3] < max(3.0, 0.3 * math.sqrt(t["area"])):
                    changed |= self._set_state(t, "confused", now)
                    continue
                t["x"], t["y"] = float(best[0]), float(best[1])
                t["area"] = 0.8 * t["area"] + 0.2 * best[2]
                t["seen"], t["misses"] = now, 0
                t["history"].append((now, t["x"], t["y"]))
                t["history"] = [p for p in t["history"] if now - p[0] <= HISTORY_S]
                t["vx"], t["vy"] = _velocity(t["history"])
                changed |= self._set_state(t, "tracking", now)
            if changed:
                self.version += 1

    def _set_state(self, t, state, now):
        if t["state"] == state:
            return False
        t["state"] = state
        for al in self.alarms:
            if al["track"] == t["id"]:
                al["active"] = False
        if state != "tracking":
            self.alarms = [al for al in self.alarms if al["track"] != t["id"]]
            self.alarms.append({"id": f"{t['id']}-{int(now)}", "track": t["id"], "name": t["name"],
                                "kind": state, "text": ALARM_TEXT[state], "t": now,
                                "active": True, "acked": False})
        else:
            self.alarms = [al for al in self.alarms if not (al["track"] == t["id"] and al["acked"])]
        return True

    # ---- reporting
    def snapshot(self, geom=None, own=None, site=None):
        """Tracks with bearing, distance, course, speed, CPA/TCPA and position; plus alarms."""
        geom = geom or (self.g.geometry() if self.g.out_size[0] else None)
        own = own or {}
        npp = nm_per_px(geom)
        now = time.time()
        out = []
        with self.lock:
            tracks = [dict(t) for t in self.tracks.values()]
            alarms = [dict(al, age_s=round(now - al["t"])) for al in self.alarms]
        for t in tracks:
            d = {k: t.get(k) for k in ("id", "name", "note", "state", "by", "operator")}
            d.update(x=round(t["x"], 1), y=round(t["y"], 1), age_s=round(now - t["seen"], 1))
            brg = dist = spd = crs = cpa = tcpa = lat = lon = None
            if geom and npp:
                brg, dist = px_to_polar(t["x"], t["y"], geom, own)
                v = math.hypot(t["vx"], t["vy"])                      # px / s
                if v > 0:
                    spd = v * npp * 3600
                    crs = screen_to_true(math.degrees(math.atan2(t["vx"], -t["vy"])), geom, own)
                if brg is not None:
                    cpa, tcpa = _cpa(brg, dist, crs, spd, own)
                    base = (own.get("lat"), own.get("lon")) if own.get("lat") is not None else (site or (None, None))
                    lat, lon = offset_latlon(base[0], base[1], brg, dist)
            d.update(brg=_r(brg, 1), dist=_r(dist, 3), spd=_r(spd, 1), crs=_r(crs, 1), cpa=_r(cpa, 3),
                     tcpa=_r(tcpa, 1), lat=lat, lon=lon,
                     danger=bool(cpa is not None and tcpa is not None and cpa < self.a.cpa_nm
                                 and 0 < tcpa < self.a.tcpa_min))
            # vector end on the picture (vector_min minutes ahead)
            sec = self.a.vector_min * 60
            d["vx"], d["vy"] = round(t["x"] + t["vx"] * sec, 1), round(t["y"] + t["vy"] * sec, 1)
            out.append(d)
        out.sort(key=lambda d: int(d["id"][1:]))
        return out, alarms


def _r(v, n):
    return None if v is None else round(v, n)


def _velocity(hist):
    """Least-squares velocity (px/s) over the recent positions."""
    if len(hist) < 3 or hist[-1][0] - hist[0][0] < 5:
        return 0.0, 0.0
    t0 = hist[0][0]
    ts = np.array([p[0] - t0 for p in hist]); xs = np.array([p[1] for p in hist]); ys = np.array([p[2] for p in hist])
    tm = ts.mean(); den = ((ts - tm) ** 2).sum()
    if den <= 0:
        return 0.0, 0.0
    return float(((ts - tm) * (xs - xs.mean())).sum() / den), float(((ts - tm) * (ys - ys.mean())).sum() / den)


def _cpa(brg, dist, crs, spd, own):
    """CPA (NM) / TCPA (min) of a track relative to the radar (own ship if it is moving)."""
    if crs is None or not spd:
        return None, None
    a = math.radians(brg)
    px, py = dist * math.sin(a), dist * math.cos(a)                       # NM east / north
    vx, vy = spd * math.sin(math.radians(crs)), spd * math.cos(math.radians(crs))
    osp = own.get("spd") if own.get("spd") is not None else own.get("sog")
    ocr = own.get("crs") if own.get("crs") is not None else own.get("cog")
    if osp and ocr is not None:
        vx -= osp * math.sin(math.radians(ocr)); vy -= osp * math.cos(math.radians(ocr))
    v2 = vx * vx + vy * vy
    if v2 < 1e-9:
        return None, None
    tc = -(px * vx + py * vy) / v2                                         # hours
    cx, cy = px + vx * tc, py + vy * tc
    return math.hypot(cx, cy), tc * 60


# ---------------------------------------------------------------- drawing (window preview, burn-in)
TRACK_COLOURS = {"tracking": (255, 200, 60), "danger": (40, 40, 255), "alarm": (0, 140, 255)}


def draw_tracks(img, tracks):
    s = max(img.shape[1], img.shape[0]) / 800.0
    th = max(1, int(round(1.5 * s)))
    blink = int(time.time() * 2) % 2 == 0
    for t in tracks:
        col = TRACK_COLOURS["alarm" if t["state"] != "tracking" else "danger" if t["danger"] else "tracking"]
        if (t["state"] != "tracking" or t["danger"]) and not blink:
            col = (0, 0, 120)
        x, y, r = int(t["x"]), int(t["y"]), max(6, int(8 * s))
        pts = np.array([(x, y - r), (x + r, y), (x, y + r), (x - r, y)], np.int32)
        cv2.polylines(img, [pts], True, col, th, cv2.LINE_AA)
        if (t["vx"], t["vy"]) != (t["x"], t["y"]):
            cv2.line(img, (x, y), (int(t["vx"]), int(t["vy"])), col, th, cv2.LINE_AA)
        label = t["name"] + ("" if t["state"] == "tracking" else f" ({t['state'].upper()})")
        cv2.putText(img, label, (x + r + 3, y - r), cv2.FONT_HERSHEY_SIMPLEX, 0.45 * s, col, th, cv2.LINE_AA)
    return img
