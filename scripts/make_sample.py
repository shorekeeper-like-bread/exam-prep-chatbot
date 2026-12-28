"""Build a small document set from sample/ to try the app before you have your own documents: python scripts/make_sample.py

Needs Ollama with bge-m3. With --no-ai the vectors are made up, which is enough only for the tests that need no AI. Never overwrites an existing document set.
"""
import json
import runpy
import sys
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
import app.rag as rag  # noqa: E402

DATA = ROOT / "data"


def fake(texts, **_):
    v = np.stack([np.random.default_rng(zlib.crc32(t.encode())).normal(size=1024) for t in texts]).astype(np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


if (DATA / "sources.json").exists() or (DATA / "chunks.jsonl").exists():
    sys.exit("data/ already has documents, so nothing was overwritten. To use the sample, copy the project to another folder.")
DATA.mkdir(exist_ok=True)
sources, pages = [], []
for f in sorted((ROOT / "sample").glob("*.txt")):
    name = f"sample/{f.name}"
    sources.append({"file": name, "id": f"sample-{len(sources) + 1}", "path": f"{f.stem}/{f.name}", "title": f"{f.stem} (tài liệu mẫu)"})
    for n, text in enumerate(f.read_text(encoding="utf-8").split("\n---\n"), 1):
        pages.append({"file": name, "page": n, "method": "text", "quality": None, "text": text.strip()})
for name, value in (("sources", sources), ("titles", {}), ("duplicates", {})):
    (DATA / f"{name}.json").write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
(DATA / "pages.jsonl").write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in pages), encoding="utf-8")
if "--no-ai" in sys.argv:
    rag.embed = fake
runpy.run_path(str(ROOT / "scripts/build_index.py"), run_name="__main__")
