"""Exam-prep chatbot server. Run: .venv\\Scripts\\python -m uvicorn app.server:app --port 8000"""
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

from app import compose
from app.calc import NEED, run
from app.i18n import tr
from app.quiz import Bank, flat, options, shuffled
from app.rag import OLLAMA, Index
from app.accent import Accent
from app.sheet import ASKED, MAX_IMAGES, NO_TASK, asked, check_image, many, split
from app.stats import Stats

HERE = Path(__file__).parent
CFG = json.loads((HERE.parent / "config.json").read_text(encoding="utf-8"))
MODEL = os.environ.get("CHAT_MODEL", CFG["model"])
ROUTER = (HERE / "prompts/classify.md").read_text(encoding="utf-8")
READER = (HERE / "prompts/read_image.md").read_text(encoding="utf-8")
MATHS = (HERE / "prompts/calculate.md").read_text(encoding="utf-8")
CHOOSER = (HERE / "prompts/pick_answer.md").read_text(encoding="utf-8")
ANSWER = (HERE / "prompts/answer.md").read_text(encoding="utf-8")
WEAK = 0.45  # below this the documents are treated as having nothing on the topic
PER_MINUTE = 10  # per person
PER_NETWORK = 90  # per network address: a whole class on the school Wi-Fi reaches the internet from one address
MAX_WAITING = 100  # beyond this people are asked to come back later; number 100 waits about 7 minutes
PER_MIN_ALL = 14  # questions the whole site can answer per minute, used to estimate the wait
FULL = "Too many people are asking right now. Please come back in a few minutes. Meanwhile you can use Practice or open a Study set, those two never wait."
CROWD = 4  # from this many people on, "Think harder" is switched off
MAX_BODY = 9_000_000
MAX_MEMO = 3000  # answers kept in memory, about 30 MB
REPORTS = HERE.parent / "data/reports.jsonl"
MAX_THINK = 3  # thinking takes 1 to 2 minutes per question and holds everyone's GPU
THINK_WORDS = re.compile(r"(suy )?nghĩ (thật |cho )?kỹ|\bthink (hard|harder|carefully|it through)\b", re.I)
MAX_PARTS = 12  # questions answered in one go, about a minute
SOLVE = "Solve the exercise in the image for me."
DRAFT = ("You are a tutor who is good at every university subject. Solve the student's question in Vietnamese: accurate, short, step by step, check it once, "
         "and end with the result or conclusion. The attached passages are only for reference and some are irrelevant. The wording does not need polish.")
# one question of a longer paper gets a short answer. Rule 2 is replaced outright: with only a reminder at the end the model still writes the extra paragraph
BRIEF = re.sub(r"(?m)^2\. .*$", "2. This is one question of a longer exam paper and its heading is already on the page. The first line is the answer in bold (for multiple choice, "
               "the letter and its text), then explain in 1 to 3 sentences; for a calculation, show the steps. Stop there and do not write a Mở rộng paragraph.", ANSWER, count=1
               ).replace("Stop after the Mở rộng paragraph; do not add an invitation to ask more.", "Do not add an invitation to ask more.")
# theory questions drop the multiple-choice rules, because the model tends to copy them into a meaningless "ĐÁP ÁN: B" line
LESSON = re.sub(r"The next two paragraphs are only for multiple-choice questions.*?(?=Questions sent as an image)", "", ANSWER, count=1, flags=re.S)
assert "ĐÁP ÁN" not in LESSON and len(LESSON) > 2000
IN_ENGLISH = [("\"**Mở rộng:**\"", "\"**In plain words:**\""), ("Mở rộng paragraph", "\"In plain words\" paragraph"), ("Đề cương hiện có không nói về phần này", "The course documents do not cover this"),
              ("tài liệu không ghi sẵn đáp án, đây là suy luận", "the documents give no key here, this is my own reasoning"), ("do not write \"Đáp án\"", "do not write \"Answer\""), ("\"Đáp án là **C.", "\"The answer is **C."),
              ("write in Vietnamese, call yourself \"mình\" and the student \"bạn\".", "write in English, because this student chose English, even though the documents are in Vietnamese. "
               "Give the Vietnamese name of a key term in brackets the first time, because the exam is in Vietnamese."), ("student's question in Vietnamese", "student's question in English")]


def english(prompt):
    for a, b in IN_ENGLISH:
        prompt = prompt.replace(a, b)
    return prompt


SYSTEM = {"vi": (ANSWER, BRIEF, LESSON, DRAFT), "en": tuple(map(english, (ANSWER, BRIEF, LESSON, DRAFT)))}
QUIZ_WORDS = re.compile(r"trắc nghiệm|đáp án|chọn (câu|ý|phương án)|multiple[- ]choice|answer key|which option", re.I)
# the page writes these two lines (teachButton and explain in index.html), in the language of the page
PICKED = re.compile(r"\((?:Đề ghi đáp án|The key says) (\w{1,5}), (?:mình đã chọn|I picked) (\w{1,5})\)")
EXPLAIN = re.compile(r"((Mình chọn \w mà bị sai, giảng|Giảng) giúp mình câu này( \(đề ghi đáp án \w\))?|(I picked \w and got it wrong, explain|Explain) this question( \(the key says \w\))?):\n")
FIGURE = re.compile(r"\[Hình|\[không rõ|hình (vẽ|bên|sau|dưới|trên)|sơ đồ|đồ thị|biểu đồ|mạch (điện )?(sau|bên|dưới|trên)|figure|diagram", re.I)
MATH = re.compile(r"\$\$.+?\$\$|\$[^$\n]+\$|\\\[.+?\\\]|\\\(.+?\\\)", re.S)  # [0,1] inside a formula is not a source number

