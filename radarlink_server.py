#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""
RadarLink - radar picture capture & IP streaming server.

Captures the radar video (USB capture card, appears as a camera) with OpenCV and serves:
  /                  live web viewer (overlay, data boxes, outside colour)
  /stream            MJPEG live stream (browser, VLC, OpenCV); ?clean=1 = no timestamp/overlay burn-in
                     every part carries X-Timestamp (unix) and X-Capture-UTC headers
  /stream?fmt=png    few-colour PNG stream (web live view; see radarlink_palette.py)
  /snapshot          latest picture with the credit strip (?clean=1, ?fmt=png;
                     ?raw=1 = full capture picture without credit, for the area editor;
                     administrator only)
  /playback          recording playback page      /api/rec/status, /api/rec/days, /api/rec/list?day=
  /api/rec/meta?t=   targets etc. stored with a recorded picture
  /rec/frame?t=      recorded picture with its credit strip (&credit=1 = as a download)
  /rec/export?from=&to=&fmt=mp4|gif&fps=   clip of recorded pictures with the credit strip
  /status            JSON status
  /settings          web settings page          /api/settings (GET / POST JSON)
  /about             about & help page          /about/photo.png
  /control           remote control page        /api/control (GET / POST JSON)
  /api/site          site + picture geometry for OceanEye (JSON)
  /api/overlay       targets projected onto the picture + geometry (JSON)
  /api/boxes, /box/<id>.png   data boxes, re-sent only when they change
  /oe/v1/...         OceanEye interface (versioned; access key required) - see radarlink_oceaneye.py
                     and docs/oceaneye_api.md
  /api/tracks        manual tracks (GET; alarms only if sending them to OceanEye is on)
                     POST {action: add|move|edit|confirm|drop|silence, ...} - logged-in operators only
  /api/targets, /api/nmea, /nmea/raw   radar serial data (radarlink_serial.py)
"""
import argparse, datetime, ipaddress, json, os, re, socket, ssl, sys, threading, time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np

import radarlink_files as rfiles
import radarlink_about as about
import radarlink_addr as raddr
import radarlink_accounts as racc
import radarlink_handover as rho
import radarlink_live as rlive
import radarlink_control as rctl
import radarlink_oceaneye as roe
import radarlink_operators as rops
import radarlink_overlay as ov
import radarlink_palette as rpal
import radarlink_record as rrec
import radarlink_relay as rrel
import radarlink_security as rsec
import radarlink_release as rrelease
import radarlink_serial as rser
import radarlink_sources as rsrc
import radarlink_tls as rtls
import radarlink_ai as rai
import radarlink_marks as rmk
import radarlink_tracks as rtrk
import radarlink_vcam as vcam
import radarlink_web as web

HERE = rfiles.HERE


def utc_iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def local_time(t, a):
    """Time in the configured zone (default Sri Lanka, UTC+05:30), e.g. '2026-12-10 11:34:05', with the label if one is set."""
    tz = datetime.timezone(datetime.timedelta(minutes=round(a.tz_offset_h * 60)))
    return (datetime.datetime.fromtimestamp(t, tz).strftime("%Y-%m-%d %H:%M:%S ") + (a.tz_label or "")).rstrip()


class Grabber(threading.Thread):
    """Continuously reads the picture source (capture card, or this PC's screen); auto-reconnects on failure."""

    def __init__(self, args):
        super().__init__(daemon=True)
        self.a = args
        self.lock = threading.Lock()
        self.cond = threading.Condition(self.lock)
        self.jpeg = None
        self.clean_jpeg = None     # without timestamp/overlay burn-in (only differs when one is on)
        self.frame_id = 0
        self.connected = False
        self.last_frame_time = 0.0
        self.fps = 0.0
        self.frame = None          # latest processed frame (for local preview)
        self.clean_frame = None    # latest sent picture without burn-in (virtual camera "sent")
        self.full_frame = None     # clean_frame before areas are blacked out, for the tracker only; None = the same
        self._notes = (None, [])
        self.png = None            # latest few-colour PNG (when enabled)
        self._pal = None           # (palette list, Palette)
        self.raw = None            # latest full capture frame (area editor, virtual camera)
        self.raw_time = 0.0
        self.out_size = (0, 0)
        self.resolution = (0, 0)
        self.boxes = ov.BoxWatcher()
        self.hub = None            # SerialHub, for overlay burn-in and RSD
        self.tracker = None        # manual tracks (radarlink_tracks.Tracker)
        self.spots = {}            # where the labels were on the last picture
        self.ai = None             # the replaceable AI (radarlink_ai.Runner)
        self.still = rsrc.StillWatch()
        self.problem = ""          # why there is no picture, in plain words (screen sources)
        self.other_radar = False   # another source was chosen: the last picture must not stay
        self.stop_event = threading.Event()
        self.reopen_event = threading.Event()   # set to re-open the device with new settings

    def reopen(self):
        self.reopen_event.set()

    def stop(self):
        self.stop_event.set()
        with self.cond:
            self.cond.notify_all()

    def source(self):
        """The named picture source in use; None = the capture card number of the settings."""
        return rsrc.find(self.a.sources, self.a.source)

    def frozen(self):
        """Seconds since the picture last changed when that is too long (the administrator sets the limit), else 0."""
        a = self.a
        if not a.frozen_on or not self.connected or time.time() - self.last_frame_time > 5:
            return 0
        s = self.still.seconds()
        return int(s) if s >= a.frozen_s else 0

    def blank(self):
        """No picture, as at the start."""
        with self.cond:
            self.frame = self.clean_frame = self.full_frame = self.raw = self.jpeg = self.clean_jpeg = self.png = None
            self.out_size, self.last_frame_time = (0, 0), 0.0
            self.frame_id += 1
            self.cond.notify_all()

    def open(self):
        src = self.source()
        if src and src["kind"] in rsrc.SCREEN:
            return rsrc.ScreenCap(src, lambda: max(self.a.fps, self.a.vcam_fps if self.a.vcam_on else 0))
        backend = cv2.CAP_ANY
        if sys.platform.startswith("win"):
            backend = cv2.CAP_DSHOW
        elif sys.platform.startswith("linux"):
            backend = cv2.CAP_V4L2
        cap = cv2.VideoCapture(self.a.device, backend)
        if self.a.width and self.a.height:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.a.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.a.height)
        if self.a.mjpg:
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def geometry(self):
        return effective_geometry(self.a, self.hub, *self.out_size)

    def process(self, frame):
        """Full capture frame -> (picture to send, burned picture or None)."""
        a = self.a
        self.boxes.update(frame, a.boxes, a.box_threshold)
        out = ov.apply_area(frame, a)
        if a.scale != 1.0:
            out = cv2.resize(out, None, fx=a.scale, fy=a.scale, interpolation=cv2.INTER_AREA)
        elif np.may_share_memory(out, frame):
            out = frame.copy() if out is frame else out.copy()
        self.out_size = (out.shape[1], out.shape[0])
        full = None
        if self.blacked():
            full, out = out, rtrk.black_out(out.copy(), a.ignore_areas, *self.geom_own())
        self._full_next = full
        burned = None
        if a.timestamp or a.burn_overlay or a.burn_boxes:
            burned = out.copy()
            if a.timestamp:
                ts = local_time(time.time(), a)
                fs = max(0.4, out.shape[1] / 1100)
                ov.outlined(burned, ts, (8, out.shape[0] - 8), fs, (255, 255, 255))
            if a.burn_boxes:
                ov.burn_boxes(burned, self.boxes.images())
            if a.burn_overlay and self.hub:
                targets, own = self.hub.state.snapshot_targets()
                ov.draw_overlay(burned, targets, own, self.geometry(), a)
            if a.burn_overlay and self.tracker:
                rmk.draw_marks(burned, self.track_list(), self.marks(), a.label_fields, self.spots)
        return out, burned

    def blacked(self):
        """True when the administrator has an area blacked out."""
        return any(x.get("black") for x in self.a.ignore_areas)

    def geom_own(self):
        return self.geometry(), (self.hub.state.snapshot_targets()[1] if self.hub else {})

    def raw_out(self):
        """The full capture picture for users, with the same areas blacked out."""
        raw = self.raw
        if raw is None or not self.blacked():
            return raw
        if not self.out_size[0]:
            return None
        return rtrk.black_out(raw.copy(), self.a.ignore_areas, *self.geom_own(), 1.0 / (self.a.scale or 1.0), *ov.area_origin(self.a))

    def black_notes(self):
        """Places in the sent picture for the note "Area blacked out"."""
        if not self.blacked() or not self.out_size[0]:
            return []
        geom, own = self.geom_own()
        key = repr((self.a.ignore_areas, geom, rtrk._turn(geom, own)))
        if self._notes[0] != key:
            self._notes = (key, rtrk.black_notes(self.a.ignore_areas, geom, own))
        return self._notes[1]

    def snapshot_frame(self, labels, shown=None):
        """The picture for a snapshot: with everything that is drawn on the display, or the radar picture only.
        The live picture of the viewers is not changed. shown: the label fields, when the screen has its own choice."""
        frame = self.clean_frame
        if frame is None or not labels:
            return frame
        out = frame.copy()
        if self.hub:
            targets, own = self.hub.state.snapshot_targets()
            if targets:
                ov.draw_overlay(out, targets, own, self.geometry(), self.a, steady=True)
        if self.tracker:
            rmk.draw_marks(out, self.track_list(), self.marks(), self.a.label_fields if shown is None else shown, dict(self.spots), steady=True)
        return out

    def track_list(self, trail=True):
        """Manual tracks with bearing, distance, course, speed, CPA and position."""
        if not self.tracker:
            return []
        own = self.hub.state.snapshot_targets()[1] if self.hub else {}
        return self.tracker.snapshot(own=own, site=(self.a.site_lat, self.a.site_lon), trail=trail)[0]

    def marks(self, trail=True):
        """Groups, places and guard zones: {"groups": [], "places": [], "zones": []}."""
        if not self.tracker:
            return {"groups": [], "places": [], "zones": []}
        own = self.hub.state.snapshot_targets()[1] if self.hub else {}
        return self.tracker.marks_out(own=own, site=(self.a.site_lat, self.a.site_lon), trail=trail)

    def ai_out(self, geom=None):
        """State of the AI and its suggestions on the picture now."""
        if not self.ai:
            return {"state": "off", "text": "", "suggestions": []}
        own = self.hub.state.snapshot_targets()[1] if self.hub else {}
        geom = geom or (self.geometry() if self.out_size[0] else None)
        return dict(self.ai.status(), suggestions=self.ai.shown(geom, own, self.track_list(trail=False)) if geom and self.a.ai_on else [])

    def ai_accept(self, sid, who, operator=None):
        """The operator accepts an AI suggestion: a normal track starts on it. Returns the track id."""
        s, info = self.ai.take(sid)
        own = self.hub.state.snapshot_targets()[1] if self.hub else {}
        x, y = rtrk.en_to_px(s["e"], s["n"], self.geometry(), own)
        try:
            return self.tracker.add(x, y, who=who, operator=operator, ai=info)
        except ValueError:
            with self.ai.lock:                               # still there for another try
                self.ai.suggestions[sid] = s
            raise

    def ai_reject(self, sid, who):
        s, info = self.ai.reject(sid)
        self.tracker.ai_rejected(sid, s["e"], s["n"], who, f"AI {info['name']} {info['version']} ({info['sure']} %)")

    def palette(self, frame):
        """Palette for the PNG picture; learned from the picture when empty (first use / re-learn)."""
        a = self.a
        if not a.png_palette:
            a.png_palette = rpal.Palette(rpal.learn(frame, a.png_colours)).hex()
            print(f"[+] Learned {len(a.png_palette)} picture colours for PNG")
            try:
                save_config(a)
            except OSError:
                pass
        if self._pal is None or self._pal[0] != a.png_palette:
            self._pal = (list(a.png_palette), rpal.Palette(rpal.from_hex(a.png_palette)))
        return self._pal[1]

    def run(self):
        interval = 1.0 / self.a.fps
        while not self.stop_event.is_set():
            if self.a.source_busy:                            # the settings of another source are being put in place
                time.sleep(0.02); continue
            self.reopen_event.clear()
            self.still.reset()
            if self.other_radar:
                self.other_radar = False
                self.blank()
            src = self.source()
            what = f"picture source '{src['name']}'" if src else f"capture device {self.a.device}"
            cap = self.open()
            self.problem = getattr(cap, "error", "")
            if not cap.isOpened():
                print(f"[!] Cannot open {what}, retrying in 3s. {self.problem}")
                cap.release()
                self.connected = False
                self.reopen_event.wait(3)
                continue
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            print(f"[+] {what[0].upper() + what[1:]} opened at {w}x{h}")
            self.connected = True
            self.resolution = (w, h)
            fails, lost, t_prev, last_sent = 0, 0.0, time.time(), 0.0
            while not self.stop_event.is_set():
                if self.reopen_event.is_set():
                    print("[+] Re-opening the picture source with new settings")
                    break
                ok, frame = cap.read()
                if not ok or frame is None:
                    fails += 1
                    self.problem = getattr(cap, "error", "")
                    lost = time.time() if fails == 1 else lost
                    if fails > 30 or self.problem and time.time() - lost > 2:      # a closed window is known at once
                        print("[!] Lost video signal, reconnecting...")
                        break
                    time.sleep(0.05)
                    continue
                fails = 0
                now = time.time()
                self.raw, self.raw_time = frame, now      # every frame (virtual camera)
                if now - last_sent < interval:
                    continue  # keep draining the buffer, but throttle output
                last_sent = now
                interval = 1.0 / max(self.a.fps, 0.1)   # settings may change live
                try:
                    out, burned = self.process(frame)
                except cv2.error as e:
                    print(f"[!] Processing error: {e}")
                    continue
                if self.reopen_event.is_set():
                    continue                              # may be a mix of two sources
                self.still.look(self._full_next if self._full_next is not None else out)
                q = [cv2.IMWRITE_JPEG_QUALITY, self.a.quality]
                ok, buf = cv2.imencode(".jpg", burned if burned is not None else out, q)
                if not ok:
                    continue
                data = buf.tobytes()
                png = None
                if self.a.png_on:
                    try:
                        png = self.palette(out).png(out)
                    except (ValueError, cv2.error) as e:
                        print(f"[!] PNG error: {e}")
                clean = data
                if burned is not None:
                    ok2, buf2 = cv2.imencode(".jpg", out, q)
                    clean = buf2.tobytes() if ok2 else data
                with self.cond:
                    self.jpeg, self.clean_jpeg, self.png = data, clean, png
                    self.frame = burned if burned is not None else out
                    self.clean_frame, self.full_frame = out, self._full_next
                    self.frame_id += 1
                    dt = now - t_prev
                    self.fps = 0.9 * self.fps + 0.1 * (1.0 / dt if dt > 0 else 0)
                    self.last_frame_time = now
                    t_prev = now
                    self.cond.notify_all()
            cap.release()
            self.connected = False
            if not self.reopen_event.is_set():
                self.stop_event.wait(1)

    def wait_frame(self, last_id, timeout=5.0, clean=False, png=False):
        """Latest picture: PNG if asked and available (else the clean JPEG), clean or burned JPEG."""
        with self.cond:
            self.cond.wait_for(lambda: self.frame_id != last_id, timeout=timeout)
            if png and self.png is not None:
                return self.frame_id, self.png, self.last_frame_time
            return self.frame_id, (self.clean_jpeg if clean or png else self.jpeg), self.last_frame_time


