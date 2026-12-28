"""Find the related passages: search by meaning (bge-m3) combined with search by keyword (BM25)."""
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OLLAMA = "http://127.0.0.1:11434"
EMBED_MODEL = "bge-m3"
STOPWORDS = set("là gì của và các có cho những được trong với một này thì như thế nào tôi em mình bạn hãy về ở khi để bao nhiêu nêu trình bày giải thích".split())


def strip_accents(s):
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if not unicodedata.combining(c))


def tokens(s):
    return [w for w in re.findall(r"\w+", unicodedata.normalize("NFC", s).lower()) if w not in STOPWORDS]


def embed(texts, gpu=False, url=None):
    """Questions are embedded on the CPU to leave the VRAM to the answering model; building the index uses the GPU."""
    r = httpx.post(f"{url or OLLAMA}/api/embed", timeout=300, verify=False, json={  # plain http on this machine, no certificates to load
        "model": EMBED_MODEL, "input": texts, "keep_alive": "60m" if not gpu else "1m",
        "options": {"num_gpu": 99 if gpu else 0},
    })
    r.raise_for_status()
    v = np.asarray(r.json()["embeddings"], dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


class BM25:
    """BM25 with the weights computed at indexing time; a query only adds arrays, which stays fast with tens of thousands of passages."""

    def __init__(self, file):
        z = np.load(file)
        self.n, self.ptr, self.ids, self.w = int(z["n"]), z["ptr"], z["ids"], z["w"]
        self.vocab = {w: i for i, w in enumerate(str(z["vocab"]).split("\n"))}

    @staticmethod
    def build(docs, file, k1=1.4, b=0.6):
        vocab, rows = {}, []
        lens = np.array([len(d) for d in docs], dtype=np.float32)
        norm = k1 * (1 - b + b * lens / max(lens.mean(), 1))
        for i, d in enumerate(docs):
            rows += [(vocab.setdefault(w, len(vocab)), i, n) for w, n in Counter(d).items()]
        t, ids, tf = (np.array(c) for c in zip(*rows))
        order = np.argsort(t, kind="stable")
        t, ids, tf = t[order], ids[order].astype(np.int32), tf[order].astype(np.float32)
        df = np.bincount(t, minlength=len(vocab))
        idf = np.log(1 + (len(docs) - df + 0.5) / (df + 0.5))
        w = (idf[t] * tf * (k1 + 1) / (tf + norm[ids])).astype(np.float32)
        np.savez(file, n=len(docs), ptr=np.concatenate([[0], np.cumsum(df)]), ids=ids, w=w, vocab="\n".join(vocab))

    def scores(self, query):
        s = np.zeros(self.n, dtype=np.float32)
        for w in set(query):
            t = self.vocab.get(w)
            if t is not None:
                a, b = self.ptr[t], self.ptr[t + 1]
                s[self.ids[a:b]] += self.w[a:b]
        return s


class Index:
    def __init__(self, folder=ROOT / "data"):
        with open(folder / "chunks.jsonl", encoding="utf-8") as f:
            self.chunks = [json.loads(x) for x in f]
        self.vec = np.load(folder / "vectors.npy")
        self.bm, self.bm_plain = BM25(folder / "bm25.npz"), BM25(folder / "bm25_plain.npz")
        self.member = {}
        for i, c in enumerate(self.chunks):
            for s in c["subjects"]:
                self.member.setdefault(s, []).append(i)
        self.subjects = sorted(self.member, key=lambda s: strip_accents(s).lower())

    @staticmethod
    def build_text(chunks, folder=ROOT / "data"):
        docs = [tokens(c["title"] + " " + c["text"]) for c in chunks]
        BM25.build(docs, folder / "bm25.npz")
        BM25.build([[strip_accents(w) for w in d] for d in docs], folder / "bm25_plain.npz")

    def search(self, query, subject=None, k=6, quiz=False):
        """Returns (passages, highest similarity in meaning). quiz: a multiple-choice question, so passages with a key are preferred."""
        dense = self.vec @ embed([query])[0]
        q = tokens(query)
        plain = query.isascii()
        lex = (self.bm_plain if plain else self.bm).scores([strip_accents(w) for w in q] if plain else q)
        if subject:
            mask = np.zeros(len(self.chunks), dtype=bool)
            mask[self.member[subject]] = True
            dense, lex = np.where(mask, dense, -1), np.where(mask, lex, 0)
        rank = defaultdict(float)
        for arr in (dense, lex):
            for r, i in enumerate(np.argsort(-arr)[:40]):
                if arr[i] > 0:
                    rank[int(i)] += 1 / (30 + r)
        for i in rank if quiz else ():  # doing this for a theory question would push the textbook passages out
            if "đáp án]" in self.chunks[i]["text"].lower() or "đáp án: " in self.chunks[i]["text"].lower():
                rank[i] *= 1.15
        out, seen = [], []
        for i in sorted(rank, key=rank.get, reverse=True):
            words = set(tokens(self.chunks[i]["text"]))
            # many files copy each other; drop near-duplicates to leave room for other sources
            if any(len(words & w) > 0.8 * min(len(words), len(w)) for w in seen):
                continue
            seen.append(words)
            out.append({**self.chunks[i], "score": round(float(dense[i]), 3)})
            if len(out) == k:
                break
        return out, float(dense.max())
