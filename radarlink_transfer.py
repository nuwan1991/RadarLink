# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Settings of a site as one text file, to install or repair a site quickly. No windows or buttons here (those are in
radarlink_transferui).

The file is plain text and not encrypted: it can go on a pen drive or be sent by WhatsApp or email. It holds the site
name, position, picture sources, users, OceanEye keys (users and keys only as hashes), and the designer's contact details
and photo. NOT in it: the relay site key, the control password, recording keys and handover keys.

    RadarLink settings file
    Site: ...
    Made: ...
    { ... JSON ... }

An import first keeps the present settings, so that restore() can bring them back."""
import base64, json, math, os, shutil, time

import radarlink_about as about
import radarlink_accounts as racc
import radarlink_oceaneye as roe
import radarlink_overlay as ov
import radarlink_record as rrec
import radarlink_server as rs
import radarlink_sources as rsrc

HEAD = "RadarLink settings file"
FORMAT = 1
MAX_BYTES = 8_000_000
# never in the file: keys and passwords that open something, and what belongs to one PC only
LEFT_OUT = ("relay_key", "control_password", "rec_key", "ho_sites", "relay_fp", "rec_dir", "rec_encrypt", "ai_approved", "png_palette",
            "user", "password", "crop_on", "panel_open", "view")
SITE_ONLY = ("site_id", "site_name", "site_lat", "site_lon", "oe_keys", "ignore_areas")      # not taken over by another site
OTHER_KEYS = {"verbose": bool, "control_stopbits": float, "site_id": str, "source": str, "auth": bool, "autostart": bool, "basic_on": bool, "short_pw": bool}
RANGES = {"port": (1, 65535), "nmea_port": (0, 65535), "relay_port": (1, 65535), "vcam_fps": (1, 30), "control_idle_min": (1, 1440)}
CHECKED = {"sources": rsrc.validate, "users": racc.validate_users, "oe_keys": roe.validate_keys}
BACKUP, BACKUP_CREDIT = "settings_before_import.json", "credit_before_import"


# ================================================================= making the file
def file_name(cfg):
    name = "".join(c for c in str(cfg.get("site_name") or "site") if c.isalnum() or c in " -_").strip()[:40] or "site"
    return f"RadarLink settings - {name}.txt"


def export_text(cfg, defaults, credit=True):
    """cfg: the settings as the window has them. defaults: the known settings (radarlink_gui.DEFAULTS and LISTS)."""
    known = set(defaults) | set(OTHER_KEYS) | {"sources"}
    out = {k: v for k, v in cfg.items() if k in known and k not in LEFT_OUT}
    out["sources"] = rsrc.remember(out.get("sources") or [], out.get("source"), cfg)
    return _text({"settings": out, "credit": credit_out() if credit else None}, cfg.get("site_name") or "")


def _text(data, site=""):
    data = dict(data, radarlink=FORMAT, version=about.VERSION)
    return "\n".join((HEAD, f"Site: {' '.join(str(site).split())}", "Made: " + time.strftime("%Y-%m-%d %H:%M") + f" with RadarLink {about.VERSION}",
                      "Keep this file in a safe place. Do not change anything below this line.", "",
                      json.dumps(data, indent=1, ensure_ascii=False), ""))


def credit_out(folder=None):
    """The designer's contact details and photo, as shown by this copy; None when it has none."""
    contact, photo = (about.CONTACT, about.real_photo()) if folder is None else about.read_credit(folder)
    if not contact and not photo:
        return None
    return {"contact": dict(contact or []), "photo": base64.b64encode(photo or b"").decode()}


def credit_text(folder):
    """A file with nothing but the contact details and photo (made by build_release.py from Credit_details)."""
    return _text({"settings": None, "credit": credit_out(folder)}, "(contact details only)")


# ================================================================= reading a file
def read(path):
    try:
        if os.path.getsize(path) > MAX_BYTES:
            raise ValueError("This is not a RadarLink settings file (too large).")
        with open(path, "rb") as f:
            return parse(f.read())
    except OSError as e:
        raise ValueError(f"The file cannot be read ({e.strerror or e}).")