def effective_geometry(a, hub, out_w, out_h):
    """Picture geometry; range/orientation follow the radar's RSD when enabled and available."""
    g = ov.output_geometry(a, out_w, out_h)
    info = hub.state.radar_info() if (hub and a.rsd_auto) else {}
    if info:
        if info.get("range_nm"):
            g["range_nm"] = round(info["range_nm"], 4)
        if info.get("rotation"):
            g["orientation"] = info["rotation"]
        g["range_source"] = "RSD"
    return g


# ---------------------------------------------------------------- settings
# key: (type, min or choices or validator, max, effect)
# effect: live = applies at once, reopen = capture device re-opened, serial = serial port re-opened
ALERTS = ("off", "message", "full")                    # how alerts start on a screen: none, message only, message and sound
SPEC = {
    "device": (int, 0, 20, "reopen"), "width": (int, 160, 8192, "reopen"),
    "height": (int, 120, 8192, "reopen"), "mjpg": (bool, None, None, "reopen"),
    "fps": (float, 0.1, 30, "live"), "quality": (int, 10, 100, "live"),
    "scale": (float, 0.1, 1.0, "live"), "timestamp": (bool, None, None, "live"),
    "tz_offset_h": (float, -12, 14, "live"), "tz_label": (str, None, None, "live"),
    "area_mode": (str, ov.AREA_MODES, None, "live"),
    "crop_x": (int, 0, 8192, "live"), "crop_y": (int, 0, 8192, "live"),
    "crop_w": (int, 16, 8192, "live"), "crop_h": (int, 16, 8192, "live"),
    "circle_cx": (int, -8192, 8192, "live"), "circle_cy": (int, -8192, 8192, "live"),
    "circle_r": (int, 8, 8192, "live"),
    "boxes": (list, ov.validate_boxes, None, "live"), "box_threshold": (float, 0.5, 50, "live"),
    "range_nm": (float, 0.05, 120, "live"), "orientation": (str, ov.ORIENTATIONS, None, "live"),
    "north_corr": (float, -180, 180, "live"), "rsd_auto": (bool, None, None, "live"),
    "vector_min": (float, 0, 60, "live"), "cpa_nm": (float, 0, 20, "live"),
    "tcpa_min": (float, 0, 120, "live"), "labels": (bool, None, None, "live"),
    "burn_overlay": (bool, None, None, "live"), "burn_boxes": (bool, None, None, "live"),
    "png_on": (bool, None, None, "live"), "png_colours": (int, 2, 64, "live"),
    "png_palette": (list, rpal.validate_palette, None, "live"),
    "rec_on": (bool, None, None, "live"), "rec_interval": (int, 10, 1800, "live"),
    "rec_max_gb": (float, 0.5, 2000, "live"),
    "trk_min_sat": (int, 0, 255, "live"), "trk_min_val": (int, 0, 255, "live"),
    "trk_max_kn": (float, 5, 200, "live"), "trk_coast_s": (float, 5, 120, "live"),
    "trk_trail_min": (float, 0, 60, "live"), "ignore_areas": (list, rtrk.validate_areas, None, "live"), "label_fields": (list, rmk.validate_fields, None, "live"),
    "ai_on": (bool, None, None, "live"), "ai_min_sure": (int, 0, 100, "live"),
    "login_idle_min": (int, 5, 1440, "live"), "login_max_h": (int, 1, 168, "live"),
    "link_max": (str, rlive.LEVELS, None, "live"), "data_limit_gb": (float, 0, 100000, "live"),
    "ho_wait_min": (int, rho.WAITS[0], rho.WAITS[1], "live"),
    "alarms_to_oceaneye": (bool, None, None, "live"),
    "alert_pc": (str, ALERTS, None, "live"), "alert_oper": (str, ALERTS, None, "live"), "alert_view": (str, ALERTS, None, "live"),
    "frozen_on": (bool, None, None, "live"), "frozen_s": (int, 10, 3600, "live"),
    "site_name": (str, None, None, "live"), "site_lat": (float, -90, 90, "live"),
    "site_lon": (float, -180, 180, "live"),
    "serial_on": (bool, None, None, "serial"), "serial_port": (str, None, None, "serial"),
    "serial_baud": (int, 300, 921600, "serial"),
}

