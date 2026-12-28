"""Measure accuracy on multiple-choice questions when the outlines have NO answer key.

Takes questions with known answers and hides the key: disables the question bank, drops chunks containing the question itself, and strips answer markers from remaining chunks.
Run: python scripts/test_no_key.py <per_subject> [max_questions] [full | full new | pick]     Appends results to data/measure_no_key.jsonl; re-running resumes.
     python scripts/test_no_key.py view      print the results table only
pick: measure the answer-picking step (choose in server.py), with and without excerpts, writing to data/measure_pick.jsonl.
full: write the full answer the old way without picking first; full new: match live behaviour, writing to data/measure_new.jsonl; default stops right after the chosen letter for speed.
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
PICK = "pick" in sys.argv
OUT = Path(__file__).resolve().parent.parent / ("data/measure_pick.jsonl" if PICK else "data/measure_new.jsonl" if "new" in sys.argv else "data/measure_no_key.jsonl")
LETTER = re.compile(r"(?:[Đđ]áp án|ĐÁP ÁN|[Pp]hương án|[Cc]họn)[^\nA-D]{0,60}?(?<![\w])([A-D])(?![\w'])|\*\*\s*([A-D])\s*[.:)*]")


def read():
    return [json.loads(x) for x in OUT.read_text(encoding="utf-8").splitlines()] if OUT.exists() else []


def table(rows):
    def show(name, v):
        ok = sum(r["correct"] for r in v)
        print(f"{name[:46]:<46} {ok:>4}/{len(v):<4} {ok / len(v):>5.0%}")
    if not rows:
        return
    show("ALL", rows)
    groups = [("with numbers", lambda r: r["calc"]), ("theory", lambda r: not r["calc"]), ("subject selected", lambda r: r["with_subject"]), ("no subject selected", lambda r: not r["with_subject"]),
              ("with relevant chunks", lambda r: r["has_docs"]), ("no relevant chunks", lambda r: not r["has_docs"]), ("no letter picked", lambda r: not r["pick"]), ("refused", lambda r: r["kind"] != "academic")]
    for name, f in groups:
        if v := [r for r in rows if f(r)]:
            show("  " + name, v)
    if "pick2" in rows[0]:
        two = [{**r, "correct": r["pick2"] == r["answer"]} for r in rows]
        show("  without excerpts", two)
        show("  both solves agree", [r for r in rows if r["pick"] == r["pick2"]])
        show("  two solves disagree", [r for r in rows if r["pick"] != r["pick2"]] or rows)
    for lo, hi in ((0, .55), (.55, .6), (.6, .65), (.65, .7), (.7, .75), (.75, 1)):
        if v := [r for r in rows if lo <= r["score"] < hi]:
            show(f"  best chunk score {lo}-{hi}", v)
    by = defaultdict(list)
    for r in rows:
        by[r["subject"]].append(r)
    print()
    for k, v in sorted(by.items(), key=lambda x: sum(r["correct"] for r in x[1]) / len(x[1])):
        show(k, v)


if "view" in sys.argv:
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
        if q["head"] in t or q["tail"] in t or len(q["right"]) > 24 and q["right"] in t and "ĐÁP ÁN]" in d["text"]:
            continue
        out.append({**d, "text": HIDE.sub("", d["text"].replace("[ĐÁP ÁN] ", ""))})
    q["score"] = max((d["score"] for d in out), default=0)
    return out[:k], q["score"]


s.index.search, s.bank.find = hidden_search, lambda *a, **k: []
s.PICK_FIRST = "new" in sys.argv


async def one(client, subject, item, with_subject, full):
    text = f"{item['stem']}\n" + "\n".join(f"{k}. {v}" for k, v in item["options"].items())
    key = s.flat(item["stem"])
    now.set({"head": key[:40], "tail": key[-40:], "right": s.flat(item["options"][item["answer"]]), "score": 0})
    ask = s.Ask(question=text[:2000], subject=subject if with_subject else None)
    async with s.gpu:
        t0 = time.time()
        if PICK:
            docs = (await s.run_in_threadpool(s.index.search, text, ask.subject, quiz=True))[0]
            ctx = "\n\n".join(f"[{i}] {d['title']} ({d['subject']}, trang {d['page']})\n{d['text']}" for i, d in enumerate(docs, 1))
            sums = await s.compute(client, text, None) if len(re.findall(r"\d+", text)) >= 2 and s.NEED.search(text) else ""
            a, why = await s.choose(client, text, ctx if now.get()["score"] >= s.WEAK else "", sums)
            b, why2 = await s.choose(client, text, "", sums)
            return {"subject": subject, "with_subject": with_subject, "question": text, "answer": item["answer"], "pick": a, "pick2": b, "correct": a == item["answer"], "kind": "academic", "calc": bool(sums),
                    "has_docs": now.get()["score"] >= s.WEAK, "score": round(now.get()["score"], 3), "seconds": round(time.time() - t0, 1), "why": why, "why2": why2}
        kind, query = await s.route(client, ask)
        out, docs, got = "", [], ""
        if kind == "academic":
            async for t in s.solve(client, ask, None, query, docs, False):
                if isinstance(t, s.Note):
                    continue
                if t.startswith("⚠"):
                    docs.append({"warning": t})
                    continue
                out += t
                if not full and (m := LETTER.search(out)) and len(out) > m.end() + 1:
                    break
        # in full mode, take the first "answer X" mention, which is what the student sees first
        if m := LETTER.search(out):
            got = m[1] or m[2]
    return {"subject": subject, "with_subject": with_subject, "question": text, "answer": item["answer"], "pick": got, "correct": got == item["answer"], "kind": kind,
            "calc": bool(len(re.findall(r"\d+", text)) >= 2 and s.NEED.search(text)), "has_docs": any("text" in d for d in docs), "unsure": any("phân vân" in d.get("warning", "") for d in docs), "score": round(now.get()["score"], 3), "seconds": round(time.time() - t0, 1),
            "reply": out[:1500 if full else 200], "tail": out[-200:] if full else ""}


async def main():
    args, full = [int(x) for x in sys.argv[1:] if x.isdigit()], "full" in sys.argv
    each, top = args[0], args[1] if len(args) > 1 else 10 ** 9
    s.gpu = asyncio.Semaphore(3)  # leave one slot for real users on the live site
    rng, seen, todo = random.Random(2412), {r["question"].split("\n")[0] for r in read()}, []
    for subject, pool in sorted(s.bank.practice.items()):
        for i, q in enumerate(rng.sample(pool, min(each, len(pool)))):
            q = s.shuffled(q, rng)
            if q["stem"] not in seen:
                todo.append((subject, q, i % 2 == 0))
                seen.add(q["stem"])
    rng.shuffle(todo)
    todo, t0, done = todo[:top], time.time(), []
    print(f"Todo: {len(todo)} questions", flush=True)
    async with httpx.AsyncClient(timeout=180, verify=False) as client:
        with OUT.open("a", encoding="utf-8") as f:
            async def run(x):
                try:
                    r = await one(client, *x, full)
                except (httpx.HTTPError, KeyError) as e:
                    print("error", repr(e), flush=True)
                    return
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                f.flush()
                done.append(r)
                if len(done) % 50 == 0:
                    print(f"{len(done)}/{len(todo)} questions, {sum(d['correct'] for d in done)} correct, {len(done) / (time.time() - t0) * 60:.0f} q/min", flush=True)
            await asyncio.gather(*(asyncio.create_task(run(x)) for x in todo))
    print(f"Done {len(done)} questions in {time.time() - t0:.0f}s")
    table(read())

asyncio.run(main())
