"""Tải toàn bộ tài liệu trong data/drive_list.json về data/raw/<môn>/, ghi data/sources.json.

Chạy lại thì bỏ qua file đã tải. File lỗi được liệt kê trong data/download_errors.json.
"""
import json
import re
import sys
import time
import unicodedata
import urllib.request
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from subjects import file_title, subject_of  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
MAX_MB = 150
BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def kind(path):
    """Nhận loại file theo nội dung vì nhiều file trên Drive không có đuôi."""
    head = path.read_bytes()[:1024]
    if b"%PDF" in head:
        return ".pdf"
    if head.startswith(b"\x89PNG"):
        return ".png"
    if head.startswith(b"\xff\xd8"):
        return ".jpg"
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        return ".ole"  # doc/ppt đời cũ
    if head.startswith(b"PK"):
        try:
            names = zipfile.ZipFile(path).namelist()
        except zipfile.BadZipFile:
            return None
        for folder, ext in (("word/", ".docx"), ("ppt/", ".pptx"), ("xl/", ".xlsx")):
            if any(n.startswith(folder) for n in names):
                return ext
        return ".zip"
    return None


def get(x):
    subject = subject_of(x["path"])
    d = ROOT / "data/raw" / subject
    d.mkdir(parents=True, exist_ok=True)
    name = unicodedata.normalize("NFC", x["path"].split("/")[-1].strip())
    name = re.sub(r"\.(pdf|png|jpe?g|docx?|pptx?)$", "", name, flags=re.I)
    base = BAD_CHARS.sub("_", name)[:90].strip(" .") + "__" + x["id"][-6:]
    rec = {"id": x["id"], "path": x["path"], "subject": subject, "title": file_title(x["path"])}
    for ext in (".pdf", ".png", ".jpg", ".docx", ".pptx", ".xlsx", ".ole", ".zip"):
        if (d / (base + ext)).exists():
            return {**rec, "file": (d / (base + ext)).relative_to(ROOT).as_posix()}, None
    if "/spreadsheets/" in x["href"]:
        return rec, "bảng tính Google"
    url = "https://drive.usercontent.google.com/download?export=download&confirm=t&id=" + x["id"]
    err = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                if r.headers.get("Content-Type", "").startswith("text/html"):
                    err = "Drive không cho tải (trả về trang web)"
                    if b"given you permission to download" in r.read():
                        return rec, "chủ file không cho tải"
                    time.sleep(3 * (attempt + 1))
                    continue
                size = int(r.headers.get("Content-Length") or 0)
                if size > MAX_MB * 1e6:
                    return rec, f"quá lớn {size / 1e6:.0f} MB"
                tmp = d / (base + ".part")
                tmp.write_bytes(r.read())
            if size and tmp.stat().st_size != size:
                err = "tải thiếu"
                tmp.unlink()
                continue
            ext = kind(tmp)
            if not ext:
                tmp.unlink()
                return rec, "định dạng lạ"
            tmp.replace(d / (base + ext))
            return {**rec, "file": (d / (base + ext)).relative_to(ROOT).as_posix()}, None
        except Exception as e:
            err = str(e)[:80]
            if "404" in err:
                break
            time.sleep(2 * (attempt + 1))
    return rec, err


def unzip(rec):
    """Bung các PDF trong file nén; mỗi PDF là một tài liệu, link vẫn trỏ về file nén trên Drive."""
    src, out = ROOT / rec["file"], []
    with zipfile.ZipFile(src) as z:
        for i in z.infolist():
            name = BAD_CHARS.sub("_", i.filename.split("/")[-1])
            if i.is_dir() or not name.lower().endswith(".pdf") or i.file_size > MAX_MB * 1e6:
                continue
            f = src.parent / f"{name[:-4][:90].strip(' .')}__z{i.CRC & 0xFFFFF:05x}.pdf"
            if not f.exists():
                f.write_bytes(z.read(i))
            out.append({**rec, "title": file_title(name), "file": f.relative_to(ROOT).as_posix()})
    return out


if __name__ == "__main__":
    items = json.loads((ROOT / "data/drive_list.json").read_text(encoding="utf-8"))["files"]
    ok, bad, t0 = [], [], time.time()
    with ThreadPoolExecutor(12) as ex:
        for i, f in enumerate(as_completed([ex.submit(get, x) for x in items]), 1):
            rec, err = f.result()
            (bad if err else ok).append({**rec, "error": err} if err else rec)
            if i % 200 == 0:
                print(f"{i}/{len(items)} lỗi {len(bad)} {time.time() - t0:.0f} giây")
    ok = [x for r in ok for x in (unzip(r) if r["file"].endswith(".zip") else [r])]
    ok.sort(key=lambda r: r["file"])
    (ROOT / "data/sources.json").write_text(json.dumps(ok, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "data/download_errors.json").write_text(json.dumps(bad, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"XONG {len(ok)}/{len(items)} file, {len({r['subject'] for r in ok})} môn, {time.time() - t0:.0f} giây")
    print("loại:", Counter(r["file"].rsplit(".", 1)[-1] for r in ok))
    print("lỗi:", Counter(r["error"] for r in bad))
