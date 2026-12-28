"""Máy chủ chatbot ôn thi. Chạy: .venv\\Scripts\\python -m uvicorn app.server:app --port 8000"""
import asyncio
import hmac
import json
import os
import random
import re
import threading
import time
from collections import OrderedDict, defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, PrivateAttr

from app.calc import NEED, run
from app import compose
from app.quiz import Bank, flat, options, shuffled
from app.rag import OLLAMA, Index
from app.accent import Accent
from app.sheet import ASKED, MAX_IMAGES, NO_TASK, asked, check_image, many, split
from app.stats import Stats

HERE = Path(__file__).parent
CFG = json.loads((HERE.parent / "config.json").read_text(encoding="utf-8"))
MODEL = os.environ.get("CHAT_MODEL", CFG["model"])
ROUTER = (HERE / "prompts/phan_loai.md").read_text(encoding="utf-8")
READER = (HERE / "prompts/doc_anh.md").read_text(encoding="utf-8")
MATHS = (HERE / "prompts/tinh_toan.md").read_text(encoding="utf-8")
CHOOSER = (HERE / "prompts/chon_dap_an.md").read_text(encoding="utf-8")
ANSWER = (HERE / "prompts/tra_loi.md").read_text(encoding="utf-8")
WEAK = 0.45  # dưới mức này coi như đề cương không có nội dung liên quan
PER_MINUTE = 10  # mỗi người
PER_NETWORK = 90  # mỗi địa chỉ mạng: cả lớp dùng chung Wi-Fi trường thì ra internet bằng một địa chỉ
MAX_WAITING = 100  # đông hơn thì mời quay lại sau; người thứ 100 chờ khoảng 7 phút
PER_MIN_ALL = 14  # số câu cả trang trả lời được mỗi phút, để ước lượng thời gian chờ
FULL = "Đang có quá đông bạn hỏi cùng lúc. Bạn quay lại sau vài phút nhé, trong lúc chờ có thể vào Luyện đề hoặc mở Đề cương trắc nghiệm, hai phần đó không phải chờ."
CROWD = 4  # từ mức này tạm không nhận "Nghĩ kỹ hơn"
MAX_BODY = 9_000_000
MAX_MEMO = 3000  # số câu trả lời giữ lại trong bộ nhớ, khoảng 30 MB
REPORTS = HERE.parent / "data/bao_sai.jsonl"
MAX_THINK = 3  # nghĩ kỹ mất 1 đến 2 phút mỗi câu và giữ GPU của mọi người
THINK_WORDS = re.compile(r"(suy )?nghĩ (thật |cho )?kỹ", re.I)
MAX_PARTS = 12  # số câu trả lời trong một lượt, khoảng một phút
SOLVE = "Giải giúp mình bài trong ảnh."
# câu nằm trong tờ đề nhiều câu thì trả lời gọn, thay hẳn mục "Mở rộng" vì chỉ dặn thêm ở cuối thì model vẫn viết
DRAFT = ("Bạn là gia sư giỏi mọi môn đại học. Giải câu hỏi của sinh viên bằng tiếng Việt: chính xác, ngắn gọn, từng bước, kiểm tra lại một lần, "
         "nêu đáp số hoặc kết luận ở cuối. Các đoạn tài liệu kèm theo chỉ để tham khảo, có đoạn không liên quan. Không cần trau chuốt câu chữ.")
BRIEF = re.sub(r"(?m)^2\. .*$", "2. Đây là một câu trong tờ đề nhiều câu, tiêu đề câu đã có sẵn. Dòng đầu là đáp án in đậm (trắc nghiệm thì ghi chữ cái "
               "kèm nội dung), sau đó giải thích 1 đến 3 câu; bài tính toán thì ghi các bước. Dừng ở đó, không viết phần Mở rộng.", ANSWER, count=1
               ).replace("Viết xong phần Mở rộng là kết thúc, không thêm lời mời hỏi tiếp.", "Không thêm lời mời hỏi tiếp.")
# câu lý thuyết thì bỏ phần dặn về trắc nghiệm, vì model hay chép theo thành dòng "ĐÁP ÁN: B" vô nghĩa
LESSON = re.sub(r"Hai đoạn dưới đây chỉ dành cho câu trắc nghiệm.*?(?=Câu hỏi gửi bằng ảnh)", "", ANSWER, count=1, flags=re.S)
assert "ĐÁP ÁN" not in LESSON and len(LESSON) > 2000
QUIZ_WORDS = re.compile(r"trắc nghiệm|đáp án|chọn (câu|ý|phương án)", re.I)
PICKED = re.compile(r"\(Đề ghi đáp án (\w{1,5}), mình đã chọn (\w{1,5})\)")  # do teachButton trong index.html ghi
EXPLAIN = re.compile(r"(Mình chọn \w mà bị sai, giảng|Giảng) giúp mình câu này( \(đề ghi đáp án \w\))?:\n")  # do explain trong index.html ghi
FIGURE = re.compile(r"\[Hình|\[không rõ|hình (vẽ|bên|sau|dưới|trên)|sơ đồ|đồ thị|biểu đồ|mạch (điện )?(sau|bên|dưới|trên)|figure|diagram", re.I)
MATH = re.compile(r"\$\$.+?\$\$|\$[^$\n]+\$|\\\[.+?\\\]|\\\(.+?\\\)", re.S)  # [0,1] trong công thức không phải số nguồn

REPLY = {
    "gay_hai": "Mình không hướng dẫn việc tấn công, xâm nhập hay gây hại cho người khác. "
               "Nếu bạn muốn học về cách phòng chống hoặc khái niệm liên quan thì mình giải thích được.",
    "ngoai_le": "Mình chỉ hỗ trợ việc học thôi. Bạn thử hỏi về nội dung trong đề cương nhé, "
                "ví dụ: \"ICAO có những chức năng gì?\"",
    "khong_de": "Mình không thấy đề bài hay nội dung bài học trong ảnh này. Bạn thử chụp thẳng, đủ sáng và rõ chữ rồi gửi lại nhé.",
    "chao_hoi": "Chào bạn! Mình là trợ lý ôn thi, trả lời dựa trên đề cương của {mon} môn học. Bạn có thể chọn môn ở góc trên để mình tìm đúng tài liệu hơn. "
                "Bạn có thể hỏi khái niệm, gửi ảnh chụp đề, nhờ giải thích câu trắc nghiệm hoặc tóm tắt một phần bài.",
}
SCHEMA = {
    "type": "object", "required": ["loai", "truy_van"],
    "properties": {"loai": {"type": "string", "enum": ["hoc_thuat", "gay_hai", "chao_hoi", "ngoai_le"]},
                   "truy_van": {"type": "string"}},
}

