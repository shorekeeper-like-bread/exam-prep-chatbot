"""Ngân hàng câu trắc nghiệm có đáp án lấy từ tài liệu, để không phải nhờ model đoán đáp án."""
import json
import random
import re
from bisect import bisect_right
from difflib import SequenceMatcher
from pathlib import Path

from app.rag import strip_accents

ROOT = Path(__file__).resolve().parent.parent
MARK = "[ĐÁP ÁN] "
OPT = re.compile(r"\n\s*(?=(?:\[ĐÁP ÁN\] )?[A-Da-d]\s*[.)])")
KEY = re.compile(r"\n\s*(?:=>|→|-|\*)?\s*(?:đáp án|đ/án|đa|answer|ans)(?: đúng)?(?: là)?\s*[:：]\s*([A-D])\b(?!\w).*", re.I | re.S)


def flat(s):
    return re.sub(r"[\W_]+", "", strip_accents(s).lower())


SIGNS = {"<": "nhohon", ">": "lonhon", "=": "bang", "≤": "nhobang", "≥": "lonbang", "+": "cong"}


def flat_option(s):
    """Như flat nhưng giữ dấu so sánh và dấu âm, vì có câu các phương án chỉ khác nhau ở đó."""
    s = re.sub(r"(?<!\w)[-−–]\s?(?=\d)", " am", s)
    return flat("".join(SIGNS.get(c, c) for c in s))


def likeness(a, b):
    """Độ giống của hai phương án, 0 nếu khác con số hay đúng/sai; chấp nhận lệch vài ký tự do lỗi gõ hoặc OCR."""
    if a == b:
        return 1
    hard = r"am(?=\d)|\d+|sai|dung|khong|" + "|".join(SIGNS.values())
    if min(len(a), len(b)) <= 12 or re.findall(hard, a) != re.findall(hard, b):
        return 0
    r = SequenceMatcher(None, a, b).ratio()
    return r if r > 0.93 else 0


def options(text):
    """Tách 'A. ... B. ...' thành {chữ cái: nội dung}; phương án có thể nằm chung một dòng."""
    parts = re.split(r"(?m)^\s*([A-Da-d])\s*[.)]\s*", text)
    if len(parts) < 7:
        parts = re.split(r"(?:^|\s)([A-Da-d])\s*[.)]\s*", text)
    out = {}
    for letter, body in zip(parts[1::2], parts[2::2]):
        out.setdefault(letter.upper(), " ".join(body.split()))
    return out


def parse(pages):
    """Đọc các trang của một file, trả về danh sách câu hỏi có đáp án."""
    text, starts = "", []
    for p in pages:
        starts.append(len(text))
        text += "\n" + p["text"]
    if MARK not in text and not KEY.search(text):
        return []
    out, pos = [], 0
    for block in re.split(r"(?<=\n)(?=(?:câu\s*)?\d{1,3}\s*[.):])", text, flags=re.I):
        page = pages[bisect_right(starts, pos + 1) - 1]["page"]
        pos += len(block)
        key = KEY.search(block)
        parts = OPT.split(KEY.sub("", block))
        opts, ans = {}, key and key[1].upper()
        for x in parts[1:]:
            letter = re.search(r"([A-Da-d])\s*[.)]", x)[1].upper()
            if letter in opts:
                opts = {}  # hai câu dính nhau, không chắc đáp án thuộc câu nào
                break
            opts[letter] = " ".join(re.sub(r"^(\[ĐÁP ÁN\] )?[A-Da-d]\s*[.)]\s*", "", x).split())
            if x.startswith(MARK):
                ans = letter
        stem = " ".join(re.sub(r"^\s*(câu\s*)?\d+\s*[.):]\s*", "", parts[0], flags=re.I).split())
        if ans in opts and 3 <= len(opts) <= 4 and len(flat(stem)) >= 12 and len(stem) < 500 \
                and not re.match(r"[A-Da-d]\s*[.)]", stem) and all(opts.values()):
            out.append({"stem": stem, "options": opts, "answer": ans, "page": page})
    return out


STAMP = re.compile(r"\s*(?:The correct answer is|Select one)\s*:.*$|\s*(?:[IlL1]OMoAR\s*)?c?PSD\s*\|\s*\d+\s*|\s*[IlL1]OMoAR\w*\s*")
# câu cần hình, lộ lời giải trong phương án, hai phương án dính nhau, ký tự vỡ: hỏi đáp thì dùng được nhưng ra đề thì không
UNFIT = re.compile(r"giải thích|hướng dẫn giải|\((xem|theo|trang|chương|slide)\b|theo (khoản|điều) \d+.*\)|(trong|như|theo) hình|hình (vẽ|bên|sau|dưới|trên)|sơ đồ|đồ thị|biểu tượng (sau|này|trên|bên)|đoạn (văn|trích|thơ)|câu (trên|trước)"
                   r"|\s[a-dA-D]\s?[.)]\s|đáp án|[\uf000-\uf0ff\ufffd]|\.{6,}"
                   r"|(?<!\w)(ịch|ể|ến|ược|ội|iểm|iều|ại|ặc|ảng|ầu|ịnh|ộng|ồng|ường|ất)(?!\w)", re.I)  # dòng cuối: file mất chữ "đ"


def tidy(stem):
    """Bỏ dấu in của trình duyệt và số thứ tự còn sót ở đầu câu: "24 Trong tình huống", ". Theo Hồ Chí Minh"."""
    s = STAMP.sub(" ", re.sub(r"\d*\s*\d+/\d+/\d+(,? \d+:\d+)?\s+about:blank\s+\d+/\d+", " ", stem)).strip()
    s = re.sub(r"^\d{1,2}\s*[.):]\s*|^[.):,;]\s+", "", s)
    s = re.sub(r"^\d{1,3}\s+(?=(\w))", lambda m: "" if m[1].isupper() else m[0], s).strip()
    return s if cut(s) else s[:1].upper() + s[1:]


