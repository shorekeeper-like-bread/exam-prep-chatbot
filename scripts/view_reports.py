"""Write reported wrong answers to data/reports.txt for easy reading, newest first."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
src, out = ROOT / "data/reports.jsonl", ROOT / "data/reports.txt"
rows = [json.loads(x) for x in src.read_text(encoding="utf-8").splitlines() if x.strip()] if src.exists() else []
out.write_text(f"{len(rows)} reports\n" + "".join(
    f"\n{'=' * 70}\n{r['at']} | {'Practice' if r['kind'] == 'quiz' else 'Chat'} | {r['subject'] or 'All subjects'}\n"
    f"Note: {r['note'] or '(none)'}\n\nQUESTION\n{r['question']}\n\nANSWER\n{r['answer']}\n\nSOURCES\n" + "\n".join(r["sources"]) + "\n"
    for r in reversed(rows)), encoding="utf-8-sig")
print(out)
