#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Security helpers: keys protected by Windows, web sign-in sessions, the security log, encrypted recordings,
operator PINs."""
import base64, csv, datetime, hashlib, hmac, os, secrets, sys, threading, time

# ---------------------------------------------------------------- keys in the settings file
SECRET_KEYS = ("relay_key", "control_password", "rec_key")    # kept protected by Windows in radarlink_config.json
PREFIX = "dpapi:"
_ENTROPY = b"RadarLink settings v1"


def _blob(data):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    return BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf, BLOB


def _dpapi(data, protect):
    import ctypes
    b_in, keep1, BLOB = _blob(data)
    b_ent, keep2, _ = _blob(_ENTROPY)
    b_out = BLOB()
    crypt = ctypes.windll.crypt32
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    flags = 0x1 | 0x4                                    # UI_FORBIDDEN | LOCAL_MACHINE: any user of this PC, no other PC
    args = (ctypes.byref(b_in), None, ctypes.byref(b_ent), None, None, flags, ctypes.byref(b_out)) if protect else \
           (ctypes.byref(b_in), None, ctypes.byref(b_ent), None, None, 0x1, ctypes.byref(b_out))
    if not fn(*args):
        raise OSError("Windows could not open the protected key")
    try:
        return ctypes.string_at(b_out.pbData, b_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(b_out.pbData)


def protect(text):
    """Text -> 'dpapi:...' that only this PC can open (plain text where Windows protection is not available)."""
    if not text or not sys.platform.startswith("win"):
        return text
    return PREFIX + base64.b64encode(_dpapi(text.encode("utf-8"), True)).decode()


def unprotect(value):
    """-> (text, ok). ok is False when the value was protected on another PC (or is damaged)."""
    if not isinstance(value, str) or not value.startswith(PREFIX):
        return value, True
    try:
        return _dpapi(base64.b64decode(value[len(PREFIX):]), False).decode("utf-8"), True
    except (OSError, ValueError, UnicodeDecodeError, AttributeError):
        return "", False


def protect_cfg(cfg):
    """Copy of the settings with the secret keys protected, for writing to the file."""
    out = dict(cfg)
    for k in SECRET_KEYS:
        if out.get(k) and not str(out[k]).startswith(PREFIX):
            out[k] = protect(out[k])
    if isinstance(out.get("ho_sites"), list):                 # handover keys of the paired sites
        out["ho_sites"] = [dict(s, key=protect(s["key"]) if s.get("key") and not str(s["key"]).startswith(PREFIX) else s.get("key", ""))
                           for s in out["ho_sites"] if isinstance(s, dict)]
    return out


def unprotect_cfg(cfg):
    """Opens the secret keys in place. Returns the keys that could not be opened (settings moved from another PC)."""
    lost = []
    for k in SECRET_KEYS:
        if k in cfg:
            cfg[k], ok = unprotect(cfg[k])
            if not ok:
                lost.append(k)
    for s in cfg.get("ho_sites") or []:
        if isinstance(s, dict) and s.get("key"):
            s["key"], ok = unprotect(s["key"])
            if not ok:
                s["key"] = ""
                if "ho_sites" not in lost:
                    lost.append("ho_sites")
    return lost


# ---------------------------------------------------------------- security log
LOG_HEADER = ["time_utc", "event", "user", "from", "detail"]
LOG_MAX = 10 * 1024 * 1024


class SecurityLog:
    """security_log.csv: logins, failed logins, log outs, users, settings and keys changed. Never stops RadarLink."""
    _open = {}
    _open_lock = threading.Lock()

    def __init__(self, path):
        self.path, self.lock, self.error = path, threading.Lock(), ""

    @classmethod
    def at(cls, path):
        """One log object per file, shared by the window and the server."""
        key = os.path.normcase(os.path.abspath(path))
        with cls._open_lock:
            if key not in cls._open:
                cls._open[key] = cls(path)
            return cls._open[key]

    def add(self, event, user="", addr="", detail=""):
        row = [datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), event, user or "",
               (addr or "").removeprefix("::ffff:"), _cell(detail)]
        with self.lock:
            try:
                if os.path.exists(self.path) and os.path.getsize(self.path) > LOG_MAX:
                    os.replace(self.path, self.path[:-4] + "_old.csv")
                new = not os.path.exists(self.path)
                with open(self.path, "a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:
                    w = csv.writer(f)
                    if new:
                        w.writerow(LOG_HEADER)
                    w.writerow(row)
                self.error = ""
            except OSError as e:                      # e.g. open in Excel
                self.error = f"The security log could not be written ({e})"
                print(f"[!] {self.error}")

    def recent(self, n=200):
        try:
            with open(self.path, encoding="utf-8-sig") as f:
                rows = list(csv.reader(f))[1:]
        except OSError:
            return []
        return rows[-n:]


def _cell(text):
    """No formulas when the file is opened in Excel."""
    text = str(text or "").replace("\r", " ").replace("\n", " ")[:300]
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


# ---------------------------------------------------------------- web sign-in sessions
class Sessions:
    """Browser sign-ins (cookie). Kept in memory only: a restart signs everyone out."""
    MAX = 500

    def __init__(self):
        self.lock = threading.Lock()
        self.items = {}            # sha256(token) -> {name, role, hash, addr, created, last}

    @staticmethod
    def _k(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def new(self, user, addr):
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self.lock:
            if len(self.items) >= self.MAX:
                oldest = min(self.items, key=lambda k: self.items[k]["last"])
                del self.items[oldest]
            self.items[self._k(token)] = {"name": user["name"], "role": user["role"], "hash": user.get("hash", ""),
                                          "addr": addr, "created": now, "last": now}
        return token

    def get(self, token, users, idle_s, max_s):
        """The signed-in user, or (None, why) with why 'timeout' / 'changed' / None (unknown)."""
        if not token:
            return None, None
        k, now = self._k(token), time.time()
        with self.lock:
            s = self.items.get(k)
            if not s:
                return None, None
            u = next((u for u in users or [] if u["name"] == s["name"]), None)
            if not u or u["role"] != s["role"] or u.get("hash", "") != s["hash"]:
                del self.items[k]
                return None, "changed"                # deleted, new role or new password: sign in again
            if now - s["last"] > idle_s or now - s["created"] > max_s:
                del self.items[k]
                return None, "timeout"
            s["last"] = now
            return {"name": s["name"], "role": s["role"], "session": True}, None

    def end(self, token):
        with self.lock:
            return self.items.pop(self._k(token or ""), None)

    def count(self):
        with self.lock:
            return len(self.items)


def cookie_name(site_id):
    """One cookie per site: through the relay all sites share the ops room PC's address."""
    return "rl_" + hashlib.sha256(str(site_id or "").encode()).hexdigest()[:10]


