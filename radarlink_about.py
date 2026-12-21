# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""
Product identity, designer credit, contact details, user guide and the designer
photo. Kept inside the program (not in an editable settings file) on purpose.
"""
import base64, json, os, sys

APP_NAME = "RadarLink"
TAGLINE = "Radar Capture & Remote Monitoring"
VERSION = "2.2.3"
DESIGNER = "LCDR (L) WKMND Bandara"
CREDIT = f"{APP_NAME} by {DESIGNER}"
DESIGNED_BY = f"Designed by {DESIGNER}"
COPYRIGHT = f"© 2026 {DESIGNER}. All rights reserved."
COPYRIGHT_ASCII = f"(c) 2026 {DESIGNER}. All rights reserved."

ROLE = "Designer & Developer"
# Example contact details. The real ones, and the real photo, are not in the source code (it is public): they are read
# from Credit_details (git-ignored; contact.json and photo.png) and build_release.py puts them into the programs.
CONTACT = [
    ("Email", "email@example.com"),
    ("Mobile", "+00 000 000 000"),
    ("Organisation", "Organisation / Unit"),
    ("Location", "City, Country"),
]


def credit_dir():
    """Folder with the designer's real photo and contact details: inside the built program, or beside the source."""
    if getattr(sys, "frozen", False):
        return os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)), "credit")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "Credit_details")


def read_contact(folder):
    """contact.json -> [(name, value), ...]; None when it is missing or not usable."""
    try:
        with open(os.path.join(folder, "contact.json"), encoding="utf-8") as f:
            rows = [(str(k)[:40], str(v)[:200]) for k, v in json.load(f).items() if str(v).strip()]
        return rows or None
    except (OSError, ValueError, AttributeError):
        return None


CONTACT = read_contact(credit_dir()) or CONTACT

# Placeholder designer photo (256x256 PNG). Replaced with the real photo before distribution.
PHOTO_PNG_B64 = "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"


def photo_png():
    """The designer photo (PNG): the real one when it is there, else the example picture."""
    try:
        with open(os.path.join(credit_dir(), "photo.png"), "rb") as f:
            data = f.read()
        if data[:4] == b"\x89PNG":
            return data
    except OSError:
        pass
    return base64.b64decode(PHOTO_PNG_B64)


NOT_FOR_NAVIGATION = "Remote monitoring aid - not for navigation. The radar display is the reference."

# (title, paragraphs). Shown in the window's About & Help tab and on the /about web page.
GUIDE = [
    ("Quick start", [
        "Connect the radar's monitor output to the USB capture device (use a VGA, DVI or HDMI splitter so that the radar display is not affected).",
        "Open RadarLink. On the Capture tab press Search, choose the capture device, then press Start streaming.",
        "Open the web address shown at the bottom of the RadarLink window on any computer or phone in the same network.",
    ]),
    ("Basic screen and administrator sign-in", [
        "Ordinary users get the basic screen: capture device, start and stop, add track, mark, snapshot, full screen and operator. Press Administrator sign-in to see every setting. The window goes back to the basic screen on Sign out, or after 10 minutes without use.",
        "The basic screen is used once the user list (Network tab) has an administrator with an own password. It can be turned off there.",
    ]),
    ("Web address", [
        "The address for viewers is at the bottom of the basic screen. Copy puts it on the clipboard; Show opens it in large letters with a code for a phone camera. On a web page, press your name at the top.",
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
        "In full screen the menu is at the top. It hides after 5 seconds; move the mouse or touch the screen to bring it back. Esc leaves full screen.",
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
