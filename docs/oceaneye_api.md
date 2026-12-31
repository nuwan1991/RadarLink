# RadarLink → OceanEye interface (API v1)

RadarLink by LCDR (L) WKMND Bandara
© 2026 LCDR (L) WKMND Bandara. All rights reserved.

Every RadarLink site offers the same fixed interface. OceanEye connects to each site directly.

- Base address: `http://<site address>:<port>/oe/v1/` (port 8080 by default).
- The version is in the path. A later incompatible change would be `/oe/v2/`, and `/oe/v1/` keeps working.
- All answers are JSON unless they are pictures. Times are UTC: `time_utc` / `frame_utc` are ISO 8601,
  and `t` values are Unix seconds.
- Positions on the picture are in pixels of the picture **as sent** (capture area applied).
  `geometry` says how pixels map to range and bearing.

## HTTPS

A site can have HTTPS turned on (RadarLink window, Network tab). The base address is then
`https://<site address>:<port>/oe/v1/`, using the same port.

The site makes its own self-signed certificate, so normal certificate checks fail. OceanEye should do
one of these:
- trust that site's certificate file, `certs/radarlink.crt` on the radar PC, or
- compare the certificate's SHA-256 fingerprint with the one shown in the window ("Copy fingerprint").

Don't turn checking off. The fingerprint changes only when someone presses "New certificate" at the site.

## Sites reached through the relay

A site that cannot accept incoming connections (for example on Starlink) connects out to RadarLink Relay
in the operations room (see [outward_connection.md](outward_connection.md)). OceanEye then reaches that site at

```
http(s)://<operations room PC>:<site port>/oe/v1/        (one port per site: 8101, 8102 …)
```

The relay passes traffic through unchanged. The same access key, the same `/oe/v1/` interface and, with
HTTPS, the same site certificate and fingerprint apply.

So OceanEye should store an address and port for each site, and identify sites by `site.id` from `info`,
not by address.

## Access key

Each OceanEye installation gets its own key. Create keys in the RadarLink window (OceanEye tab → New key…).
A key is shown only once. Only a hash of it is stored. It can be turned off or deleted at any time.
During a trial the administrator may type a short key of 3 or more characters instead of the long random one
(setting "Short passwords (trial)"). After 10 wrong keys from one address within 5 minutes, that address is
refused for 5 minutes (status 429), even with the right key.

Send the key with every request, in any of these ways:

```
X-RadarLink-Key: rlk_...
Authorization: Bearer rlk_...
?key=rlk_...            (only where headers cannot be set, e.g. an <img> URL - it may end up in logs)
```

| Status | Meaning |
|---|---|
| 401 | Missing, wrong or turned-off key |
| 429 | Too many wrong keys from this address - wait 5 minutes |
| 403 | OceanEye interface turned off at the site, or alarms requested but not shared |
| 404 | Unknown endpoint or unsupported API version |
| 400 | Bad parameter |
| 503 | No picture yet |

Requests from web pages on other addresses are allowed (CORS `*`, with `X-RadarLink-Key` and
`Authorization` allowed as request headers). The headers `X-Timestamp` and `X-Capture-UTC` can be read.

## Endpoints

