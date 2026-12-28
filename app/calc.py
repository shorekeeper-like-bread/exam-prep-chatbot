"""Máy tính an toàn cho bài tập: model viết các dòng 'tên = biểu thức', ở đây tính ra số.

Tự duyệt cây cú pháp và chỉ nhận phép toán có trong danh sách, không dùng eval, vì đề bài đến từ người lạ trên mạng.
"""
import ast
import math
import operator as op
import re
import time
from fractions import Fraction

import numpy as np

NEED = re.compile(r"tính|tìm|giải|bao nhiêu|xác suất|xác định|=|\$|calculate|compute|find|solve", re.I)
BIN = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv, ast.Mod: op.mod, ast.FloorDiv: op.floordiv}


def tich_phan(f, a, b):
    x, w = np.polynomial.legendre.leggauss(60)
    return sum(wi * f((b - a) / 2 * xi + (a + b) / 2) for xi, wi in zip(x.tolist(), w.tolist())) * (b - a) / 2


def dao_ham(f, x):
    h = 1e-3 * max(1, abs(x))
    return (f(x - 2 * h) - 8 * f(x - h) + 8 * f(x + h) - f(x + 2 * h)) / (12 * h)


def nghiem(f, a, b):
    """Mọi nghiệm của f(x) = 0 trong [a, b], dò theo chỗ đổi dấu."""
    xs, out = [a + (b - a) * i / 400 for i in range(401)], []
    ys = [f(x) for x in xs]
    for x0, x1, y0, y1 in zip(xs, xs[1:], ys, ys[1:]):
        if y0 == 0:
            out.append(x0)
        elif y0 * y1 < 0:
            for _ in range(60):
                m = (x0 + x1) / 2
                x0, x1 = (m, x1) if f(m) * y0 > 0 else (x0, m)
            out.append((x0 + x1) / 2)
    return out + ([xs[-1]] if ys[-1] == 0 else [])


def small(f, top):
    """Chặn tham số quá lớn làm treo máy."""
    def g(*a):
        if any(abs(x) > top for x in a):
            raise ValueError("số quá lớn")
        return f(*(int(x) for x in a))
    return g


def power(a, b):
    if abs(b) > 1000 or (isinstance(a, int) and abs(a) > 10**6 and abs(b) > 50):
        raise ValueError("số quá lớn")
    r = a ** b
    if isinstance(r, complex):
        raise ValueError("số phức")
    return r


def day(*a):
    """range() có giới hạn."""
    if any(abs(x) > 10**6 for x in a) or len(range(*a)) > 1000:
        raise ValueError("dãy quá dài")
    return list(range(*a))


FN = {
    "range": day, "len": len, "sum": sum, "comb": small(math.comb, 1000), "perm": small(math.perm, 500), "factorial": small(math.factorial, 170), "pow": power,
    "sqrt": math.sqrt, "abs": abs, "exp": math.exp, "ln": math.log, "log": math.log, "log10": math.log10, "log2": math.log2,
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan, "rad": math.radians, "deg": math.degrees,
    "C": small(math.comb, 1000), "A": small(math.perm, 500), "giai_thua": small(math.factorial, 170), "ucln": small(math.gcd, 10**15), "bcnn": small(math.lcm, 10**9),
    "tong": sum, "min": min, "max": max, "trung_binh": lambda v: sum(v) / len(v), "round": round,
    "phuong_sai": lambda v: float(np.var(v)), "phuong_sai_mau": lambda v: float(np.var(v, ddof=1)),
    "dinh_thuc": lambda m: float(np.linalg.det(np.array(m, float))), "nghich_dao": lambda m: np.linalg.inv(np.array(m, float)).tolist(),
    "nhan_ma_tran": lambda a, b: (np.array(a, float) @ np.array(b, float)).tolist(), "he_pt": lambda a, b: np.linalg.solve(np.array(a, float), np.array(b, float)).tolist(),
    "tich_phan": tich_phan, "dao_ham": dao_ham, "nghiem": nghiem,
}


