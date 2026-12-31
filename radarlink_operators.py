# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Operator on duty at the radar PC.

Operators (number, rank, name) are kept in operators.json and picked from a list; no password for now.
The one on duty goes with every recorded picture, with the live radar data and on snapshots and clips.
Nobody is on duty after a start, so a new watch is never recorded under the previous person's name.
Without passwords this says who was selected, not proof of who it was.

operator_log.csv keeps changes of operator, stream start / stop and capture device changes. It is separate
from the rolling recordings, so it stays after old pictures are deleted.
"""
import csv, datetime, json, os, re, threading, time

RANKS = ("OS", "AB", "LS", "PO", "CPO", "FCPO", "MCPO", "MID", "ASLT", "SLT", "LT", "LCDR", "CDR", "CAPT",
         "CDRE", "RADM", "VADM", "ADM")
MAX_OPERATORS = 500
LOG_HEADER = ("utc", "event", "number", "rank", "name", "detail")
NOT_SELECTED = "not selected"
TEXT = r"[A-Za-z0-9][A-Za-z0-9 .\-/()',]*"       # plain letters: they are also drawn on the pictures


def _clean(value, what, n):
    v = " ".join(str(value or "").split())
    if not v:
        raise ValueError(f"Enter the {what}")
    if len(v) > n or not re.fullmatch(TEXT, v):
        raise ValueError(f"The {what} can have up to {n} English letters, digits and . - / ( ) ' , and must "
                         "start with a letter or digit")
    return v


def validate(number, rank, name):
    return {"number": _clean(number, "number", 20), "rank": _clean(rank, "rank", 20),
            "name": _clean(name, "name", 40)}


def public(op):
    """The part that is recorded and sent: {number, rank, name, since_utc} or None."""
    if not op:
        return None
    d = {k: op[k] for k in ("number", "rank", "name")}
    if op.get("since"):
        d["since_utc"] = datetime.datetime.fromtimestamp(op["since"], datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
    return d


def short(op):
    return f"{op['rank']} {op['name']}" if op else ""


def strip_text(op):
    """Text for the strip under snapshots and clips."""
    return "Operator: " + (f"{short(op)} (No. {op['number']})" if op else NOT_SELECTED)


def hide(tracks):
    """Tracks without the operator details (web pages when the login is off)."""
    return [{k: v for k, v in t.items() if k != "operator"} for t in tracks or []]


class OperatorBook:
    def __init__(self, folder):
        self.path = os.path.join(folder, "operators.json")
        self.log_path = os.path.join(folder, "operator_log.csv")
        self.lock = threading.RLock()
        self.items = []
        self.error = ""
        self._duty = None
        self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return
        except (OSError, ValueError) as e:
            self.error = f"The operator list could not be read ({e})"
            try:                                          # keep the damaged file, never overwrite it
                os.replace(self.path, self.path + f".damaged{int(time.time())}")
            except OSError:
                pass
            return
        for d in data if isinstance(data, list) else []:
            try:
                op = validate(d.get("number"), d.get("rank"), d.get("name"))
                op["last"] = float(d.get("last") or 0)
                pin = d.get("pin")
                if isinstance(pin, dict) and len(str(pin.get("hash", ""))) == 64 and len(str(pin.get("salt", ""))) == 32:
                    op["pin"] = {"salt": str(pin["salt"]), "hash": str(pin["hash"])}
            except (ValueError, TypeError, AttributeError):
                continue
            if not self._find(op["number"]):
                self.items.append(op)

    def _save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.items, f, indent=1)
        os.replace(tmp, self.path)

    def _find(self, number):
        key = str(number or "").strip().lower()
        return next((o for o in self.items if o["number"].lower() == key), None)

    # ---- PIN (optional, switched on by the admin)
    def get(self, number):
        with self.lock:
            o = self._find(number)
            return dict(o) if o else None

    def has_pin(self, number):
        with self.lock:
            o = self._find(number)
            return bool(o and o.get("pin"))

    def set_pin(self, number, pin):
        import radarlink_security as rsec
        rec = rsec.make_pin(pin)
        with self.lock:
            o = self._find(number)
            if not o:
                raise ValueError("That operator is no longer in the list")
            o["pin"] = rec
            self._save()
        self.log("operator PIN set", "", o)

    def clear_pin(self, number):
        with self.lock:
            o = self._find(number)
            if o and o.pop("pin", None):
                self._save()
        if o:
            self.log("operator PIN cleared", "by the admin", o)

    def check_pin(self, number, pin):
        """True or False; ValueError while too many wrong PINs make it wait."""
        import radarlink_security as rsec
        now = time.time()
        with self.lock:
            o = self._find(number)
            if not o:
                return False
            tries = [t for t in getattr(self, "_pin_fails", {}).get(o["number"], []) if now - t < rsec.PIN_WAIT_S]
            if len(tries) >= rsec.PIN_TRIES:
                raise ValueError(f"Too many wrong PINs. Wait {rsec.PIN_WAIT_S - int(now - tries[0])} seconds.")
            ok = rsec.pin_ok(o.get("pin"), pin)
            if not hasattr(self, "_pin_fails"):
                self._pin_fails = {}
            self._pin_fails[o["number"]] = [] if ok else tries + [now]
        if not ok:
            self.log("operator PIN wrong", "", o)
        return ok

    # ---- list
    def all(self):
        """Operators, most recently on duty first."""
        with self.lock:
            return [dict(o) for o in sorted(self.items, key=lambda o: (-o["last"], o["name"].lower()))]

    def add(self, number, rank, name):
        op = validate(number, rank, name)
        with self.lock:
            old = self._find(op["number"])
            if old:
                raise ValueError(f"Number {old['number']} is already saved for {short(old)}. Select it in the list.")
            if len(self.items) >= MAX_OPERATORS:
                raise ValueError(f"At most {MAX_OPERATORS} operators")
            self.items.append(dict(op, last=0.0))
            self._save()
        return op

    def edit(self, number, rank, name):
        """Correct rank or name; the number identifies the operator and stays."""
        with self.lock:
            o = self._find(number)
            if not o:
                raise ValueError("That operator is no longer in the list")
            op = validate(o["number"], rank, name)
            before = short(o)
            o.update(op)
            self._save()
            if self._duty and self._duty["number"] == o["number"]:
                self._duty = dict(op, since=self._duty["since"])
        if before != short(op):
            self.log("operator details corrected", f"was {before}", op)
        return op

    def delete(self, number):
        with self.lock:
            o = self._find(number)
            if not o:
                return
            if self._duty and self._duty["number"] == o["number"]:
                raise ValueError("This operator is on duty. Select another operator first.")
            self.items.remove(o)
            self._save()
        self.log("operator deleted", "", o)

    # ---- on duty
    @property
    def duty(self):
        with self.lock:
            return dict(self._duty) if self._duty else None

    def select(self, number):
        """Put an operator on duty (None = nobody)."""
        with self.lock:
            old = self._duty
            if number is None:
                if old:
                    self._duty = None
                    self.log("operator off duty", "no operator selected", old)
                return None
            o = self._find(number)
            if not o:
                raise ValueError("That operator is no longer in the list")
            if old and old["number"] == o["number"]:
                return self.duty
            now = time.time()
            o["last"] = now
            self._duty = {"number": o["number"], "rank": o["rank"], "name": o["name"], "since": now}
            self._save()
            self.log("operator on duty", f"took over from {short(old)} (No. {old['number']})" if old else "", o)
            return self.duty

    # ---- log
    def log(self, event, detail="", op=None):
        op = op or self.duty or {}
        row = [datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), event,
               op.get("number", ""), op.get("rank", ""), op.get("name", ""), detail]
        with self.lock:
            try:
                new = not os.path.exists(self.log_path)
                with open(self.log_path, "a", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    if new:
                        w.writerow(LOG_HEADER)
                    w.writerow(row)
                self.error = ""
            except OSError as e:                          # e.g. open in Excel: never stop the radar for it
                self.error = f"The operator log could not be written ({e})"
                print(f"[!] {self.error}")


def duty_of(args):
    """Operator on duty for a running server (None when there is no list, e.g. command-line use)."""
    book = getattr(args, "operators", None)
    return public(book.duty) if book else None