DEFAULTS = {
    "sources": [], "source": "", "source_busy": False, "frozen_on": True, "frozen_s": 60,       # radarlink_sources
    "area_mode": None, "circle": None, "boxes": [], "box_threshold": 3.0,
    "range_nm": 6.0, "orientation": "N", "north_corr": 0.0, "rsd_auto": True,
    "vector_min": 6.0, "cpa_nm": 0.5, "tcpa_min": 20.0, "labels": True,
    "burn_overlay": False, "burn_boxes": False, "operators": None,       # radarlink_operators.OperatorBook (window)
    "png_on": False, "png_colours": 16, "png_palette": [],
    "site_name": "Radar site", "site_lat": 0.0, "site_lon": 0.0,
    "serial_port": "", "serial_baud": 38400, "nmea_port": 10110, "config_path": None,
    "tz_offset_h": 5.5, "tz_label": "", "alert_pc": "off", "alert_oper": "off", "alert_view": "off",
    "rec_on": True, "rec_interval": 30, "rec_max_gb": 5.0, "rec_dir": None,
    "trk_min_sat": 60, "trk_min_val": 70, "trk_max_kn": 50.0, "trk_coast_s": 30.0, "trk_trail_min": 10.0,
    "ignore_areas": [], "label_fields": list(rmk.LABEL_DEFAULT), "ai_on": False, "ai_min_sure": 50, "ai_approved": {}, "ai_dir": None, "alarms_to_oceaneye": False, "tracks_path": None,
    "oe_on": True, "oe_keys": [], "site_id": None,
    "users": [], "https_on": False, "cert_path": None, "key_path": None,
    "login_idle_min": 30, "login_max_h": 12, "rec_encrypt": False, "rec_keys": [], "op_pin": False,
    "relay_on": False, "relay_host": "", "relay_port": 8700, "relay_key": "", "relay_fp": "",
    "relay_share": False, "link_max": "high", "data_limit_gb": 0.0,
    "ho_on": False, "ho_sites": [], "ho_wait_min": 15, "ho_url": "",
    # virtual camera (window only)
    "vcam_on": False, "vcam_source": "full", "vcam_fps": 10.0,
    # remote control (window only, never changed from the web)
    "control_on": False, "control_port": "", "control_baud": 9600, "control_bytesize": 8,
    "control_parity": "none", "control_stopbits": 1, "control_flow": "none",
    "control_line_ending": "CRLF", "control_commands": [], "control_password": "",
    "control_idle_min": 30.0,
}
CONTROL_KEYS = [k for k in DEFAULTS if k.startswith("control_") and k != "control_on"]


def init_args(a):
    """Fill in attributes the settings API relies on (CLI and GUI both call this)."""
    for k, v in DEFAULTS.items():
        if getattr(a, k, None) is None:
            setattr(a, k, json.loads(json.dumps(v)) if isinstance(v, (list, dict)) else v)
    if not getattr(a, "crop_box", None):
        a.crop_box = list(a.crop) if getattr(a, "crop", None) else [0, 0, 1024, 1024]
    if not a.area_mode:
        a.area_mode = "box" if getattr(a, "crop", None) else "full"
    if not a.circle:
        w, h = a.width or 1280, a.height or 1024
        a.circle = [w // 2, h // 2, max(16, min(w, h) // 2 - 4)]
    if not hasattr(a, "serial_on"):
        a.serial_on = bool(a.serial_port)
    a.boxes = ov.validate_boxes(a.boxes or [])
    try:
        a.sources = rsrc.validate(a.sources or [])
    except ValueError as e:
        print(f"[!] {e} - picture sources left out")
        a.sources = []
    if not rsrc.find(a.sources, a.source):
        a.source = ""
    try:
        a.ignore_areas = rtrk.validate_areas(a.ignore_areas or [])
    except ValueError as e:
        print(f"[!] {e} - ignore areas left out")
        a.ignore_areas = []
    try:
        a.label_fields = rmk.validate_fields(a.label_fields)
    except ValueError:
        a.label_fields = list(rmk.LABEL_DEFAULT)
    if not a.rec_dir:
        a.rec_dir = os.path.join(HERE, "recordings")
    if not a.ai_dir:
        a.ai_dir = rai.ai_folder(HERE)
    if not isinstance(a.ai_approved, dict):
        a.ai_approved = {}
    if not a.tracks_path:
        a.tracks_path = os.path.join(HERE, "tracks.json")
    if not a.site_id:
        a.site_id = roe.new_site_id()
    try:
        a.users = racc.validate_users(a.users or [])
    except ValueError as e:
        print(f"[!] {e} - user list ignored, login is OFF")
        a.users = []
    if not a.users and getattr(a, "user", None):                 # --user/--password on the command line
        a.users = [racc.make_user(a.user, a.password or "", "admin")]
    if not a.cert_path:
        a.cert_path = os.path.join(HERE, "certs", "radarlink.crt")
    if not a.key_path:
        a.key_path = os.path.join(HERE, "certs", "radarlink.key")
    try:
        a.ho_sites = rho.validate_sites(a.ho_sites or [])
    except ValueError as e:
        print(f"[!] {e} - handover sites ignored")
        a.ho_sites = []
    try:
        a.oe_keys = roe.validate_keys(a.oe_keys or [])
    except ValueError as e:
        print(f"[!] {e} - OceanEye keys ignored")
        a.oe_keys = []
    return a


def current_settings(a):
    x, y, w, h = a.crop_box
    cx, cy, r = a.circle
    return {"device": a.device, "width": a.width, "height": a.height, "mjpg": bool(a.mjpg),
            "fps": a.fps, "quality": a.quality, "scale": a.scale, "timestamp": bool(a.timestamp),
            "tz_offset_h": a.tz_offset_h, "tz_label": a.tz_label,
            "area_mode": a.area_mode, "crop_x": x, "crop_y": y, "crop_w": w, "crop_h": h,
            "circle_cx": cx, "circle_cy": cy, "circle_r": r,
            "boxes": a.boxes, "box_threshold": a.box_threshold,
            "range_nm": a.range_nm, "orientation": a.orientation, "north_corr": a.north_corr,
            "rsd_auto": bool(a.rsd_auto), "vector_min": a.vector_min, "cpa_nm": a.cpa_nm,
            "tcpa_min": a.tcpa_min, "labels": bool(a.labels),
            "burn_overlay": bool(a.burn_overlay), "burn_boxes": bool(a.burn_boxes),
            "png_on": bool(a.png_on), "png_colours": a.png_colours, "png_palette": a.png_palette,
            "rec_on": bool(a.rec_on), "rec_interval": a.rec_interval, "rec_max_gb": a.rec_max_gb,
            "trk_min_sat": a.trk_min_sat, "trk_min_val": a.trk_min_val, "trk_max_kn": a.trk_max_kn,
            "trk_coast_s": a.trk_coast_s, "trk_trail_min": a.trk_trail_min, "ignore_areas": a.ignore_areas, "label_fields": a.label_fields, "ai_on": a.ai_on, "ai_min_sure": a.ai_min_sure,
            "login_idle_min": a.login_idle_min, "login_max_h": a.login_max_h,
            "link_max": a.link_max, "data_limit_gb": a.data_limit_gb, "ho_wait_min": a.ho_wait_min,
            "alarms_to_oceaneye": bool(a.alarms_to_oceaneye), "frozen_on": bool(a.frozen_on), "frozen_s": a.frozen_s,
            "alert_pc": a.alert_pc, "alert_oper": a.alert_oper, "alert_view": a.alert_view,
            "site_name": a.site_name, "site_lat": a.site_lat, "site_lon": a.site_lon, "site_id": a.site_id,
            "serial_on": bool(a.serial_on), "serial_port": a.serial_port or "",
            "serial_baud": a.serial_baud}


def save_config(a):
    """Write changed settings into the GUI's radarlink_config.json, if one is in use."""
    if not a.config_path:
        return
    try:
        with open(a.config_path) as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    cfg.update(current_settings(a))
    if a.sources and not a.source_busy:            # changes of the picture settings belong to the source in use
        a.sources = rsrc.remember(a.sources, a.source, current_settings(a))
        cfg["sources"], cfg["source"] = a.sources, a.source
    cfg["crop_on"] = a.area_mode == "box"          # older versions read this
    if getattr(a, "ho_sites", None) is not None:   # a site paired while running; keys protected by Windows
        cfg["ho_sites"] = rsec.protect_cfg({"ho_sites": a.ho_sites})["ho_sites"]
    tmp = a.config_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, a.config_path)


def apply_settings(a, grabber, hub, stats, updates, who=None, addr=""):
    """Validate and apply a dict of settings. Returns the list of effects triggered.
    who: the person changing them (written to the security log; None = not logged, e.g. the range)."""
    clean = {}
    for k, v in updates.items():
        if k not in SPEC:
            raise ValueError(f"Unknown setting '{k}'")
        typ, lo, hi, _ = SPEC[k]
        try:
            if typ is bool:
                v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "on", "yes")
            elif typ is list:
                v = lo(v)
            elif typ is str:
                v = str(v).strip()[:200]
            else:
                v = typ(float(v)) if typ is int else typ(v)
        except (TypeError, ValueError, AttributeError) as e:
            raise ValueError(str(e) if typ is list else f"Invalid value for '{k}': {v!r}")
        if typ is str and isinstance(lo, tuple):
            if v not in lo:
                raise ValueError(f"'{k}' must be one of {', '.join(lo)}")
        elif typ in (int, float) and not lo <= v <= hi:
            raise ValueError(f"'{k}' must be between {lo} and {hi}")
        if k == "rec_interval" and v not in rrec.INTERVALS:
            raise ValueError("'rec_interval' must be one of " + ", ".join(map(str, rrec.INTERVALS)) + " seconds")
        clean[k] = v
    src = rsrc.find(a.sources, a.source)
    if src and src["kind"] in rsrc.SCREEN and not a.source_busy and any(k in clean and clean[k] != getattr(a, k) for k in ("device", "width", "height", "mjpg")):
        raise ValueError("The radar picture is taken from the screen of the radar PC. It can be changed only there (Capture tab).")
    picture_keys = ("png_colours", "device", "width", "height", "area_mode")
    if "png_palette" not in clean and any(k in clean and clean[k] != getattr(a, k) for k in picture_keys):
        clean["png_palette"] = []        # different picture or number of colours: learn the colours again
    effects = set()
    if a.operators and clean.get("device", a.device) != a.device:
        a.operators.log("capture device changed", f"device {a.device} to {clean['device']}")
    for k, v in clean.items():
        if k in ("crop_x", "crop_y", "crop_w", "crop_h"):
            a.crop_box["xywh".index(k[-1])] = v
        elif k in ("circle_cx", "circle_cy", "circle_r"):
            a.circle[("cx", "cy", "r").index(k[7:])] = v
        else:
            setattr(a, k, v)
        effects.add(SPEC[k][3])
    if "reopen" in effects:
        grabber.reopen()
    if "serial" in effects and hub:
        hub.restart(port=a.serial_port, baud=a.serial_baud, enabled=a.serial_on)
    stats["version"] = stats.get("version", 0) + 1
    save_config(a)
    if who is not None and stats.get("seclog"):
        stats["seclog"].add("settings changed", who, addr, settings_text(clean))
    return sorted(effects)


