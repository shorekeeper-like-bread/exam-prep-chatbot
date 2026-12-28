"""Ghi các câu bị báo sai ra data/bao_sai.txt cho dễ đọc, mới nhất ở trên."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
src, out = ROOT / "data/bao_sai.jsonl", ROOT / "data/bao_sai.txt"
rows = [json.loads(x) for x in src.read_text(encoding="utf-8").splitlines() if x.strip()] if src.exists() else []
out.write_text(f"Có {len(rows)} báo sai\n" + "".join(
    f"\n{'=' * 70}\n{r['luc']} | {'Luyện đề' if r['kind'] == 'de' else 'Hỏi đáp'} | {r['subject'] or 'Tất cả các môn'}\n"
    f"Người báo ghi: {r['note'] or '(không ghi gì)'}\n\nCÂU HỎI\n{r['question']}\n\nTRẢ LỜI\n{r['answer']}\n\nNGUỒN\n" + "\n".join(r["sources"]) + "\n"
    for r in reversed(rows)), encoding="utf-8-sig")
print(out)
