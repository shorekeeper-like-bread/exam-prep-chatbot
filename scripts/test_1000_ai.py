"""Bắn N câu hỏi AI đúng một lúc (mặc định 1000), chờ tới khi mọi câu có kết quả. Rồi 1000 lượt mở trang cùng lúc, và 200 lượt qua link internet. Mất khoảng 3-4 phút.
Thêm tham số: test_1000_ai.py 100 = 100 người cùng lúc (không đo mở trang); test_1000_ai.py 100 300 = 100 người rải đều trong 300 giây, đi qua link internet.
Mỗi người hỏi một câu khác nhau; thêm chữ trung ở cuối thì cả nhóm chỉ hỏi 10 câu."""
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
MOI = Path(__file__).resolve().parent.parent / "LINK-MOI.txt"  # dòng đầu là link đang gửi mọi người
LINK = os.environ.get("LINK") or (MOI.read_text(encoding="utf-8-sig").split()[0] if MOI.exists() else U)
N = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
SPREAD = float(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] != "trung" else 0
BASE = LINK if SPREAD else U
CODE = json.loads((Path(__file__).resolve().parent.parent / "config.json").read_text(encoding="utf-8"))["access_code"]
Q = ["Lạm phát là gì?", "Thuế giá trị gia tăng là gì?", "Các chức năng của quản trị là gì?", "Bảo hiểm hàng không gồm những loại nào?",
     "GDP là gì?", "Thuế thu nhập doanh nghiệp là gì?", "Hoạch định là gì?", "Cung và cầu là gì?", "Thất nghiệp là gì?", "Lãnh đạo khác quản lý thế nào?"]

if "trung" not in sys.argv:  # mặc định mỗi người một câu khác nhau, vì câu trùng được dùng chung câu trả lời
    books = json.loads((Path(__file__).resolve().parent.parent / "data/de_cuong_tn.json").read_text(encoding="utf-8"))
    names = sorted({(m, (p.get("ten") if isinstance(p, dict) else p[0])) for m, v in books["mon"].items() for p in v})
    Q = [f"{t} (môn {m}) gồm những ý chính nào?" for m, t in names]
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
    print(f"Mở trang {url}: {n} lượt cùng lúc, hết {time.time() - t0:.1f}s, giữa {took[n // 2]:.2f}s, chậm nhất {took[-1]:.2f}s, {dict(codes)}", flush=True)


async def main():
    async with httpx.AsyncClient(timeout=httpx.Timeout(900), limits=httpx.Limits(max_connections=None)) as c:
        out, spans, live, probe, lost = [], [], True, [], []
        start = time.time()

        async def ask(i):
            await asyncio.sleep(random.uniform(0, SPREAD))
            t0 = time.time()
            head = {"X-Code": CODE, "X-User": f"thu-k{i}", **({} if SPREAD else {"CF-Connecting-IP": f"k-{time.time_ns()}-{i}"})}
            first, text = None, ""
            try:
                async with c.stream("POST", BASE + "/api/chat", headers=head, json={"question": Q[i % len(Q)]}) as r:
                    if r.status_code != 200:
                        out.append((f"báo bận ({r.status_code})", time.time() - t0))
                        return
                    async for ln in r.aiter_lines():
                        d = json.loads(ln) if ln.strip() else {}
                        if d.get("type") == "error":
                            out.append(("báo bận (trong hàng)" if "quá đông" in d["text"] else "LỖI " + d["text"][:80], time.time() - t0))
                            return
                        if d.get("type") == "token":
                            first = first or time.time() - t0
                            text += d.get("text", "")
                end = time.time() - t0
                out.append(("được trả lời" if len(text) > 80 else f"trả lời quá ngắn: {text!r}", end))
                if first:
                    spans.append((first + t0 - start, end + t0 - start, first))
            except httpx.HTTPError as e:
                out.append((f"rớt kết nối {type(e).__name__}", time.time() - t0))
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
        print(f"{N} câu hỏi AI {f"rải trong {SPREAD:.0f}s qua link" if SPREAD else "cùng lúc"}, xong hết sau {time.time() - start:.0f}s")
        for k, v in collections.Counter(k for k, _ in out).most_common():
            ts = sorted(t for kk, t in out if kk == k)
            print(f"  {k}: {v} (nhanh nhất {ts[0]:.1f}s, giữa {ts[len(ts) // 2]:.1f}s, lâu nhất {ts[-1]:.1f}s)")
        if spans:
            print("  nhiều nhất cùng một thời điểm đang viết:", max(sum(a <= s < b for a, b, _ in spans) for s, _, _ in spans))
            print("  chờ bao lâu mới thấy chữ đầu tiên:", sorted(round(w) for _, _, w in spans))
            print(f"  tốc độ: {len(spans) / max(b for _, b, _ in spans) * 60:.1f} câu/phút")
        if lost:
            print("  rớt kết nối ở giây thứ:", sorted(lost))
        print("  mở trang trong lúc đó:", dict(collections.Counter(str(s) for s, _ in probe)), f"chậm nhất {max(t for _, t in probe):.2f}s", flush=True)
        if N < 1000 or SPREAD:
            return
        await pages(c, U + "/", 1000)
        await pages(c, LINK + "/", 200)
asyncio.run(main())
