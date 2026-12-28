"""Group each subject's multiple-choice questions with answer keys into sectioned study sets: data/study_sets.json + data/study_sets.npy.

Run after build_index.py. Pass subject names to preview only those subjects without writing files.
"""
import hashlib
import json
import sys
import time
from pathlib import Path

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from app.quiz import flat, flat_option, likeness, practice  # noqa: E402
from app.rag import OLLAMA  # noqa: E402
from build_index import embed_all  # noqa: E402

NAMER = (ROOT / "app/prompts/name_sections.md").read_text(encoding="utf-8")
NAMES = ROOT / "data/section_names.json"  # cached section names so re-runs do not call the AI again
MODEL = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))["model"]


def right(q):
    return flat_option(q["options"][q["answer"]])


def distinct(items, vec):
    """Indices of questions to keep: drop near-duplicate copies, and drop both if two documents give different answers."""
    drop, stems, near = set(), [flat(q["stem"]) for q in items], vec @ vec.T
    for i, j in zip(*np.where(np.triu(near, 1) > 0.9)):
        if i in drop or j in drop or not likeness(stems[i], stems[j]):
            continue
        a, b = right(items[i]), right(items[j])
        if likeness(a, b):
            drop.add(int(j))
        elif a in map(flat_option, items[j]["options"].values()) and b in map(flat_option, items[i]["options"].values()):
            drop |= {int(i), int(j)}
    return [i for i in range(len(items)) if i not in drop]


def groups(vec, rng):
    """Cluster by meaning (k-means on normalized vectors), about 25 questions per group, merging small groups into the nearest one."""
    n = len(vec)
    k, best = min(12, max(1, round(n / 25))), None
    for _ in range(6):
        c = vec[[rng.integers(n)]]
        while len(c) < k:
            far = np.clip(1 - (vec @ c.T).max(1), 1e-9, None) ** 2
            c = np.vstack([c, vec[rng.choice(n, p=far / far.sum())]])
        for _ in range(40):
            who = (vec @ c.T).argmax(1)
            new = np.array([vec[who == g].mean(0) if (who == g).any() else c[g] for g in range(len(c))])
            new /= np.linalg.norm(new, axis=1, keepdims=True)
            if np.allclose(new, c):
                break
            c = new
        fit = (vec @ c.T).max(1).sum()
        if best is None or fit > best[0]:
            best = fit, c
    c = best[1]
    while len(c) > 1:
        size = np.bincount((vec @ c.T).argmax(1), minlength=len(c))
        if size.min() >= 6:
            break
        c = np.delete(c, size.argmin(), 0)
    return (vec @ c.T).argmax(1), c


def names(subject, samples):
    n = len(samples)
    text = "\n".join(f"<group id=\"{i}\">\n" + "\n".join(f"- {s}" for s in g) + "\n</group>" for i, g in enumerate(samples, 1))
    old = json.loads(NAMES.read_text(encoding="utf-8")) if NAMES.exists() else {}
    key = hashlib.md5(f"{NAMER}{subject}{text}".encode()).hexdigest()
    if key in old:
        return old[key]
    r = httpx.post(f"{OLLAMA}/api/chat", timeout=600, json={
        "model": MODEL, "think": False, "stream": False, "keep_alive": "30m",
        "format": {"type": "object", "required": ["names"], "properties": {"names": {"type": "array", "minItems": n, "maxItems": n, "items": {"type": "string"}}}},
        "messages": [{"role": "system", "content": NAMER}, {"role": "user", "content": f"Subject: {subject}\n{text}\nWrite {n} names in Vietnamese."}],
        "options": {"num_ctx": 8192, "num_gpu": 99, "temperature": 0, "num_predict": 500, "presence_penalty": 0}})
    r.raise_for_status()
    out = [" ".join(t.split()).strip(" .:-") for t in json.loads(r.json()["message"]["content"])["names"]]
    old[key] = [t[:1].upper() + t[1:] for t in out]
    NAMES.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    return old[key]


def book(subject, items, vec):
    """[{name, items: [question indices]}] ordered by appearance in the documents."""
    where, count = {}, {}
    for i, q in enumerate(items):
        where[i] = count[q["url"]] = count.get(q["url"], 0) + 1
    place = {i: where[i] / count[items[i]["url"]] for i in where}
    kept = distinct(items, vec)
    who, centre = groups(vec[kept], np.random.default_rng(7))
    parts = [[kept[i] for i in np.where(who == g)[0]] for g in range(len(centre))]
    order = sorted((g for g in range(len(parts)) if parts[g]), key=lambda g: np.median([place[i] for i in parts[g]]))
    room = 9 if len(order) < 4 else 6
    samples = [[f"{items[i]['stem'][:85]} → {items[i]['options'][items[i]['answer']][:35]}" for i in sorted(parts[g], key=lambda i: -(vec[i] @ centre[g]))[:room]] for g in order]
    return [{"name": t, "items": sorted(parts[g], key=lambda i: (items[i]["url"], where[i]))} for t, g in zip(names(subject, samples), order)]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.time()
    by = practice(json.loads((ROOT / "data/quiz.json").read_text(encoding="utf-8")))
    ids, items, member = {}, [], {}
    for s, qs in by.items():
        for q in qs:  # store questions shared across subjects only once
            if id(q) not in ids:
                ids[id(q)] = len(items)
                items.append(q)
            member.setdefault(s, []).append(ids[id(q)])
    vec = embed_all([f"{q['stem']}\n{q['options'][q['answer']]}" for q in items])
    only, books = sys.argv[1:], {}
    for s in only or sorted(member):
        m = member[s]
        books[s] = [{"name": p["name"], "items": [m[i] for i in p["items"]]} for p in book(s, [items[i] for i in m], vec[m])]
        print(f"{s}: {len(m)} -> {sum(len(p['items']) for p in books[s])} items | " + "; ".join(f"{p['name']} ({len(p['items'])})" for p in books[s]), flush=True)
    if not only:
        np.save(ROOT / "data/study_sets.npy", vec.astype(np.float16))
        (ROOT / "data/study_sets.json").write_text(json.dumps({"items": items, "subjects": books}, ensure_ascii=False), encoding="utf-8")
    print(f"DONE {time.time() - t0:.0f}s")