def cut(s):
    """Câu mất phần đầu: "000 đồng/chai, thuế suất...", "là nội dung thương quyền số mấy?", nửa sau của một câu kể."""
    return bool(re.match(r"\d{3}(?!\d)|\d+\s*/|là\b", s)) or s[:1].islower() and s.endswith(".")


def practice(items):
    """Chọn câu đủ sạch để ra đề, gom theo môn. Bỏ câu trùng và câu mà các tài liệu ghi đáp án khác nhau."""
    seen, by = {}, {}
    for q in items:
        stem, opts = tidy(q["stem"]), {k: STAMP.sub(" ", v).strip() for k, v in q["options"].items()}
        # có tài liệu ghi chữ cái đáp án ngay sau câu, dính vào phương án cuối: "1943 b"
        opts = {k: re.sub(rf"(?<!và)(?<!hoặc)(?<!,)(?<!&)(?<!câu)(?<!ý)(?<!không)\s+{q['answer'].lower()}$", "", v) for k, v in opts.items()}
        size = [len(v) for v in opts.values()]
        if not 15 <= len(stem) <= 400 or cut(stem) or min(size) < 1 or max(size) > 220 or max(size) > 4 * sorted(size)[-2] + 40 \
                or len({flat_option(v) for v in opts.values()}) < len(opts) or "" in opts.values() or UNFIT.search(stem + " \n" + " \n".join(opts.values())):
            continue
        key = (flat(stem), tuple(sorted(flat_option(v) for v in opts.values())))
        right = flat_option(opts[q["answer"]])
        if key in seen:
            if seen[key]["right"] != right:
                seen[key]["clash"] = True
            continue
        seen[key] = {"right": right, "clash": False, "subjects": q["subjects"], "item": {
            "stem": stem, "options": opts, "answer": q["answer"], "title": q["title"], "page": q["page"],
            "url": f"https://drive.google.com/file/d/{q['drive_id']}/view"}}
    for s in seen.values():
        if not s["clash"]:
            for name in s["subjects"]:
                by.setdefault(name, []).append(s["item"])
    return {k: v for k, v in by.items() if len(v) >= 10}


# phương án nhắc tới phương án khác thì giữ nguyên thứ tự
LINKED = re.compile(r"\b(cả|tất cả|đều (đúng|sai|không)|(câu|ý|phương án|đáp án) (trên|này|kia|nào|[a-d])|(ở|nêu|kể|nào) trên|không (câu|ý|phương án|đáp án)|các \w+ trên|all|none|both|above)\b"
                    r"|\b[a-d]\b\s*(,|và|&|and|hoặc)\s*\b[a-d]\b", re.I)


def shuffled(item, rng=random):
    """Đảo thứ tự phương án, vì có tài liệu mọi câu đều đáp án A."""
    rows = sorted(item["options"].items())
    if not any(LINKED.search(v) for _, v in rows):
        rng.shuffle(rows)
    names = "ABCD"[:len(rows)]
    return {**item, "options": {n: v for n, (_, v) in zip(names, rows)}, "answer": next(n for n, (k, _) in zip(names, rows) if k == item["answer"])}


class Bank:
    def __init__(self):
        self.items = json.loads((ROOT / "data/quiz.json").read_text(encoding="utf-8"))
        for q in self.items:
            q["key"] = flat(tidy(q["stem"])) or flat(q["stem"])
        self.practice = practice(self.items)

    def find(self, question, subject=None, limit=3):
        """Câu trong tài liệu có đề nằm trọn trong câu người dùng gửi: mỗi đáp án khác nhau một mục, nhiều file ghi nhất đứng trước.

        Nếu người dùng gửi kèm phương án thì mọi phương án phải khớp, vì nhiều câu trùng đề nhưng khác phương án.
        """
        q, mine, out = flat(question), {k: flat_option(v) for k, v in options(question).items()}, []
        for it in self.items:
            if it["key"] not in q or (subject and subject not in it["subjects"]):
                continue
            pair = {}
            if len(mine) >= 3:
                for k, o in it["options"].items():
                    m = max(mine, key=lambda m: likeness(mine[m], flat_option(o)))
                    if likeness(mine[m], flat_option(o)):
                        pair[k] = m
                if len(set(pair.values())) < len(it["options"]):
                    continue
            elif len(it["key"]) < 0.8 * len(q):
                continue  # câu hỏi thường chỉ tình cờ chứa một đề ngắn
            out.append((len(it["key"]), it, pair))
        best, res = max((n for n, *_ in out), default=0), {}
        for n, it, pair in out:
            if n < best:
                continue
            sign = pair.get(it["answer"]) or flat(it["options"][it["answer"]])
            if sign in res:
                res[sign]["files"].add(it["title"])
            else:
                res[sign] = {"item": it, "letter": pair.get(it["answer"]), "files": {it["title"]},
                             # đề viết lại theo thứ tự phương án của người dùng để chữ cái không bị lệch
                             "text": it["stem"] + "".join(
                                 f"\n{MARK if k == it['answer'] else ''}{pair.get(k, k) if pair else '-'}{'.' if pair else ''} {v}"
                                 for k, v in sorted(it["options"].items(), key=lambda x: pair.get(x[0], x[0])))}
        if len(res) > limit:
            return []  # đề quá chung chung, không biết là câu nào
        return sorted(res.values(), key=lambda r: -len(r["files"]))[:limit]
