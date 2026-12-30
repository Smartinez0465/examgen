# ExamGen

**Turn course material and a past exam into new practice exams, with answer keys that are checked by actually running the code.**

Ask a language model to write exam questions and it will hand back confident answer keys, some of them wrong. In a systems course that's costly: a student who studies a wrong key for "what does this assembly return?" learns the wrong thing. ExamGen doesn't trust the model's answer. For every question it can check, it compiles the code, runs it in a locked-down Docker sandbox, and compares the real output with the key. Only answers that pass get the **verified** badge.

The first course it was built and tested on is x86-64 assembly (CS:APP 3rd ed., chapter 3).

## How it works

```
 textbook PDF / slides / screenshots          past exam
              │                                   │
              ▼                                   ▼
   ingest: text layer, OCR fallback      profile: the exam's question
   split into numbered sections          types, points and format
              │                                   │
              ▼                                   │
   store: ChromaDB, search by topic               │
              │                                   │
              └──────────────┬────────────────────┘
                             ▼
          generate: one question per slot, at the chosen difficulty
                             │
                             ▼
          checks before anything runs:
            • no 12-word run copied from the uploaded material
            • the shown answer states the expected output
            • assembly shown in a question must be what the check runs
            • the check must compute its output, not print a fixed answer
                             │
                             ▼
          verify: gcc in Docker (no network, 5 s, 256 MB, read-only)
                             │
            output matches ──┴── doesn't match: regenerate once, then drop
                   │
                   ▼
           ✅ verified   or   ○ unverified (conceptual, nothing to run)
```

Every question records the textbook section it came from (for example `3.6.8`), so a student can go back and reread it.

## Design decisions worth noting

- **A badge means what it says.** `verified` is set only when the sandbox ran the program and its output matched the key. Conceptual questions are marked `unverified`; they are never presented as checked.
- **The checks don't trust the model either.** Testing with small local models showed they learn to game a naive verifier, for example with a program that just runs `printf("30")`, or by rewriting the question's assembly in C. Two of those checks passed with wrong keys. Since then:
  - a check must print a value it computed;
  - if a question shows assembly, the check must run those exact instructions, linked to a C test harness.
- **The sandbox is deliberately strict:** `--network none`, a 5-second timeout, 256 MB of memory, a read-only root filesystem, and a container that is removed after each run.
- **The LLM is replaceable.** All model calls go through `backend/app/llm.py`. It supports Anthropic, OpenAI, and any OpenAI-compatible server, including a model running locally in LM Studio. Every reply is validated against a Pydantic schema; OpenAI-compatible servers are also given the schema so they can enforce it while generating.
- **Tests never call a real model.** The suite uses a fake LLM, so it's fast, free and deterministic.

## Difficulty levels

| Level | What changes |
|---|---|
| Standard | One concept per question, ordinary inputs |
| Hard | Multi-step questions that combine two concepts: signed vs unsigned comparisons, sign extension, larger stack frames |
| Challenge | Adversarial cases: overflow and wraparound, `cmov`, reverse-engineering `gcc -O2` output back into C |

Harder levels change what the question tests, not the rules for checking it.

## Results so far

The `scripts/eval.py` harness generates exams and reports the share of questions verified, unverified and dropped. With a free local model (Qwen3.5 9B in LM Studio, on a 12 GB consumer GPU), the pipeline works end to end. A 5-question exam takes about 15–19 minutes. An independent model-graded review found 3–5 of every 8–9 kept questions fully correct.

The checks above came out of that review. When they were replayed on the earlier output, they rejected both wrong answer keys that had previously been marked verified. Results with hosted models (Claude, Gemini) are next.

## Running it locally

You need Python 3.12+, Node 20+, Docker, and [Tesseract OCR](https://github.com/tesseract-ocr/tesseract). No course material is included in this repo; bring your own PDFs.

```bash
# sandbox image
docker build -t examgen-sandbox backend/sandbox

# backend (http://127.0.0.1:8000)
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev,openai]"
uvicorn app.api:app --reload

# frontend (http://localhost:5173), in a second terminal
cd frontend
npm install && npm run dev
```

Choosing a model:

| Provider | Settings |
|---|---|
| Anthropic (default) | `ANTHROPIC_API_KEY`, optional `LLM_MODEL` (default `claude-opus-5-5`) |
| OpenAI | `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, `LLM_MODEL` |
| Local model (LM Studio, free) | `LLM_PROVIDER=openai`, `OPENAI_BASE_URL=http://localhost:1234/v1`, `OPENAI_API_KEY=local`, `LLM_MODEL=qwen/qwen3.5-9b` |

To run the evaluation:

```bash
cd backend
python scripts/eval.py --course cs350 --runs 10 --difficulty hard --out ../docs/eval-results.md
```

## Tests

```bash
cd backend && python -m pytest            # 105 tests, fake LLM, no network
cd backend && python -m pytest -m docker  # 10 sandbox tests (needs Docker and the sandbox image)
cd frontend && npm test                   # 10 tests
```

## Stack

Python, FastAPI, Pydantic v2, PyMuPDF, Tesseract (pytesseract), ChromaDB, Docker, pytest; React, Vite, TypeScript, Vitest.

## Repository layout

```
backend/app/       ingest · store · profile · generate · verify · llm · api
backend/sandbox/   Dockerfile for the gcc sandbox
backend/scripts/   eval.py
backend/tests/
frontend/src/      Upload → Review → Topics → Exam → Key
docs/              design, build plan, deploy guide
```

`docs/` holds the design document and the task-by-task plan the project was built from. Each task was built test-first, and AI coding agents implemented and reviewed it; `AGENTS.md` describes that workflow.

## Known limitations

- The app has no user accounts. Run it behind a proxy with authentication if it's reachable from the internet (see `docs/DEPLOY.md`).
- The copy check can miss text copied from OCR'd pages, because OCR introduces small errors.
- Questions about memory layout can't be run, so they stay `unverified`; small models often get them wrong.

---

Built by Steven Martinez.
