#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Release build. Makes, in release\\:

    RadarLink-Setup-<v>.exe        installer for a new PC (or to update one by hand)
    RadarLink-<v>-update.rlu       signed update package (Install update from file…, or the ops room relay)
    RadarLink-Offline-<v>.exe      one file that runs directly, nothing to install (offline PCs)
    RadarLink-<v>-portable.zip     copy-and-run folder, also signed

Needs:  python -m pip install pyinstaller   and the release signing key, which is kept OUTSIDE the
repository (default %USERPROFILE%\\.radarlink\\release_signing.key). Keep a backup of that key: without
it, installed sites cannot accept further updates and need a fresh install from a new key.

The programs hold no photo, contact or site details, so anyone may download them. With Credit_details\\contact.json and
Credit_details\\photo.png (square; never committed) the build also makes

    RadarLink contact details.txt  PRIVATE: import it at a site (System tab, Import settings) to show them there

numpy must be older than 2.4: later versions do not start on processors without SSE4.2 (for example Pentium E5400).

    python build_release.py [--key PATH] [--skip-app]
"""
import argparse, os, shutil, subprocess, sys, zipfile

import radarlink_about as about
import radarlink_release as rel
import radarlink_transfer as rtransfer

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "release")
WORK = os.path.join(HERE, "build")
APP_DIR = os.path.join(OUT, "app", "RadarLink")


CREDIT_TXT = "RadarLink contact details.txt"


def credit_file():
    """The private photo and contact details as a file to import at a site; not part of any program."""
    folder = os.path.join(HERE, "Credit_details")
    if not about.read_contact(folder):
        print("[!] No Credit_details: the file with the contact details is not made")
        return
    if not about.read_photo(folder):
        raise SystemExit("Credit_details\\photo.png must be a square PNG of 64 to 1024 pixels")
    with open(os.path.join(OUT, CREDIT_TXT), "w", encoding="utf-8") as f:
        f.write(rtransfer.credit_text(folder))
    print(f"[+] {os.path.join(OUT, CREDIT_TXT)}  (private: do not publish)")


def check_private():
    """No program folder may hold the contact details or the photo."""
    folder = os.path.join(HERE, "Credit_details")
    words = [v.encode(enc) for _, v in about.read_contact(folder) or [] for enc in ("utf-8", "utf-16-le")]
    photo = about.read_photo(folder)
    words += [photo[100:200]] if photo else []
    for root, _, names in os.walk(APP_DIR):
        for n in names:
            with open(os.path.join(root, n), "rb") as f:
                data = f.read()
            if n in ("contact.json", "photo.png") or any(w in data for w in words):
                raise SystemExit(f"private details in the program: {n}")


def check_numpy():
    import numpy
    if tuple(int(x) for x in numpy.__version__.split(".")[:2]) >= (2, 4):
        raise SystemExit(f"numpy {numpy.__version__} does not run on older processors. Build with: pip install \"numpy>=2.0,<2.4\"")


def pyinstaller(*args):
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--workpath", WORK, "--specpath", WORK,
           *args]
    print(">", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=HERE, check=True)


def make_icon(name):
    """Windows icon with every size, from assets\\<name>.png (replace the picture to change the icon)."""
    from PIL import Image
    os.makedirs(WORK, exist_ok=True)
    ico = os.path.join(WORK, name + ".ico")
    with Image.open(os.path.join(HERE, "assets", name + ".png")) as im:
        im.convert("RGBA").save(ico, sizes=[(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
    return ico


def main():
    p = argparse.ArgumentParser(description="RadarLink release build")
    p.add_argument("--key", default=os.path.join(os.path.expanduser("~"), ".radarlink", "release_signing.key"))
    p.add_argument("--skip-app", action="store_true", help="reuse release\\app (only re-sign and repackage)")
    a = p.parse_args()
    v = about.VERSION
    rel.load_private_key(a.key)                       # fail early if the key is missing or wrong
    check_numpy()
    os.makedirs(OUT, exist_ok=True)
    credit_file()

    site_ico, relay_ico = make_icon("icon"), make_icon("icon_relay")
    common = ["--windowed", "--hidden-import", "serial.tools.list_ports", "--exclude-module", "pyvirtualcam",
              "--icon", site_ico, "--icon", relay_ico,           # 0 = RadarLink, 1 = RadarLink Relay
              "--add-data", f"{os.path.join(HERE, 'assets')}{os.pathsep}assets"]
    if not a.skip_app:
        shutil.rmtree(os.path.join(OUT, "app"), ignore_errors=True)
        pyinstaller("--onedir", "--name", "RadarLink", *common,
                    "--distpath", os.path.join(OUT, "app"), os.path.join(HERE, "radarlink_gui.py"))
        shutil.copyfile(os.path.join(HERE, "LICENSE"), os.path.join(APP_DIR, "LICENSE.txt"))
    for n in os.listdir(APP_DIR):                     # only program files go in the signed list
        if n not in ("RadarLink.exe", "_internal", "LICENSE.txt", rel.MANIFEST, rel.SIGNATURE):
            raise SystemExit(f"unexpected file in the program folder: {n}")
    check_private()
    man = rel.sign_folder(APP_DIR, v, a.key)
    print(f"[+] Signed {len(man['files'])} files, version {v}")
    res = rel.check_install(APP_DIR)
    if res["state"] != "ok":
        raise SystemExit(f"signed folder does not check: {rel.describe(res)}")

    pkg = os.path.join(OUT, f"RadarLink-{v}-update{rel.PACKAGE_EXT}")
    rel.make_package(APP_DIR, pkg)
    rel.open_package(pkg)
    print(f"[+] {pkg}  ({os.path.getsize(pkg) / 1e6:.0f} MB)")

    port = os.path.join(OUT, f"RadarLink-{v}-portable.zip")
    with zipfile.ZipFile(port, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for root, _, names in os.walk(APP_DIR):
            for n in names:
                full = os.path.join(root, n)
                z.write(full, os.path.join("RadarLink", os.path.relpath(full, APP_DIR)))
    print(f"[+] {port}")

    pyinstaller("--onefile", "--name", f"RadarLink-Offline-{v}", *common,
                "--add-data", f"{os.path.join(HERE, 'LICENSE')}{os.pathsep}.",
                "--distpath", OUT, os.path.join(HERE, "radarlink_gui.py"))
    print(f"[+] {os.path.join(OUT, f'RadarLink-Offline-{v}.exe')}")

    payload = os.path.join(WORK, "setup_payload")
    shutil.rmtree(payload, ignore_errors=True); os.makedirs(payload)
    shutil.copyfile(pkg, os.path.join(payload, "RadarLink-update.rlu"))
    shutil.copyfile(os.path.join(HERE, "LICENSE"), os.path.join(payload, "LICENSE.txt"))
    payload_icon = os.path.join(payload, "radarlink.ico")
    shutil.copyfile(site_ico, payload_icon)
    pyinstaller("--windowed", "--onefile", "--name", f"RadarLink-Setup-{v}", "--distpath", OUT, "--icon", site_ico,
                "--add-data", f"{payload_icon}{os.pathsep}.",
                "--add-data", f"{os.path.join(payload, 'RadarLink-update.rlu')}{os.pathsep}.",
                "--add-data", f"{os.path.join(payload, 'LICENSE.txt')}{os.pathsep}.",
                os.path.join(HERE, "radarlink_setup.py"))
    print(f"[+] {os.path.join(OUT, f'RadarLink-Setup-{v}.exe')}")
    print("\nDone. Unsigned by Windows: on first run Windows SmartScreen shows 'unknown publisher' "
          "(More info -> Run anyway).")


if __name__ == "__main__":
    main()
