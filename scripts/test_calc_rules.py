"""Kiểm tra máy tính an toàn, không cần bật AI: python scripts/test_calc_rules.py"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
from app.calc import run

assert run("I = 24 / (4 + 8)") == ["I = 24 / (4 + 8) = 2"], run("I = 24 / (4 + 8)")
assert run("a = 3\nb = a^2 + 1")[-1].endswith("= 10")
# mã lạ, truy cập thuộc tính, chia cho 0: bỏ qua, không chạy
for bad in ("x = __import__('os').getcwd()", "x = open('config.json').read()", "x = (1).__class__", "x = [].append", "x = 1 / 0", "import os"):
    assert run(bad) == [], (bad, run(bad))
t = time.perf_counter()
run("x = 9^9^9^9")
assert time.perf_counter() - t < 5, "số mũ khổng lồ làm treo máy"
print("Đạt hết")
