#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""RadarLink viewer - remote-side receiver: displays the radar stream and optionally records/saves it.
Usage: python radarlink_viewer.py http://SHIP_IP:8080/stream [--user u --password p] [--record out.avi]
"""
import argparse, datetime, os, time
import cv2

from radarlink_record import credit           # saved video and snapshots carry the credit strip

p = argparse.ArgumentParser()
p.add_argument("url"); p.add_argument("--user"); p.add_argument("--password", default="")
p.add_argument("--record", help="save video to this .avi file")
p.add_argument("--snap-dir", default="snapshots", help="press 's' to save a snapshot here")
a = p.parse_args()

url = a.url
if a.user:
    proto, rest = url.split("://", 1)
    url = f"{proto}://{a.user}:{a.password}@{rest}"

writer = None
while True:
    cap = cv2.VideoCapture(url)
    if not cap.isOpened():
        print("Cannot connect, retrying in 3s..."); time.sleep(3); continue
    print("Connected. Keys: s = snapshot, q = quit")
    while True:
        ok, frame = cap.read()
        if not ok:
            print("Stream lost, reconnecting..."); break
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if a.record:
            pic = credit(frame, now)
            if writer is None:
                h, w = pic.shape[:2]
                writer = cv2.VideoWriter(a.record, cv2.VideoWriter_fourcc(*"MJPG"), 5, (w, h))
            writer.write(pic)
        cv2.imshow("RadarLink", frame)
        k = cv2.waitKey(1) & 0xFF
        if k == ord("s"):
            os.makedirs(a.snap_dir, exist_ok=True)
            fn = os.path.join(a.snap_dir, datetime.datetime.now().strftime("radar_%Y%m%d_%H%M%S.jpg"))
            cv2.imwrite(fn, credit(frame, now)); print("Saved", fn)
        elif k == ord("q"):
            if writer: writer.release()
            raise SystemExit
    cap.release(); time.sleep(2)
