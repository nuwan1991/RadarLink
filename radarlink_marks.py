#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Labels and marks on the radar picture (part of the tracker in radarlink_tracks.py).

  type, identity  given by the operator, never guessed. Both start as "unknown".
  groups          a circle or ellipse round one or many echoes, with one label. A moving group follows its
                  echoes as a whole; a fixed one stays (fishing ground, anchorage).
  places          fixed labels (buoy, rock, harbour)
  guard zones     areas that raise an alarm when a followed track or group enters (or leaves)
  history         who changed what and when, in track_history.csv, with export for Excel

All positions are NM east / north of the radar, so everything stays right when the range changes.
Symbols: the shape and the colour show the identity; a ring round it shows danger (red) or an alarm (amber).
"""
import csv, datetime, io, math, os, threading, time
from collections import deque

import cv2
import numpy as np

from radarlink_geo import KN, _turn, en_to_px, nm_per_px, offset_latlon, px_to_en

TYPES = {"unknown": "Unknown", "merchant": "Merchant", "fishing": "Fishing", "naval": "Naval", "small": "Small craft"}
IDENTITIES = {"unknown": "Unknown", "friendly": "Friendly", "neutral": "Neutral", "suspect": "Suspect", "hostile": "Hostile"}
TYPE_SHORT = {"merchant": "MER", "fishing": "FSH", "naval": "NAV", "small": "SML"}
COLOURS = {"unknown": "#f2f2f2", "friendly": "#4aa8ff", "neutral": "#56e06a", "suspect": "#ffd84a", "hostile": "#ff5a5a"}
ALARM_COLOUR, DANGER_COLOUR, GROUP_DASH, PLACE_COLOUR, ZONE_COLOUR = "#ffa31a", "#ff2020", 8, "#c8c8c8", "#ff8ad8"
AI_COLOUR = "#4ff0e8"            # AI suggestions: broken square, not yet a track
LABEL_DEFAULT = ["name", "type", "speed", "course"]
LABEL_FIELDS = {"name": "Name", "type": "Type", "speed": "Speed", "course": "Course", "dist": "Distance", "cpa": "CPA"}
MAX_GROUPS, MAX_PLACES, MAX_ZONES, MAX_POINTS = 20, 100, 20, 60
MEMBER_HITS = 5          # updates an echo must stay before it counts as part of a group
MEMBER_GONE = 30         # updates without its echo before it is taken off the group
OUTSIDE = 1.25           # an echo this far out (1 = the edge) is leaving the group
HISTORY_HEADER = ("time_utc", "id", "name", "event", "detail", "by", "operator", "bearing", "distance_nm", "latitude", "longitude")
HISTORY_MAX, HISTORY_KEEP = 10 * 1024 * 1024, 5


def clean_text(v, n):
    return " ".join(str(v or "").split())[:n]


def choice(value, allowed, what):
    v = str(value or "unknown").strip().lower()
    if v not in allowed:
        raise ValueError(f"{what} must be one of {', '.join(allowed)}")
    return v


def validate_fields(value):
    """What labels show."""
    if not isinstance(value, list) or any(v not in LABEL_FIELDS for v in value):
        raise ValueError(f"Label fields must be from {', '.join(LABEL_FIELDS)}")
    return [k for k in LABEL_FIELDS if k in value]


def check_points(pts):
    try:
        pts = [[round(float(e), 4), round(float(n), 4)] for e, n in pts]
    except (TypeError, ValueError):
        raise ValueError("An area needs a list of points")
    if not 3 <= len(pts) <= MAX_POINTS or not all(abs(v) <= 200 for p in pts for v in p):
        raise ValueError(f"An area needs 3 to {MAX_POINTS} points")
    if cv2.contourArea(np.array(pts, np.float32)) < 1e-6:
        raise ValueError("The area is too small")
    return pts


def circle_points(e, n, r, count=36):
    return [[e + r * math.sin(2 * math.pi * k / count), n + r * math.cos(2 * math.pi * k / count)] for k in range(count)]


# ---------------------------------------------------------------- ellipse (angle: true direction of the long axis)
def _axis(g):
    return math.sin(math.radians(g["ang"])), math.cos(math.radians(g["ang"]))


def ellipse_level(g, de, dn):
    """0 at the centre, 1 on the edge. de, dn: NM from the centre (numbers or arrays)."""
    s, c = _axis(g)
    return np.hypot((de * s + dn * c) / g["a"], (de * c - dn * s) / g["b"])


def ellipse_reach(g, ue, un):
    """How far the shape reaches in the direction (ue, un)."""
    s, c = _axis(g)
    return np.hypot(g["a"] * (ue * s + un * c), g["b"] * (ue * c - un * s))


def ellipse_points(g, e=None, n=None, count=24):
    s, c = _axis(g)
    e, n = g["e"] if e is None else e, g["n"] if n is None else n
    out = []
    for k in range(count):
        u, v = g["a"] * math.cos(2 * math.pi * k / count), g["b"] * math.sin(2 * math.pi * k / count)
        out.append((e + u * s + v * c, n + u * c - v * s))
    return out


def edge_cpa(g, e, n, ve, vn):
    """CPA (NM) and TCPA (min) of the nearest edge of the group, on the safe side."""
    v2 = ve * ve + vn * vn
    tc = -(e * ve + n * vn) / v2
    t = np.linspace(0.0, 2 * tc, 401) if tc > 0 else np.array([0.0])
    x, y = e + ve * t, n + vn * t
    d = np.hypot(x, y)
    m = np.where(d > 1e-9, d, 1.0)
    gap = d - ellipse_reach(g, x / m, y / m)
    i = int(np.argmax(gap <= 0)) if (gap <= 0).any() else int(np.argmin(gap))
    return float(max(0.0, gap[i])), float(t[i] if tc > 0 else tc) / 60


# ---------------------------------------------------------------- history
class History:
    """Appends to track_history.csv. If the file is open in Excel the lines wait in memory."""

    def __init__(self, path):
        self.path = path
        self.wait = deque(maxlen=5000)
        self.lock = threading.RLock()

    def add(self, row):
        if self.path:
            with self.lock:
                self.wait.append(["" if v is None else v for v in row])
                self.flush()

    def flush(self):
        with self.lock:
            self._flush()

    def _flush(self):
        if not self.wait or not self.path:
            return
        try:
            if os.path.exists(self.path) and os.path.getsize(self.path) > HISTORY_MAX:
                base, ext = os.path.splitext(self.path)
                for k in range(HISTORY_KEEP - 1, 0, -1):
                    old = f"{base}_{k}{ext}"
                    if os.path.exists(old):
                        os.replace(old, f"{base}_{k + 1}{ext}")
                os.replace(self.path, f"{base}_1{ext}")
            new = not os.path.exists(self.path)
            with open(self.path, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(HISTORY_HEADER)
                w.writerows(self.wait)
            self.wait.clear()
        except OSError:
            pass                                                # tried again with the next line or save

    def export(self, tid=None):
        """CSV for Excel (bytes): everything, or one track."""
        with self.lock:
            return self._export(tid)

    def _export(self, tid):
        self._flush()
        base, ext = os.path.splitext(self.path or "")
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(HISTORY_HEADER)
        for p in [f"{base}_{k}{ext}" for k in range(HISTORY_KEEP, 0, -1)] + [self.path]:
            try:
                with open(p, newline="", encoding="utf-8") as f:
                    for row in csv.reader(f):
                        if row and row[0] != HISTORY_HEADER[0] and (not tid or len(row) > 1 and row[1] == tid):
                            w.writerow([self.safe(v) for v in row])
            except (OSError, TypeError, csv.Error):
                continue
        for row in self.wait:
            if not tid or row[1] == tid:
                w.writerow([self.safe(v) for v in row])
        return ("﻿" + out.getvalue()).encode("utf-8")

    @staticmethod
    def safe(v):
        """Excel must not run a name as a formula."""
        v = str(v)
        try:
            float(v)
            return v
        except ValueError:
            return "'" + v if v[:1] in "=+-@\t\r" and v else v


# ---------------------------------------------------------------- engine part of the tracker
class Marks:
    """Mixed into radarlink_tracks.Tracker, which owns the lock, the clock and the echoes."""

    def init_marks(self, path):
        self.groups, self.places, self.zones = {}, {}, {}
        self.next_mark = {"G": 1, "P": 1, "Z": 1}
        self.zone_in = {}                                    # (zone, track) -> [inside?, updates differing]
        self.history = History(os.path.join(os.path.dirname(os.path.abspath(path)), "track_history.csv") if path else None)

    def _movers(self):
        return list(self.tracks.values()) + list(self.groups.values())

    def _new_id(self, kind):
        i = f"{kind}{self.next_mark[kind]}"
        self.next_mark[kind] += 1
        return i

    # ---- history
    def _record(self, who, event, t, detail=""):
        """One line of history for a track, group, place or zone."""
        e, n = t.get("e"), t.get("n")
        brg = dist = lat = lon = None
        if e is not None and not t.get("xy"):
            dist = round(math.hypot(e, n), 2)
            if self._geom and self._geom["known"]:
                b = math.degrees(math.atan2(e, n)) % 360
                brg = round(b, 1)
                lat, lon = offset_latlon(getattr(self.a, "site_lat", None), getattr(self.a, "site_lon", None), b, dist)
        book = getattr(self.a, "operators", None)
        duty = book.duty if book else None
        self.history.add([datetime.datetime.fromtimestamp(self.clock(), datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                          t["id"], t["name"], event, detail, who or "",
                          f"{duty['rank']} {duty['name']} (No. {duty['number']})" if duty else "", brg, dist, lat, lon])

    @staticmethod
    def _label(t, data):
        """Checked name, note, type and identity from data (missing = unchanged) -> (changes, text of what changed)."""
        new, said = {}, []
        for k, conv in (("name", lambda v: clean_text(v, 24) or t["id"]), ("note", lambda v: clean_text(v, 120)),
                        ("type", lambda v: choice(v, TYPES, "Type")), ("identity", lambda v: choice(v, IDENTITIES, "Identity"))):
            if data.get(k) is not None:
                v = conv(data[k])
                old = t.get(k) or ("" if k in ("name", "note") else "unknown")
                if v != old:
                    said.append(f"{k}: {old or '-'} -> {v or '-'}")
                new[k] = v
        return new, ", ".join(said)

    # ---- groups
    def _shape(self, x, y, a, b, ang, geom, own):
        """Drawn on the picture (pixels, angle clockwise from up) -> position and shape in NM."""
        npp = nm_per_px(geom)
        a, b, ang = abs(float(a)), abs(float(b)), float(ang)
        if not all(math.isfinite(v) for v in (x, y, a, b, ang)) or min(a, b) < 6:
            raise ValueError("The shape is too small")
        if b > a:
            a, b, ang = b, a, ang + 90
        if a * npp > 100:
            raise ValueError("The shape is too large")
        e, n = px_to_en(x, y, geom, own)
        return {"e": e, "n": n, "a": a * npp, "b": b * npp, "ang": (ang - math.degrees(_turn(geom, own))) % 180}

    def _members(self, g):
        """Echoes inside the shape now, as members relative to its centre."""
        if self._echoes is None:
            return []
        E, N = self._echoes
        de, dn = E - g["e"], N - g["n"]
        return [{"de": float(de[i]), "dn": float(dn[i]), "hits": 3, "miss": 0, "out": 0}
                for i in np.nonzero(ellipse_level(g, de, dn) <= 1)[0][:200]]

    def _set_shape(self, g, shape, geom, kind):
        now, npp = self.clock(), nm_per_px(geom)
        g.update(shape)
        self._look()
        members = self._members(g)
        if kind == "moving" and not members:
            raise ValueError("There is no echo inside the shape. Draw it round the echoes, or make it a fixed group")
        s = self._sigma(None, npp)
        g.update(kind=kind, ve=0.0, vn=0.0, P=[s * s, 0.0, (self.a.trk_max_kn * KN / 2) ** 2 if kind == "moving" else 0.0],
                 t=now, seen=now, fixes=1, area=None, trail=[], members=members, close=0, apart=[])
        self._runtime(g)

    def group_add(self, x, y, a, b, ang=0.0, kind="moving", who="", operator=None, count=None, **label):
        _, geom, own = self._picture()
        if kind not in ("moving", "fixed"):
            raise ValueError("A group is moving or fixed")
        with self.lock:
            if len(self.groups) >= MAX_GROUPS:
                raise ValueError(f"At most {MAX_GROUPS} groups")
            shape = self._shape(x, y, a, b, ang, geom, own)
            g = {"id": f"G{self.next_mark['G']}", "note": "", "type": "unknown", "identity": "unknown",
                 "created": self.clock(), "by": who or "", "operator": operator, "count": self._count(count)}
            g["name"] = g["id"]
            g.update(self._label(g, label)[0])
            self._set_shape(g, shape, geom, kind)
            self._new_id("G")
            self.groups[g["id"]] = g
            self._log(who, "group marked", g, f"{kind}, type {g['type']}, identity {g['identity']}")
            return g["id"]

    @staticmethod
    def _count(v):
        if v in (None, ""):
            return None
        try:
            v = int(v)
        except (TypeError, ValueError):
            v = 0
        if not 1 <= v <= 999:
            raise ValueError("The number of targets must be 1-999, or empty for RadarLink's estimate")
        return v

    def group_shape(self, gid, x, y, a, b, ang=0.0, who=""):
        """Move, resize or turn a group by drawing it again."""
        _, geom, own = self._picture()
        with self.lock:
            g = self._get(gid)
            new = dict(g)
            self._set_shape(new, self._shape(x, y, a, b, ang, geom, own), geom, g["kind"])
            self.groups[gid] = new
            self._resolve(gid)
            self._release_if_done()
            self._log(who, "group drawn again", new)

    def _group_kind(self, g, kind):
        if kind not in ("moving", "fixed"):
            raise ValueError("A group is moving or fixed")
        geom, _ = self._now_geom()
        if kind != g["kind"] and geom:
            new = dict(g)
            self._set_shape(new, {}, geom, kind)
            g.update(new)
            self._resolve(g["id"])

    def _group_confirm(self, g):
        """Echoes that left are no longer part of the group."""
        g["members"] = [m for m in g["members"] if ellipse_level(g, m["de"], m["dn"]) <= 1]
        g.update(state="tracking", seen=self.clock(), frozen=False, apart=[], close=0)
        if not g["members"]:
            g["members"] = self._members(g)

    def _follow_groups(self, now, npp, cap):
        """Moves every group with its echoes. Each echo keeps its place in the group, so the group does not jump when
        one of them fades."""
        E, N = self._echoes
        changed = False
        groups = list(self.groups.values())
        moving = [g for g in groups if g["kind"] == "moving"]
        s = self._sigma(None, npp)
        for g in groups:
            fixed = g["kind"] == "fixed"
            over = not fixed and self._overlap(g, moving)
            de, dn = E - g["e"], N - g["n"]
            near = np.nonzero(ellipse_level(g, de, dn) <= 2.5)[0]
            ms = g["members"]
            gate = min(cap, 3.5 * math.sqrt(g["P"][0] + 2 * s * s))
            cost = []
            for m in ms:
                d = np.hypot(de[near] - m["de"], dn[near] - m["dn"])
                cost.append(np.where(d <= gate, (d / gate) ** 2, np.inf).tolist())
            match = self._assign(cost, 1.5) if ms and len(near) else [-1] * len(ms)
            hit = [(m, int(near[j])) for m, j in zip(ms, match) if j >= 0]
            for m, j in zip(ms, match):
                if j < 0:
                    m["miss"] += 1
                else:
                    m["hits"] += 1
                    m["miss"] = 0
            g["members"] = [m for m in ms if m["miss"] < (MEMBER_GONE if m["hits"] >= MEMBER_HITS else 3)]
            firm = [(m, j) for m, j in hit if m["hits"] >= MEMBER_HITS or g["fixes"] < MEMBER_HITS]
            lead = [(m, j) for m, j in firm if not m["out"]] or firm
            if firm and not g["frozen"]:
                re = float(np.median([de[j] - m["de"] for m, j in lead]))
                rn = float(np.median([dn[j] - m["dn"] for m, j in lead]))
                if not fixed:
                    e0, n0 = g["e"], g["n"]
                    self._correct(g, e0 + re, n0 + rn, s / math.sqrt(min(4, len(lead))))
                    g["back"].append((now, g["e"], g["n"], g["ve"], g["vn"], tuple(g["P"]), g["fixes"] + 1))
                for m, j in hit:                             # the places in the group may change slowly
                    m["de"] += 0.15 * (de[j] - m["de"] - re)
                    m["dn"] += 0.15 * (dn[j] - m["dn"] - rn)
                g.update(seen=now, misses=0, fixes=g["fixes"] + 1)
                g["hits"].append(1)
            else:
                g["misses"] += 1
                g["hits"].append(0)
            if not over:                                     # other echoes inside become members if they stay
                used = {int(near[j]) for j in match if j >= 0}
                for j in near:
                    if int(j) not in used and ellipse_level(g, de[j], dn[j]) <= 1 and len(g["members"]) < 200:
                        g["members"].append({"de": float(de[j]), "dn": float(dn[j]), "hits": 1, "miss": 0, "out": 0})
            if fixed:
                g["members"] = [m for m in g["members"] if ellipse_level(g, m["de"], m["dn"]) <= 1.1]
                g["t"] = now
                continue
            for m in g["members"]:
                far = m["hits"] >= MEMBER_HITS and not m["miss"] and ellipse_level(g, m["de"], m["dn"]) > OUTSIDE
                m["out"] = m["out"] + 1 if far else 0 if not m["miss"] else m["out"]
            self._trail(g, now)
            state = ("lost" if g["frozen"] or now - g["seen"] >= self.a.trk_coast_s else
                     "splitting" if any(m["out"] >= MEMBER_HITS for m in g["members"]) else
                     "confused" if over and g["close"] >= 3 else "tracking")
            changed |= self._set_state(g, state, now)
        return changed

    def _overlap(self, g, moving):
        """Do two groups that were apart before touch now?"""
        touch = False
        for o in moving:
            if o is g:
                continue
            de, dn = o["e"] - g["e"], o["n"] - g["n"]
            d = math.hypot(de, dn)
            if d > 0 and d > ellipse_reach(g, de / d, dn / d) + ellipse_reach(o, de / d, dn / d):
                if o["id"] not in g["apart"]:
                    g["apart"].append(o["id"])
            elif o["id"] in g["apart"]:
                touch = True
        g["close"] = g["close"] + 1 if touch else 0
        return touch

    # ---- places
    def place_add(self, x, y, name, who=""):
        _, geom, own = self._picture()
        name = clean_text(name, 24)
        if not name:
            raise ValueError("Give the place a name")
        with self.lock:
            if len(self.places) >= MAX_PLACES:
                raise ValueError(f"At most {MAX_PLACES} places")
            e, n = px_to_en(x, y, geom, own)
            p = {"id": self._new_id("P"), "name": name, "e": e, "n": n, "by": who or "", "created": self.clock()}
            self.places[p["id"]] = p
            self._log(who, "place marked", p)
            return p["id"]

    # ---- guard zones
    def zone_add(self, pts=None, circle=None, name="", mode="enter", who=""):
        """pts: corners on the picture, or circle: (x, y, radius) on the picture."""
        _, geom, own = self._picture()
        if circle:
            x, y, r = (float(v) for v in circle)
            if not r >= 6:
                raise ValueError("The zone is too small")
            e, n = px_to_en(x, y, geom, own)
            pts = circle_points(e, n, r * nm_per_px(geom))
        else:
            pts = [px_to_en(float(x), float(y), geom, own) for x, y in pts or []]
        with self.lock:
            if len(self.zones) >= MAX_ZONES:
                raise ValueError(f"At most {MAX_ZONES} guard zones")
            pts = check_points(pts)
            z = {"id": f"Z{self.next_mark['Z']}", "pts": pts, "mode": self._zone_mode(mode), "on": True,
                 "by": who or "", "created": self.clock()}
            z["name"] = clean_text(name, 24) or f"Zone {self.next_mark['Z']}"
            self._new_id("Z")
            self.zones[z["id"]] = z
            self._log(who, "guard zone marked", z, f"alarm on {'entering' if z['mode'] == 'enter' else 'leaving'}")
            return z["id"]

    @staticmethod
    def _zone_mode(mode):
        if mode not in ("enter", "leave"):
            raise ValueError("A guard zone gives an alarm on enter or leave")
        return mode

    def mark_edit(self, mid, who="", name=None, mode=None, on=None):
        """Rename a place or zone; switch a zone on or off or change its alarm."""
        with self.lock:
            m = self.places.get(mid) or self.zones.get(mid)
            if not m:
                raise ValueError(f"No place or zone {mid}")
            said = []
            if name is not None and clean_text(name, 24) and clean_text(name, 24) != m["name"]:
                said.append(f"name: {m['name']} -> {clean_text(name, 24)}")
                m["name"] = clean_text(name, 24)
            if mid in self.zones:
                if mode is not None and self._zone_mode(mode) != m["mode"]:
                    m["mode"] = mode
                    said.append(f"alarm on {'entering' if mode == 'enter' else 'leaving'}")
                if on is not None and bool(on) != m["on"]:
                    m["on"] = bool(on)
                    said.append("switched on" if on else "switched off")
                self._zone_reset(mid)
            self._log(who, "changed", m, ", ".join(said))

    def mark_drop(self, mid, who=""):
        with self.lock:
            box = self.places if mid in self.places else self.zones
            if mid not in box:
                raise ValueError(f"No place or zone {mid}")
            m = box.pop(mid)
            self._zone_reset(mid)
            self._log(who, "deleted", m)

    def _zone_reset(self, zid):
        self.zone_in = {k: v for k, v in self.zone_in.items() if k[0] != zid}
        self.alarms = [al for al in self.alarms if al.get("zone") != zid]

    def _check_zones(self, now):
        changed = False
        here = {t["id"] for t in self._movers()}
        self.zone_in = {k: v for k, v in self.zone_in.items() if k[1] in here}
        for z in self.zones.values():
            if not z["on"]:
                continue
            poly = np.array(z["pts"], np.float32)
            for t in self._movers():
                if t["state"] in ("lost", "check", "jumping") or t.get("kind") == "fixed" or t.get("xy"):
                    continue
                pts = [(t["e"], t["n"])] + (ellipse_points(t) if "kind" in t else [])
                inside = any(cv2.pointPolygonTest(poly, (float(e), float(n)), False) >= 0 for e, n in pts)
                st = self.zone_in.setdefault((z["id"], t["id"]), [None, 0])
                st[1] = st[1] + 1 if inside != st[0] else 0
                if st[1] < 3:
                    continue
                before, st[0], st[1] = st[0], inside, 0
                bad = inside == (z["mode"] == "enter") and not (before is None and z["mode"] == "leave")
                mine = [al for al in self.alarms if al.get("zone") == z["id"] and al["track"] == t["id"]]
                for al in mine:
                    al["active"] = False
                self.alarms = [al for al in self.alarms if al not in mine or not (al["acked"] or bad)]
                if bad:
                    text = f"{'Entered' if inside else 'Left'} guard zone {z['name']}" if before is not None else f"Inside guard zone {z['name']}"
                    self.alarms.append({"id": f"{t['id']}-{z['id']}-{int(now)}", "track": t["id"], "name": t["name"], "kind": "zone",
                                        "zone": z["id"], "text": text, "t": now, "active": True, "acked": False})
                    self._record("", "alarm", t, text)
                changed = True
        return changed

    # ---- saved with the tracks
    GROUP_KEEP = ("id", "name", "note", "type", "identity", "created", "by", "operator", "count", "kind", "a", "b", "ang",
                  "e", "n", "ve", "vn", "P", "t", "seen", "fixes", "trail", "common", "handovers")

    def save_marks(self):
        return {"groups": [dict({k: g.get(k) for k in self.GROUP_KEEP},
                                members=[{"de": m["de"], "dn": m["dn"]} for m in g["members"] if m["hits"] >= 3])
                           for g in self.groups.values()],
                "places": list(self.places.values()), "zones": list(self.zones.values()), "next_mark": self.next_mark}

    def load_marks(self, d, now, restore_s):
        for k, v in (d.get("next_mark") or {}).items():
            if k in self.next_mark:
                self.next_mark[k] = int(v)
        for p in d.get("places") or []:
            self.places[str(p["id"])] = dict(p, name=clean_text(p["name"], 24), e=float(p["e"]), n=float(p["n"]))
        for z in d.get("zones") or []:
            self.zones[str(z["id"])] = dict(z, name=clean_text(z["name"], 24), pts=check_points(z["pts"]), mode=self._zone_mode(z["mode"]), on=bool(z["on"]))
        for s in d.get("groups") or []:
            g = {k: s.get(k) for k in self.GROUP_KEEP}
            for k in ("a", "b", "ang", "e", "n", "ve", "vn", "t", "seen"):
                g[k] = float(g[k])
            g["P"] = [float(v) for v in g["P"]]
            if g["kind"] not in ("moving", "fixed") or min(g["a"], g["b"]) <= 0:
                raise ValueError("damaged group")
            g["trail"] = [[float(v) for v in p[:3]] for p in g["trail"] or []]
            g.update(area=None, close=0, apart=[], type=choice(g["type"], TYPES, "Type"), identity=choice(g["identity"], IDENTITIES, "Identity"),
                     members=[{"de": float(m["de"]), "dn": float(m["dn"]), "hits": MEMBER_HITS, "miss": 0, "out": 0} for m in s.get("members") or []])
            self._runtime(g)
            if g["kind"] == "moving":
                g["misses"], g["frozen"] = 3, now - g["seen"] > restore_s
                if not g["frozen"]:
                    g["grace"] = True
            self.groups[g["id"]] = g

    # ---- reporting
    def marks_out(self, geom=None, own=None, site=None, trail=True):
        """Groups, places and zones for the screens: positions on the picture, and the same data as for tracks."""
        g2, o2 = self._now_geom()
        geom, own = geom or g2, o2 if own is None else own
        out = {"groups": [], "places": [], "zones": []}
        npp = nm_per_px(geom)
        if not npp:
            return out
        turn = math.degrees(_turn(geom, own))
        with self.lock:
            now = self.clock()
            for g in self.groups.values():
                d, e, n = self._data(g, geom, own, site, now, trail)
                firm = sum(1 for m in g["members"] if m["hits"] >= MEMBER_HITS and m["miss"] < 10)
                if g["kind"] == "fixed":
                    d["quality"] = "fixed"
                d.update(kind=g["kind"], a=round(g["a"] / npp, 1), b=round(g["b"] / npp, 1), ang=round((g["ang"] + turn) % 180, 1),
                         long_nm=round(2 * g["a"], 3), wide_nm=round(2 * g["b"], 3), ang_true=round(g["ang"], 1),
                         count=g["count"] or firm, count_by="operator" if g["count"] else "estimate",
                         tracks=[t["id"] for t in self.tracks.values() if not t.get("xy") and ellipse_level(g, t["e"] - g["e"], t["n"] - g["n"]) <= 1])
                out["groups"].append(d)
            for p in self.places.values():
                x, y = en_to_px(p["e"], p["n"], geom, own)
                dist, b = math.hypot(p["e"], p["n"]), math.degrees(math.atan2(p["e"], p["n"])) % 360
                lat, lon = offset_latlon(*(site or (None, None)), b, dist)
                out["places"].append({"id": p["id"], "name": p["name"], "x": round(x, 1), "y": round(y, 1), "brg": round(b, 1),
                                      "dist": round(dist, 3), "lat": lat, "lon": lon})
            for z in self.zones.values():
                out["zones"].append({"id": z["id"], "name": z["name"], "mode": z["mode"], "on": z["on"],
                                     "alarm": any(al.get("zone") == z["id"] and al["active"] for al in self.alarms),
                                     "pts": [[round(v, 1) for v in en_to_px(e, n, geom, own)] for e, n in z["pts"]]})
        for k in out:
            out[k].sort(key=lambda d: int(d["id"][1:]))
        return out


# ---------------------------------------------------------------- labels and drawing
def bgr(c):
    return int(c[5:7], 16), int(c[3:5], 16), int(c[1:3], 16)


def symbol(identity, x, y, r):
    """Corner points of the symbol: circle, square, triangle, diamond, or a four-leaf shape for unknown."""
    if identity == "neutral":
        return [(x - r, y - r), (x + r, y - r), (x + r, y + r), (x - r, y + r)]
    if identity == "suspect":
        return [(x, y - 1.3 * r), (x + 1.2 * r, y + 0.9 * r), (x - 1.2 * r, y + 0.9 * r)]
    if identity == "hostile":
        return [(x, y - 1.3 * r), (x + 1.3 * r, y), (x, y + 1.3 * r), (x - 1.3 * r, y)]
    k = 32
    f = (lambda a: 0.85 + 0.35 * abs(math.cos(2 * a)) ** 0.7) if identity != "friendly" else (lambda a: 1.05)
    return [(x + r * f(2 * math.pi * i / k) * math.sin(2 * math.pi * i / k),
             y - r * f(2 * math.pi * i / k) * math.cos(2 * math.pi * i / k)) for i in range(k)]


def targets_text(g):
    """Number of targets in a group: "5", "about 5" or "empty"."""
    return f"{'' if g['count_by'] == 'operator' else 'about '}{g['count']}" if g["count"] else "empty"


def label_text(t, fields):
    """Text of a label, as lines."""
    num = lambda v, d=1: "-" if v is None else f"{v:.{d}f}"
    first = [t["name"]] if "name" in fields or not fields else []
    if "type" in fields and t.get("type") in TYPE_SHORT:
        first.append(TYPE_SHORT[t["type"]])
    if "kind" in t:
        first.append(f"({targets_text(t)})")
    if t["state"] != "tracking":
        first.append(f"({t['state'].upper()})")
    elif t.get("quality") == "estimated":
        first.append("(est)")
    move = ([f"{num(t['spd'])} kn"] if "speed" in fields and t["spd"] is not None else []) + (
        [f"{num(t['crs'], 0)} deg"] if "course" in fields and t["crs"] is not None else [])
    far = ([f"{num(t['dist'], 2)} NM"] if "dist" in fields else []) + ([f"CPA {num(t['cpa'], 2)}"] if "cpa" in fields and t["cpa"] is not None else [])
    return [" ".join(p) for p in (first, move, far) if p]


def place_labels(items, w, h, before=None):
    """Positions for labels so that they do not cover each other. items: [(id, x, y, r, width, height)].
    before: choices of the last time (kept when still good, so labels do not jump about).
    Returns {id: (left, top, moved away?)}."""
    before = {} if before is None else before
    out, n, box = {}, len(items), np.zeros((2 * len(items), 4))
    box[:n] = [(x - r, y - r, x + r, y + r) for _, x, y, r, _, _ in items] or box[:0]
    for i, x, y, r, lw, lh in items:
        g = r + 3
        spots = [(x + g, y - g - lh / 2), (x + g, y + g - lh / 2), (x - g - lw, y - g - lh / 2), (x - g - lw, y + g - lh / 2),
                 (x - lw / 2, y - g - lh), (x - lw / 2, y + g)]
        for far in (2.2, 3.6):
            d = g + far * lh
            spots += [(x + d * 0.8, y - d - lh / 2), (x + d * 0.8, y + d - lh / 2), (x - d * 0.8 - lw, y - d - lh / 2), (x - d * 0.8 - lw, y + d - lh / 2)]
        best = None
        for k, (a, b) in enumerate(spots):
            c = k * 0.02 * lw * lh - (0.25 * lw * lh if before.get(i) == k else 0)
            c += 3 * (max(0, -a) + max(0, a + lw - w)) * lh + 3 * (max(0, -b) + max(0, b + lh - h)) * lw
            if best is not None and c >= best[0]:
                continue
            B = box[:n]
            ox = np.minimum(a + lw, B[:, 2]) - np.maximum(a, B[:, 0])
            oy = np.minimum(b + lh, B[:, 3]) - np.maximum(b, B[:, 1])
            c += float((np.maximum(ox, 0) * np.maximum(oy, 0)).sum())
            if best is None or c < best[0]:
                best = (c, k, a, b)
        _, k, a, b = best
        before[i] = k
        box[n] = a, b, a + lw, b + lh
        n += 1
        out[i] = (a, b, k >= 6)
    return out


def _dashed(img, pts, col, th, on=10, off=7):
    """Closed broken line."""
    left, draw = on, True
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        L = math.hypot(x1 - x0, y1 - y0)
        at = 0.0
        while at < L:
            step = min(left, L - at)
            if draw:
                f, g = at / L, (at + step) / L
                cv2.line(img, (int(x0 + (x1 - x0) * f), int(y0 + (y1 - y0) * f)), (int(x0 + (x1 - x0) * g), int(y0 + (y1 - y0) * g)), col, th, cv2.LINE_AA)
            at += step
            left -= step
            if left <= 1e-6:
                draw = not draw
                left = on if draw else off


def ellipse_px(g, count=48):
    s, c = math.sin(math.radians(g["ang"])), math.cos(math.radians(g["ang"]))
    out = []
    for k in range(count):
        u, v = g["a"] * math.cos(2 * math.pi * k / count), g["b"] * math.sin(2 * math.pi * k / count)
        out.append((g["x"] + u * s + v * c, g["y"] - u * c + v * s))
    return out


def draw_marks(img, tracks, marks, fields, before=None, steady=False):
    """Zones, places, groups and tracks with their labels (window preview, burn-in). fields None: no labels.
    steady: warning rings do not blink (a saved picture).
    before: a dict kept by the caller, so that labels stay where they were."""
    before = {} if before is None else before
    h, w = img.shape[:2]
    s = max(w, h) / 800.0
    th, blink = max(1, int(round(1.5 * s))), steady or int(time.time() * 2) % 2 == 0
    size, thin = 0.45 * s, max(1, int(round(s)))
    marks = marks or {"groups": [], "places": [], "zones": []}

    def text(line, x, y, col, scale=size):
        cv2.putText(img, line, (int(x), int(y)), cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), thin + 2, cv2.LINE_AA)
        cv2.putText(img, line, (int(x), int(y)), cv2.FONT_HERSHEY_SIMPLEX, scale, col, thin, cv2.LINE_AA)

    items, draw = [], []
    lh = 14 * s
    for z in marks["zones"]:
        pts = np.clip(np.array(z["pts"]), -20000, 20000)
        col = bgr(DANGER_COLOUR if z["alarm"] else ZONE_COLOUR) if z["on"] else (130, 130, 130)
        _clipped(img, pts, col, thin, dashed=not z["on"])
        x, y = pts[pts[:, 1].argmin()]
        draw.append((z["id"], [z["name"] + ("" if z["on"] else " (off)")], min(max(4, x), w - 4), max(lh, y - lh / 2), 1, col))
    for p in marks["places"]:
        x, y, r = p["x"], p["y"], 4 * s
        col = bgr(PLACE_COLOUR)
        cv2.line(img, (int(x - r), int(y)), (int(x + r), int(y)), col, thin, cv2.LINE_AA)
        cv2.line(img, (int(x), int(y - r)), (int(x), int(y + r)), col, thin, cv2.LINE_AA)
        draw.append((p["id"], [p["name"]], x, y, r, col))
    for t in marks["groups"] + tracks:
        group = "kind" in t
        col, x, y, r = bgr(COLOURS[t.get("identity") or "unknown"]), t["x"], t["y"], max(6, 8 * s)
        ring = ALARM_COLOUR if t["state"] != "tracking" else DANGER_COLOUR if t["danger"] else None
        for px, py in t.get("trail") or ():
            cv2.circle(img, (int(px), int(py)), max(1, int(1.5 * s)), col, -1, cv2.LINE_AA)
        dash = t.get("quality") == "estimated" or group and t["kind"] == "fixed"
        if group:
            _clipped(img, np.array(ellipse_px(t)), bgr(ring) if ring and blink else col, th, dashed=dash)
            r = 3 * s
        pts = symbol(t.get("identity") or "unknown", x, y, r)
        if dash and not group:
            _dashed(img, pts, col, th, 3 * s, 3 * s)
        else:
            cv2.polylines(img, [np.array(pts, np.int32)], True, col, th, cv2.LINE_AA)
        if ring and blink and not group:
            cv2.circle(img, (int(x), int(y)), int(r * 1.8), bgr(ring), th, cv2.LINE_AA)
        if (t["vx"], t["vy"]) != (t["x"], t["y"]):
            cv2.line(img, (int(x), int(y)), (int(t["vx"]), int(t["vy"])), col, th, cv2.LINE_AA)
        lines = label_text(t, fields) if fields is not None else []
        ly = y if not group else y - _top(t) - lh * len(lines) / 2   # the label of a group goes above its upper edge
        draw.append((t["id"], lines, x, ly, 1.4 * r, bgr(ring) if ring else col))
    if fields is None:
        draw = []
    for i, lines, x, y, r, col in draw:
        lw = max(cv2.getTextSize(line, cv2.FONT_HERSHEY_SIMPLEX, size, thin)[0][0] for line in lines) if lines else 0
        items.append((i, x, y, r, lw + 2, lh * len(lines)))
    spots = place_labels(items, w, h, before)
    for k in [k for k in before if k not in spots]:
        del before[k]
    for i, lines, x, y, r, col in draw:
        a, b, moved = spots[i]
        if moved and lines:
            lw = next(q[4] for q in items if q[0] == i)
            cv2.line(img, (int(x), int(y)), (int(min(max(x, a), a + lw)), int(min(max(y, b), b + lh * len(lines)))), col, 1, cv2.LINE_AA)
        for k, line in enumerate(lines):
            text(line, a, b + lh * (k + 1) - 3 * s, col)
    return img


def draw_suggestions(img, sugg):
    """AI suggestions: a broken square and how sure the AI is. They are not tracks until an operator accepts them."""
    if not sugg:
        return img
    h, w = img.shape[:2]
    s = max(w, h) / 800.0
    col, th = bgr(AI_COLOUR), max(1, int(round(1.4 * s)))
    placed = []
    for a in sorted(sugg, key=lambda d: -d["sure"]):
        hw, hh = a["w"] / 2 + 3 * s, a["h"] / 2 + 3 * s
        _dashed(img, [(a["x"] - hw, a["y"] - hh), (a["x"] + hw, a["y"] - hh), (a["x"] + hw, a["y"] + hh), (a["x"] - hw, a["y"] + hh)], col, th, 4 * s, 3 * s)
        p = (int(a["x"] - hw), int(a["y"] + hh + 13 * s))
        if any(abs(q[0] - p[0]) < 40 * s and abs(q[1] - p[1]) < 14 * s for q in placed):     # text only where it has room
            continue
        placed.append(p)
        cv2.putText(img, f"AI {a['sure']}%", p, cv2.FONT_HERSHEY_SIMPLEX, 0.4 * s, (0, 0, 0), max(1, int(s)) + 2, cv2.LINE_AA)
        cv2.putText(img, f"AI {a['sure']}%", p, cv2.FONT_HERSHEY_SIMPLEX, 0.4 * s, col, max(1, int(s)), cv2.LINE_AA)
    return img


def _top(g):
    s, c = math.sin(math.radians(g["ang"])), math.cos(math.radians(g["ang"]))
    return math.hypot(g["a"] * c, g["b"] * s)


def _clipped(img, pts, col, th, dashed=False):
    if not np.isfinite(pts).all() or abs(pts).max() > 20000:
        return
    if dashed and max(np.ptp(pts[:, 0]), np.ptp(pts[:, 1])) < 6000:
        _dashed(img, [tuple(p) for p in pts], col, th)
    else:
        cv2.polylines(img, [pts.astype(np.int32)], True, col, th, cv2.LINE_AA)
