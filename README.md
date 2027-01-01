# RadarLink

**RadarLink by LCDR (L) WKMND Bandara** · v2.2.4 · © 2026 LCDR (L) WKMND Bandara. All rights reserved. See [LICENSE](LICENSE).

Captures the radar picture (e.g. Furuno FAR-2157) through a USB video capture card (UVC, appears as a camera) and streams it over IP to a remote location.

## Features
- Live MJPEG stream viewable in any web browser, VLC, or the included viewer
- Snapshot endpoint and periodic snapshot archive (one folder per day)
- Optional UTC timestamp overlay and scaling
- **Capture area**: full picture, a box, or only the radar **circle** (outside sent as black = least bandwidth);
  each viewer chooses the colour shown outside the circle
- **Data boxes**: up to 8 small areas of the radar screen (range, heading, alarms…) shown in the picture corners,
  re-sent only when their content changes
- **Target overlay**: tracked targets (TTM) drawn on the live picture with 6-minute vectors, labels, tap-for-details,
  blinking red when CPA/TCPA is dangerous; range/orientation follow the radar (RSD) or are set manually
- **Manual tracks**: mark an echo and RadarLink follows it by its real position - through short fades, crossings and
  range changes - with bearing, speed, course, CPA, quality, trail and alarms; ignore areas for land
- **Labels, groups and guard zones** (2.2.0): type, identity and note on tracks, groups of targets drawn round
  their echoes, places, guard zones with alarms, and a history for Excel
- **AI suggestions** (2.2.0): a replaceable AI in the `ai` folder suggests targets; an operator accepts them
- **Less data** (2.2.0): the live page gets only the changed parts of the picture, four picture levels and a
  monthly data limit
- **Handover between sites** (2.2.0): hand a track to the next radar site, accepted there by its operator
- **Picture from a window or display** (2.2.4): a VNC window, a display or a marked area instead of a capture card, each with its own name and settings
- **Frozen picture warning** (2.2.4): everybody is told when the radar picture stops changing
- **Settings file** (2.2.4): export and import the whole set-up of a site as one text file
- **Remote control output** (separate serial port to the radar keyboard), with strict safeguards
- **OceanEye-ready**: `/api/site` describes the site and the picture geometry; every frame carries its capture time
- About & help tab / page with the designer details and a user guide
- Bandwidth control (frame rate, JPEG quality, scale) — suitable for satellite links
- Basic password protection (optional)
- Automatic reconnect if the capture card or video signal is lost
- **Configuration window** with live preview, device detection, bandwidth presets and status
- **Web settings page** (`/settings`) — change stream, capture and serial settings remotely
- **Radar serial data** — reads NMEA 0183 / IEC 61162 from the radar (tracked targets TTM/TLL,
  own ship OSD, heading, position, AIS) via a USB-serial adapter, shows a target table under the
  live picture and shares the raw sentences over TCP (port 10110) for OpenCPN and similar apps

![RadarLink window](docs/screenshot.png)

## Install (Windows, radar-side PC)
**Technician manual:** [docs/manual/technician-manual.md](docs/manual/technician-manual.md) - installation, site set-up, tests, care and troubleshooting, step by step with pictures.

**Easiest:** run `RadarLink-Setup-<version>.exe` (no Python needed) - see [docs/packaging.md](docs/packaging.md) for the installer, the program files check and updates.

From the Python source:
1. Install Python 3 from python.org (tick **Add Python to PATH**).
2. Put all files in one folder, e.g. `C:\RadarLink`.
3. Right-click `install.bat` → **Run as administrator** (installs OpenCV, opens firewall port 8080, lists capture devices).
4. Double-click `start_radarlink.bat` to open the RadarLink window.
5. **Capture** tab: press **Search**, pick the capture card number and resolution.
   **Network** tab: change the password. Then press **▶ Start streaming**.
6. Optional: **System** tab → *Run RadarLink when Windows starts* + *Start streaming automatically*.

**With a settings file:** at the first start choose **Import settings…**, pick the file, enter the administrator password of the file, check the list and press **Import**.
The programs hold no site, contact or photo of anybody; these come only from such a file.

Settings are saved in `radarlink_config.json`. `start_radarlink_console.bat` runs without a window (command-line mode).

