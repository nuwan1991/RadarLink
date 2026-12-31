#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Release files: the signed file list, the tamper check, update packages, install, undo and uninstall.

* Every build writes manifest.json (each program file with its SHA-256 and size) and manifest.sig
  (an Ed25519 signature over manifest.json) into the program folder. The private signing key stays with
  the designer (outside the repository). Only the public key is in the program.
* Tamper check: when the packaged program starts it checks the signature and every listed file, and
  looks for program files that are not on the list. The result is shown in the window and reported to
  web viewers and OceanEye. A changed program keeps running (radar monitoring must not stop) but is
  clearly flagged.
* Update package (.rlu): a zip with manifest.json, manifest.sig and files/<path>. It is refused unless
  the signature and every file match, so an update can come from anywhere (USB stick, the ops room
  relay) without being trusted.
* Installing moves the old program files into _previous (Windows allows moving a running program),
  then puts the new ones in place. Settings, users, recordings and certificates are never touched.
  "Undo last update" swaps _previous back.
"""
import base64, hashlib, json, os, shutil, subprocess, sys, tempfile, time, zipfile

APP_ID = "RadarLink"
EXE_NAME = "RadarLink.exe"
MANIFEST, SIGNATURE = "manifest.json", "manifest.sig"
PREVIOUS, STAGING = "_previous", "_update_new"
PACKAGE_EXT = ".rlu"
MAX_PACKAGE = 600 * 1024 * 1024
# Public half of the designer's release signing key (the private half is never in the repository).
PUBLIC_KEY_B64 = "Qiq0LvD+QCsaQahq049eCGaKm27hZbsDN0k6ngoNUXw="
# Program files outside the list that count as "extra" (user data such as settings is ignored).
PROGRAM_EXT = (".exe", ".dll", ".pyd", ".zip", ".pyz", ".py", ".pyc", ".so")
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\RadarLink"


LAST_CHECK = None          # result of the latest tamper check in this process


class ReleaseError(Exception):
    pass


def frozen():
    return bool(getattr(sys, "frozen", False))


def single_file():
    """True in the one-file RadarLink-Offline exe, which unpacks itself to a temporary folder at each start."""
    inside = os.path.normcase(os.path.abspath(getattr(sys, "_MEIPASS", "")))
    return frozen() and inside != os.path.normcase(os.path.join(program_dir(), "_internal"))


def program_dir():
    return os.path.dirname(os.path.abspath(sys.executable if frozen() else __file__))


def vtuple(v):
    out = []
    for part in str(v).split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        out.append(int(digits or 0))
    return tuple(out + [0] * (3 - len(out)))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ---------------------------------------------------------------- signing
def public_key():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    return Ed25519PublicKey.from_public_bytes(base64.b64decode(PUBLIC_KEY_B64))


def verify_signature(data, sig_b64):
    from cryptography.exceptions import InvalidSignature
    try:
        public_key().verify(base64.b64decode(sig_b64), data)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def load_private_key(path):
    from cryptography.hazmat.primitives import serialization
    with open(path, "rb") as f:
        key = serialization.load_pem_private_key(f.read(), password=None)
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    pub = base64.b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
    if pub != PUBLIC_KEY_B64:
        raise ReleaseError("this signing key does not belong to RadarLink (public key differs)")
    return key


def make_manifest(folder, version):
    files = {}
    for root, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in (PREVIOUS, STAGING)]
        for n in names:
            full = os.path.join(root, n)
            rel = os.path.relpath(full, folder).replace("\\", "/")
            if rel in (MANIFEST, SIGNATURE):
                continue
            files[rel] = [sha256_file(full), os.path.getsize(full)]
    return {"app": APP_ID, "version": version, "built": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
            "files": dict(sorted(files.items()))}


def sign_folder(folder, version, key_path):
    """Build step: write manifest.json + manifest.sig into a finished program folder."""
    key = load_private_key(key_path)
    man = make_manifest(folder, version)
    data = json.dumps(man, indent=1).encode()
    with open(os.path.join(folder, MANIFEST), "wb") as f:
        f.write(data)
    with open(os.path.join(folder, SIGNATURE), "w") as f:
        f.write(base64.b64encode(key.sign(data)).decode())
    return man


def make_package(folder, out_path):
    """Build step: pack a signed program folder as an update package."""
    with open(os.path.join(folder, MANIFEST), "rb") as f:
        man = json.loads(f.read())
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.write(os.path.join(folder, MANIFEST), MANIFEST)
        z.write(os.path.join(folder, SIGNATURE), SIGNATURE)
        for rel in man["files"]:
            z.write(os.path.join(folder, rel), "files/" + rel)
    return out_path


def _safe_rel(rel):
    p = rel.replace("\\", "/")
    if not p or p.startswith("/") or ":" in p or any(part in ("", ".", "..") for part in p.split("/")):
        raise ReleaseError(f"bad file name in package: {rel!r}")
    return p


# ---------------------------------------------------------------- reading
def read_manifest(folder):
    """(manifest, data, ok_signature) of an installed folder, or (None, None, False)."""
    try:
        with open(os.path.join(folder, MANIFEST), "rb") as f:
            data = f.read()
        with open(os.path.join(folder, SIGNATURE)) as f:
            sig = f.read().strip()
        man = json.loads(data)
    except (OSError, ValueError):
        return None, None, False
    return man, data, verify_signature(data, sig)


def installed_version(folder):
    man, _, ok = read_manifest(folder)
    return man["version"] if man and ok else None


def check_install(folder=None):
    """The tamper check. state: ok | modified | unsigned | source | single."""
    folder = folder or program_dir()
    res = {"state": "source", "version": None, "changed": [], "missing": [], "extra": [],
           "checked": time.time(), "files": 0}
    if not frozen() and not os.path.exists(os.path.join(folder, MANIFEST)):
        return res                                     # running from the Python source: nothing to check
    if single_file() and os.path.abspath(folder) == program_dir():
        res["state"] = "single"; return res            # no separate program files to compare
    man, _, ok = read_manifest(folder)
    if not man:
        res["state"] = "unsigned"; return res
    res["version"] = man.get("version")
    if not ok or man.get("app") != APP_ID:
        res["state"] = "modified"; res["changed"] = [MANIFEST + " (signature does not match)"]; return res
    files = man.get("files", {})
    res["files"] = len(files)
    for rel, (digest, size) in files.items():
        p = os.path.join(folder, rel)
        try:
            if os.path.getsize(p) != size or sha256_file(p) != digest:
                res["changed"].append(rel)
        except OSError:
            res["missing"].append(rel)
    for root, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in (PREVIOUS, STAGING) and not d.startswith("_trash")
                   and (root != folder or d == "_internal")]
        for n in names:
            rel = os.path.relpath(os.path.join(root, n), folder).replace("\\", "/")
            if rel not in files and rel not in (MANIFEST, SIGNATURE) and n.lower().endswith(PROGRAM_EXT):
                res["extra"].append(rel)
    if res["changed"] or res["missing"] or res["extra"]:
        res["state"] = "modified"
    else:
        res["state"] = "ok"
    return res


def run_helper(args, timeout=300):
    """Run RadarLink.exe in a separate short-lived process for heavy file work (hashing, installing):
    the streaming threads of the main program would otherwise slow it down many times over."""
    fd, out = tempfile.mkstemp(prefix="radarlink_", suffix=".json")
    os.close(fd)
    try:
        subprocess.run([sys.executable, *args, "--result", out], cwd=program_dir(), timeout=timeout,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), close_fds=True)
        with open(out) as f:
            return json.load(f)
    finally:
        try:
            os.remove(out)
        except OSError:
            pass


def helper_main(argv):
    """The helper side: `RadarLink.exe --check-files --result F` or `--install-update PKG --result F`."""
    out = argv[argv.index("--result") + 1]
    try:
        if "--check-files" in argv:
            res = check_install()
        else:
            old, new = install_package(argv[argv.index("--install-update") + 1])
            res = {"ok": True, "old": old, "new": new}
    except ReleaseError as e:
        res = {"ok": False, "error": str(e)}
    except Exception as e:
        res = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    with open(out, "w") as f:
        json.dump(res, f)


def install_update(path):
    """Install from the running program. Returns (old, new). Raises ReleaseError."""
    if not frozen():
        return install_package(path)
    try:
        r = run_helper(["--install-update", os.path.abspath(path)], timeout=900)
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        raise ReleaseError(f"the installer step did not run ({e})")
    if not r.get("ok"):
        raise ReleaseError(r.get("error", "unknown error"))
    return r["old"], r["new"]


def check_now():
    global LAST_CHECK
    try:
        if frozen() and not single_file():
            try:
                LAST_CHECK = run_helper(["--check-files"], timeout=300)
            except (OSError, ValueError, subprocess.SubprocessError):
                LAST_CHECK = check_install()
        else:
            LAST_CHECK = check_install()
    except Exception as e:                            # never let the check itself stop RadarLink
        LAST_CHECK = {"state": "error", "error": f"{type(e).__name__}: {e}", "version": None, "changed": [],
                      "missing": [], "extra": [], "checked": time.time(), "files": 0}
    return LAST_CHECK


def describe(res):
    st = res.get("state")
    if st == "ok":
        return f"Program files check OK (version {res['version']}, {res['files']} files, signed)"
    if st == "source":
        return "Running from the Python source - the program files check applies to the installed program"
    if st == "single":
        return ("Single-file copy - the program files check and updates need the installed program. "
                "To update this copy, replace the exe file")
    if st == "error":
        return f"The program files check could not run: {res.get('error')}"
    if st == "unsigned":
        return "No signed file list - this copy was not built by the designer's release build"
    bits = []
    for k, t in (("changed", "changed"), ("missing", "missing"), ("extra", "added")):
        if res.get(k):
            bits.append(f"{len(res[k])} {t} ({', '.join(res[k][:3])}{'…' if len(res[k]) > 3 else ''})")
    return "WARNING: program files have been modified - " + "; ".join(bits)


def summary(res):
    """Short form for web viewers and OceanEye (no file names)."""
    return {"state": res.get("state"), "version": res.get("version"), "error": res.get("error"),
            "changed": len(res.get("changed", [])) + len(res.get("missing", [])) + len(res.get("extra", [])),
            "checked": res.get("checked")}


def open_package(path):
    """Check an update package completely. Returns its manifest. Raises ReleaseError."""
    try:
        if os.path.getsize(path) > MAX_PACKAGE:
            raise ReleaseError("package is too large")
        z = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as e:
        raise ReleaseError(f"not a RadarLink update package ({e})")
    with z:
        try:
            data = z.read(MANIFEST)
            sig = z.read(SIGNATURE).decode().strip()
        except KeyError:
            raise ReleaseError("not a RadarLink update package (no signed file list)")
        if not verify_signature(data, sig):
            raise ReleaseError("the package signature is not valid - it was not made by the designer "
                               "or it was changed")
        man = json.loads(data)
        if man.get("app") != APP_ID:
            raise ReleaseError("the package is not for RadarLink")
        names = set(z.namelist())
        for rel, (digest, size) in man["files"].items():
            _safe_rel(rel)
            name = "files/" + rel
            if name not in names:
                raise ReleaseError(f"package is incomplete ({rel})")
            h = hashlib.sha256()
            n = 0
            with z.open(name) as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block); n += len(block)
            if n != size or h.hexdigest() != digest:
                raise ReleaseError(f"package file does not match its signed list ({rel})")
    return man


# ---------------------------------------------------------------- install / undo
def _old_files(folder):
    """The program files now in `folder`: those on its list, plus anything in _internal (where only
    program files belong, so files added there by someone else are cleared out too)."""
    man, _, _ = read_manifest(folder)
    out = set(man.get("files", {})) if man else set()
    for rel in (EXE_NAME, "LICENSE.txt"):
        if os.path.exists(os.path.join(folder, rel)):
            out.add(rel)
    internal = os.path.join(folder, "_internal")
    for root, _, names in os.walk(internal):
        for n in names:
            out.add(os.path.relpath(os.path.join(root, n), folder).replace("\\", "/"))
    return sorted(x for x in out if os.path.exists(os.path.join(folder, x)))


def _move(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    os.replace(src, dst)


def _prune_empty(folder, start):
    d = os.path.dirname(start)
    while d and os.path.normcase(d) != os.path.normcase(folder) and d.startswith(folder):
        try:
            os.rmdir(d)
        except OSError:
            return
        d = os.path.dirname(d)


def _clear(path):
    """Remove a folder; if something in it is still in use, move it aside for later."""
    if not os.path.exists(path):
        return
    shutil.rmtree(path, ignore_errors=True)
    if os.path.exists(path):
        os.replace(path, path + f"_trash{int(time.time())}")


def clean_leftovers(folder=None):
    folder = folder or program_dir()
    try:
        for n in os.listdir(folder):
            if "_trash" in n or n == STAGING:
                shutil.rmtree(os.path.join(folder, n), ignore_errors=True)
    except OSError:
        pass


def _swap(folder, new_dir, new_files, out_dir, old_files):
    """Move old_files folder -> out_dir, then new_files new_dir -> folder. Puts everything back on error."""
    moved, placed = [], []
    try:
        for rel in old_files + [MANIFEST, SIGNATURE]:
            src = os.path.join(folder, rel)
            if os.path.exists(src):
                _move(src, os.path.join(out_dir, rel)); moved.append(rel)
        for rel in new_files + [MANIFEST, SIGNATURE]:
            _move(os.path.join(new_dir, rel), os.path.join(folder, rel)); placed.append(rel)
    except OSError as e:
        for rel in placed:
            try:
                _move(os.path.join(folder, rel), os.path.join(new_dir, rel))
            except OSError:
                pass
        for rel in moved:
            try:
                _move(os.path.join(out_dir, rel), os.path.join(folder, rel))
            except OSError:
                pass
        raise ReleaseError(f"could not replace the program files ({e}) - nothing was changed")
    for rel in old_files:
        _prune_empty(folder, os.path.join(folder, rel))


def install_package(path, folder=None, allow_older=False, progress=None):
    """Check and install an update package into `folder`. Returns (old_version, new_version)."""
    folder = os.path.abspath(folder or program_dir())
    say = progress or (lambda t: None)
    say("Checking the package signature and files…")
    man = open_package(path)
    old = installed_version(folder)
    if old and not allow_older and vtuple(man["version"]) < vtuple(old):
        raise ReleaseError(f"the package (version {man['version']}) is older than the installed "
                           f"version {old}")
    os.makedirs(folder, exist_ok=True)
    stage = os.path.join(folder, STAGING)
    _clear(stage)
    say("Unpacking…")
    with zipfile.ZipFile(path) as z:
        for rel in man["files"]:
            dst = os.path.join(stage, *_safe_rel(rel).split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with z.open("files/" + rel) as src, open(dst, "wb") as out:
                shutil.copyfileobj(src, out, 1 << 20)
        for n in (MANIFEST, SIGNATURE):
            with open(os.path.join(stage, n), "wb") as out:
                out.write(z.read(n))
    for rel, (digest, size) in man["files"].items():          # unpacked copy is checked again
        if sha256_file(os.path.join(stage, rel)) != digest:
            _clear(stage)
            raise ReleaseError(f"unpacked file does not match ({rel})")
    say("Replacing the program files…")
    prev = os.path.join(folder, PREVIOUS)
    _clear(prev)
    _swap(folder, stage, list(man["files"]), prev, _old_files(folder))
    _clear(stage)
    return old, man["version"]


def previous_version(folder=None):
    man, _, ok = read_manifest(os.path.join(folder or program_dir(), PREVIOUS))
    return man["version"] if man and ok else None


def undo_update(folder=None):
    """Swap the program files back to the version before the last update. Returns (from, to)."""
    folder = os.path.abspath(folder or program_dir())
    prev = os.path.join(folder, PREVIOUS)
    res = check_install(prev) if os.path.exists(os.path.join(prev, MANIFEST)) else {"state": "none"}
    if res["state"] == "none":
        raise ReleaseError("there is no earlier version to go back to")
    if res["state"] != "ok":
        raise ReleaseError("the earlier version's files do not match their signed list - not restored")
    man, _, _ = read_manifest(prev)
    cur = installed_version(folder)
    tmp = os.path.join(folder, STAGING)
    _clear(tmp)
    _swap(folder, prev, list(man["files"]), tmp, _old_files(folder))
    _clear(prev)
    if os.path.exists(prev):
        raise ReleaseError("could not finish the undo (an old folder is in use)")
    os.replace(tmp, prev)                                     # so the undo can itself be undone
    return cur, man["version"]


def restart_program(args=()):
    """Start the (new) program; the caller then closes itself."""
    if frozen():
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")   # the one-file exe unpacks itself afresh
        subprocess.Popen([sys.executable, *args], cwd=program_dir(), close_fds=True, env=env)


# ---------------------------------------------------------------- Windows integration (installer)
def _ps(command, elevated=False):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if elevated:
        enc = base64.b64encode(command.encode("utf-16-le")).decode()
        command = (f"$p = Start-Process powershell -Verb RunAs -Wait -PassThru -WindowStyle Hidden "
                   f"-ArgumentList '-NoProfile','-EncodedCommand','{enc}'; exit $p.ExitCode")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                       capture_output=True, text=True, creationflags=flags, timeout=120)
    return r.returncode == 0, (r.stderr or r.stdout).strip()


def _q(s):
    return "'" + str(s).replace("'", "''") + "'"


def shortcut_dirs():
    start = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs", "RadarLink")
    ok, desk = _ps("[Environment]::GetFolderPath('Desktop')")
    return start, desk if ok and desk else os.path.join(os.path.expanduser("~"), "Desktop")


def make_shortcuts(folder, desktop=True, start_menu=True):
    exe = os.path.join(folder, EXE_NAME)
    start, desk = shortcut_dirs()
    items = []
    if start_menu:
        os.makedirs(start, exist_ok=True)
        items += [(os.path.join(start, "RadarLink.lnk"), ""),
                  (os.path.join(start, "RadarLink Relay (ops room).lnk"), "--relay")]
    if desktop:
        items.append((os.path.join(desk, "RadarLink.lnk"), ""))
    if not items:
        return True, ""
    lines = ["$w = New-Object -ComObject WScript.Shell"]
    for path, args in items:
        lines += [f"$s = $w.CreateShortcut({_q(path)})", f"$s.TargetPath = {_q(exe)}",
                  f"$s.Arguments = {_q(args)}", f"$s.WorkingDirectory = {_q(folder)}",
                  f"$s.IconLocation = {_q(exe + (',1' if args == '--relay' else ',0'))}", "$s.Save()"]  # blue = relay
    return _ps("; ".join(lines))


def remove_shortcuts():
    start, desk = shortcut_dirs()
    shutil.rmtree(start, ignore_errors=True)
    try:
        os.remove(os.path.join(desk, "RadarLink.lnk"))
    except OSError:
        pass


def firewall_rule(folder, add=True):
    """Allow (or remove) incoming connections to RadarLink.exe. Shows the Windows administrator prompt."""
    exe = os.path.join(folder, EXE_NAME)
    cmd = 'netsh advfirewall firewall delete rule name="RadarLink" | Out-Null; '
    if add:
        cmd += (f'netsh advfirewall firewall add rule name="RadarLink" dir=in action=allow enable=yes '
                f'program="{exe}" | Out-Null; exit $LASTEXITCODE')
    return _ps(cmd, elevated=True)


def register(folder, version, firewall=False):
    import winreg
    exe = os.path.join(folder, EXE_NAME)
    size_kb = 0
    for root, _, names in os.walk(folder):
        for n in names:
            try:
                size_kb += os.path.getsize(os.path.join(root, n)) // 1024
            except OSError:
                pass
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
        for name, val in (("DisplayName", "RadarLink"), ("DisplayVersion", version),
                          ("Publisher", "LCDR (L) WKMND Bandara"), ("InstallLocation", folder),
                          ("DisplayIcon", exe), ("UninstallString", f'"{exe}" --uninstall')):
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
        for name, val in (("NoModify", 1), ("NoRepair", 1), ("EstimatedSize", size_kb),
                          ("FirewallRule", 1 if firewall else 0)):
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, val)


def registered_folder():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
            return winreg.QueryValueEx(k, "InstallLocation")[0]
    except OSError:
        return None


def uninstall(folder=None):
    """Remove shortcuts, the Programs entry and the program files. Settings, users, recordings and
    certificates always stay (the folder is removed only if nothing else is left in it). The running program's own files are removed by a short
    script that waits for it to close."""
    folder = os.path.abspath(folder or program_dir())
    remove_shortcuts()
    fw = 0
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
            fw = winreg.QueryValueEx(k, "FirewallRule")[0]
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except OSError:
        pass
    if fw:
        firewall_rule(folder, add=False)
    targets = [rel.split("/")[0] for rel in _old_files(folder)] + [MANIFEST, SIGNATURE, PREVIOUS, STAGING]
    targets = sorted(set(targets))
    lines = ["@echo off", f'set "D={folder}"', "ping -n 4 127.0.0.1 >nul"]
    for t in targets:
        lines.append(f'if exist "%D%\\{t}\\" (rmdir /s /q "%D%\\{t}") else (del /f /q "%D%\\{t}" 2>nul)')
    lines.append('rmdir "%D%" 2>nul')
    lines.append('del "%~f0"')
    script = os.path.join(tempfile.gettempdir(), f"radarlink_uninstall_{os.getpid()}.cmd")
    with open(script, "w") as f:
        f.write("\r\n".join(lines) + "\r\n")
    subprocess.Popen(["cmd", "/c", script], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                     close_fds=True)
    return script
