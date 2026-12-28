"""Benchmark 1000 non-AI requests of each kind (100 concurrent), then 40 concurrent AI questions for 15s. Runs against localhost:8000."""
import asyncio
import collections
import json
import sys
import time
from pathlib import Path

import httpx

sys.stdout.reconfigure(encoding="utf-8")
U = "http://127.0.0.1:8000"
CODE = json.loads((Path(__file__).resolve().parent.parent / "config.json").read_text(encoding="utf-8"))["access_code"]
head = lambda i: {"X-Code": CODE, "X-User": f"test-n{i}", "CF-Connecting-IP": f"test-{time.time_ns()}-{i}"}


async def many(name, n, call):
    room, took, codes = asyncio.Semaphore(100), [], collections.Counter()

    async def one(i):
        async with room:
            t = time.time()
            try:
                codes[await call(i)] += 1
            except httpx.HTTPError as e:
                codes[type(e).__name__] += 1
            took.append(time.time() - t)
    t0 = time.time()
    await asyncio.gather(*(one(i) for i in range(n)))
    took.sort()
    print(f"{name}: {n} requests in {time.time() - t0:.1f}s, median {took[n // 2]:.2f}s, slowest {took[-1]:.2f}s, {dict(codes)}", flush=True)


async def main():
    async with httpx.AsyncClient(timeout=60, limits=httpx.Limits(max_connections=120)) as c:
        async def page(i): return (await c.get(U + "/")).status_code
        async def drill(i): return (await c.get(U + "/api/practice", params={"subject": "Thuế", "n": 20}, headers=head(i))).status_code
        async def book(i): return (await c.post(U + "/api/chat", headers=head(i), json={"question": "soạn đề cương trắc nghiệm môn Quản trị học"})).status_code
        await many("Open page", 1000, page)
        await many("Practice 20 questions", 1000, drill)
        await many("Study set 413 questions", 200, book)
        seen = collections.Counter()

        async def ask(i):
            try:
                async with asyncio.timeout(15), c.stream("POST", U + "/api/chat", headers=head(i), json={"question": "Lạm phát là gì?"}) as r:
                    if r.status_code != 200:
                        seen[f"busy ({r.status_code})"] += 1
                        return
                    async for ln in r.aiter_lines():
                        if '"error"' in ln:
                            seen["busy"] += 1
                            return
                        if '"token"' in ln:
                            seen["got tokens within 15s"] += 1
                            return
            except TimeoutError:
                seen["queued"] += 1
        await asyncio.gather(*(ask(i) for i in range(40)))
        print("40 concurrent AI questions:", dict(seen))
        t = time.time()
        await asyncio.sleep(3)
        print("server afterwards:", (await c.get(U + "/api/info", headers=head(99))).status_code, f"{time.time() - t - 3:.2f}s")
asyncio.run(main())
