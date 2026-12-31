#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Replaceable AI: an `ai` folder beside RadarLink holds a model or a program that suggests targets.

The AI only suggests. An operator accepts (a normal track starts) or rejects each suggestion. Tracking never
depends on the AI: if it is missing, faulty or slow, RadarLink carries on and says so.

The folder has a settings file, ai.json (see docs/ai_guide.md):
  {"format": "radarlink-ai/1", "name": "...", "version": "...", "kind": "onnx" or "program", ...}

Nothing in the folder runs before an admin approved it at the radar PC. The approval is for the exact files: when
anything in the folder changes (except the `work` subfolder, where a program may write), the AI stops until it is
approved again.
"""
import base64, datetime, hashlib, json, math, os, queue, shlex, subprocess, sys, threading, time

import cv2
import numpy as np

FORMAT = "radarlink-ai/1"
MANIFEST = "ai.json"
WORK = "work"                       # the only place in the folder that may change after approval
KINDS = ("ship", "clutter", "land")
MAX_FILES, MAX_TARGETS = 2000, 500
KEEP_S = 30                         # a suggestion not repeated for this long goes away
REJECT_S, REJECT_NM = 300, 0.15     # a rejected suggestion is not shown again nearby for this long
NEAR_TRACK_PX = 10                  # a suggestion this close to a track is the track itself


class AIError(Exception):
    pass


# ---------------------------------------------------------------- folder and approval
def folder_hash(folder):
    """sha256 of every file in the folder (name and content), except the work folder -> (hex, files, bytes)."""
    h, n, size = hashlib.sha256(), 0, 0
    for root, dirs, files in os.walk(folder):
        rel = os.path.relpath(root, folder)
        if rel == ".":
            dirs[:] = sorted(d for d in dirs if d.lower() != WORK)
        else:
            dirs.sort()
        for name in sorted(files):
            p = os.path.join(root, name)
            n += 1
            if n > MAX_FILES:
                raise AIError(f"More than {MAX_FILES} files in the AI folder")
            h.update(os.path.relpath(p, folder).replace("\\", "/").lower().encode() + b"\0")
            with open(p, "rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
                    size += len(block)
            h.update(b"\0")
    return h.hexdigest(), n, size


def stamp(folder):
    """Quick sign of a change (names, sizes, times) - the hash is only computed again when this differs."""
    out = []
    for root, dirs, files in os.walk(folder):
        if os.path.relpath(root, folder) == ".":
            dirs[:] = [d for d in dirs if d.lower() != WORK]
        for name in files:
            try:
                st = os.stat(os.path.join(root, name))
                out.append((root, name, st.st_size, st.st_mtime_ns))
            except OSError:
                out.append((root, name, -1, -1))
    return hash(tuple(sorted(out)))


def read_manifest(folder):
    """The checked ai.json. Raises AIError with a plain message."""
    p = os.path.join(folder, MANIFEST)
    try:
        with open(p, encoding="utf-8") as f:
            m = json.load(f)
    except FileNotFoundError:
        raise AIError(f"No {MANIFEST} in the AI folder")
    except (OSError, ValueError) as e:
        raise AIError(f"{MANIFEST} could not be read: {e}")
    if not isinstance(m, dict) or m.get("format") != FORMAT:
        raise AIError(f"{MANIFEST} must say \"format\": \"{FORMAT}\"")
    name, version = str(m.get("name") or "").strip()[:40], str(m.get("version") or "").strip()[:20]
    if not name or not version:
        raise AIError(f"{MANIFEST} needs a name and a version")
    every = _num(m.get("every_s", 2), 0.2, 600, "every_s")
    timeout = _num(m.get("timeout_s", 10), 0.5, 120, "timeout_s")
    out = {"name": name, "version": version, "kind": m.get("kind"), "every_s": every, "timeout_s": timeout,
           "note": str(m.get("note") or "")[:200]}
    if m.get("kind") == "onnx":
        model = str(m.get("model") or "")
        if not model.lower().endswith(".onnx") or not _inside(folder, model):
            raise AIError("\"model\" must be an .onnx file in the AI folder")
        out.update(model=os.path.join(folder, model), input=_input_spec(m.get("input") or {}), output=_output_spec(m.get("output") or {}))
    elif m.get("kind") == "program":
        cmd = m.get("command")
        if isinstance(cmd, str):
            cmd = shlex.split(cmd, posix=False)
        if not isinstance(cmd, list) or not cmd or not all(isinstance(c, str) for c in cmd):
            raise AIError("\"command\" must be the program and its arguments, e.g. [\"detect.exe\", \"--fast\"]")
        out["command"] = cmd
    else:
        raise AIError("\"kind\" must be \"onnx\" or \"program\"")
    return out


def _num(v, lo, hi, what):
    try:
        v = float(v)
    except (TypeError, ValueError):
        v = float("nan")
    if not lo <= v <= hi:
        raise AIError(f"\"{what}\" must be between {lo} and {hi}")
    return v


def _inside(folder, rel):
    p = os.path.realpath(os.path.join(folder, rel))
    return p.startswith(os.path.realpath(folder) + os.sep) and os.path.isfile(p)


def _input_spec(s):
    try:
        w, h = int(s.get("width", 640)), int(s.get("height", 640))
        mean = [float(v) for v in s.get("mean", [0, 0, 0])]
        scale = float(s.get("scale", 1 / 255))
    except (TypeError, ValueError):
        raise AIError("\"input\": width, height, scale and mean must be numbers")
    if not (16 <= w <= 4096 and 16 <= h <= 4096) or len(mean) != 3:
        raise AIError("\"input\": width and height must be 16-4096, mean three numbers")
    colour = s.get("colour", "rgb")
    if colour not in ("rgb", "bgr", "gray"):
        raise AIError("\"input\": colour must be rgb, bgr or gray")
    return {"width": w, "height": h, "mean": mean, "scale": scale, "colour": colour, "letterbox": bool(s.get("letterbox", True))}


def _output_spec(s):
    box = s.get("box", "cxcywh")
    if box not in ("cxcywh", "xyxy"):
        raise AIError("\"output\": box must be cxcywh or xyxy")
    classes = s.get("classes", ["ship"])
    if not isinstance(classes, list) or not 1 <= len(classes) <= 100:
        raise AIError("\"output\": classes must be a list of names")
    classes = [c if c in KINDS else "other" for c in (str(c).lower() for c in classes)]
    try:
        obj = s.get("score_index")
        return {"box": box, "classes": classes, "score_index": None if obj is None else int(obj),
                "class_start": int(s.get("class_start", 4 if obj is None else 5)), "transpose": bool(s.get("transpose", False)),
                "normalized": bool(s.get("normalized", False)), "threshold": float(s.get("threshold", 0.3)),
                "nms": float(s.get("nms", 0.45))}
    except (TypeError, ValueError):
        raise AIError("\"output\": score_index, class_start, threshold and nms must be numbers")


# ---------------------------------------------------------------- engines
def clean_targets(raw, w, h):
    """Checked list of targets from an AI: x, y, w, h (picture pixels), sure 0-100, kind, track."""
    if not isinstance(raw, list):
        raise AIError("The AI answer has no list of targets")
    out = []
    for d in raw[:MAX_TARGETS]:
        try:
            x, y = float(d["x"]), float(d["y"])
            bw, bh = float(d.get("w", 10)), float(d.get("h", 10))
            sure = float(d.get("sure", 50))
        except (TypeError, ValueError, KeyError, AttributeError):
            raise AIError("Each target needs numbers x, y (and w, h, sure)")
        if not all(map(math.isfinite, (x, y, bw, bh, sure))):
            raise AIError("A target has a value that is not a number")
        if not (0 <= x < w and 0 <= y < h):
            continue
        kind = str(d.get("kind", "ship")).lower()
        track = d.get("track")
        out.append({"x": round(x, 1), "y": round(y, 1), "w": round(min(max(bw, 2), w), 1), "h": round(min(max(bh, 2), h), 1),
                    "sure": round(min(max(sure, 0), 100)), "kind": kind if kind in KINDS else "other",
                    "track": str(track)[:12] if track else None})
    return out


class OnnxEngine:
    """A model file, run by OpenCV."""

    def __init__(self, m):
        self.m = m
        try:
            self.net = cv2.dnn.readNetFromONNX(m["model"])
        except cv2.error as e:
            raise AIError(f"The model could not be loaded by RadarLink: {str(e).strip().splitlines()[-1][:200]}")

    def run(self, frame, info):
        i, o = self.m["input"], self.m["output"]
        H, W = frame.shape[:2]
        img = frame
        if i["colour"] == "gray":
            img = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        k, px, py = min(i["width"] / W, i["height"] / H), 0, 0
        if i["letterbox"]:
            nw, nh = round(W * k), round(H * k)
            canvas = np.zeros((i["height"], i["width"]) + img.shape[2:], np.uint8)
            px, py = (i["width"] - nw) // 2, (i["height"] - nh) // 2
            canvas[py:py + nh, px:px + nw] = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
            img, kx, ky = canvas, k, k
        else:
            img, kx, ky = cv2.resize(img, (i["width"], i["height"]), interpolation=cv2.INTER_AREA), i["width"] / W, i["height"] / H
        blob = cv2.dnn.blobFromImage(img, i["scale"], (i["width"], i["height"]), i["mean"][::-1] if i["colour"] == "rgb" else i["mean"],
                                     swapRB=i["colour"] == "rgb", crop=False)
        try:
            self.net.setInput(blob)
            out = self.net.forward()
        except cv2.error as e:
            raise AIError(f"The model failed: {str(e).strip().splitlines()[-1][:200]}")
        rows = np.asarray(out, np.float32)
        rows = rows.reshape(rows.shape[-2], rows.shape[-1]) if rows.ndim >= 2 else rows.reshape(1, -1)
        if o["transpose"]:
            rows = rows.T
        need = o["class_start"] + len(o["classes"])
        if rows.shape[1] < max(need, 4 if o["score_index"] is None else o["score_index"] + 1):
            raise AIError(f"The model gives {rows.shape[1]} numbers per row, {need} are needed by ai.json")
        cls = rows[:, o["class_start"]:need]
        best = cls.argmax(axis=1)
        sure = cls[np.arange(len(rows)), best] * (rows[:, o["score_index"]] if o["score_index"] is not None else 1)
        keep = np.nonzero(sure >= o["threshold"])[0]
        b = rows[keep, :4].astype(float)
        if o["normalized"]:
            b *= [i["width"], i["height"], i["width"], i["height"]]
        if o["box"] == "xyxy":
            b = np.column_stack(((b[:, 0] + b[:, 2]) / 2, (b[:, 1] + b[:, 3]) / 2, b[:, 2] - b[:, 0], b[:, 3] - b[:, 1]))
        b = np.column_stack(((b[:, 0] - px) / kx, (b[:, 1] - py) / ky, b[:, 2] / kx, b[:, 3] / ky))
        picked = cv2.dnn.NMSBoxes([[float(x - w / 2), float(y - h / 2), float(w), float(h)] for x, y, w, h in b],
                                  [float(sure[j]) for j in keep], o["threshold"], o["nms"]) if len(keep) else []
        return clean_targets([{"x": b[j][0], "y": b[j][1], "w": b[j][2], "h": b[j][3], "sure": 100 * float(sure[keep[j]]),
                               "kind": o["classes"][int(best[keep[j]])]} for j in np.array(picked).flatten()[:MAX_TARGETS]], W, H)

    def close(self):
        pass


class ProgramEngine:
    """The designer's own program, started from the AI folder. It talks with RadarLink through its standard input
    and output only (a pipe on this PC; nothing goes over the network):
      RadarLink sends  one line of JSON, then `bytes` bytes of picture (BGR, 8 bits, row after row)
      the program answers one line of JSON: {"format": "radarlink-ai/1", "targets": [...]}"""

    def __init__(self, m, folder):
        self.m, self.folder, self.p, self.answers = m, folder, None, queue.Queue()
        os.makedirs(os.path.join(folder, WORK), exist_ok=True)
        self.log_path = os.path.join(folder, WORK, "ai_log.txt")

    def _start(self):
        cmd = [example_command() if c == "{radarlink}" else c for c in self.m["command"]]
        cmd = [c for part in cmd for c in (part if isinstance(part, list) else [part])]
        exe = cmd[0]
        if not os.path.isabs(exe) and os.path.exists(os.path.join(self.folder, exe)):
            exe = os.path.join(self.folder, exe)
        log = open(self.log_path, "ab")
        try:
            self.p = subprocess.Popen([exe] + cmd[1:], cwd=self.folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                                      creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            raise AIError(f"The AI program could not start: {e}")
        finally:
            log.close()
        self.answers = queue.Queue()
        threading.Thread(target=self._read, args=(self.p, self.answers), daemon=True).start()

    @staticmethod
    def _read(p, q):
        for line in p.stdout:
            line = line.strip()
            if line.startswith(b"{"):                              # anything else the program prints is ignored
                q.put(line)
        q.put(None)

    def run(self, frame, info):
        if self.p is None or self.p.poll() is not None:
            self._start()
        H, W = frame.shape[:2]
        data = np.ascontiguousarray(frame).tobytes()
        head = dict(info, format=FORMAT, width=W, height=H, encoding="bgr8", bytes=len(data))
        p, msg = self.p, json.dumps(head, separators=(",", ":")).encode() + b"\n"

        def send():                                    # in its own thread: a program that does not read cannot hold us
            try:
                p.stdin.write(msg)
                p.stdin.write(data)
                p.stdin.flush()
            except (OSError, ValueError):
                pass
        threading.Thread(target=send, daemon=True).start()
        try:
            line = self.answers.get(timeout=self.m["timeout_s"])
        except queue.Empty:
            self.close()
            raise AIError(f"The AI program gave no answer within {self.m['timeout_s']:g} s - it was restarted")
        if line is None:
            self.close()
            raise AIError("The AI program stopped. See work/ai_log.txt in the AI folder")
        try:
            ans = json.loads(line)
        except ValueError:
            raise AIError("The AI program's answer is not JSON")
        if not isinstance(ans, dict) or ans.get("format") != FORMAT:
            raise AIError(f"The AI program's answer must say \"format\": \"{FORMAT}\"")
        if ans.get("error"):
            raise AIError(f"The AI program says: {str(ans['error'])[:200]}")
        return clean_targets(ans.get("targets"), W, H)

    def close(self):
        p, self.p = self.p, None
        if p and p.poll() is None:
            try:
                p.kill()
                p.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                pass


def make_engine(m, folder):
    return OnnxEngine(m) if m["kind"] == "onnx" else ProgramEngine(m, folder)


def picture_info(t, geom, own, tracks):
    """What RadarLink tells the AI besides the picture."""
    return {"t": round(t, 3), "geometry": {k: geom.get(k) for k in ("cx", "cy", "r", "range_nm", "orientation", "north_corr")} if geom else None,
            "own": own or {}, "tracks": [{"id": t["id"], "x": t["x"], "y": t["y"], "state": t["state"]} for t in tracks or []]}


# ---------------------------------------------------------------- live running
class Runner(threading.Thread):
    """Runs the approved AI on the live picture now and then, and keeps its suggestions."""

    def __init__(self, grabber, args, folder):
        super().__init__(daemon=True)
        self.g, self.a, self.folder = grabber, args, folder
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.state, self.text = "off", "The AI is off"
        self.manifest, self.engine, self.hash, self._stamp = None, None, None, None
        self.suggestions = {}           # id -> suggestion (e, n in NM, picture size, sure, kind)
        self.rejected = []              # (time, e, n)
        self.next_no, self.version = 1, 0
        self.last_ms, self.runs, self.fails = None, 0, 0
        self.check_t = 0.0

    # ---- approval
    def approved(self):
        """Is the folder exactly what the admin approved? Sets the state and the message."""
        appr = getattr(self.a, "ai_approved", None) or {}
        if not os.path.isfile(os.path.join(self.folder, MANIFEST)):
            return self._set("missing", f"No AI in {self.folder}")
        now = time.time()
        if self.hash is None or now - self.check_t > 10:
            self.check_t = now
            s = stamp(self.folder)
            if s != self._stamp:
                try:
                    h = folder_hash(self.folder)[0]
                except (OSError, AIError) as e:
                    return self._set("error", f"The AI folder could not be read: {e}")
                if h != self.hash:
                    self._unload()
                self._stamp, self.hash = s, h
        if appr.get("hash") != self.hash:
            return self._set("unapproved", "The AI files are new or changed. An admin must approve them at the radar PC (AI tab)."
                             if appr else "An admin must approve the AI at the radar PC (AI tab) before it runs.")
        return True

    def _set(self, state, text):
        with self.lock:
            if (state, text) != (self.state, self.text):
                self.state, self.text = state, text
                self.version += 1
            if state not in ("running", "slow"):
                self.suggestions.clear()
        return False

    def _unload(self):
        if self.engine:
            self.engine.close()
        self.engine = self.manifest = None

    # ---- running
    def run(self):
        while not self.stop_event.is_set():
            wait = 2.0
            try:
                wait = self.step()
            except Exception as e:                               # never take RadarLink down
                self.fails += 1
                self._unload()
                self._set("error", f"The AI failed: {e}"[:300])
                wait = min(60, 5 * self.fails)
            self.stop_event.wait(wait)
        self._unload()

    def step(self):
        if not getattr(self.a, "ai_on", False):
            self._unload()
            self._set("off", "The AI is off")
            return 1.0
        if not self.approved():
            return 2.0
        if not self.manifest:
            try:
                self.manifest = read_manifest(self.folder)
                self.engine = make_engine(self.manifest, self.folder)
            except AIError as e:
                self._unload()
                self.fails += 1
                self._set("error", str(e))
                return min(60, 5 * self.fails)
        m = self.manifest
        frame, t = self.g.clean_frame, self.g.last_frame_time
        if frame is None or not t or time.time() - t > 10 or not self.g.out_size[0]:
            self._set("waiting", "The AI waits for a radar picture")
            return 1.0
        geom = self.g.geometry()
        own = self.g.hub.state.snapshot_targets()[1] if getattr(self.g, "hub", None) else {}
        tracks = self.g.track_list(trail=False)
        t0 = time.perf_counter()
        try:
            found = self.engine.run(frame.copy(), picture_info(t, geom, own, tracks))
        except AIError as e:
            self.fails += 1
            self._set("error", str(e))
            return min(60, m["every_s"] + 5 * self.fails)
        ms = (time.perf_counter() - t0) * 1000
        self.fails, self.runs, self.last_ms = 0, self.runs + 1, round(ms)
        slow = ms > 1000 * m["timeout_s"]
        self.keep(found, geom, own, tracks, t)
        self._set("slow" if slow else "running", f"{m['name']} {m['version']}: {ms:.0f} ms" + (" - slower than its time limit" if slow else ""))
        return max(m["every_s"], 2 * ms / 1000)

    def keep(self, found, geom, own, tracks, t):
        """New suggestions replace the old ones near them. Tracks and rejected places are left out."""
        from radarlink_geo import px_to_en, nm_per_px
        k = nm_per_px(geom) or 1.0
        now = time.time()
        with self.lock:
            self.rejected = [r for r in self.rejected if now - r[0] < REJECT_S]
            fresh = {}
            for d in found:
                if d["kind"] != "ship" or d["sure"] < getattr(self.a, "ai_min_sure", 50):
                    continue
                if d["track"] or any(math.hypot(tr["x"] - d["x"], tr["y"] - d["y"]) < max(NEAR_TRACK_PX, d["w"] / 2) for tr in tracks):
                    continue
                e, n = px_to_en(d["x"], d["y"], geom, own)
                if any(math.hypot(e - re, n - rn) < REJECT_NM for _, re, rn in self.rejected):
                    continue
                old = next((s for s in self.suggestions.values() if math.hypot(s["e"] - e, s["n"] - n) < max(0.05, d["w"] * k)), None)
                sid = old["id"] if old else f"A{self.next_no}"
                if not old:
                    self.next_no += 1
                fresh[sid] = {"id": sid, "e": e, "n": n, "w_nm": d["w"] * k, "h_nm": d["h"] * k, "sure": d["sure"], "t": now}
            for sid, s in self.suggestions.items():                 # not seen this time: kept a while, unless now tracked
                if sid not in fresh and now - s["t"] < KEEP_S and not self._tracked(s, tracks, geom, own):
                    fresh[sid] = s
            self.suggestions = fresh
            self.version += 1

    @staticmethod
    def _tracked(s, tracks, geom, own):
        from radarlink_geo import en_to_px, nm_per_px
        k = nm_per_px(geom) or 1.0
        x, y = en_to_px(s["e"], s["n"], geom, own)
        return any(math.hypot(tr["x"] - x, tr["y"] - y) < max(NEAR_TRACK_PX, s["w_nm"] / k / 2) for tr in tracks)

    def shown(self, geom, own, tracks=None):
        """Suggestions with their place and size on the picture now (not those a track has since been put on)."""
        from radarlink_geo import en_to_px, nm_per_px
        k = nm_per_px(geom)
        if not k:
            return []
        with self.lock:
            out = []
            for s in self.suggestions.values():
                if tracks and self._tracked(s, tracks, geom, own):
                    continue
                x, y = en_to_px(s["e"], s["n"], geom, own)
                out.append({"id": s["id"], "x": round(x, 1), "y": round(y, 1), "w": round(max(8, s["w_nm"] / k), 1),
                            "h": round(max(8, s["h_nm"] / k), 1), "sure": s["sure"]})
            return sorted(out, key=lambda d: int(d["id"][1:]))

    # ---- for the screens and the operator
    def status(self):
        with self.lock:
            m = self.manifest or {}
            return {"state": self.state, "text": self.text, "name": m.get("name"), "version": m.get("version"),
                    "ms": self.last_ms, "count": len(self.suggestions)}

    def take(self, sid):
        with self.lock:
            s = self.suggestions.pop(sid, None)
            if not s:
                raise ValueError("That AI suggestion is no longer there")
            self.version += 1
            return s, dict(name=(self.manifest or {}).get("name"), version=(self.manifest or {}).get("version"), sure=s["sure"])

    def reject(self, sid):
        s, who = self.take(sid)
        with self.lock:
            self.rejected.append((time.time(), s["e"], s["n"]))
        return s, who

    def stop(self):
        self.stop_event.set()


def ai_folder(here):
    return os.path.join(here, "ai")


# ---------------------------------------------------------------- recordings: test mode and training data
def recorded(rec_dir, t0, t1, keys=None):
    """Recorded pictures between t0 and t1 -> [(t, picture path, meta)], from the index files of each day.
    Encrypted recordings are opened with the keys."""
    import radarlink_record as rrec
    out = []
    try:
        days = sorted(d for d in os.listdir(rec_dir) if len(d) == 10 and os.path.isdir(os.path.join(rec_dir, d)))
    except OSError:
        return out
    for day in days:
        try:
            when = datetime.datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc).timestamp()
        except ValueError:
            continue
        if when > t1 or when + 86400 < t0:
            continue
        try:
            with open(os.path.join(rec_dir, day, "index.jsonl"), encoding="utf-8") as f:
                for line in f:
                    try:
                        m = json.loads(line)
                    except ValueError:
                        continue
                    if t0 <= m.get("t", 0) <= t1:
                        out.append((m["t"], os.path.join(rec_dir, day, m["f"]), rrec.open_meta(m, keys)))
        except OSError:
            continue
    return sorted(out, key=lambda r: r[0])


def load_picture(path, keys=None, strip=0):
    """The recorded radar picture without its credit strip."""
    import radarlink_record as rrec
    import radarlink_security as rsec
    try:
        with open(path, "rb") as f:
            data = rsec.read_data(f.read(), keys)               # ValueError: encrypted with an unknown key
    except OSError:
        return None
    return rrec.cut_image(cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR), int(strip or 0)) if data else None


def test_on_recordings(folder, rec_dir, t0, t1, min_sure=50, every=1, progress=None, stop=None, keys=None):
    """Run the AI in `folder` on recorded pictures. Live tracks are not touched.
    -> report dict and CSV text (one line per picture)."""
    m = read_manifest(folder)
    eng = make_engine(m, folder)
    rows, times, found_all, hit, missed, extra = [], [], 0, 0, 0, 0
    pics = recorded(rec_dir, t0, t1, keys)[::max(1, int(every))]
    try:
        for i, (t, path, meta) in enumerate(pics):
            if stop and stop():
                break
            img = load_picture(path, keys, meta.get("strip"))
            if img is None:
                continue
            tracks = [x for x in meta.get("tracks") or [] if x.get("state") == "tracking"]
            p0 = time.perf_counter()
            found = [d for d in eng.run(img, picture_info(t, meta.get("geom") or {}, meta.get("own"), tracks)) if d["kind"] == "ship" and d["sure"] >= min_sure]
            ms = (time.perf_counter() - p0) * 1000
            times.append(ms)
            near = lambda tr: any(math.hypot(tr["x"] - d["x"], tr["y"] - d["y"]) < max(NEAR_TRACK_PX, d["w"] / 2) for d in found)
            h = sum(1 for tr in tracks if near(tr))
            ex = sum(1 for d in found if not any(math.hypot(tr["x"] - d["x"], tr["y"] - d["y"]) < max(NEAR_TRACK_PX, d["w"] / 2) for tr in tracks))
            found_all, hit, missed, extra = found_all + len(found), hit + h, missed + len(tracks) - h, extra + ex
            rows.append([datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), os.path.basename(path),
                         len(tracks), h, len(tracks) - h, len(found), ex, round(ms)])
            if progress:
                progress(i + 1, len(pics))
    finally:
        eng.close()
    head = "time_utc,picture,tracks,found_by_ai,missed_by_ai,ai_suggestions,not_a_track,ms\n"
    csv_text = head + "".join(",".join(map(str, r)) + "\n" for r in rows)
    rep = {"name": m["name"], "version": m["version"], "pictures": len(rows), "tracks": hit + missed, "found": hit, "missed": missed,
           "suggestions": found_all, "not_a_track": extra, "ms_mean": round(float(np.mean(times))) if times else None,
           "ms_max": round(max(times)) if times else None}
    return rep, csv_text


def export_training(rec_dir, t0, t1, out_dir, every=1, progress=None, stop=None, min_val=70, min_sat=60, keys=None):
    """Recorded pictures with the operators' tracks, as training data in the common YOLO layout:
    images/<name>.png, labels/<name>.txt with "0 cx cy w h" (0..1), plus tracks.csv. Returns the number of pictures.
    Ships nobody marked are missing from it, so it must be checked by a person."""
    from radarlink_tracks import find_echoes
    os.makedirs(os.path.join(out_dir, "images"), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "labels"), exist_ok=True)
    n, lines = 0, ["picture,track,name,type,identity,x,y,w,h"]
    pics = recorded(rec_dir, t0, t1, keys)[::max(1, int(every))]
    for i, (t, path, meta) in enumerate(pics):
        if stop and stop():
            break
        tracks = [x for x in meta.get("tracks") or [] if x.get("state") == "tracking" and x.get("quality") in ("good", "weak")]
        if not tracks:
            continue
        img = load_picture(path, keys, meta.get("strip"))
        if img is None:
            continue
        H, W = img.shape[:2]
        name = datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y%m%d_%H%M%S_") + f"{int(t * 1000) % 1000:03d}"
        boxes = []
        for tr in tracks:
            es = find_echoes(img, tr["x"], tr["y"], 12, min_sat, min_val) or find_echoes(img, tr["x"], tr["y"], 12, 0, min_val)
            bw = bh = 12.0
            if es:
                bw = bh = max(6.0, 2.4 * math.sqrt(es[0][2] / math.pi))
            boxes.append((tr, bw, bh))
            lines.append(",".join(str(v).replace(",", " ") for v in (name, tr["id"], tr.get("name", ""), tr.get("type", ""), tr.get("identity", ""),
                                                                      round(tr["x"], 1), round(tr["y"], 1), round(bw, 1), round(bh, 1))))
        cv2.imwrite(os.path.join(out_dir, "images", name + ".png"), img)
        with open(os.path.join(out_dir, "labels", name + ".txt"), "w") as f:
            for tr, bw, bh in boxes:
                f.write(f"0 {tr['x'] / W:.6f} {tr['y'] / H:.6f} {bw / W:.6f} {bh / H:.6f}\n")
        n += 1
        if progress:
            progress(i + 1, len(pics))
    with open(os.path.join(out_dir, "tracks.csv"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(out_dir, "README.txt"), "w", encoding="utf-8") as f:
        f.write("RadarLink training data\n\nimages/ holds the recorded radar pictures, labels/ one line per tracked ship:\n"
                "class (0 = ship), centre x, centre y, width, height, as parts of the picture size.\n\n"
                "Only ships an operator tracked are labelled. Other ships on the pictures are missing.\n"
                "Check every picture by eye and add the missing ships before training.\n")
    return n


# ---------------------------------------------------------------- the supplied example
EXAMPLE = {"format": FORMAT, "name": "RadarLink example", "version": "1.0", "kind": "program", "command": ["{radarlink}", "--ai-example"],
           "every_s": 3, "timeout_s": 10,
           "note": "A simple example, not a trained AI: it suggests every steady round echo of ship size. Replace this folder with your own AI."}


def example_command():
    """How to start RadarLink's own example program (the exe itself, or Python with this file)."""
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, os.path.abspath(__file__)]


