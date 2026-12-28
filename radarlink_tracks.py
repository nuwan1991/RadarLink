#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Manual tracks: an operator marks an echo on the picture, RadarLink follows it.

A track is a real position: NM east and north of the radar. It is placed on the picture from the present
range, so it survives a change of range, capture area or picture size.

Every update (about once a second):
  * all echoes on the picture are found once (ignore areas left out)
  * each track's movement is predicted, and echoes are matched to all tracks together, so two tracks
    never take the same echo
  * no echo, a merged echo or an unclear one -> the track goes on as "estimated"
  * not found again within trk_coast_s       -> LOST, CONFUSED or JUMPING alarm
  * the picture changed as a whole           -> CHECK alarm: tracks are held until the range is known again
Alarms sound until the operator re-clicks the echo (move), confirms, drops the track or silences it.

state   : tracking, or an alarm state (lost, confused, jumping, check)
quality : good, weak, estimated, lost
"""
import json, math, os, threading, time
from collections import deque

import cv2
import numpy as np

import radarlink_marks as rmk
from radarlink_geo import KN, _ref, _turn, en_to_px, nm_per_px, offset_latlon, px_to_en

STATES = ("tracking", "lost", "confused", "jumping", "check", "splitting")
ALARM_TEXT = {"lost": "Track lost - no echo where expected",
              "confused": "Track confused - cannot tell which echo is right",
              "jumping": "Track jumped - nearest echo is further than it can have moved",
              "splitting": "Group is splitting up - an echo has left it",
              "check": "Picture changed - check that the range is right"}
GROUP_TEXT = {"lost": "Group lost - none of its echoes found",
              "confused": "Groups too close together to tell apart"}
MAX_TRACKS = 50
MAX_AREAS, MAX_POINTS = 40, 60
UPDATE_S = 1.0
GATE = 3.5               # search radius in standard deviations ...
CAP_S = 30               # ... but never further than top speed for this long
MISSES_EST = 3           # updates without an echo before a track counts as estimated
MERGED_S = 60            # a larger echo is accepted as the new size after this long
MERGED_MAX_S = 300       # ships in one echo for longer than this -> alarm
SETTLE_S = 3.0           # after a range change: time for the picture to be redrawn
TRAIL_STEP_S, TRAIL_MAX_S, TRAIL_POINTS = 10, 3600, 40
RESTORE_S = 600          # after a restart, positions older than this are not followed on
SAVE_S = 10


_clean_text = rmk.clean_text


def validate_areas(value):
    """Ignore areas: [{"name", "pts": [[NM east, NM north], ...], "black": True when blacked out in the picture}]."""
    if not isinstance(value, list) or len(value) > MAX_AREAS:
        raise ValueError(f"At most {MAX_AREAS} ignore areas")
    out = []
    for i, a in enumerate(value):
        try:
            pts = [[round(float(e), 4), round(float(n), 4)] for e, n in a["pts"]]
            name = _clean_text(a.get("name"), 24) or f"Area {i + 1}"
        except (KeyError, TypeError, ValueError, AttributeError):
            raise ValueError("Each ignore area needs a list of points")
        if not 3 <= len(pts) <= MAX_POINTS or not all(abs(v) <= 200 for p in pts for v in p):
            raise ValueError(f"An ignore area needs 3 to {MAX_POINTS} points")
        out.append({"name": name, "pts": pts, **({"black": True} if a.get("black") is True else {})})
    return out


def black_out(img, areas, geom, own, scale=1.0, dx=0.0, dy=0.0):
    """Blacks out the areas marked so, in place. scale, dx, dy: from points of the sent picture to points of img."""
    for a in areas:
        if a.get("black"):
            pts = np.array([en_to_px(e, n, geom, own) for e, n in a["pts"]]) * scale + (dx, dy)
            cv2.fillPoly(img, [np.clip(np.round(pts), -30000, 30000).astype(np.int32)], (0, 0, 0))
    return img


def black_notes(areas, geom, own):
    """Where the note "Area blacked out" fits inside each blacked out area: [[x, y]] in the sent picture."""
    w, h = int(geom["width"]), int(geom["height"])
    k = 200 / max(w, h)
    out = []
    for a in areas:
        if not a.get("black"):
            continue
        m = np.zeros((int(h * k) + 2, int(w * k) + 2), np.uint8)                # small copy with a border of 0
        pts = np.array([en_to_px(e, n, geom, own) for e, n in a["pts"]]) * k + 1
        cv2.fillPoly(m, [np.clip(pts, -30000, 30000).astype(np.int32)], 1)
        m[0] = m[-1] = 0; m[:, 0] = m[:, -1] = 0
        _, far, _, at = cv2.minMaxLoc(cv2.distanceTransform(m, cv2.DIST_L2, 3))
        if far >= 6:
            out.append([round((at[0] - 1) / k), round((at[1] - 1) / k)])
    return out


# ---------------------------------------------------------------- echoes
def echo_mask(img, min_sat, min_val):
    """Echo pixels: coloured and bright enough (leaves out the dark background, grey range rings
    and white text). With min_sat 0, brightness alone is used."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    m = hsv[..., 2] >= min_val
    if min_sat > 0:
        m &= hsv[..., 1] >= min_sat
    return m.astype(np.uint8)


def without_lines(mask, size):
    """Takes range rings, bearing lines and frames out of the mask: anything longer than `size` pixels keeps only
    its thick parts (so a ship on a range ring stays)."""
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    big = np.maximum(st[:, cv2.CC_STAT_WIDTH], st[:, cv2.CC_STAT_HEIGHT]) > size
    big[0] = False
    if not big.any():
        return mask
    thick = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    return np.where(big[lab], thick, mask).astype(np.uint8)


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