def select_source(a, grabber, hub, stats, sid, who=""):
    """Use another named picture source with its own circle, range, position ... Only from the window at the PC."""
    new = rsrc.find(a.sources, sid)
    if not new:
        raise ValueError("This picture source no longer exists")
    old, was = rsrc.find(a.sources, a.source), (a.site_lat, a.site_lon)
    a.sources = rsrc.remember(a.sources, a.source, current_settings(a))
    new = rsrc.find(a.sources, sid)
    a.source_busy = True
    try:
        apply_settings(a, grabber, hub, stats, dict(rsrc.select(new), png_palette=[]))
        a.source = sid
        grabber.other_radar = True
    finally:
        a.source_busy = False
        grabber.reopen()
    if grabber.tracker:
        grabber.tracker.other_radar(was, (a.site_lat, a.site_lon), who)
    save_config(a)
    if a.operators:
        a.operators.log("picture source changed", f"{old['name'] if old else 'capture device'} to {new['name']}")
    if stats.get("seclog"):
        stats["seclog"].add("picture source changed", who, "", new["name"])


def settings_text(changes):
    """Short text of changed settings for the security log (lists only by name)."""
    return ", ".join(f"{k}={v}" if not isinstance(v, (list, dict)) else k for k, v in sorted(changes.items()))[:300]


def set_range(a, grabber, hub, stats, nm, who=""):
    """The present range of the radar, entered by an operator (when the radar does not send it)."""
    if grabber.geometry().get("range_source") == "RSD":
        raise ValueError("The range comes from the radar itself")
    effects = apply_settings(a, grabber, hub, stats, {"range_nm": nm})
    if grabber.tracker:
        grabber.tracker.note(who, f"range set to {a.range_nm:g} NM")
    if a.operators:
        a.operators.log("range changed", f"{a.range_nm:g} NM, by {who}")
    return effects


def site_info(a, g, hub, stats):
    w, h = g.out_size
    return {"app": about.APP_NAME, "version": about.VERSION, "designer": about.DESIGNER,
            "copyright": about.COPYRIGHT_ASCII,
            "site": {"name": a.site_name, "lat": a.site_lat, "lon": a.site_lon},
            "stream": {"mjpeg": "/stream", "clean": "/stream?clean=1", "snapshot": "/snapshot",
                       "frame_time_header": "X-Timestamp"},
            "frame": {"width": w, "height": h, "connected": g.connected, "fps": round(g.fps, 2),
                      "utc": utc_iso(g.last_frame_time) if g.last_frame_time else None},
            "area_mode": a.area_mode, "outside": "black = no data",
            "geometry": g.geometry() if w else None,
            "serial": hub.status() if hub else {"enabled": False},
            "relay": stats["relay"].status() if stats.get("relay") else None,
            "program": rrelease.summary(rrelease.LAST_CHECK) if rrelease.LAST_CHECK else None,
            "tracks": "/api/tracks", "oceaneye_api": roe.PREFIX + "/info", "site_id": a.site_id,
            "recording": dict(stats["recorder"].status(), api={
                "days": "/api/rec/days", "list": "/api/rec/list?day=YYYY-MM-DD", "meta": "/api/rec/meta?t=",
                "frame": "/rec/frame?t=", "export": "/rec/export?from=&to=&fmt=mp4|gif&fps="})
            if stats.get("recorder") else None}