@asynccontextmanager
async def warm(_):
    """Nạp sẵn hai model để người hỏi đầu tiên không phải chờ khoảng 20 giây."""
    async def load():
        try:
            await run_in_threadpool(index.search, "khởi động")
            async with httpx.AsyncClient(timeout=180) as c:
                await route(c, Ask(question="xin chào"))
        except httpx.HTTPError as e:
            print("Chưa nạp được model, kiểm tra Ollama đã bật chưa:", e)
    async def keep_stats():
        while True:
            await asyncio.sleep(20)
            try:
                await run_in_threadpool(stats.save)
            except OSError as e:
                print("Chưa ghi được số liệu thống kê:", e)
    tasks = [asyncio.create_task(load()), asyncio.create_task(keep_stats())]
    yield
    for t in tasks:
        t.cancel()
    stats.save()


app = FastAPI(lifespan=warm, docs_url=None, redoc_url=None, openapi_url=None)
index = Index()
bank = Bank()
books = compose.Books()
stats = Stats()
accent = Accent()
drafting = defaultdict(asyncio.Lock)  # mỗi môn chỉ một người nhờ AI soạn đề cương trắc nghiệm, người sau dùng luôn kết quả
gpu = asyncio.Semaphore(CFG.get("parallel", 1))  # số câu trả lời cùng lúc, phải khớp OLLAMA_NUM_PARALLEL trong CHAY-CHATBOT.bat
line_up = []  # các lượt đang chờ hoặc đang trả lời, theo thứ tự đến
hits = defaultdict(deque)
memo = OrderedDict()  # câu hỏi đứng riêng -> câu trả lời đã có, để cả lớp hỏi trùng nhau thì AI chỉ trả lời một lần; tắt máy chủ là hết
flying = {}  # câu hỏi đang được trả lời -> Event báo xong


class Msg(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=20000)  # lúc dùng mới cắt ngắn, để một tin dài không làm hỏng cả cuộc trò chuyện


class Ask(BaseModel):
    question: str = Field(default="", max_length=12000)
    images: list[str] = Field(default=[], max_length=MAX_IMAGES)
    sheet: str = Field(default="", max_length=30000)  # nội dung ảnh gần nhất, để hỏi tiếp "giải thích câu 5"
    subject: str | None = None
    think: bool = False
    make: Literal["quiz", "outline", "book"] | None = None  # bấm nút Soạn bài; nhắn bằng lời thì máy chủ tự nhận ra
    topic: str = Field(default="", max_length=200)
    n: int = Field(default=10, ge=0, le=1000)  # với book, 0 là lấy hết
    history: list[Msg] = Field(default=[], max_length=20)
    _pasted: str = PrivateAttr("")  # đề nhiều câu dán vào ô hỏi
    _hint: str = PrivateAttr("")  # câu gõ không dấu đã được thêm dấu
    _job: str = PrivateAttr("")  # máy chủ tự điền: quiz, outline, book hoặc rỗng


class Report(BaseModel):
    kind: Literal["chat", "de"]
    question: str = Field(max_length=15000)
    answer: str = Field(max_length=15000)
    note: str = Field(default="", max_length=1000)
    subject: str = Field(default="", max_length=200)
    sources: list[str] = Field(default=[], max_length=40)


class Note(str):
    """Dòng trạng thái xen giữa các mẩu câu trả lời."""


writing = threading.Lock()


def count(key, limit, cost, now):
    """Đếm lượt trong một phút gần nhất."""
    q = hits[key]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, "Bạn hỏi hơi nhanh, chờ khoảng một phút rồi thử lại nhé.")
    q.extend([now] * cost)


def address(request):
    """Địa chỉ mạng thật của người dùng. Link Tailscale tự ghi x-forwarded-for, còn cf-connecting-ip thì người gửi giả được."""
    h = request.headers
    if "tailscale-funnel-request" in h:
        return h.get("x-forwarded-for", "").split(",")[-1].strip()
    return h.get("cf-connecting-ip") or request.client.host


def who(request):
    return request.headers.get("x-user", "")[:40]