## The window
| Area | What it does |
|---|---|
| Left side | Site name, radar picture, Start / Stop, Snapshot, web viewer, Settings, Save, Apply (restart with new settings), operator, web address, sign out, About |
| Right side | LIVE / NOT CHANGING / NO SIGNAL, time, data rate, messages, tracks table; + Track, Mark, Range, Alerts, Show / Hide, zoom, Full screen |
| Capture tab | Radar pictures (capture card, window, display, marked area), warning when the picture stops changing, device detection & selection, resolution, MJPG mode, picture area (full / rectangle / radar circle), data box sensitivity |
| Stream tab | Frame rate, picture quality and size, time on video (apply at once), presets Local network / Standard / Satellite link, high-clarity picture, virtual camera |
| Network tab | Listen address, port, users and sign-in, HTTPS, and the web addresses for viewers |
| System tab | Export and import settings, go back to previous settings, snapshot archive folder & interval, autostart, run at Windows startup |
| Serial tab | Radar serial port, baud rate, NMEA TCP port, live serial status |
| Overlay tab | Range, orientation, north correction, vectors, collision warning, tracking, how alerts start, areas to ignore, site name & position |
| Control tab | Control output port, commands, *Allow remote control* switch, local test terminal, replies and log |
| About tab | Designer details, version, copyright and the user guide |

The buttons are left and right of the radar, so that it uses the full height. When the radar is larger with the buttons above and below
(for example the full picture on a 5:4 display), the window changes by itself. The same holds for the web page. Where each button is, is set only in
`radarlink_layout.py` (window) and `radarlink_weblayout.py` (web page).

### Radar pictures from a window or display (2.2.4)
Administrator, **Capture** tab, **Radar pictures**, **Add…**:
1. Enter a name and choose *Capture card*, *One window*, *Whole display* or *Marked area*.
2. Press **Test picture**. For an area, drag a box round the radar. Click the radar centre, then a point on its edge.
3. Enter the range and the antenna position, press **Save**, then **Use**.

The operator chooses only the name. Each radar picture keeps its own circle, range, position, data boxes and areas; tracks end when the picture is changed.
*One window* works behind other windows, but not minimised. *Whole display* and *Marked area* show everything in front of them and are black while
the PC is locked. Radar pictures cannot be added or changed over the web.

### Settings file (2.2.4)
**System** tab: **Export settings…** writes one text file (not encrypted: keep it in a safe place). **Import settings…** asks for the administrator password of the file,
shows what is in it, keeps the present settings as a backup and starts RadarLink again. *Another site* leaves out the name and position.
Not in the file: relay site key, control password, recording keys and handover keys.

### Basic screen, administrator sign-in and operator
Once the user list (Network tab) has an **admin with an own password**, RadarLink opens in the basic screen:
radar picture, Start / Stop, + Track, Mark, Snapshot, Full screen, operator, About. **Administrator sign-in** shows every
setting; it goes back by itself after 10 minutes without use. The first time you press **Sign out**, RadarLink asks you to set that password. Until then the window shows every setting.

**Operator on duty** (number, rank, name) is optional and needs no password. It is saved with recordings,
snapshots, clips and tracks, written to `operator_log.csv`, and sent to OceanEye and to signed-in web users.

### Show / Hide, alerts, web address and snapshots (2.2.1)
Every user, also without the administrator sign-in, can choose for their own screen (window and web page):
- **Show / Hide**: tracks table, labels, time and operator, and in full screen the track list. **Clean picture** hides everything
  with one press. The choice is remembered; tracking goes on. The tracks table also has its own **Close** button.
- **Alerts off / on**: alert messages and sound. They are **off** at each start and each sign-in, unless the administrator
  chose otherwise for the radar PC, web operators or web viewers (Overlay tab or Settings page). Tracks keep their alert
  colour and every alert is still written to the history.
- **Snapshot**: with tracks and labels, or the radar picture only. The live picture does not change.
- **Web address**: on the left of the window, with Copy and a code for a phone camera; on the web page press your name, then **Web address**.
  It follows a change of the IP address within about 15 seconds. The administrator is told, also when the certificate must be renewed.

In full screen the menu is at the top and hides after 5 seconds.

### Labels, groups, places and guard zones
**Mark** (window, full screen, web page) offers:
- **Group**: draw a circle or ellipse round one or many echoes, drag its points to change size and angle, press Done and
  label it. A moving group follows its echoes as a whole; a fixed one stays where it is (fishing ground, anchorage).
  RadarLink estimates the number of targets, or you type it. It warns when the group is lost or splits up.
