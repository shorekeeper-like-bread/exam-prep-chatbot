"""Generate synthetic exam images (screenshots and phone photos) from the question bank: python scripts/make_test_images.py [seed]"""
import html
import json
import random
import sys
from pathlib import Path

import fitz
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data/test_images"


def page(items, size=12):
    """Render an exam page from a list of questions."""
    body = "".join(f"<p><b>Câu {i}.</b> {html.escape(q['stem'])}<br/>" + "<br/>".join(
        f"{k}. {html.escape(v)}" for k, v in q["options"].items()) + "</p>" for i, q in enumerate(items, 1))
    doc = fitz.open()
    p = doc.new_page(width=560, height=60 + 130 * len(items))
    p.insert_htmlbox(fitz.Rect(25, 15, 535, p.rect.height - 15), body, css=f"*{{font-size:{size}px;font-family:sans-serif}}")
    return p


def shot(p, photo, rng):
    """photo=True: tilted, blurred, noisy, uneven lighting like a phone photo."""
    m = fitz.Matrix(2, 2)
    if not photo:
        return p.get_pixmap(matrix=m).tobytes("jpeg", jpg_quality=85)
    pix = p.get_pixmap(matrix=m.prerotate(rng.uniform(-4, 4)), alpha=True)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, 4).astype(float)
    a = a[..., :3] + (255 - a[..., 3:]) * .45  # dark desk background behind the paper
    a = (a + np.roll(a, 1, 0) + np.roll(a, 1, 1) + np.roll(a, (1, 1), (0, 1))) / 4
    light = np.linspace(1, .55, pix.w)[None, :, None] * np.linspace(1, .85, pix.h)[:, None, None]
    a = a * light + np.random.default_rng(rng.randrange(9999)).normal(0, 9, a.shape)
    b = np.clip(a, 0, 255).astype(np.uint8).tobytes()
    return fitz.Pixmap(fitz.csRGB, pix.w, pix.h, b, 0).tobytes("jpeg", jpg_quality=70)


if __name__ == "__main__":
    rng = random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 5)
    OUT.mkdir(exist_ok=True)
    good = [q for q in json.loads((ROOT / "data/quiz.json").read_text(encoding="utf-8"))
            if 30 < len(q["stem"]) < 250 and all(1 < len(v) < 130 for v in q["options"].values())]
    truth = {}
    for name, n, photo in [("screen_1", 1, False), ("screen_2", 1, False), ("screen_3", 1, False), ("phone_1", 1, True),
                           ("phone_2", 1, True), ("phone_3", 1, True), ("sheet_6q", 6, False), ("sheet_6q_photo", 6, True)]:
        items = rng.sample(good, n)
        (OUT / f"{name}.jpg").write_bytes(shot(page(items), photo, rng))
        truth[name] = items
    (OUT / "answers.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