REPLY = {
    "harmful": "I don't help with attacking, breaking into or harming anyone else's systems. If you want to learn how to prevent it, or the concepts behind it, I can explain those.",
    "off_topic": "I only help with studying. Try asking about something in the course documents, for example: \"What are the functions of ICAO?\"",
    "no_task": "I can't see a question or any lesson content in this image. Try taking the photo straight on, with good light and readable text, then send it again.",
    "greeting": "Hi! I'm an exam-prep assistant and I answer from the course documents of {n} subjects. Pick a subject so that I search the right documents. "
                "You can ask about a concept, send a photo of an exam paper, or have me explain a multiple-choice question or sum up part of a course.",
}
SCHEMA = {
    "type": "object", "required": ["kind", "query"],
    "properties": {"kind": {"type": "string", "enum": ["academic", "harmful", "greeting", "off_topic"]},
                   "query": {"type": "string"}},
}

@asynccontextmanager
async def warm(_):
    """Load both models up front so the first person does not wait about 20 seconds."""
    async def load():
        try:
            await run_in_threadpool(index.search, "khởi động")
            async with httpx.AsyncClient(timeout=180) as c:
                await route(c, Ask(question="xin chào"))
        except httpx.HTTPError as e:
            print("Could not load the model, check that Ollama is running:", e)
    async def keep_stats():
        while True:
            await asyncio.sleep(20)
            try:
                await run_in_threadpool(stats.save)
            except OSError as e:
                print("Could not save the usage statistics:", e)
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
drafting = defaultdict(asyncio.Lock)  # one person per subject has the AI build a study set, the next one gets that result
gpu = asyncio.Semaphore(CFG.get("parallel", 1))  # answers at the same time, must match OLLAMA_NUM_PARALLEL in START-CHATBOT.bat
line_up = []  # requests waiting or being answered, in order of arrival
hits = defaultdict(deque)
memo = OrderedDict()  # standalone question -> finished answer, so a class asking the same thing costs one answer; gone when the server stops
flying = {}  # question being answered -> Event set when done


class Msg(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=20000)  # shortened only when used, so one long message does not break the whole conversation


class Ask(BaseModel):
    question: str = Field(default="", max_length=12000)
    images: list[str] = Field(default=[], max_length=MAX_IMAGES)
    sheet: str = Field(default="", max_length=30000)  # text of the latest image, for follow-ups such as "explain question 5"
    subject: str | None = None
    think: bool = False
    make: Literal["quiz", "outline", "book"] | None = None  # set by the Create button; a typed request is recognised by the server
    topic: str = Field(default="", max_length=200)
    n: int = Field(default=10, ge=0, le=1000)  # for book, 0 means all of them
    history: list[Msg] = Field(default=[], max_length=20)
    _pasted: str = PrivateAttr("")  # several questions pasted into the box
    _hint: str = PrivateAttr("")  # a question typed without accents, with the accents restored
    _job: str = PrivateAttr("")  # filled in by the server: quiz, outline, book or empty
    _lang: str = PrivateAttr("vi")  # language of the page, from the X-Lang header


class Report(BaseModel):
    kind: Literal["chat", "quiz"]
    question: str = Field(max_length=15000)
    answer: str = Field(max_length=15000)
    note: str = Field(default="", max_length=1000)
    subject: str = Field(default="", max_length=200)
    sources: list[str] = Field(default=[], max_length=40)


class Note(str):
    """A status line sent between pieces of the answer."""


writing = threading.Lock()


def lang_of(request):
    return "en" if request.headers.get("x-lang") == "en" else "vi"


def count(key, limit, cost, now, lang):
    """Count requests over the last minute."""
    q = hits[key]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, tr(lang, "You are asking a bit fast. Wait about a minute, then try again."))
    q.extend([now] * cost)


def address(request):
    """The user's real network address. The Tailscale link writes x-forwarded-for itself, while cf-connecting-ip can be faked by the sender."""
    h = request.headers
    if "tailscale-funnel-request" in h:
        return h.get("x-forwarded-for", "").split(",")[-1].strip()
    return h.get("cf-connecting-ip") or request.client.host


def who(request):
    return request.headers.get("x-user", "")[:40]


