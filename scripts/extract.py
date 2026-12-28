"""Extract text per page from files in data/sources.json -> data/pages.jsonl.

--dry-run: only count pages and pages needing OCR.

Pages with no text or garbled fonts are OCR'd with Tesseract bundled in PyMuPDF.
OCR results are cached in data/ocr_cache so re-runs are fast.
"""
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

os.environ["OMP_THREAD_LIMIT"] = "1"
import pymupdf  # noqa: E402

pymupdf.TOOLS.mupdf_display_errors(False)

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data/ocr_cache"
TEXT = ROOT / "data/text_cache"
MAX_PAGES = 1500  # block abnormal files; the longest book currently has 1,131 pages
STOP_TONES = {"\u0301", "\u0323"}  # acute and underdot tones
SYL = re.compile(
    r"^(ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdđghklmnpqrstvx])?"
    r"([aăâeêioôơuưy]{1,3})(ng|nh|ch|[cmnpt])?$"
)


def is_syllable(w):
    """Valid Vietnamese syllable structure, including the rule that endings c/ch/p/t must take an acute or underdot tone."""
    d = unicodedata.normalize("NFD", w.lower())
    tones = [c for c in d if c in "\u0300\u0301\u0303\u0309\u0323"]
    if len(tones) > 1:
        return False
    m = SYL.match(unicodedata.normalize("NFC", "".join(c for c in d if c not in "\u0300\u0301\u0303\u0309\u0323")))
    if not m:
        return False
    has_mark = any(ord(c) > 127 for c in w)
    return not (has_mark and m[3] in ("c", "ch", "p", "t") and not set(tones) & STOP_TONES)


def unglue(text):
    """OCR often drops spaces after accented vowels: 'sốliệu' -> 'số liệu'."""
    def fix(m):
        w = m[0]
        if is_syllable(w):
            return w
        for i in range(1, len(w)):
            if "\u1ea0" <= w[i - 1] <= "\u1ef9" and is_syllable(w[:i]):
                rest = fix(re.match(r".*", w[i:]))
                if all(is_syllable(p) for p in rest.split()):
                    return w[:i] + " " + rest
        return w
    return re.sub(r"([\u1ea0-\u1ef9])(?=[\dA-Z])", r"\1 ", re.sub(r"[^\W\d_]{3,}", fix, text))


def quality(text):
    """Fraction of valid accented words; garbled-font text scores low."""
    marked = [w for w in re.findall(r"[^\W\d_]+", text) if any(ord(c) > 127 for c in w)]
    if len(marked) < 8:
        return None
    return sum(is_syllable(w) for w in marked) / len(marked)


def broken(text):
    """Split characters ('qu c t ch') or stripped tone marks ('CAC CHÂT KICH THICH') even though text is copyable."""
    ws = re.findall(r"[^\W\d_]+", text)
    if len(ws) < 25:
        return False
    marked = [w for w in ws if any(ord(c) > 127 for c in w)]
    if len(marked) < 0.12 * len(ws):
        return False  # English page
    single = sum(len(w) == 1 and w.lower() not in "abcdoyàáảạýỷ" for w in ws) / len(ws)
    toned = sum(any(c in unicodedata.normalize("NFD", w) for c in "\u0300\u0301\u0303\u0309\u0323") for w in ws) / len(ws)
    return single > 0.05 or toned < 0.22


LABEL = re.compile(r"^(\[ĐÁP ÁN\] )?([A-Da-d]|\d{1,3})\s*[.)]$")
JUNK = re.compile(r"downloaded by|lomoarcpsd|studocu|scan to open|clear my choice|[\w.]+@gmail\.com|^\s*\W?\s*(multiple choice|30 sec|\+? ?1 ?pt)\b", re.I)


def clean(text):
    text = unicodedata.normalize("NFC", text).replace("\u00a0", " ").replace("\u200b", "")
    out = []
    for ln in text.splitlines():
        ln = re.sub(r"[ \t]+", " ", re.sub(r"[.\-_…]{5,}", " … ", ln)).strip()
        if re.search(r"\w", ln) and not JUNK.search(ln):
            # join standalone option/question labels ("A." or "120.") with the following line
            if out and LABEL.match(out[-1]) and not LABEL.match(ln):
                out[-1] += " " + ln
            else:
                out.append(ln)
    return "\n".join(out)


def drop_noise(text):
    """Drop garbage lines from OCR misreading figures or table borders."""
    keep = []
    for ln in text.splitlines():
        ws = re.findall(r"[^\W_]+", ln)
        good = sum(w.isdigit() or is_syllable(w) or (w.isascii() and len(w) > 3) or w.isupper() for w in ws)
        if ws and good / len(ws) >= 0.6 and not (len(ws) == 1 and len(ws[0]) < 3):
            keep.append(ln)
    return "\n".join(keep)


OPTION = re.compile(r"^\s*([A-Da-d])\s*[.)]")


