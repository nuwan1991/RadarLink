#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""User accounts and roles for the web pages.

Roles (each includes the ones before it):
  viewer    live view, playback, snapshots and clip export, about
  operator  + manual tracks and alarms, remote control (which also needs the control password
              and the ALLOW switch on the radar PC)
  admin     + changing settings from the web settings page
The RadarLink window uses the same list: ordinary users get the basic screen without a password, and
the settings need an admin login (once an admin with an own password exists).

Passwords are stored only as salted PBKDF2-SHA256 hashes. Logins use HTTP Basic (use HTTPS so the
password is encrypted on the network). After 10 wrong passwords from one address within 5 minutes,
that address is locked out for 5 minutes.
"""
import base64, hashlib, hmac, os, re, threading, time

ROLES = ("viewer", "operator", "admin")
RANK = {r: i for i, r in enumerate(ROLES)}
ITERATIONS = 200_000
MAX_USERS = 50
MIN_PASSWORD = 8
SHORT_PASSWORD = 4        # while 'Short passwords (trial)' is on
DEFAULT_USER, DEFAULT_PASSWORD = "radar", "changeme"
FAIL_LIMIT, FAIL_WINDOW, LOCK_SECONDS = 10, 300, 300
CACHE_SECONDS = 600


def allowed(role, need):
    return RANK.get(role, -1) >= RANK[need]


def check_name(name):
    name = str(name or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,32}", name):
        raise ValueError("User names: 1-32 letters, digits, '.', '_' or '-'")
    return name


def check_password(pw, allow_default=False, short=False):
    """short: the trial setting is on, so 4 characters are enough."""
    pw = str(pw or "")
    need = SHORT_PASSWORD if short else MIN_PASSWORD
    if len(pw) < need and not (allow_default and pw == DEFAULT_PASSWORD):
        raise ValueError(f"Passwords need at least {need} characters")
    return pw


def _hash(pw, salt, iterations=ITERATIONS):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, iterations).hex()


def make_user(name, password, role="viewer", default=False):
    if role not in ROLES:
        raise ValueError(f"Role must be one of {', '.join(ROLES)}")
    salt = os.urandom(16)
    return {"name": check_name(name), "role": role, "salt": salt.hex(), "iter": ITERATIONS,
            "hash": _hash(password, salt), "default": bool(default)}


def set_password(user, password):
    salt = os.urandom(16)
    user.update(salt=salt.hex(), iter=ITERATIONS, hash=_hash(password, salt), default=False)


def verify(user, password):
    try:
        h = _hash(password, bytes.fromhex(user["salt"]), int(user.get("iter", ITERATIONS)))
    except (KeyError, ValueError):
        return False
    return hmac.compare_digest(h, user.get("hash", ""))


def validate_users(value):
    if not isinstance(value, list) or len(value) > MAX_USERS:
        raise ValueError(f"Users must be a list of up to {MAX_USERS}")
    out, seen = [], set()
    for u in value:
        if not isinstance(u, dict):
            raise ValueError("Invalid user record")
        name = check_name(u.get("name"))
        if name.lower() in seen:
            raise ValueError(f"User '{name}' appears twice")
        seen.add(name.lower())
        if u.get("role") not in ROLES or len(str(u.get("hash", ""))) != 64:
            raise ValueError(f"Invalid record for user '{name}'")
        out.append({"name": name, "role": u["role"], "salt": str(u.get("salt", "")), "iter": int(u.get("iter", ITERATIONS)),
                    "hash": str(u["hash"]), "default": bool(u.get("default", False))})
    return out


def admins(users):
    return [u for u in users if u["role"] == "admin"]


class Authenticator:
    """Checks HTTP Basic logins against the user list; remembers good logins for a while (hashing is
    deliberately slow) and locks out addresses that keep guessing."""

    def __init__(self, get_users, on_event=None):
        self.get_users = get_users
        self.on_event = on_event   # (event, user, address, detail) -> written to the security log
        self.refused = {}          # address -> time a lock-out was last logged
        self.lock = threading.Lock()
        self.cache = {}            # sha256(header) -> (name, role, expires, users signature)
        self.fails = {}            # address -> [times]
        self.log = []              # (time, address, user, result)

    def _sig(self, users):
        return tuple((u["name"], u["role"], u["hash"]) for u in users)

    def locked(self, addr):
        now = time.time()
        with self.lock:
            f = [t for t in self.fails.get(addr, []) if now - t < max(FAIL_WINDOW, LOCK_SECONDS)]
            self.fails[addr] = f
            recent = [t for t in f if now - t < FAIL_WINDOW]
            return len(recent) >= FAIL_LIMIT and now - f[-1] < LOCK_SECONDS

    def _note(self, addr, user, result):
        self.log.append((time.time(), addr, user, result))
        del self.log[:-200]

    def _event(self, *a):
        if self.on_event:
            try:
                self.on_event(*a)
            except Exception as e:                  # the log must never stop a login
                print(f"[!] security log: {e}")

    def login(self, header, addr, how="password"):
        """-> (user dict, None) or (None, 'missing' | 'wrong' | 'locked')."""
        addr = addr.removeprefix("::ffff:")
        if not header or not header.startswith("Basic "):
            return None, "missing"
        users = self.get_users() or []
        sig = self._sig(users)
        key = hashlib.sha256(header.encode()).hexdigest()
        now = time.time()
        with self.lock:
            hit = self.cache.get(key)
            if hit and hit[2] > now and hit[3] == sig:
                return {"name": hit[0], "role": hit[1]}, None
        try:
            name, _, pw = base64.b64decode(header[6:]).decode("utf-8").partition(":")
        except (ValueError, UnicodeDecodeError):
            name, pw = "", ""
        user, why = self.check(name, pw, addr, how)
        if user:
            with self.lock:
                self.cache[key] = (user["name"], user["role"], now + CACHE_SECONDS, sig)
                if len(self.cache) > 500:
                    self.cache = {k: v for k, v in self.cache.items() if v[2] > now}
        return user, why

    def check(self, name, pw, addr, how="password"):
        """Name and password -> (user dict with hash, None) or (None, 'wrong' | 'locked'). Slow on purpose."""
        addr = (addr or "").removeprefix("::ffff:")
        now = time.time()
        if self.locked(addr):
            with self.lock:
                first = now - self.refused.get(addr, 0) > LOCK_SECONDS
                if first:
                    self.refused[addr] = now
            if first:
                self._event("login refused", name[:32], addr, "too many wrong passwords from this address")
            return None, "locked"
        users = self.get_users() or []
        user = next((u for u in users if u["name"].lower() == str(name).lower()), None)
        if user and verify(user, pw):
            with self.lock:
                self._note(addr, user["name"], "ok")
            self._event("login", user["name"], addr, how)
            return {"name": user["name"], "role": user["role"], "hash": user["hash"]}, None
        if not user:
            verify({"salt": "00" * 16, "hash": "0" * 64}, pw)   # same time whether or not the user exists
        with self.lock:
            self.fails.setdefault(addr, []).append(now)
            self._note(addr, str(name)[:32], "wrong password")
        self._event("login failed", str(name)[:32], addr, how + (", no such user" if not user else ", wrong password"))
        time.sleep(1)
        return None, "wrong"

    def recent(self, n=8):
        with self.lock:
            return list(self.log[-n:])
