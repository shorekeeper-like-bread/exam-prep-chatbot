"""Restore the accents of Vietnamese typed without them: "lam phat la gi" -> "lạm phát là gì" (what is inflation). Left to guess, the 9B model often gets it wrong (it once read this as "punishment").

Counts words and word pairs in the course documents, then picks the most likely accented sequence (Viterbi over word pairs). Rebuild with: python -m app.accent
"""
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from app.rag import strip_accents

FILE = Path(__file__).resolve().parent.parent / "data/accents.json"
WORD = re.compile(r"[^\W\d_]+")
VIET = 0.75  # share of words that must be Vietnamese syllables before accents are added, so that English is left alone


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
    # keep only syllables that also occur with an accent, which makes them Vietnamese
    forms = {k: v for k, v in forms.items() if any(w != k for w in v)}
    return {"words": {w: one[w] for v in forms.values() for w in v}, "forms": forms, "pairs": {f"{a} {b}": n for (a, b), n in two.items() if n >= 4 and a in keep and b in keep}}


class Accent:
    def __init__(self, file=FILE):
        d = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {"words": {}, "forms": {}, "pairs": {}}
        self.one, self.forms, self.two = d["words"], d["forms"], d["pairs"]

    def restore(self, text):
        """The text with accents, or None when it already has them, is English, or may not be Vietnamese."""
        if not text.isascii() or not self.forms:
            return None
        spans = [m for m in WORD.finditer(text)]
        low = [m[0].lower() for m in spans]
        viet = [w in self.forms and not (m[0].isupper() and len(w) > 1) for w, m in zip(low, spans)]  # all capitals means an abbreviation
        if len(low) < 2 or sum(viet) < VIET * len(low) or sum(viet) < 2:
            return None
        best = {"": (0.0, [])}  # last word -> (score, sequence)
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
    print(len(d["forms"]), "syllables,", len(d["pairs"]), "word pairs")
