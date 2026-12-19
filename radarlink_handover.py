#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Handover of tracks and groups between radar sites.

    site A: operator presses Hand over, chooses site B
        -> B sees the target as "expected": its predicted position and an area showing how uncertain it is
        -> RadarLink at B suggests the echo; B's operator accepts it on the right echo, or rejects it with a reason
        -> A is told the result. A keeps following the target until it is accepted, and after that until it
           leaves A's range or A's operator drops it.
    Not answered in time, or the target does not appear: both sites get an alarm. Nothing is accepted by itself.

* Sites are paired: the admin at one site makes an invitation code, the admin at the other site enters it.
  Each pair has its own key. Every message is encrypted and signed with it (AES-GCM), so the path can be the
  ops room relay or the internal network and nobody on the way can read or change it, the relay included.
* Messages carry their time and a number used once: old or repeated messages are refused.
* The target keeps one common number at every site (the first site and its track number), and its history
  shows each handover: sites, operators and times.
* Each site tells its neighbours its position and range every minute; its clock is compared with theirs.
* After an accepted handover the target is seen by both sites for a while: the difference between the two
  positions is shown at both (wrong north, range or position shows up here).

Off by default. The admin of each site chooses which sites it may send to and receive from.
"""
import base64, json, math, os, secrets, ssl, threading, time, urllib.error, urllib.request
from collections import OrderedDict

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from radarlink_geo import KN, en_to_px, nm_per_px, offset_latlon, _turn

CODE_PREFIX = "RLH1-"
MAX_MSG = 3000               # encrypted message, base64 (the relay passes lines up to 4096 bytes)
MAX_SITES = 20
SKEW_S = 900                 # messages older or newer than this are refused
CLOCK_WARN_S = 30
RETRY_S = 10
STATUS_S = 60
TICK_S = 2.0
EDGE = 0.85                  # suggest a handover beyond this part of the range ...
LOOK_MIN = 10                # ... when the target will be in a neighbour's area within this time
KEEP_DONE_S = 3600           # finished handovers stay in the list this long
WAITS = (5, 120)             # minutes a receiving site has to accept


def _b64(b):
    return base64.b64encode(b).decode()


def _unb64(s):
    return base64.b64decode(str(s).encode(), validate=True)


def clean(v, n):
    return " ".join(str(v or "").split())[:n]


# ---------------------------------------------------------------- pairing and keys
def make_invite(site_id, name, url=""):
    """-> (invitation code for the other site, entry for this site's list)."""
    key = secrets.token_bytes(32)
    body = json.dumps({"i": site_id, "n": clean(name, 40), "k": _b64(key), "u": clean(url, 120)}, separators=(",", ":"))
    code = CODE_PREFIX + base64.b32encode(body.encode()).decode().rstrip("=")
    entry = {"id": "", "name": "", "key": _b64(key), "path": "relay", "url": "", "send": True, "receive": True,
             "pending": True, "made": int(time.time())}
    return code, entry


def read_invite(code):
    """Invitation code from another site -> entry for this site's list."""
    s = "".join(str(code).split()).upper()
    if not s.startswith(CODE_PREFIX):
        raise ValueError("That is not a RadarLink handover code (it starts with RLH1-)")
    s = s[len(CODE_PREFIX):]
    try:
        d = json.loads(base64.b32decode(s + "=" * (-len(s) % 8)).decode())
        key = _unb64(d["k"])
        if len(key) != 32 or not d["i"]:
            raise ValueError
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        raise ValueError("The code is damaged - copy it again, all of it")
    url = clean(d.get("u"), 120)
    return {"id": clean(d["i"], 40), "name": clean(d.get("n"), 40) or "Site", "key": d["k"],
            "path": "direct" if url else "relay", "url": url, "send": True, "receive": True,
            "pending": False, "made": int(time.time())}


def validate_sites(value):
    if not isinstance(value, list) or len(value) > MAX_SITES:
        raise ValueError(f"At most {MAX_SITES} handover sites")
    out = []
    for s in value:
        if not isinstance(s, dict):
            raise ValueError("Damaged handover site")
        path = s.get("path") if s.get("path") in ("relay", "direct") else "relay"
        url = clean(s.get("url"), 120)
        if path == "direct" and url and not url.lower().startswith(("http://", "https://")):
            raise ValueError("A direct address starts with http:// or https://")
        out.append({"id": clean(s.get("id"), 40), "name": clean(s.get("name"), 40), "key": str(s.get("key") or ""),
                    "path": path, "url": url.rstrip("/"), "send": bool(s.get("send", True)),
                    "receive": bool(s.get("receive", True)), "pending": bool(s.get("pending")),
                    "made": int(s.get("made") or 0)})
    return out


def saved_sites(value):
    """Paired sites from a settings file: missing fields filled in, damaged entries left out."""
    out = []
    for s in value if isinstance(value, list) else []:
        try:
            out += validate_sites([s])
        except (ValueError, TypeError, OverflowError) as e:
            print(f"[!] {e} - left out")
    return out[:MAX_SITES]


def seal(key, frm, to, obj):
    nonce = secrets.token_bytes(12)
    ct = AESGCM(_unb64(key)).encrypt(nonce, json.dumps(obj, separators=(",", ":")).encode(), f"RLH1|{frm}|{to}".encode())
    return _b64(nonce + ct)


def unseal(key, frm, to, data):
    raw = _unb64(data)
    return json.loads(AESGCM(_unb64(key)).decrypt(raw[:12], raw[12:], f"RLH1|{frm}|{to}".encode()))


# ---------------------------------------------------------------- positions
def latlon_to_en(lat0, lon0, lat, lon):
    """Flat-earth NM east / north of (lat0, lon0)."""
    return (lon - lon0) * 60.0 * math.cos(math.radians(lat0)), (lat - lat0) * 60.0


def ahead(lat, lon, sog, cog, dt):
    """Position after dt seconds at speed sog (kn) on course cog."""
    if not sog or cog is None or dt <= 0:
        return lat, lon
    return offset_latlon(lat, lon, cog, sog * KN * dt)


def nm_between(a, b):
    e, n = latlon_to_en(a[0], a[1], b[0], b[1])
    return math.hypot(e, n)


def spread(sigma, sog, dt):
    """How uncertain the predicted position is after dt seconds (NM): the speed is known to a quarter, at least 2 kn."""
    sv = max(2.0, 0.25 * (sog or 0)) * KN
    return math.sqrt(sigma * sigma + (sv * max(0.0, dt)) ** 2)


# ---------------------------------------------------------------- the handover desk of one site
class Handover(threading.Thread):
    def __init__(self, grabber, args, tracker, link=None, path=None, seclog=None, clock=time.time):
        super().__init__(daemon=True, name="handover")
        self.g, self.a, self.trk, self.link, self.path, self.seclog, self.clock = grabber, args, tracker, link, path, seclog, clock
        self.lock = threading.RLock()
        self.out = {}            # hid -> handover this site sent
        self.inc = {}            # hid -> handover this site received
        self.outbox = []         # [{"to", "msg", "next", "tries", "hid"}]
        self.peers = {}          # site id -> {lat, lon, range_nm, seen, clock_s, app, error, link}
        self.mids = OrderedDict()
        self.refused = 0
        self.version = 0
        self.stop_event = threading.Event()
        self._status_t = 0.0
        self._ech = (0.0, None)
        self.load()
        if link is not None:
            link.on_msg = lambda frm, data: self.receive(frm, data, "relay")

    # ---- settings
    def sites(self):
        return [s for s in (self.a.ho_sites or []) if s.get("key")]

    def site(self, sid):
        return next((s for s in self.sites() if s["id"] == sid and not s.get("pending")), None)

    def wait_s(self):
        return min(max(float(self.a.ho_wait_min or 15), WAITS[0]), WAITS[1]) * 60

    # ---- persistence
    def load(self):
        if not self.path:
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            self.out = {k: v for k, v in (d.get("out") or {}).items() if isinstance(v, dict)}
            self.inc = {k: v for k, v in (d.get("inc") or {}).items() if isinstance(v, dict)}
            self.outbox = [m for m in d.get("outbox") or [] if isinstance(m, dict) and m.get("to")]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError) as e:
            print(f"[!] Handover file could not be read: {e}")

    def save(self):
        if not self.path:
            return
        with self.lock:
            d = {"out": self.out, "inc": self.inc, "outbox": self.outbox}
            tmp = self.path + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(d, f)
                os.replace(tmp, self.path)
            except OSError:
                pass

    def _changed(self):
        self.version += 1
        self.save()

    def stop(self):
        self.stop_event.set()
        self.save()

    # ---- sending
    def _queue(self, to, msg, hid=""):
        msg = dict(msg, mid=secrets.token_hex(8))
        self.outbox.append({"to": to, "msg": msg, "next": 0, "tries": 0, "hid": hid, "since": self.clock()})
        self.save()

    def _deliver(self, nb, msg):
        msg = dict(msg, ts=time.time(), frm=self.a.site_id, to=nb["id"])
        data = seal(nb["key"], self.a.site_id, nb["id"], msg)
        if len(data) > MAX_MSG:
            raise ValueError("message too long")
        if nb["path"] == "direct":
            if not nb.get("url"):
                raise ConnectionError("no address for this site")
            req = urllib.request.Request(nb["url"] + "/api/handover", method="POST",
                                         data=json.dumps({"from": self.a.site_id, "to": nb["id"], "data": data}).encode(),
                                         headers={"Content-Type": "application/json"})
            ctx = ssl._create_unverified_context()          # the message itself is encrypted and signed
            try:
                with urllib.request.urlopen(req, timeout=10, context=ctx) as r:
                    r.read()
            except urllib.error.HTTPError as e:
                try:
                    why = json.loads(e.read()).get("error")
                except ValueError:
                    why = None
                raise ConnectionError(why or f"refused ({e.code})")
            except (urllib.error.URLError, OSError) as e:
                raise ConnectionError(f"cannot reach {nb['url']} ({getattr(e, 'reason', e)})")
        else:
            if not self.link or not self.a.relay_on:
                raise ConnectionError("the outward connection to the ops room relay is off")
            self.link.post(nb["id"], data)

    def _flush(self):
        """Send what waits in the outbox. The sending itself is done without the lock (a link may be slow)."""
        now = self.clock()
        with self.lock:
            due = []
            for m in list(self.outbox):
                nb = self.site(m["to"])
                if not nb:
                    self.outbox.remove(m)
                elif m["next"] <= now:
                    m["next"] = now + RETRY_S
                    due.append((m, dict(nb)))
        for m, nb in due:
            try:
                self._deliver(nb, m["msg"])
                err = None
            except (ConnectionError, OSError, ValueError) as e:
                err = str(e) or type(e).__name__
            with self.lock:
                p = self._peer(m["to"])
                h = self.out.get(m["hid"])
                if err is None:
                    if m in self.outbox:
                        self.outbox.remove(m)
                    p["link"], p["error"] = "ok", ""
                    if h and h["state"] == "sending":
                        h.update(state="offered", sent=self.clock())
                    if h:
                        h.pop("wait", None)
                    self._changed()
                else:
                    m["tries"] += 1
                    p["link"], p["error"] = "down", err
                    if h and h["state"] == "sending":
                        h["wait"] = f"link to {nb['name']} is down - the handover waits ({err})"
                        self.version += 1
                    if err == "message too long" and m in self.outbox:
                        self.outbox.remove(m)

    def _peer(self, sid):
        return self.peers.setdefault(sid, {"link": "", "error": ""})

    # ---- receiving (from the relay link or POST /api/handover)
    def receive(self, frm, data, how):
        """A message from another site. Returns None, or the reason it was refused."""
        if not self.a.ho_on:
            return "handover is off at this site"
        frm = clean(frm, 40)
        if not isinstance(data, str) or len(data) > MAX_MSG + 100:
            return "bad message"
        with self.lock:
            nb = self.site(frm)
            pending = None
            try:
                if nb:
                    msg = unseal(nb["key"], frm, self.a.site_id, data)
                else:
                    for s in self.sites():                              # the other site took our invitation
                        if s.get("pending"):
                            try:
                                msg = unseal(s["key"], frm, self.a.site_id, data)
                                pending = s
                                break
                            except Exception:
                                pass
                    else:
                        raise ValueError
            except Exception:
                self._refused(frm, how, "not from a paired site, or damaged")
                return "not from a paired site"
            if msg.get("frm") != frm or msg.get("to") != self.a.site_id:
                self._refused(frm, how, "wrong address"); return "wrong address"
            ts = float(msg.get("ts") or 0)
            skew = time.time() - ts
            if abs(skew) > SKEW_S:
                self._refused(frm, how, f"clock differs by {skew:.0f} s"); return "clocks differ too much - check both clocks"
            mid = str(msg.get("mid") or "")
            if not mid or mid in self.mids:
                return None                                             # a repeat: already done
            self.mids[mid] = ts
            while len(self.mids) > 5000:
                self.mids.popitem(last=False)
            if pending is not None:
                if msg.get("type") != "hello":
                    return "not paired yet"
                pending.update(id=frm, pending=False)
                nb = pending
                self._note_sec("handover site paired", f"{clean(msg.get('name'), 40)} ({frm})")
            p = self._peer(frm)
            p.update(clock_s=round(skew, 1), seen=self.clock(), link="ok", error="")
            try:
                self._handle(nb, msg)
            except (KeyError, TypeError, ValueError) as e:
                return f"bad message ({e})"
            return None

    def _refused(self, frm, how, why):
        self.refused += 1
        if self.refused <= 20 or self.refused % 100 == 0:
            self._note_sec("handover message refused", f"from {frm or '?'} by {how}: {why}")

    def _note_sec(self, event, detail):
        if self.seclog:
            self.seclog.add(event, "", "", detail)

    def _handle(self, nb, m):
        kind = m.get("type")
        if kind in ("hello", "status"):
            p = self._peer(nb["id"])
            for k in ("lat", "lon", "range_nm"):
                p[k] = float(m[k]) if m.get(k) is not None else None
            p["app"] = clean(m.get("app"), 20)
            if m.get("name"):
                nb["name"] = nb["name"] or clean(m["name"], 40)
                p["name"] = clean(m["name"], 40)
            if m.get("url") and nb["path"] == "direct" and not nb.get("url"):
                nb["url"] = clean(m["url"], 120).rstrip("/")
            if kind == "hello" and nb.get("send", True):
                self._queue(nb["id"], self._status_msg("status"))
            self.version += 1
        elif kind == "offer":
            self._offer_in(nb, m)
        elif kind == "answer":
            self._answer_in(nb, m)
        elif kind == "cancel":
            h = self.inc.get(str(m["hid"]))
            if h and h["from"] == nb["id"] and h["state"] == "expected":
                h.update(state="cancelled", reason=clean(m.get("reason"), 120), done=self.clock())
                self._clear(h["hid"])
                self._changed()
        elif kind == "check":
            h = self.inc.get(str(m["hid"]))
            if h and h["from"] == nb["id"]:
                h["check"] = {"nm": float(m["nm"]), "brg": m.get("brg")}
                self._changed()

    def _status_msg(self, kind):
        base = self.base()
        geom = self.g.geometry() if self.g.out_size[0] else None
        return {"type": kind, "name": self.a.site_name, "app": _app(), "lat": base[0] if base else None,
                "lon": base[1] if base else None, "range_nm": geom.get("range_nm") if geom else None,
                "url": getattr(self.a, "ho_url", "") or ""}

    def hello(self, sid):
        """Introduce this site to a site whose invitation was just entered."""
        self._queue(sid, self._status_msg("hello"))

    # ---- positions at this site
    def base(self):
        """Position of this radar: own ship (serial data) or the site position."""
        hub = getattr(self.g, "hub", None)
        own = hub.state.snapshot_targets()[1] if hub else {}
        if own.get("lat") is not None and own.get("lon") is not None:
            return own["lat"], own["lon"]
        if self.a.site_lat or self.a.site_lon:
            return self.a.site_lat, self.a.site_lon
        return None

    # ---- handing over (sending site)
    def offer(self, tid, to, who="", operator=None):
        if not self.a.ho_on:
            raise ValueError("Handover is off at this site (System tab)")
        nb = self.site(to)
        if not nb or not nb.get("send"):
            raise ValueError("This site may not hand over to that site")
        g = self.trk
        tracks = {t["id"]: t for t in g.g.track_list(trail=False)} if g else {}
        groups = {d["id"]: d for d in g.g.marks(trail=False)["groups"]} if g else {}
        d = tracks.get(tid) or groups.get(tid)
        if not d:
            raise ValueError(f"No track {tid}")
        if d.get("lat") is None:
            raise ValueError("Set this site's position (Overlay tab) and the radar's north first")
        with self.lock:
            for h in self.out.values():
                if h["tid"] == tid and h["to"] == to and h["state"] in ("sending", "offered"):
                    raise ValueError(f"{tid} is already being handed to {nb['name']}")
            with g.lock:
                t = g.tracks.get(tid) or g.groups.get(tid)
                common = t.get("common") or f"{self.a.site_name} {tid}"
                t["common"] = common
                past = list(t.get("handovers") or [])[-8:]
                sigma = math.sqrt(max(t["P"][0], 0.0)) if t.get("P") else 0.1
            now = self.clock()
            hid = f"{self.a.site_id}-{tid}-{int(now)}"
            msg = {"type": "offer", "hid": hid, "common": common, "kind": "group" if "kind" in d else "track",
                   "name": clean(d.get("name"), 24), "type_": d.get("type"), "identity": d.get("identity"),
                   "note": clean(d.get("note"), 120), "lat": d["lat"], "lon": d["lon"], "sog": d.get("spd"),
                   "cog": d.get("crs"), "pt": time.time(), "sigma": round(max(0.03, sigma), 3),
                   "by": clean(who, 60), "operator": _op(operator), "wait_s": self.wait_s(), "past": past}
            if "kind" in d:
                msg["group"] = {"long": d["long_nm"], "wide": d["wide_nm"], "ang": d["ang_true"], "count": d.get("count"),
                                "kind": d["kind"]}
            self.out[hid] = {"hid": hid, "tid": tid, "common": common, "name": msg["name"], "to": to, "to_name": nb["name"],
                             "state": "sending", "t": now, "by": who, "deadline": now + self.wait_s() + 120}
            self._queue(to, msg, hid)
            g.edit_extra(tid, who, "handed over", f"to {nb['name']} (common number {common})")
            self._changed()
            return hid

    def cancel(self, hid, who="", reason="cancelled by the operator"):
        with self.lock:
            h = self.out.get(hid)
            if not h or h["state"] not in ("sending", "offered"):
                raise ValueError("That handover is not open")
            h.update(state="cancelled", reason=reason, done=self.clock())
            self.outbox = [m for m in self.outbox if m["hid"] != hid]
            if self.site(h["to"]):
                self._queue(h["to"], {"type": "cancel", "hid": hid, "reason": reason})
            self._clear(hid)
            self._changed()

    def _answer_in(self, nb, m):
        h = self.out.get(str(m["hid"]))
        if not h or h["to"] != nb["id"] or h["state"] not in ("sending", "offered", "timeout"):
            return
        res = m.get("result")
        now = self.clock()
        h.update(state=res if res in ("accepted", "rejected", "timeout") else "rejected", reason=clean(m.get("reason"), 120),
                 answer_by=clean(m.get("by"), 60), done=now, their_id=clean(m.get("tid"), 12))
        h.pop("wait", None)
        self._clear(h["hid"])
        if h["state"] == "accepted":
            self.trk.edit_extra(h["tid"], h["answer_by"], "handover accepted", f"by {nb['name']} as {h['their_id']}", missing_ok=True)
            self._check(h, nb, m)
        else:
            text = (f"{nb['name']} rejected {h['name']}: {h['reason'] or 'no reason given'}" if h["state"] == "rejected"
                    else f"{nb['name']} did not take {h['name']} in time")
            self._alarm(h["hid"], h["name"], text)
            self.trk.edit_extra(h["tid"], "", "handover " + h["state"], text, missing_ok=True)
        self._changed()

    def _check(self, h, nb, m):
        """Both sites see the target now: how far apart are the two positions?"""
        if m.get("lat") is None:
            return
        tracks = {t["id"]: t for t in self.g.track_list(trail=False)}
        d = tracks.get(h["tid"]) or next((x for x in self.g.marks(trail=False)["groups"] if x["id"] == h["tid"]), None)
        if not d or d.get("lat") is None or d.get("quality") not in ("good", "weak", "fixed"):
            return
        mine = ahead(d["lat"], d["lon"], d.get("spd"), d.get("crs"), float(m.get("pt") or time.time()) - time.time())
        e, n = latlon_to_en(mine[0], mine[1], float(m["lat"]), float(m["lon"]))
        nm, brg = round(math.hypot(e, n), 3), round(math.degrees(math.atan2(e, n)) % 360)
        h["check"] = {"nm": nm, "brg": brg}
        self.trk.edit_extra(h["tid"], "", "position check", f"{nb['name']} sees it {nm} NM away, bearing {brg} from here")
        self._queue(nb["id"], {"type": "check", "hid": h["hid"], "nm": nm, "brg": brg})

    # ---- receiving a target
    def _offer_in(self, nb, m):
        hid = clean(m["hid"], 80)
        if not nb.get("receive"):
            self._queue(nb["id"], {"type": "answer", "hid": hid, "result": "rejected", "reason": f"{self.a.site_name} does not take handovers from {nb['name']}"})
            return
        if hid in self.inc:
            return
        now = self.clock()
        h = {"hid": hid, "from": nb["id"], "from_name": nb["name"], "common": clean(m.get("common"), 40),
             "kind": "group" if m.get("kind") == "group" else "track", "name": clean(m.get("name"), 24),
             "type": clean(m.get("type_"), 20), "identity": clean(m.get("identity"), 20), "note": clean(m.get("note"), 120),
             "lat": float(m["lat"]), "lon": float(m["lon"]), "sog": _num(m.get("sog")), "cog": _num(m.get("cog")),
             "pt": float(m.get("pt") or time.time()), "sigma": max(0.03, float(m.get("sigma") or 0.1)),
             "by": clean(m.get("by"), 60), "operator": m.get("operator") if isinstance(m.get("operator"), dict) else None,
             "past": [p for p in m.get("past") or [] if isinstance(p, dict)][-8:],
             "state": "expected", "t": now, "deadline": now + min(max(int(m.get("wait_s") or 900), WAITS[0] * 60), WAITS[1] * 60)}
        if isinstance(m.get("group"), dict):
            gr = m["group"]
            h["group"] = {"long": float(gr["long"]), "wide": float(gr["wide"]), "ang": float(gr["ang"]),
                          "count": gr.get("count"), "kind": "fixed" if gr.get("kind") == "fixed" else "moving"}
        self.inc[hid] = h
        self._alarm(hid, h["name"], f"Handover from {nb['name']}: {h['name']} ({h['common']}) expected - accept it on its echo or reject it")
        self._changed()

    def expected(self, h, now=None):
        """Where an expected target is now at this site: (NM east, NM north, uncertainty NM) or None."""
        base = self.base()
        if not base:
            return None
        dt = time.time() - h["pt"]
        lat, lon = ahead(h["lat"], h["lon"], h["sog"], h["cog"], dt)
        e, n = latlon_to_en(base[0], base[1], lat, lon)
        return e, n, spread(h["sigma"], h["sog"], dt)

    def suggestion(self, h, geom=None, own=None):
        """The echo RadarLink thinks it is: the nearest untracked echo inside the expected area."""
        x = self.expected(h)
        echoes = self._echoes()
        if not x or echoes is None:
            return None
        e, n, s = x
        E, N = echoes
        if not len(E):
            return None
        d = ((E - e) ** 2 + (N - n) ** 2) ** 0.5
        with self.trk.lock:
            taken = [(t["e"], t["n"]) for t in self.trk.tracks.values() if not t.get("xy")]
        best = None
        for i in d.argsort()[:20]:
            if d[i] > max(2.5 * s, 0.05):
                break
            if any(math.hypot(E[i] - te, N[i] - tn) < 0.03 for te, tn in taken):
                continue
            best = (float(E[i]), float(N[i]))
            break
        return best

    def _echoes(self):
        """Echoes on the picture now (NM east, north). The tracker finds them while it has tracks; with none,
        they are found here, at most once a second."""
        if self.trk._echoes is not None:
            return self.trk._echoes
        now = time.time()
        if now - self._ech[0] > 1.0:
            try:
                import cv2
                import radarlink_tracks as rtrk
                from radarlink_geo import px_to_en
                frame, geom, own = self.trk._picture()
                mask = rtrk.without_lines(rtrk.echo_mask(frame, self.a.trk_min_sat, self.a.trk_min_val), 0.3 * geom["r"])
                block = self.trk._ignored(frame.shape, geom, own)
                if block is not None:
                    mask = mask & (block ^ 1)
                cen = cv2.connectedComponentsWithStats(mask, connectivity=8)[3][1:]
                self._ech = (now, px_to_en(cen[:, 0], cen[:, 1], geom, own))
            except (ValueError, ImportError) as e:
                self._ech = (now, None)
        return self._ech[1]

    def accept(self, hid, who="", operator=None, x=None, y=None):
        """Accept an expected target on an echo: at the picture point x, y, or on RadarLink's suggestion."""
        with self.lock:
            h = self.inc.get(hid)
            if not h or h["state"] != "expected":
                raise ValueError("That handover is no longer waiting")
            geom, own = self.trk._now_geom()
            if not geom:
                raise ValueError("Set the radar circle and the range first")
            if x is None:
                sug = self.suggestion(h)
                if not sug:
                    raise ValueError("No echo found in the expected area - click the right echo")
                x, y = en_to_px(sug[0], sug[1], geom, own)
            import radarlink_marks as rmk                              # values this version does not know become unknown
            label = {"name": h["name"], "note": h["note"], "type": h["type"] if h["type"] in rmk.TYPES else "unknown",
                     "identity": h["identity"] if h["identity"] in rmk.IDENTITIES else "unknown"}
            if h["kind"] == "group" and h.get("group"):
                gr, npp = h["group"], nm_per_px(geom)
                ang = (gr["ang"] + math.degrees(_turn(geom, own))) % 180
                tid = self.trk.group_add(x, y, max(gr["long"] / 2 / npp, 6), max(gr["wide"] / 2 / npp, 6), ang, gr["kind"], who,
                                         operator, count=gr.get("count"), **label)
            else:
                tid = self.trk.add(x, y, label["name"], label["note"], who, operator, label["type"], label["identity"])
            now = self.clock()
            hist = h["past"] + [{"from": h["from_name"], "to": self.a.site_name, "by": h["by"], "accepted_by": clean(who, 60),
                                 "t": int(time.time())}]
            with self.trk.lock:
                t = self.trk.tracks.get(tid) or self.trk.groups.get(tid)
                t["common"], t["handovers"] = h["common"], hist[-10:]
                e, n = t["e"], t["n"]
            self.trk.edit_extra(tid, who, "accepted from handover", f"from {h['from_name']} ({h['common']}), sent by {h['by'] or '-'}")
            base = self.base()
            b, dist = math.degrees(math.atan2(e, n)) % 360, math.hypot(e, n)
            lat, lon = offset_latlon(base[0], base[1], b, dist) if base else (None, None)
            h.update(state="accepted", tid=tid, done=now, accepted_by=who)
            self._clear(hid)
            self._queue(h["from"], {"type": "answer", "hid": hid, "result": "accepted", "by": clean(who, 60), "tid": tid,
                                    "lat": lat, "lon": lon, "pt": time.time()})
            self._changed()
            return tid

    def reject(self, hid, who="", reason=""):
        with self.lock:
            h = self.inc.get(hid)
            if not h or h["state"] != "expected":
                raise ValueError("That handover is no longer waiting")
            reason = clean(reason, 120)
            if not reason:
                raise ValueError("Give a reason")
            h.update(state="rejected", reason=reason, done=self.clock(), rejected_by=who)
            self._clear(hid)
            self.trk.note(who, f"handover of {h['name']} ({h['common']}) from {h['from_name']} rejected: {reason}")
            self._queue(h["from"], {"type": "answer", "hid": hid, "result": "rejected", "reason": reason, "by": clean(who, 60)})
            self._changed()

    # ---- alarms (shown and sounded with the track alarms)
    def _alarm(self, key, name, text):
        with self.trk.lock:
            self.trk.alarms = [al for al in self.trk.alarms if al["track"] != f"ho:{key}"]
            self.trk.alarms.append({"id": f"ho-{key}-{int(self.clock())}", "track": f"ho:{key}", "name": name, "kind": "handover",
                                    "text": text, "t": self.clock(), "active": True, "acked": False})
            self.trk.version += 1

    def _clear(self, key):
        with self.trk.lock:
            self.trk.alarms = [al for al in self.trk.alarms if al["track"] != f"ho:{key}"]
            self.trk.version += 1

    # ---- every few seconds
    def run(self):
        while not self.stop_event.wait(TICK_S):
            try:
                self.tick()
            except Exception as e:                    # never stop handing over because of one bad entry
                print(f"[!] Handover: {e}")

    def tick(self):
        if not self.a.ho_on:
            return
        now = self.clock()
        with self.lock:
            if now - self._status_t > STATUS_S:
                self._status_t = now
                for nb in self.sites():
                    if not nb.get("pending") and not any(m["to"] == nb["id"] for m in self.outbox):
                        self._queue(nb["id"], self._status_msg("status"))
        self._flush()
        with self.lock:
            for h in self.inc.values():
                if h["state"] == "expected" and now > h["deadline"]:
                    h.update(state="timeout", done=now)
                    self._alarm(h["hid"], h["name"], f"{h['name']} from {h['from_name']} was not found and accepted in time")
                    self._queue(h["from"], {"type": "answer", "hid": h["hid"], "result": "timeout",
                                            "reason": "not found and accepted in time"})
                    self.trk.note("", f"handover of {h['name']} ({h['common']}) from {h['from_name']} timed out")
                    self._changed()
            live = set(self.trk.tracks) | set(self.trk.groups)
            for h in self.out.values():
                if h["state"] in ("sending", "offered"):
                    if h["tid"] not in live:
                        self.cancel(h["hid"], "", "the track was dropped at the sending site")
                    elif now > h["deadline"]:
                        h.update(state="timeout", done=now)
                        nb = self.site(h["to"])
                        text = (f"{h['to_name']} did not answer for {h['name']} in time" if h.get("sent")
                                else f"Handover of {h['name']} to {h['to_name']} could not be sent - link down")
                        self._alarm(h["hid"], h["name"], text)
                        self.trk.edit_extra(h["tid"], "", "handover timeout", text, missing_ok=True)
                        self._changed()
                elif h["state"] == "accepted" and h["tid"] in live and not h.get("left"):
                    if self._left(h["tid"]):
                        h["left"] = now
                        try:
                            self.trk.drop(h["tid"], f"handover to {h['to_name']}")
                        except ValueError:
                            pass
                        self._changed()
            old = [k for d in (self.out, self.inc) for k, h in d.items() if h.get("done") and now - h["done"] > KEEP_DONE_S]
            for k in old:
                self.out.pop(k, None); self.inc.pop(k, None)

    def _left(self, tid):
        """After an accepted handover: the target has left this radar's range (or is lost)."""
        geom, own = self.trk._now_geom()
        with self.trk.lock:
            t = self.trk.tracks.get(tid) or self.trk.groups.get(tid)
            if not t or not geom:
                return False
            return t["state"] == "lost" or math.hypot(t["e"], t["n"]) > geom["range_nm"]

    # ---- what the screens show
    def suggest_out(self, tracks):
        """Tracks near the edge, heading into a neighbour's area: a handover is suggested."""
        out = []
        geom = self.g.geometry() if self.g.out_size[0] else None
        if not geom or not self.a.ho_on:
            return out
        busy = {h["tid"] for h in self.out.values() if h["state"] in ("sending", "offered", "accepted")}
        for d in tracks:
            if d["id"] in busy or d.get("lat") is None or not d.get("spd") or d.get("crs") is None or d["state"] != "tracking":
                continue
            if (d.get("dist") or 0) < EDGE * geom["range_nm"]:
                continue
            lat, lon = ahead(d["lat"], d["lon"], d["spd"], d["crs"], LOOK_MIN * 60)
            for nb in self.sites():
                p = self.peers.get(nb["id"]) or {}
                if nb.get("pending") or not nb.get("send") or p.get("lat") is None or not p.get("range_nm"):
                    continue
                if nm_between((p["lat"], p["lon"]), (lat, lon)) < p["range_nm"]:
                    out.append({"tid": d["id"], "name": d["name"], "to": nb["id"], "to_name": nb["name"],
                                "text": f"{d['name']} is near the edge and heading for {nb['name']} - hand it over?"})
                    break
        return out

    def screen(self, geom, own, tracks=None):
        """For the window and the web page: expected targets (on the picture), handovers sent, sites."""
        out = {"on": bool(self.a.ho_on), "incoming": [], "outgoing": [], "sites": [], "suggest": []}
        if not self.a.ho_on:
            return out
        npp = nm_per_px(geom) if geom else None
        with self.lock:
            for h in self.inc.values():
                d = {k: h.get(k) for k in ("hid", "common", "from_name", "kind", "name", "type", "identity", "note", "by",
                                           "state", "reason", "tid", "check")}
                d.update(spd=h.get("sog"), crs=h.get("cog"))
                d["left_s"] = round(h["deadline"] - self.clock()) if h["state"] == "expected" else None
                x = self.expected(h) if h["state"] == "expected" else None
                if x and npp:
                    px, py = en_to_px(x[0], x[1], geom, own)
                    d.update(x=round(px, 1), y=round(py, 1), r=round(max(x[2] / npp, 8), 1), sigma_nm=round(x[2], 2))
                    s = self.suggestion(h)
                    if s:
                        sx, sy = en_to_px(s[0], s[1], geom, own)
                        d.update(sx=round(sx, 1), sy=round(sy, 1))
                out["incoming"].append(d)
            for h in self.out.values():
                out["outgoing"].append({k: h.get(k) for k in ("hid", "tid", "common", "name", "to_name", "state", "reason",
                                                              "answer_by", "their_id", "wait", "check")})
            for nb in self.sites():
                p = self.peers.get(nb["id"]) or {}
                out["sites"].append({"id": nb["id"], "name": nb["name"] or p.get("name") or "(waiting for the other site)",
                                     "path": nb["path"], "send": nb["send"], "receive": nb["receive"], "pending": nb.get("pending", False),
                                     "link": p.get("link", ""), "error": p.get("error", ""), "clock_s": p.get("clock_s"),
                                     "seen": p.get("seen"), "range_nm": p.get("range_nm")})
        if tracks is not None:
            out["suggest"] = self.suggest_out(tracks)
        return out


def _num(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def _op(o):
    if not isinstance(o, dict):
        return None
    return {k: clean(o.get(k), 40) for k in ("rank", "name", "number")}


def _app():
    try:
        import radarlink_about as about
        return about.VERSION
    except ImportError:
        return ""


def site_text(s):
    """One line about a paired site, for the window."""
    if s["pending"]:
        return "invitation made - waiting for the other site to enter it"
    parts = [s["path"]]
    parts.append(("send" if s["send"] else "") + (" + " if s["send"] and s["receive"] else "") + ("receive" if s["receive"] else "") or "off")
    if s["link"] == "ok":
        parts.append("link OK")
    elif s["link"] == "down":
        parts.append("link down: " + s["error"])
    if s.get("clock_s") is not None and abs(s["clock_s"]) > CLOCK_WARN_S:
        parts.append(f"clock differs by {s['clock_s']:.0f} s")
    return ", ".join(parts)
