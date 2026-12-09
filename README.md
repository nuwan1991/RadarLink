# RadarLink

Captures the radar picture (e.g. Furuno FAR-2157) through a USB video capture card (UVC, appears as a camera) and streams it over IP to a remote location.

## Features
- Live MJPEG stream viewable in any web browser, VLC, or the included viewer
- Snapshot endpoint and periodic snapshot archive (one folder per day)
- Optional UTC timestamp overlay, crop and scaling
- Bandwidth control (frame rate, JPEG quality, scale) — suitable for VSAT links
- Basic password protection (optional)
- Automatic reconnect if the capture card or video signal is lost
- **Configuration window** with live preview, device detection, bandwidth presets and status
- **Web settings page** (`/settings`) — change stream, capture and serial settings remotely
- **Radar serial data** — reads NMEA 0183 / IEC 61162 from the radar (tracked targets TTM/TLL,
  own ship OSD, heading, position, AIS) via a USB-serial adapter, shows a target table under the
  live picture and shares the raw sentences over TCP (port 10110) for OpenCPN and similar apps

![RadarLink window](docs/screenshot.png)

## Install (Windows, radar-side PC)
1. Install Python 3 from python.org (tick **Add Python to PATH**).
2. Put all files in one folder, e.g. `C:\RadarLink`.
3. Right-click `install.bat` → **Run as administrator** (installs OpenCV, opens firewall port 8080, lists capture devices).
4. Double-click `start_radarlink.bat` to open the RadarLink window.
5. **Capture** tab: press **Detect**, pick the capture card number and resolution.
   **Network** tab: change the password. Then press **▶ Start streaming**.
6. Optional: **Archive & System** tab → *Run RadarLink when Windows starts* + *Start streaming automatically*.

Settings are saved in `radarlink_config.json`. `start_radarlink_console.bat` runs without a window (command-line mode).

## The window
| Area | What it does |
|---|---|
| Top buttons | Start / Stop, Apply (restart with new settings), Save, open web viewer, save snapshot; LIVE / NO SIGNAL indicator |
| Capture tab | Device detection & selection, resolution, MJPG mode, crop region |
| Stream tab | Frame rate, JPEG quality, scale, timestamp (apply live), bandwidth presets LAN / Normal / VSAT |
| Network tab | Listen address, port, login, and the addresses remote viewers should open |
| Archive & System tab | Snapshot archive folder & interval, autostart, run at Windows startup |
| Serial tab | Radar serial port, baud rate, NMEA TCP port, live serial status |
| Status bar | Input resolution, fps, frame size, estimated bandwidth per viewer, viewers connected |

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
| `http://<IP>:8080/settings` | Web settings page (stream, capture, serial) |
| `http://<IP>:8080/api/targets` | Tracked targets + own ship (JSON) |
| `http://<IP>:8080/api/nmea` | Last 100 NMEA sentences (JSON) |
| `http://<IP>:8080/nmea/raw` | Live raw NMEA text stream |
| `tcp://<IP>:10110` | Raw NMEA sentences for OpenCPN etc. (when serial is enabled) |

Changes made on the web settings page are saved to `radarlink_config.json` and appear in the window.
Network address, port and login can only be changed in the window on the radar PC.
**If login is off, anyone who can open the page can change the settings** — the page shows a warning.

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
| `--crop X Y W H` | Crop region |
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
3. **Serial** tab: press **Find**, choose the COM port, set the baud rate (38400 for IEC 61162-2,
   4800 for IEC 61162-1 — check the radar's I/O settings), tick *Read radar serial data*, **Apply**.
4. Targets appear under the live picture. In OpenCPN add a network connection: TCP, the PC's
   address (e.g. its Tailscale IP), port 10110.
5. For other computers on the LAN to use port 10110, allow it in the Windows firewall (as administrator):
   `netsh advfirewall firewall add rule name="RadarLink NMEA 10110" dir=in action=allow protocol=TCP localport=10110`

## Notes
- Take the video from the radar's external monitor output (use a VGA/DVI splitter) so the bridge display is unaffected.
- For access over the internet, use a VPN (WireGuard, Tailscale, ZeroTier) instead of exposing the port directly.
- RadarLink is an independent tool and is not affiliated with Furuno.
