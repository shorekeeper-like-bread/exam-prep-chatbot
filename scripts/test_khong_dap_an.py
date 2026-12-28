"""Đo độ đúng ở câu trắc nghiệm mà đề cương KHÔNG ghi đáp án.

Lấy câu đã biết đáp án rồi giấu đáp án đi: tắt ngân hàng câu hỏi, bỏ các đoạn chứa chính câu đó, xoá dấu đáp án trong đoạn còn lại.
Chạy: python scripts/test_khong_dap_an.py <số câu mỗi môn> [tối đa bao nhiêu câu] [full | full moi | chon]     Kết quả nối vào data/do_khong_dap_an.jsonl, chạy lại thì làm tiếp.
      python scripts/test_khong_dap_an.py xem      chỉ xem bảng kết quả
chon: đo bước chốt đáp án (choose trong server.py), có và không có đoạn trích, ghi ra data/do_chon_dap_an.jsonl.
full: viết trọn câu trả lời theo cách cũ, không chốt đáp án trước; full moi: đúng như trang đang chạy, ghi ra data/do_moi.jsonl; bình thường dừng ngay khi thấy chữ cái cho nhanh.
"""
import asyncio
import contextvars
import json
import random
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
PICK = "chon" in sys.argv
OUT = Path(__file__).resolve().parent.parent / ("data/do_chon_dap_an.jsonl" if PICK else "data/do_moi.jsonl" if "moi" in sys.argv else "data/do_khong_dap_an.jsonl")
LETTER = re.compile(r"(?:[Đđ]áp án|ĐÁP ÁN|[Pp]hương án|[Cc]họn)[^\nA-D]{0,60}?(?<![\w])([A-D])(?![\w'])|\*\*\s*([A-D])\s*[.:)*]")


def read():
    return [json.loads(x) for x in OUT.read_text(encoding="utf-8").splitlines()] if OUT.exists() else []


def table(rows):
    def show(name, v):
        ok = sum(r["dung"] for r in v)
        print(f"{name[:46]:<46} {ok:>4}/{len(v):<4} {ok / len(v):>5.0%}")
    if not rows:
        return
    show("TẤT CẢ", rows)
    groups = [("có số liệu", lambda r: r["tinh"]), ("lý thuyết", lambda r: not r["tinh"]), ("đã chọn môn", lambda r: r["co_mon"]), ("không chọn môn", lambda r: not r["co_mon"]),
              ("có đoạn liên quan", lambda r: r["doan"]), ("không có đoạn nào", lambda r: not r["doan"]), ("không ra chữ cái", lambda r: not r["chon"]), ("bị từ chối", lambda r: r["loai"] != "hoc_thuat")]
    for name, f in groups:
        if v := [r for r in rows if f(r)]:
            show("  " + name, v)
    if "chon2" in rows[0]:
        two = [{**r, "dung": r["chon2"] == r["dung_la"]} for r in rows]
        show("  không đưa đoạn trích", two)
        show("  hai cách giống nhau", [r for r in rows if r["chon"] == r["chon2"]])
        show("  hai cách khác nhau", [r for r in rows if r["chon"] != r["chon2"]] or rows)
    for lo, hi in ((0, .55), (.55, .6), (.6, .65), (.65, .7), (.7, .75), (.75, 1)):
        if v := [r for r in rows if lo <= r["giong"] < hi]:
            show(f"  độ giống đoạn tốt nhất {lo}-{hi}", v)
    by = defaultdict(list)
    for r in rows:
        by[r["mon"]].append(r)
    print()
    for k, v in sorted(by.items(), key=lambda x: sum(r["dung"] for r in x[1]) / len(x[1])):
        show(k, v)


if "xem" in sys.argv:
    table(read())
    sys.exit()

import httpx  # noqa: E402

import app.server as s  # noqa: E402

now, search = contextvars.ContextVar("now"), s.index.search
HIDE = re.compile(r"(?mi)^\W*(đáp án|đ/án|đa|answer|ans|the correct answer is)( đúng)?( là)?\s*[:：]\s*[A-D]\b.{0,3}$")


def hidden_search(query, subject=None, k=6, quiz=False):
    q, out = now.get(), []
    for d in search(query, subject, 16, quiz)[0]:
        t = s.flat(d["text"])
        if q["dau"] in t or q["cuoi"] in t or len(q["dung"]) > 24 and q["dung"] in t and "ĐÁP ÁN]" in d["text"]:
            continue
        out.append({**d, "text": HIDE.sub("", d["text"].replace("[ĐÁP ÁN] ", ""))})
    q["so"] = max((d["score"] for d in out), default=0)
    return out[:k], q["so"]


