"""Chờ tunnel mở xong rồi ghi link tạm (kèm mã truy cập nếu có đặt) ra LINK-TAM.txt. MO-LINK-THU.bat tự gọi."""
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8")
LOG = ROOT / "tools/tunnel.log"
for _ in range(60):
    found = re.findall(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", LOG.read_text(encoding="utf-8", errors="ignore")) if LOG.exists() else []
    if found:
        code = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))["access_code"]
        link = found[-1] + (f"/#ma={code}" if code else "")
        (ROOT / "LINK-TAM.txt").write_text(f"{link}\n\nGửi nguyên dòng trên cho người dùng, bấm vào là vào thẳng, không phải gõ mã.\nLink đổi mỗi lần mở lại.\n", encoding="utf-8-sig")
        print(f"\n\n  LINK TAM (cung nam trong LINK-TAM.txt):\n  {link}\n")
        break
    time.sleep(1)
