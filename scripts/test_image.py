"""Thử gửi ảnh qua API: python scripts/test_image.py [tên ảnh...]; ảnh tạo bằng make_test_images.py. CHAT_URL để đổi cổng."""
import base64
import json
import re
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from test_chat import CODE, ROOT, URL  # noqa: E402

DIR = ROOT / "data/test_anh"


def send(images, q="", **kw):
    t0, out = time.time(), {"text": "", "read": "", "first": 0}
    h = {"X-Code": CODE} | ({} if "trycloudflare" in URL else {"CF-Connecting-IP": f"test-{time.time_ns()}"})
    data = {"question": q, "images": [base64.b64encode(Path(p).read_bytes()).decode() for p in images], **kw}
    with httpx.stream("POST", URL + "/api/chat", headers=h, timeout=300, json=data) as r:
        if r.status_code != 200:
            return {**out, "error": (r.status_code, r.read().decode())}
        for ln in r.iter_lines():
            e = json.loads(ln)
            if e["type"] == "token":
                out["first"] = out["first"] or time.time() - t0
                out["text"] += e["text"]
            elif e["type"] in ("read", "error"):
                out[e["type"]] = e["text"]
            elif e["type"] == "done":
                out.update(kind=e["kind"], sources=e.get("sources") or [])
    return {**out, "time": time.time() - t0}


if __name__ == "__main__":
    truth, right, total = json.loads((DIR / "dap_an.json").read_text(encoding="utf-8")), 0, 0
    for name in sys.argv[1:] or truth:
        o = send([DIR / f"{name}.jpg"])
        blocks = re.split(r"(?m)^### .*$", o["text"])[1:] or [o["text"]]
        for i, q in enumerate(truth[name]):
            t = blocks[i] if i < len(blocks) else ""
            m = re.search(r"\b([A-D])\s*[.:)]|đáp án\W*(?:đúng )?(?:là )?\W*([A-D])\b", t, re.I)
            got = m and (m[1] or m[2]).upper()
            ok = got == q["answer"]
            right, total = right + ok, total + 1
            if not ok:
                print(f"  SAI {name} câu {i + 1}: đúng {q['answer']}, trả lời {got}: {t.strip()[:300]!r}")
        print(f"{name}: {len(truth[name])} câu, chữ đầu {o['first']:.1f}s, xong {o.get('time', 0):.1f}s, nguồn {len(o.get('sources', []))} {o.get('error', '')}")
    print(f"Đúng {right}/{total}")
