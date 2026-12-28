"""Exam photos: check the uploaded images and split the transcript into questions."""
import base64
import binascii
import re

import pymupdf

MAX_IMAGES, MAX_BYTES, MAX_SIDE = 3, 4_000_000, 2100
NO_TASK = "KHÔNG CÓ ĐỀ BÀI"
HEAD = re.compile(r"(?m)^[ \t*#]*((?:câu|bài|question)[ \t]*(?:hỏi[ \t]*)?(\d{1,3}))\b[ \t]*[.:)\]*]*[ \t]*", re.I)
SEP = r"(?:\s*(?:,|;|&|và|and|-|–|đến|tới|to|through|câu|bài|questions?)\s*)+"
ASKED = re.compile(rf"(?:câu|bài|questions?)\s*(?:số\s*)?(\d{{1,3}}(?:{SEP}\d{{1,3}})*)", re.I)


def side(raw):
    """Longest side of a PNG/JPEG read from its header, 0 for anything else. Read before decoding, to turn away images made to be gigantic."""
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return max(int.from_bytes(raw[16:20]), int.from_bytes(raw[20:24]))
    i = 2 if raw[:3] == b"\xff\xd8\xff" else len(raw)
    while i + 9 < len(raw) and raw[i] == 0xFF:
        if 0xC0 <= raw[i + 1] <= 0xCF and raw[i + 1] not in (0xC4, 0xC8, 0xCC):
            return max(int.from_bytes(raw[i + 5:i + 7]), int.from_bytes(raw[i + 7:i + 9]))
        i += 2 + int.from_bytes(raw[i + 2:i + 4])
    return 0


def check_image(b64):
    """Return clean base64, or raise ValueError when it is not a JPEG/PNG of a reasonable size."""
    try:
        raw = base64.b64decode(b64.split(",", 1)[-1], validate=True)
        ok = len(raw) <= MAX_BYTES and 0 < side(raw) <= MAX_SIDE and pymupdf.Pixmap(raw).width > 0
    except (binascii.Error, ValueError, RuntimeError):
        ok = False
    if not ok:
        raise ValueError("The image is not valid or is too large.")
    return base64.b64encode(raw).decode()


def split(texts):
    """Split the image transcripts into questions {label, n, text, image}. A shared introduction at the top of an image goes with every question in it."""
    out = []
    for i, t in enumerate(texts):
        heads = list(HEAD.finditer(t))
        # sent by the "Explain my mistakes" button: split only at the lines it wrote, because some questions begin with "Câu hỏi 4 ..." themselves
        heads = [h for h in heads if t.startswith(("(Đề ghi đáp án", "(The key says"), h.end())] or heads
        lead = t[:heads[0].start()].strip() if heads else t.strip()
        if not heads and lead:
            out.append({"label": "", "n": 0, "text": lead, "image": i})
        for h, nxt in zip(heads, heads[1:] + [None]):
            body = t[h.end():nxt.start() if nxt else len(t)].strip()
            out.append({"label": h[1].strip().capitalize(), "n": int(h[2]), "text": f"{lead}\n\n{body}".strip(), "image": i})
    return out


PLAIN = re.compile(r"(?m)^[ \t]*(\d{1,3})[ \t]*[.):/][ \t]*(?=\S)")
CHOICE = re.compile(r"(?mi)(?:^|\s)[a-d][ \t]*[.):]\s*\S")


def many(text):
    """A message with several questions pasted in: returns them with "Câu n." in front of each, or an empty string for a single question."""
    parts = [p for p in split([text]) if p["n"]]
    if len(parts) >= 2:
        return text
    heads, keep = list(PLAIN.finditer(text)), []
    for h in heads:  # "1." must go up one at a time, so figures and bullet points inside a question are not mistaken for it
        if not keep or int(h[1]) == int(keep[-1][1]) + 1:
            keep.append(h)
    blocks = [text[h.end():n.start() if n else len(text)] for h, n in zip(keep, keep[1:] + [None])]
    if len(keep) < 2 or sum(len(CHOICE.findall(b)) >= 3 for b in blocks) < max(2, len(blocks) * 0.7):
        return ""
    return text[:keep[0].start()] + "\n".join(f"Câu {h[1]}. {b.strip()}" for h, b in zip(keep, blocks))


def asked(question):
    """Question numbers mentioned: 'solve questions 3, 5 and 7 to 9' -> {3, 5, 7, 8, 9}."""
    nums = set()
    for m in ASKED.finditer(question):
        for a, b in re.findall(r"(\d{1,3})(?:\s*(?:-|–|đến|tới|to|through)\s*(?:câu\s*|bài\s*|question\s*)?(\d{1,3}))?", m[1]):
            nums.update(range(int(a), min(int(b or a), int(a) + 100) + 1))
    return nums
