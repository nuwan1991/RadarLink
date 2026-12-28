# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""
Product identity, designer credit, contact details, user guide and the designer
photo. Kept inside the program (not in an editable settings file) on purpose.
"""
import json, os, struct, sys

import radarlink_release as rrelease

APP_NAME = "RadarLink"
TAGLINE = "Radar Capture & Remote Monitoring"
VERSION = "2.2.4"
DESIGNER = "LCDR (L) WKMND Bandara"
CREDIT = f"{APP_NAME} by {DESIGNER}"
DESIGNED_BY = f"Designed by {DESIGNER}"
COPYRIGHT = f"© 2026 {DESIGNER}. All rights reserved."
COPYRIGHT_ASCII = f"(c) 2026 {DESIGNER}. All rights reserved."

ROLE = "Designer & Developer"


# The contact details and the photo are private and not in the program: it can be downloaded by anyone. They come from
# * the folder "credit" of this installation, filled by Import settings (radarlink_transfer), or
# * Credit_details beside the source code (git-ignored).
# Without them the name and rank are shown, with the RadarLink icon.
def site_credit_dir():
    """Folder of this installation for the imported photo and contact details."""
    base = rrelease.program_dir()
    return os.path.join(base, "RadarLink data", "credit") if rrelease.single_file() else os.path.join(base, "credit")


def credit_dirs():
    out = [site_credit_dir()]
    if not getattr(sys, "frozen", False):
        out.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "Credit_details"))
    return out


def read_contact(folder):
    """contact.json -> [(name, value), ...]; None when it is missing or not usable."""
    try:
        with open(os.path.join(folder, "contact.json"), encoding="utf-8") as f:
            rows = [(str(k)[:40], str(v)[:200]) for k, v in json.load(f).items() if str(v).strip()]
        return rows or None
    except (OSError, ValueError, AttributeError):
        return None


def good_photo(data):
    """A square PNG of 64 to 1024 pixels."""
    if data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 24:
        return False
    w, h = struct.unpack(">II", data[16:24])
    return w == h and 64 <= w <= 1024


def read_photo(folder):
    try:
        with open(os.path.join(folder, "photo.png"), "rb") as f:
            data = f.read()
        return data if good_photo(data) else None
    except OSError:
        return None


def read_credit(folder):
    """(contact rows or None, photo or None) of one folder."""
    return read_contact(folder), read_photo(folder)


CONTACT = next((c for c in map(read_contact, credit_dirs()) if c), [])


def real_photo():
    """The designer photo (PNG), or None."""
    return next((p for p in map(read_photo, credit_dirs()) if p), None)


def photo_png():
    """The designer photo, or the RadarLink icon when there is none."""
    data = real_photo()
    if data is None:
        base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(base, "assets", "icon.png"), "rb") as f:
            data = f.read()
    return data


NOT_FOR_NAVIGATION = "Remote monitoring aid - not for navigation. The radar display is the reference."

# (title, paragraphs). Shown in the window's About & Help tab and on the /about web page.
GUIDE = [
    ("Quick start", [
        "Connect the radar's monitor output to the USB capture device (use a VGA, DVI or HDMI splitter so that the radar display is not affected).",
        "Open RadarLink. On the Capture tab press Search, choose the capture device, then press Start streaming.",
        "Open the web address shown at the bottom of the RadarLink window on any computer or phone in the same network.",
    ]),
    ("Radar pictures from a window or display", [
        "Administrator, Capture tab, Radar pictures, Add: take the picture from a capture card, one window (for example VNC), a whole display or a marked area. Press Test picture, click the radar centre and a point on its edge, and enter the range and position. Each radar picture keeps its own settings.",
        "The operator chooses only the name at the top left and presses Start. Changing the radar picture ends the tracks of the picture before.",
        "One window is the best choice: it may be behind other windows, but it must not be minimised or closed. A whole display or marked area shows everything in front of it, private messages too, and is black while the PC is locked or the display is off.",
    ]),
    ("Picture that stops changing", [
        "When the radar picture stays exactly the same for 60 seconds, NOT CHANGING is shown to everybody and sent to OceanEye: the picture may be old. Check the radar, the cable, or the VNC connection. The administrator can change the time or turn the warning off (Capture tab).",
    ]),
    ("Settings file", [
        "Administrator, System tab: Export settings writes one text file with the whole set-up of this site. Copy it to a pen drive or send it. It is not encrypted: keep it in a safe place.",
        "On a new computer RadarLink asks at the first start: press Import settings, choose the file, enter the administrator password of the file, check the list and press Import. For another site choose Another site, and enter its name and position afterwards.",
        "Go back to previous settings undoes the last import. The keys for the relay, remote control, recordings and handover are not in the file and are entered again.",
    ]),
    ("Basic screen and administrator sign-in", [
        "Ordinary users get the basic screen: radar picture, start and stop, add track, mark, snapshot, full screen and operator. Press Administrator sign-in to see every setting. The window goes back to the basic screen on Sign out, or after 10 minutes without use.",
        "The basic screen is used once the user list (Network tab) has an administrator with an own password. It can be turned off there.",
    ]),
    ("Web address", [
        "The address for viewers is under Web address, on the left of the window or at the bottom. Copy puts it on the clipboard; Show opens it in large letters with a code for a phone camera. On a web page, press your name.",
        "The address follows a change of the network by itself, and the administrator is told. With HTTPS the certificate must then be renewed (Network tab, New certificate).",
        "An address typed with http:// is sent on to https:// when HTTPS is on.",
    ]),
    ("Operator on duty", [
        "Press the operator button, then New operator the first time, or pick your name from the list. Number, rank and name are saved with every recorded picture, snapshot, clip and track, and are sent to OceanEye and to signed-in web users.",
        "It is optional: without an operator everything works, with an amber reminder. Nobody is selected after a restart.",
    ]),
    ("Show / Hide and full screen", [
        "Show / Hide chooses what this screen shows: the tracks table, the track list in full screen, labels, and the site, time and operator. Clean picture hides everything with one press and Restore the display brings it back. Tracking goes on, and other screens do not change.",
        "The tracks table can be closed with its Close button and opened again with the Tracks button.",
        "On a wide screen the buttons are left and right of the radar, so that the radar uses the full height; on other screens they are above and below it. In full screen only the radar is shown; the menu at the top of the radar PC hides after 5 seconds; move the mouse or touch the screen to bring it back. Esc leaves full screen.",
    ]),
    ("Alerts", [
        "Alerts are off when RadarLink starts and at each sign-in, unless the administrator chose otherwise (Overlay tab). Press Alerts off to turn on the messages and the sound for your own screen. Tracks in alert keep their colour, and every alert is written to the track history, also while alerts are off.",
        "Silence on an alert message stops the sound and takes it off the screen. The track stays marked, and a new alert shows again.",
    ]),
    ("Snapshot", [
        "Choose With tracks and labels, or Radar picture only. Both show the time, the operator and the RadarLink credit, and always the whole picture, also when the view is zoomed. The live picture of the viewers does not change.",
    ]),
    ("Labels, groups and guard zones", [
        "Type and identity are chosen by you; RadarLink never guesses them. Blue circle: friendly. Green square: neutral. Yellow triangle: suspect. Red diamond: hostile. White four-leaf: unknown. An amber ring means an alert, a red ring a dangerous CPA.",
        "Mark, Group of targets: draw round the echoes, drag the points to change size and angle, press Done. The group follows its echoes as a whole, or stays in place if you choose so. The number of targets is an estimate unless you type it. Echoes that touch each other count as one.",
        "Mark, Guard zone: an alert when a track or group enters, or leaves if you choose so. Ships without a track give no alert.",
        "Mark, Save track history (CSV): who marked or changed what and when, and the alerts. The file opens in Excel.",
    ]),
    ("Tracks", [
        "Press + Track and touch the target, or right-click it. RadarLink follows it and shows bearing, range, speed, course and CPA. Good: followed well. Weak: new or often missing. Estimated: no echo at the moment, the position is predicted (broken outline).",
        "When the echo is not found again in time (30 s unless the administrator changed it) the track is marked as lost. Press Reposition and touch the target, or press Confirm or Delete.",
        "When you change the range on the radar, press the Range button and choose the new range. It is not needed when the radar sends its range on the serial cable. If the picture changes and the range was not entered, tracks are held until you choose the range or confirm it.",
        "Administrator: draw areas to ignore over land and fixed objects (Overlay tab). Echoes inside them are not followed. With Black out, the area is also black on every screen, in recordings and in OceanEye, and the note Area blacked out is shown: echoes inside it, ships too, cannot be seen.",
    ]),
    ("AI suggestions", [
        "An AI put in the ai folder (an ONNX model or its own program) can suggest new targets with a dashed box and its certainty. Nothing is tracked until an operator accepts a suggestion. The administrator must approve an AI before it runs (AI tab); see docs/ai_guide.md.",
    ]),
    ("Handover between sites", [
        "Administrator, System tab: Invite a site gives a code for the other site's administrator, who enters it with Enter a code. Each pair of sites has its own key; every message is encrypted, through the operations room relay or directly.",
        "Right-click a track, Hand over to, and choose the site. The other site sees it as expected (orange broken circle) and a square on the echo it suggests. Right-click it there: Accept on the suggested echo, Accept on the echo here, or Reject with a reason. Nothing is accepted by itself.",
        "Both sites keep the same common number. Not answered in time: an alert at both sites. After acceptance the sending site deletes the track when it leaves its range.",
    ]),
    ("Security", [
        "Web pages open a sign-in page; a sign-in ends after 30 minutes without use. Sign-ins, wrong passwords, settings and key changes are in the security log (Network tab).",
        "Passwords need 8 characters. For a trial, 'Short passwords (trial)' (Network tab) allows 4, and OceanEye keys of 3 typed by the administrator. Turn it off before real use.",
        "Keys in the settings file are protected by Windows and can only be opened on this PC. Recordings can be encrypted (Recording tab): keep the recovery key shown once.",
    ]),
    ("Picture area", [
        "Full picture sends everything. Rectangle sends a part of it. Radar circle sends only the round radar picture; everything outside it is plain black, which needs almost no data.",
        "Set the rectangle or the circle on the web Settings page: drag a rectangle, or click the centre of the circle and then a point on its edge. Each viewer can choose the background colour outside the circle.",
    ]),
    ("Data boxes", [
        "Data boxes copy small parts of the full radar screen (range, heading, alarms, target lists) and show them in the corners of the picture.",
        "A box is sent again only when its content changes, so it needs almost no data. Draw them on the web Settings page (up to 8).",
    ]),
    ("Radar targets", [
        "When radar serial data (TTM or TLL) is connected, the targets of the radar are drawn on the picture with speed vectors. A red blinking target has a CPA below the limit within the TCPA limit.",
        "Set the radar circle (centre and edge), the range in NM and the orientation on the web Settings page. If the radar sends RSD, range and orientation follow the radar by themselves.",
        NOT_FOR_NAVIGATION,
    ]),
    ("Data use", [
        "Use the presets: Local network (10 fps), Standard (5 fps) or Satellite link (1 fps, smaller). The status line shows the data rate for each viewer.",
        "The radar circle and a lower picture quality save the most.",
        "The live page gets only the changed parts of the picture. Each viewer can choose High, Medium, Low or Data only. System tab, Remote connections: the best picture quality for viewers outside this network and an optional monthly limit, with the data used.",
    ]),
    ("Remote viewing", [
        "Over the internet use Tailscale (or another VPN): install it on this PC and on each viewing device with the same account, then open the Tailscale address of this PC.",
        "Turn on Require sign-in (Network tab) before real radar data is shared.",
    ]),
    ("Serial data and remote control", [
        "Radar data input (Serial tab) is read-only: NMEA sentences from the radar, shared on TCP port 10110 for chart programs.",
        "Remote control (Control tab) uses a separate serial port. It works only when allowed at this PC, needs the sign-in and the control password, sends only the commands set up at this PC, and every command is logged.",
    ]),
    ("Troubleshooting", [
        "NO SIGNAL: check the cable and the radar output, press Search and choose the right device. Device numbers can change after the USB cable is plugged in again.",
        "Another computer cannot connect: check the Windows firewall rule for the port (Network tab) and that Listen address is 0.0.0.0.",
        "Over Starlink: incoming connections are blocked by the Starlink router. Use Tailscale.",
    ]),
]
