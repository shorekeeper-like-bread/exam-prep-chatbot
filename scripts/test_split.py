"""Check that sheets sent by "Explain wrong answers" split cleanly into individual questions across every item in the practice bank. No AI needed."""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.quiz import Bank
from app.sheet import split

bad, n = [], 0
for subject, items in Bank().practice.items():
    for q in items:
        n += 1
        one = lambda i: f"Câu {i}. (Đề ghi đáp án {q['answer']}, mình đã chọn X)\n{q['stem']}\n" + "\n".join(f"{k}. {v}" for k, v in q["options"].items())
        p = split([one(1) + "\n\nCâu 3. (Đề ghi đáp án A, mình đã chọn B)\nThuế là gì?\nA. x\nB. y"])
        if [x["n"] for x in p] != [1, 3] or " ".join(q["stem"].split())[-25:] not in " ".join(p[0]["text"].split()):
            bad.append((subject, q["stem"][:110].replace("\n", " / "), [x["n"] for x in p]))
print(f"split {n - len(bad)}/{n} correctly")
for b in bad[:25]:
    print("  ", b)
