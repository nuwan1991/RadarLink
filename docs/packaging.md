# RadarLink — installer, program files check and updates

RadarLink by LCDR (L) WKMND Bandara

## What a release contains
`python build_release.py` (or `build_portable.bat`) makes four files in `release\`:

| File | Use |
|---|---|
| `RadarLink-Setup-<version>.exe` | Installer for a new PC. Run it again later to repair or update by hand. |
| `RadarLink-<version>-update.rlu` | Signed update package: **Install update from file…** at a site, or offered to every site by the operations room relay. |
| `RadarLink-Offline-<version>.exe` | One file that runs directly, with nothing to install and no internet. Settings, users, recordings and logs are kept in one folder beside it, **RadarLink data**. To move RadarLink to another place, move both. Files that versions before 2.2.2 left beside the exe are not used: RadarLink starts with new settings. |
| `RadarLink-<version>-portable.zip` | Copy-and-run folder (also signed), for a PC where nothing can be installed. |

The single-file exe unpacks itself to a temporary folder at each start, so it starts a few seconds slower. It has no
program files check (`program` state `single`) and is updated by replacing the file. For a PC that runs RadarLink day
and night, the installer is the better choice; it also needs no internet.

One program does everything. `RadarLink.exe` opens the site window. `RadarLink.exe --relay` opens the
ops room relay, and the installer adds a Start menu shortcut for it.

The build needs `pip install pyinstaller` and the **release signing key**, which is outside the repository at
`%USERPROFILE%\.radarlink\release_signing.key`.

> **Back up the signing key** (for example to two USB sticks kept apart). Installed sites accept only updates
> signed with it. If it is lost, every site needs a fresh install from a build with a new key, because the
> public key is built into the program. If it is copied by someone else, they could sign updates. Keep it
> off shared drives and out of the repository.

Windows itself does not know the designer yet (the program is not code-signed). The first time it runs,
SmartScreen says *unknown publisher*: press **More info → Run anyway**.

## Icons and opening screen
- `assets\icon.png` (RadarLink) and `assets\icon_relay.png` (RadarLink Relay) are the program icons. Replace
  the picture and build again; the build makes every Windows size from it.
- The opening screen can be changed at any site without a build: put `animation.mp4`, `animation.gif`,
  `background.png` or `background.jpg` (960 x 540) in the `splash` folder beside the program. To ship a design
  with every install, put the same file in `assets\splash` before the build.
- An unreadable file is ignored and the built-in radar sweep is shown.

## Installing at a site
1. Run `RadarLink-Setup-<version>.exe` and accept the licence.
2. The default folder is `%LOCALAPPDATA%\Programs\RadarLink`, for the current Windows user, and needs no
   administrator rights.
3. Options:
   - Desktop shortcut.
   - Start menu shortcuts (RadarLink and RadarLink Relay).
   - **Allow incoming connections in Windows Firewall**. This is the only step that asks for administrator
     permission. It is not needed when the site uses only the outward connection to the operations room.
4. RadarLink appears under *Settings → Apps*, and can be removed from there.

Installing over an existing copy keeps its settings, users, recordings and certificates.
Settings, users, recordings and certificates stay in the program folder.

Silent install (for scripts):
```
RadarLink-Setup-2.0.0.exe --silent [--dir D] [--no-desktop] [--no-startmenu] [--firewall]
```

## Program files check (tamper check)
Every build lists each program file with its SHA-256 checksum in `manifest.json` and signs the list
(Ed25519, `manifest.sig`). Each time RadarLink starts, it checks:
- the signature,
- every listed file,
- that no extra program files were added to the program folder.

The result is shown:
- in the window, under **System → Program and updates**, with a warning when anything differs,
- to web viewers in `/api/site` → `program`,
- to OceanEye in `/oe/v1/health` → `program` (`ok`, `modified`, `unsigned`, `single` or `source`).

A modified copy keeps running, so radar monitoring does not stop, but it is clearly flagged. To fix it,
run the installer again; it puts back the signed files and removes any added ones.

What the check can and cannot do: it detects damaged or changed files and planted program files. A person
with full control of the PC could replace the whole program, including the check itself. The signature
mainly protects updates.

## Updates
Updates are packages signed by the designer. RadarLink refuses any package whose signature or files don't
match, or that is older than the installed version. Because of this, an update can travel any way: USB
stick, e-mail or the relay.

- **From a file:** System → **Install update from file…** → pick the `.rlu` file.
- **From the operations room:** in the RadarLink Relay window press **Offer update to sites…** and pick the `.rlu`
  file. Every connected site then shows *Operations room offers version X* with a **Get update from operations room**
  button. The site downloads the file through its existing outward connection and checks the signature
  itself, so the relay cannot change what is installed. Nothing installs until someone at the site
  presses the button.
- Installing takes about a minute while RadarLink keeps streaming. RadarLink then offers to restart, which
  stops streaming for a few seconds and starts it again.
- **Undo last update** puts the previous version back. It is kept in the `_previous` folder until the next
  update.

The relay window shows each site's version in the *Site says* column.

## Release checklist
1. Raise `VERSION` in `radarlink_about.py`.
2. `python build_release.py`
3. Test the installer on a spare PC.
4. Give the `.rlu` to the operations room relay, or to the sites.