def make_handler(grabber, args, stats):
    seclog = stats.setdefault("seclog", rsec.SecurityLog.at(os.path.join(HERE, "security_log.csv")))
    sessions = stats.setdefault("sessions", rsec.Sessions())
    seen = {}                                                # (user, address) -> time the login was last logged

    def login_event(event, user, addr, detail):
        if event == "login" and detail == "password":         # programs (VLC, OceanEye) log in again and again
            key, now = (user, addr), time.time()
            if now - seen.get(key, 0) < 12 * 3600:
                return
            seen[key] = now
            if len(seen) > 1000:
                seen.clear()
        seclog.add(event, user, addr, "web sign-in" if detail == "page" else detail)
    accounts = stats.setdefault("accounts", racc.Authenticator(lambda: args.users, login_event))
    cookie = rsec.cookie_name(args.site_id)
    meter, live = stats.get("meter"), stats.get("live")
    live_seen = stats.setdefault("live_seen", {})            # live viewers (page id -> last seen)
    ho_bad = {}                                              # address -> times of refused handover messages
    own_nets = stats.setdefault("own_nets", local_nets())
    OPEN = {"name": "", "role": "admin", "open": True}       # login off: as before, anyone may do anything
                                                             # except tracks and remote control

    class H(BaseHTTPRequestHandler):
        server_version = f"RadarLink/{about.VERSION}"
        protocol_version = "HTTP/1.1"                        # connections are kept open: through the relay a new
                                                             # connection costs a new encrypted tunnel
        timeout = 60                                         # drop connections that stall (e.g. half-done HTTPS)
        who = OPEN

        def parse_request(self):
            self.who, self._cors, self._body = OPEN, False, b""   # nothing carries over to the next request
            return super().parse_request()

        def endless(self):
            """For answers with no length (live streams): the connection closes when they end."""
            self.send_header("Connection", "close")
            self.close_connection = True

        def setup(self):
            super().setup()
            if meter and (getattr(self.server, "via_relay", False) or is_remote(self.client_address[0], own_nets)):
                self.rfile = rlive.Counted(self.rfile, meter.add)      # data used outside the local network
                self.wfile = rlive.Counted(self.wfile, meter.add)

        def peer(self):
            """The viewer's address; through the relay's shared copy, the address the relay saw."""
            if getattr(self.server, "proxied", False) and getattr(self, "headers", None):
                xf = (self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
                if xf:
                    return xf[:64]
            return self.client_address[0]

        def secure(self):
            if getattr(self.server, "proxied", False):
                return bool(getattr(self, "headers", None)) and self.headers.get("X-Forwarded-Proto") == "https"
            return bool(getattr(self.server, "https", False))

        def remote(self):
            return getattr(self.server, "via_relay", False) or is_remote(self.peer(), own_nets)

        def handle(self):
            try:
                super().handle()
            except (ssl.SSLError, ConnectionError, TimeoutError, OSError):
                pass                                         # e.g. plain http:// sent to the HTTPS port

        def log_message(self, fmt, *a):
            if args.verbose:
                super().log_message(fmt, *a)

        def token(self, name=cookie):
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == name:
                    return v
            return None

        def browser_mode(self):
            """What is asking: "navigate" for a browser opening a page, another value for a page's own request, None for a program.
            Browsers send Sec-Fetch-Mode only over https and to localhost; over plain http the other headers tell."""
            mode = self.headers.get("Sec-Fetch-Mode")
            if mode or "Mozilla/" not in (self.headers.get("User-Agent") or ""):
                return mode
            if self.command == "GET" and "text/html" in (self.headers.get("Accept") or ""):
                return "navigate"
            return "cors" if self.headers.get("Referer") or self.headers.get("Origin") else None

        def check_auth(self):
            """Signed in by the sign-in page (cookie) or by a password with each request (VLC, programs)."""
            self.who = OPEN
            if not args.users:
                return True
            user, gone = sessions.get(self.token(), args.users, args.login_idle_min * 60, args.login_max_h * 3600)
            if user:
                self.who = user
                return True
            if gone == "timeout":
                seclog.add("signed out: time limit", "", self.peer())
            header, mode = self.headers.get("Authorization"), self.browser_mode()
            if mode and self.token(cookie + "_out"):             # signed out, but the browser still sends the password
                header = None
            user, why = accounts.login(header, self.peer()) if header else (None, "missing")
            if user:
                self.who = {"name": user["name"], "role": user["role"]}
                return True
            if why == "locked":
                self.send_json({"error": "Too many wrong passwords from this address - wait 5 minutes"}, 429)
                return False
            if mode == "navigate":                                # a page: to the sign-in page, then back
                self.send_response(303)
                self.send_header("Location", "/login?next=" + urllib.parse.quote(self.path, safe=""))
                self.send_header("Content-Length", "0")
                self.end_headers()
                return False
            if mode:                                              # a page's own request: the page goes to sign in
                self.send_json({"error": "Sign in again", "login": "/login"}, 401)
                return False
            body = b"Login needed"
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="RadarLink", charset="UTF-8"')
            self.send_header("Content-Type", "text/plain"); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
            return False

        def need(self, role, page=False):
            """True if the signed-in user has this role; otherwise answers 403."""
            if racc.allowed(self.who["role"], role):
                return True
            msg = f"Your account '{self.who['name']}' ({self.who['role']}) cannot do this - it needs the {role} role."
            if page:
                self.send_body(web.denied_page(msg), "text/html; charset=utf-8", 403)
            else:
                self.send_json({"error": msg}, 403)
            return False

        def duty(self):
            """Operator on duty at the radar PC, only for signed-in users."""
            return rops.duty_of(args) if args.users else None

        def tracks_out(self, tracks):
            return tracks if args.users else rops.hide(tracks)

        def marks_out(self, marks):
            return dict(marks, groups=self.tracks_out(marks.get("groups")))

        def history(self, tid):
            """History of the tracks for Excel. It names the operators, so only for signed-in operators."""
            if not args.users:
                self.send_json({"error": "The history names the operators - turn on 'Require sign-in' in the RadarLink window"}, 403); return
            if not self.need("operator") or not grabber.tracker:
                return
            name = rrec.local_dt(time.time(), args.tz_offset_h).strftime("track_history_%Y%m%d_%H%M%S.csv")
            self.send_file(grabber.tracker.history.export(tid), "text/csv; charset=utf-8", name)

        def operator(self):
            return bool(args.users) and racc.allowed(self.who["role"], "operator")

        def end_headers(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "same-origin")
            if getattr(self, "_cors", False):            # OceanEye may be a web page on another address
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Expose-Headers", "X-Timestamp, X-Capture-UTC")
            super().end_headers()

        def do_OPTIONS(self):
            if urllib.parse.urlsplit(self.path).path.startswith("/oe/"):
                self._cors = True
                self.send_response(204)
                self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "X-RadarLink-Key, Authorization")
                self.send_header("Access-Control-Max-Age", "600")
                self.send_header("Content-Length", "0")
                self.end_headers()
            else:
                self.send_error(405)

        def send_body(self, body, ctype, code=200, cache="no-cache"):
            if isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.end_headers(); self.wfile.write(body)

        def send_json(self, obj, code=200):
            self.send_body(json.dumps(obj), "application/json", code)

        def read_json(self):
            # JSON-only: browsers cannot send this cross-site without a CORS preflight,
            # which this server never approves, so other web pages cannot post here.
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                raise TypeError("Content-Type must be application/json")
            n = int(self.headers.get("Content-Length", 0))
            if n > 65536:
                raise ValueError("Request too large")
            data = json.loads(self._body or b"{}")
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object")
            return data

        # ---- sign in and out (pages)
        def sign_in(self):
            try:
                data = self.read_json()
            except (TypeError, ValueError) as e:
                self.send_json({"error": str(e)}, 400); return
            if not args.users:
                self.send_json({"ok": True}); return
            user, why = accounts.check(str(data.get("name", ""))[:64], str(data.get("password", ""))[:256],
                                       self.peer(), "page")
            if not user:
                self.send_json({"error": "Too many wrong passwords from this address - wait 5 minutes" if why == "locked"
                                else "Wrong user name or password"}, 429 if why == "locked" else 401); return
            tok = sessions.new(user, self.peer())
            body = json.dumps({"ok": True, "name": user["name"], "role": user["role"]}).encode()
            self.send_response(200)
            self.send_header("Set-Cookie", f"{cookie}={tok}; Path=/; HttpOnly; SameSite=Strict"
                                           + ("; Secure" if self.secure() else ""))
            self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers(); self.wfile.write(body)

        def sign_out(self):
            s = sessions.end(self.token())
            if s:
                seclog.add("log out", s["name"], self.peer())
            body = b'{"ok": true}'
            self.send_response(200)
            # a browser that was asked by the password box goes on sending it: not accepted until the browser is closed
            self.send_header("Set-Cookie", f"{cookie}_out=1; Path=/; HttpOnly; SameSite=Lax")
            self.send_header("Set-Cookie", f"{cookie}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")
            self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)

        # ---- POST
        def do_POST(self):
            path = urllib.parse.urlsplit(self.path).path
            try:                                             # read the whole body first, so the connection stays
                n = int(self.headers.get("Content-Length", 0))   # in step whatever the answer is
            except ValueError:
                n = -1
            if self.headers.get("Transfer-Encoding") or not 0 <= n <= 65536:
                self.close_connection = True
            elif n:
                self._body = self.rfile.read(n)
            if path == "/login":
                self.sign_in(); return
            if path == "/logout":
                self.sign_out(); return
            if path == "/api/handover":                        # another radar site; the pair key proves who it is
                self.handover_in(); return
            if not self.check_auth():
                return
            if path not in ("/api/settings", "/api/control", "/api/palette/learn", "/api/tracks"):
                self.send_error(404); return
            try:
                data = self.read_json()
            except TypeError as e:
                self.send_json({"error": str(e)}, 415); return
            except ValueError as e:
                self.send_json({"error": str(e)}, 400); return
            if path == "/api/tracks":
                self.post_tracks(data); return
            if path in ("/api/settings", "/api/palette/learn") and not self.need("admin"):
                return
            if path == "/api/palette/learn":
                args.png_palette = []                        # learned again from the next frame
                stats["version"] = stats.get("version", 0) + 1
                self.send_json({"ok": True}); return
            if path == "/api/settings":
                try:
                    effects = apply_settings(args, grabber, stats.get("hub"), stats, data, who=self.who["name"] or "web (login off)",
                                             addr=self.peer())
                except ValueError as e:
                    self.send_json({"error": str(e)}, 400); return
                self.send_json({"ok": True, "effects": effects, "settings": current_settings(args)})
            else:
                self.post_control(data)

        def post_tracks(self, data):
            trk = grabber.tracker
            if not trk:
                self.send_json({"error": "Tracking is not available"}, 404); return
            if not args.users:
                self.send_json({"error": "Only logged-in operators can change tracks - turn on "
                                         "'Require sign-in' in the RadarLink window"}, 403); return
            if not self.need("operator"):
                return
            who = f"{self.who['name']}@{self.peer().removeprefix('::ffff:')}"
            act = data.get("action")
            try:
                num = lambda k: float(data[k])
                if act == "add":
                    tid = trk.add(num("x"), num("y"), data.get("name", ""), data.get("note", ""), who,
                                  type=data.get("type"), identity=data.get("identity"))
                    self.send_json({"ok": True, "id": tid}); return
                if act == "ai_accept":
                    self.send_json({"ok": True, "id": grabber.ai_accept(str(data.get("id")), who)}); return
                if act == "ai_reject":
                    grabber.ai_reject(str(data.get("id")), who); self.send_json({"ok": True}); return
                if str(act).startswith("ho_") or act == "handover":
                    ho = stats.get("handover")
                    if not ho:
                        raise ValueError("Handover is not available")
                    if act == "handover":
                        self.send_json({"ok": True, "hid": ho.offer(str(data.get("id")), str(data.get("to")), who)}); return
                    if act == "ho_accept":
                        x = num("x") if data.get("x") is not None else None
                        y = num("y") if x is not None else None
                        self.send_json({"ok": True, "id": ho.accept(str(data.get("hid")), who, None, x, y)}); return
                    if act == "ho_reject":
                        ho.reject(str(data.get("hid")), who, str(data.get("reason") or "")); self.send_json({"ok": True}); return
                    if act == "ho_cancel":
                        ho.cancel(str(data.get("hid")), who); self.send_json({"ok": True}); return
                    raise ValueError("Unknown action")
                if act == "group":
                    label = {k: data[k] for k in ("name", "note", "type", "identity", "count") if data.get(k) is not None}
                    gid = trk.group_add(num("x"), num("y"), num("a"), num("b"), num("ang"), data.get("kind", "moving"), who, **label)
                    self.send_json({"ok": True, "id": gid}); return
                if act == "place":
                    self.send_json({"ok": True, "id": trk.place_add(num("x"), num("y"), data.get("name"), who)}); return
                if act == "zone":
                    pts = data["pts"]
                    if not isinstance(pts, list) or len(pts) > rmk.MAX_POINTS:
                        raise ValueError(f"An area needs 3 to {rmk.MAX_POINTS} points")
                    self.send_json({"ok": True, "id": trk.zone_add([(float(x), float(y)) for x, y in pts], name=data.get("name", ""),
                                                                   mode=data.get("mode", "enter"), who=who)}); return
                if act == "move":
                    trk.move(str(data.get("id")), num("x"), num("y"), who)
                elif act == "edit":
                    trk.edit(str(data.get("id")), data.get("name"), data.get("note"), who, data.get("type"),
                             data.get("identity"), data.get("count", False), data.get("kind"))
                elif act == "shape":
                    trk.group_shape(str(data.get("id")), num("x"), num("y"), num("a"), num("b"), num("ang"), who)
                elif act == "mark_edit":
                    trk.mark_edit(str(data.get("id")), who, data.get("name"), data.get("mode"), data.get("on"))
                elif act == "mark_drop":
                    trk.mark_drop(str(data.get("id")), who)
                elif act == "confirm":
                    trk.confirm(str(data.get("id")), who)
                elif act == "drop":
                    trk.drop(str(data.get("id")), who)
                elif act == "silence":
                    trk.silence(who)
                elif act == "range":
                    set_range(args, grabber, stats.get("hub"), stats, num("nm"), who)
                elif act == "range_ok":
                    trk.range_ok(who)
                else:
                    raise ValueError("Unknown action")
            except (KeyError, TypeError):
                self.send_json({"error": "Missing or invalid number"}, 400); return
            except ValueError as e:
                self.send_json({"error": str(e)}, 400); return
            self.send_json({"ok": True})

        def post_control(self, data):
            ctl = stats.get("control")
            if not args.users:
                self.send_json({"error": "Remote control needs the login to be turned on at the radar PC"}, 403); return
            if not self.need("operator"):
                return
            if not ctl or not ctl.is_open:
                self.send_json({"error": "Control port is not open on the radar PC"}, 409); return
            if not args.control_password:
                self.send_json({"error": "No control password is set on the radar PC"}, 403); return
            client = self.peer()
            if not rctl.check_password(data.get("password", ""), args.control_password):
                ctl.refused(client, self.who['name'], data.get("command", ""), "wrong control password")
                time.sleep(1)                                   # slow down guessing
                self.send_json({"error": "Wrong control password"}, 403); return
            try:
                payload = ctl.send_remote(str(data.get("command", "")), args.control_commands,
                                          client, self.who['name'], args.control_idle_min)
            except PermissionError as e:
                ctl.refused(client, self.who['name'], data.get("command", ""), str(e))
                self.send_json({"error": str(e)}, 403); return
            except ValueError as e:
                ctl.refused(client, self.who['name'], data.get("command", ""), str(e))
                self.send_json({"error": str(e)}, 400); return
            except RuntimeError as e:
                self.send_json({"error": str(e)}, 502); return
            self.send_json({"ok": True, "bytes": payload.hex(" ").upper()})

        # ---- GET
        def do_GET(self):
            u = urllib.parse.urlsplit(self.path)
            path, q = u.path, urllib.parse.parse_qs(u.query)
            if path.startswith("/oe/"):
                self.oceaneye(path, q); return
            if path == "/api/handover":
                self.send_json({"error": "POST only"}, 405); return
            if path == "/login":
                if not args.users:
                    self.send_response(303); self.send_header("Location", "/"); self.send_header("Content-Length", "0")
                    self.end_headers(); return
                self.send_body(web.login_page(args.site_name, self.secure()), "text/html; charset=utf-8")
                return
            if not self.check_auth():
                return
            hub = stats.get("hub")
            if path == "/":
                self.send_body(web.viewer(), "text/html; charset=utf-8")
            elif path == "/settings":
                if self.need("admin", page=True):
                    self.send_body(web.settings(), "text/html; charset=utf-8")
            elif path == "/about":
                self.send_body(web.about_page(), "text/html; charset=utf-8")
            elif path == "/about/photo.png":
                self.send_body(about.photo_png(), "image/png", cache="max-age=3600")
            elif path == "/control":
                if self.need("operator", page=True):
                    self.send_body(web.control(), "text/html; charset=utf-8")
            elif path == "/api/me":
                self.send_json({"login": bool(args.users), "name": self.who["name"], "role": self.who["role"],
                                "https": self.secure(), "session": bool(self.who.get("session")), "site": args.site_name,
                                "roles": list(racc.ROLES)})
            elif path == "/qr.png":                          # QR code of the address the viewer itself is using
                text = q.get("u", [""])[0]
                if not re.fullmatch(r"https?://[A-Za-z0-9.\-:\[\]]{1,120}/?", text):
                    self.send_error(400); return
                self.send_body(cv2.imencode(".png", raddr.qr(text))[1].tobytes(), "image/png")
            elif path == "/playback":
                self.send_body(web.playback(), "text/html; charset=utf-8")
            elif path.startswith("/api/rec/") or path.startswith("/rec/"):
                self.recording(path, q)
            elif path == "/api/control":
                ctl = stats.get("control")
                if not args.users:
                    self.send_json({"error": "Remote control needs the login to be turned on at the radar PC"}, 403); return
                if not self.need("operator"):
                    return
                st = ctl.status(args.control_idle_min) if ctl else {"open": False, "remote_enabled": False,
                                                                     "rx": [], "log": [], "error": ""}
                st["commands"] = [c["name"] for c in args.control_commands]
                self.send_json(st)
            elif path == "/api/settings":
                if not self.need("admin"):
                    return
                raw = grabber.raw
                self.send_json({"settings": current_settings(args), "auth": bool(args.users),
                                "raw_size": [raw.shape[1], raw.shape[0]] if raw is not None else None,
                                "serial": hub.status() if hub else {"available": False}})
            elif path == "/api/site":
                self.send_json(site_info(args, grabber, hub, stats))
            elif path == "/api/overlay":
                targets, own = hub.state.snapshot_targets() if hub else ([], {})
                w, h = grabber.out_size
                geom = grabber.geometry() if w else {"width": 1, "height": 1, "cx": 0, "cy": 0, "r": 0,
                                                     "range_nm": args.range_nm, "orientation": args.orientation,
                                                     "north_corr": args.north_corr, "range_source": "manual"}
                trk = grabber.tracker
                tracks, alarms = trk.snapshot(geom if w else None, own, (args.site_lat, args.site_lon)) if trk else ([], [])
                marks = grabber.marks()
                self.send_json({"area_mode": args.area_mode, "geom": geom, "labels": bool(args.labels),
                                "held": bool(trk and trk.held), "black": grabber.black_notes(), "marks": self.marks_out(marks), "ai": grabber.ai_out(geom if w else None), "label_fields": args.label_fields,
                                "png": bool(args.png_on), "link": self.link_info(),
                                "handover": stats["handover"].screen(geom, own, tracks) if stats.get("handover") and w else {"on": False},
                                "tracks": self.tracks_out(tracks), "alarms": alarms,
                                "duty": self.duty(), "login": bool(args.users),
                                "alert_start": args.alert_oper if self.operator() else args.alert_view,
                                "operator": self.operator(), "user": self.who["name"],
                                "points": ov.project(targets, own, geom, args) if w else [],
                                "targets": targets, "own": own,
                                "serial": hub.status() if hub else {"enabled": False}})
            elif path == "/api/tracks":
                trk = grabber.tracker
                own = hub.state.snapshot_targets()[1] if hub else {}
                tracks, alarms = trk.snapshot(None, own, (args.site_lat, args.site_lon)) if trk else ([], [])
                out = {"tracks": self.tracks_out(tracks), "groups": self.marks_out(grabber.marks())["groups"], "operator": self.duty(), "utc": utc_iso(time.time()), "site": args.site_name}
                if args.alarms_to_oceaneye:
                    out["alarms"] = alarms
                self.send_json(out)
            elif path == "/api/history.csv":
                self.history(q.get("id", [None])[0])
            elif path == "/api/boxes":
                try:
                    since = int(q.get("since", ["0"])[0]); wait = min(float(q.get("wait", ["0"])[0]), 25)
                except ValueError:
                    since, wait = 0, 0
                ver, items, ids = grabber.boxes.changes(since, wait)
                self.send_json({"version": ver, "boxes": items, "ids": ids})
            elif path.startswith("/box/") and path.endswith(".png"):
                png = grabber.boxes.png(path[5:-4])
                if png is None:
                    self.send_error(404); return
                self.send_body(png, "image/png", cache="max-age=86400")
            elif path == "/api/serial/ports":
                self.send_json({"ports": rser.list_ports()})
            elif path == "/api/targets":
                targets, own = hub.state.snapshot_targets() if hub else ([], {})
                self.send_json({"targets": targets, "own": own, "operator": self.duty(),
                                "serial": hub.status() if hub else {"enabled": False}})
            elif path == "/api/nmea":
                lines = hub.state.lines_since(0)[-100:] if hub else []
                self.send_json({"lines": [l for _, l in lines]})
            elif path == "/nmea/raw":
                self.nmea_raw(hub)
            elif path == "/snapshot":
                if q.get("raw") == ["1"]:
                    if not self.need("admin"):
                        return
                    raw = grabber.raw_out()
                    if raw is None:
                        self.send_error(503, "No frame yet"); return
                    ok, buf = cv2.imencode(".jpg", raw, [cv2.IMWRITE_JPEG_QUALITY, 85])
                    self.send_body(buf.tobytes(), "image/jpeg"); return
                want_png = q.get("fmt") == ["png"]
                if q.get("labels"):                              # as on the display, or only the radar picture
                    shown = [f for f in q["f"][0].split(",") if f in rmk.LABEL_FIELDS] if q.get("f") else None
                    frame = grabber.snapshot_frame(q["labels"] == ["1"], shown)
                else:
                    frame = grabber.clean_frame if (want_png or q.get("clean") == ["1"]) else grabber.frame
                t = grabber.last_frame_time
                if frame is None:
                    self.send_error(503, "No frame yet"); return
                pic = rrec.credit(frame, rrec.with_note(local_time(t, args), grabber.blacked()),      # every snapshot carries the credit
                                  rops.strip_text(self.duty()) if args.users else "")
                ok, buf = cv2.imencode(".png" if want_png else ".jpg", pic,
                                       [] if want_png else [cv2.IMWRITE_JPEG_QUALITY, 90])
                if not ok:
                    self.send_error(500); return
                body = buf.tobytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/png" if want_png else "image/jpeg")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-cache")
                self.send_header("X-Timestamp", f"{t:.3f}")
                self.end_headers(); self.wfile.write(body)
            elif path == "/status":
                t = grabber.last_frame_time
                self.send_json({
                    "connected": grabber.connected, "fps": grabber.fps,
                    "age_s": time.time() - t if t else -1, "clients": stats["clients"] + live_viewers(live_seen),
                    "utc": utc_iso(t)[11:19] + " UTC" if t else "", "frame_time": t,
                    "local": local_time(t, args) if t else "",
                    "jpeg_kb": round(len(grabber.clean_jpeg or b"") / 1024, 1),
                    "png_kb": round(len(grabber.png) / 1024, 1) if grabber.png else None,
                    "width": grabber.out_size[0], "height": grabber.out_size[1], "frozen_s": grabber.frozen(),
                })
            elif path == "/live":
                self.live(q)
            elif path == "/api/link":
                self.send_json(self.link_info())
            elif path == "/stream":
                self.stream(clean=q.get("clean") == ["1"], png=q.get("fmt") == ["png"])
            else:
                self.send_error(404)

        def handover_in(self):
            ho, now, ip = stats.get("handover"), time.time(), self.peer()
            bad = ho_bad.setdefault(ip, [])
            bad[:] = [t for t in bad if now - t < 60]
            if len(bad) >= 30:
                self.send_json({"error": "Too many refused messages - wait a minute"}, 429); return
            try:
                d = json.loads(self._body or b"{}")
                frm, to, data = str(d["from"]), str(d["to"]), d["data"]
            except (ValueError, KeyError, TypeError):
                bad.append(now); self.send_json({"error": "Bad message"}, 400); return
            if not ho or to != args.site_id:
                bad.append(now); self.send_json({"error": "This is not the site the message is for"}, 404); return
            why = ho.receive(frm, data, "direct")
            if why:
                bad.append(now); self.send_json({"error": why}, 403); return
            self.send_json({"ok": True})

        def link_info(self):
            out = rlive.summary(args, meter) if meter else {"cap": "high"}
            out["remote"] = bool(self.remote())
            out["shared"] = bool(getattr(self.server, "proxied", False))
            return out

        def live(self, q):
            """Changed parts of the picture since the viewer's last message (see radarlink_live)."""
            if not live:
                self.send_error(404); return
            arg = lambda k, d="": q.get(k, [d])[0]
            lv = arg("l", "high")
            lv = lv if lv in rlive.LEVELS else "high"
            if self.remote():
                lv = rlive.lower(lv, rlive.cap(args, meter)[0])
            cid = arg("c")[:24]
            if cid:
                live_seen[cid] = time.time()
            try:
                since, wait = int(arg("s", "-1")), min(15.0, max(0.0, float(arg("wait", "10"))))
            except ValueError:
                self.send_error(400); return
            msgs = [] if lv == "data" else live.get(lv, arg("g"), since, wait)
            ids = None
            if getattr(self.server, "proxied", False) and self.headers.get("X-RL-Missing") and stats.get("relay"):
                stats["relay"].forget()
            if msgs and getattr(self.server, "proxied", False) and self.headers.get("X-RL-Share") == "1":
                link = stats.get("relay")                    # the relay already has these, or gets them once
                if link and all(link.push(m.id, m.blob) for m in msgs):
                    ids = ",".join(m.id for m in msgs)
            body = b"" if ids else b"".join(m.blob for m in msgs)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Live-Level", lv)
            self.send_header("X-Live-Gen", live.gen)
            if ids:
                self.send_header("X-RL-Blobs", ids)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def stream(self, clean, png=False):
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-cache")
            self.endless()
            self.end_headers()
            stats["clients"] += 1
            last = -1
            try:
                while not grabber.stop_event.is_set():
                    fid, jpg, t = grabber.wait_frame(last, clean=clean, png=png)
                    same, last = fid == last, fid
                    if same or jpg is None:
                        continue
                    ctype = b"image/png" if jpg[:4] == b"\x89PNG" else b"image/jpeg"
                    self.wfile.write(b"--frame\r\nContent-Type: " + ctype + b"\r\n")
                    self.wfile.write(f"Content-Length: {len(jpg)}\r\nX-Timestamp: {t:.3f}\r\n"
                                     f"X-Capture-UTC: {utc_iso(t)}\r\n\r\n".encode())
                    self.wfile.write(jpg); self.wfile.write(b"\r\n")
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                stats["clients"] -= 1

        def recording(self, path, q):
            rec = stats.get("recorder")
            if not rec:
                self.send_json({"error": "Recording is not available"}, 404); return
            arg = lambda k, d=None: q.get(k, [d])[0]
            try:
                if path == "/api/rec/status":
                    self.send_json(rec.status())
                elif path == "/api/rec/days":
                    self.send_json({"days": rec.days(), "status": rec.status()})
                elif path == "/api/rec/list":
                    self.send_json({"times": rec.day_list(arg("day", ""))})
                elif path == "/api/rec/meta":
                    m = rec.meta(float(arg("t")))
                    if not m:
                        self.send_json({"error": "Nothing recorded"}, 404); return
                    if not args.users:
                        m = {k: v for k, v in m.items() if k != "operator"}
                        m["tracks"] = rops.hide(m.get("tracks"))
                    if m.get("marks"):
                        m["marks"] = self.marks_out(m["marks"])
                    geom = m.get("geom")
                    m = dict(m, local=local_time(m["t"], args),
                             points=ov.project(m.get("targets") or [], m.get("own") or {}, geom, args) if geom else [])
                    self.send_json(m)
                elif path == "/rec/frame":
                    if arg("credit") == "1":
                        t, img = rec.image(float(arg("t")))
                        if img is None:
                            self.send_error(404, "Nothing recorded"); return
                        m = rec.meta(t) if arg("labels") == "1" else None
                        if m:
                            if m.get("geom") and m.get("targets"):
                                ov.draw_overlay(img, m["targets"], m.get("own") or {}, m["geom"], args, steady=True)
                            shown = [f for f in arg("f", "").split(",") if f in rmk.LABEL_FIELDS] or args.label_fields
                            rmk.draw_marks(img, m.get("tracks") or [], m.get("marks"), shown, steady=True)
                        data = rrec.credited_jpeg(img, rec.when(t),
                                                  operator=rec.operator_text(t) if args.users else "")
                        name = rrec.local_dt(t, args.tz_offset_h).strftime("radar_%Y%m%d_%H%M%S.jpg")
                        self.send_file(data, "image/jpeg", name); return
                    t, data = rec.credited(float(arg("t")), bool(args.users))
                    if not data:
                        self.send_error(404, "Nothing recorded"); return
                    self.send_body(data, "image/png" if data[:4] == b"\x89PNG" else "image/jpeg",
                                   cache="max-age=86400")
                elif path == "/rec/export":
                    t0, t1 = float(arg("from")), float(arg("to"))
                    if t1 < t0:
                        t0, t1 = t1, t0
                    data, mime, ext, first = rec.export(t0, t1, arg("fmt", "mp4"), float(arg("fps", "5")),
                                                        operators=bool(args.users))
                    name = rrec.local_dt(first, args.tz_offset_h).strftime(f"radar_%Y%m%d_%H%M%S.{ext}")
                    self.send_file(data, mime, name)
                else:
                    self.send_error(404)
            except (TypeError, ValueError) as e:
                self.send_json({"error": str(e) or "Bad request"}, 400)

        def oceaneye(self, path, q):
            self._cors = True
            usage, client = stats["oe_usage"], self.peer()
            if not args.oe_on:
                self.send_json({"error": "The OceanEye interface is turned off at this site"}, 403); return
            if usage.locked(client):
                usage.refuse(client, "locked out: too many wrong keys")
                self.send_json({"error": "Too many wrong access keys from this address - wait 5 minutes"}, 429); return
            given = roe.presented_key(self.headers, q)
            key = roe.check_key(args.oe_keys, given)
            if not key:
                usage.refuse(client, "wrong key" if given else "missing key", wrong=bool(given))
                if given and usage.locked(client):
                    seclog.add("OceanEye key refused", "", client, "too many wrong keys from this address - locked out 5 minutes")
                time.sleep(0.5)                                  # slow down guessing
                self.send_json({"error": "Missing or wrong access key"}, 401); return
            if not (path + "/").startswith(roe.PREFIX + "/"):
                self.send_json({"error": f"Unsupported API version - this site offers {roe.PREFIX}"}, 404); return
            usage.used(key, client, path)
            sub = path[len(roe.PREFIX):].rstrip("/") or "/info"
            hub, rec = stats.get("hub"), stats.get("recorder")
            arg = lambda k, d=None: q.get(k, [d])[0]
            w, h = grabber.out_size
            geometry = lambda: {"area_mode": args.area_mode, "width": w, "height": h,
                                "geometry": grabber.geometry() if w else None, "area_blacked_out": grabber.blacked()}
            try:
                if sub == "/info":
                    self.send_json(roe.info(args))
                elif sub == "/health":
                    self.send_json(roe.health(args, grabber, hub, stats, rec))
                elif sub == "/geometry":
                    self.send_json(geometry())
                elif sub == "/targets":
                    self.send_json(roe.targets(args, grabber, hub))
                elif sub == "/tracks":
                    self.send_json(roe.tracks(args, grabber, hub))
                elif sub == "/alarms":
                    if not args.alarms_to_oceaneye:
                        self.send_json({"error": "Track alarms are not sent to OceanEye from this site"}, 403); return
                    self.send_json({"alarms": roe.tracks(args, grabber, hub)["alarms"]})
                elif sub == "/state":
                    self.send_json({"site": roe.site(args), "health": roe.health(args, grabber, hub, stats, rec),
                                    "operator": rops.duty_of(args),
                                    "geometry": geometry(), "targets": roe.targets(args, grabber, hub),
                                    "tracks": roe.tracks(args, grabber, hub)})
                elif sub == "/picture":
                    _, data, t = grabber.wait_frame(-1, 0, clean=True, png=arg("fmt") == "png")
                    if not data:
                        self.send_json({"error": "No picture yet"}, 503); return
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png" if data[:4] == b"\x89PNG" else "image/jpeg")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("X-Timestamp", f"{t:.3f}")
                    self.send_header("X-Capture-UTC", utc_iso(t))
                    self.end_headers(); self.wfile.write(data)
                elif sub == "/stream":
                    self.stream(clean=True, png=arg("fmt") == "png")
                elif sub == "/recording":
                    if not rec:
                        self.send_json({"error": "Recording is not available"}, 404); return
                    self.send_json({"status": rec.status(), "days": rec.days()})
                elif sub == "/recording/list":
                    t0, t1 = float(arg("from", "0")), float(arg("to", str(time.time())))
                    times = rec.list(min(t0, t1), max(t0, t1)) if rec else []
                    self.send_json({"count": len(times), "times": times[:5000], "truncated": len(times) > 5000})
                elif sub == "/recording/meta":
                    m = rec.meta(float(arg("t"))) if rec else None
                    if not m:
                        self.send_json({"error": "Nothing recorded"}, 404); return
                    self.send_json(dict(m, time_utc=utc_iso(m["t"])))
                elif sub == "/recording/picture":
                    t, data = rec.clean(float(arg("t"))) if rec else (None, None)
                    if not data:
                        self.send_json({"error": "Nothing recorded"}, 404); return
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png" if data[:4] == b"\x89PNG" else "image/jpeg")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("X-Timestamp", f"{t:.3f}")
                    self.send_header("X-Capture-UTC", utc_iso(t))
                    self.end_headers(); self.wfile.write(data)
                else:
                    self.send_json({"error": "Unknown OceanEye endpoint", "see": f"{roe.PREFIX}/info"}, 404)
            except (TypeError, ValueError) as e:
                self.send_json({"error": str(e) or "Bad request"}, 400)

        def send_file(self, data, mime, name):
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.end_headers(); self.wfile.write(data)

        def nmea_raw(self, hub):
            if not hub:
                self.send_error(404); return
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=ascii")
            self.send_header("Cache-Control", "no-cache")
            self.endless()
            self.end_headers()
            seq = hub.state.seq
            try:
                while not grabber.stop_event.is_set():
                    new = hub.state.wait(seq, timeout=5)
                    if new == seq:
                        continue
                    lines = hub.state.lines_since(seq); seq = new
                    self.wfile.write("".join(l + "\r\n" for _, l in lines).encode("ascii", "replace"))
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
    return H