def parse(raw):
    """The checked content: {"settings": {...} or None, "credit": {...} or None, "version", "skipped": [...]}."""
    text = None
    for enc in ("utf-8-sig", "utf-16"):
        try:
            text = raw.decode(enc); break
        except UnicodeDecodeError:
            pass
    a = text.find("{") if text else -1
    if a < 0 or not text.lstrip("\ufeff\r\n ").startswith(HEAD):
        raise ValueError("This is not a RadarLink settings file.")
    try:
        data = json.loads(text[a:text.rfind("}") + 1])
    except ValueError:
        raise ValueError("The settings file is damaged or was cut off. Copy it again.")
    if not isinstance(data, dict) or not isinstance(data.get("radarlink"), int):
        raise ValueError("This is not a RadarLink settings file.")
    if data["radarlink"] > FORMAT:
        raise ValueError("This file is from a newer RadarLink. Update RadarLink first.")
    s, skipped = data.get("settings"), []
    if s is not None:
        if not isinstance(s, dict):
            raise ValueError("The settings file is damaged. Copy it again.")
        s = _checked(s, skipped)
    credit = _credit(data.get("credit"))
    if s is None and not credit:
        raise ValueError("The settings file is empty.")
    return {"settings": s, "credit": credit, "version": str(data.get("version", ""))[:20], "skipped": skipped}


def _checked(s, skipped):
    """Every value is checked like one typed in; what is unknown or wrong is left out and named."""
    out = {}
    for k, v in s.items():
        if k in LEFT_OUT:
            continue
        try:
            if k in CHECKED:
                out[k] = CHECKED[k](v)
            elif k in rs.SPEC:
                typ, lo, hi, _ = rs.SPEC[k]
                if typ is list:
                    v = lo(v)
                elif typ is bool:
                    v = _bool(v)
                elif typ is str:
                    v = str(v).strip()[:200]
                    if isinstance(lo, tuple) and v not in lo:
                        raise ValueError
                else:
                    v = _number(v, lo, hi, typ)
                    if k == "rec_interval" and v not in rrec.INTERVALS:
                        raise ValueError
                out[k] = v
            elif k == "control_commands":
                import radarlink_control as rctl
                out[k] = rctl.validate_commands(v)
            else:
                d = OTHER_KEYS.get(k, type(rs.DEFAULTS.get(k)) if k in rs.DEFAULTS else type(None))
                if k in RANGES:
                    v = _number(v, *RANGES[k], d if d in (int, float) else int)
                elif d is bool:
                    v = _bool(v)
                elif d in (int, float):
                    v = _number(v, -1e6, 1e6, d)
                elif d is str or k == "host":
                    v = str(v)[:300]
                else:
                    raise ValueError
                out[k] = v
        except (TypeError, ValueError, KeyError, AttributeError):
            skipped.append(k)
    return out


def _bool(v):
    if not isinstance(v, bool):
        raise ValueError
    return v


def _number(v, lo, hi, typ):
    v = float(v)
    if not math.isfinite(v) or not lo <= v <= hi:
        raise ValueError
    return int(v) if typ is int else v


def _credit(c):
    if not isinstance(c, dict):
        return None
    contact = {str(k)[:40]: str(v)[:200] for k, v in list((c.get("contact") or {}).items())[:8]} if isinstance(c.get("contact"), dict) else {}
    try:
        photo = base64.b64decode(str(c.get("photo") or ""), validate=True)
    except ValueError:
        photo = b""
    if photo and not about.good_photo(photo):
        photo = b""
    return {"contact": contact, "photo": photo} if contact or photo else None


def admin_ok(pkg, password):
    """The password of an administrator in the file. A file without users needs none."""
    users = racc.admins((pkg["settings"] or {}).get("users") or [])
    return not users or any(racc.verify(u, password) for u in users)


def needs_password(pkg):
    return bool(racc.admins((pkg["settings"] or {}).get("users") or []))


def summary(pkg):
    """[(what, value)] in plain words, for the person to check before the import."""
    s, c, rows = pkg["settings"], pkg["credit"], []
    if s is not None:
        lat, lon = s.get("site_lat", 0.0), s.get("site_lon", 0.0)
        src = s.get("sources") or []
        rows += [("Site name", s.get("site_name", "-")), ("Position", f"{lat:.5f}, {lon:.5f}" if lat or lon else "not set"),
                 ("Radar picture", ", ".join(x["name"] + (" (in use)" if x["id"] == s.get("source") else "") for x in src) or f"Capture device {s.get('device', 0)}"),
                 ("Range", f"{s.get('range_nm', 0):g} NM, " + {"N": "north-up", "H": "head-up", "C": "course-up"}.get(s.get("orientation"), "")),
                 ("Users", ", ".join(f"{u['name']} ({u['role']})" for u in s.get("users") or []) or "none"),
                 ("OceanEye keys", str(len(s.get("oe_keys") or []))),
                 ("Web port", f"{s.get('port', 8080)}, " + ("HTTPS" if s.get("https_on") else "HTTP"))]
    rows.append(("Contact details", ("yes" if c["contact"] else "no") + (", with photo" if c["photo"] else "") if c else "none in the file"))
    if pkg["skipped"]:
        rows.append(("Not usable, left out", ", ".join(pkg["skipped"])))
    return rows