- **Place**: a fixed label such as a buoy, rock or harbour.
- **Guard zone**: an alert when a followed track or group enters (or leaves). Ships without a track give no alert.
- **Choose labels**: name, type, speed, course, distance and CPA.
- **Save track history (CSV)**: who marked or changed what and when, and the alerts. Opens in Excel. Kept in `track_history.csv`.

Type and identity are set by the operator; RadarLink never guesses them. The symbol and colour show the identity:
circle blue = friendly, square green = neutral, triangle yellow = suspect, diamond red = hostile, four-leaf white = unknown.
An amber ring means an alert, a red ring a dangerous CPA. On the web, changes need a signed-in operator.

### AI suggestions
An AI made separately can be put in the `ai` folder beside RadarLink and replaced without a RadarLink update
(a model file or an own program; see [docs/ai_guide.md](docs/ai_guide.md)). It is off until an admin approves it in
the **AI** tab, and stops again when any of its files change. It only suggests targets (dashed square, "AI 82%"):
right-click or tap to **Accept** (a normal track starts) or **Reject**. Tracking never depends on it. The AI tab can
also test an AI on recorded pictures and export training data.

### Tracks and the range
RadarLink must know the radar's present range. With the radar's serial data (RSD) it follows by itself. Otherwise
press **Range** below the picture (or on the web page, as operator) after each change on the radar. If the picture
changes as a whole and no range was entered, tracks are held and an alert asks for it. This needs at least three
steady echoes on the screen.

### Areas to ignore and black out
Administrator, Overlay tab: **Draw area**, click the corners round the land, right-click to finish. Echoes inside are not followed.
**Black out / show** also makes the area black on every screen, in snapshots, recordings, OceanEye and the virtual camera.
The area keeps its place on the land when the range changes. A note on the screen and in the strip of saved pictures says
that an area is blacked out. Echoes inside it cannot be brought back later.

## Command-line usage (no window)
```bash
pip install -r requirements.txt
python radarlink_server.py --list
python radarlink_server.py --device 1 --width 1280 --height 1024 --fps 5 --timestamp --user radar --password changeme --save-dir radar_log
```

## Viewing remotely
| URL | Purpose |
|---|---|
| `http://<IP>:8080/` | Live web viewer with status |
| `http://<IP>:8080/stream` | Raw MJPEG stream |
| `http://<IP>:8080/snapshot` | Latest single JPEG |
| `http://<IP>:8080/status` | JSON status |
| `http://<IP>:8080/settings` | Web settings page (stream, capture area editor, data boxes, overlay, site, serial) |
| `http://<IP>:8080/about` | About & help |
| `http://<IP>:8080/control` | Remote control page (see below) |
| `http://<IP>:8080/stream?clean=1` | Stream without burned-in overlay/boxes |
| `http://<IP>:8080/api/site` | Site, version, stream URLs and picture geometry (JSON, for OceanEye) |
| `http://<IP>:8080/api/overlay` | Targets projected onto the picture (JSON) |
| `http://<IP>:8080/api/boxes?since=V&wait=S` | Data boxes changed since version V (long-poll); images at `/box/<id>.png` |
| `http://<IP>:8080/api/targets` | Tracked targets + own ship (JSON) |
| `http://<IP>:8080/api/nmea` | Last 100 NMEA sentences (JSON) |
| `http://<IP>:8080/nmea/raw` | Live raw NMEA text stream |
| `tcp://<IP>:10110` | Raw NMEA sentences for OpenCPN etc. (when serial is enabled) |

Changes made on the web settings page are saved to `radarlink_config.json` and appear in the window.
Network address, port and sign-in can only be changed in the window on the radar PC.
**If sign-in is off, anyone who can open the page can change the settings** — the page shows a warning.

### Security
- **Sign-in page**: web pages open a sign-in page, with **Sign out** at the top and in the menu under your name. A sign-in ends after 30 minutes
  without use (an open live view counts as use) and after 12 hours at most (Network tab), and when the user's
  password or role changes. VLC, OceanEye and other programs still send the password with each request.
- **HTTPS** is on for new installations. Sites that had it off keep it off, with a warning in the window and on every page.
  With HTTPS on, an address opened with `http://` is sent on to `https://` by itself.
