#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""
Virtual camera output: other software on the radar PC can select a camera named
"OBS Virtual Camera" and receive the radar picture while RadarLink is using the
capture card (a capture card can normally be opened by only one program).

Needs OBS Studio installed (it provides the virtual camera driver; OBS itself does
not need to run) and the Python package pyvirtualcam.

Sources: "full" = the whole capture picture, as the capture card delivers it;
         "sent" = the picture sent to viewers (capture area, scale, no burn-in).
"""
import threading, time

try:
    import pyvirtualcam
    HAVE_VCAM = True
except ImportError:
    pyvirtualcam = None
    HAVE_VCAM = False

SOURCES = ("full", "sent")


class VirtualCam:
    def __init__(self, grabber):
        self.g = grabber
        self.stop_event = None
        self.thread = None
        self.error = "" if HAVE_VCAM else "pyvirtualcam is not installed (run install.bat)"
        self.device = ""
        self.size = (0, 0)
        self.frames = 0

    @property
    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def start_cam(self):
        self.stop()
        if not HAVE_VCAM:
            return False
        self.error = ""
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(self.stop_event,), daemon=True)
        self.thread.start()
        return True

    def stop(self):
        if self.stop_event:
            self.stop_event.set()
        if self.thread and self.thread is not threading.current_thread():
            self.thread.join(timeout=3)
        self.thread = None
        self.device = ""

    def _frame(self):
        a = self.g.a
        if a.vcam_source == "sent":
            with self.g.cond:
                return self.g.clean_frame
        return self.g.raw_out()

    def _run(self, stop):
        cam = None
        try:
            while not stop.is_set():
                frame = self._frame()
                if frame is None:
                    stop.wait(0.2); continue
                h, w = frame.shape[:2]
                fps = max(1.0, min(float(self.g.a.vcam_fps), 30.0))
                if cam is None or (w, h) != self.size or abs(cam.fps - fps) > 0.01:
                    if cam:
                        cam.close()
                    try:
                        cam = pyvirtualcam.Camera(width=w, height=h, fps=fps, fmt=pyvirtualcam.PixelFormat.BGR,
                                                  print_fps=False)
                    except Exception as e:                # driver missing, camera in use, ...
                        cam = None
                        self.error = (f"Virtual camera not available: {e}. Install OBS Studio "
                                      "(it provides the virtual camera driver).")
                        stop.wait(5); continue
                    self.size, self.device, self.error = (w, h), cam.device, ""
                    print(f"[+] Virtual camera '{cam.device}' started at {w}x{h} {fps:g} fps")
                cam.send(frame)
                self.frames += 1
                cam.sleep_until_next_frame()
        finally:
            if cam:
                cam.close()
            self.device = ""

    def status(self):
        return {"available": HAVE_VCAM, "running": self.running and bool(self.device),
                "device": self.device, "size": list(self.size), "error": self.error}
