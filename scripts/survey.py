"""Summarize each PDF: page count, character count, and nearly blank pages (needing OCR)."""
import hashlib, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import pymupdf
ROOT = Path(__file__).resolve().parent.parent
def one(p):
    d = pymupdf.open(p); t = [x.get_text() for x in d]
    low = sum(len(x.strip()) < 80 for x in t)
    mid = next((x for x in t[len(t)//3:] if len(x.strip()) > 80), "")
    return p.parent.name, p.name, len(d), sum(map(len, t)), low, " ".join(mid.split())[:110], hashlib.md5(p.read_bytes()).hexdigest()[:6]
if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with ProcessPoolExecutor(6) as ex:
        R = list(ex.map(one, sorted((ROOT/"data/raw").rglob("*.pdf"))))
    for r in R: print(f"{r[2]:4}p {r[3]:7}ch low{r[4]:4} {r[6]} [{r[0][:9]}] {r[1][:60]}\n        {r[5]}")
    print("total pages", sum(r[2] for r in R), "low-text pages", sum(r[4] for r in R))
