"""Đo trên câu trắc nghiệm có đáp án trong tài liệu.

python scripts/test_quiz.py          -> chỉ đo tìm kiếm: đề bài có nằm trong 6 đoạn tìm được không
python scripts/test_quiz.py 8 [seed] -> hỏi chatbot 8 câu ngẫu nhiên, so đáp án với tài liệu
"""
import json
import random
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
sys.stdout.reconfigure(encoding="utf-8")


def load():
    qs = json.loads((ROOT / "data/quiz.json").read_text(encoding="utf-8"))
    return [(q["stem"], q["options"], q["answer"], q["subject"]) for q in qs]


if __name__ == "__main__":
    qs, t0 = load(), time.time()
    print("số câu đọc được:", len(qs))
    if len(sys.argv) == 1:
        from app.rag import Index
        ix, hit, hit_s, done = Index(), 0, 0, 0
        flat = lambda s: re.sub(r"\W+", "", s.lower())  # noqa: E731
        for stem, _, _, subject in random.Random(1).sample(qs, min(150, len(qs))):
            if time.time() - t0 > 50:
                break
            ok, ok_s = (any(flat(stem)[:60] in flat(d["text"]) for d in ix.search(stem, s)[0]) for s in (None, subject))
            hit, hit_s, done = hit + ok, hit_s + ok_s, done + 1
            if not ok:
                print("  trượt:", stem[:110])
        from app.quiz import Bank
        bank, right, clash = Bank(), 0, []
        sample = random.Random(2).sample(qs, min(400, len(qs)))
        for stem, opts, ans, _ in sample:
            f = bank.find(stem + "\n" + "\n".join(f"{k}. {v}" for k, v in opts.items()))
            right += any(x["letter"] == ans for x in f)
            if len(f) > 1:
                clash.append(stem)
        print(f"ngân hàng câu hỏi: khớp {right}/{len(sample)}, tài liệu tự mâu thuẫn {len(clash)}:", *clash[:12], sep="\n   ")
        print(f"tìm đúng đoạn: {hit}/{done} khi không chọn môn, {hit_s}/{done} khi chọn đúng môn, {time.time() - t0:.0f} giây")
    else:
        from test_chat import ask
        n, seed = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 1
        ok = 0
        for stem, opts, ans, _ in random.Random(seed).sample(qs, n):
            q = stem + "\n" + "\n".join(f"{k}. {v}" for k, v in opts.items())
            text, *_ = ask(q)
            m = re.search(r"(?i)(?:đáp án|phương án|chọn|câu)[^.\n]{0,40}?\*{0,2}\b([A-D])\b", text) or re.search(r"\*\*([A-D])\b", text)
            good = bool(m) and m[1].upper() == ans
            ok += good
            print("ĐÚNG" if good else "SAI ", ans, m and m[1], "|", stem[:80])
            if not good:
                print("    ", " ".join(text.split())[:500])
        print(f"{ok}/{n} đúng, {time.time() - t0:.0f} giây")