def line_style(line, rects, skip):
    """Formatting style of an option's text, skipping the leading `skip` label chars like 'A.'."""
    r = pymupdf.Rect(line["bbox"])
    if any(r.intersects(q) and abs(r & q) > 0.4 * abs(r) for q in rects):
        return "highlight"
    c = Counter()
    for s in line["spans"]:
        n = len(s["text"][skip:].strip())
        skip = max(0, skip - len(s["text"]))
        c["red" if s["color"] == 0xFF0000 else "bold" if s["flags"] & 16 or "Bold" in s["font"] else "plain"] += n
    return c.most_common(1)[0][0]


def styled_lines(page):
    """[(line text, option letter or None, style)]; standalone labels inherit the next line's style."""
    rects = [g["rect"] for g in page.get_drawings()
             if g.get("fill") and g["fill"] not in ((1, 1, 1), (0, 0, 0)) and 6 < g["rect"].height < 40]
    lines = [ln for b in page.get_text("dict")["blocks"] for ln in b.get("lines", [])]
    texts = ["".join(s["text"] for s in ln["spans"]) for ln in lines]
    out = []
    for i, t in enumerate(texts):
        m = OPTION.match(t)
        if not m:
            out.append((t, None, None))
        elif t[m.end():].strip():
            out.append((t, m[1].lower(), line_style(lines[i], rects, m.end())))
        else:
            nxt = next((j for j in range(i + 1, len(lines)) if texts[j].strip()), None)
            out.append((t, m[1].lower(), line_style(lines[nxt], rects, 0) if nxt is not None else "plain"))
    return out


def find_answers(doc):
    """Find marked answer options: {(page, line)}.

    Only trust a style when at least 80% of questions have exactly one option with that style.
    """
    groups = []
    for pno, page in enumerate(doc):
        for i, (_, letter, st) in enumerate(styled_lines(page)):
            if letter == "a":
                groups.append([])
            if letter and groups:
                groups[-1].append((pno, i, st))
    groups = [g for g in groups if 3 <= len(g) <= 4]
    for style in ("highlight", "red", "bold"):
        one = [[(p, i) for p, i, st in g if st == style] for g in groups]
        good = [m[0] for m in one if len(m) == 1]
        if len(good) >= 4 and len(good) >= 0.8 * len(groups):
            return style, set(good), len(groups)
    return None, set(), len(groups)


def marked_text(page, answers):
    return "\n".join(("[ĐÁP ÁN] " if (page.number, i) in answers else "") + t
                     for i, (t, _, _) in enumerate(styled_lines(page)))


def open_doc(path):
    d = pymupdf.open(path)
    return pymupdf.open("pdf", d.convert_to_pdf()) if path.suffix in (".png", ".jpg") else d


def has_ink(page):
    """Page with little text but visible content. Render a thumbnail because some scans embed images that get_images omits."""
    px = page.get_pixmap(dpi=36, colorspace=pymupdf.csGRAY)
    low = sum(b < 160 for b in px.samples)
    return low > 0.004 * len(px.samples)


def read_file(path):
    """Step 1: extract embedded text for a file and flag pages needing OCR. Cached by file hash."""
    h = hashlib.md5(path.read_bytes()).hexdigest()[:12]
    f = TEXT / f"{h}.json"
    if f.exists():
        return path, json.loads(f.read_text(encoding="utf-8"))
    try:
        d = open_doc(path)
        if d.needs_pass:
            return path, {"hash": h, "error": "password protected", "pages": []}
        if len(d) > MAX_PAGES:
            return path, {"hash": h, "error": f"book too long ({len(d)} pages)", "pages": []}
        raw = [p.get_text() for p in d]
        style, answers, n = None, set(), 0
        if sum(bool(OPTION.match(ln)) for t in raw for ln in t.splitlines()) >= 12:
            style, answers, n = find_answers(d)
        pages = []
        for i, t in enumerate(raw):
            text = unglue(clean(marked_text(d[i], answers) if answers else t))
            q, bad = quality(text), broken(text)
            need = (len(text) < 80 or bad or (q is not None and q < 0.85)) and (len(text) >= 80 or has_ink(d[i]))
            pages.append({"page": i + 1, "text": text, "quality": q, "bad": bad, "ocr": need})
        out = {"hash": h, "style": style, "questions": n, "answers": len(answers), "pages": pages}
    except Exception as e:
        return path, {"hash": h, "error": str(e)[:100], "pages": []}
    f.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return path, out


def ocr_page(job):
    """Step 2: OCR one page and cache raw text in data/ocr_cache."""
    path, h, n = job
    try:
        page = open_doc(path)[n - 1]
        # lower DPI on oversized pages (posters, large photos) to limit memory use
        dpi = min(200, int(200 * 1700 / max(1700, max(page.rect.width, page.rect.height) * 200 / 72 / 1.4)))
        tp = page.get_textpage_ocr(language="vie+eng", dpi=max(72, dpi), full=True, tessdata=str(ROOT / "data/tessdata_fast"))
        t = page.get_text(textpage=tp)
    except Exception:
        t = ""
    (CACHE / f"{h}_{n - 1}.txt").write_text(t, encoding="utf-8")


