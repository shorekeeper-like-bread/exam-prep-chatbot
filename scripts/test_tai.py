"""Đo tải: N người hỏi cùng lúc (mặc định 8), mỗi người một câu khác nhau. Dùng: test_tai.py [N]. Đổi máy chủ bằng CHAT_URL."""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

sys.stdout.reconfigure(encoding="utf-8")
CODE = json.loads((Path(__file__).resolve().parent.parent / "config.json").read_text(encoding="utf-8"))["access_code"]
URL = os.environ.get("CHAT_URL", "http://127.0.0.1:8000")
Q = ["AOC là gì?", "Độ co giãn của cầu theo giá là gì?", "Khóa chính trong cơ sở dữ liệu quan hệ là gì?", "Marketing mix 4P gồm những gì?",
     "Vi phạm pháp luật gồm những dấu hiệu nào?", "Tường lửa hoạt động ra sao?", "Vì sao cánh máy bay tạo ra lực nâng?", "Lạm phát là gì?",
     "Thuế giá trị gia tăng là gì?", "SMS gồm những thành phần nào?", "Mô hình OSI có mấy tầng?", "Chức năng của gia đình là gì?",
     "Hối phiếu là gì?", "Khấu hao tài sản cố định là gì?", "Vốn chủ sở hữu gồm những gì?", "Tháp nhu cầu Maslow nói gì?"]


def one(i):
    t0, first, n, seen, err, gap, last = time.time(), None, 0, [], None, 0, time.time()
    try:
        with httpx.stream("POST", URL + "/api/chat", timeout=400, headers={"X-Code": CODE, "X-User": f"thu-tai-{t0}-{i}"}, json={"question": Q[i % len(Q)]}) as r:
            if r.status_code != 200:
                return i, None, time.time() - t0, 0, 0, f"{r.status_code} {json.loads(r.read())['detail'][:60]}"
            for ln in r.iter_lines():
                gap, last = max(gap, time.time() - last), time.time()
                e = json.loads(ln)
                if e["type"] == "token":
                    first = first or time.time() - t0
                    n += len(e["text"])
                elif e["type"] == "error":
                    err = e["text"]
                elif e["type"] == "status" and "trước" in e["text"]:
                    seen.append(int(e["text"].split()[2]))
    except httpx.HTTPError as e:
        err = repr(e)
    return i, first, time.time() - t0, n, gap, err or f"vị trí chờ {seen}"


N = int(sys.argv[1]) if len(sys.argv) > 1 else 8
t0 = time.time()
with ThreadPoolExecutor(N) as ex:
    rows = list(ex.map(one, range(N)))
total = time.time() - t0
for i, first, end, n, gap, note in rows:
    print(f"{i + 1:2} chữ đầu {first or 0:5.1f}s  xong {end:5.1f}s  {n:5} ký tự  im lâu nhất {gap:4.1f}s  {note}")
ok = sum(1 for r in rows if r[3])
print(f"{ok}/{N} người có câu trả lời, hết {total:.0f}s, khoảng {ok / total * 60:.1f} câu mỗi phút")
