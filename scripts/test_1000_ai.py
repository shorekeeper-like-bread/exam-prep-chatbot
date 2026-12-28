"""Fire N AI questions at the exact same moment (default 1000) and wait until all finish. Then 1000 concurrent page loads, and 200 over the public link. Takes about 3-4 minutes.
Args: test_1000_ai.py 100 = 100 concurrent users (skips page-load test); test_1000_ai.py 100 300 = 100 users spread over 300s via the public link.
Each user asks a different question; pass 'same' at the end so everyone shares 10 questions."""
import asyncio
import collections
import json
import os
import random
import sys
import time
from pathlib import Path

import httpx

sys.stdout.reconfigure(encoding="utf-8")
U = "http://127.0.0.1:8000"
PUBLIC_LINK = Path(__file__).resolve().parent.parent / "PUBLIC-LINK.txt"  # first line is the link shared with users
LINK = os.environ.get("LINK") or (PUBLIC_LINK.read_text(encoding="utf-8-sig").split()[0] if PUBLIC_LINK.exists() else U)
N = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
SPREAD = float(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] != "same" else 0
BASE = LINK if SPREAD else U
CODE = json.loads((Path(__file__).resolve().parent.parent / "config.json").read_text(encoding="utf-8"))["access_code"]
Q = ["Lạm phát là gì?", "Thuế giá trị gia tăng là gì?", "Các chức năng của quản trị là gì?", "Bảo hiểm hàng không gồm những loại nào?",
     "GDP là gì?", "Thuế thu nhập doanh nghiệp là gì?", "Hoạch định là gì?", "Cung và cầu là gì?", "Thất nghiệp là gì?", "Lãnh đạo khác quản lý thế nào?"]

if "same" not in sys.argv:  # by default each user asks a different question, since identical questions share answers
    books = json.loads((Path(__file__).resolve().parent.parent / "data/study_sets.json").read_text(encoding="utf-8"))
    names = sorted({(s, p["name"]) for s, v in books["subjects"].items() for p in v})
    Q = [f"{t} (môn {s}) gồm những ý chính nào?" for s, t in names]
    random.shuffle(Q)


async def pages(c, url, n):
    codes, took = collections.Counter(), []

    async def one():
        t = time.time()
        try:
            codes[(await c.get(url)).status_code] += 1
        except httpx.HTTPError as e:
            codes[type(e).__name__] += 1
        took.append(time.time() - t)
    t0 = time.time()
    await asyncio.gather(*(one() for _ in range(n)))
    took.sort()
    print(f"Open page {url}: {n} concurrent, {time.time() - t0:.1f}s total, median {took[n // 2]:.2f}s, slowest {took[-1]:.2f}s, {dict(codes)}", flush=True)


async def main():
    async with httpx.AsyncClient(timeout=httpx.Timeout(900), limits=httpx.Limits(max_connections=None)) as c:
        out, spans, live, probe, lost = [], [], True, [], []
        start = time.time()

        async def ask(i):
            await asyncio.sleep(random.uniform(0, SPREAD))
            t0 = time.time()
            head = {"X-Code": CODE, "X-User": f"test-k{i}", **({} if SPREAD else {"CF-Connecting-IP": f"k-{time.time_ns()}-{i}"})}
            first, text = None, ""
            try:
                async with c.stream("POST", BASE + "/api/chat", headers=head, json={"question": Q[i % len(Q)]}) as r:
                    if r.status_code != 200:
                        out.append((f"busy ({r.status_code})", time.time() - t0))
                        return
                    async for ln in r.aiter_lines():
                        d = json.loads(ln) if ln.strip() else {}
                        if d.get("type") == "error":
                            out.append(("busy (in queue)" if "quá đông" in d["text"] else "ERROR " + d["text"][:80], time.time() - t0))
                            return
                        if d.get("type") == "token":
                            first = first or time.time() - t0
                            text += d.get("text", "")
                end = time.time() - t0
                out.append(("answered" if len(text) > 80 else f"answer too short: {text!r}", end))
                if first:
                    spans.append((first + t0 - start, end + t0 - start, first))
            except httpx.HTTPError as e:
                out.append((f"dropped {type(e).__name__}", time.time() - t0))
                lost.append(round(time.time() - start))

        async def watch():
            while live:
                t = time.time()
                try:
                    probe.append(((await c.get(BASE + "/")).status_code, time.time() - t))
                except httpx.HTTPError as e:
                    probe.append((type(e).__name__, time.time() - t))
                await asyncio.sleep(2)
        w = asyncio.create_task(watch())
        await asyncio.gather(*(ask(i) for i in range(N)))
        live = False
        await w
        print(f"{N} AI questions {f'spread over {SPREAD:.0f}s via link' if SPREAD else 'at once'}, all done in {time.time() - start:.0f}s")
        for k, v in collections.Counter(k for k, _ in out).most_common():
            ts = sorted(t for kk, t in out if kk == k)
            print(f"  {k}: {v} (fastest {ts[0]:.1f}s, median {ts[len(ts) // 2]:.1f}s, slowest {ts[-1]:.1f}s)")
        if spans:
            print("  peak concurrent streams:", max(sum(a <= s < b for a, b, _ in spans) for s, _, _ in spans))
            print("  wait to first token (s):", sorted(round(w) for _, _, w in spans))
            print(f"  throughput: {len(spans) / max(b for _, b, _ in spans) * 60:.1f} answers/min")
        if lost:
            print("  connections dropped at second:", sorted(lost))
        print("  page loads meanwhile:", dict(collections.Counter(str(s) for s, _ in probe)), f"slowest {max(t for _, t in probe):.2f}s", flush=True)
        if N < 1000 or SPREAD:
            return
        await pages(c, U + "/", 1000)
        await pages(c, LINK + "/", 200)
asyncio.run(main())