def list_devices(maxn=10):
    print("Probing capture devices...")
    for i in range(maxn):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            ok, f = cap.read()
            print(f"  device {i}: {'OK ' + str(f.shape[1]) + 'x' + str(f.shape[0]) if ok else 'opens, no frame'}")
        cap.release()


def local_nets():
    """This PC's IPv6 /64 networks: viewers in them are on the local network even with public addresses."""
    nets = []
    for ip in rtls.local_addresses():
        try:
            a = ipaddress.ip_address(ip)
            if a.version == 6 and a.is_global:
                nets.append(ipaddress.ip_network(f"{ip}/64", strict=False))
        except ValueError:
            pass
    return nets


def is_remote(addr, nets=()):
    """True for viewers outside the local network (their data is counted)."""
    try:
        ip = ipaddress.ip_address(str(addr).removeprefix("::ffff:").split("%")[0])
    except ValueError:
        return True
    if ip.is_loopback or ip.is_link_local or ip.is_private:
        return False
    return not any(ip in n for n in nets)


def live_viewers(seen):
    now = time.time()
    for k in [k for k, t in list(seen.items()) if now - t > 30]:
        seen.pop(k, None)
    return len(seen)


class DualStackServer(ThreadingHTTPServer):
    """Listens on IPv6 and IPv4 at once (IPv4 clients arrive as ::ffff:a.b.c.d)."""
    address_family = socket.AF_INET6

    def server_bind(self):
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except (AttributeError, OSError):
            pass
        super().server_bind()