- **Passwords** need at least 8 characters. For a trial, **Short passwords (trial)** (Network tab) allows 4 characters
  and OceanEye keys of 3 characters typed by the administrator. Passwords and keys already set keep working when it is
  turned off; the window warns while it is on. Turn it off and set long passwords and keys before real use.
- **Lock-out**: 10 wrong passwords, or 10 wrong OceanEye keys, from one address within 5 minutes lock that address out for 5 minutes.
- **Security log** (`security_log.csv`, Network tab): sign-ins, wrong passwords, lock-outs, log outs, users,
  settings, keys and AI approvals, with who and from where. Passwords and keys are never written to it.
- **Keys protected by Windows**: the relay site key, control password and recording keys in `radarlink_config.json`
  can only be opened on this PC. Settings copied to another PC need these entered again.
- **Encrypted recordings** (Recording tab, off by default): new pictures and their details are encrypted. A recovery
  key is shown **once**; write it down. Without it, recordings cannot be opened on another PC.
  **Enter a recovery key** makes older recordings play again.
- **Shared copy through the relay** (System tab, off by default): saves data when several operations room viewers
  watch one site, but the relay PC then sees the pictures and sign-ins (see [outward_connection.md](docs/outward_connection.md)).
- **Operator PIN** (Network tab, off by default): each operator chooses a PIN the first time and needs it to go on
  duty. After 5 wrong PINs, wait a minute. An admin can clear a PIN.

### Less data
- The live web page gets only the **changed parts of the picture**, with a full picture when it starts and
  now and then. Each browser can choose **High, Medium, Low or Data only** (tracks and labels, no picture).
- **System tab → Remote connections**: the best picture quality for viewers through the relay or from outside the local
  network, and an optional **monthly limit**: from 75 % of it the picture steps down to Medium, from 90 % Low,
  from 100 % Data only. Data used today and this month is shown there and on the settings page (`data_use.json`).
  Viewers on the local network are not counted or limited.
- VLC, OceanEye, snapshots and `/stream` are unchanged (full pictures), counted but never limited.
- Connections are now kept open, so through the relay a page no longer opens a new tunnel for every request.

