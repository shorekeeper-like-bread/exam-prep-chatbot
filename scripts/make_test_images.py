"""Tạo ảnh đề thi giả lập (ảnh chụp màn hình, ảnh điện thoại) từ ngân hàng câu hỏi: python scripts/make_test_images.py [seed]"""
import html
import json
import random
import sys
from pathlib import Path

import fitz
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data/test_anh"


def page(items, size=12):
    """Dựng trang đề từ danh sách câu, trả về ảnh numpy."""
    body = "".join(f"<p><b>Câu {i}.</b> {html.escape(q['stem'])}<br/>" + "<br/>".join(
        f"{k}. {html.escape(v)}" for k, v in q["options"].items()) + "</p>" for i, q in enumerate(items, 1))
    doc = fitz.open()
    p = doc.new_page(width=560, height=60 + 130 * len(items))
    p.insert_htmlbox(fitz.Rect(25, 15, 535, p.rect.height - 15), body, css=f"*{{font-size:{size}px;font-family:sans-serif}}")
    return p


def shot(p, photo, rng):
    """photo=True: nghiêng, mờ, nhiễu, ánh sáng lệch như chụp bằng điện thoại."""
    m = fitz.Matrix(2, 2)
    if not photo:
        return p.get_pixmap(matrix=m).tobytes("jpeg", jpg_quality=85)
    pix = p.get_pixmap(matrix=m.prerotate(rng.uniform(-4, 4)), alpha=True)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, 4).astype(float)
    a = a[..., :3] + (255 - a[..., 3:]) * .45  # nền bàn sẫm phía sau tờ giấy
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
    for name, n, photo in [("man_hinh_1", 1, False), ("man_hinh_2", 1, False), ("man_hinh_3", 1, False), ("dien_thoai_1", 1, True),
                           ("dien_thoai_2", 1, True), ("dien_thoai_3", 1, True), ("trang_6_cau", 6, False), ("trang_6_cau_chup", 6, True)]:
        items = rng.sample(good, n)
        (OUT / f"{name}.jpg").write_bytes(shot(page(items), photo, rng))
        truth[name] = items
    (OUT / "dap_an.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