class IPv6Server(ThreadingHTTPServer):
    address_family = socket.AF_INET6


def use_https(srv, ctx):
    """Encrypt the connections of a server. This happens in each connection's own thread, so a slow client cannot hold
    up others. A browser that opens http:// is sent on to https://."""
    plain = srv.finish_request

    def finish(request, client):
        try:
            s = raddr.secure_socket(ctx, request)
        except OSError:                                      # also ssl.SSLError and time-outs
            return
        if s is None:
            return
        try:
            plain(s, client)
        finally:
            srv.shutdown_request(s)
    srv.finish_request = finish


ThreadingHTTPServer.request_queue_size = 128     # default 5 refuses bursts (many viewers, or via the relay)


def make_server(host, port, handler):
    """'0.0.0.0', '::' or '' = all addresses, IPv4 + IPv6 (falls back to IPv4 only
    if IPv6 is unavailable). Any other address = listen on that address only."""
    if host in ("", "0.0.0.0", "::"):
        if socket.has_ipv6:
            try:
                return DualStackServer(("::", port), handler)
            except OSError as e:
                print(f"[!] IPv6 not available ({e}); listening on IPv4 only")
        return ThreadingHTTPServer(("0.0.0.0", port), handler)
    if ":" in host:
        return IPv6Server((host.strip("[]"), port), handler)
    return ThreadingHTTPServer((host, port), handler)


