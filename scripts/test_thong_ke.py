"""Kiểm tra phần thống kê: đếm đúng, không lộ câu hỏi hay mã người dùng, chỉ mở được trên máy này. AI giả, không cần máy chủ."""
import asyncio
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
tmp = Path(tempfile.mkdtemp()) / "tk.json"
os.environ["THONG_KE"] = str(tmp)
import app.server as s  # noqa: E402
from app.stats import Stats  # noqa: E402

fails = 0


def ok(name, cond):
    global fails
    fails += not cond
    print("ĐẠT " if cond else "HỎNG", name)


async def fake(ask):
    if "hỏng" in ask.question:
        raise RuntimeError("thử")
    if "bậy" in ask.question:
        yield s.line(type="token", text="từ chối")
        yield s.line(type="done", kind="ngoai_le")
        return
    if "lâu" in ask.question:
        await asyncio.sleep(30)
    yield s.line(type="token", text="x")
    yield s.line(type="done", kind="hoc_thuat", sources=[{"subject": "Thuế"}])
s.answer = fake


async def ask(q, user, **kw):
    async for _ in s.counted(s.Ask(question=q, **kw), user):
        pass


async def leave():  # đóng trang khi chưa có chữ nào
    g = s.counted(s.Ask(question="câu lâu"), "an")
    t = asyncio.create_task(g.__anext__())
    await asyncio.sleep(.2)
    t.cancel()
    try:
        await t
    except asyncio.CancelledError:
        pass
    await g.aclose()


async def main():
    await ask("câu bí mật 1", "an")
    await ask("câu bí mật 1", "binh")  # dùng chung câu trả lời vẫn phải đếm
    await ask("câu bí mật 2", "an", subject="Triết học")
    await ask("câu bậy", "an")
    await ask("câu hỏng", "an")
    await ask("câu bí mật 3", "thu-1")
    await ask("câu bí mật 4", "")
    await leave()

asyncio.run(main())
d = s.stats.days[time.strftime("%Y-%m-%d")]
print(d)
ok("đếm người có dùng, không tính script thử", d["dung"] == 2)
ok("đếm việc", d["viec"] == {"hoi": 3, "tu_choi": 1, "loi": 1, "bo_cho": 1})
ok("môn: môn đã chọn hoặc môn của nguồn đầu tiên", d["mon"] == {"Thuế": 2, "Triết học": 1})
ok("giờ", sum(d["gio"]) == 3)
ok("đếm lượt chờ", d["cho"][0] == 4)
s.stats.opened("an"), s.stats.opened("an"), s.stats.opened("chi")
ok("mở trang không đếm trùng", d["mo"] == 2)
s.stats.save()
text = tmp.read_text(encoding="utf-8")
ok("file không có câu hỏi, không có mã người dùng", "bí mật" not in text and '"an"' not in text and '"binh"' not in text)
again = Stats(tmp)
again.add("an", "hoi")
again.add("dung", "hoi")
ok("mở lại máy chủ vẫn nhớ ai đã đếm trong ngày", again.days[time.strftime("%Y-%m-%d")]["dung"] == 3)
again.today = "2020-01-01"
again.add("an", "hoi")
ok("qua ngày thì xoá danh sách cũ", len(again.seen["dung"]) == 1)
tmp.write_text("{hỏng", encoding="utf-8")
ok("file hỏng thì đếm lại từ đầu, giữ bản cũ", Stats(tmp).days == {} and tmp.with_suffix(".hong").exists())
big = Stats(tmp)
ts = [threading.Thread(target=lambda k=k: [big.add(f"u{k}-{i}", "de", "Thuế") for i in range(500)]) for k in range(8)]
[t.start() for t in ts], [t.join() for t in ts]
v = big.days[time.strftime("%Y-%m-%d")]
ok("nhiều luồng cùng ghi không mất lượt", v["viec"]["de"] == 4000 == v["dung"])


class Req:
    def __init__(self, host="127.0.0.1", **h):
        self.client, self.headers = type("C", (), {"host": host}), {"host": "localhost:8000", **{k.replace("_", "-"): x for k, x in h.items()}}


ok("chủ trang mở được trên máy này", s.owner(Req()))
ok("qua link không mở được", not any(map(s.owner, [Req(x_forwarded_for="1.1.1.1"), Req(cf_connecting_ip="1.1.1.1"), Req(tailscale_funnel_request="?1"),
                                                  Req(host="192.168.1.5"), Req(**{"host": "127.0.0.1"}, x_forwarded_proto="https")])))
r = Req()
r.headers["host"] = "onthi.example.ts.net"
ok("tên miền lạ không mở được", not s.owner(r))
print("HỎNG", fails) if fails else print("Đạt hết")
sys.exit(bool(fails))
