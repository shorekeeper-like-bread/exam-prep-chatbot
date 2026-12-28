"""Đếm lượt dùng theo ngày cho chủ trang. Chỉ có con số: không lưu câu hỏi, tên, địa chỉ mạng hay mã trình duyệt."""
import hashlib
import json
import os
import secrets
import threading
import time
from pathlib import Path

FILE = Path(os.environ.get("THONG_KE") or Path(__file__).resolve().parent.parent / "data/thong_ke.json")
KEEP = 400  # số ngày giữ lại
MAX_PEOPLE = 20000  # mã trình duyệt giả được, chặn để file không phình


def blank():
    return {"mo": 0, "dung": 0, "gio": [0] * 24, "mon": {}, "viec": {}, "cho": [0, 0.0, 0.0], "cho_lau": 0, "dong": 0}


class Stats:
    """days: {"2026-12-24": số liệu}. Muốn đếm người không trùng thì phải nhớ ai đã tới trong ngày: chỉ giữ mã băm
    với chuỗi ngẫu nhiên đổi mỗi ngày, qua ngày mới là xoá, nên không nối được một người qua hai ngày."""

    def __init__(self, file=FILE):
        self.file, self.lock, self.dirty = file, threading.Lock(), False
        try:
            d = json.loads(file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            d = {}
        except ValueError:  # mất điện lúc đang ghi: giữ file hỏng lại để xem, đếm từ đầu
            file.replace(file.with_suffix(".hong"))
            d = {}
        self.days, t = d.get("ngay", {}), d.get("hom_nay", {})
        self.today, self.salt = t.get("ngay", ""), t.get("muoi", "")
        self.seen = {k: set(t.get(k, [])) for k in ("mo", "dung")}

    def day(self):
        now = time.strftime("%Y-%m-%d")
        if now != self.today:
            self.today, self.salt, self.seen = now, secrets.token_hex(8), {"mo": set(), "dung": set()}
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
                self.person(self.day(), "mo", user)

    def add(self, user, what, subject=""):
        """Một việc người dùng làm: hoi, anh, soan, de; hoặc việc không như ý: ban, loi, tu_choi, bo_cho."""
        if not real(user):
            return
        with self.lock:
            d = self.day()
            d["viec"][what] = d["viec"].get(what, 0) + 1
            if what in ("hoi", "anh", "soan", "de"):
                self.person(d, "dung", user)
                d["gio"][time.localtime().tm_hour] += 1
            if subject:
                d["mon"][subject] = d["mon"].get(subject, 0) + 1

    def waited(self, user, seconds, queue):
        if not real(user):
            return
        with self.lock:
            d = self.day()
            n, total, top = d["cho"]
            d["cho"] = [n + 1, round(total + seconds, 1), round(max(top, seconds), 1)]
            d["cho_lau"] += seconds > 60
            d["dong"] = max(d["dong"], queue)

    def save(self):
        with self.lock:
            if not self.dirty:
                return
            text = json.dumps({"ngay": self.days, "hom_nay": {"ngay": self.today, "muoi": self.salt, **{k: sorted(v) for k, v in self.seen.items()}}}, ensure_ascii=False)
            self.dirty = False
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(self.file)


def real(user):
    """Trang web luôn gửi mã; script kiểm tra không gửi, hoặc gửi mã bắt đầu bằng "thu-", thì không đếm."""
    return bool(user) and not user.startswith("thu-")