def control_cfg(a):
    return {k: getattr(a, k) for k in CONTROL_KEYS}


def https_context(a):
    """SSL context for HTTPS (making a self-signed certificate the first time), or None if HTTPS is off."""
    if not a.https_on:
        return None
    try:
        if not (os.path.exists(a.cert_path) and os.path.exists(a.key_path)):
            rtls.make_self_signed(a.cert_path, a.key_path, ips=rtls.local_addresses())
            print(f"[+] Made a self-signed certificate: {a.cert_path}")
        return rtls.server_context(a.cert_path, a.key_path)
    except (OSError, ssl.SSLError, RuntimeError) as e:
        raise ValueError(f"HTTPS could not start: {e}")


def _setup(a):
    init_args(a)
    ctx = https_context(a)                                # before anything starts, so a failure leaves nothing running
    g = Grabber(a)
    hub = rser.SerialHub(a.serial_port, a.serial_baud, a.nmea_port, enabled=a.serial_on).start()
    g.hub = hub
    ctl = rctl.ControlPort(os.path.join(HERE, "control_log.csv"))
    if a.control_on:
        ctl.open(control_cfg(a))
    cam = vcam.VirtualCam(g)
    rec = rrec.Recorder(g, a, a.rec_dir)
    trk = rtrk.Tracker(g, a, a.tracks_path)
    g.tracker = trk
    g.ai = rai.Runner(g, a, a.ai_dir)
    seclog = rsec.SecurityLog.at(os.path.join(HERE, "security_log.csv"))
    meter = rlive.DataMeter(os.path.join(HERE, "data_use.json"))
    live = rlive.LiveEncoder(g, a)
    stats = {"clients": 0, "version": 0, "hub": hub, "control": ctl, "vcam": cam, "recorder": rec,
             "tracker": trk, "started": time.time(), "oe_usage": roe.Usage(), "meter": meter, "live": live,
             "seclog": seclog}
    srv = make_server(a.host, a.port, make_handler(g, a, stats))   # fails early if the port is taken
    srv.daemon_threads = True
    srv.https = bool(ctx)
    if ctx:
        use_https(srv, ctx)
        stats["cert"] = rtls.cert_info(a.cert_path)
    srv.radar_hub, srv.radar_control, srv.radar_vcam, srv.radar_recorder = hub, ctl, cam, rec
    srv.radar_tracker, srv.radar_ai = trk, g.ai
    link = rrel.SiteLink(a, a.port)                      # outward connection to the ops room relay (if on)
    stats["relay"] = srv.radar_relay = link
    link.meter = meter
    ho = rho.Handover(g, a, trk, link, os.path.join(HERE, "handover.json"), seclog)
    stats["handover"] = srv.radar_handover = ho
    srv.radar_live, srv.radar_meter, srv.radar_inner = live, meter, []
    if a.relay_on:
        # the relay's viewers come in here (not through the network port), so their data is counted and,
        # with the shared copy, the relay can say who each viewer is
        inner = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(g, a, stats))
        inner.daemon_threads, inner.via_relay, inner.https = True, True, bool(ctx)
        if ctx:
            use_https(inner, ctx)
        link.local_host, link.local_port = "127.0.0.1", inner.server_address[1]
        srv.radar_inner.append(inner)
        if a.relay_share:
            prox = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(g, a, stats))
            prox.daemon_threads, prox.via_relay, prox.proxied, prox.https = True, True, True, False
            link.http_port = prox.server_address[1]
            srv.radar_inner.append(prox)
        for s in srv.radar_inner:
            threading.Thread(target=s.serve_forever, daemon=True).start()
    g.start()
    rec.start()
    trk.start()
    g.ai.start()
    live.start()
    ho.start()
    link.start()
    if a.vcam_on:
        cam.start_cam()
    return g, srv, stats


def start_server(a):
    """Start capture, serial and HTTP server in background threads. Returns (grabber, httpd, stats);
    stats["hub"] is the SerialHub, stats["control"] the ControlPort, and stats["version"]
    increases when the web page changes settings."""
    g, srv, stats = _setup(a)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return g, srv, stats


def stop_server(g, srv):
    g.stop()
    for part in (getattr(srv, "radar_hub", None), getattr(srv, "radar_control", None),
                 getattr(srv, "radar_vcam", None), getattr(srv, "radar_recorder", None),
                 getattr(srv, "radar_tracker", None), getattr(srv, "radar_relay", None), getattr(srv, "radar_ai", None),
                 getattr(srv, "radar_live", None), getattr(srv, "radar_handover", None)):
        if part:
            part.stop() if hasattr(part, "stop") else part.close()
    for s in getattr(srv, "radar_inner", []):
        s.shutdown(); s.server_close()
    if getattr(srv, "radar_meter", None):
        srv.radar_meter.save()
    srv.shutdown()
    srv.server_close()


def main():
    p = argparse.ArgumentParser(description=f"{about.CREDIT} - radar capture -> IP stream server")
    p.add_argument("--device", type=int, default=0, help="capture card index (see --list)")
    p.add_argument("--list", action="store_true", help="list capture devices and exit")
    p.add_argument("--width", type=int, default=1280); p.add_argument("--height", type=int, default=1024)
    p.add_argument("--mjpg", action="store_true", help="request MJPG from card (helps USB2 cards at high res)")
    p.add_argument("--fps", type=float, default=5, help="output frame rate (radar ~ 1-10 is plenty)")
    p.add_argument("--quality", type=int, default=75, help="JPEG quality 1-100")
    p.add_argument("--scale", type=float, default=1.0, help="resize factor to save bandwidth, e.g. 0.75")
    p.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"), help="box capture area")
    p.add_argument("--circle", type=int, nargs=3, metavar=("CX", "CY", "R"),
                   help="radar circle; with --area circle only the circle is sent")
    p.add_argument("--area", dest="area_mode", choices=ov.AREA_MODES, help="capture area to send")
    p.add_argument("--range", dest="range_nm", type=float, help="radar range in NM (overlay)")
    p.add_argument("--orientation", choices=ov.ORIENTATIONS, help="N, H or C -up (overlay)")
    p.add_argument("--site-name", help="site name (OceanEye)")
    p.add_argument("--timestamp", action="store_true", help="burn the time into the video")
    p.add_argument("--tz", dest="tz_offset_h", type=float, help="time zone, hours from UTC (default 5.5 = Sri Lanka)")
    p.add_argument("--vcam", dest="vcam_on", action="store_true",
                   help="also output the picture as a virtual camera (needs OBS Studio + pyvirtualcam)")
    p.add_argument("--host", default="0.0.0.0", help="0.0.0.0 = all IPv4 + IPv6 addresses"); p.add_argument("--port", type=int, default=8080)
    p.add_argument("--user"); p.add_argument("--password", default="")
    p.add_argument("--rec-dir", "--save-dir", dest="rec_dir", help="recording folder (default: recordings)")
    p.add_argument("--rec-interval", type=int, choices=rrec.INTERVALS, help="seconds between recorded pictures")
    p.add_argument("--no-record", dest="rec_on", action="store_false", default=None, help="do not record")
    p.add_argument("--https", dest="https_on", action="store_true", default=None,
                   help="encrypt with HTTPS (a self-signed certificate is made if --cert is not given)")
    p.add_argument("--cert", dest="cert_path", help="certificate file (PEM)")
    p.add_argument("--relay", metavar="HOST:PORT", help="connect out to a RadarLink Relay (ops room)")
    p.add_argument("--relay-key", dest="relay_key", help="this site's key from the relay")
    p.add_argument("--relay-fp", dest="relay_fp", help="relay certificate fingerprint (learned if not given)")
    p.add_argument("--key", dest="key_path", help="private key file (PEM)")
    p.add_argument("--serial", dest="serial_port", metavar="PORT",
                   help="radar NMEA serial port, e.g. COM3 (or a pyserial URL)")
    p.add_argument("--baud", dest="serial_baud", type=int, default=38400,
                   help="serial baud rate (IEC 61162-1: 4800, IEC 61162-2: 38400)")
    p.add_argument("--nmea-port", type=int, default=10110, help="TCP port sharing NMEA (0 = off)")
    p.add_argument("--config", dest="config_path", help="JSON file to save web settings changes into")
    p.add_argument("--verbose", action="store_true")
    a = p.parse_args()
    threading.Thread(target=rrelease.check_now, daemon=True).start()       # program files check
    print(f"{about.CREDIT}  v{about.VERSION}\n{about.COPYRIGHT_ASCII}")
    if a.list:
        list_devices(); return
    a.crop_box = list(a.crop) if a.crop else None
    if a.relay:
        host, _, port = a.relay.rpartition(":")
        a.relay_on, a.relay_host, a.relay_port = True, host.strip("[]") or a.relay, int(port or 8700)
    if a.circle:
        a.circle = list(a.circle)

    g, srv, stats = _setup(a)
    where = "all IPv4 + IPv6 addresses" if srv.address_family == socket.AF_INET6 and a.host in ("", "0.0.0.0", "::") else a.host
    print(f"[+] Serving {'HTTPS' if srv.https else 'HTTP'} on port {a.port} ({where})  "
          f"(viewer: /, settings: /settings, about: /about)")
    if srv.https:
        print(f"[+] Certificate fingerprint (SHA-256): {stats['cert']['fingerprint']}")
    if not a.users:
        print("[!] Sign-in is off: anyone who can reach this port can view and change settings")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.")
        stop_server(g, srv)


if __name__ == "__main__":
    main()
