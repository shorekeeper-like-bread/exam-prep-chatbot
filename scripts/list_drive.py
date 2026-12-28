import re, html, json, sys, time, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
ROOT, OUT = sys.argv[1], sys.argv[2]
DEADLINE = time.time() + 55
def ls(fid):
    u = f"https://drive.google.com/embeddedfolderview?id={fid}#list"
    for i in range(3):
        try:
            t = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=12).read().decode("utf-8", "replace")
            break
        except Exception as e:
            err = e; time.sleep(1 + i)
    else:
        raise err
    out = []
    for m in re.finditer(r'<div class="flip-entry" id="entry-([\w-]+)".*?<a href="([^"]+)".*?<div class="flip-entry-title">(.*?)</div>', t, re.S):
        out.append((m[1], html.unescape(m[2]), html.unescape(m[3])))
    return out
files, errors, seen, folders = [], [], {ROOT}, 0
with ThreadPoolExecutor(8) as ex:
    pend = {ex.submit(ls, ROOT): ""}
    while pend and time.time() < DEADLINE:
        done, _ = wait(pend, timeout=5, return_when=FIRST_COMPLETED)
        for f in done:
            p = pend.pop(f); folders += 1
            try: items = f.result()
            except Exception as e: errors.append((p, str(e))); continue
            for i, href, name in items:
                q = f"{p}/{name}" if p else name
                if "/folders/" in href:
                    if i not in seen: seen.add(i); pend[ex.submit(ls, i)] = q
                else: files.append({"id": i, "path": q, "href": href})
    left = list(pend.values())
    for f in pend: f.cancel()
json.dump({"files": files, "errors": errors, "unscanned": left}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
sys.stdout.reconfigure(encoding="utf-8")
def ext(p):
    m = re.search(r"\.([A-Za-z0-9]{1,5})$", p); return m[1].lower() if m else "(none)"
print("folders", folders, "files", len(files), "errors", len(errors), "unscanned", len(left))
print("ext", Counter(ext(f["path"]) for f in files).most_common(25))
print("\nTOP FOLDERS")
for k, v in Counter(f["path"].split("/")[0] for f in files).most_common(): print(v, k)
kw = re.compile(r"đề cương|de cuong|decuong|cuối kỳ|cuối kì|cuoi ky|ôn tập|on tap|ôn thi", re.I)
hit = [f["path"] for f in files if kw.search(__import__("unicodedata").normalize("NFC", f["path"]))]
print("\nMATCH study guides/finals/exam prep:", len(hit)); print("\n".join(hit[:150]))
print("\nERR", errors[:5]); print("LEFT", left[:10])