| Endpoint | Returns |
|---|---|
| `GET /oe/v1/info` | API name and version, site, list of endpoints, whether alarms are shared |
| `GET /oe/v1/health` | Site health (below) |
| `GET /oe/v1/state` | Everything in one call: `site`, `health`, `geometry`, `targets`, `tracks` |
| `GET /oe/v1/geometry` | `area_mode`, picture `width`/`height`, `geometry`, `area_blacked_out` (true: the site has blacked out part of the picture, echoes there are not visible) |
| `GET /oe/v1/targets` | Radar targets (TTM/TLL from the radar's serial output) and own ship |
| `GET /oe/v1/tracks` | Manual tracks and groups; `alarms` included only when sharing is on |
| `GET /oe/v1/alarms` | Track alarms (403 unless "Send track alarms to OceanEye" is on) |
| `GET /oe/v1/picture` | Latest clean picture (JPEG; `?fmt=png` gives PNG when the site has PNG on) |
| `GET /oe/v1/stream` | Clean live stream, `multipart/x-mixed-replace` (MJPEG; `?fmt=png` as above) |
| `GET /oe/v1/recording` | Recording status and recorded days |
| `GET /oe/v1/recording/list?from=&to=` | Times (`t`) of recorded pictures between two Unix times (up to 5000) |
| `GET /oe/v1/recording/meta?t=` | What was stored with the picture nearest `t`: geometry, own ship, targets, tracks |
| `GET /oe/v1/recording/picture?t=` | The recorded picture nearest `t`, without the credit strip |

Pictures carry the headers `X-Timestamp` (Unix seconds) and `X-Capture-UTC` (ISO time).
Each part of the stream carries the same headers.

The pictures and the stream are clean: no timestamp, overlay or credit is drawn on them.
OceanEye draws its own.

### info

```json
{"api": "radarlink-oceaneye", "api_version": 1, "app": "RadarLink", "time_utc": "2026-12-12T09:44:00.000Z",
 "site": {"id": "site-833c50583895", "name": "Galle", "lat": 6.03, "lon": 80.21,
          "time_zone": {"offset_h": 5.5, "label": ""}},
 "endpoints": {"health": "/oe/v1/health", "...": "..."}, "alarms_enabled": false}
```

`site.id` never changes for an installation. Use it as the site's key in OceanEye.

### health

```json
{"time_utc": "...", "uptime_s": 3600, "ok": true,
 "signal": {"ok": true, "fps": 3.5, "frame_age_s": 0.3, "frame_utc": "...", "width": 1280, "height": 1024, "device": 0,
            "changing": true, "unchanged_s": 0},
 "serial": {"enabled": true, "connected": true, "rate": 9.5, "error": ""},
 "recording": {"on": true, "interval": 30, "count": 1200, "bytes": 52000000, "max_bytes": 5368709120,
               "oldest": 1797027189.8, "newest": 1797068659.8, "covers_days": 35.2, "error": ""},
 "disk": {"free_gb": 120.5, "total_gb": 250.0},
 "program": {"state": "ok", "version": "2.0.0", "error": null, "changed": 0, "checked": 1797068600.2},
 "viewers": 2, "tracks": {"count": 3, "groups": 1, "alarms_active": 1,
                          "ai": {"state": "running", "name": "Harbour detector", "version": "0.3"}}}
```

`tracks.ai` (from 2.2.0): the AI's `state` is `off`, `missing`, `unapproved`, `error`, `waiting`, `running` or `slow`.

`ok` is true when there is a live picture that changes and the radar serial data is connected (if it is used).

`signal.changing` (from 2.2.4) is false when the radar picture has stayed exactly the same for longer than the time set at the site
(60 s unless changed); `unchanged_s` is for how many seconds, 0 while it changes. The picture may then be old although `signal.ok` is true:
OceanEye should show "Radar picture is not changing".

`program` (from RadarLink 2.0.0) is the result of the site's program-files check. It is `null` until the
first check has finished, a few seconds after start-up.

| `state` | Meaning |
|---|---|
| `ok` | The program files match the signed RadarLink release |
| `modified` | Files were changed, added or removed, or the signature does not match; `changed` is how many. The site keeps running. |
| `single` | Running from the single-file exe, which has no separate program files to check |
| `unsigned` | The installed program's signed file list is missing |
| `source` | Running from Python source (normal during development); `version` is `null` |
| `error` | The check could not run; see `error` |

`checked` is when the check ran (Unix seconds). `version` is the RadarLink version at the site. OceanEye should show it for each site, and show a clear
warning when `state` is `modified`.

### geometry

```json
{"area_mode": "circle", "width": 1024, "height": 1024,
 "geometry": {"width": 1024, "height": 1024, "cx": 512, "cy": 512, "r": 500,
              "range_nm": 6.0, "orientation": "N", "north_corr": 0.0, "range_source": "RSD"}}
```

Here `cx`, `cy` is the radar centre and `r` is the pixel radius of `range_nm`.
`orientation` is `N` (north-up), `H` (head-up) or `C` (course-up).
`north_corr` is a calibration rotation in degrees.
`range_source` is `RSD` when the range comes from the radar, otherwise `manual`.

### tracks

```json
{"time_utc": "...", "alarms_enabled": true,
 "tracks": [{"id": "T3", "name": "Pilot boat", "note": "inbound", "state": "tracking", "quality": "good", "by": "radar PC",
             "x": 361.1, "y": 524.4, "vx": 340.2, "vy": 498.0, "age_s": 0.6,
             "brg": 247.3, "dist": 3.54, "spd": 13.1, "crs": 336.4, "cpa": 3.42, "tcpa": -2.4,
             "lat": 6.92716, "lon": 79.76951, "danger": false}],
 "alarms": [{"id": "T3-1797016121", "track": "T3", "name": "Pilot boat", "kind": "lost",
             "text": "Track lost - no echo where expected", "t": 1797016121.2,
             "active": true, "acked": false, "age_s": 65}]}
```

| Field | Meaning |
|---|---|
| `state` | `tracking`, `lost`, `confused`, `jumping`, or `check` (from 2.2.0: the picture changed as a whole, tracks are held until the range is confirmed) |
| `type` | From 2.2.0: `unknown`, `merchant`, `fishing`, `naval` or `small`. Set by the operator. |
| `identity` | From 2.2.0: `unknown`, `friendly`, `neutral`, `suspect` or `hostile`. Set by the operator. |
| `quality` | From 2.2.0: `good`, `weak`, `estimated` (no echo at the moment, position predicted) or `lost` |
| `ai` | From 2.2.0: `null`, or `{"name", "version", "sure"}` when the track was started from an AI suggestion |
| `common` | From 2.2.0: `null`, or the number the target has at every site after a handover between sites: the first site's name and its track number, e.g. `Site A T4`. Use it to join the same target seen by several sites. |
| `age_s` | Seconds since the echo was last seen |
| `brg` | True bearing from the radar, in degrees |
| `dist` | Distance from the radar, in NM |
| `spd` / `crs` | Speed in knots and true course |
| `cpa` / `tcpa` | Closest point of approach (NM) and time to it (minutes) |
| `lat` / `lon` | From the site position, or own-ship GPS if the radar sends it |
| `x`, `y` | Position on the picture |
| `vx`, `vy` | End of the vector on the picture |
| `danger` | CPA/TCPA inside the site's danger limits |

Alarm fields:
- `active: false` means the track recovered.
- `acked: true` means an operator silenced it.

- `kind` is the state that raised the alarm. From 2.2.0 it can also be `zone` (the track or group entered or left a
  guard zone; `zone` is then the id of the zone, and `active: false` means it is over) and `splitting` (groups only).
- `track` is the id of the track, or of the group (`G1`) when the alarm belongs to a group.
- From 2.2.0 `kind` can be `handover` (a target handed over by another site is expected, was rejected, or was not
  answered in time). `track` is then `ho:` and the handover's number, not a track id.

#### groups (from 2.2.0)
Several echoes followed and labelled as one. They are a separate list beside `tracks`, so a program that reads only
`tracks` sees no change. A group has the fields of a track, and these:

```json
"groups": [{"id": "G1", "name": "Fishing fleet", "kind": "moving", "type": "fishing", "identity": "neutral",
            "x": 412.0, "y": 388.5, "a": 46.2, "b": 31.0, "ang": 30.0,
            "long_nm": 1.1, "wide_nm": 0.74, "ang_true": 30.0,
            "count": 5, "count_by": "estimate", "tracks": ["T3"], "state": "tracking", "brg": 301.2, "...": "..."}]
```

| Field | Meaning |
|---|---|
| `kind` | `moving` (follows its echoes) or `fixed` (an area that stays, such as a fishing ground) |
| `x`, `y`, `a`, `b`, `ang` | The ellipse on the picture: centre, half axes in pixels, and the angle of axis `a` clockwise from up |
| `long_nm`, `wide_nm`, `ang_true` | The same shape in NM (full length and width) and the true direction of its length |
| `count`, `count_by` | Number of targets: RadarLink's `estimate` from separate echoes, or typed by the `operator` |
| `tracks` | Ids of the single tracks inside it |
| `state` | As for a track, and `splitting` (an echo has left the group) |
| `quality` | As for a track, or `fixed` |
| `cpa`, `tcpa` | Of the nearest edge of the group, not its centre |

Places and guard zones are not sent. Guard zone alarms are, with the other alarms.

Values that are not known yet are `null`. From 2.2.0 this includes `crs` of a target that hardly moves.

### operator on duty (from 2.1.0)
`health`, `targets` and `state` carry `operator`: the person on duty at the radar PC, or `null` when nobody
is selected (it is optional, and nobody is selected after a restart).

```json
"operator": {"number": "12345", "rank": "LCDR (L)", "name": "Bandara", "since_utc": "2026-12-16T18:30:12Z"}
```

- Each entry in `tracks` has its own `operator`: who was on duty when the track was added (or `null`).
- `recording/meta` has the `operator` who was on duty when that picture was taken.
- `targets` also has `site`, `range_nm`, `range_source` and `frame_age_s` (age of the picture), so one call
  gives the location, range, age and operator together.

These are personal details. They are sent with the access key only, and to web users only when login is on.
Use HTTPS or the RadarLink Relay. The NMEA feed (TCP 10110) does not carry them.

### targets

```json
{"time_utc": "...", "own": {"hdg": 123.4, "cog": 125.0, "sog": 10.5, "lat": 6.85, "lon": 79.87, "age_s": 0.4},
 "targets": [{"num": 1, "name": "MV ALPHA", "brg": 54.0, "brg_ref": "T", "dist": 3.25, "spd": 12.4, "crs": 215.0,
              "cpa": 0.85, "tcpa": 14.2, "units": "N", "status": "tracking", "age_s": 0.3}]}
```

The radar's own targets are passed on as received. `units` is `N` (nautical miles), `K` (kilometres)
or `S` (statute miles), and applies to `dist`, `spd` and `cpa`.

## Suggested use by OceanEye

1. Read `info` once. Store `site.id`.
2. Read `state` every 1–2 s, or `health` every 10 s plus `tracks` every 1–2 s.
3. Show the picture with `stream` (or poll `picture`). Use `geometry` to place it on the chart.
4. For history, list times with `recording/list`, then fetch `recording/picture` and `recording/meta`.