# ---------------------------------------------------------------- matching
def assign(cost, none):
    """Cheapest matching of rows (tracks) to columns (echoes) over all rows together. cost[i][j] may be
    inf; leaving a row unmatched costs `none`. Returns the column of each row, or -1."""
    n = len(cost)
    if not n:
        return []
    m = len(cost[0]) + n                                     # one "no echo" column per track
    big = 1e6
    c = [[min(v, big) for v in row] + [none if k == i else big for k in range(n)] for i, row in enumerate(cost)]
    u, v, p, way = [0.0] * (n + 1), [0.0] * (m + 1), [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):                                # Hungarian method
        p[0], j0 = i, 0
        minv, used = [math.inf] * (m + 1), [False] * (m + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], math.inf, 0
            row, ui = c[i0 - 1], u[i0]
            for j in range(1, m + 1):
                if not used[j]:
                    cur = row[j - 1] - ui - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
    out = [-1] * n
    for j in range(1, m - n + 1):
        if p[j] and c[p[j] - 1][j - 1] < big:
            out[p[j] - 1] = j - 1
    return out


class Scene:
    """Notices when the picture changes as a whole (range changed on the radar). Only echoes that stay for
    more than one turn of the antenna count, so clutter does not matter. A change is when most of the earlier
    echoes are gone AND most of the present ones are new."""
    N, STAY_S, AGE_S, KEEP_S, MIN_ECHOES = 96, 4.0, 8.0, 30.0, 3

    def __init__(self):
        self.reset()

    def reset(self):
        self.past = deque()          # (time, cells)
        self.firm = deque()          # (time, cells that stayed)
        self.low = 0
        self.before = None           # (time, cells) before the change

    def cells(self, mask, geom):
        h, w = mask.shape
        r = geom["r"]
        x0, y0 = max(0, int(geom["cx"] - r)), max(0, int(geom["cy"] - r))
        x1, y1 = min(w, int(geom["cx"] + r)), min(h, int(geom["cy"] + r))
        if x1 - x0 < 16 or y1 - y0 < 16:
            return np.zeros((self.N, self.N), np.uint8)
        small = cv2.resize(mask[y0:y1, x0:x1] * 255, (self.N, self.N), interpolation=cv2.INTER_AREA)
        return (small > 12).astype(np.uint8)

    @staticmethod
    def kept(a, b):
        """Part of the echoes a (0-1) that are also in b, or one or two cells beside."""
        n, lab = cv2.connectedComponents(a, connectivity=8)
        if n < 2:
            return 0.0
        hit = np.bincount(lab[cv2.dilate(b, np.ones((5, 5), np.uint8)) > 0], minlength=n)[1:]
        return float((hit > 0.5 * np.bincount(lab.ravel(), minlength=n)[1:]).mean())

    def enough(self, cells):
        return cv2.connectedComponents(cells, connectivity=8)[0] - 1 >= self.MIN_ECHOES

    def add(self, cells, now):
        """Returns the echoes that stayed, or None while that is not known yet."""
        old = next((p for p in reversed(self.past) if now - p[0] >= self.STAY_S), None)
        self.past.append((now, cells))
        while now - self.past[0][0] > self.KEEP_S:
            self.past.popleft()
        return None if old is None else cells & cv2.dilate(old[1], np.ones((3, 3), np.uint8))

    def update(self, cells, now):
        """True once when a change is noticed; self.before then holds the earlier picture."""
        firm = self.add(cells, now)
        while self.firm and now - self.firm[0][0] > self.KEEP_S:
            self.firm.popleft()
        if firm is None or not self.enough(firm):              # few echoes, or blank while the radar redraws
            self.low = 0
            return False
        old = next((p for p in reversed(self.firm) if now - p[0] >= self.AGE_S), None)
        self.firm.append((now, firm))
        self.low = self.low + 1 if old and self.kept(firm, old[1]) < 0.4 and self.kept(old[1], firm) < 0.4 else 0
        if self.low < 2:
            return False
        self.reset()
        self.before = old
        return True

    def returned(self, cells, now):
        """The picture is back to what it was before the change."""
        firm = self.add(cells, now)
        return bool(self.before and firm is not None and self.enough(firm) and self.kept(self.before[1], firm) > 0.7
                    and self.kept(firm, self.before[1]) > 0.7)


