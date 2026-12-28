"""Test typed calculation problems: python scripts/test_calc.py [new|new2]; the "new" sets are held out from prompt tuning."""
import re
import sys
from test_chat import ask

CASES = [
    ("Mạch nối tiếp R1 = 4 ohm, R2 = 8 ohm, U = 24 V. Tính cường độ dòng điện.", r"\b2\b"),
    ("Hàm cầu Qd = 100 - 2P, hàm cung Qs = 10 + 4P. Tính giá và lượng cân bằng.", r"(?s)15.*70"),
    ("Tính định thức ma trận [[2,-1,3],[0,4,1],[5,2,-2]].", r"-\s*85"),
    ("Gửi 200 triệu, lãi kép 7%/năm, sau 3 năm nhận bao nhiêu triệu? Làm tròn 2 chữ số.", r"245[.,]0"),
    ("Xe đang chạy 20 m/s thì phanh với gia tốc 4 m/s^2. Tính quãng đường đến khi dừng.", r"\b50\b"),
    ("TC = 500 + 10Q + 2Q^2, giá P = 90. Tính sản lượng tối đa hoá lợi nhuận và lợi nhuận.", r"(?s)20.*300"),
    ("Hộp có 5 bi đỏ, 7 bi xanh. Lấy ngẫu nhiên 3 bi. Tính xác suất có đúng 2 bi đỏ.", r"7.{0,8}22|0[.,]318|31[.,]8"),
    ("Vốn đầu tư 100 triệu, mỗi năm thu 40 triệu trong 3 năm, lãi suất chiết khấu 10%. Tính NPV.", r"-\s*0[.,]5"),
]
NEW = [
    ("Hai điện trở 6 ohm và 3 ohm mắc song song vào nguồn 12 V. Tính cường độ dòng điện mạch chính.", r"\b6\b"),
    ("Tính giới hạn hoặc giá trị đạo hàm của y = ln(x^2 + 1) tại x = 3.", r"0[.,]6\b|3/5|\{3\}\{5\}"),
    ("Mẫu số liệu 4, 8, 6, 5, 7. Tính trung bình và độ lệch chuẩn mẫu.", r"(?s)\b6\b.*1[.,]58"),
    ("Giải hệ phương trình 2x + y - z = 3; x - y + 2z = 5; 3x + 2y + z = 10.", r"(?s)(?=.*x\s*=\s*2)(?=.*y\s*=\s*1\b)(?=.*z\s*=\s*2)"),
    ("Khí lý tưởng 2 mol ở 300 K, thể tích 0,05 m3. Tính áp suất theo Pa, R = 8,314.", r"99[.,\s\\]*768|9[.,]97|9[.,]98|99[.,]7|99[.,]8"),
    ("Giá trị xe 500 triệu, khấu hao đường thẳng 8 năm, giá trị thanh lý 20 triệu. Khấu hao mỗi năm bao nhiêu?", r"\b60\b"),
    ("Một lô hàng có tỉ lệ phế phẩm 5%. Lấy 10 sản phẩm, tính xác suất có đúng 1 phế phẩm.", r"0[.,]315|31[.,]5"),
    ("Định phí 60 triệu, giá bán 50 nghìn, biến phí 30 nghìn mỗi sản phẩm. Tính sản lượng hòa vốn.", r"3[.,\s\\]*000"),
]
NEW2 = [
    ("Gen A trội hoàn toàn so với a. Phép lai Aa x Aa cho 240 cây con, dự kiến có bao nhiêu cây mang tính trạng trội?", r"\b180\b"),
    ("Bình thông nhau bỏ qua ma sát: pittông nhỏ 5 cm2, pittông lớn 200 cm2, tác dụng lực 100 N lên pittông nhỏ. Tính lực nâng ở pittông lớn.", r"4[.,\s\\]*000"),
    ("Cho dãy cash flow: -50, 20, 30, 25 (triệu), lãi suất 12%. Tính NPV.", r"9[.,]5|9[.,]6"),
    ("Tính diện tích hình phẳng giới hạn bởi y = x^2 và y = 2x.", r"4/3|\{4\}\{3\}|1[.,]33"),
    ("GDP danh nghĩa 1.200 tỷ, chỉ số giảm phát GDP 125. Tính GDP thực.", r"\b960\b"),
    ("Đổi số nhị phân 101101 sang hệ thập phân.", r"\b45\b"),
    ("Dầm đơn giản dài 6 m chịu lực tập trung 12 kN ở giữa dầm. Tính mô men uốn lớn nhất.", r"\b18\b"),
    ("Hệ số co giãn: giá tăng từ 10 lên 12, lượng cầu giảm từ 100 xuống 70. Tính hệ số co giãn của cầu theo giá (công thức điểm, gốc ban đầu).", r"1[.,]5"),
]
if "new2" in sys.argv:
    CASES = NEW2
if "new" in sys.argv:
    CASES = NEW
ok = 0
for q, pat in CASES:
    text, done, err, first, total = ask(q)
    good = bool(re.search(pat, text.replace("−", "-")))
    ok += good
    print(f"{'PASS' if good else 'FAIL'} {first:.1f}s/{total:.1f}s {q[:60]}", "" if good else f"\n   {err or text}", flush=True)
print(f"{ok}/{len(CASES)} passed")