class Calc:
    def __init__(self, seconds=2):
        self.vars, self.end = {"pi": math.pi, "e": math.e}, time.time() + seconds

    def ev(self, n, env):
        if time.time() > self.end:
            raise ValueError("quá lâu")
        if isinstance(n, ast.Constant) and type(n.value) in (int, float) and abs(n.value) < 1e30:
            return n.value
        if isinstance(n, ast.Name) and n.id in env:
            return env[n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = self.ev(n.operand, env)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp):
            a, b = self.ev(n.left, env), self.ev(n.right, env)
            if not all(isinstance(x, (int, float)) for x in (a, b)):
                raise ValueError("chỉ tính với số")
            r = power(a, b) if isinstance(n.op, ast.Pow) else BIN[type(n.op)](a, b)
            if abs(r) > 1e300:
                raise ValueError("số quá lớn")
            return r
        if isinstance(n, (ast.List, ast.Tuple)) and len(n.elts) <= 200:
            return [self.ev(x, env) for x in n.elts]
        if isinstance(n, ast.Subscript):
            v, i = self.ev(n.value, env), self.ev(n.slice, env)
            if isinstance(v, list) and isinstance(i, int):
                return v[i]
        if isinstance(n, ast.Lambda) and len(n.args.args) == 1:
            name = n.args.args[0].arg
            return lambda x: self.ev(n.body, {**env, name: x})
        if isinstance(n, (ast.ListComp, ast.GeneratorExp)) and len(n.generators) == 1 and isinstance(n.generators[0].target, ast.Name) and not n.generators[0].ifs:
            g = n.generators[0]
            return [self.ev(n.elt, {**env, g.target.id: x}) for x in self.ev(g.iter, env)]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FN and not n.keywords:
            return FN[n.func.id](*(self.ev(a, env) for a in n.args))
        raise ValueError("phép tính không hỗ trợ")


def show(v):
    if isinstance(v, list):
        return "[" + ", ".join(show(x) for x in v) + "]"
    if isinstance(v, float) and abs(v - round(v)) < 1e-9 * max(1, abs(v)):
        v = round(v)
    if isinstance(v, int) and abs(v) < 10**15:
        return str(v)
    # ghi sẵn phân số vì model đổi từ số thập phân hay sai; bỏ qua số thập phân ngắn như 0.05
    f = Fraction(v).limit_denominator(200) if abs(v) < 1000 else None
    short = f and abs(float(f) - v) < 1e-9 * max(1, abs(v)) and round(v, 3) != v
    return f"{v:.7g}" + (f" (bằng {f})" if short else "")


def run(script):
    """Tính từng dòng, dòng nào sai cú pháp hay không tính được thì bỏ qua. Trả về các dòng 'tên = biểu thức = kết quả'."""
    c, out = Calc(), []
    for ln in script.splitlines()[:40]:
        ln = ln.strip().strip("`").split("#")[0].strip().replace("^", "**")
        m = re.fullmatch(r"[\[(]?([^\W\d]\w*(?:\s*,\s*[^\W\d]\w*)*)[\])]?\s*=\s*(.{1,400})", ln)
        if not m:
            continue
        try:
            v = c.ev(ast.parse(m[2], mode="eval").body, c.vars)
            names = [x.strip() for x in m[1].split(",")]
            if len(names) > 1:
                if not isinstance(v, list) or len(v) != len(names):
                    continue
                c.vars.update(zip(names, v))
                out += [f"{k} = {show(x)}" for k, x in zip(names, v)]
                continue
            c.vars[m[1]] = v
            if not callable(v):
                same = re.fullmatch(r"-?[\d.]+", m[2])
                out.append(f"{m[1]} = {m[2]}" + ("" if same else f" = {show(v)}"))
        except (ValueError, TypeError, ArithmeticError, SyntaxError, LookupError, RecursionError, MemoryError, np.linalg.LinAlgError):
            c.vars.pop(m[1], None)
    return out