# ---------------------------------------------------------------- tracker
class Tracker(rmk.Marks, threading.Thread):
    def __init__(self, grabber, args, path=None, clock=time.time):
        super().__init__(daemon=True)
        self.g, self.a, self.path, self.clock = grabber, args, path, clock
        self.lock = threading.RLock()
        self.tracks = {}             # id -> dict
        self.alarms = []             # dicts: id, track, kind, text, t, active, acked
        self.next_no = 1
        self.version = 0
        self.stop_event = threading.Event()
        self.log = []                # recent operator actions
        self.scene = Scene()
        self.held = 0.0              # since when tracks are held because the picture changed (0 = not)
        self.settle = 0.0            # no matching until then (picture being redrawn after a range change)
        self.pending = None          # (old, new, earlier picture): range entered by hand, still to be judged
        self.fixed = None            # (time, factor): last range correction, taken back if the picture follows
        self._geom = None            # what the positions were worked out with
        self._areas = (None, None)   # ignore areas drawn on a mask
        self._turning = (0.0, None, 0.0)   # (degrees per second, last heading angle, time)
        self._saved = 0.0
        self._echoes = None                # (east, north) of all echoes on the last picture
        self.init_marks(path)
        self.load()

    # ---- persistence: position and movement survive a restart, shown as estimated until the echo is seen
    def load(self):
        if not self.path:
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            self.next_no = int(d.get("next_no", 1))
            now = self.clock()
            for s in d.get("tracks", []):
                t = {k: s.get(k) for k in ("id", "name", "note", "created", "by", "operator", "common", "handovers")}
                if isinstance(s.get("ai"), dict):
                    t["ai"] = {"name": _clean_text(s["ai"].get("name"), 40), "version": _clean_text(s["ai"].get("version"), 20),
                               "sure": int(s["ai"].get("sure") or 0)}
                for k, allowed in (("type", rmk.TYPES), ("identity", rmk.IDENTITIES)):
                    t[k] = s[k] if s.get(k) in allowed else "unknown"
                int(t["id"][1:])
                t["area"] = float(s.get("area") or 0) or None
                if s.get("e") is not None and s.get("seen"):
                    t["e"], t["n"], t["ve"], t["vn"] = (float(s.get(k) or 0) for k in ("e", "n", "ve", "vn"))
                    t["seen"] = min(now, float(s["seen"]))
                    t["P"] = [float(s["P"][k]) for k in range(3)]
                    t["fixes"] = int(s.get("fixes") or 0)
                    t["t"] = min(now, float(s.get("t") or t["seen"]))
                    t["trail"] = [[float(v) for v in p[:3]] for p in s.get("trail") or [] if now - p[0] < TRAIL_MAX_S]
                    self._runtime(t)
                    t["misses"] = MISSES_EST
                    t["frozen"] = now - t["seen"] > RESTORE_S
                    if not t["frozen"]:
                        t["grace"] = True                      # time to find it starts with the first picture
                else:                                         # file of version 2.1 and older: picture points
                    t["xy"] = (float(s["x"]), float(s["y"]))
                    t.update(e=0.0, n=0.0, ve=0.0, vn=0.0, P=[0.0, 0.0, 0.0], seen=now, t=now, fixes=0, trail=[])
                    self._runtime(t)
                self.tracks[t["id"]] = t
            self.load_marks(d, now, RESTORE_S)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as e:
            print(f"[!] Tracks file could not be read completely: {e}")

    @staticmethod
    def _runtime(t):
        t.update(state="tracking", misses=0, hits=deque(maxlen=20), dev=[0.0, 0.0], back=deque(maxlen=30),
                 merged=0.0, frozen=False)

    def save(self):
        if not self.path:
            return
        self.history.flush()
        keep = ("id", "name", "note", "type", "identity", "ai", "created", "by", "operator", "e", "n", "ve", "vn", "P", "t", "seen",
                "fixes", "area", "trail", "common", "handovers")
        rows = []
        geom, own = self._now_geom()
        for t in self.tracks.values():
            r = {k: t.get(k) for k in keep}
            if geom and not t.get("xy"):                       # picture points, for version 2.1 and older
                r["x"], r["y"] = en_to_px(t["e"], t["n"], geom, own)
            if t.get("xy"):                                    # not placed yet (no picture since the start)
                r.update(x=t["xy"][0], y=t["xy"][1], e=None)
            rows.append(r)
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(dict({"next_no": self.next_no, "format": 2, "tracks": rows,
                                "size": list(self.g.out_size) if geom else None}, **self.save_marks()), f)
            os.replace(tmp, self.path)
            self._saved = self.clock()
        except OSError:
            pass

    def stop(self):
        self.stop_event.set()
        with self.lock:
            if self.tracks or self.groups:
                self.save()

    # ---- geometry
    def _frame(self):
        """The sent picture before areas are blacked out: land is what shows that the radar range was changed.
        Echoes inside the areas are left out by _ignored()."""
        full = getattr(self.g, "full_frame", None)
        return self.g.clean_frame if full is None else full

    def _now_geom(self):
        """(geometry, own ship) of the present picture; geometry is None when it cannot be used."""
        geom = self.g.geometry() if self.g.out_size[0] else None
        hub = getattr(self.g, "hub", None)
        own = hub.state.snapshot_targets()[1] if hub else {}
        return (geom if nm_per_px(geom) else None), own

    def _sigma(self, area, npp, dist=0.0):
        """Standard deviation of one position taken from the picture (NM). On a head-up picture that is turning,
        the part drawn before the turn lags behind."""
        return (1.5 + 0.12 * math.sqrt(area or 60)) * npp + dist * math.radians(self._turning[0]) * 1.5

    def _fresh(self, t, e, n, area, now, npp):
        """Start (again) at a position given by the operator."""
        s = self._sigma(area, npp)
        t.update(e=e, n=n, ve=0.0, vn=0.0, P=[s * s, 0.0, (self.a.trk_max_kn * KN / 2) ** 2], area=area, t=now,
                 seen=now, fixes=1)
        t.pop("xy", None)
        self._runtime(t)

    # ---- operator actions (callers check the operator's rights)
    def _changed(self):
        self.version += 1
        self.save()

    def _log(self, who, event, t, detail=""):
        """An operator's change: noted, written to the history and saved."""
        self._note(who, f"{event} {t['id']} {t['name']}".strip())
        self._record(who, event, t, detail)
        self._changed()

    def note(self, who, text):
        with self.lock:
            self._note(who, text)
            self._record(who, text, {"id": "", "name": ""})

    def edit_extra(self, tid, who, event, detail="", missing_ok=False):
        """A line in a track's history for something done outside the tracker (handover)."""
        with self.lock:
            t = self.tracks.get(tid) or self.groups.get(tid)
            if not t:
                if missing_ok:
                    return
                raise ValueError(f"No track {tid}")
            self._log(who, event, t, detail)

    def ai_rejected(self, sid, e, n, who, detail):
        """An operator rejected an AI suggestion: kept in the history (useful for training)."""
        with self.lock:
            self._record(who, "AI suggestion rejected", {"id": sid, "name": "", "e": e, "n": n}, detail)

    def range_ok(self, who=""):
        """The operator says the range is right: held tracks go on."""
        with self.lock:
            if self.held:
                self._release()
                self._log(who, "range confirmed", {"id": "", "name": ""})

    def _note(self, who, text):
        self.log.append((time.time(), who or "-", text))
        del self.log[:-200]

    def _picture(self):
        frame = self._frame()
        if frame is None:
            raise ValueError("No picture yet")
        geom, own = self._now_geom()
        if not geom:
            raise ValueError("Set the radar circle and the range first")
        return frame, geom, own

    def add(self, x, y, name="", note="", who="", operator=None, type="unknown", identity="unknown", ai=None):
        frame, geom, own = self._picture()
        h, w = frame.shape[:2]
        if not (0 <= x < w and 0 <= y < h):
            raise ValueError("That point is outside the picture")
        with self.lock:
            if len(self.tracks) >= MAX_TRACKS:
                raise ValueError(f"At most {MAX_TRACKS} tracks")
            block = self._ignored(frame.shape, geom, own)
            if block is not None and block[int(y), int(x)]:
                raise ValueError("That point is in an ignore area")
            x, y, area = self._snap(frame, x, y)
            for o in self.tracks.values():
                ox, oy = en_to_px(o["e"], o["n"], geom, own)
                if o["state"] == "tracking" and not o.get("xy") and math.hypot(ox - x, oy - y) < 4:
                    raise ValueError(f"{o['name']} ({o['id']}) already follows this echo")
            tid = f"T{self.next_no}"
            now = self.clock()
            t = {"id": tid, "type": rmk.choice(type, rmk.TYPES, "Type"), "identity": rmk.choice(identity, rmk.IDENTITIES, "Identity"), "name": _clean_text(name, 24) or tid, "note": _clean_text(note, 120),
                 "created": now, "by": who or "",
                 "operator": operator}             # on duty at the radar PC when added there
            if ai:                                 # accepted from an AI suggestion: which AI, how sure
                t["ai"] = {"name": _clean_text(ai.get("name"), 40), "version": _clean_text(ai.get("version"), 20), "sure": int(ai.get("sure") or 0)}
            e, n = px_to_en(x, y, geom, own)
            self._fresh(t, e, n, area, now, nm_per_px(geom))
            t["trail"] = [[now, e, n]]
            self.next_no += 1
            self.tracks[tid] = t
            self._log(who, "track added", t, f"type {t['type']}, identity {t['identity']}" + (f", note: {t['note']}" if t["note"] else "")
                      + (f", suggested by AI {t['ai']['name']} {t['ai']['version']} ({t['ai']['sure']} %)" if ai else ""))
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
        frame, geom, own = self._picture()
        with self.lock:
            t = self._get(tid)
            if tid in self.groups:
                raise ValueError("Draw the group again to move it")
            ex, ey, area = self._snap(frame, x, y)
            e, n = px_to_en(ex, ey, geom, own)
            self._fresh(t, e, n, area, self.clock(), nm_per_px(geom))
            t["trail"] = []                            # the old trail may belong to another echo
            self._resolve(tid)
            self._release_if_done()
            self._log(who, "clicked again", t)

    def edit(self, tid, name=None, note=None, who="", type=None, identity=None, count=False, kind=None):
        """Change what the operator knows about a track or group. count: number of targets in a group, None = estimate."""
        with self.lock:
            t = self._get(tid)
            new, said = self._label(t, {"name": name, "note": note, "type": type, "identity": identity})
            if tid in self.groups:
                if count is not False and self._count(count) != t["count"]:
                    new["count"] = self._count(count)
                    said += f"{', ' if said else ''}targets: {new['count'] or 'estimate'}"
                if kind and kind != t["kind"]:
                    self._group_kind(t, kind)
                    said += f"{', ' if said else ''}{kind} group"
            t.update(new)
            for al in self.alarms:
                if al["track"] == tid:
                    al["name"] = t["name"]
            if said:
                self._log(who, "changed", t, said)

    def confirm(self, tid, who=""):
        """Operator says the track is right: alarm cleared, the nearest echo is accepted.
        On a CHECK alarm it means the range is right, so all held tracks go on."""
        frame, geom, own = self._picture()
        with self.lock:
            t = self._get(tid)
            if t["state"] == "check":
                self.range_ok(who)
                return
            if tid in self.groups:
                self._group_confirm(t)
                self._resolve(tid)
                self._log(who, "confirmed", t)
                return
            now, npp = self.clock(), nm_per_px(geom)
            x, y = en_to_px(t["e"], t["n"], geom, own)
            es = find_echoes(frame, x, y, max(20.0, self._cap(npp) / npp), self.a.trk_min_sat, self.a.trk_min_val)
            if es:
                ve, vn = t["ve"], t["vn"]
                self._fresh(t, *px_to_en(es[0][0], es[0][1], geom, own), max(1, es[0][2]), now, npp)
                t.update(ve=ve, vn=vn)
            else:
                t.update(state="tracking", seen=now, misses=MISSES_EST, merged=0.0, frozen=False)
                t["P"] = [self._sigma(t["area"], npp) ** 2, 0.0, t["P"][2]]
            self._resolve(tid)
            self._log(who, "confirmed", t)

    def drop(self, tid, who=""):
        with self.lock:
            t = self._get(tid)
            (self.groups if tid in self.groups else self.tracks).pop(tid)
            self.alarms = [al for al in self.alarms if al["track"] != tid]
            self._release_if_done()
            self._log(who, "group dropped" if "kind" in t else "track dropped", t)

    def other_radar(self, was, now, who=""):
        """Another picture source: its echoes are others, so the tracks and groups end. Places and guard zones keep
        their place on the chart. was, now: (lat, lon) of the two radars."""
        with self.lock:
            n = len(self.tracks) + len(self.groups)
            for t in list(self.groups.values()) + list(self.tracks.values()):
                self._record(who, "ended: picture source changed", t)
            self.tracks.clear(); self.groups.clear()
            self.alarms, self.held, self.pending, self.fixed = [], 0.0, None, None
            self.scene = Scene()
            if any(was) and any(now) and tuple(was) != tuple(now):
                dn = (was[0] - now[0]) * 60
                de = (was[1] - now[1]) * 60 * math.cos(math.radians((was[0] + now[0]) / 2))
                for p in self.places.values():
                    p["e"], p["n"] = p["e"] + de, p["n"] + dn
                for z in self.zones.values():
                    z["pts"] = [[e + de, m + dn] for e, m in z["pts"]]
            self._note(who, f"picture source changed, {n} tracks ended")
            self._changed()

    def silence(self, who=""):
        with self.lock:
            for al in self.alarms:
                al["acked"] = True
            self.alarms = [al for al in self.alarms if al["active"]]
            self._log(who, "alarms silenced", {"id": "", "name": ""})

    def _get(self, tid):
        t = self.tracks.get(tid) or self.groups.get(tid)
        if not t:
            raise ValueError(f"No track {tid}")
        return t

    def _resolve(self, tid):
        self.alarms = [al for al in self.alarms if al["track"] != tid or al["kind"] == "zone"]

    # ---- prediction (position and speed, same uncertainty east and north)
    def _cap(self, npp):
        """Furthest an echo is ever looked for (NM)."""
        return max(20 * npp, self.a.trk_max_kn * KN * CAP_S)

    @staticmethod
    def _predict(t, now, cap):
        dt = now - t["t"]
        if dt <= 0 or t["frozen"]:
            t["t"] = max(now, t["t"])
            return
        dev = math.hypot(*t["dev"])                  # steady drift away from the expected course = a turn
        lost = t["misses"] >= MISSES_EST and not t["merged"]
        acc = (1.0 if dev > 2 else 0.3 if dev > 1.2 or lost else 0.03) * KN      # knots per second it may change
        q = acc * acc * 10
        a, b, c = t["P"]
        t["e"] += t["ve"] * dt
        t["n"] += t["vn"] * dt
        t["P"] = [a + 2 * dt * b + dt * dt * c + q * dt ** 3 / 3, b + dt * c + q * dt * dt / 2, c + q * dt]
        t["t"] = now
        if t["misses"] >= MISSES_EST and GATE * math.sqrt(t["P"][0]) > cap:
            t["frozen"] = True                       # could be anywhere by now: only the operator can go on

    @staticmethod
    def _correct(t, e, n, sigma):
        a, b, c = t["P"]
        S = a + sigma * sigma
        ka, kb = a / S, b / S
        de, dn = e - t["e"], n - t["n"]
        t["dev"] = [0.85 * t["dev"][0] + 0.225 * de / sigma, 0.85 * t["dev"][1] + 0.225 * dn / sigma]
        t["e"] += ka * de
        t["n"] += ka * dn
        t["ve"] += kb * de
        t["vn"] += kb * dn
        t["P"] = [a * (1 - ka), b * (1 - ka), c - kb * b]

    # ---- range changes
    def _geometry_changed(self, geom, own, now):
        """Keep positions right when the range, the calibration or the size of the picture changes."""
        new = {"range": geom["range_nm"], "ori": geom.get("orientation"), "source": geom.get("range_source"),
               "circle": tuple(self.a.circle), "corr": geom.get("north_corr", 0), "r": geom["r"],
               "known": _ref(own, geom.get("orientation", "N")) is not None,
               "res": tuple(self.g.resolution), "turn": _turn(geom, own)}
        old, self._geom = self._geom, new
        if old is None:
            return
        if any(old[k] != new[k] for k in ("circle", "corr", "known")) and old["res"] == new["res"] and old["ori"] == new["ori"]:
            self._recalibrate(old, new)
        if old["r"] != new["r"]:
            for t in self._movers():
                t["area"] = t["area"] and t["area"] * (new["r"] / old["r"]) ** 2
            self.scene.reset()
        if old["range"] != new["range"]:
            self._range_changed(old["range"], new["range"], new["source"], now)
        elif old["ori"] != new["ori"] or old["res"] != new["res"]:
            self._redrawn(now)

    def _recalibrate(self, old, new):
        """Calibration corrected: the picture is the same, so the echoes stay where they are on it."""
        def flat(g):
            return {"cx": g["circle"][0], "cy": g["circle"][1], "r": g["circle"][2], "range_nm": old["range"],
                    "north_corr": math.degrees(g["turn"])}
        o, w = flat(old), flat(new)
        k, turn = o["r"] / w["r"], old["turn"] - new["turn"]
        c, s = math.cos(turn), math.sin(turn)
        for t in self._movers():
            if "kind" in t:
                t["a"], t["b"], t["ang"] = k * t["a"], k * t["b"], (t["ang"] + math.degrees(turn)) % 180
                for m in t["members"]:
                    de, dn = m["de"], m["dn"]
                    m["de"], m["dn"] = k * (de * c + dn * s), k * (dn * c - de * s)
            t["e"], t["n"] = px_to_en(*en_to_px(t["e"], t["n"], o, {}), w, {})
            t["trail"] = [[p[0], *px_to_en(*en_to_px(p[1], p[2], o, {}), w, {})] for p in t["trail"]]
            ve, vn = t["ve"], t["vn"]
            t["ve"], t["vn"] = k * (ve * c + vn * s), k * (vn * c - ve * s)
            t["back"].clear()
        self.scene.reset()

    def _range_changed(self, old, new, source, now):
        held = bool(self.held)
        print(f"[+] Range {old:g} -> {new:g} NM")
        if source == "RSD" or held:
            self.pending = None
        elif self.pending:                                          # entered again before the last one was judged
            self.pending = (self.pending[0], new, self.pending[2])
        else:
            self.pending = (old, new, self.scene.firm[-1] if self.scene.firm else None)
        if held:
            self._release()
        self._redrawn(now, rollback=not held)

    def _redrawn(self, now, rollback=True):
        """The picture is (being) drawn anew: wait, then look for the echoes at their predicted positions."""
        if rollback:
            self._rollback(now - SETTLE_S)
        for t in self._movers():
            t["old_area"], t["area"] = t["area"], None             # echo sizes differ from range to range
        self.settle = now + SETTLE_S
        self.scene.reset()
        self.version += 1

    def _rollback(self, when):
        """Back to the movement known at `when`, in case wrong echoes were taken since."""
        for t in self._movers():
            good = next((b for b in reversed(t["back"]) if b[0] <= when), None)
            if good:
                t["t"], t["e"], t["n"], t["ve"], t["vn"], P, t["fixes"] = good
                t["P"], t["seen"], t["dev"] = list(P), good[0], [0.0, 0.0]
                t["trail"] = [p for p in t["trail"] if p[0] <= when]
            t["back"].clear()

    def _correction(self, cells, now):
        """After a range entered by hand: if the picture did not change, the old range was simply wrong and the
        echoes stay where they are on the picture."""
        (old, new, ref), self.pending = self.pending, None
        if ref and self.scene.kept(ref[1], cells) > 0.7:
            self._stretch(new / old)
            self.fixed = (now, new / old)
            self.scene.firm.append((now, ref[1]))

    def _stretch(self, f):
        for t in self._movers():
            if "kind" in t:
                t["a"], t["b"] = t["a"] * f, t["b"] * f
                for m in t["members"]:
                    m["de"], m["dn"] = m["de"] * f, m["dn"] * f
            for k in ("e", "n", "ve", "vn"):
                t[k] *= f
            t["trail"] = [[p[0], p[1] * f, p[2] * f] for p in t["trail"]]
            t["P"] = [v * f * f for v in t["P"]]
            t["area"] = t.get("old_area") or t["area"]
            t["back"].clear()

    def _picture_changed(self, now):
        self._rollback(self.scene.before[0])
        if self.fixed and now - self.fixed[0] < 60:                # the range was entered before the radar was switched
            f, self.fixed = self.fixed[1], None
            self._stretch(1 / f)
            self._redrawn(now, rollback=False)
            return
        self.held = now
        for t in self._movers():
            if t["state"] in ("tracking", "splitting", "confused") and t.get("kind") != "fixed":
                self._set_state(t, "check", now)
        self.version += 1

    def _release(self):
        """End of holding: look for the echoes at their predicted positions."""
        now = self.clock()
        self.held = 0.0
        for t in self._movers():
            if t["state"] == "check":
                self._resolve(t["id"])
                t.update(state="tracking", seen=now, misses=MISSES_EST)       # the time to find it starts now
        self.scene.reset()
        self.version += 1

    def _release_if_done(self):
        if self.held and not any(t["state"] == "check" for t in self._movers()):
            self.held = 0.0
            self.scene.reset()

    # ---- ignore areas
    def _ignored(self, shape, geom, own):
        areas = self.a.ignore_areas
        if not areas:
            return None
        key = (repr(areas), shape[:2], tuple(round(geom[k], 4) for k in ("cx", "cy", "r", "range_nm")),
               round(_turn(geom, own), 4))
        if self._areas[0] != key:
            m = np.zeros(shape[:2], np.uint8)
            for a in areas:
                pts = np.array([en_to_px(e, n, geom, own) for e, n in a["pts"]])
                cv2.fillPoly(m, [np.clip(pts, -30000, 30000).astype(np.int32)], 1)
            self._areas = (key, m)
        return self._areas[1]

    # ---- following the echoes
    def run(self):
        last_id = -1
        while not self.stop_event.is_set():
            fid, _, _ = self.g.wait_frame(last_id, timeout=2.0)
            if self.stop_event.is_set():
                break
            same, last_id = fid == last_id, fid
            if same or self.g.clean_frame is None:            # (last_id is set also without a picture: wait for the next one)
                continue
            try:
                self.update(self._frame())
            except (cv2.error, ValueError, KeyError, ArithmeticError, IndexError) as e:
                print(f"[!] Tracking error: {e}")
            self.stop_event.wait(UPDATE_S)

    def update(self, frame):
        geom, own = self._now_geom()
        if not geom:
            return
        with self.lock:
            now = self.clock()
            self._geometry_changed(geom, own, now)
            if not self.tracks and not self.groups:
                self._echoes = None
                self.held, self.pending, self.fixed = 0.0, None, None
                self.scene.reset()
                return
            npp = nm_per_px(geom)
            cap = self._cap(npp)
            turn, (rate, last, when) = math.degrees(_turn(geom, own)), self._turning
            if last is not None and now > when:
                rate = 0.7 * rate + 0.3 * min(10.0, abs((turn - last + 180) % 360 - 180) / (now - when))
            self._turning = (rate if rate > 0.02 else 0.0, turn, now)
            for t in self.tracks.values():
                if t.get("xy"):                                    # from an older version's file
                    x, y, area = self._snap(frame, *t.pop("xy"))
                    self._fresh(t, *px_to_en(x, y, geom, own), area, now, npp)
            for t in self._movers():
                if t.pop("grace", None):
                    t["seen"] = now
                if t.get("kind") != "fixed":
                    self._predict(t, now, cap)
            mask = without_lines(echo_mask(frame, self.a.trk_min_sat, self.a.trk_min_val), 0.3 * geom["r"])
            cells = self.scene.cells(mask, geom)
            if now < self.settle:
                return
            if self.pending:
                self._correction(cells, now)
            if self.held:
                if (geom.get("range_source") == "RSD" and now - self.held > 10) or self.scene.returned(cells, now):
                    self._release()
                return
            if self._turning[0] > 0.1:                              # the whole picture turns
                self.scene.reset()
            elif self.scene.update(cells, now):
                self._picture_changed(now)
                return
            block = self._ignored(frame.shape, geom, own)
            if block is not None:
                mask = mask & (block ^ 1)
            changed = self._follow(mask, geom, own, now, npp, cap)
            if self.groups:
                changed |= self._follow_groups(now, npp, cap)
            if self.zones:
                changed |= self._check_zones(now)
            if changed:
                self.version += 1
            if now - self._saved > SAVE_S:
                self.save()

    _assign = staticmethod(assign)

    def _look(self):
        """Find the echoes of the present picture (for a group being marked)."""
        frame, geom, own = self._picture()
        mask = without_lines(echo_mask(frame, self.a.trk_min_sat, self.a.trk_min_val), 0.3 * geom["r"])
        block = self._ignored(frame.shape, geom, own)
        if block is not None:
            mask = mask & (block ^ 1)
        cen = cv2.connectedComponentsWithStats(mask, connectivity=8)[3][1:]
        self._echoes = px_to_en(cen[:, 0], cen[:, 1], geom, own)

    @staticmethod
    def _trail(t, now):
        if not t["trail"] or now - t["trail"][-1][0] >= TRAIL_STEP_S:
            t["trail"].append([round(now, 1), round(t["e"], 5), round(t["n"], 5)])
            while now - t["trail"][0][0] > TRAIL_MAX_S:
                t["trail"].pop(0)

    def _follow(self, mask, geom, own, now, npp, cap):
        n, _, st, cen = cv2.connectedComponentsWithStats(mask, connectivity=8)
        st, cen = st[1:], cen[1:]                                  # 0 is the background
        self._echoes = px_to_en(cen[:, 0], cen[:, 1], geom, own)
        area = np.maximum(1.0, st[:, cv2.CC_STAT_AREA].astype(float))
        ts = list(self.tracks.values())
        pred = [en_to_px(t["e"], t["n"], geom, own) for t in ts]
        away = [np.hypot(cen[:, 0] - p[0], cen[:, 1] - p[1]) * npp for p in pred]
        cost = np.full((len(ts), n - 1), np.inf)
        gates = []
        for i, t in enumerate(ts):
            S = t["P"][0] + self._sigma(t["area"], npp, math.hypot(t["e"], t["n"])) ** 2
            gates.append(min(cap, GATE * math.sqrt(S)))
            if t["frozen"]:
                continue
            ok, c = away[i] <= gates[i], away[i] ** 2 / S
            if t["area"]:
                ok &= (area >= t["area"] / 6) & (area <= t["area"] * 6 + 60)
                c = c + (np.log(area / t["area"]) / 0.7) ** 2
            cost[i] = np.where(ok, c, np.inf)
        use = np.nonzero(np.isfinite(cost).any(axis=0))[0]          # only echoes near a track
        sub = cost[:, use]
        match = assign(sub.tolist(), GATE * GATE + 8)
        taken = set(match)
        changed = False
        for i, t in enumerate(ts):
            j = match[i]
            why, blob = None, -1
            if j < 0:
                why = "none"                             # ... or hidden in the echo another track has taken
                for b in (int(use[k]) for k in taken if k >= 0):
                    if not t["frozen"] and t["state"] != "lost" and self._inside(pred[i], st[b]):
                        why, blob = "merged", b
            else:
                blob = int(use[j])
                others = [sub[i][k] for k in range(len(use)) if k not in taken and np.isfinite(sub[i][k])]
                if self._merged(i, ts, pred, st[blob], area[blob], now):
                    why = "merged"
                elif (others and min(others) - sub[i][j] < 1.5) or self._swapped(i, ts, match, sub):
                    why = "unclear"
            if why is None:
                self._correct(t, *px_to_en(cen[blob][0], cen[blob][1], geom, own), self._sigma(area[blob], npp, math.hypot(t["e"], t["n"])))
                t["area"] = 0.85 * t["area"] + 0.15 * area[blob] if t["area"] else area[blob]
                t.update(seen=now, misses=0, merged=0.0, fixes=t["fixes"] + 1)
                t["hits"].append(1)
                t["back"].append((now, t["e"], t["n"], t["ve"], t["vn"], tuple(t["P"]), t["fixes"]))
                self._trail(t, now)
                changed |= self._set_state(t, "tracking", now)
                continue
            t["misses"] += 1
            t["hits"].append(0)
            t["dev"] = [0.0, 0.0]
            if why == "merged":                          # the ship is somewhere in this echo: that much is known
                t["merged"] = t["merged"] or now
                self._correct(t, *px_to_en(cen[blob][0], cen[blob][1], geom, own), 1.5 * max(st[blob][2:4]) * npp)
                t["dev"] = [0.0, 0.0]
                if now - t["merged"] < MERGED_MAX_S:
                    t["seen"] = now
                    continue
            else:
                t["merged"] = 0.0
            if t["state"] == "tracking" and (t["frozen"] or now - t["seen"] >= self.a.trk_coast_s):
                kind = "lost"
                if why != "none":
                    kind = "confused"
                elif not t["frozen"]:                # an echo of the right size just outside the search area
                    near = (away[i] > gates[i]) & (away[i] <= cap) & (area >= (t["area"] or 60) / 3) & (area <= (t["area"] or 60) * 3)
                    near[[int(use[k]) for k in taken if k >= 0]] = False
                    if near.any():
                        kind = "jumping"
                changed |= self._set_state(t, kind, now)
        return changed

    @staticmethod
    def _swapped(i, ts, match, sub):
        """After a time without its own echo: would it fit nearly as well to exchange echoes with another track?"""
        if ts[i]["misses"] < MISSES_EST:
            return False
        j = match[i]
        return any(k != i and m >= 0 and sub[i][m] + sub[k][j] - sub[i][j] - sub[k][m] < 3 for k, m in enumerate(match))

    @staticmethod
    def _inside(p, box):
        x, y, w, h = (int(v) for v in box[:4])
        return x - 2 <= p[0] <= x + w + 2 and y - 2 <= p[1] <= y + h + 2

    @staticmethod
    def _merged(i, ts, pred, box, area, now):
        """Is this echo two ships in one? Then its centre belongs to neither of them."""
        t = ts[i]
        if any(k != i and Tracker._inside(p, box) and not ts[k]["frozen"] and ts[k]["state"] != "lost"
               for k, p in enumerate(pred)):
            return True
        if t["area"] and t["fixes"] >= 5 and area > 1.6 * t["area"] + 12:
            return now - (t["merged"] or now) < MERGED_S     # still larger after a while: the echo itself has grown
        return False

    def _set_state(self, t, state, now):
        """Alarms of guard zones are kept apart (kind "zone"), see radarlink_marks.py."""
        if t["state"] == state:
            return False
        before, t["state"] = t["state"], state
        mine = [al for al in self.alarms if al["track"] == t["id"] and al["kind"] != "zone"]
        for al in mine:
            al["active"] = False
        if state != "tracking":
            text = GROUP_TEXT.get(state, ALARM_TEXT[state]) if "kind" in t else ALARM_TEXT[state]
            self.alarms = [al for al in self.alarms if al not in mine]
            self.alarms.append({"id": f"{t['id']}-{int(now)}", "track": t["id"], "name": t["name"],
                                "kind": state, "text": text, "t": now, "active": True, "acked": False})
            self._record("", "alarm", t, text)
        else:
            self.alarms = [al for al in self.alarms if al not in mine or not al["acked"]]
            self._record("", "recovered", t, f"was {before}")
        return True

    # ---- reporting
    @staticmethod
    def quality(t):
        if t["state"] in ("lost", "jumping"):
            return "lost"
        if t["state"] != "tracking" or t["misses"] >= MISSES_EST:
            return "estimated"
        return "good" if t["fixes"] >= 15 and sum(t["hits"]) >= 0.75 * len(t["hits"]) else "weak"

    def _data(self, t, geom, own, site, now, trail):
        """What is known about a track or group, for the screens -> (dict, NM east, NM north)."""
        oriented = _ref(own, geom.get("orientation", "N")) is not None
        osp = own.get("spd") if own.get("spd") is not None else own.get("sog")
        ocr = own.get("crs") if own.get("crs") is not None else own.get("cog")
        d = {k: t.get(k) for k in ("id", "name", "note", "type", "identity", "state", "by", "operator", "common")}
        if "kind" not in t:
            d["ai"] = t.get("ai")
        dt = 0.0 if t["frozen"] else min(3.0, max(0.0, now - t["t"]))
        ve, vn = t["ve"], t["vn"]
        e, n = t["e"] + ve * dt, t["n"] + vn * dt
        if t.get("xy"):
            e, n = px_to_en(*t["xy"], geom, own)
        x, y = en_to_px(e, n, geom, own)
        d.update(quality=self.quality(t), x=round(x, 1), y=round(y, 1), age_s=round(now - t["seen"], 1))
        brg = spd = crs = cpa = tcpa = lat = lon = None
        dist = math.hypot(e, n)
        if oriented:
            brg = math.degrees(math.atan2(e, n)) % 360
            base = (own.get("lat"), own.get("lon")) if own.get("lat") is not None else (site or (None, None))
            lat, lon = offset_latlon(base[0], base[1], brg, dist)
        sv, v = math.sqrt(max(0.0, t["P"][2])), math.hypot(ve, vn)     # how well the speed is known
        sec = 0
        if t["fixes"] >= 8 and sv < max(3 * KN, 0.25 * v):
            te, tn = ve, vn                                          # true = relative + own movement
            if osp and ocr is not None and oriented:
                te += osp * KN * math.sin(math.radians(ocr))
                tn += osp * KN * math.cos(math.radians(ocr))
            spd = math.hypot(te, tn) / KN
            least = max(0.3 * KN, 1.5 * sv)                          # slower than this: direction unknown
            if oriented and spd * KN > least:
                crs = math.degrees(math.atan2(te, tn)) % 360
            if v > least:
                cpa, tcpa = rmk.edge_cpa(t, e, n, ve, vn) if "kind" in t else _cpa(e, n, ve, vn)
                sec = self.a.vector_min * 60
        d.update(brg=_r(brg, 1), dist=_r(dist, 3), spd=_r(spd, 1), crs=_r(crs, 1), cpa=_r(cpa, 3),
                 tcpa=_r(tcpa, 1), lat=lat, lon=lon,
                 danger=bool(cpa is not None and tcpa is not None and cpa < self.a.cpa_nm
                             and 0 < tcpa < self.a.tcpa_min))
        # vector end on the picture (vector_min minutes ahead)
        vx, vy = en_to_px(e + ve * sec, n + vn * sec, geom, own)
        d["vx"], d["vy"] = round(vx, 1), round(vy, 1)
        keep = self.a.trk_trail_min * 60
        if trail and keep:
            pts = [p for p in t["trail"] if now - p[0] <= keep]
            pts = pts[::-1][::max(1, math.ceil(len(pts) / TRAIL_POINTS))][::-1]
            d["trail"] = [[round(v, 1) for v in en_to_px(p[1], p[2], geom, own)] for p in pts]
        return d, e, n

    def snapshot(self, geom=None, own=None, site=None, trail=True):
        """Tracks with bearing, distance, course, speed, CPA/TCPA and position; plus alarms."""
        g2, o2 = self._now_geom()
        geom, own = geom or g2, o2 if own is None else own
        with self.lock:
            now = self.clock()
            alarms = [dict(al, age_s=round(now - al["t"])) for al in self.alarms]
            if not nm_per_px(geom):
                return [], alarms
            out = [self._data(t, geom, own, site, now, trail)[0] for t in self.tracks.values()]
        out.sort(key=lambda d: int(d["id"][1:]))
        return out, alarms


