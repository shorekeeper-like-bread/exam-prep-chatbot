"""Kiểm tra nút "Giảng các câu sai": lấy câu ngẫu nhiên từ Luyện đề, cố ý chọn sai, xem lời giảng có đúng đáp án của tài liệu và không lẫn câu khác.
Chạy: CHAT_URL=http://127.0.0.1:8001 python scripts/test_giang_sai.py "Quản trị học" 5 (hoặc đường dẫn một file trong data/de_cuong_ai)"""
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
if subject.endswith(".json"):  # đề do AI soạn, máy chủ không có sẵn đáp án để đối chiếu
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
    items = httpx.get(f"{U}/api/practice", params={"subject": subject, "n": n}, headers={"X-User": "thu-giang"}, timeout=30).json()["items"]
wrong = {i * 2 + 1: (q, next(k for k in q["options"] if k != q["answer"])) for i, q in enumerate(items)}  # số câu cách quãng như khi làm thật
sheet = "\n\n".join(f"Câu {i}. (Đề ghi đáp án {q['answer']}, mình đã chọn {k})\n{q['stem']}\n" + "\n".join(f"{k}. {v}" for k, v in q["options"].items()) for i, (q, k) in wrong.items())
ask = {"question": f"Giảng giúp mình câu {', '.join(map(str, wrong))}: vì sao mình chọn sai, đáp án nào mới đúng", "subject": subject or None, "sheet": sheet}
t, full = time.time(), ""
with httpx.stream("POST", f"{U}/api/chat", json=ask, headers={"X-User": "thu-giang"}, timeout=180) as r:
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
    print(f"{'đạt' if ok else 'XEM LẠI'}  câu {i}, đáp án {q['answer']}, đã chọn {k}: {q['stem'][:90]}\n    {' '.join(a.split())[:420]}")
print(f"{subject}: {good}/{len(wrong)} đạt, {time.time() - t:.0f} giây")