# ================================================================= import, and back again
def merge(present, pkg, same_site=True, defaults=None):
    """The settings after the import. What the file leaves out (keys, folders of this PC) stays as it is here."""
    if pkg["settings"] is None:
        return dict(present)
    new = {**(defaults or {}), **present, **pkg["settings"]}
    if not same_site:                                    # a copy of the set-up for another place
        new.update(site_id=roe.new_site_id(), site_name="Radar site", site_lat=0.0, site_lon=0.0, oe_keys=[], ignore_areas=[])
        new["sources"] = [dict(x, set={k: v for k, v in x["set"].items() if k not in SITE_ONLY}) for x in new.get("sources") or []]
    new["png_palette"] = []
    if new.get("relay_on") and not new.get("relay_key"):
        new["relay_on"] = False                          # it cannot connect without the site key
    cur = rsrc.find(new.get("sources"), new.get("source"))
    new["source"] = cur["id"] if cur else ""
    if cur:
        new.update(rsrc.select(cur))
    return new


def missing(cfg, present_keys=()):
    """What the technician still has to do after the import, in plain words."""
    out = []
    for s in cfg.get("sources") or []:
        p = rsrc.problem(s)
        if p:
            out.append(f"Picture source '{s['name']}': {p}")
    if not (cfg.get("site_lat") or cfg.get("site_lon")):
        out.append("Site name and position: enter them (Overlay tab).")
    if cfg.get("relay_host") and not cfg.get("relay_key"):
        out.append("Operations room relay: enter the site key and turn it on (System tab).")
    if cfg.get("control_on") and not cfg.get("control_password"):
        out.append("Remote control: set the control password (Control tab).")
    return out


def backup(folder, config):
    """Keeps the present settings (as they are, keys still protected) and contact details."""
    for name in (BACKUP, BACKUP_CREDIT):
        _remove(os.path.join(folder, name))
    if os.path.isfile(config):
        shutil.copyfile(config, os.path.join(folder, BACKUP))
    if os.path.isdir(about.site_credit_dir()):
        shutil.copytree(about.site_credit_dir(), os.path.join(folder, BACKUP_CREDIT))


def can_restore(folder):
    """Time of the settings kept by the last import, or None."""
    try:
        return os.path.getmtime(os.path.join(folder, BACKUP))
    except OSError:
        return None


def restore(folder, config):
    """The settings before the last import; the present ones are kept in exchange, so it can be undone too."""
    old = os.path.join(folder, BACKUP)
    if not os.path.isfile(old):
        raise ValueError("There are no previous settings.")
    with open(old, encoding="utf-8") as f:
        if not isinstance(json.load(f), dict):
            raise ValueError("The previous settings are damaged.")
    _swap(old, config)
    _swap(os.path.join(folder, BACKUP_CREDIT), about.site_credit_dir())


def _swap(a, b):
    tmp = a + ".tmp"
    _remove(tmp)
    if os.path.exists(b):
        os.replace(b, tmp)
    if os.path.exists(a):
        os.replace(a, b)
    if os.path.exists(tmp):
        os.replace(tmp, a)


def _remove(path):
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    elif os.path.exists(path):
        os.remove(path)


def save_credit(credit):
    """Contact details and photo of the file, for this installation."""
    if not credit:
        return
    folder = about.site_credit_dir()
    os.makedirs(folder, exist_ok=True)
    if credit["contact"]:
        with open(os.path.join(folder, "contact.json"), "w", encoding="utf-8") as f:
            json.dump(credit["contact"], f, indent=1, ensure_ascii=False)
    if credit["photo"]:
        with open(os.path.join(folder, "photo.png"), "wb") as f:
            f.write(credit["photo"])
