#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""OceanEye interface: a fixed, versioned API every RadarLink site offers to OceanEye.

* Everything lives under /oe/v1/ - a later, incompatible change would become /oe/v2/ while v1 stays.
* OceanEye signs in with an access key (one or more per site), sent as the header
      X-RadarLink-Key: <key>      or      Authorization: Bearer <key>
  (?key=<key> also works, for picture/stream URLs where headers cannot be set).
  Keys are created in the RadarLink window; only a hash is stored, and each key can be
  turned off or deleted at any time.
* Track alarms are included only when "Send track alarms to OceanEye" is on.
See docs/oceaneye_api.md.
"""
import datetime, hashlib, hmac, secrets, shutil, threading, time, uuid
import radarlink_operators as rops
import radarlink_release as rrelease

API_NAME = "radarlink-oceaneye"
API_VERSION = 1
PREFIX = f"/oe/v{API_VERSION}"
MAX_KEYS = 20


def utc_iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def new_site_id():
    return "site-" + uuid.uuid4().hex[:12]


# ---------------------------------------------------------------- access keys
def _hash(key):
    return hashlib.sha256(key.encode()).hexdigest()


SHORT_KEY = 3                 # own keys, only while 'Short passwords (trial)' is on
FAIL_LIMIT, FAIL_WINDOW, LOCK_SECONDS = 10, 300, 300     # wrong keys from one address -> locked out


def check_own_key(key, keys=()):
    """A key typed by the administrator (trial): -> the key, or ValueError."""
    key = str(key or "")
    if len(key) < SHORT_KEY:
        raise ValueError(f"Keys need at least {SHORT_KEY} characters")
    if len(key) > 64 or not all(33 <= ord(c) < 127 for c in key):
        raise ValueError("Use only letters, digits and signs, without spaces (at most 64)")
    if any(k.get("hash") == _hash(key) for k in keys):
        raise ValueError("There is already a key like this one")
    return key


def new_key(name, key=None):
    """-> (record to store, key to show once). key: typed by the administrator, else a random one."""
    key = key or "rlk_" + secrets.token_urlsafe(24)
    rec = {"id": secrets.token_hex(3), "name": " ".join(str(name or "OceanEye").split())[:40],
           "hash": _hash(key), "created": utc_iso(time.time()), "enabled": True}
    return rec, key


def validate_keys(value):
    if not isinstance(value, list) or len(value) > MAX_KEYS:
        raise ValueError(f"OceanEye keys must be a list of up to {MAX_KEYS}")
    out = []
    for k in value:
        if not isinstance(k, dict) or len(str(k.get("hash", ""))) != 64:
            raise ValueError("Invalid OceanEye key record")
        out.append({"id": str(k.get("id", ""))[:12], "name": str(k.get("name", ""))[:40], "hash": str(k["hash"]),
                    "created": str(k.get("created", ""))[:30], "enabled": bool(k.get("enabled", True))})
    return out


def presented_key(headers, query):
    k = headers.get("X-RadarLink-Key") or ""
    auth = headers.get("Authorization") or ""
    if not k and auth.lower().startswith("bearer "):
        k = auth[7:].strip()
    if not k:
        k = (query.get("key") or [""])[0]
    return k.strip()


def check_key(keys, key):
    """The enabled key record matching key, or None (constant-time compare)."""
    if not key:
        return None
    h = _hash(key)
    hit = None
    for rec in keys or []:
        if hmac.compare_digest(rec.get("hash", ""), h) and rec.get("enabled", True):
            hit = rec
    return hit


class Usage:
    """Last use of each key and recent refused attempts (shown in the window)."""

    def __init__(self):
        self.last = {}            # key id -> (time, client, path)
        self.refused = []         # (time, client, reason)
        self.fails = {}           # client -> times of wrong keys
        self.lock = threading.Lock()

    def used(self, rec, client, path):
        self.last[rec["id"]] = (time.time(), client.removeprefix("::ffff:"), path)

    def refuse(self, client, reason, wrong=False):
        """wrong: a key was given but is not right - counts towards the lock-out."""
        client, now = client.removeprefix("::ffff:"), time.time()
        with self.lock:
            self.refused.append((now, client, reason))
            del self.refused[:-50]
            if wrong:
                self.fails.setdefault(client, []).append(now)

    def locked(self, client):
        """True while this address is locked out: FAIL_LIMIT wrong keys within FAIL_WINDOW."""
        client, now = client.removeprefix("::ffff:"), time.time()
        with self.lock:
            f = [t for t in self.fails.get(client, []) if now - t < max(FAIL_WINDOW, LOCK_SECONDS)]
            if f:
                self.fails[client] = f
            else:
                self.fails.pop(client, None)
            recent = [t for t in f if now - t < FAIL_WINDOW]
            return len(recent) >= FAIL_LIMIT and now - f[-1] < LOCK_SECONDS


# ---------------------------------------------------------------- documents
def info(a):
    p = PREFIX
    return {"api": API_NAME, "api_version": API_VERSION, "app": "RadarLink", "time_utc": utc_iso(time.time()),
            "site": site(a),
            "endpoints": {
                "info": f"{p}/info", "health": f"{p}/health", "state": f"{p}/state",
                "geometry": f"{p}/geometry", "targets": f"{p}/targets", "tracks": f"{p}/tracks",
                "alarms": f"{p}/alarms", "picture": f"{p}/picture", "stream": f"{p}/stream",
                "recording": f"{p}/recording", "recording_list": f"{p}/recording/list?from=&to=",
                "recording_meta": f"{p}/recording/meta?t=", "recording_picture": f"{p}/recording/picture?t="},
            "alarms_enabled": bool(a.alarms_to_oceaneye)}


def site(a):
    return {"id": a.site_id, "name": a.site_name, "lat": a.site_lat, "lon": a.site_lon,
            "time_zone": {"offset_h": a.tz_offset_h, "label": a.tz_label}}


def health(a, g, hub, stats, rec):
    now = time.time()
    t = g.last_frame_time
    disk = None
    try:
        du = shutil.disk_usage(a.rec_dir)
        disk = {"free_gb": round(du.free / 1024 ** 3, 2), "total_gb": round(du.total / 1024 ** 3, 2)}
    except OSError:
        pass
    signal = bool(g.connected and t and now - t < 5)
    frozen = g.frozen()                                      # the picture comes in but no longer changes
    ser = hub.status() if hub else {"enabled": False}
    trk = g.tracker
    alarms = trk.snapshot()[1] if trk else []
    return {"time_utc": utc_iso(now), "uptime_s": round(now - stats.get("started", now)),
            "operator": rops.duty_of(a),
            "ok": signal and not frozen and (not ser.get("enabled") or ser.get("connected", False)),
            "signal": {"ok": signal, "changing": signal and not frozen, "unchanged_s": frozen, "fps": round(g.fps, 2), "frame_age_s": round(now - t, 2) if t else None,
                       "frame_utc": utc_iso(t) if t else None, "width": g.out_size[0], "height": g.out_size[1],
                       "device": a.device},
            "serial": {"enabled": bool(ser.get("enabled")), "connected": bool(ser.get("connected")),
                       "rate": ser.get("rate"), "error": ser.get("error", "")},
            "recording": rec.status() if rec else None, "disk": disk,
            "relay": {k: v for k, v in stats["relay"].status().items() if k != "fingerprint"} if stats.get("relay") else None,
            "program": rrelease.summary(rrelease.LAST_CHECK) if rrelease.LAST_CHECK else None,
            "viewers": stats.get("clients", 0),
            "tracks": {"count": len(trk.tracks) if trk else 0, "groups": len(trk.groups) if trk else 0,
                       "ai": {k: v for k, v in g.ai.status().items() if k in ("state", "name", "version")} if getattr(g, "ai", None) else None,
                       "alarms_active": sum(1 for x in alarms if x["active"])}}


def targets(a, g, hub):
    """Radar data in one piece: operator, location, range, age of the picture and the radar's targets."""
    t, own = hub.state.snapshot_targets() if hub else ([], {})
    now, ft = time.time(), g.last_frame_time
    geom = g.geometry() if g.out_size[0] else {}
    return {"time_utc": utc_iso(now), "operator": rops.duty_of(a),
            "site": {"name": a.site_name, "lat": a.site_lat, "lon": a.site_lon},
            "range_nm": geom.get("range_nm", a.range_nm), "range_source": geom.get("range_source", "manual"),
            "frame_age_s": round(now - ft, 2) if ft else None, "own": own, "targets": t}


def tracks(a, g, hub):
    own = hub.state.snapshot_targets()[1] if hub else {}
    tl, alarms = g.tracker.snapshot(None, own, (a.site_lat, a.site_lon), trail=False) if g.tracker else ([], [])
    out = {"time_utc": utc_iso(time.time()), "operator": rops.duty_of(a), "tracks": tl,
           "groups": g.marks(trail=False)["groups"],
           "alarms_enabled": bool(a.alarms_to_oceaneye)}
    if a.alarms_to_oceaneye:
        out["alarms"] = alarms
    return out