def write_example(folder):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, MANIFEST), "w", encoding="utf-8") as f:
        json.dump(EXAMPLE, f, indent=2)


def example_main():
    """The example AI program: reads pictures on standard input, answers on standard output."""
    inp, out = sys.stdin.buffer, sys.stdout.buffer
    seen = []                                            # echoes of the last pictures, to keep only steady ones
    while True:
        line = inp.readline()
        if not line:
            return
        try:
            head = json.loads(line)
            data = inp.read(int(head["bytes"]))
            img = np.frombuffer(data, np.uint8).reshape(int(head["height"]), int(head["width"]), 3)
            hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
            mask = ((hsv[..., 1] >= 60) & (hsv[..., 2] >= 70)).astype(np.uint8)
            n, _, st, cen = cv2.connectedComponentsWithStats(mask, connectivity=8)
            now = []
            for j in range(1, n):
                x, y, w, h, area = st[j]
                if 6 <= area <= 400 and max(w, h) <= 3 * min(w, h) + 2:
                    now.append((float(cen[j][0]), float(cen[j][1]), int(w), int(h), int(area)))
            seen = (seen + [now])[-3:]
            targets = []
            for x, y, w, h, area in now:
                times = sum(1 for old in seen[:-1] if any(math.hypot(x - a, y - b) < 15 for a, b, *_ in old))
                if times == len(seen) - 1:
                    targets.append({"x": x, "y": y, "w": w + 4, "h": h + 4, "sure": min(95, 40 + area // 2), "kind": "ship"})
            ans = {"format": FORMAT, "targets": targets}
        except Exception as e:                           # tell RadarLink, keep going
            ans = {"format": FORMAT, "error": str(e)[:200]}
        out.write(json.dumps(ans).encode() + b"\n")
        out.flush()


if __name__ == "__main__" and "--ai-example" in sys.argv:
    example_main()