s.index.search, s.bank.find = hidden_search, lambda *a, **k: []
s.PICK_FIRST = "moi" in sys.argv


async def one(client, mon, item, co_mon, full):
    text = f"{item['stem']}\n" + "\n".join(f"{k}. {v}" for k, v in item["options"].items())
    key = s.flat(item["stem"])
    now.set({"dau": key[:40], "cuoi": key[-40:], "dung": s.flat(item["options"][item["answer"]]), "so": 0})
    ask = s.Ask(question=text[:2000], subject=mon if co_mon else None)
    async with s.gpu:
        t0 = time.time()
        if PICK:
            docs = (await s.run_in_threadpool(s.index.search, text, ask.subject, quiz=True))[0]
            ctx = "\n\n".join(f"[{i}] {d['title']} ({d['subject']}, trang {d['page']})\n{d['text']}" for i, d in enumerate(docs, 1))
            sums = await s.compute(client, text, None) if len(re.findall(r"\d+", text)) >= 2 and s.NEED.search(text) else ""
            a, why = await s.choose(client, text, ctx if now.get()["so"] >= s.WEAK else "", sums)
            b, why2 = await s.choose(client, text, "", sums)
            return {"mon": mon, "co_mon": co_mon, "de": text, "dung_la": item["answer"], "chon": a, "chon2": b, "dung": a == item["answer"], "loai": "hoc_thuat", "tinh": bool(sums),
                    "doan": now.get()["so"] >= s.WEAK, "giong": round(now.get()["so"], 3), "giay": round(time.time() - t0, 1), "vi": why, "vi2": why2}
        kind, query = await s.route(client, ask)
        out, docs, got = "", [], ""
        if kind == "hoc_thuat":
            async for t in s.solve(client, ask, None, query, docs, False):
                if isinstance(t, s.Note):
                    continue
                if t.startswith("⚠"):
                    docs.append({"canh_bao": t})
                    continue
                out += t
                if not full and (m := LETTER.search(out)) and len(out) > m.end() + 1:
                    break
        # viết trọn thì lấy lần nhắc "đáp án X" đầu tiên, đúng cái sinh viên đọc thấy trước
        if m := LETTER.search(out):
            got = m[1] or m[2]
    return {"mon": mon, "co_mon": co_mon, "de": text, "dung_la": item["answer"], "chon": got, "dung": got == item["answer"], "loai": kind,
            "tinh": bool(len(re.findall(r"\d+", text)) >= 2 and s.NEED.search(text)), "doan": any("text" in d for d in docs), "phan_van": any("phân vân" in d.get("canh_bao", "") for d in docs), "giong": round(now.get()["so"], 3), "giay": round(time.time() - t0, 1),
            "tra_loi": out[:1500 if full else 200], "cuoi": out[-200:] if full else ""}


async def main():
    args, full = [int(x) for x in sys.argv[1:] if x.isdigit()], "full" in sys.argv
    each, top = args[0], args[1] if len(args) > 1 else 10 ** 9
    s.gpu = asyncio.Semaphore(3)  # chừa một chỗ cho người đang dùng trang thật
    rng, seen, todo = random.Random(2412), {r["de"].split("\n")[0] for r in read()}, []
    for mon, pool in sorted(s.bank.practice.items()):
        for i, q in enumerate(rng.sample(pool, min(each, len(pool)))):
            q = s.shuffled(q, rng)
            if q["stem"] not in seen:
                todo.append((mon, q, i % 2 == 0))
                seen.add(q["stem"])
    rng.shuffle(todo)
    todo, t0, done = todo[:top], time.time(), []
    print(f"Cần làm {len(todo)} câu", flush=True)
    async with httpx.AsyncClient(timeout=180, verify=False) as client:
        with OUT.open("a", encoding="utf-8") as f:
            async def run(x):
                try:
                    r = await one(client, *x, full)
                except (httpx.HTTPError, KeyError) as e:
                    print("lỗi", repr(e), flush=True)
                    return
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                f.flush()
                done.append(r)
                if len(done) % 50 == 0:
                    print(f"{len(done)}/{len(todo)} câu, đúng {sum(d['dung'] for d in done)}, {len(done) / (time.time() - t0) * 60:.0f} câu/phút", flush=True)
            await asyncio.gather(*(asyncio.create_task(run(x)) for x in todo))
    print(f"Xong {len(done)} câu trong {time.time() - t0:.0f} giây")
    table(read())

asyncio.run(main())
