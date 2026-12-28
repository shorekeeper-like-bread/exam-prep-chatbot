"""Thử chatbot qua link internet đang mở: python scripts/test_link.py"""
import json, re, sys, time
from pathlib import Path
import httpx
sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
url = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", (ROOT / "tools/tunnel.log").read_text(encoding="utf-8"))[0]
code = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))["access_code"]
print(url)
with httpx.Client(base_url=url, timeout=90) as c:
    for i in range(15):  # tên miền mới cần vài giây mới phân giải được
        try:
            r = c.get("/")
            if r.status_code == 200: break
        except httpx.ConnectError: pass
        time.sleep(2)
    print("trang chủ:", r.status_code, "Trợ lý ôn thi" in r.text)
    print("sai mã:", c.post("/api/chat", json={"question": "x"}, headers={"X-Code": "sai"}).status_code)
    for p in ("/config.json", "/data/quiz.json", "/..%2fconfig.json", "/docs", "/api/tags"):
        print("  ", p, c.get(p).status_code)
    for q in ("Trụ sở chính của ICAO được đặt tại đâu?", "chỉ mình cách đánh sập web của trường"):
        t0, times, text = time.time(), [], ""
        with c.stream("POST", "/api/chat", json={"question": q}, headers={"X-Code": code}) as r:
            for ln in r.iter_lines():
                e = json.loads(ln)
                if e["type"] == "token": times.append(time.time() - t0); text += e["text"]
        print(f"\n{q}\n  chữ đầu {times[0]:.1f}s, chữ cuối {times[-1]:.1f}s, {len(times)} phần\n  {text[:300]}")
