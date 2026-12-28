"""Chia data/pages.jsonl thành đoạn rồi tạo chỉ mục: data/chunks.jsonl + data/vectors.npy."""
import hashlib
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from pathlib import Path

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from app.quiz import parse  # noqa: E402
from app.rag import OLLAMA, Index, embed  # noqa: E402
from subjects import subject_of  # noqa: E402

MAX, MIN_Q = 1000, 0.7
PILOT = {"Pháp luật hàng không", "An toàn hàng không", "Tổng quan hàng không dân dụng"}  # các môn có tên đặt tay trong titles.json
# chỗ nên cắt: đầu câu hỏi, đầu mục, đầu điều khoản
HEAD = re.compile(r"^\s*(câu\s*\d+|\d{1,3}\s*[.)/:]|điều\s+\d+|chương\s+\w+|[IVX]+\s*[.)/]|\d+(\.\d+)+)", re.I)


def split_units(pages):
    """Gom các dòng thành khối: một câu trắc nghiệm kèm phương án, hoặc một mục."""
    unit, start = [], None
    for p in pages:
        for ln in p["text"].splitlines():
            if unit and HEAD.match(ln):
                yield start, "\n".join(unit)
                unit = []
            if not unit:
                start = p["page"]
            unit.append(ln)
            if sum(map(len, unit)) > MAX:
                yield start, "\n".join(unit)
                unit = unit[-1:] if len(unit) > 1 and len(unit[-1]) < 200 else []
                start = p["page"]
    if unit:
        yield start, "\n".join(unit)


def chunks_of(pages):
    buf, start, end = "", None, None
    for page, text in split_units(pages):
        if buf and len(buf) + len(text) > MAX:
            yield start, end, buf
            buf = ""
        if not buf:
            start = page
        buf, end = (buf + "\n" + text).strip(), page
    if buf:
        yield start, end, buf


def embed_all(texts):
    """Tính vector, chỉ tính cho đoạn mới hoặc đã đổi; lưu dần để dừng giữa chừng không mất công."""
    keys = [hashlib.md5(t.encode()).hexdigest() for t in texts]
    kf, vf = ROOT / "data/vector_keys.npy", ROOT / "data/vector_cache.npy"
    old_keys, old = (list(np.load(kf)), np.load(vf)) if kf.exists() else ([], np.zeros((0, 1024), np.float32))
    have = {k: i for i, k in enumerate(old_keys)}
    todo = [i for k, i in {k: i for i, k in enumerate(keys) if k not in have}.items()]
    todo.sort(key=lambda i: len(texts[i]))  # gom đoạn dài bằng nhau cho nhanh
    print(f"cần tính {len(todo)} vector", flush=True)
    if len(todo) > 100:
        # nhường VRAM cho bước này; model trả lời tự nạp lại khi có câu hỏi
        model = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))["model"]
        httpx.post(f"{OLLAMA}/api/generate", json={"model": model, "keep_alive": 0}, timeout=30)
    new_k, new_v, t0 = [], [], time.time()

    def save():
        np.save(kf, np.array(old_keys + new_k))
        np.save(vf, np.vstack([old] + new_v))

    # Ollama mặc định xử lý từng đoạn một; đặt EMBED_URL trỏ tới một Ollama phụ có OLLAMA_NUM_PARALLEL=16 thì nhanh hơn
    url = os.environ.get("EMBED_URL")
    parts = [todo[i:i + 64] for i in range(0, len(todo), 64)]
    with ThreadPoolExecutor(3 if url else 1) as ex:
        for n, (part, v) in enumerate(zip(parts, ex.map(lambda p: embed([texts[j] for j in p], gpu=True, url=url), parts)), 1):
            new_v.append(v)
            new_k += [keys[j] for j in part]
            if n % 50 == 0:
                print(f"  {n * 64}/{len(todo)} {time.time() - t0:.0f} giây", flush=True)
            if n % 200 == 0:
                save()
    if todo:
        save()
    row = {k: i for i, k in enumerate(old_keys + new_k)}
    return np.vstack([old] + new_v)[[row[k] for k in keys]]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.time()
    src = {s["file"]: s for s in json.loads((ROOT / "data/sources.json").read_text(encoding="utf-8"))}
    titles = json.loads((ROOT / "data/titles.json").read_text(encoding="utf-8"))
    # file giống hệt nhau nằm ở nhiều môn: chỉ giữ một bản nhưng tìm được từ mọi môn
    subjects = {f: [subject_of(s["path"])] for f, s in src.items()}
    for f, main in json.loads((ROOT / "data/duplicates.json").read_text(encoding="utf-8")).items():
        if subjects[f][0] not in subjects[main]:
            subjects[main].append(subjects[f][0])
    chunks, quiz, pages_n, seen = [], [], 0, set()
    with open(ROOT / "data/pages.jsonl", encoding="utf-8") as fh:
        for file, pages in groupby(map(json.loads, fh), key=lambda r: r["file"]):
            pages = [p for p in pages if len(p["text"]) >= 40 and (p["quality"] is None or p["quality"] >= MIN_Q)]
            if not pages:
                continue
            pages_n += len(pages)
            raw = re.sub(r"__.{6}\.\w+$", "", file.split("/")[-1])
            title = next((v for k, v in titles.items() if raw.startswith(k)), None) if subjects[file][0] in PILOT else None
            base = {"subject": subjects[file][0], "subjects": subjects[file], "title": title or src[file]["title"],
                    "drive_id": src[file]["id"]}
            quiz += [{**q, **base} for q in parse(pages)]
            ocr_pages = {p["page"] for p in pages if p["method"] == "ocr"}
            for a, b, text in chunks_of(pages):
                sign = (base["subject"], re.sub(r"\W+", "", text.lower()))
                if len(text) >= 60 and sign not in seen:
                    seen.add(sign)
                    chunks.append({**base, "page": a, "page_end": b, "ocr": a in ocr_pages, "text": text})
    print(f"{len(chunks)} đoạn từ {pages_n} trang, {len(quiz)} câu trắc nghiệm có đáp án", flush=True)
    if "--khao-sat" in sys.argv:
        sys.exit()
    vec = embed_all([f"{c['subject']} - {c['title']}\n{c['text']}" for c in chunks])
    # ghi tất cả ở cuối để bản đang chạy không gặp dữ liệu dở dang
    np.save(ROOT / "data/vectors.npy", vec)
    Index.build_text(chunks)
    (ROOT / "data/quiz.json").write_text(json.dumps(quiz, ensure_ascii=False), encoding="utf-8")
    with open(ROOT / "data/chunks.jsonl", "w", encoding="utf-8") as f:
        f.writelines(json.dumps(c, ensure_ascii=False) + "\n" for c in chunks)
    print(f"XONG {time.time() - t0:.0f} giây, {len({x for c in chunks for x in c['subjects']})} môn")
