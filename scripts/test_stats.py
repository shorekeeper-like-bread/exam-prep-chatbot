"""Test usage stats: accurate counts, no leaked questions or user IDs, and local-owner-only access. Uses a fake AI, no running server needed."""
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
tmp = Path(tempfile.mkdtemp()) / "stats.json"
os.environ["STATS_FILE"] = str(tmp)
import app.server as s  # noqa: E402
from app.stats import Stats  # noqa: E402

fails = 0


def ok(name, cond):
    global fails
    fails += not cond
    print("PASS" if cond else "FAIL", name)


async def fake(ask):
    if "hỏng" in ask.question:
        raise RuntimeError("test")
    if "bậy" in ask.question:
        yield s.line(type="token", text="từ chối")
        yield s.line(type="done", kind="off_topic")
        return
    if "lâu" in ask.question:
        await asyncio.sleep(30)
    yield s.line(type="token", text="x")
    yield s.line(type="done", kind="academic", sources=[{"subject": "Thuế"}])
s.answer = fake


async def ask(q, user, **kw):
    async for _ in s.counted(s.Ask(question=q, **kw), user):
        pass


async def leave():  # close the page before any token arrives
    g = s.counted(s.Ask(question="câu lâu"), "alice")
    t = asyncio.create_task(g.__anext__())
    await asyncio.sleep(.2)
    t.cancel()
    try:
        await t
    except asyncio.CancelledError:
        pass
    await g.aclose()


async def main():
    await ask("câu bí mật 1", "alice")
    await ask("câu bí mật 1", "bob")  # shared answers must still be counted
    await ask("câu bí mật 2", "alice", subject="Triết học")
    await ask("câu bậy", "alice")
    await ask("câu hỏng", "alice")
    await ask("câu bí mật 3", "test-1")
    await ask("câu bí mật 4", "")
    await leave()

asyncio.run(main())
d = s.stats.days[time.strftime("%Y-%m-%d")]
print(d)
ok("count active users, excluding test scripts", d["active"] == 2)
ok("count actions", d["actions"] == {"ask": 3, "refused": 1, "error": 1, "gave_up": 1})
ok("subjects: selected subject or first cited source", d["subjects"] == {"Thuế": 2, "Triết học": 1})
ok("hourly counts", sum(d["hours"]) == 3)
ok("count waits", d["wait"][0] == 4)
s.stats.opened("alice"), s.stats.opened("alice"), s.stats.opened("carol")
ok("unique page opens", d["opened"] == 2)
s.stats.save()
text = tmp.read_text(encoding="utf-8")
ok("file stores no questions or user IDs", "bí mật" not in text and '"alice"' not in text and '"bob"' not in text)
again = Stats(tmp)
again.add("alice", "ask")
again.add("dave", "ask")
ok("reloading remembers users already counted today", again.days[time.strftime("%Y-%m-%d")]["active"] == 3)
again.today = "2020-01-01"
again.add("alice", "ask")
ok("new day clears previous day's seen set", len(again.seen["active"]) == 1)
tmp.write_text("{broken", encoding="utf-8")
ok("corrupt file resets counts and keeps a backup", Stats(tmp).days == {} and tmp.with_suffix(".broken").exists())
big = Stats(tmp)
ts = [threading.Thread(target=lambda k=k: [big.add(f"u{k}-{i}", "practice", "Thuế") for i in range(500)]) for k in range(8)]
[t.start() for t in ts], [t.join() for t in ts]
v = big.days[time.strftime("%Y-%m-%d")]
ok("concurrent threads lose no counts", v["actions"]["practice"] == 4000 == v["active"])


class Req:
    def __init__(self, host="127.0.0.1", **h):
        self.client, self.headers = type("C", (), {"host": host}), {"host": "localhost:8000", **{k.replace("_", "-"): x for k, x in h.items()}}


ok("owner can open locally", s.owner(Req()))
ok("blocked over forwarded links", not any(map(s.owner, [Req(x_forwarded_for="1.1.1.1"), Req(cf_connecting_ip="1.1.1.1"), Req(tailscale_funnel_request="?1"),
                                                  Req(host="192.168.1.5"), Req(**{"host": "127.0.0.1"}, x_forwarded_proto="https")])))
r = Req()
r.headers["host"] = "onthi.example.ts.net"
ok("blocked on foreign host header", not s.owner(r))
print("FAIL", fails) if fails else print("All passed")
sys.exit(bool(fails))