def low_priority():
    """Yield CPU to the running chatbot serving users."""
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)


def run_all(fn, jobs, label, workers, on_crash):
    """Run in parallel; if a worker crashes on a corrupt file, retry remaining jobs individually."""
    out, t0, left = {}, time.time(), list(jobs)
    with ProcessPoolExecutor(workers, initializer=low_priority) as ex:
        fs = {ex.submit(fn, j): j for j in jobs}
        try:
            for i, f in enumerate(as_completed(fs), 1):
                out[fs[f]] = f.result()
                if i % 500 == 0:
                    print(f"{label} {i}/{len(jobs)} {time.time() - t0:.0f}s", flush=True)
        except BrokenProcessPool:
            print(label, "worker crashed, retrying remaining jobs", flush=True)
    for j in left:
        if j not in out:
            try:
                with ProcessPoolExecutor(1, initializer=low_priority) as ex:
                    out[j] = ex.submit(fn, j).result(timeout=120)
            except Exception as e:
                out[j] = on_crash(j, e)
    print(f"{label} done {len(out)} jobs, {time.time() - t0:.0f}s", flush=True)
    return out


def finish(path, info):
    """Step 3: merge OCR results and strip repeated headers/footers."""
    rows = []
    for p in info["pages"]:
        text, method, q = p["text"], "text", p["quality"]
        f = CACHE / f"{info['hash']}_{p['page'] - 1}.txt"
        if p["ocr"] and f.exists():
            t2 = drop_noise(unglue(clean(f.read_text(encoding="utf-8"))))
            q2 = quality(t2)
            if len(t2) > len(text) * 0.5 and (q is None or p["bad"] or (q2 or 0) > q):
                text, method, q = t2, "ocr", q2
        rows.append({"file": path.relative_to(ROOT).as_posix(), "page": p["page"], "method": method,
                     "quality": q and round(q, 2), "text": text})
    norm = lambda ln: re.sub(r"\d+", "#", ln.lower())  # noqa: E731
    c = Counter(k for r in rows for k in {norm(ln) for ln in r["text"].splitlines()})
    rep = {k for k, v in c.items() if len(rows) >= 6 and v > 0.4 * len(rows)
           and len(k.split()) >= 3 and "đáp án" not in k and not OPTION.match(k)}
    for r in rows:
        r["text"] = "\n".join(ln for ln in r["text"].splitlines() if norm(ln) not in rep)
    return rows


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    CACHE.mkdir(parents=True, exist_ok=True)
    TEXT.mkdir(parents=True, exist_ok=True)
    paths = [ROOT / s["file"] for s in json.loads((ROOT / "data/sources.json").read_text(encoding="utf-8"))]
    paths = [p for p in paths if p.suffix in (".pdf", ".png", ".jpg", ".docx", ".pptx") and p.exists()]
    workers = max(2, (os.cpu_count() or 4) // 2)
    info = run_all(read_file, paths, "extract", workers, lambda j, e: (j, {"hash": "", "error": f"corrupt {type(e).__name__}", "pages": []}))
    seen, dup, docs = {}, {}, []
    for p in paths:
        d = info[p][1]
        if d["hash"] and d["hash"] in seen:
            dup[p.relative_to(ROOT).as_posix()] = seen[d["hash"]]
            continue
        seen[d["hash"]] = p.relative_to(ROOT).as_posix()
        docs.append((p, d))
    jobs = [(p, d["hash"], x["page"]) for p, d in docs for x in d["pages"]
            if x["ocr"] and not (CACHE / f"{d['hash']}_{x['page'] - 1}.txt").exists()]
    print(f"files {len(docs)} (dups {len(dup)}), pages {sum(len(d['pages']) for _, d in docs)}, need OCR {len(jobs)}")
    print("skipped:", Counter(re.sub(r"\d+", "#", d["error"]) for _, d in docs if d.get("error")))
    if "--dry-run" in sys.argv:
        sys.exit()
    run_all(ocr_page, jobs, "OCR", workers, lambda j, e: None)
    n = Counter()
    with open(ROOT / "data/pages.jsonl", "w", encoding="utf-8") as f:
        for p, d in docs:
            for r in finish(p, d):
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                n["pages"] += 1
                n[r["method"]] += 1
                n["empty"] += len(r["text"]) < 40
                n["low quality"] += r["quality"] is not None and r["quality"] < 0.8
    (ROOT / "data/duplicates.json").write_text(json.dumps(dup, ensure_ascii=False, indent=1), encoding="utf-8")
    skipped = [{"file": p.relative_to(ROOT).as_posix(), "error": d["error"]} for p, d in docs if d.get("error")]
    (ROOT / "data/skipped.json").write_text(json.dumps(skipped, ensure_ascii=False, indent=1), encoding="utf-8")
    print(dict(n), "| files with answer marks:", sum(bool(d.get("style")) for _, d in docs))
