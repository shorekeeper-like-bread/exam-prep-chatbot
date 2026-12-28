"""Wait for the tunnel to open, then write the temporary link (with access code if set) to TEMP-LINK.txt. Called by OPEN-TEMP-LINK.bat."""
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
        link = found[-1] + (f"/#code={code}" if code else "")
        (ROOT / "TEMP-LINK.txt").write_text(f"{link}\n\nSend the line above to users so they can open it directly without typing the code.\nThe link changes each time you reopen it.\n", encoding="utf-8-sig")
        print(f"\n\n  TEMP LINK (also saved in TEMP-LINK.txt):\n  {link}\n")
        break
    time.sleep(1)
