"""Soạn sẵn đề cương trắc nghiệm cho các môn chưa có câu sẵn đáp án, để người dùng mở là có ngay. Chatbot phải đang chạy.

Mỗi môn vài phút, dừng lúc nào cũng được, chạy lại thì làm tiếp. Thêm số để chỉ làm chừng đó môn: soan_san.py 5
"""
import json
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8")
URL = os.environ.get("CHAT_URL", "http://127.0.0.1:8000")
HEAD = {"X-Code": json.loads((ROOT / "config.json").read_text(encoding="utf-8"))["access_code"]}
info = httpx.get(f"{URL}/api/info", headers=HEAD, timeout=30).json()
left = [s for s in info["subjects"] if info["books"].get(s, 0) < 20 and not (
    (f := ROOT / "data/de_cuong_ai" / f"{s}.json").exists() and len((d := json.loads(f.read_text(encoding="utf-8")))["phan"]) == len(d["dan_y"]))]
left = left[:int(sys.argv[1])] if len(sys.argv) > 1 else left
print(f"Còn {len(left)} môn cần soạn. Đóng cửa sổ này là dừng, lần sau chạy tiếp.", flush=True)
for i, s in enumerate(left, 1):
    t, n, note = time.time(), 0, ""
    try:
        with httpx.stream("POST", f"{URL}/api/chat", headers=HEAD, timeout=1200, json={"question": f"Soạn đề cương trắc nghiệm môn {s}", "make": "book", "subject": s, "n": 0}) as r:
            r.raise_for_status()
            for e in map(json.loads, filter(None, r.iter_lines())):
                n += e["type"] == "quiz"
                note = e["text"] if e["type"] in ("token", "error") else note
    except httpx.HTTPError as e:
        print(f"Dừng ở môn {s}: {e}. Kiểm tra chatbot đã mở chưa rồi chạy lại.")
        sys.exit(1)
    print(f"{i}/{len(left)} {s}: {n} câu, {time.time() - t:.0f} giây {note}", flush=True)
    time.sleep(max(0, 20 - (time.time() - t)))  # mỗi lần soạn tính như 3 câu trong giới hạn 10 câu mỗi phút
print("XONG")
