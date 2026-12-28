"""Thêm dấu cho câu gõ không dấu: "lam phat la gi" -> "lạm phát là gì". Model 9B tự đoán hay nhầm (từng hiểu thành "hình phạt").

Đếm từ và cặp từ trong chính kho đề cương rồi chọn chuỗi có dấu hay gặp nhất (Viterbi trên cặp từ). Dựng lại: python -m app.accent
"""
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from app.rag import strip_accents

FILE = Path(__file__).resolve().parent.parent / "data/dau.json"
WORD = re.compile(r"[^\W\d_]+")
VIET = 0.75  # tỉ lệ từ phải là âm tiết tiếng Việt thì mới thêm dấu, để không đụng vào câu tiếng Anh


def build(texts):
    one, two = Counter(), Counter()
    for t in texts:
        for line in re.split(r"[\n.;:!?()]", unicodedata.normalize("NFC", t).lower()):
            words = WORD.findall(line)
            one.update(words)
            two.update(zip(words, words[1:]))
    forms = defaultdict(list)
    for w, n in one.most_common():
        if n >= 20 and len(w) <= 7 and len(forms[strip_accents(w)]) < 12:
            forms[strip_accents(w)].append(w)
    keep = {w for v in forms.values() for w in v}
    # chỉ giữ âm tiết từng xuất hiện có dấu, hoặc hay gặp tới mức chắc chắn là tiếng Việt
    forms = {k: v for k, v in forms.items() if any(w != k for w in v)}
    return {"tu": {w: one[w] for v in forms.values() for w in v}, "dang": forms, "cap": {f"{a} {b}": n for (a, b), n in two.items() if n >= 4 and a in keep and b in keep}}


class Accent:
    def __init__(self, file=FILE):
        d = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {"tu": {}, "dang": {}, "cap": {}}
        self.one, self.forms, self.two = d["tu"], d["dang"], d["cap"]

    def restore(self, text):
        """Câu đã thêm dấu, hoặc None nếu câu có dấu sẵn, là tiếng Anh, hay có phần không chắc là tiếng Việt."""
        if not text.isascii() or not self.forms:
            return None
        spans = [m for m in WORD.finditer(text)]
        low = [m[0].lower() for m in spans]
        viet = [w in self.forms and not (m[0].isupper() and len(w) > 1) for w, m in zip(low, spans)]  # chữ viết hoa hết là viết tắt
        if len(low) < 2 or sum(viet) < VIET * len(low) or sum(viet) < 2:
            return None
        best = {"": (0.0, [])}  # từ cuối -> (điểm, chuỗi)
        for w, v in zip(low, viet):
            nxt = {}
            for f in self.forms[w] if v else [w]:
                own = math.log(self.one.get(f, 1) + 1)
                nxt[f] = max(((s + (2.2 * math.log(1 + self.two.get(f"{p} {f}", 0)) if p else 0) + 0.35 * own, seq + [f]) for p, (s, seq) in best.items()), key=lambda x: x[0])
            best = nxt
        words = max(best.values(), key=lambda x: x[0])[1]
        out, at = "", 0
        for m, w in zip(spans, words):
            out += text[at:m.start()] + (m[0] if w == m[0].lower() else w[:1].upper() + w[1:] if m[0][0].isupper() else w)
            at = m.end()
        return out + text[at:]


if __name__ == "__main__":
    with open(FILE.parent / "chunks.jsonl", encoding="utf-8") as f:
        d = build(json.loads(x)["text"] for x in f)
    FILE.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    print(len(d["dang"]), "âm tiết,", len(d["cap"]), "cặp từ")
