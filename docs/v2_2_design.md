# RadarLink 2.2.0 — design for approval

RadarLink by LCDR (L) WKMND Bandara
© 2026 LCDR (L) WKMND Bandara. All rights reserved.

Status: **final**, approved by the designer 2026-12-17. Stages 1 (tracking), 2 (labels, groups, guard zones), 3 (replaceable AI), 4 (security), 5 (bandwidth and relay) and 6 (handover between sites) are built; 7 (full test, documents and build) makes
release 2.2.0. Still to try on the real radar: tracking, the data saving and handover between two real sites (section 10).

## 1. Tracking
- Each track is kept as a real position (bearing and distance from the radar, and latitude/longitude when the
  site position is known), not as a point on the picture. It is placed again after a change of range,
  capture area or picture size.
- RadarLink must know the present range. It comes from the radar's serial data when connected, otherwise from
  the range set in RadarLink. Without serial data a range change on the radar must be entered by the
  operator. If the picture suddenly changes as a whole, tracks are held and the operator is asked to check
  the range.
- Movement is predicted. Through a short fade or a crossing the track continues as "estimated", and the alarm
  comes if the echo is not found again in time.
- Close echoes are matched to all tracks together, so two tracks cannot take the same echo.
- The search area has an upper limit, so a lost track does not take over another ship.
- Quality of each track: good, weak, estimated or lost.
- Past positions shown as a dotted trail (length adjustable, can be hidden).
- Ignore areas: places such as land and fixed objects, marked by the admin, where echoes are not followed.
- After a restart, position, course and speed are restored and shown as estimated until the echo is seen.

## 2. Labels
- Type: merchant, fishing, naval, small craft, unknown.
- Identity: friendly, neutral, suspect, hostile, unknown. Each has its own colour **and** symbol shape.
- Both start as unknown. They are set by the operator, never guessed by RadarLink.
- The operator chooses what labels show (name, type, course, speed, distance, CPA).
- Labels move aside so that they do not cover each other.
- Fixed labels for places (buoy, rock, harbour).
- History of each track: who changed what and when, saved on disk, with export to CSV (opens in Excel).
- New fields are added to the OceanEye interface; the existing fields stay as they are.

### Groups (clusters)
- The operator draws a circle or an ellipse around one or many echoes and labels it as one group: name, note,
  type and identity, as for a track. An ellipse can be turned to any angle. Works with mouse and touch.
- The group can be moved, resized, renamed or dropped afterwards.
- Two kinds, chosen when marking:
  - **Moving** (default): the shape follows the echoes inside it as a whole, with course, speed and CPA of the group.
  - **Fixed**: the shape stays at its place, for example a fishing ground or anchorage.
- The label shows the number of targets. RadarLink counts the separate echoes inside as an estimate ("about 5"),
  because ships close together can appear as one echo. The operator can enter the number instead.
- Single tracks inside a group stay as they are and are listed under it. Any echo in the group can also be
  marked as its own track.
- The shape keeps its size until the operator changes it. Alarms: group lost, group splitting (echoes leaving the
  shape), and groups too close together to tell apart.
- CPA of a group is worked out from the edge of the shape, not its centre, so it is on the safe side.
- Guard zones, history, CSV export, recordings and OceanEye include groups. OceanEye receives them as a separate
  list with centre, size, angle and number of targets, so its present track list does not change.

## 3. Guard zones
- Areas drawn by an admin or operator. An alarm is raised when a followed track enters (or, if chosen, leaves).
- It watches tracks only. It does not see ships that nobody has marked, or AI suggestions not yet accepted.

## 4. Security
- HTTPS is on for new installations. Existing sites keep their setting and get a clear warning while login or
  HTTPS is off.
- Login page with log out and automatic timeout. The present login method stays for VLC and other programs.
- Security log on disk: logins, failed logins, user and settings changes.
- Keys in the settings file are protected by Windows for that PC. Moving the settings to another PC
  needs the keys entered again.
- Encrypted recordings: optional, off by default. A recovery key is shown once, because recordings cannot be
  opened without a key.
- Operator PIN: optional, switched on by the admin.

## 5. Less bandwidth
- Only the changed parts of the picture are sent, with a full picture now and then and after any gap. The old
  stream stays for VLC, OceanEye and older viewers.
