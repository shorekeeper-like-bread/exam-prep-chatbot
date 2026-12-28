"""Check the safe calculator: right results, no foreign code, no hanging. Needs no AI: python scripts/test_calculator.py"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.calc import run

RIGHT = [
    ("I = 24 / (4 + 8)", "2"), ("D = det([[2,-1,3],[0,4,1],[5,2,-2]])", "-85"), ("A = 200 * 1.07^3", "245.0086"),
    ("s = 20^2 / (2 * 4)", "50"), ("p = C(5,2) * C(7,1) / C(12,3)", "0.3181818 (= 7/22)"),
    ("NPV = sum([40 / 1.1**t for t in range(1, 4)]) - 100", "-0.5259204"), ("x = roots(lambda x: x**2 - 5*x + 6, 0, 10)", "[2, 3]"),
    ("S = integrate(lambda x: x**2, 0, 3)", "9"), ("T = sum(range(1000))", "499500"),
]
REFUSED = [
    "x = __import__('os').system('echo hi')", "x = open('config.json').read()", "x = (1).__class__", "x = eval('1+1')", "x = [].append(1)",
    "x = 9**9**9**9", "x = 10**100000", "x = factorial(100000)", "x = range(10**9)", "x = 'a' * 10**9", "x = 1/0",
    "x = [[i*j for i in range(1000)] for j in range(1000)]", "x = matmul([[i] for i in range(900)], [[i for i in range(900)]])",
]

bad = 0


def check(ok, *what):
    global bad
    bad += not ok
    print("ok  " if ok else "FAIL", *what)


for line, want in RIGHT:
    got = run(line)
    check(bool(got) and got[-1].endswith(" = " + want), line, "->", got)
check(run("P, Q = linsolve([[2, 1], [-4, 1]], [100, 10])") == ["P = 15", "Q = 70"], "two unknowns")
check(run("f = lambda q: 500 + 2*q**2\nL = 90*20 - f(20)") == ["L = 90*20 - f(20) = 500"], "function from an earlier line")
t = time.time()
check(run("f = lambda x: f(x) + f(x)\ny = f(1)\ng = lambda x: x**x**x\nz = g(99)") == [] and time.time() - t < 4, "functions that never end")
for line in REFUSED:
    t = time.time()
    got = run(line)
    check(got == [] and time.time() - t < 4, "refused:", line, "->", str(got)[:200])
t = time.time()
got = run("a = range(1000)\nb = [a for i in range(1000)]\nc = [b for i in range(1000)]\nd = [c, c]")
check(len(str(got)) < 9000 and time.time() - t < 4, "nested through variables")
print("all passed" if not bad else f"{bad} failed")
sys.exit(bool(bad))
