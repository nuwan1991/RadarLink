#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Continuous recording at the radar site, playback and clip export.

* One picture every 10 s to 30 min (INTERVALS; the picture as sent: capture area applied, no burn-in),
  few-colour PNG when on, else JPEG, with the credit strip (operator, time, credit) as a band below it.
  The index line says how high the band is ("strip"); the radar picture itself is not changed.
* With each picture: the time (UTC), picture geometry, own ship, radar targets, manual tracks and the
  operator on duty (null = nobody selected).
* Rolling storage: when the folder grows past the limit (default 5 GB) the oldest pictures go.
* Stored pictures, playback, snapshots and exported clips all carry the credit strip. Pictures stored by
  versions before 2.2.2 have none; it is added when they are shown or saved.

Layout:  <folder>/<YYYY-MM-DD UTC>/<HHMMSS>.png|.jpg  +  index.jsonl (one JSON line per picture)
"""
import base64, bisect, datetime, json, os, shutil, tempfile, threading, time

import cv2
import numpy as np

import radarlink_about as about
import radarlink_operators as rops
import radarlink_palette as rpal
import radarlink_security as rsec

INTERVALS = (10, 30, 60, 120, 300, 600, 900, 1800)          # seconds between pictures


def interval_text(s):
    return f"{s} seconds" if s < 60 else "1 minute" if s == 60 else f"{s // 60} minutes"
MAX_EXPORT_FRAMES = 3000
EXPORT_FORMATS = ("mp4", "gif")


def local_dt(t, tz_h):
    return datetime.datetime.fromtimestamp(t, datetime.timezone(datetime.timedelta(minutes=round(tz_h * 60))))


# ---------------------------------------------------------------- credit strip
def with_note(when, black):
    """The time in the strip; says so when part of the radar picture is blacked out."""
    return f"{when}  |  Area blacked out" if black else when


def _text_w(text, fs):
    return cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, fs, 1)[0][0]


def strip_lines(when, operator, n):
    """The strip text on n lines (operator "" = leave it out)."""
    if n == 1:
        return ["  |  ".join(x for x in (operator, when, about.CREDIT) if x)]
    if n == 2:
        return ["  |  ".join(x for x in (operator, when) if x), about.CREDIT]
    return [operator, when, about.CREDIT]


def strip_layout(w, texts):
    """(number of lines, text size) that fits every (when, operator) in texts on a picture w pixels wide."""
    best = max(0.35, min(0.7, w / 1600))
    for n in (1, 2, 3):
        lines = [x for t in texts for x in strip_lines(*t, n)]
        fs = best
        low = 0.4 if n < 3 else 0.2                                    # more lines before tiny text
        while fs > low and max(_text_w(x, fs) for x in lines) > w - 8:
            fs -= 0.02
        if n == 3 or max(_text_w(x, fs) for x in lines) <= w - 8:
            return n, fs


def credit(frame, when="", operator="", layout=None):
    """Picture with the credit strip added as a band below it (never covers the radar picture).
    layout = strip_layout() of a whole clip, so all its pictures get the same height."""
    h, w = frame.shape[:2]
    n, fs = layout or strip_layout(w, [(when, operator)])
    (_, tht), base = cv2.getTextSize("Ag", cv2.FONT_HERSHEY_SIMPLEX, fs, 1)
    pad = max(3, int(5 * fs / 0.5))
    step = tht + base + pad
    band = (n * step + pad + 1) // 2 * 2                                # even height for video codecs
    img = np.zeros((h + band, w, 3), np.uint8)
    img[:h] = frame
    img[h:] = (24, 32, 24)
    for i, text in enumerate(strip_lines(when, operator, n)):
        cv2.putText(img, text, (max(4, w - _text_w(text, fs) - 8), h + pad + i * step + tht),
                    cv2.FONT_HERSHEY_SIMPLEX, fs, (225, 240, 225), 1, cv2.LINE_AA)
    return img


def credited_jpeg(frame, when="", quality=90, operator=""):
    ok, buf = cv2.imencode(".jpg", credit(frame, when, operator), [cv2.IMWRITE_JPEG_QUALITY, quality])
    return buf.tobytes() if ok else None


def add_strip(data, when="", operator="", frame=None, quality=90):
    """Encoded picture with the credit strip -> (bytes, height of the strip). The radar picture in a few-colour
    PNG stays exact. frame: the picture a JPEG was made from, so that it is not compressed twice."""
    few = rpal.read(data) if data[:4] == b"\x89PNG" else None
    if few:
        idx, colours = few
        h, w = idx.shape
        band = cv2.cvtColor(credit(np.zeros((h, w, 3), np.uint8), when, operator)[h:], cv2.COLOR_BGR2GRAY)
        light = [0.11 * b + 0.59 * g + 0.3 * r for b, g, r in colours]
        if max(light) < 120 and len(colours) < 256:            # no colour the text can be read in
            colours.append((225, 240, 225)); light.append(236)
        if min(light) > 60 and len(colours) < 256:
            colours.append((0, 0, 0)); light.append(0)
        part = np.where(band > 120, light.index(max(light)), light.index(min(light))).astype(np.uint8)
        return rpal.Palette(colours).write(np.vstack([idx, part])), band.shape[0]
    if frame is None:
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("The recorded picture could not be read")
    pic = credit(frame, when, operator)
    png = data[:4] == b"\x89PNG"
    ok, buf = cv2.imencode(".png" if png else ".jpg", pic, [] if png else [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("The picture could not be written")
    return buf.tobytes(), pic.shape[0] - frame.shape[0]


def cut_strip(data, strip):
    """Encoded picture without its credit strip (strip = its height; 0 = there is none)."""
    if not strip:
        return data
    few = rpal.read(data) if data[:4] == b"\x89PNG" else None
    if few:
        return rpal.Palette(few[1]).write(few[0][:-strip])
    img = cut_image(cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR), strip)
    if img is None:
        return data
    png = data[:4] == b"\x89PNG"
    return cv2.imencode(".png" if png else ".jpg", img, [] if png else [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes()


def cut_image(img, strip):
    return img[:-strip].copy() if img is not None and strip and 0 < strip < img.shape[0] else img


# ---------------------------------------------------------------- encryption (optional)
OPEN_FIELDS = ("t", "f", "n")                   # kept readable in an encrypted index: the time and the file


def seal_meta(meta, key):
    """Index line of an encrypted recording: time and file readable, everything else encrypted."""
    rest = {k: v for k, v in meta.items() if k not in OPEN_FIELDS}
    out = {k: meta[k] for k in OPEN_FIELDS}
    out["x"] = base64.b64encode(rsec.encrypt(key, json.dumps(rest, separators=(",", ":")).encode())).decode()
    return out


def open_meta(m, keys):
    """An index line with its encrypted part opened; {"locked": "..."} added when no key fits."""
    if "x" not in m:
        return m
    out = {k: v for k, v in m.items() if k != "x"}
    try:
        out.update(json.loads(rsec.read_data(base64.b64decode(m["x"]), keys)))
    except (ValueError, TypeError) as e:
        out["locked"] = str(e)
    return out


def open_picture(data, keys):
    """Picture bytes, decrypted if needed. Raises ValueError with a plain message when no key fits."""
    return rsec.read_data(data, keys) if data else data


def rec_keys(a):
    return getattr(a, "rec_keys", None) or []


# ---------------------------------------------------------------- recorder
class Recorder(threading.Thread):
    """Samples the grabber's latest picture every rec_interval seconds into a rolling folder."""

    def __init__(self, grabber, args, folder):
        super().__init__(daemon=True)
        self.g, self.a, self.folder = grabber, args, folder
        self.lock = threading.Lock()
        self.times, self.files, self.sizes = [], [], []     # sorted by time; files relative to folder
        self.total = 0
        self.error = ""
        self.last_t = 0.0
        self.stop_event = threading.Event()
        self._meta_cache = (None, {})                         # (day folder, {file: meta})
        self.scan()

    # ---- catalogue
    def scan(self):
        items = []
        try:
            days = sorted(d for d in os.listdir(self.folder) if len(d) == 10 and d[4] == "-")
        except OSError:
            days = []
        for d in days:
            p = os.path.join(self.folder, d, "index.jsonl")
            try:
                with open(p, encoding="utf-8") as f:
                    for line in f:
                        try:
                            m = json.loads(line)
                        except ValueError:
                            continue
                        rel = f"{d}/{m['f']}"
                        if os.path.exists(os.path.join(self.folder, rel)):
                            items.append((m["t"], rel, m.get("n", 0)))
            except OSError:
                continue
        items.sort()
        with self.lock:
            self.times = [i[0] for i in items]
            self.files = [i[1] for i in items]
            self.sizes = [i[2] for i in items]
            self.total = sum(self.sizes)

    def stop(self):
        self.stop_event.set()

    def run(self):
        done = None                                             # (interval, slot on the clock) already recorded
        while not self.stop_event.wait(0.25):                  # short waits: a new setting applies at once
            a = self.a
            if not a.rec_on:
                done = None
                continue
            iv = a.rec_interval if a.rec_interval in INTERVALS else 30
            slot = (iv, int(time.time()) // iv)                # on the clock: 10:00, 10:05, 10:10 ...
            if slot == done:
                continue
            try:
                if self.sample():                              # no signal: tries again until this slot ends
                    done = slot
                self.error = ""
            except OSError as e:
                done = slot
                self.error = f"Recording error: {e}"
                print(f"[!] {self.error}")

    def sample(self):
        g, a = self.g, self.a
        with g.cond:                                            # all of the same moment
            data = g.png if (a.png_on and g.png) else g.clean_jpeg
            t, frame = g.last_frame_time, g.clean_frame
        if not data or not t or time.time() - t > 10 or t == self.last_t:
            return False                                        # no signal: leave a gap
        self.last_t = t
        duty = rops.duty_of(a)
        try:
            black = g.blacked()
            data, strip = add_strip(data, with_note(self.time_text(t), black), rops.strip_text(duty), frame, a.quality)
        except (ValueError, cv2.error) as e:                    # never without the credit
            raise OSError(f"the credit line could not be added ({e})")
        hub = g.hub
        targets, own = hub.state.snapshot_targets() if hub else ([], {})
        d = datetime.datetime.fromtimestamp(t, datetime.timezone.utc)
        day = d.strftime("%Y-%m-%d")
        ext = "png" if data[:4] == b"\x89PNG" else "jpg"
        name = d.strftime("%H%M%S") + f"{int(t * 1000) % 1000:03d}.{ext}"
        folder = os.path.join(self.folder, day)
        os.makedirs(folder, exist_ok=True)
        key = rec_keys(a)[0] if a.rec_encrypt and rec_keys(a) else None
        with open(os.path.join(folder, name), "wb") as f:
            f.write(rsec.encrypt(key, data) if key else data)
        w, h = g.out_size
        meta = {"t": round(t, 3), "f": name, "n": len(data), "w": w, "h": h, "strip": strip, **({"black": True} if black else {}),
                "geom": g.geometry() if w else None, "own": own, "targets": targets,
                "tracks": g.track_list(trail=False) if getattr(g, "tracker", None) else [],
                "marks": g.marks(trail=False) if getattr(g, "tracker", None) else {},
                "operator": duty}
        with open(os.path.join(folder, "index.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(seal_meta(meta, key) if key else meta, separators=(",", ":")) + "\n")
        with self.lock:
            i = bisect.bisect(self.times, meta["t"])
            self.times.insert(i, meta["t"]); self.files.insert(i, f"{day}/{name}"); self.sizes.insert(i, len(data))
            self.total += len(data)
        self.trim()
        return True

    def trim(self):
        """Delete the oldest pictures until the folder is within the size limit."""
        limit = self.a.rec_max_gb * 1024 ** 3
        removed_days = set()
        while True:
            with self.lock:
                if self.total <= limit or len(self.times) <= 1:
                    break
                rel, n = self.files.pop(0), self.sizes.pop(0)
                self.times.pop(0)
                self.total -= n
            try:
                os.remove(os.path.join(self.folder, rel))
            except OSError:
                pass
            removed_days.add(rel.split("/")[0])
        for day in removed_days:                                # drop emptied day folders
            p = os.path.join(self.folder, day)
            try:
                if not any(n != "index.jsonl" for n in os.listdir(p)):
                    shutil.rmtree(p, ignore_errors=True)
            except OSError:
                pass

    # ---- queries
    def status(self):
        a = self.a
        with self.lock:
            n, total = len(self.times), self.total
            oldest = self.times[0] if n else None
            newest = self.times[-1] if n else None
        limit = a.rec_max_gb * 1024 ** 3
        avg = total / n if n else 0
        iv = a.rec_interval if a.rec_interval in INTERVALS else 30
        covers = (limit / avg * iv / 86400) if avg else None
        return {"on": bool(a.rec_on), "interval": iv, "count": n, "bytes": total, "max_bytes": int(limit),
                "used_pct": round(100 * total / limit, 1) if limit else 0,
                "oldest": oldest, "newest": newest, "avg_kb": round(avg / 1024, 1),
                "covers_days": round(covers, 1) if covers else None, "error": self.error,
                "oldest_local": local_dt(oldest, a.tz_offset_h).strftime("%Y-%m-%d %H:%M:%S") if oldest else None,
                "newest_local": local_dt(newest, a.tz_offset_h).strftime("%Y-%m-%d %H:%M:%S") if newest else None,
                "tz_label": a.tz_label}

    def days(self):
        """Recorded days in local time: [{day, count, first, last}]."""
        out = {}
        tz = self.a.tz_offset_h
        with self.lock:
            times = list(self.times)
        for t in times:
            d = local_dt(t, tz).strftime("%Y-%m-%d")
            e = out.setdefault(d, {"day": d, "count": 0, "first": t, "last": t})
            e["count"] += 1; e["last"] = t
        return list(out.values())

    def list(self, t0, t1):
        with self.lock:
            i, j = bisect.bisect_left(self.times, t0), bisect.bisect_right(self.times, t1)
            return list(self.times[i:j])

    def day_list(self, day):
        d = datetime.datetime.strptime(day, "%Y-%m-%d").replace(
            tzinfo=datetime.timezone(datetime.timedelta(minutes=round(self.a.tz_offset_h * 60))))
        t0 = d.timestamp()
        return self.list(t0, t0 + 86400 - 0.001)

    def find(self, t):
        """Nearest recorded picture to time t -> (t, absolute path) or None."""
        with self.lock:
            if not self.times:
                return None
            i = bisect.bisect_left(self.times, t)
            if i == len(self.times) or (i > 0 and t - self.times[i - 1] < self.times[i] - t):
                i -= 1
            return self.times[i], os.path.join(self.folder, self.files[i])

    def meta(self, t):
        hit = self.find(t)
        if not hit:
            return None
        path = hit[1]
        day, name = os.path.basename(os.path.dirname(path)), os.path.basename(path)
        if self._meta_cache[0] != day or name not in self._meta_cache[1]:      # other day, or recorded since
            cache = {}
            try:
                with open(os.path.join(self.folder, day, "index.jsonl"), encoding="utf-8") as f:
                    for line in f:
                        try:
                            m = json.loads(line); cache[m["f"]] = m
                        except ValueError:
                            pass
            except OSError:
                pass
            self._meta_cache = (day, cache)
        m = self._meta_cache[1].get(name)
        return open_meta(m, rec_keys(self.a)) if m else m

    def picture(self, t):
        hit = self.find(t)
        if not hit:
            return None, None
        try:
            with open(hit[1], "rb") as f:
                data = f.read()
        except OSError:
            return None, None
        return hit[0], open_picture(data, rec_keys(self.a))          # ValueError when encrypted with an unknown key

    def when(self, t):
        return with_note(self.time_text(t), (self.meta(t) or {}).get("black"))

    def time_text(self, t):
        return (local_dt(t, self.a.tz_offset_h).strftime("%Y-%m-%d %H:%M:%S ") + (self.a.tz_label or "")).strip()

    def strip(self, t):
        return int((self.meta(t) or {}).get("strip") or 0)

    def image(self, t):
        """The radar picture alone, for drawing labels, clips and the AI -> (t, picture) or (None, None)."""
        t, data = self.picture(t)
        if not data:
            return None, None
        return t, cut_image(cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR), self.strip(t))

    def clean(self, t):
        """Encoded picture without the strip, for the OceanEye interface."""
        t, data = self.picture(t)
        return (t, cut_strip(data, self.strip(t))) if data else (None, None)

    def credited(self, t, operators=True):
        """Encoded picture with the strip. operators False: without the name of the operator."""
        t, data = self.picture(t)
        if not data:
            return None, None
        strip = self.strip(t)
        if strip and operators:
            return t, data                                      # as stored
        return t, add_strip(cut_strip(data, strip), self.when(t), self.operator_text(t) if operators else "")[0]

    def operator_text(self, t):
        """Strip text for the operator recorded at time t ("" for recordings made before operators were saved)."""
        m = self.meta(t)
        return rops.strip_text(m["operator"]) if m and "operator" in m else ""

    # ---- export
    def export(self, t0, t1, fmt="mp4", fps=5.0, operators=True):
        """Clip of the recorded pictures between t0 and t1 with the credit strip -> (bytes, mime, ext, first time)."""
        if fmt not in EXPORT_FORMATS:
            raise ValueError("Format must be mp4 or gif")
        times = self.list(t0, t1)
        if not times:
            raise ValueError("No recorded pictures in that time window")
        if len(times) > MAX_EXPORT_FRAMES:
            raise ValueError(f"Too many pictures ({len(times)}); choose a shorter window "
                             f"(up to {MAX_EXPORT_FRAMES})")
        fps = min(max(float(fps), 0.5), 30.0)
        size = None
        frames, texts = [], []
        locked = None
        for t in times:
            try:
                _, img = self.image(t)
            except ValueError as e:
                locked, img = str(e), None
            if img is None:
                continue
            if size is None:
                size = (img.shape[1] // 2 * 2, img.shape[0] // 2 * 2)   # even size for video codecs
            if (img.shape[1], img.shape[0]) != size:
                img = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
            frames.append(img)
            texts.append((self.when(t), self.operator_text(t) if operators else ""))
        if not frames:
            raise ValueError(locked or "The recorded pictures could not be read")
        layout = strip_layout(size[0], set(texts))
        frames = [credit(f, *x, layout) for f, x in zip(frames, texts)]
        if fmt == "gif":
            return gif_bytes(frames, fps), "image/gif", "gif", times[0]
        fd, path = tempfile.mkstemp(suffix=".mp4")
        os.close(fd)
        try:
            fh, fw = frames[0].shape[:2]                            # includes the credit band
            vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (fw, fh))
            if not vw.isOpened():
                raise ValueError("MP4 export is not available on this PC")
            for f in frames:
                vw.write(f)
            vw.release()
            with open(path, "rb") as f:
                return f.read(), "video/mp4", "mp4", times[0]
        finally:
            try:
                os.remove(path)
            except OSError:
                pass


def gif_bytes(frames, fps):
    """Animated GIF (needs Pillow)."""
    try:
        from PIL import Image
    except ImportError:
        raise ValueError("GIF export needs Pillow (python -m pip install pillow); use MP4 instead")
    import io
    k = min(1.0, 800 / frames[0].shape[1])                     # GIFs are large: at most 800 px wide
    if k < 1:
        frames = [cv2.resize(f, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) for f in frames]
    imgs = [Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB)).quantize(colors=128) for f in frames]
    buf = io.BytesIO()
    imgs[0].save(buf, "GIF", save_all=True, append_images=imgs[1:], duration=int(1000 / fps), loop=0)
    return buf.getvalue()