def _r(v, n):
    return None if v is None else round(v, n)


def _cpa(e, n, ve, vn):
    """CPA (NM) / TCPA (min) from position and movement relative to the radar."""
    v2 = ve * ve + vn * vn
    if v2 < 1e-14:
        return None, None
    tc = -(e * ve + n * vn) / v2                                           # seconds
    return math.hypot(e + ve * tc, n + vn * tc), tc / 60


# ---------------------------------------------------------------- texts and drawing
def state_text(t):
    """For lists: the alarm state, or how good the track is."""
    return t["state"].upper() if t["state"] != "tracking" else t.get("quality") or "tracking"


def alarm_lines(alarms):
    """Alarms as text. Tracks held for a range check share one line."""
    out, held = [], [a for a in alarms if a["kind"] == "check"]
    if held:
        out.append(f"⚠ {ALARM_TEXT['check']}. {len(held)} track{'s' if len(held) > 1 else ''} held"
                   + (" [silenced]" if all(a["acked"] for a in held) else ""))
    for a in alarms:
        if a["kind"] == "handover":
            out.append(f"⚠ {a['text']}" + (" [silenced]" if a["acked"] else ""))
        elif a["kind"] != "check":
            out.append(f"⚠ {a['name']} ({a['track']}): {a['text']}"
                       + ("" if a["active"] else " - over" if a["kind"] == "zone" else " - recovered")
                       + (" [silenced]" if a["acked"] else ""))
    return out


def draw_areas(img, areas, geom, own):
    """Ignore areas with their names (radar PC window, admin only)."""
    for a in areas:
        pts = np.array([en_to_px(e, n, geom, own) for e, n in a["pts"]])
        if abs(pts).max() > 30000:
            continue
        cv2.polylines(img, [pts.astype(np.int32)], True, (200, 130, 200), 1, cv2.LINE_AA)
        x, y = pts.mean(axis=0)
        cv2.putText(img, a["name"], (int(x), int(y)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 130, 200), 1, cv2.LINE_AA)
    return img