- One copy per site through the relay, shared by all its viewers. The relay can then see the picture, so it is a
  setting at each site, off until the site admin allows it. Site logins still apply to each viewer.
- Link settings: High, Medium, Low and Data only (tracks and labels, no picture).
- Data used is shown (today and this month), with an optional limit that steps down the link setting.
- Savings are stated only after measuring on real radar pictures.

## 6. Replaceable AI
- An `ai` folder beside RadarLink holds the designer's AI. Replacing it needs no RadarLink update.
- RadarLink gives: the clean picture and its time, range, centre and north direction, present tracks, and serial
  data when connected.
- The AI returns, in a fixed and versioned format: position and size of each target, how sure it is (0-100 %),
  a suggested type (ship, clutter, land), and optionally which echo belongs to which track.
- Two ways to supply it:
  1. **Model file** (`.onnx`) with a small settings file that says how to read its answers. Run by the video
     library already in RadarLink. Not every ONNX model will work; RadarLink checks it when it is added.
  2. **Own program**, run separately from RadarLink, in any language. It must include all it needs to run
     offline. It exchanges data only on the same PC.
- The AI only suggests. Suggestions look different from tracks, and an operator accepts or rejects each one.
  Automatic acceptance is not in 2.2.0. An AI type suggestion never sets the identity (friendly, hostile...).
- Normal tracking never depends on the AI. If it is missing, faulty or too slow, RadarLink carries on and shows a
  message.
- Off by default. The admin approves each new or changed AI file before it runs; a file changed afterwards is
  stopped until it is approved again. An own program can do anything the Windows user can, so approve only
  trusted ones.
- AI name and version are saved with each track it suggested.
- Test mode: run an AI on old recordings without affecting live tracks.
- Training data export: recorded pictures with the operators' tracks. These need checking by a person, because
  unmarked ships are missing from them.
- A simple example and a written guide to the format are supplied. The real model is made separately.

## 7. Handover between radar sites
- A track or group can be handed from one radar site to the next when it moves out of range.
- Steps:
  1. The operator selects the target and presses **Hand over**, and chooses the next site. RadarLink also suggests
     this when a track nears the edge of the range and is heading for another site's area.
  2. The receiving site gets a message and sees the target as "expected" at its predicted position, with name, type,
     identity, note, course, speed and an area showing how uncertain the position is.
  3. When the echo appears, RadarLink suggests the match. The receiving operator **accepts** it on the right echo,
     or **rejects** it with a reason. Nothing is accepted automatically.
  4. The sending site is told the result. It keeps following the target until it is accepted and, after that, until
     it leaves its own range or the operator drops it.
- Not answered in time, or the target does not appear: both sites get an alarm.
- The target keeps one common number at all sites (the first site and its track number), and its history shows
  each handover: sites, operators and times.
- Where ranges do not overlap, the expected area grows with time. The longer the gap, the less certain the match.
- Path: through the ops room relay, or directly between sites on the internal network. Encrypted. If the link is
  down, the handover waits and the operator is told; tracking at each site carries on.
- Off by default. The admin of each site chooses which sites it may send to and receive from.
- A logged-in ops room operator can accept for a site that has nobody on duty.
- Needs at every site: RadarLink 2.2.0, correct radar position (latitude/longitude), correct north and range, and
  a correct clock. A check compares a target seen by both sites and shows the difference.
- OceanEye receives the common number, so it can show one target instead of two.

## 8. Order of work
1. Tracking
2. Labels, groups, history and guard zones
3. Replaceable AI
4. Security
5. Bandwidth and relay
6. Handover between sites
7. Full test, documents and build of 2.2.0

Each stage is tested and shown before the next one starts. Faults found in 2.1.0 are fixed first, as 2.1.1.

## 9. Not in 2.2.0
- Built-in automatic detection of new targets: later, after manual tracking is proven. An AI in the `ai` folder can
  suggest targets (section 6).
- A trained AI model.
- Bearing and distance between two points: not decided.
- Furuno keyboard commands: waiting for the command format.

## 10. Needed for testing
- A recording of 10–15 minutes of the real radar screen, with a range change and two ships passing close.
  Without it, tracking is tested only on simulated pictures, and the bandwidth saving cannot be stated.
- For handover: the position of each radar site, and later two real sites with a target seen by both. Until then it is
  tested with two simulated sites.
