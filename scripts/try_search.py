"""Xem nhanh tìm kiếm trả về gì: python scripts/try_search.py "câu hỏi" ..."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.stdout.reconfigure(encoding="utf-8")
from app.rag import Index
ix = Index()
for q in sys.argv[1:]:
    t = time.time(); d, best = ix.search(q)
    print(f"\n### {q}  best={best:.3f} {time.time()-t:.2f}s")
    for c in d: print(f"  {c['score']:.2f} {c['title'][:40]} tr{c['page']} | {' '.join(c['text'].split())[:170]}")
