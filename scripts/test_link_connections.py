"""Measure how many concurrent connections a Tailscale link allows from one machine. A: hold 60 open; B: open and close 200 immediately. '.' = connected, 'X' = dropped."""
import asyncio, socket, ssl, time
from pathlib import Path
H=(Path(__file__).resolve().parent.parent/"PUBLIC-LINK.txt").read_text(encoding="utf-8-sig").split()[0].split("//")[1].strip("/"); ctx=ssl.create_default_context(); IP=socket.gethostbyname(H)
async def conn():
    try:
        r,w=await asyncio.wait_for(asyncio.open_connection(IP,443),10); await asyncio.wait_for(w.start_tls(ctx,server_hostname=H),10); return w
    except Exception as e: return None
def runs(o):  # compact result string
    s="".join("." if x else "X" for x in o); return s
async def main():
    # A: hold open, 3 connections/s
    held=[]; t=time.time()
    async def h(): held.append(await conn())
    ts=[]
    for _ in range(60): ts.append(asyncio.create_task(h())); await asyncio.sleep(.33)
    await asyncio.gather(*ts); print("A hold open 60:",runs(held),f"{time.time()-t:.0f}s",flush=True)
    for w in held: w and w.close()
    await asyncio.sleep(3)
    o=[bool(await conn()) for _ in range(4)]; print("  after closing all:",runs(o),flush=True)
    await asyncio.sleep(8)
    # B: open and close immediately, 8/s
    res=[]; t=time.time()
    async def b():
        w=await conn(); res.append(w); w and w.close()
    ts=[]
    for _ in range(200): ts.append(asyncio.create_task(b())); await asyncio.sleep(.125)
    await asyncio.gather(*ts); print("B open-close 200:",runs(res),f"{time.time()-t:.0f}s",flush=True)
    for k in range(6):
        await asyncio.sleep(3); w=await conn(); print("  +",(k+1)*3,"s:","ok" if w else "fail",flush=True); w and w.close()
asyncio.run(main())
