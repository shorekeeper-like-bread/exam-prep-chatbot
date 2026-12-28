"""Đo số kết nối mở cùng lúc mà link Tailscale cho phép (từ một máy). A: giữ mở 60; B: mở rồi đóng ngay 200. Dấu . là vào được, X là bị ngắt."""
import asyncio, socket, ssl, time
from pathlib import Path
H=(Path(__file__).resolve().parent.parent/"LINK-MOI.txt").read_text(encoding="utf-8-sig").split()[0].split("//")[1].strip("/"); ctx=ssl.create_default_context(); IP=socket.gethostbyname(H)
async def conn():
    try:
        r,w=await asyncio.wait_for(asyncio.open_connection(IP,443),10); await asyncio.wait_for(w.start_tls(ctx,server_hostname=H),10); return w
    except Exception as e: return None
def runs(o):  # chuoi ket qua gon
    s="".join("." if x else "X" for x in o); return s
async def main():
    # A: giu mo, 3 ket noi/giay
    held=[]; t=time.time()
    async def h(): held.append(await conn())
    ts=[]
    for _ in range(60): ts.append(asyncio.create_task(h())); await asyncio.sleep(.33)
    await asyncio.gather(*ts); print("A giu mo 60:",runs(held),f"{time.time()-t:.0f}s",flush=True)
    for w in held: w and w.close()
    await asyncio.sleep(3)
    o=[bool(await conn()) for _ in range(4)]; print("  sau khi dong het:",runs(o),flush=True)
    await asyncio.sleep(8)
    # B: mo roi dong ngay, 8/giay
    res=[]; t=time.time()
    async def b():
        w=await conn(); res.append(w); w and w.close()
    ts=[]
    for _ in range(200): ts.append(asyncio.create_task(b())); await asyncio.sleep(.125)
    await asyncio.gather(*ts); print("B mo-dong ngay 200:",runs(res),f"{time.time()-t:.0f}s",flush=True)
    for k in range(6):
        await asyncio.sleep(3); w=await conn(); print("  +",(k+1)*3,"s:","duoc" if w else "hong",flush=True); w and w.close()
asyncio.run(main())
