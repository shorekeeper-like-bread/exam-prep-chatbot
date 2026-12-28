"""Compare normal mode with "Think harder" on multi-step problems: python scripts/test_think.py [normal|think]"""
import re
import sys
from test_chat import ask

CASES = [
    ("Ba công nhân làm riêng xong việc trong 6, 8 và 12 giờ. Cả ba cùng làm 2 giờ thì người thứ nhất nghỉ. Hỏi hai người còn lại cần thêm bao nhiêu giờ để xong?", r"1[.,]2|6/5|\{6\}\{5\}|1 giờ 12"),
    ("Doanh nghiệp độc quyền có hàm cầu P = 120 - 2Q và chi phí TC = 100 + 20Q + 0,5Q^2. Chính phủ đánh thuế 10 trên mỗi sản phẩm. Tính giá bán và lợi nhuận sau thuế tối đa.", r"(?s)(?=.*84)(?=.*\b710\b)"),
    ("Có 3 hộp: hộp 1 có 2 bi đỏ 3 bi xanh, hộp 2 có 4 đỏ 1 xanh, hộp 3 có 1 đỏ 4 xanh. Chọn ngẫu nhiên một hộp rồi lấy 1 bi thì được bi đỏ. Tính xác suất bi đó thuộc hộp 2.", r"4/7|\{4\}\{7\}|0[.,]571|57[.,]1"),
    ("An nói: Bình nói dối. Bình nói: Cường nói dối. Cường nói: An và Bình đều nói dối. Biết mỗi người hoặc luôn nói thật hoặc luôn nói dối. Ai nói thật?", r"(?i)(chỉ (có )?\W*bình|bình\W* (là người )?(duy nhất )?(luôn )?nói (thật|sự thật))"),
]
if __name__ == "__main__":
    for think in [x for x in (False, True) if len(sys.argv) < 2 or (sys.argv[1] == "think") == x]:
        n = 0
        for q, pat in CASES:
            text, done, err, first, total = ask(q, think=think)
            good = bool(re.search(pat, text)); n += good
            print(f"{'PASS' if good else 'FAIL'} {'think ' if think else 'normal'} {total:5.1f}s {q[:50]}", "" if good else "\n   " + (err or text)[-700:].replace("\n", " "), flush=True)
        print(f"{'Think harder' if think else 'Normal'}: {n}/{len(CASES)}", flush=True)
