"""Test answer sharing (memo, flying) with a fake AI, without a running server or Ollama. Takes a few seconds after loading the index."""
import asyncio
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app.server as s

calls, mode = [], "ok"


async def fake(ask):
    calls.append(ask.question)
    yield s.line(type="status", text="…")
    async with s.gpu:
        await asyncio.sleep(.2)
    yield s.line(type="token", text=f"answer {len(calls)}")
    yield s.line(type="error", text="broken") if mode == "error" else s.line(type="done", kind="academic")
s.answer = fake


async def go(q, **kw):
    got = [json.loads(x) for ln in [ln async for ln in s.alive(s.Ask(question=q, **kw))] for x in ln.splitlines()]
    return "".join(d["text"] for d in got if d["type"] == "token"), [d["type"] for d in got]


async def main():
    global mode
    r = await asyncio.gather(*(go(q) for q in ["GDP là gì?", "gdp là gì", " GDP  là gì ? "] * 10))
    assert len(calls) == 1 and {x[0] for x in r} == {"answer 1"}, (calls, r[:3])
    assert (await go("GDP là gì"))[1] == ["token", "done"]
    calls.clear()
    await go("GDP là gì?", subject=s.index.subjects[0])
    await go("GDP là gì?", history=[{"role": "user", "content": "x"}])
    await go("GDP là gì?", think=True)
    await go("thuế là gì?"), await go("thuê là gì?")
    assert len(calls) == 5, calls
    calls.clear(); mode = "error"
    await go("câu lỗi"); mode = "ok"
    await go("câu lỗi"); assert len(calls) == 2, "failed answers must not be cached"
    # first asker closes the page mid-stream
    calls.clear()
    first = asyncio.create_task(go("bỏ dở")); await asyncio.sleep(.05)
    rest = [asyncio.create_task(go("bỏ dở")) for _ in range(3)]; await asyncio.sleep(.05); first.cancel()
    assert len({x[0] for x in await asyncio.gather(*rest)}) == 1 and len(calls) == 2, calls
    # queue is full: new questions are rejected, cached ones are still served
    s.line_up.extend(object() for _ in range(s.MAX_WAITING))
    assert (await go("câu mới"))[1] == ["error"] and (await go("GDP là gì"))[1] == ["token", "done"]
    s.line_up.clear()
    assert not s.flying and len(s.memo) <= s.MAX_MEMO
    q = "Mình chọn B mà bị sai, giảng giúp mình câu này (đề ghi đáp án A):\nThuế là gì?\nA. x\nB. y"
    assert s.EXPLAIN.match(q) and s.EXPLAIN.match("Giảng giúp mình câu này:\nx") and not s.EXPLAIN.match("Giảng giúp mình câu này")
    print("All passed")
asyncio.run(main())