### Handover between sites
A track or group can be handed to the next radar site when it moves out of range. Off by default.
- **Pairing** (System tab → Handover between sites, admin): press **Invite a site…** and give the code to the
  other site's admin, who pastes it with **Enter a code…**. The code works once and carries the key for those
  two sites: every handover message is encrypted with it, also through the relay. **Change…** chooses the path
  (operations room relay, or directly on the internal network at the other site's address) and whether this site may
  send to and take from that site. Pairings are in the security log; keys are protected by Windows.
- **Handing over**: right-click a track → **Hand over to ▸** a site, or select it and press **Hand over…** (on the
  web page: the track's popup). RadarLink also says so when a track nears the edge of the range heading for a
  paired site. If the link is down the handover waits and says so; tracking carries on.
- **Taking over**: the target shows as **expected** (orange broken circle, growing while it waits) with its name,
  type, identity, note, course and speed. When its echo comes, RadarLink marks it with a square. Right-click it →
  **Accept on the suggested echo**, **Accept on the echo here**, or **Reject…** with a reason. Nothing is accepted
  by itself. The answer time is set by **Answer within** (5–120 min, also on the settings page).
- The sending site is told the answer, keeps following the target until it leaves its own range, and then deletes it.
  Not answered in time: alert at both sites. Dropped before an answer: the other site's expected target is withdrawn.
- Every site shows the same **common number** (first site and its track number, e.g. `Site A T4`); the history
  shows each handover. After acceptance both sites compare where they see the target: a large difference means a
  site's position, north, range or clock needs checking.
- An operations room operator signed in to a site's web page through the relay can accept for a site with nobody on duty.

Desktop viewer with recording:
```bash
python radarlink_viewer.py http://<IP>:8080/stream --user radar --password changeme --record radar.avi
```
Keys: `s` snapshot, `q` quit.

## Options (server)
| Option | Description |
|---|---|
| `--device N` | Capture device index |
| `--width/--height` | Capture resolution |
| `--mjpg` | Request MJPG from card (USB 2.0 cards at high resolution) |
| `--fps` | Output frame rate (default 5) |
| `--quality` | JPEG quality 1–100 (default 75) |
| `--scale` | Resize factor, e.g. 0.6 |
| `--crop X Y W H` | Box capture area |
| `--circle CX CY R` | Radar circle (capture pixels) |
| `--area full\|box\|circle` | Capture area to send |
| `--range NM`, `--orientation N\|H\|C` | Overlay calibration |
| `--site-name NAME` | Site name for OceanEye |
| `--timestamp` | Overlay UTC time |
| `--save-dir`, `--save-every` | Snapshot archive folder and interval (s) |
| `--user`, `--password` | Basic auth |
| `--port` | HTTP port (default 8080) |
| `--serial PORT` | Radar NMEA serial port, e.g. `COM3` |
| `--baud N` | Serial baud rate (default 38400; IEC 61162-1 devices use 4800) |
| `--nmea-port N` | TCP port sharing NMEA (default 10110, 0 = off) |
| `--config FILE` | Save web settings changes into this JSON file |

Low bandwidth example: `--fps 1 --scale 0.6 --quality 50`

## Radar serial data
1. Use a USB adapter matching the radar output: most radar data outputs are **RS-422 (IEC 61162)**,
   so a USB-RS422/485 adapter, preferably galvanically isolated. Plain RS-232 adapters may not work.
2. Connect only the radar's data **output** (TD-A/TD-B → adapter RX+/RX−, plus signal ground).
   RadarLink only reads; it never sends anything to the radar.
3. **Serial** tab: press **Search**, choose the COM port, set the baud rate (38400 for IEC 61162-2,
   4800 for IEC 61162-1 — check the radar's I/O settings), tick *Read radar serial data*, **Apply**.
4. Targets appear under the live picture. In OpenCPN add a network connection: TCP, the PC's
   address (e.g. its Tailscale IP), port 10110.
5. For other computers on the LAN to use port 10110, allow it in the Windows firewall (as administrator):
   `netsh advfirewall firewall add rule name="RadarLink NMEA 10110" dir=in action=allow protocol=TCP localport=10110`

## Capture area, data boxes and overlay
Open **settings** in the web page (or *Draw on the web page…* in the window). The full capture picture is shown:
- *Rectangle*: drag a rectangle. *Radar circle*: click the centre, then a point on the edge. Choose the *Picture area* and press **Apply picture area**.
- *Data box*: drag around a readout (range, heading, alarm…), give it a label and a corner, press **Save data boxes**.
- The radar circle also positions the target overlay. Set the range and orientation on the Overlay tab, or tick
  *Use the range and orientation sent by the radar (RSD)* so they follow the radar's own RSD sentence.

## Remote control (radar keyboard)
Uses a **separate** serial port (never the radar data input). The command format for the radar is defined later;
RadarLink sends exactly the bytes configured. Safeguards:
1. Commands are defined only in the window on the radar PC (name + ASCII or hex data); the web page can only press them.
2. Remote use needs **sign-in on**, a **control password**, and the **Allow remote control** switch in the window,
   which is off at every start and turns itself off after the idle time (default 30 min).
3. Rate limited; every command (sent or refused) is written to `control_log.csv`.
4. The window's test terminal can send raw text/hex locally to work out the radar's format; replies are shown.

## Virtual camera (optional)
Other software on the radar PC can receive the picture as a camera named **OBS Virtual Camera** while
RadarLink uses the capture card: Stream tab, *Virtual camera*. Picture *full* = the whole capture picture,
*sent* = the picture sent to viewers. Needs **OBS Studio** installed (it provides the driver; OBS does not need to
run) and the `pyvirtualcam` package, which `install.bat` tries to install as an optional step.
RadarLink works normally without either.

## OceanEye / other software
`GET /api/site` returns the site name and antenna position, version, stream URLs, picture size and the radar
circle in picture pixels (`cx`, `cy`, `r`) with range, orientation and north correction. Each MJPEG part carries
`X-Timestamp` (Unix seconds) and `X-Capture-UTC` headers. In circle mode, black outside the circle means "no data".

## Notes
- The target overlay and data boxes are monitoring aids only - **not for navigation**; the radar display is the reference.
- Take the video from the radar's external monitor output (use a VGA/DVI splitter) so the bridge display is unaffected.
- For access over the internet, use a VPN (WireGuard, Tailscale, ZeroTier) instead of exposing the port directly.
- RadarLink is an independent tool and is not affiliated with Furuno.

---
© 2026 LCDR (L) WKMND Bandara. All rights reserved. Unauthorised copying, modification or distribution is not permitted.