def owner(request):
    """Chủ trang: mở ngay trên máy đang chạy chatbot. Qua link thì luôn có dấu của bên chuyển tiếp nên không lọt vào đây."""
    h = request.headers
    return (request.client.host in ("127.0.0.1", "::1") and h.get("host", "").rsplit(":", 1)[0] in ("localhost", "127.0.0.1")
            and not any(k in h for k in ("x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "forwarded", "cf-connecting-ip", "cf-ray", "tailscale-funnel-request")))


def check(request: Request, cost=1):
    now, ip = time.time(), address(request)
    if len(hits) > 5000:
        for k in [k for k, q in hits.items() if not q or now - q[-1] > 60]:
            del hits[k]
    # access_code để trống trong config.json là mở cho mọi người, không hỏi mã
    if CFG["access_code"] and not hmac.compare_digest(request.headers.get("x-code", "").encode(), CFG["access_code"].encode()):
        count(("sai", ip), 20, 1, now)  # chặn dò mã
        raise HTTPException(401, "Mã truy cập chưa đúng.")
    # mã người dùng do trình duyệt tự đặt nên có thể giả, vì vậy vẫn có mức trần theo mạng
    count((ip, who(request)), PER_MINUTE, cost, now)
    count(ip, PER_NETWORK, cost, now)


def place(seat):
    n = line_up.index(seat)
    wait = f"khoảng {round(n / PER_MIN_ALL) or 1} phút nữa tới lượt bạn" if n >= 10 else "chờ chút nhé"
    return line(type="status", text=f"Đang có {n} bạn hỏi trước, {wait}…")


def same(ask):
    """Khoá để dùng chung câu trả lời. Có ảnh hoặc đang hỏi tiếp thì câu trả lời tuỳ người, không dùng chung."""
    if ask.images or ask.sheet or ask.history or ask.think or ask._job:
        return None
    return ask.subject or "", " ".join(ask.question.casefold().split()).rstrip("?!. ")


async def alive(ask):
    """Chuyển tiếp câu trả lời; lúc im lặng thì báo lại vị trí chờ, vì Cloudflare ngắt kết nối im quá 100 giây."""
    out, seat, key, keep = asyncio.Queue(), object(), same(ask), []
    while key:
        if key in memo:
            memo.move_to_end(key)
            yield memo[key]
            return
        if key not in flying:
            break
        yield line(type="status", text="Có bạn khác vừa hỏi đúng câu này, xong là bạn có luôn…")
        try:
            await asyncio.wait_for(flying[key].wait(), 6)
        except asyncio.TimeoutError:
            pass

    async def work():
        try:
            async for ln in answer(ask):
                out.put_nowait(ln)
                if not ln.startswith('{"type": "status"'):
                    keep.append(ln)
            if key and keep and keep[-1].startswith('{"type": "done"') and not any(x.startswith('{"type": "error"') for x in keep):
                memo[key] = "".join(keep)
                if len(memo) > MAX_MEMO:
                    memo.popitem(last=False)
        except Exception as e:
            print("Lỗi khi trả lời:", repr(e))
            out.put_nowait(line(type="error", text="Có lỗi khi trả lời, bạn thử lại nhé."))
        finally:
            out.put_nowait(None)
    if len(line_up) >= MAX_WAITING and ask._job != "book":  # nhiều người vào đúng một lúc thì lần kiểm tra ở chat() chưa kịp thấy nhau
        yield line(type="error", text=FULL)
        return
    line_up.append(seat)
    if key:
        flying[key] = asyncio.Event()
    task = None
    try:
        queued = gpu.locked() and ask._job != "book"
        if queued:
            yield place(seat)
        task = asyncio.create_task(work())
        while True:
            try:
                ln = await asyncio.wait_for(out.get(), 6)
            except asyncio.TimeoutError:
                yield place(seat) if queued and line_up.index(seat) else line(type="ping")
                continue
            last = ln is None
            while not last and not out.empty():  # gộp các dòng đã có sẵn, đề cương vài trăm câu gửi một lần thay vì từng câu
                more = out.get_nowait()
                last = more is None
                ln += more or ""
            if ln:
                queued = False
                yield ln
            if last:
                return
    finally:
        line_up.remove(seat)
        if key:
            flying.pop(key).set()  # người này đóng trang giữa chừng thì một người đang chờ cùng câu sẽ hỏi lại AI
        if task:
            task.cancel()


async def counted(ask, user):
    """Như alive, thêm phần đếm cho trang thống kê: môn được hỏi, thời gian chờ tới chữ đầu tiên."""
    t0, first, end, queue = time.time(), None, None, len(line_up)
    try:
        async for ln in alive(ask):
            if first is None and ('"type": "token"' in ln or '"type": "quiz"' in ln):
                first = time.time() - t0
            last = ln.rstrip().rsplit("\n", 1)[-1]
            if last.startswith(('{"type": "done"', '{"type": "error"')):
                end = json.loads(last)
            yield ln
    finally:
        if first is not None:
            stats.waited(user, first, queue)
        if end is None:
            if first is None:
                stats.add(user, "bo_cho")  # đóng trang hoặc bấm Dừng khi chưa có chữ nào
        elif end["type"] == "error":
            stats.add(user, "ban" if end["text"] == FULL else "loi")
        elif end["kind"] in ("ngoai_le", "gay_hai"):
            stats.add(user, "tu_choi")
        else:
            near = ask.subject or next((x["subject"] for x in end.get("sources", [])), "")
            stats.add(user, "soan" if ask._job else "anh" if ask.images else "hoi", near)


def body(messages, **kw):
    return {"model": MODEL, "messages": messages, "think": False, "keep_alive": "30m", **kw}


async def route(client, ask, picture=""):
    talk = "\n".join(f"{'Sinh viên' if m.role == 'user' else 'Trợ lý'}: {m.content[:1500 if m.role == 'user' else 400]}" for m in ask.history[-4:])
    picture = f"\n<noi_dung_anh>\n{picture[:3000]}\n</noi_dung_anh>" if picture else ""
    hint = f"\n(Tin nhắn gõ không dấu, máy đoán là: {ask._hint})" if ask._hint else ""
    msg = f"<hoi_thoai>\n{talk}\n</hoi_thoai>\n<tin_nhan>\n{(ask.question or SOLVE)[:4000]}{hint}{picture}\n</tin_nhan>"
    text = await compose.whole(client, body(
        [{"role": "system", "content": ROUTER}, {"role": "user", "content": msg}],
        stream=False, format=SCHEMA, options={**compose.GPU, "temperature": 0, "num_predict": 300}))
    try:
        d = json.loads(text)
        return d["loai"], d["truy_van"].strip() or ask.question
    except (ValueError, KeyError):
        return "hoc_thuat", ask.question  # JSON bị cắt vì câu quá dài; prompt trả lời vẫn có quy tắc từ chối


def key_note(found, start=0):
    """Báo cho model đáp án tài liệu đã đánh dấu, theo đúng chữ cái trong đề của người dùng."""
    if not found:
        return ""
    rows = [f"- {f['letter'] + '. ' if f['letter'] else ''}{f['item']['options'][f['item']['answer']]} [{i}]"
            f" ({len(f['files'])} tài liệu ghi)" for i, f in enumerate(found, start + 1)]
    return ("\n\n<dap_an_trong_tai_lieu>\n" + "\n".join(rows) + "\n</dap_an_trong_tai_lieu>\n"
            + ("Các tài liệu ghi khác nhau: nêu từng đáp án kèm số đoạn và khuyên hỏi lại giảng viên." if len(found) > 1
               else "Nêu đúng đáp án trên rồi giải thích."))


def line(**kw):
    return json.dumps(kw, ensure_ascii=False) + "\n"


async def generate(client, msgs, think=False, **options):
    # model mặc định phạt lặp chữ 1.5, làm sai chữ số khi tính và khi chép đề
    options = {**compose.GPU, "presence_penalty": 0, **options}
    async with client.stream("POST", f"{OLLAMA}/api/chat", json={**body(msgs, stream=True, options=options), "think": think}) as r:
        r.raise_for_status()
        n, t0 = 0, time.time()
        async for ln in r.aiter_lines():
            m = json.loads(ln).get("message", {})
            if m.get("content"):
                yield m["content"]
            elif m.get("thinking"):
                n += 1
                if n % 60 == 1:
                    yield Note(f"Đang nghĩ kỹ, thường mất 1 đến 2 phút, đã {time.time() - t0:.0f} giây…")


async def compute(client, text, image):
    """Nhờ model lập phép tính rồi để máy tính ra số, vì model 9B nhẩm hay sai."""
    msg = {"role": "user", "content": f"Đề: {text[:3000]}", **({"images": [image]} if image else {})}
    script = ""
    async for t in generate(client, [{"role": "system", "content": MATHS}, msg], temperature=0, num_predict=600, stop=["\nĐề:", "\n\n\n"]):
        script += t
        if script.lstrip().startswith("KHÔNG"):
            return ""
    rows = await run_in_threadpool(run, script)
    return ("\n\n<ket_qua_tinh>\n" + "\n".join(rows) + f"\n</ket_qua_tinh>\nĐáp số phải khớp với dòng cuối: {rows[-1].split(' = ')[0]} = {rows[-1].split(' = ')[-1]}") if any(not re.fullmatch(r"\w+ = -?[\d.]+", x) for x in rows) or "he_pt" in script else ""


async def choose(client, text, ctx="", sums="", image=None):
    """Câu trắc nghiệm tài liệu không ghi đáp án: chốt một chữ cái trước rồi mới giảng. Trả về (chữ cái, căn cứ), rỗng nếu không ra."""
    letters = sorted(options(text))
    schema = {"type": "object", "required": ["suy_luan", "dap_an"], "properties": {
        "suy_luan": {"type": "string", "maxLength": 420}, "dap_an": {"type": "string", "enum": letters}}}
    msg = (f"<tai_lieu>\n{ctx}\n</tai_lieu>\n\n" if ctx else "") + f"Câu hỏi:\n{text[:3000]}{sums}"
    got = await compose.whole(client, body(
        [{"role": "system", "content": CHOOSER}, {"role": "user", "content": msg, **({"images": [image]} if image else {})}],
        stream=False, format=schema, options={**compose.GPU, "presence_penalty": 0, "temperature": 0, "num_predict": 400}))
    try:
        d = json.loads(got)
        return d["dap_an"], d["suy_luan"].strip()
    except (ValueError, KeyError):
        return "", ""


PICK_FIRST = True  # tắt trong scripts/test_khong_dap_an.py để đo cách cũ
# số đo ngày 24/12/2026, 508 câu: hai cách giải ra giống nhau đúng 78%, khác nhau đúng 45%
SURE = "⚠ Đề cương không ghi đáp án, đây là AI tự giải. Đo thử đúng khoảng 8/10 câu, bạn nhớ đối chiếu lại.\n\n"
UNSURE = "⚠ Đề cương không ghi đáp án, AI đang phân vân giữa **{}** và **{}**. Những câu thế này AI sai hơn một nửa, bạn nên hỏi lại giảng viên.\n\n"
TASK = re.compile(r"(hãy|tính|nêu|trình bày|phân tích|chứng minh|xác định|vẽ|lập|so sánh|giải thích|cho biết|định khoản|viết|tìm|giải|nhận xét|đánh giá|liệt kê|kể tên)\b", re.I)


AGAIN = re.compile(r"^\W*đáp án(?: đúng)?(?: là)?\W*[A-D]\b[\s*.:)]*", re.I)


def unrepeat(start, option):
    """Bỏ dòng "**Đáp án: B. Canberra**." mà model chép lại ở đầu lời giảng; lời giảng nối ngay sau đó thì giữ nguyên."""
    m = AGAIN.match(start)
    if not m:
        return start
    rest = start[m.end():]
    same = re.match(re.escape(option.strip().rstrip(".")) + r"(?=\s*[*.\n]|\s*$)[*.\s]*", rest, re.I) if option.strip() else None
    if same:
        return rest[same.end():]
    line = rest.split("\n")[0]
    return rest if line.count("**") % 2 == 0 else rest.replace("**", "", 1)  # dấu in đậm mở nằm ở phần vừa bỏ


def asks_letter(text):
    """Có đúng là câu chọn A, B, C, D không: bài tự luận cũng hay chia ý a), b), c)."""
    opts = options(text)
    tasks = sum(bool(TASK.match(v)) or v.rstrip().endswith("?") for v in opts.values())
    return len(opts) >= 3 and not (tasks * 2 >= len(opts) and (re.search(r"(?m)^\s*[a-d]\s*[.)]", text) or "?" in "".join(opts.values())))


async def solve(client, ask, part, query, docs, brief):
    """Trả lời một câu. docs là danh sách nguồn chung của cả lượt, được nối thêm để số trích dẫn không trùng nhau."""
    start, text = len(docs), part["text"] if part else ask.question
    # mỗi câu được trả lời riêng; để nguyên "câu 1, 2, 3" thì model giảng lẫn cả những câu nó không thấy và bịa đáp án
    question = ASKED.sub("câu này", ask.question) if part else ask.question
    if m := PICKED.search(text):  # nút "Giảng các câu sai": nhắc lại sát câu hỏi, không thì model hay tự giải và nói nhầm phương án đã chọn
        question = f"Đề ghi đáp án {m[1]}, mình chọn {m[2]} nên bị sai. Vì sao {m[1]} đúng còn {m[2]} sai?"
    quiz = len(options(text)) >= 3
    found = bank.find(text, ask.subject)
    # chỉ gửi kèm ảnh gốc khi chữ chép lại có thể chưa đủ; tờ nhiều câu thì hạn chế hơn vì model thấy cả tờ sẽ giải lẫn câu khác
    image = ask.images[part["image"]] if part and ask.images and (FIGURE.search(text) or not brief and (not quiz or "$" in text)) else None
    hits_, best = await run_in_threadpool(index.search, query, ask.subject, quiz=quiz or bool(QUIZ_WORDS.search(ask.question)))
    room = 3 if brief or image or ask.think else 6
    docs += [{**f["item"], "ocr": False, "text": f["text"]} for f in found] + (hits_[:max(0, room - len(found))] if best >= WEAK else [])
    ctx = "\n\n".join(f"[{i}] {d['title']} ({d['subject']}, trang {d['page']})\n{d['text']}"
                      for i, d in enumerate(docs[start:], start + 1)) or "Không tìm thấy đoạn nào liên quan."
    lesson = not quiz and not found and not QUIZ_WORDS.search(ask.question)
    if lesson:
        # giấu cả dấu đáp án của câu trắc nghiệm trong đoạn trích
        ctx = re.sub(r"(?mi)^\W*(đáp án|đ/án|the correct answer is)( đúng)?( là)?\s*[:：]\s*[A-D]\b.{0,3}$", "", ctx.replace("[ĐÁP ÁN] ", "✔ "))
    sums = ""
    if not ask.think and (not found or m) and len(re.findall(r"\d+", text)) >= 2 and NEED.search(text):
        sums = await compute(client, text if part else ask.question, image)
    own, head = "", flat(re.split(r"\n\s*[Aa]\s*[.)]", text)[0])[-40:]
    here = any("[ĐÁP ÁN]" in d["text"] and head in flat(d["text"]) for d in docs[start:])  # đoạn trích có chính câu này kèm dấu đáp án thì để model đọc ở đó
    if PICK_FIRST and quiz and not found and not here and not re.search("đề ghi đáp án", text, re.I) and asks_letter(text):
        if ask.think:
            yield SURE
        else:
            # làm hai cách, có và không đọc tài liệu: ra cùng đáp án thì đáng tin hơn hẳn
            yield Note("Đề cương không ghi đáp án câu này, mình đang tự giải…")
            (a, why), (b, _) = await asyncio.gather(choose(client, text, ctx if docs[start:] else "", sums, image), choose(client, text, "", sums, image))
            if a:
                yield UNSURE.format(a, b) if b and b != a else SURE
                yield f"**Đáp án AI chọn: {a}. {options(text)[a]}**\n\n"  # máy chủ tự ghi, vì để model ghi thì có khi quên chữ cái
                yield Note("Đang viết lời giảng…")
                own = (f"\n\n<dap_an_tu_giai>\n{a}. {options(text)[a]}\nCăn cứ: {why}\n</dap_an_tu_giai>\nTài liệu không ghi đáp án câu này, bạn đã tự giải và chốt như trên. "
                       f"Dòng đáp án đã hiện sẵn cho sinh viên kèm lời nhắc đây là đáp án tự giải, nên đừng viết lại dòng đó. Vào thẳng lời giải thích vì sao {a} đúng và các phương án khác không đúng, không đổi sang phương án khác."
                       + (f" Phương án {b} dễ nhầm với {a}, nói rõ khác nhau ở đâu." if b and b != a else ""))
    msgs = [{"role": "system", "content": BRIEF if brief else LESSON if lesson else ANSWER}]
    if not brief:  # bỏ số trích dẫn cũ vì mỗi lượt đánh số lại từ đầu
        msgs += [{"role": m.role, "content": re.sub(r"\s*\[\d+\]", "", m.content)[:2000 if m.role == "user" else 1200]}
                 for m in ask.history[-2 if image or ask.think else -4:]]
    picture = f"<noi_dung_anh>\n{text[:5000]}\n</noi_dung_anh>\n\n" if part else ""
    if brief and image:
        picture += "Ảnh có nhiều câu, chỉ giải câu chép trong thẻ trên, các câu khác đã được giải riêng.\n\n"
    msgs.append({"role": "user", "content": f"<tai_lieu>\n{ctx}\n</tai_lieu>\n\n{picture}Câu hỏi: {(question or SOLVE)[:8000]}{f' (gõ không dấu, có thể là: {ask._hint})' if ask._hint and not part else ''}"
                                            f"{key_note(found, start)}{sums}{own}", **({"images": [image]} if image else {})})
    if ask.think:
        # nghĩ bằng prompt ngắn rồi mới trình bày; nghĩ bằng prompt trả lời thì model mải đếm chữ, hết hạn mức mà chưa ra đáp án
        last, draft = msgs[-1], ""
        async for t in generate(client, [{"role": "system", "content": DRAFT}, last], think=True, temperature=0.6, num_predict=4000):
            if isinstance(t, Note):
                yield t
            else:
                draft += t
        if draft.strip():
            yield Note("Đã nghĩ xong, đang viết câu trả lời…")
            last["content"] += (f"\n\n<loi_giai_nhap>\n{draft[:5000]}\n</loi_giai_nhap>\nLời giải nháp trên đã được nghĩ kỹ và kiểm tra. "
                                "Trình bày lại cho sinh viên theo đúng kết quả của nó, đủ các bước, không nhắc tới bản nháp.")
        else:
            yield Note("Bài này nghĩ quá dài, mình trả lời theo cách thường…")
    said = options(text)[a] if own else ""
    start_ = "" if own else None  # dòng đáp án đã hiện rồi thì bỏ dòng "Đáp án: B." model hay chép lại
    async for t in generate(client, msgs, temperature=0.2, num_predict=700 if brief else 1300 if image else 1100):
        if start_ is not None:
            start_ += t
            if len(start_) < 45 + len(said):
                continue
            t, start_ = unrepeat(start_, said), None
        yield t
    if start_:
        yield unrepeat(start_, said)


def cited(docs, full, subject):
    """Các nguồn được nhắc tới trong câu trả lời."""
    used = {int(n) for g in re.findall(r"\[([\d,\s]+)\]", MATH.sub("", full)) for n in re.findall(r"\d+", g)}
    return [{"n": i, "title": d["title"], "subject": subject or d["subject"], "page": d["page"], "ocr": d["ocr"],
             "excerpt": d["text"].replace("[ĐÁP ÁN] ", "✔ "),
             "url": f"https://drive.google.com/file/d/{d['drive_id']}/view"} for i, d in enumerate(docs, 1) if i in used]


async def make_book(client, subject, topic, n, say):
    """Đề cương trắc nghiệm của một môn: câu có sẵn đáp án chia theo phần, ít quá thì AI soạn bù rồi lưu lại cho người sau."""
    parts = await run_in_threadpool(books.about, index, subject, topic) if topic else books.parts(subject)
    ready = books.pick(parts, n)
    count, title = sum(len(v) for _, v in ready), " · ".join(x for x in (subject, topic) if x)
    lack = sum(len(v) for _, v in parts) < (books.FEW if topic else books.ENOUGH)
    bank_note = f"{count} câu lấy từ tài liệu của trường, đáp án theo đúng tài liệu ghi." if count else ""

    def head(note):
        return line(type="title", text=title, subject=subject, note=note)
    if not lack:
        yield head(bank_note)
        for part, v in ready:
            for q in v:
                yield line(type="quiz", item={**q, "part": part})
        yield line(type="done", kind="soan")
        return
    made = 0
    async with drafting[subject]:
        d = {"dan_y": [], "phan": {}} if topic else books.saved(subject)
        chunks = []
        if not d["dan_y"]:
            chunks, name = await run_in_threadpool(compose.source, index, subject, topic)
            if chunks:
                yield line(type="status", text="Đang lập dàn ý…")
                async with gpu:
                    d = {"mon": subject, "dan_y": (await compose.plan(client, MODEL, index, subject, name, chunks))[:4 if topic else 6], "phan": {}}
        if not d["dan_y"] and not count:
            yield say(f"Mình không tìm thấy phần \"{topic}\" trong tài liệu môn {subject}, nên không soạn để khỏi bịa. Bạn thử ghi tên chủ đề khác nhé." if topic else
                      f"Tài liệu môn {subject} không có đủ chữ đọc được để soạn đề cương trắc nghiệm.")
            return
        yield head(" ".join(x for x in (bank_note, "Môn này có ít câu có sẵn đáp án nên AI soạn câu từ tài liệu rồi tự soát, vẫn có thể sai." if d["dan_y"] else "") if x))
        for part, v in ready:
            for q in v:
                yield line(type="quiz", item={**q, "part": part})
        for k, part in enumerate(d["dan_y"], 1):
            if part not in d["phan"]:
                yield line(type="status", text=f"Đang soạn phần {k}/{len(d['dan_y'])}: {part}…")
                hits_, _ = await run_in_threadpool(index.search, f"{topic}: {part}" if topic else part, subject, 16)
                hits_ = sorted((c for c in hits_ if c["score"] >= WEAK and compose.usable(c)), key=lambda c: (compose.drill(c), compose.quizzy(c)))
                old, got = [q["stem"] for v in d["phan"].values() for q in v] + [q["stem"] for _, v in ready for q in v], []
                async for q in compose.make_quiz(client, MODEL, gpu, hits_, 4, part, old=old, skip=False, tries=6) if hits_ else nothing():
                    got.append(q)
                    made += 1
                    yield line(type="quiz", item={**q, "part": part})
                d["phan"][part] = got
                if not topic:
                    books.save(subject, d)
            else:
                for q in d["phan"][part]:
                    made += 1
                    yield line(type="quiz", item={**shuffled(q), "part": part})
    if not made and not count:
        yield line(type="token", text="Mình đã thử nhưng không câu nào đạt khi soát với tài liệu, nên không đưa ra. Bạn thử chủ đề rộng hơn nhé.")
    yield line(type="done", kind="soan" if made or count else "nhac")


async def nothing():
    return
    yield


async def make(client, ask):
    """Soạn trắc nghiệm hoặc đề cương từ tài liệu, trả về từng dòng cho trang web."""
    def say(text, kind="nhac"):
        return line(type="token", text=text) + line(type="done", kind=kind)
    yield line(type="status", text="Đang xem yêu cầu…")
    before = [m.content for m in ask.history if m.role == "user"]
    subject, topic = ask.subject, ask.topic.strip()
    named, near = (None, []) if ask.make else compose.subject_of(ask.question, index.subjects)
    if ask.topic or not ask.make and not (named and compose.plain(ask.question, named)):
        async with gpu:
            kind, _ = await route(client, ask)
            if kind in ("gay_hai", "ngoai_le"):
                yield say(REPLY[kind], kind)
                return
            if not ask.make:
                topic = await compose.topic_of(client, MODEL, ask.question, ask.history)
    if not ask.make:
        if not named and not subject and before:
            named, _ = compose.subject_of(before[-1], index.subjects)
        if not named and not subject and near:
            yield say(f"Có {len(near)} môn khớp với tên bạn ghi: {', '.join(near[:8])}. Bạn nhắn lại đúng tên môn, hoặc chọn môn ở góc trên nhé.")
            return
        subject = named or subject
    if subject and flat(topic) in (flat(subject), "mon" + flat(subject)):
        topic = ""
    if not subject and (not topic or re.fullmatch(r"(?i)(chương|chuong|phần|bài)\s*\w+", topic)):
        yield say("Bạn cho mình biết môn nào nhé, ví dụ \"soạn 10 câu trắc nghiệm môn Thuế\" hoặc \"soạn đề cương chương 2 môn Marketing căn bản\".")
        return
    yield line(type="status", text="Đang tìm trong tài liệu…")
    if ask._job == "book":
        if not subject:
            yield say("Đề cương trắc nghiệm soạn theo từng môn. Bạn cho mình biết môn nào nhé, ví dụ \"soạn đề cương trắc nghiệm môn Thuế\".")
            return
        if drafting[subject].locked():
            yield line(type="status", text="Có bạn khác đang soạn đúng môn này, chờ xong là bạn có luôn…")
        async for ln in make_book(client, subject, topic, ask.n, say):
            yield ln
        return
    asked_for = topic
    chunks, topic = await run_in_threadpool(compose.source, index, subject, topic)
    if not chunks:
        yield say(f"Mình không tìm thấy phần \"{asked_for or subject}\" trong tài liệu{' môn ' + subject if subject else ''}, nên không soạn để khỏi bịa. "
                  "Bạn thử ghi tên chủ đề thay cho số chương, hoặc chọn môn khác nhé.")
        return
    name = " · ".join(x for x in (subject, asked_for if asked_for == topic or not topic else f"{asked_for}: {topic}") if x)
    yield line(type="title", text=name[:1].upper() + name[1:], subject=subject or "")
    if ask._job == "quiz":
        made, old = 0, [x for m in ask.history if m.role == "assistant" for x in re.findall(r"(?m)^Câu \d+\. (.+)", m.content)]
        yield line(type="status", text=f"Đang soạn câu 1/{ask.n}…")
        async for q in compose.make_quiz(client, MODEL, gpu, chunks, ask.n, topic, old=old):
            made += 1
            yield line(type="quiz", item=q)
            if made < ask.n:
                yield line(type="status", text=f"Đang soạn câu {made + 1}/{ask.n}…")
        if made < ask.n:
            yield line(type="token", text=f"Mình chỉ soạn được {made}/{ask.n} câu có căn cứ rõ trong tài liệu, các câu còn lại không đạt khi soát nên đã bỏ." if made else
                       "Mình đã thử nhưng không câu nào đạt khi soát với tài liệu, nên không đưa ra. Bạn thử chủ đề rộng hơn nhé.")
        yield line(type="done", kind="soan" if made else "nhac")
        return
    yield line(type="status", text="Đang lập dàn ý…")
    async with gpu:
        parts = await compose.plan(client, MODEL, index, subject, topic, chunks)
    docs, full = [], ""
    for k, part in enumerate(parts, 1):
        yield line(type="status", text=f"Đang viết mục {k}/{len(parts)}…")
        async with gpu:
            hits_, best = await run_in_threadpool(index.search, f"{topic}: {part}" if topic else part, subject, 5)
            if best < WEAK:
                continue
            start = len(docs)
            docs += hits_
            ctx = "\n\n".join(f"[{i}] {d['title']} ({d['subject']}, trang {d['page']})\n{d['text'].replace('[ĐÁP ÁN] ', '✔ ')}" for i, d in enumerate(hits_, start + 1))
            head = ("\n\n" if full else "") + f"### {k}. {part}\n\n"
            full += head
            yield line(type="token", text=head)
            async for t in generate(client, [{"role": "system", "content": compose.OUTLINE}, {"role": "user", "content":
                    f"<tai_lieu>\n{ctx}\n</tai_lieu>\n\nĐề cương: {name}\nCác mục khác, sẽ viết riêng nên đừng lấn sang: {'; '.join(p for p in parts if p != part)}\n\nViết mục: {part}"}],
                    temperature=0.2, num_predict=700):
                full += t
                yield line(type="token", text=t)
    if not full:
        yield say("Tài liệu không có đủ nội dung để lập đề cương phần này. Bạn thử chủ đề rộng hơn nhé.")
        return
    yield line(type="done", kind="soan", sources=cited(docs, full, subject))


async def answer(ask):
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(180, connect=5), verify=False) as client:  # Ollama ở ngay máy này, http thường; bỏ nạp chứng chỉ vì mất 0,1 giây và chặn mọi người khác
            if ask._job:
                async for ln in make(client, ask):
                    yield ln
                return
            docs, full, texts = [], "", []
            if ask._pasted:
                yield line(type="sheet", text=ask._pasted)  # trang giữ lại để hỏi tiếp "làm tiếp câu 13 đến 20"
            async with gpu:
                for i, img in enumerate(ask.images, 1):
                    name = f"ảnh {i}/{len(ask.images)}" if len(ask.images) > 1 else "ảnh"
                    yield line(type="status", text=f"Đang đọc {name}…")
                    got, n = "", 0
                    async for t in generate(client, [{"role": "system", "content": READER}, {"role": "user", "content": "Chép lại ảnh này.", "images": [img]}],
                                            temperature=0, num_predict=3500):
                        got += t
                        if "\n" in t and (k := len(split([got]))) > max(n, 1):
                            n = k
                            yield line(type="status", text=f"Đang đọc {name}, tới câu thứ {n}…")
                    texts.append(got.strip())
                useful = [t for t in texts if not t.startswith(NO_TASK)]
                if texts:
                    yield line(type="read", text="\n\n".join(texts))
                    if not useful and not ask.question:
                        yield line(type="token", text=REPLY["khong_de"])
                        yield line(type="done", kind="ngoai_le")
                        return
                nums = asked(ask.question)
                parts = split(["" if t.startswith(NO_TASK) else t for t in texts] if useful else texts)
                # hỏi tiếp về ảnh đã gửi; tin dài hoặc bắt đầu bằng "Câu 5:" là đề mới gõ tay
                if not texts and ask.sheet and nums and len(ask.question) < 200 and not re.match(r"\s*\w+\s*\d+\s*[.:)]", ask.question):
                    parts = [p for p in split([ask.sheet]) if p["n"] in nums]
                parts = [p for p in parts if p["n"] in nums] or parts
                if len({p["n"] for p in parts}) < len(parts):  # hai ảnh cùng có "Câu 1"
                    parts = [{**p, "label": f"Ảnh {p['image'] + 1}, {p['label'].lower()}".strip(", ")} for p in parts]
                yield line(type="status", text="Đang đọc câu hỏi…")
                kind, query = await route(client, ask, "\n\n".join(f"{p['label']} {p['text']}".strip() for p in parts))
                if kind == "ngoai_le" and any(bank.find(p["text"], ask.subject) for p in parts or [{"text": ask.question}]):
                    kind = "hoc_thuat"  # câu có trong đề cương thì chắc chắn là học thuật
                if kind != "hoc_thuat":
                    yield line(type="token", text=REPLY[kind].format(mon=len(index.subjects)))
                    yield line(type="done", kind=kind)
                    return
                if ask.think and len(parts) > MAX_THINK:
                    yield line(type="token", text=f"Ảnh này có {len(parts)} câu, mà nghĩ kỹ mất 1 đến 2 phút mỗi câu. Bạn nhắn rõ tối đa {MAX_THINK} câu nhé, ví dụ \"nghĩ kỹ câu {parts[0]['n']}\".")
                    yield line(type="done", kind="nhac")
                    return
                left, parts = parts[MAX_PARTS:], parts[:MAX_PARTS] or [None]
                many = len(parts) > 1
                yield line(type="status", text="Đang tìm trong đề cương…")
                if many:
                    full = f"### {parts[0]['label'] or 'Ảnh 1'}\n\n"
                    yield line(type="token", text=full)
                async for t in solve(client, ask, parts[0], parts[0]["text"][:800] if many else query, docs, many):
                    if isinstance(t, Note):
                        yield line(type="status", text=t)
                        continue
                    full += t
                    yield line(type="token", text=t)
            for p in parts[1:]:
                head = f"\n\n### {p['label'] or 'Ảnh ' + str(p['image'] + 1)}\n\n"
                full += head
                yield line(type="token", text=head)
                async with gpu:  # nhường lượt giữa các câu để người khác không phải chờ hết cả tờ đề
                    async for t in solve(client, ask, p, p["text"][:800], docs, True):
                        if isinstance(t, Note):
                            yield line(type="status", text=t)
                            continue
                        full += t
                        yield line(type="token", text=t)
            if left:
                yield line(type="token", text=f"\n\nMỗi lượt mình làm tối đa {MAX_PARTS} câu. Bạn nhắn \"làm tiếp câu {left[0]['n']} đến {left[-1]['n']}\" để mình làm phần còn lại.")
            yield line(type="done", kind=kind, sources=cited(docs, full, ask.subject))
    except httpx.HTTPError as e:
        print("Ollama không phản hồi:", repr(e), flush=True)
        yield line(type="error", text="Máy chủ AI chưa phản hồi. Bạn thử lại sau ít phút nhé.")


@app.middleware("http")
async def limit_body(request: Request, call_next):
    """Chặn gói tin quá lớn trước khi đọc vào bộ nhớ."""
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if not size.isdigit() or int(size) > MAX_BODY:
            return JSONResponse({"detail": "Ảnh quá lớn, bạn gửi ít ảnh hơn nhé."}, 413)
    return await call_next(request)


@app.get("/")
def home():
    return FileResponse(HERE / "static/index.html", headers={"Cache-Control": "no-cache"})


@app.get("/katex.js")
def katex():
    return FileResponse(HERE / "static/katex.min.js", media_type="text/javascript", headers={"Cache-Control": "public, max-age=604800"})


@app.get("/api/info")
def info(request: Request):
    check(request)
    stats.opened(who(request))
    return {"subjects": index.subjects, "practice": {k: len(v) for k, v in sorted(bank.practice.items())}, "books": books.counts()}


def key_of(q):
    return flat(q["stem"]), flat(q["options"][q["answer"]])


# (môn, câu) -> tên phần trong đề cương trắc nghiệm, để chấm điểm theo từng phần
part_of = {(mon, *key_of(books.items[i])): p["ten"] for mon, v in books.mon.items() for p in v for i in p["cau"]}


@app.get("/api/practice")
def practice(request: Request, subject: str, n: int = 20, part: str = ""):
    check(request)
    pool = [{**q, "part": part_of.get((subject, *key_of(q)), "")} for q in bank.practice.get(subject, [])]
    if part:
        pool = [q for q in pool if q["part"] == part]
    if not pool or not 1 <= n <= 60:
        raise HTTPException(400, "Môn này chưa có đủ câu trắc nghiệm.")
    stats.add(who(request), "de", subject)
    return {"subject": subject, "items": [shuffled(q) for q in random.sample(pool, min(n, len(pool)))]}


@app.get("/thong-ke")
def stats_page(request: Request):
    if not owner(request):
        raise HTTPException(404, "Not Found")
    return FileResponse(HERE / "static/thong-ke.html", headers={"Cache-Control": "no-cache"})


@app.get("/api/thong-ke")
def stats_data(request: Request):
    if not owner(request):
        raise HTTPException(404, "Not Found")
    with stats.lock:
        days = json.loads(json.dumps(stats.days))
    return {"hom_nay": time.strftime("%Y-%m-%d"), "ngay": days, "bao_sai": sum(1 for _ in REPORTS.open("rb")) if REPORTS.exists() else 0, "suc": PER_MIN_ALL}


@app.post("/api/report")
def report(r: Report, request: Request):
    """Lưu câu trả lời sai do người dùng báo, không lưu IP hay thông tin người gửi."""
    check(request)
    said = " ".join(r.question.casefold().split()).rstrip("?!. ")
    for k in [k for k in memo if k[1] == said or r.kind == "de" and len(said) > 20 and said in k[1]]:
        del memo[k]  # bị báo sai thì lần sau trả lời lại từ đầu
    with writing:
        if REPORTS.exists() and REPORTS.stat().st_size > 30_000_000:
            raise HTTPException(507, "Hộp báo sai đã đầy, bạn nhắn cho người gửi link nhé.")
        with REPORTS.open("a", encoding="utf-8") as f:
            f.write(line(luc=time.strftime("%Y-%m-%d %H:%M"), **r.model_dump()))
    return {"ok": True}


@app.post("/api/chat")
def chat(ask: Ask, request: Request):
    ask.think = ask.think or bool(THINK_WORDS.search(ask.question)) and len(ask.question) < 200
    job = None if ask.images else (ask.make, ask.n) if ask.make else compose.want(ask.question, ask.history[-1].content if ask.history else "")
    if job:
        ask._job, ask.n = job[0], min(job[1], 1000) if job[0] == "book" else max(1, min(job[1], compose.MAX_N))
    check(request, 3 if ask.think or job else 1)
    if not job and not ask.images and not EXPLAIN.match(ask.question) and (pasted := many(ask.question)):
        nums = [p["n"] for p in split([pasted]) if p["n"]]
        ask.sheet = ask._pasted = pasted
        ask.question, ask.history = f"Giải giúp mình câu {min(nums)} đến {max(nums)}", []
    ask._hint = accent.restore(ask.question) or ""
    if EXPLAIN.match(ask.question) and not ask.images:  # câu trắc nghiệm gửi trọn cả đề, không cần cuộc trò chuyện trước đó
        ask.history, ask.sheet = [], ""
    if len(line_up) >= MAX_WAITING and ask._job != "book" and (key := same(ask)) not in memo and key not in flying:
        stats.add(who(request), "ban")
        raise HTTPException(503, FULL)
    if ask.think and len(line_up) >= CROWD:
        raise HTTPException(503, "Đang đông người nên tạm tắt \"Nghĩ kỹ hơn\". Bạn hỏi cách thường, hoặc thử lại sau vài phút nhé.")
    if ask.subject and ask.subject not in index.subjects:
        raise HTTPException(400, "Không có môn này.")
    ask.question = ask.question.strip()
    if not ask.question and not ask.images:
        raise HTTPException(400, "Bạn chưa nhập câu hỏi.")
    try:
        ask.images = [check_image(x) for x in ask.images]
    except ValueError as e:
        raise HTTPException(400, str(e))
    return StreamingResponse(counted(ask, who(request)), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"})
