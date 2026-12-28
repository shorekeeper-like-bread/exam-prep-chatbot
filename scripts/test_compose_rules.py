"""Check how requests for quizzes and outlines are recognised. Needs no AI: python scripts/test_compose_rules.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
from app.compose import plain, subject_of, want
from app.quiz import cut, tidy

WANT = [
    ("soạn 10 câu trắc nghiệm môn Thuế", ("quiz", 10)), ("Soạn giúp mình 5 câu trắc nghiệm về marketing mix", ("quiz", 5)),
    ("tao de trac nghiem chuong 2 marketing can ban", ("quiz", 10)), ("cho mình 15 câu trắc nghiệm triết học", ("quiz", 15)),
    ("ra đề kiểm tra kinh tế vi mô", ("quiz", 10)), ("soạn trắc nghiệm về phần này", ("quiz", 10)), ("cho mình một bộ trắc nghiệm luật hàng không", ("quiz", 10)),
    ("soạn đề cương ôn tập môn Quản trị học", ("outline", 0)), ("lập đề cương chương 3 thuế", ("outline", 0)), ("cho mình xin đề cương môn Kinh tế vĩ mô", ("outline", 0)),
    ("soạn đề cương trắc nghiệm môn Thuế", ("book", 0)), ("tạo đề cương ôn tập trắc nghiệm 50 câu môn Quản trị học", ("book", 50)), ("tong hop cau hoi trac nghiem mon triet", ("book", 0)),
    ("cho mình xin trắc nghiệm cả môn Marketing căn bản", ("book", 0)), ("lập đề cương trắc nghiệm chương 2 thuế", ("book", 0)),
    ("AOC là gì?", None), ("trong đề cương có nói gì về SMS không", None), ("giải giúp mình câu trắc nghiệm này", None), ("cho mình hỏi 2 câu trắc nghiệm sau đây", None),
    ("Đáp án câu trắc nghiệm về thương quyền 4 là gì", None), ("làm đề thi này giúp mình", None), ("theo đề cương thì ROE là gì", None),
    ("Tạo lập doanh nghiệp là gì?", None), ("trắc nghiệm: ICAO là gì A. x B. y C. z D. t", None), ("làm bài tập 3", None), ("viết công thức tính ROE", None),
    ("cho ví dụ về cầu co giãn", None), ("đề thi thường ra phần nào của môn thuế", None), ("soạn thảo văn bản hành chính là gì", None),
    ("make a 10-question quiz on Thuế", ("quiz", 10)), ("Make a quiz of 5 questions for Thuế", ("quiz", 5)), ("write an outline of chapter 2 of Marketing căn bản", ("outline", 0)),
    ("Write a revision outline for Thuế", ("outline", 0)), ("Make a study set for Thuế", ("book", 0)), ("Make a study set of 50 questions for Thuế", ("book", 50)),
    ("What is a safety management system (SMS)?", None), ("Explain this question", None), ("What is price elasticity of demand? Give an example", None),
]
SUBJECTS = ["Thuế", "Marketing căn bản", "Triết học Mác - Lênin", "Kinh tế vi mô", "Kinh tế vĩ mô", "Tiếng Anh", "Tiếng Anh thương mại", "Pháp luật đại cương", "Pháp luật hàng không"]
SUBJECT = [("soạn 10 câu trắc nghiệm môn Thuế", "Thuế"), ("trac nghiem marketing can ban", "Marketing căn bản"), ("đề cương môn triết", "Triết học Mác - Lênin"),
           ("đề cương môn kinh tế vĩ mô", "Kinh tế vĩ mô"), ("5 câu tiếng anh thương mại", "Tiếng Anh thương mại"), ("đề cương môn pháp luật", None), ("trắc nghiệm về cung cầu", None),
           ("trac nghiem mon kinh te vi mo", None)]
bad = [(q, want(q), w) for q, w in WANT if want(q) != w] + [(q, subject_of(q, SUBJECTS), s) for q, s in SUBJECT if subject_of(q, SUBJECTS)[0] != s]
PLAIN = [("soạn đề cương trắc nghiệm môn Thuế", "Thuế", True), ("Cho mình xin 10 câu trắc nghiệm môn Kinh tế vi mô nhé", "Kinh tế vi mô", True),
         ("soạn đề cương trắc nghiệm chương 2 môn Thuế", "Thuế", False), ("soạn 5 câu trắc nghiệm trốn thuế môn Thuế", "Thuế", False)]
TIDY = [("24 Trong tình huống nào", "Trong tình huống nào"), ("28. Honda mở rộng", "Honda mở rộng"), (". Theo Hồ Chí Minh", "Theo Hồ Chí Minh"), ("báo cáo gồm có:", "Báo cáo gồm có:"),
        ("38 8/8/24 about:blank 14/52", ""), ("Năm 1930 là", "Năm 1930 là"), ("14 Đặc thù của việc", "Đặc thù của việc"), ("Đảng là đội tiên phong.", "Đảng là đội tiên phong."), ("000 đồng/chai, thuế suất", None), ("là nội dung thương quyền số mấy?", None), ("việc làm trong nước.", None)]
bad += [(q, plain(q, s), w) for q, s, w in PLAIN if plain(q, s) != w] + [(q, tidy(q), w) for q, w in TIDY if (None if cut(tidy(q)) else tidy(q)) != w]
WANT += PLAIN + TIDY
for b in bad:
    print("FAIL", *b)
print(f"{len(WANT) + len(SUBJECT) - len(bad)}/{len(WANT) + len(SUBJECT)} passed")
sys.exit(bool(bad))
