"""Map Drive folder names to readable subject names and merge duplicate folders."""
import re
import unicodedata

NAMES = {
    # Aviation Academy
    "PLHK": "Pháp luật hàng không", "Pháp Luật HK": "Pháp luật hàng không",
    "Hàng Không Dân Dụng": "Tổng quan hàng không dân dụng", "Bảo Hiểm HK": "Bảo hiểm hàng không",
    "Cơ Sở Điều Khiển Tự Động": "Cơ sở điều khiển tự động", "CS ĐK Tự Động": "Cơ sở điều khiển tự động",
    "Dịch Vụ KL": "Dịch vụ không lưu", "Quản Lý HĐ bay": "Quản lý hoạt động bay",
    "Hình họa vẽ kĩ thuật": "Vẽ kỹ thuật", "Vẽ Kỹ Thuật": "Vẽ kỹ thuật",
    "Hệ thống giám sát liên lạc CNS": "Hệ thống CNS (thông tin, dẫn đường, giám sát)",
    "KTCT - VAA": "Kinh tế chính trị Mác - Lênin", "KT MacLenin": "Kinh tế chính trị Mác - Lênin",
    "Khí Động Học 1": "Khí động lực học", "Khí động lực học cơ bản": "Khí động lực học",
    "Kĩ Thuật Lập Trình": "Kỹ thuật lập trình", "Kĩ Thuật Điện": "Kỹ thuật điện",
    "Kĩ Thuật Điện Tử": "Kỹ thuật điện tử", "Marketting hàng không": "Marketing hàng không",
    "Nghiên Cứu Khoa Học": "Phương pháp nghiên cứu khoa học",
    "PP Nghiên Cứu Khoa Học": "Phương pháp nghiên cứu khoa học",
    # Math, physics, chemistry, engineering
    "Toán CC 2": "Toán cao cấp 2", "Toán Cao Cấp C2": "Toán cao cấp 2", "Toán CC C1": "Toán cao cấp 1",
    "toán cao cấp A1": "Toán cao cấp 1", "Toán PTR SAI PHÂN": "Phương trình sai phân",
    "Toán rời rạc": "Toán rời rạc", "Cấu Trúc Rời Rạc": "Toán rời rạc", "Đại Số - TT": "Đại số tuyến tính",
    "Xác Suất Thông Kê": "Xác suất thống kê", "Lý ĐC": "Vật lý đại cương", "Kĩ thuật số": "Kỹ thuật số",
    "Điện Tử Số": "Kỹ thuật số", "TLHDC": "Tâm lý học đại cương", "VHDGVN": "Văn học Việt Nam và văn học dân gian",
    # Computer science
    "HQTCSDL": "Hệ quản trị cơ sở dữ liệu", "PyThon": "Lập trình Python", "Lập Trình SCRATCH": "Lập trình Scratch",
    "Tin 1": "Tin học cơ bản",
    # Law, politics
    "LLNN VÀ PL": "Lý luận nhà nước và pháp luật", "Lý luận nhà nước pháp luật": "Lý luận nhà nước và pháp luật",
    "Lý Luận Chung Về Nhà Nước": "Lý luận nhà nước và pháp luật", "Luật KDBDS": "Luật kinh doanh bất động sản",
    "Luật TMQT": "Luật thương mại quốc tế", "PLDC": "Pháp luật đại cương", "PLVNDC": "Pháp luật đại cương",
    "Pháp luật học": "Pháp luật đại cương", "LS ĐẢNG": "Lịch sử Đảng Cộng sản Việt Nam",
    "LS Văn Minh TG": "Lịch sử văn minh thế giới", "Triết MAC LENIN": "Triết học Mác - Lênin",
    "Tư Tưởng Hồ Chí Minh": "Tư tưởng Hồ Chí Minh", "Xã hội học PL": "Xã hội học pháp luật",
    "QPAN": "Giáo dục quốc phòng và an ninh", "GDQPAN": "Giáo dục quốc phòng và an ninh",
    "Công Tác QPAN": "Giáo dục quốc phòng và an ninh", "GDH": "Giáo dục học", "Đại Cương Công Đoàn": "Đại cương công đoàn",
    # Economics, management
    "KTQT": "Kinh tế quốc tế", "GD TM Quốc Tế": "Giao dịch thương mại quốc tế",
    "Kinh Tế Học ĐC": "Kinh tế học đại cương", "Kinh Tế Học": "Kinh tế học đại cương",
    "Vi Mô - VIMARU": "Kinh tế vi mô", "Kinh Tế Vi Mô": "Kinh tế vi mô", "Kinh Tế Vĩ Mô": "Kinh tế vĩ mô",
    "Kiểm Toán": "Kiểm toán căn bản", "kế toán quản trị 1": "Kế toán quản trị", "Nguyên Lí Kế Toán": "Nguyên lý kế toán",
    "Nguyên Lí Marketing": "Marketing căn bản", "Marketing Cơ Bản": "Marketing căn bản",
    "Quản Trị MKT": "Quản trị marketing", "Truyền thông mar tích hợp": "Truyền thông marketing tích hợp",
    "Nguyên lý thống kê kinh tế": "Nguyên lý thống kê", "Logistic và QLCCU": "Logistics và quản lý chuỗi cung ứng",
    "Quản Trị Logistic": "Quản trị logistics", "Phân Tích HD Kinh Doanh": "Phân tích hoạt động kinh doanh",
    "Phân Tích TCDN": "Phân tích tài chính doanh nghiệp", "Phân Tích Tài Chính": "Phân tích tài chính doanh nghiệp",
    "Phân Tích Đầu Tư Chứng KHoán": "Phân tích đầu tư chứng khoán", "QHCH": "Quan hệ công chúng",
    "TN XH của DN": "Trách nhiệm xã hội của doanh nghiệp", "TNXH": "Trách nhiệm xã hội của doanh nghiệp",
    "Tổng quan quản trị nhân lực": "Quản trị nhân lực", "Tổng Quan Quản Trị học": "Quản trị học",
    "Quản trị học - TA": "Quản trị học", "Tổng Quan DL": "Tổng quan du lịch", "Hoạt Động kinh doanh ngân hàng": "Ngân hàng thương mại",
    "Nghiệp vụ hướng dẫn du lịch (TOU364)": "Nghiệp vụ hướng dẫn du lịch", "Đạo Đức NN": "Đạo đức nghề nghiệp",
    "Kĩ Năng Giao Tiếp": "Kỹ năng giao tiếp", "Kĩ Năng Soạn Thảo Hợp Đồng": "Kỹ năng soạn thảo hợp đồng",
    "Fiata": "Fiata (giao nhận vận tải)", "Asean": "ASEAN",
    # Languages, social sciences
    "TA": "Kinh tế học (tài liệu tiếng Anh)", "Tiếng anh 4": "Tiếng Anh", "TA Thương Mại": "Tiếng Anh thương mại",
    "Tiếng anh chuyên ngành quản trị kinh doanh": "Tiếng Anh chuyên ngành quản trị kinh doanh",
    "Cơ sở văn hóa": "Cơ sở văn hóa Việt Nam", "Văn Hiến Việt Nam": "Văn hiến Việt Nam",
    "Dùng Từ Viết Câu Soạn Thảo Văn Bản": "Soạn thảo văn bản", "Tâm LÝ Giáo Dục": "Tâm lý giáo dục",
    "Tiếng Việt Thực Hành": "Tiếng Việt thực hành",
}
NAMES = {unicodedata.normalize("NFC", k): v for k, v in NAMES.items()}


def subject_of(drive_path):
    parts = [" ".join(unicodedata.normalize("NFC", p).split()) for p in drive_path.split("/")]
    name = parts[1] if parts[0].startswith("1. H") and len(parts) > 2 else parts[0]
    return NAMES.get(name) or name[:1].upper() + name[1:].lower()


def file_title(drive_path):
    """Readable file title: strip extension and download-site clutter."""
    t = unicodedata.normalize("NFC", drive_path.split("/")[-1]).strip()
    t = re.sub(r"\.(pdf|docx?|pptx?|png|jpe?g|xlsx?)$", "", t, flags=re.I)
    t = re.sub(r"^\[?studocu\.com\]?\s*-\s*|^bản sao của\s+", "", t, flags=re.I)
    t = re.sub(r"\s*\(\d+\)$", "", t)
    if re.fullmatch(r"[a-z0-9\-() ]+", t) and t.count("-") > 3:
        t = re.sub(r"-hoc-vien-hang-khong.*$|-hang-khong-dan-dung-hoc.*$|-\d{5,}.*$", "", t).replace("-", " ").capitalize()
    return " ".join(t.split())[:110]
