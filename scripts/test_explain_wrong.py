"""Test the "Explain wrong answers" button: pick random Practice questions, deliberately choose wrong options, and check that explanations match the document key without mixing up questions.
Run: CHAT_URL=http://127.0.0.1:8001 python scripts/test_explain_wrong.py "Quản trị học" 5 (or a file path in data/ai_sets)"""
import json
import os
import random
import re
import sys
import time
from pathlib import Path

import httpx

sys.stdout.reconfigure(encoding="utf-8")
U = os.environ.get("CHAT_URL", "http://127.0.0.1:8000")
subject, n = sys.argv[1], int(sys.argv[2])
if subject.endswith(".json"):  # AI-generated quiz; the server has no stored answer key to check against
    found = []

    def walk(x):
        if isinstance(x, dict) and "stem" in x:
            found.append(x)
        elif isinstance(x, (dict, list)):
            for v in x.values() if isinstance(x, dict) else x:
                walk(v)
        elif isinstance(x, str) and '"stem"' in x:
            walk(json.loads(x))
    walk(json.loads(Path(subject).read_text(encoding="utf-8")))
    items, subject = random.sample(found, n), ""
else:
    items = httpx.get(f"{U}/api/practice", params={"subject": subject, "n": n}, headers={"X-User": "test-explain"}, timeout=30).json()["items"]
wrong = {i * 2 + 1: (q, next(k for k in q["options"] if k != q["answer"])) for i, q in enumerate(items)}  # non-consecutive question numbers, as in a real attempt
sheet = "\n\n".join(f"Câu {i}. (Đề ghi đáp án {q['answer']}, mình đã chọn {k})\n{q['stem']}\n" + "\n".join(f"{k}. {v}" for k, v in q["options"].items()) for i, (q, k) in wrong.items())
ask = {"question": f"Giảng giúp mình câu {', '.join(map(str, wrong))}: vì sao mình chọn sai, đáp án nào mới đúng", "subject": subject or None, "sheet": sheet}
t, full = time.time(), ""
with httpx.stream("POST", f"{U}/api/chat", json=ask, headers={"X-User": "test-explain"}, timeout=180) as r:
    for ln in r.iter_lines():
        d = json.loads(ln)
        full += d["text"] if d["type"] in ("token", "error") else ""
parts = dict(re.findall(r"### Câu (\d+)\s+(.*?)(?=\n### Câu |\Z)", full, re.S)) if n > 1 else {"1": full}
good = 0
for i, (q, k) in wrong.items():
    a = parts.get(str(i), "")
    said = re.search(r"\b([A-Fa-f])\b[.):*]", a)
    ok = bool(said) and said[1].upper() == q["answer"].upper() and len(re.findall(r"(?i)câu \d+", a)) < 2
    good += ok
    print(f"{'pass' if ok else 'CHECK'}  Q{i}, key {q['answer']}, picked {k}: {q['stem'][:90]}\n    {' '.join(a.split())[:420]}")
print(f"{subject}: {good}/{len(wrong)} passed, {time.time() - t:.0f}s")
