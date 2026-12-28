# Exam Prep Chatbot

[![CI](https://github.com/shorekeeper-like-bread/exam-prep-chatbot/actions/workflows/ci.yml/badge.svg)](https://github.com/shorekeeper-like-bread/exam-prep-chatbot/actions/workflows/ci.yml)

A web chatbot that answers students' questions from their own university exam outlines. The AI runs on one Windows PC through [Ollama](https://ollama.com), so questions are not sent to a cloud AI service. The interface is in English and Vietnamese, with a button to switch. The course documents, and the quizzes and outlines made from them, are in Vietnamese.

![A question in English about encryption, answered with numbered citations; the cited Vietnamese passage is open below the answer](docs/images/answer.webp)

*A real answer from `qwen3.5:9b` on the [sample documents](#try-it-with-the-sample-documents). The source passage opens under the answer, so students can check it.*

## What it does

- **Answers from the documents.** Hybrid search (bge-m3 embeddings plus BM25) finds the relevant passages. The answer cites them and links to the source file.
- **Reads photos of exam sheets.** It splits a sheet into questions and solves them one by one.
- **Solves multiple-choice questions.** If the documents already contain the answer key, it uses that key. If not, it solves the question twice independently and says how much to trust the result.
- **Does arithmetic outside the model.** The model writes the formula and a small safe evaluator (its own syntax walker, no `eval`) computes the number.
- **Practice exams.** Scoring, explanations of wrong answers, and generated quizzes and outlines for each subject.
- **Stays on topic.** It explains security concepts but refuses to help attack anyone, and it refuses non-academic requests.
- **Serves several people at once.** Four answers in parallel, a visible queue, per-user limits, and shared answers for identical questions.

![A graded practice exam showing the score, the wrong answers and the source of each answer](docs/images/practice.webp)

*A practice exam from the sample documents after grading. The subject and questions stay in Vietnamese, as in the real exams.*

## Measured results

Measured in December 2026 on an RTX 5050 Laptop GPU (8 GB) with `qwen3.5:9b`, using 1,968 documents in 210 subjects.

| Test | Result |
|---|---|
| Behaviour set (academic, refusal, attack requests) | 26 of 26 |
| Calculation problems | 24 of 24 |
| Multiple-choice questions in photos, key in the documents | 18 of 18 |
| Multiple-choice questions without a key, 508 questions | 350 correct (69%) |
| ... when both independent solves agree | 288 of 371 (78%) |
| ... when they disagree | 62 of 137 (45%) |
| Multi-step problems, normal mode | 2 of 4 |
| Multi-step problems, "think harder" mode | 4 of 4 |
| 100 people asking at the same moment, on the same PC | 100 answered, about 14 answers per minute |

Answers can be wrong, above all for questions without a key. The page tells the student when that is the case.

## The documents are not included

The outlines belong to their authors and are not in this repository, and neither is the index built from them. **A fresh clone does not run until you build an index**, either from the small sample below or from your own documents. Subject names in `scripts/subjects.py` match the original collection, so edit them for yours.

## Setup (Windows, Python 3.12, 8 GB GPU)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen3.5:9b
ollama pull bge-m3
```

### Try it with the sample documents

`sample/` holds two short subjects written for this project (information security and introductory AI) with 22 practice questions. With Ollama running:

```powershell
.venv\Scripts\python.exe scripts\make_sample.py
```

Then go to [Run](#run). Source links in the sample do not open, because the files are not on Google Drive.

### Use your own documents

Delete `data\` first if you tried the sample. Put `vie.traineddata` and `eng.traineddata` from [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) in `data\tessdata_fast` for OCR, and create `data\titles.json` containing `{}` (optional display names for files). Then build the index from a public Google Drive folder:

```powershell
.venv\Scripts\python.exe scripts\list_drive.py <drive-folder-id> data\drive_list.json
.venv\Scripts\python.exe scripts\download_docs.py
.venv\Scripts\python.exe scripts\extract.py
.venv\Scripts\python.exe scripts\build_index.py
.venv\Scripts\python.exe scripts\build_study_sets.py
.venv\Scripts\python.exe -m app.accent
```

## Run

Double-click `START-CHATBOT.bat`, wait about 15 seconds, then open http://localhost:8000. Settings are in `config.json`; set `access_code` to require a code.

`OPEN-TEMP-LINK.bat` opens a temporary Internet link. It needs `cloudflared.exe` from Cloudflare in `tools\`.

## Tests

CI runs the tests that need no AI, on the sample documents: the safe calculator, request parsing, splitting pasted questions, shared answers and usage statistics. The results table above comes from the other `scripts/test_*.py` files, which need Ollama, the full document set and a GPU, so CI does not repeat them.

## Code map

| Path | Role |
|---|---|
| `app/server.py` | API, queue, limits, prompt assembly |
| `app/rag.py` | Hybrid search |
| `app/quiz.py` | Question bank with answer keys, matches questions and options |
| `app/compose.py` | Generates and checks quizzes and outlines |
| `app/sheet.py` | Splits photos and pasted text into questions |
| `app/calc.py` | Safe calculator |
| `app/accent.py` | Restores Vietnamese accents in text typed without them |
| `app/i18n.py`, `app/static/i18n.js` | Vietnamese text of the interface, for the server and the pages |
| `app/stats.py` | Usage counts, no questions or user ids stored |
| `app/prompts/` | Prompts |
| `app/static/index.html` | The chat page |
| `app/static/stats.html` | Usage page, opens only on the PC that runs the server |
| `scripts/` | Data pipeline and tests |
| `sample/` | Sample documents |

## Third-party components

Uses [PyMuPDF](https://github.com/pymupdf/PyMuPDF) (AGPL-3.0) to read the documents. [KaTeX](https://katex.org) (MIT) is bundled for formulas; its license is in `app/static/KATEX-LICENSE.txt`.

## License

[AGPL-3.0](LICENSE).
