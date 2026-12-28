"""Daily usage counts for the site owner. Numbers only: no questions, names, network addresses or browser ids are kept."""
import hashlib
import json
import os
import secrets
import threading
import time
from pathlib import Path

FILE = Path(os.environ.get("STATS_FILE") or Path(__file__).resolve().parent.parent / "data/stats.json")
KEEP = 400  # days kept
MAX_PEOPLE = 20000  # browser ids can be faked, this keeps the file from growing without limit


def blank():
    return {"opened": 0, "active": 0, "hours": [0] * 24, "subjects": {}, "actions": {}, "wait": [0, 0.0, 0.0], "long_waits": 0, "queue": 0}


class Stats:
    """days: {"2026-12-24": counts}. Counting each person once means remembering who came today: only a hash salted with
    a random string is kept. The salt changes daily and old hashes are dropped, so nobody can be followed from one day to the next."""

    def __init__(self, file=FILE):
        self.file, self.lock, self.dirty = file, threading.Lock(), False
        try:
            d = json.loads(file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            d = {}
        except ValueError:  # power cut while saving: keep the broken file for a look and count from zero
            file.replace(file.with_suffix(".broken"))
            d = {}
        self.days, t = d.get("days", {}), d.get("today", {})
        self.today, self.salt = t.get("day", ""), t.get("salt", "")
        self.seen = {k: set(t.get(k, [])) for k in ("opened", "active")}

    def day(self):
        now = time.strftime("%Y-%m-%d")
        if now != self.today:
            self.today, self.salt, self.seen = now, secrets.token_hex(8), {"opened": set(), "active": set()}
            for old in sorted(self.days)[:-KEEP]:
                del self.days[old]
        self.dirty = True
        return self.days.setdefault(now, blank())

    def person(self, d, kind, user):
        got = self.seen[kind]
        if len(got) < MAX_PEOPLE:
            got.add(hashlib.sha256((self.salt + user).encode()).hexdigest()[:12])
        d[kind] = len(got)

    def opened(self, user):
        if real(user):
            with self.lock:
                self.person(self.day(), "opened", user)

    def add(self, user, what, subject=""):
        """Something a user did (ask, image, make, practice) or something that went badly (busy, error, refused, gave_up)."""
        if not real(user):
            return
        with self.lock:
            d = self.day()
            d["actions"][what] = d["actions"].get(what, 0) + 1
            if what in ("ask", "image", "make", "practice"):
                self.person(d, "active", user)
                d["hours"][time.localtime().tm_hour] += 1
            if subject:
                d["subjects"][subject] = d["subjects"].get(subject, 0) + 1

    def waited(self, user, seconds, queue):
        if not real(user):
            return
        with self.lock:
            d = self.day()
            n, total, top = d["wait"]
            d["wait"] = [n + 1, round(total + seconds, 1), round(max(top, seconds), 1)]
            d["long_waits"] += seconds > 60
            d["queue"] = max(d["queue"], queue)

    def save(self):
        with self.lock:
            if not self.dirty:
                return
            text = json.dumps({"days": self.days, "today": {"day": self.today, "salt": self.salt, **{k: sorted(v) for k, v in self.seen.items()}}}, ensure_ascii=False)
            self.dirty = False
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(self.file)


def real(user):
    """The page always sends an id. Test scripts send none, or one starting with "test-", and are not counted."""
    return bool(user) and not user.startswith("test-")