def owner(request):
    """The site owner: opened on the computer that runs the chatbot. Anything through a link carries the forwarder's headers, so it never gets in here."""
    h = request.headers
    return (request.client.host in ("127.0.0.1", "::1") and h.get("host", "").rsplit(":", 1)[0] in ("localhost", "127.0.0.1")
            and not any(k in h for k in ("x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "forwarded", "cf-connecting-ip", "cf-ray", "tailscale-funnel-request")))


def check(request: Request, cost=1):
    now, ip, lang = time.time(), address(request), lang_of(request)
    if len(hits) > 5000:
        for k in [k for k, q in hits.items() if not q or now - q[-1] > 60]:
            del hits[k]
    # an empty access_code in config.json means open to everyone, no code asked
    if CFG["access_code"] and not hmac.compare_digest(request.headers.get("x-code", "").encode(), CFG["access_code"].encode()):
        count(("wrong", ip), 20, 1, now, lang)  # stops people guessing the code
        raise HTTPException(401, tr(lang, "That access code is not right."))
    # the user id comes from the browser and can be faked, so there is a cap per network as well
    count((ip, who(request)), PER_MINUTE, cost, now, lang)
    count(ip, PER_NETWORK, cost, now, lang)


def place(seat, lang):
    n = line_up.index(seat)
    return line(type="status", text=tr(lang, "{n} people are ahead of you, about {m} min until your turn…", n=n, m=round(n / PER_MIN_ALL) or 1) if n >= 10 else
                tr(lang, "{n} ahead of you, just a moment…", n=n))


def same(ask):
    """Key for sharing an answer. With an image or a follow-up the answer depends on the person, so it is not shared."""
    if ask.images or ask.sheet or ask.history or ask.think or ask._job:
        return None
    return ask.subject or "", " ".join(ask.question.casefold().split()).rstrip("?!. "), ask._lang


async def alive(ask):
    """Pass the answer on; when nothing comes, repeat the place in the queue, because Cloudflare drops a connection that is silent for 100 seconds."""
    out, seat, key, keep = asyncio.Queue(), object(), same(ask), []
    while key:
        if key in memo:
            memo.move_to_end(key)
            yield memo[key]
            return
        if key not in flying:
            break
        yield line(type="status", text=tr(ask._lang, "Someone else just asked this same question, you will get the answer as soon as it is done…"))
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
            print("Error while answering:", repr(e))
            out.put_nowait(line(type="error", text=tr(ask._lang, "Something went wrong while answering. Please try again.")))
        finally:
            out.put_nowait(None)
    if len(line_up) >= MAX_WAITING and ask._job != "book":  # people arriving at the same moment pass the check in chat() before they see each other
        yield line(type="error", text=tr(ask._lang, FULL), full=True)
        return
    line_up.append(seat)
    if key:
        flying[key] = asyncio.Event()
    task = None
    try:
        queued = gpu.locked() and ask._job != "book"
        if queued:
            yield place(seat, ask._lang)
        task = asyncio.create_task(work())
        while True:
            try:
                ln = await asyncio.wait_for(out.get(), 6)
            except asyncio.TimeoutError:
                yield place(seat, ask._lang) if queued and line_up.index(seat) else line(type="ping")
                continue
            last = ln is None
            while not last and not out.empty():  # join the lines that are ready, so a study set of a few hundred questions goes out at once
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
            flying.pop(key).set()  # if this person closed the page halfway, one of those waiting for the same question asks the AI again
        if task:
            task.cancel()


async def counted(ask, user):
    """Like alive, plus the counting for the statistics page: subject asked about, time until the first word."""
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
                stats.add(user, "gave_up")  # closed the page or pressed Stop before any text came
        elif end["type"] == "error":
            stats.add(user, "busy" if end.get("full") else "error")
        elif end["kind"] in ("off_topic", "harmful"):
            stats.add(user, "refused")
        else:
            near = ask.subject or next((x["subject"] for x in end.get("sources", [])), "")
            stats.add(user, "make" if ask._job else "image" if ask.images else "ask", near)


def body(messages, **kw):
    return {"model": MODEL, "messages": messages, "think": False, "keep_alive": "30m", **kw}


async def route(client, ask, picture=""):
    talk = "\n".join(f"{'Student' if m.role == 'user' else 'Assistant'}: {m.content[:1500 if m.role == 'user' else 400]}" for m in ask.history[-4:])
    picture = f"\n<image_text>\n{picture[:3000]}\n</image_text>" if picture else ""
    hint = f"\n(Typed without accents, a program guesses it means: {ask._hint})" if ask._hint else ""
    msg = f"<conversation>\n{talk}\n</conversation>\n<message>\n{(ask.question or tr(ask._lang, SOLVE))[:4000]}{hint}{picture}\n</message>"
    text = await compose.whole(client, body(
        [{"role": "system", "content": ROUTER}, {"role": "user", "content": msg}],
        stream=False, format=SCHEMA, options={**compose.GPU, "temperature": 0, "num_predict": 300}))
    try:
        d = json.loads(text)
        return d["kind"], d["query"].strip() or ask.question
    except (ValueError, KeyError):
        return "academic", ask.question  # JSON cut short by a very long question; the answer prompt still has its own refusal rules


def key_note(found, start=0):
    """Tell the model which answer the documents mark, using the letters of the user's own question."""
    if not found:
        return ""
    rows = [f"- {f['letter'] + '. ' if f['letter'] else ''}{f['item']['options'][f['item']['answer']]} [{i}]"
            f" (given by {len(f['files'])} documents)" for i, f in enumerate(found, start + 1)]
    return ("\n\n<key_from_documents>\n" + "\n".join(rows) + "\n</key_from_documents>\n"
            + ("The documents disagree: give each answer with its passage number and advise asking the lecturer." if len(found) > 1
               else "Your first sentence names this answer in bold exactly as written above, including its letter if it has one, with the passage number. Then explain it."))


def line(**kw):
    return json.dumps(kw, ensure_ascii=False) + "\n"


def untag(text):
    """Remove the internal [computed] mark the model sometimes copies. Returns (ready to show, held back because the mark may be half written)."""
    text = re.sub(r"\s*\[computed\]", "", text)
    m = re.search(r"\s*\[[a-z]{0,8}$|\s+$", text)
    return (text[:m.start()], text[m.start():]) if m else (text, "")


async def generate(client, msgs, think=False, lang="vi", **options):
    # the model's default repetition penalty of 1.5 corrupts digits when calculating and transcribing
    options = {**compose.GPU, "presence_penalty": 0, **options}
    async with client.stream("POST", f"{OLLAMA}/api/chat", json={**body(msgs, stream=True, options=options), "think": think}) as r:
        r.raise_for_status()
        n, t0, held = 0, time.time(), ""
        async for ln in r.aiter_lines():
            m = json.loads(ln).get("message", {})
            if m.get("content"):
                out, held = untag(held + m["content"])
                if out:
                    yield out
            elif m.get("thinking"):
                n += 1
                if n % 60 == 1:
                    yield Note(tr(lang, "Thinking it through, this usually takes 1 to 2 minutes, {n} seconds so far…", n=round(time.time() - t0)))
        if held:
            yield held


async def compute(client, text, image):
    """The model sets up the calculation and the computer works it out, because a 9B model is often wrong in its head."""
    msg = {"role": "user", "content": f"Problem: {text[:3000]}", **({"images": [image]} if image else {})}
    script = ""
    async for t in generate(client, [{"role": "system", "content": MATHS}, msg], temperature=0, num_predict=600, stop=["\nProblem:", "\n\n\n"]):
        script += t
        if script.lstrip().startswith("NONE"):
            return ""
    rows = await run_in_threadpool(run, script)
    asked = re.findall(r"(?m)^\W*(?:\w+\s*,\s*)*(\w+)\W*?=", script)  # when the last line could not be worked out, the line before it is not the answer
    last = f"The final answer must match the last line: {rows[-1].split(' = ')[0]} = {rows[-1].split(' = ')[-1]}" if rows and asked and rows[-1].startswith(asked[-1] + " = ") else "The last step is missing here, work it out from these numbers."
    return ("\n\n<computed>\n" + "\n".join(rows) + f"\n</computed>\n{last}") if any(not re.fullmatch(r"\w+ = -?[\d.]+", x) for x in rows) or "linsolve" in script else ""


async def choose(client, text, ctx="", sums="", image=None):
    """A multiple-choice question without a key: settle on a letter first, explain later. Returns (letter, reasoning), empty when it fails."""
    letters = sorted(options(text))
    schema = {"type": "object", "required": ["reasoning", "answer"], "properties": {
        "reasoning": {"type": "string", "maxLength": 420}, "answer": {"type": "string", "enum": letters}}}
    msg = (f"<documents>\n{ctx}\n</documents>\n\n" if ctx else "") + f"Question:\n{text[:3000]}{sums}"
    got = await compose.whole(client, body(
        [{"role": "system", "content": CHOOSER}, {"role": "user", "content": msg, **({"images": [image]} if image else {})}],
        stream=False, format=schema, options={**compose.GPU, "presence_penalty": 0, "temperature": 0, "num_predict": 400}))
    try:
        d = json.loads(got)
        return d["answer"], d["reasoning"].strip()
    except (ValueError, KeyError):
        return "", ""


PICK_FIRST = True  # switched off in scripts/test_no_key.py to measure the old way
SURE = "⚠ The course documents give no key for this one, so the AI solved it. In our test about 8 in 10 were right, please double-check.\n\n"
UNSURE = "⚠ The course documents give no key, and the AI is torn between **{a}** and **{b}**. It gets more than half of these wrong, please ask your lecturer.\n\n"
TASK = re.compile(r"(hãy|tính|nêu|trình bày|phân tích|chứng minh|xác định|vẽ|lập|so sánh|giải thích|cho biết|định khoản|viết|tìm|giải|nhận xét|đánh giá|liệt kê|kể tên|calculate|explain|describe|prove|compare|list|find|discuss)\b", re.I)


AGAIN = re.compile(r"^\W*(?:đáp án(?: đúng)?(?: là)?|(?:the )?(?:correct )?answer(?: is)?)\W*[A-D]\b[\s*.:)]*", re.I)


def unrepeat(start, option):
    """Drop the "**Đáp án: B. Canberra**." line the model repeats at the start of an explanation; keep the explanation that follows it."""
    m = AGAIN.match(start)
    if not m:
        return start
    rest = start[m.end():]
    same = re.match(re.escape(option.strip().rstrip(".")) + r"(?=\s*[*.\n]|\s*$)[*.\s]*", rest, re.I) if option.strip() else None
    if same:
        return rest[same.end():]
    line = rest.split("\n")[0]
    return rest if line.count("**") % 2 == 0 else rest.replace("**", "", 1)  # the opening bold mark was in the part just removed


def asks_letter(text):
    """Is this really a pick-one question? Essay exercises often have parts a), b), c) as well."""
    opts = options(text)
    tasks = sum(bool(TASK.match(v)) or v.rstrip().endswith("?") for v in opts.values())
    return len(opts) >= 3 and not (tasks * 2 >= len(opts) and (re.search(r"(?m)^\s*[a-d]\s*[.)]", text) or "?" in "".join(opts.values())))


async def solve(client, ask, part, query, docs, brief):
    """Answer one question. docs is the source list of the whole message; it grows so that citation numbers never clash."""
    lang = ask._lang
    full_rules, brief_rules, lesson_rules, draft_rules = SYSTEM[lang]
    start, text = len(docs), part["text"] if part else ask.question
    # each question is answered on its own; with "questions 1, 2, 3" left in, the model also explains the ones it cannot see and invents answers
    question = ASKED.sub(tr(lang, "this question"), ask.question) if part else ask.question
    if m := PICKED.search(text):  # "Explain my mistakes": repeat the choice next to the question, or the model solves it again and names the wrong option
        question = tr(lang, "The key says {a}, I picked {b} and got it wrong. Why is {a} right and {b} wrong?", a=m[1], b=m[2])
    quiz = len(options(text)) >= 3
    found = bank.find(text, ask.subject)
    # send the original image only when the transcript may not be enough; less often for a full paper, because the model then solves other questions too
    image = ask.images[part["image"]] if part and ask.images and (FIGURE.search(text) or not brief and (not quiz or "$" in text)) else None
    hits_, best = await run_in_threadpool(index.search, query, ask.subject, quiz=quiz or bool(QUIZ_WORDS.search(ask.question)))
    room = 3 if brief or image or ask.think else 6
    docs += [{**f["item"], "ocr": False, "text": f["text"]} for f in found] + (hits_[:max(0, room - len(found))] if best >= WEAK else [])
    ctx = "\n\n".join(f"[{i}] {d['title']} ({d['subject']}, page {d['page']})\n{d['text']}"
                      for i, d in enumerate(docs[start:], start + 1)) or "No related passage was found."
    lesson = not quiz and not found and not QUIZ_WORDS.search(ask.question)
    if lesson:
        # hide the answer marks of multiple-choice questions inside the passages too
        ctx = re.sub(r"(?mi)^\W*(đáp án|đ/án|the correct answer is)( đúng)?( là)?\s*[:：]\s*[A-D]\b.{0,3}$", "", ctx.replace("[ĐÁP ÁN] ", "✔ "))
    sums = ""
    if not ask.think and (not found or m) and len(re.findall(r"\d+", text)) >= 2 and NEED.search(text):
        sums = await compute(client, text if part else ask.question, image)
    own, head = "", flat(re.split(r"\n\s*[Aa]\s*[.)]", text)[0])[-40:]
    here = any("[ĐÁP ÁN]" in d["text"] and head in flat(d["text"]) for d in docs[start:])  # a passage holds this very question with its key: let the model read it there
    if PICK_FIRST and quiz and not found and not here and not re.search("đề ghi đáp án|the key says", text, re.I) and asks_letter(text):
        if ask.think:
            yield tr(lang, SURE)
        else:
            # solve it twice, with and without the documents: the same answer both times is far more reliable
            yield Note(tr(lang, "The course documents give no key for this question, solving it now…"))
            (a, why), (b, _) = await asyncio.gather(choose(client, text, ctx if docs[start:] else "", sums, image), choose(client, text, "", sums, image))
            if a:
                yield tr(lang, UNSURE, a=a, b=b) if b and b != a else tr(lang, SURE)
                yield tr(lang, "**The AI picks: {option}**\n\n", option=f"{a}. {options(text)[a]}")  # written by the server, the model sometimes forgets the letter
                yield Note(tr(lang, "Writing the explanation…"))
                own = (f"\n\n<own_answer>\n{a}. {options(text)[a]}\nBasis: {why}\n</own_answer>\nThe documents give no key for this question; you solved it and settled on the answer above. "
                       f"The page already shows that answer to the student with a note that it is the AI's own, so do not write that line again. Go straight to why {a} is right and why the other options are not, and do not switch to another option."
                       + (f" Option {b} is easy to confuse with {a}; say clearly how they differ." if b and b != a else ""))
    msgs = [{"role": "system", "content": brief_rules if brief else lesson_rules if lesson else full_rules}]
    if not brief:  # drop old citation numbers, every message starts numbering again
        msgs += [{"role": m.role, "content": re.sub(r"\s*\[\d+\]", "", m.content)[:2000 if m.role == "user" else 1200]}
                 for m in ask.history[-2 if image or ask.think else -4:]]
    picture = f"<image_text>\n{text[:5000]}\n</image_text>\n\n" if part else ""
    if brief and image:
        picture += "The image has several questions. Solve only the one transcribed in the tag above; the others are solved separately.\n\n"
    msgs.append({"role": "user", "content": f"<documents>\n{ctx}\n</documents>\n\n{picture}Question: {(question or tr(lang, SOLVE))[:8000]}{f' (typed without accents, probably: {ask._hint})' if ask._hint and not part else ''}"
                                            f"{key_note(found, start)}{sums}{own}\n\nWrite the answer in {'English' if lang == 'en' else 'Vietnamese'}.", **({"images": [image]} if image else {})})
    if ask.think:
        # think with a short prompt, present afterwards; with the full prompt the model counts words until its budget runs out, without an answer
        last, draft = msgs[-1], ""
        async for t in generate(client, [{"role": "system", "content": draft_rules}, last], think=True, lang=lang, temperature=0.6, num_predict=4000):
            if isinstance(t, Note):
                yield t
            else:
                draft += t
        if draft.strip():
            yield Note(tr(lang, "Done thinking, writing the answer…"))
            last["content"] += (f"\n\n<draft>\n{draft[:5000]}\n</draft>\nThe draft above was thought through and checked. "
                                "Write it up for the student with exactly its result and all its steps, and do not mention the draft.")
        else:
            yield Note(tr(lang, "This one takes too long to think through, answering the normal way…"))
    said = options(text)[a] if own else ""
    start_ = "" if own else None  # the answer line is already shown, so drop the "Đáp án: B." line the model tends to repeat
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
    """The sources the answer refers to."""
    used = {int(n) for g in re.findall(r"\[([\d,\s]+)\]", MATH.sub("", full)) for n in re.findall(r"\d+", g)}
    return [{"n": i, "title": d["title"], "subject": subject or d["subject"], "page": d["page"], "ocr": d["ocr"],
             "excerpt": d["text"].replace("[ĐÁP ÁN] ", "✔ "),
             "url": f"https://drive.google.com/file/d/{d['drive_id']}/view"} for i, d in enumerate(docs, 1) if i in used]


async def make_book(client, subject, topic, n, say, lang):
    """Study set for one subject: questions with a key, grouped into sections. When there are too few, the AI writes more and they are saved for the next person."""
    parts = await run_in_threadpool(books.about, index, subject, topic) if topic else books.parts(subject)
    ready = books.pick(parts, n)
    count, title = sum(len(v) for _, v in ready), " · ".join(x for x in (subject, topic) if x)
    lack = sum(len(v) for _, v in parts) < (books.FEW if topic else books.ENOUGH)
    bank_note = tr(lang, "{n} questions from the school's documents, with the key as those documents give it.", n=count) if count else ""

    def head(note):
        return line(type="title", text=title, subject=subject, note=note)
    if not lack:
        yield head(bank_note)
        for part, v in ready:
            for q in v:
                yield line(type="quiz", item={**q, "part": part})
        yield line(type="done", kind="made")
        return
    made = 0
    async with drafting[subject]:
        d = {"outline": [], "sections": {}} if topic else books.saved(subject)
        chunks = []
        if not d["outline"]:
            chunks, name = await run_in_threadpool(compose.source, index, subject, topic)
            if chunks:
                yield line(type="status", text=tr(lang, "Planning the sections…"))
                async with gpu:
                    d = {"subject": subject, "outline": (await compose.plan(client, MODEL, index, subject, name, chunks))[:4 if topic else 6], "sections": {}}
        if not d["outline"] and not count:
            yield say(tr(lang, "I can't find \"{topic}\" in the documents of {subject}, so I won't write anything rather than make it up. Try another name for the topic.", topic=topic, subject=subject) if topic else
                      tr(lang, "The documents of {subject} do not have enough readable text to build a study set.", subject=subject))
            return
        yield head(" ".join(x for x in (bank_note, tr(lang, "This subject has few questions with a key, so the AI wrote some from the documents and checked them itself. They can still be wrong.") if d["outline"] else "") if x))
        for part, v in ready:
            for q in v:
                yield line(type="quiz", item={**q, "part": part})
        for k, part in enumerate(d["outline"], 1):
            if part not in d["sections"]:
                yield line(type="status", text=tr(lang, "Writing part {k}/{n}: {part}…", k=k, n=len(d["outline"]), part=part))
                hits_, _ = await run_in_threadpool(index.search, f"{topic}: {part}" if topic else part, subject, 16)
                hits_ = sorted((c for c in hits_ if c["score"] >= WEAK and compose.usable(c)), key=lambda c: (compose.drill(c), compose.quizzy(c)))
                old, got = [q["stem"] for v in d["sections"].values() for q in v] + [q["stem"] for _, v in ready for q in v], []
                async for q in compose.make_quiz(client, MODEL, gpu, hits_, 4, part, old=old, skip=False, tries=6) if hits_ else nothing():
                    got.append(q)
                    made += 1
                    yield line(type="quiz", item={**q, "part": part})
                d["sections"][part] = got
                if not topic:
                    books.save(subject, d)
            else:
                for q in d["sections"][part]:
                    made += 1
                    yield line(type="quiz", item={**shuffled(q), "part": part})
    if not made and not count:
        yield line(type="token", text=tr(lang, "I tried, but no question passed the check against the documents, so I am not showing any. Try a broader topic."))
    yield line(type="done", kind="made" if made or count else "notice")


async def nothing():
    return
    yield


async def make(client, ask):
    """Write a quiz or an outline from the documents, line by line for the page. The result stays in Vietnamese in both languages, because the exams are in Vietnamese."""
    lang = ask._lang

    def say(text, kind="notice"):
        return line(type="token", text=text) + line(type="done", kind=kind)
    yield line(type="status", text=tr(lang, "Looking at your request…"))
    before = [m.content for m in ask.history if m.role == "user"]
    subject, topic = ask.subject, ask.topic.strip()
    named, near = (None, []) if ask.make else compose.subject_of(ask.question, index.subjects)
    if ask.topic or not ask.make and not (named and compose.plain(ask.question, named)):
        async with gpu:
            kind, _ = await route(client, ask)
            if kind in ("harmful", "off_topic"):
                yield say(tr(lang, REPLY[kind]), kind)
                return
            if not ask.make:
                topic = await compose.topic_of(client, MODEL, ask.question, ask.history)
    if not ask.make:
        if not named and not subject and before:
            named, _ = compose.subject_of(before[-1], index.subjects)
        if not named and not subject and near:
            yield say(tr(lang, "{n} subjects match the name you wrote: {names}. Send the exact name, or pick the subject.", n=len(near), names=", ".join(near[:8])))
            return
        subject = named or subject
    if subject and flat(topic) in (flat(subject), "mon" + flat(subject)):
        topic = ""
    if not subject and (not topic or re.fullmatch(r"(?i)(chương|chuong|phần|bài|chapter|part|unit)\s*\w+", topic)):
        yield say(tr(lang, "Which subject is it? For example \"make a 10-question quiz on Thuế\" or \"write an outline of chapter 2 of Marketing căn bản\"."))
        return
    yield line(type="status", text=tr(lang, "Searching the documents…"))
    if ask._job == "book":
        if not subject:
            yield say(tr(lang, "Study sets are made one subject at a time. Which subject is it? For example \"make a study set for Thuế\"."))
            return
        if drafting[subject].locked():
            yield line(type="status", text=tr(lang, "Someone else is building this same subject, you will get it as soon as it is done…"))
        async for ln in make_book(client, subject, topic, ask.n, say, lang):
            yield ln
        return
    asked_for = topic
    chunks, topic = await run_in_threadpool(compose.source, index, subject, topic)
    if not chunks:
        yield say(tr(lang, "I can't find \"{topic}\" in the documents, so I won't write anything rather than make it up. Try the name of the topic instead of a chapter number, or another subject.", topic=asked_for or subject))
        return
    name = " · ".join(x for x in (subject, asked_for if asked_for == topic or not topic else f"{asked_for}: {topic}") if x)
    yield line(type="title", text=name[:1].upper() + name[1:], subject=subject or "")
    if ask._job == "quiz":
        made, old = 0, [x for m in ask.history if m.role == "assistant" for x in re.findall(r"(?m)^(?:Câu|Question) \d+\. (.+)", m.content)]
        yield line(type="status", text=tr(lang, "Writing question {k}/{n}…", k=1, n=ask.n))
        async for q in compose.make_quiz(client, MODEL, gpu, chunks, ask.n, topic, old=old):
            made += 1
            yield line(type="quiz", item=q)
            if made < ask.n:
                yield line(type="status", text=tr(lang, "Writing question {k}/{n}…", k=made + 1, n=ask.n))
        if made < ask.n:
            yield line(type="token", text=tr(lang, "Only {k} of {n} questions are clearly backed by the documents. The others failed the check, so I left them out.", k=made, n=ask.n) if made else
                       tr(lang, "I tried, but no question passed the check against the documents, so I am not showing any. Try a broader topic."))
        yield line(type="done", kind="made" if made else "notice")
        return
    yield line(type="status", text=tr(lang, "Planning the sections…"))
    async with gpu:
        parts = await compose.plan(client, MODEL, index, subject, topic, chunks)
    docs, full = [], ""
    for k, part in enumerate(parts, 1):
        yield line(type="status", text=tr(lang, "Writing section {k}/{n}…", k=k, n=len(parts)))
        async with gpu:
            hits_, best = await run_in_threadpool(index.search, f"{topic}: {part}" if topic else part, subject, 5)
            if best < WEAK:
                continue
            start = len(docs)
            docs += hits_
            ctx = "\n\n".join(f"[{i}] {d['title']} ({d['subject']}, page {d['page']})\n{d['text'].replace('[ĐÁP ÁN] ', '✔ ')}" for i, d in enumerate(hits_, start + 1))
            head = ("\n\n" if full else "") + f"### {k}. {part}\n\n"
            full += head
            yield line(type="token", text=head)
            async for t in generate(client, [{"role": "system", "content": compose.OUTLINE}, {"role": "user", "content":
                    f"<documents>\n{ctx}\n</documents>\n\nOutline: {name}\nOther sections, written separately, so stay out of them: {'; '.join(p for p in parts if p != part)}\n\nWrite this section, in Vietnamese: {part}"}],
                    temperature=0.2, num_predict=700):
                full += t
                yield line(type="token", text=t)
    if not full:
        yield say(tr(lang, "The documents do not have enough on this to write an outline. Try a broader topic."))
        return
    yield line(type="done", kind="made", sources=cited(docs, full, subject))


async def answer(ask):
    lang = ask._lang
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(180, connect=5), verify=False) as client:  # Ollama is on this machine over plain http; loading certificates takes 0.1 s and blocks everyone else
            if ask._job:
                async for ln in make(client, ask):
                    yield ln
                return
            docs, full, texts = [], "", []
            if ask._pasted:
                yield line(type="sheet", text=ask._pasted)  # the page keeps it for follow-ups such as "continue with questions 13 to 20"
            async with gpu:
                for i, img in enumerate(ask.images, 1):
                    name = tr(lang, "image {n}", n=f"{i}/{len(ask.images)}") if len(ask.images) > 1 else tr(lang, "the image")
                    yield line(type="status", text=tr(lang, "Reading {what}…", what=name))
                    got, n = "", 0
                    async for t in generate(client, [{"role": "system", "content": READER}, {"role": "user", "content": "Transcribe this image.", "images": [img]}],
                                            temperature=0, num_predict=3500):
                        got += t
                        if "\n" in t and (k := len(split([got]))) > max(n, 1):
                            n = k
                            yield line(type="status", text=tr(lang, "Reading {what}, now at question {n}…", what=name, n=n))
                    texts.append(got.strip())
                useful = [t for t in texts if not t.startswith(NO_TASK)]
                if texts:
                    yield line(type="read", text="\n\n".join(texts))
                    if not useful and not ask.question:
                        yield line(type="token", text=tr(lang, REPLY["no_task"]))
                        yield line(type="done", kind="off_topic")
                        return
                nums = asked(ask.question)
                parts = split(["" if t.startswith(NO_TASK) else t for t in texts] if useful else texts)
                # a follow-up on an image already sent; a long message or one starting with "Câu 5:" is a new question typed by hand
                if not texts and ask.sheet and nums and len(ask.question) < 200 and not re.match(r"\s*\w+\s*\d+\s*[.:)]", ask.question):
                    parts = [p for p in split([ask.sheet]) if p["n"] in nums]
                parts = [p for p in parts if p["n"] in nums] or parts
                if len({p["n"] for p in parts}) < len(parts):  # two images that both have a question 1
                    parts = [{**p, "label": f"{tr(lang, 'Image {n}', n=p['image'] + 1)}, {p['label'].lower()}".strip(", ")} for p in parts]
                yield line(type="status", text=tr(lang, "Reading the question…"))
                kind, query = await route(client, ask, "\n\n".join(f"{p['label']} {p['text']}".strip() for p in parts))
                if kind == "off_topic" and any(bank.find(p["text"], ask.subject) for p in parts or [{"text": ask.question}]):
                    kind = "academic"  # a question found in the documents is certainly academic
                if kind != "academic":
                    yield line(type="token", text=tr(lang, REPLY[kind], n=len(index.subjects)))
                    yield line(type="done", kind=kind)
                    return
                if ask.think and len(parts) > MAX_THINK:
                    yield line(type="token", text=tr(lang, "This image has {n} questions, and thinking hard takes 1 to 2 minutes for each. Please name at most {m} of them, for example \"think hard about question {a}\".",
                                                         n=len(parts), m=MAX_THINK, a=parts[0]["n"]))
                    yield line(type="done", kind="notice")
                    return
                left, parts = parts[MAX_PARTS:], parts[:MAX_PARTS] or [None]
                many = len(parts) > 1
                yield line(type="status", text=tr(lang, "Searching the course documents…"))
                if many:
                    full = f"### {parts[0]['label'] or tr(lang, 'Image {n}', n=1)}\n\n"
                    yield line(type="token", text=full)
                async for t in solve(client, ask, parts[0], parts[0]["text"][:800] if many else query, docs, many):
                    if isinstance(t, Note):
                        yield line(type="status", text=t)
                        continue
                    full += t
                    yield line(type="token", text=t)
            for p in parts[1:]:
                head = f"\n\n### {p['label'] or tr(lang, 'Image {n}', n=p['image'] + 1)}\n\n"
                full += head
                yield line(type="token", text=head)
                async with gpu:  # give up the turn between questions, so others do not wait for the whole paper
                    async for t in solve(client, ask, p, p["text"][:800], docs, True):
                        if isinstance(t, Note):
                            yield line(type="status", text=t)
                            continue
                        full += t
                        yield line(type="token", text=t)
            if left:
                yield line(type="token", text="\n\n" + tr(lang, "I do at most {n} questions per message. Send \"continue with questions {a} to {b}\" and I will do the rest.", n=MAX_PARTS, a=left[0]["n"], b=left[-1]["n"]))
            yield line(type="done", kind=kind, sources=cited(docs, full, ask.subject))
    except httpx.HTTPError as e:
        print("Ollama is not responding:", repr(e), flush=True)
        yield line(type="error", text=tr(lang, "The AI server is not responding. Please try again in a few minutes."))


@app.middleware("http")
async def limit_body(request: Request, call_next):
    """Turn away oversized requests before they are read into memory."""
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if not size.isdigit() or int(size) > MAX_BODY:
            return JSONResponse({"detail": tr(lang_of(request), "The images are too large. Please send fewer of them.")}, 413)
    return await call_next(request)


@app.get("/")
def home():
    return FileResponse(HERE / "static/index.html", headers={"Cache-Control": "no-cache"})


@app.get("/i18n.js")
def words():
    return FileResponse(HERE / "static/i18n.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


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


# (subject, question) -> its section in the study set, for scoring by section
part_of = {(subject, *key_of(books.items[i])): p["name"] for subject, v in books.sections.items() for p in v for i in p["items"]}


@app.get("/api/practice")
def practice(request: Request, subject: str, n: int = 20, part: str = ""):
    check(request)
    pool = [{**q, "part": part_of.get((subject, *key_of(q)), "")} for q in bank.practice.get(subject, [])]
    if part:
        pool = [q for q in pool if q["part"] == part]
    if not pool or not 1 <= n <= 60:
        raise HTTPException(400, tr(lang_of(request), "This subject does not have enough multiple-choice questions yet."))
    stats.add(who(request), "practice", subject)
    return {"subject": subject, "items": [shuffled(q) for q in random.sample(pool, min(n, len(pool)))]}


@app.get("/stats")
def stats_page(request: Request):
    if not owner(request):
        raise HTTPException(404, "Not Found")
    return FileResponse(HERE / "static/stats.html", headers={"Cache-Control": "no-cache"})


@app.get("/api/stats")
def stats_data(request: Request):
    if not owner(request):
        raise HTTPException(404, "Not Found")
    with stats.lock:
        days = json.loads(json.dumps(stats.days))
    return {"today": time.strftime("%Y-%m-%d"), "days": days, "reports": sum(1 for _ in REPORTS.open("rb")) if REPORTS.exists() else 0, "capacity": PER_MIN_ALL}


@app.post("/api/report")
def report(r: Report, request: Request):
    """Save a wrong answer reported by a user, without the IP address or anything about the sender."""
    check(request)
    said = " ".join(r.question.casefold().split()).rstrip("?!. ")
    for k in [k for k in memo if k[1] == said or r.kind == "quiz" and len(said) > 20 and said in k[1]]:
        del memo[k]  # reported as wrong, so the next person gets a fresh answer
    with writing:
        if REPORTS.exists() and REPORTS.stat().st_size > 30_000_000:
            raise HTTPException(507, tr(lang_of(request), "The report box is full. Please message the person who sent you the link."))
        with REPORTS.open("a", encoding="utf-8") as f:
            f.write(line(at=time.strftime("%Y-%m-%d %H:%M"), **r.model_dump()))
    return {"ok": True}


@app.post("/api/chat")
def chat(ask: Ask, request: Request):
    lang = ask._lang = lang_of(request)
    ask.think = ask.think or bool(THINK_WORDS.search(ask.question)) and len(ask.question) < 200
    job = None if ask.images else (ask.make, ask.n) if ask.make else compose.want(ask.question, ask.history[-1].content if ask.history else "")
    if job:
        ask._job, ask.n = job[0], min(job[1], 1000) if job[0] == "book" else max(1, min(job[1], compose.MAX_N))
    check(request, 3 if ask.think or job else 1)
    if not job and not ask.images and not EXPLAIN.match(ask.question) and (pasted := many(ask.question)):
        nums = [p["n"] for p in split([pasted]) if p["n"]]
        ask.sheet = ask._pasted = pasted
        ask.question, ask.history = tr(lang, "Solve questions {a} to {b} for me", a=min(nums), b=max(nums)), []
    ask._hint = accent.restore(ask.question) or ""
    if EXPLAIN.match(ask.question) and not ask.images:  # the whole question is in the message, the earlier conversation is not needed
        ask.history, ask.sheet = [], ""
    if len(line_up) >= MAX_WAITING and ask._job != "book" and (key := same(ask)) not in memo and key not in flying:
        stats.add(who(request), "busy")
        raise HTTPException(503, tr(lang, FULL))
    if ask.think and len(line_up) >= CROWD:
        raise HTTPException(503, tr(lang, "It is busy, so \"Think harder\" is off for now. Ask the normal way, or try again in a few minutes."))
    if ask.subject and ask.subject not in index.subjects:
        raise HTTPException(400, tr(lang, "There is no such subject."))
    ask.question = ask.question.strip()
    if not ask.question and not ask.images:
        raise HTTPException(400, tr(lang, "You have not typed a question."))
    try:
        ask.images = [check_image(x) for x in ask.images]
    except ValueError as e:
        raise HTTPException(400, tr(lang, str(e)))
    return StreamingResponse(counted(ask, who(request)), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"})
