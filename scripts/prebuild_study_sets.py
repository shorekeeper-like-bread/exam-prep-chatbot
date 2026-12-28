"""Prebuild quiz study sets for subjects without enough keyed questions so they open immediately. Chatbot must be running.

Takes a few minutes per subject; safe to stop anytime and resume on the next run. Pass a number to limit subjects: prebuild_study_sets.py 5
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
    (f := ROOT / "data/ai_sets" / f"{s}.json").exists() and len((d := json.loads(f.read_text(encoding="utf-8")))["sections"]) == len(d["outline"]))]
left = left[:int(sys.argv[1])] if len(sys.argv) > 1 else left
print(f"{len(left)} subjects left to prebuild. Close this window to stop; the next run will resume.", flush=True)
for i, s in enumerate(left, 1):
    t, n, note = time.time(), 0, ""
    try:
        with httpx.stream("POST", f"{URL}/api/chat", headers=HEAD, timeout=1200, json={"question": f"Soạn đề cương trắc nghiệm môn {s}", "make": "book", "subject": s, "n": 0}) as r:
            r.raise_for_status()
            for e in map(json.loads, filter(None, r.iter_lines())):
                n += e["type"] == "quiz"
                note = e["text"] if e["type"] in ("token", "error") else note
    except httpx.HTTPError as e:
        print(f"Stopped at {s}: {e}. Check that the chatbot is running and try again.")
        sys.exit(1)
    print(f"{i}/{len(left)} {s}: {n} items, {time.time() - t:.0f}s {note}", flush=True)
    time.sleep(max(0, 20 - (time.time() - t)))  # each build counts as 3 requests toward the 10/min rate limit
print("DONE")