# ---------------------------------------------------------------- encrypted recordings
MAGIC = b"RLE1"


def new_rec_key():
    return secrets.token_bytes(32)


def key_id(key):
    return hashlib.sha256(b"radarlink-rec" + key).digest()[:4]


def recovery_text(key):
    """The key as text to write down: 13 groups of 4 letters and digits."""
    s = base64.b32encode(key).decode().rstrip("=")
    return "-".join(s[i:i + 4] for i in range(0, len(s), 4))


def key_from_recovery(text):
    s = "".join(c for c in str(text).upper() if c.isalnum()).replace("0", "O").replace("1", "I").replace("8", "B")
    try:
        key = base64.b32decode(s + "=" * (-len(s) % 8))
    except ValueError:
        key = b""
    if len(key) != 32:
        raise ValueError("That is not a recovery key (52 letters and digits, groups of 4)")
    return key


def keys_to_text(keys):
    """Recording keys for the settings file: the present one first, then older ones entered from recovery keys."""
    return " ".join(base64.b64encode(k).decode() for k in keys if k)


def keys_from_text(text):
    out = []
    for part in str(text or "").split():
        try:
            k = base64.b64decode(part)
        except ValueError:
            continue
        if len(k) == 32 and k not in out:
            out.append(k)
    return out


def encrypt(key, data):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = secrets.token_bytes(12)
    head = MAGIC + key_id(key)
    return head + nonce + AESGCM(key).encrypt(nonce, bytes(data), head)


def is_encrypted(data):
    return data[:4] == MAGIC


def decrypt(key, data):
    """Raises ValueError with a plain message when there is no key or the wrong key."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag
    if not key:
        raise ValueError("This recording is encrypted. Enter the recovery key in the Recording tab.")
    head = data[:8]
    if head[4:8] != key_id(key):
        raise ValueError("This recording was encrypted with another key. Enter its recovery key in the Recording tab.")
    try:
        return AESGCM(key).decrypt(data[8:20], data[20:], head)
    except InvalidTag:
        raise ValueError("This recording is damaged")


def read_data(data, keys):
    """Picture or index bytes, opened with whichever of the keys fits (plain data as it is)."""
    if not is_encrypted(data):
        return data
    for k in keys or []:
        if k and key_id(k) == data[4:8]:
            return decrypt(k, data)
    raise ValueError("This recording was encrypted with another key. Enter its recovery key in the Recording tab."
                     if keys else "This recording is encrypted. Enter the recovery key in the Recording tab.")


# ---------------------------------------------------------------- operator PIN
PIN_TRIES, PIN_WAIT_S = 5, 60


def make_pin(pin):
    pin = str(pin or "").strip()
    if not (pin.isdigit() and 4 <= len(pin) <= 8):
        raise ValueError("The PIN must be 4 to 8 digits")
    salt = secrets.token_bytes(16)
    return {"salt": salt.hex(), "hash": hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, 100_000).hex()}


def pin_ok(rec, pin):
    if not rec:
        return False
    h = hashlib.pbkdf2_hmac("sha256", str(pin or "").strip().encode(), bytes.fromhex(rec["salt"]), 100_000).hex()
    return hmac.compare_digest(h, rec["hash"])
