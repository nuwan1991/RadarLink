# RadarLink v2.0 — final design

RadarLink by LCDR (L) WKMND Bandara
© 2026 LCDR (L) WKMND Bandara. All rights reserved.

Design finalised 2026-12-11. Deployment: shore Furuno radar sites streamed to an
operations room; OceanEye will later connect to each site directly.

## 1. Manual tracking and labels
- Only logged-in operators create, rename, edit or delete tracks (click an echo, give it a name and note).
- RadarLink follows each echo automatically from frame to frame and works out course, speed, CPA and TCPA.
  Danger styling is the same as radar targets.
- Labels are visible to every viewer and sent to OceanEye.

## 2. Track alarms
- Raised when a track is **lost** (no echo where expected for a few scans), **confused** (echoes close
  together or tracks crossing) or **jumping** (moved further than its speed allows).
- Shown on the picture, in an alarm list and with a sound. The operator re-clicks, confirms or drops the track.
- They go to the RadarLink operator and all RadarLink viewers. Forwarding to OceanEye is an on/off
  setting, off by default.

## 3. Window and live view
- The preview fills the window. Settings move into a panel that opens when needed and hides again.
- Zoom with the mouse wheel, +/− buttons or pinch, drag to pan, and a "fit" button for the whole picture.
- Zoom affects only the viewer's own view, never the picture sent.
- The web live view gets the same zoom and pan and must be touch-friendly (the ops room touch display).

## 4. Connection
- Direct connection on the internal network, as today.
- Optional outward connection to the ops room Windows PC, for future Starlink sites, so those sites need
  no firewall or admin changes.
  Built as the RadarLink Relay (`radarlink_relay.py`) — see docs/outward_connection.md.

## 5. OceanEye interface
- A fixed, versioned interface on every site that OceanEye connects to directly. It provides:
  - site details and radar geometry
  - the picture stream
  - radar targets, manual tracks and labels
  - alarms (only when forwarding is switched on)
  - site health: signal, frame rate, serial link, disk space
  - fetching recorded time windows
- OceanEye signs in with its own access key per site, which can be turned off at any time.
- Starlink sites need Tailscale for OceanEye to reach them; internal-network sites need nothing extra.

## 6. Recording and playback
- Each site records continuously: one picture every 10 s, 30 s, 1, 2, 5, 10, 15 or 30 min (adjustable), plus targets,
  tracks and labels.
- Rolling storage of about 5 GB per site; oldest recordings are deleted first. RadarLink shows how far back
  the history reaches (roughly 12 days at 10 s to 70 days at 1 min for ~50 KB frames).
- Playback of any time window, and export of clips. OceanEye has its own separate recording.

## 7. Credit on captures and exports
- Every snapshot and every exported video or animation carries "RadarLink by LCDR (L) WKMND Bandara"
  in a small semi-transparent strip in a bottom corner, next to the date and time (Sri Lanka time).
- It cannot be switched off and is added when the file is made.
- The live stream and the raw recordings stay clean, without the credit.

## 8. Security and packaging
- Installer, HTTPS, roles (viewer / operator / admin), tamper check, update support.
- Shipped unsigned for now (Windows will show an "unknown publisher" warning).
  Built as `build_release.py` / `radarlink_setup.py` / `radarlink_release.py` — see docs/packaging.md.

## 9. Basic screen, operator and opening screen (2.1.0)
- RadarLink opens in a basic screen without a password. Admin login shows every setting; back to basic on log
  out or after 10 minutes without use. Used only once an admin with an own password exists.
- Operator on duty: number, rank and name; optional, with a reminder; no password. Saved with every recorded
  picture, on snapshots and clips, with tracks, in `operator_log.csv`, and sent to OceanEye and signed-in web users.
- Full screen shows only the picture with the data over it, and one line that hides itself.
- Alert messages can be closed on each screen; a new alert shows again.
- Opening screen follows the real start-up steps. Its design is a separate file in `splash`.

## Still to come from the designer
- The Furuno keyboard command format for remote control.
- Real contact details and photo for the About page.
