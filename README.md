# ExamGen

**Turn course material and a past exam into new practice exams, with answer keys that are checked by actually running the code.**

Ask a language model to write exam questions and it will hand back confident answer keys, some of them wrong. In a systems course that's costly: a student who studies a wrong key for "what does this assembly return?" learns the wrong thing. ExamGen doesn't trust the model's answer. For every question it can check, it compiles the code, runs it in a locked-down Docker sandbox, and compares the real output with the key. Only answers that pass get the **verified** badge.

The first course it was built and tested on is x86-64 assembly (CS:APP 3rd ed., chapter 3).

## How it works

Students sign up or log in (Supabase email and password) before using the app. Each student's courses and exams are private to their account. Visitors who aren't logged in see a welcome page that explains the steps.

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

## Security

- **Login is checked on the server.** Every API route except `GET /difficulties` needs a Supabase access token, which the backend verifies with Supabase. Courses and exams are stored under the user's id, so another user's exam id returns 404, just like a missing one. Only Supabase's publishable key is used.
- **Usage limits.** Each account can make 10 exam requests and 20 upload requests (materials or past exam) per hour; after that the API returns 429 with the number of minutes to wait. A request to the API with no bearer token is refused with 401 before its body is read (`GET /difficulties` is public).
- **Safety headers.** The production server (`app.serve`) sends a Content-Security-Policy that only allows the app's own scripts and styles (and connections to itself and Supabase), plus `nosniff`, a referrer policy, a ban on framing and a permissions policy. API responses, including answer keys, are sent with `Cache-Control: no-store`. FastAPI's automatic docs pages and schema (`/docs`, `/redoc`, `/openapi.json`) are turned off.
- **Sandbox.** Generated code runs in a fresh Docker container with no network, a 5-second run limit, 256 MB of memory, a read-only root filesystem, a process limit and all Linux capabilities dropped.
- **Passwords.** At least 6 characters with a lowercase letter, an uppercase letter, a digit and a symbol. The sign-up form shows a checklist; Supabase enforces the rule once the project is set up as in `docs/DEPLOY.md`.
- **Reporting a problem.** Open a GitHub issue saying you found a security problem, without exploit details.

## Difficulty levels

| Level | What changes |
|---|---|
| Standard | One concept per question, ordinary inputs |
| Hard | Multi-step questions that combine two concepts: signed vs unsigned comparisons, sign extension, larger stack frames |
| Challenge | Adversarial cases: overflow and wraparound, `cmov`, reverse-engineering `gcc -O2` output back into C |

Harder levels change what the question tests, not the rules for checking it.

## Results so far

The `scripts/eval.py` harness generates exams and reports the share of questions verified, unverified and dropped. With a free local model (Qwen3.5 9B in LM Studio, on a 12 GB consumer GPU), the pipeline works end to end. A 5-question exam takes about 15–19 minutes. An independent model-graded review found 3–5 of every 8–9 kept questions fully correct.

The checks above came out of that review. When they were replayed on the earlier output, they rejected both wrong answer keys that had previously been marked verified.

Gemini 3.6 Flash, on Google's free tier, did much better on quality in a very small sample: **one exam of 5 questions**, at standard difficulty. Treat it as promising, not measured.

| | Qwen3.5 9B (local) | Gemini 3.6 Flash (free tier) |
|---|---|---|
| Review: fully correct questions | 3–5 of every 8–9 kept | 5 of 5 kept, all fully correct |

In the Gemini exam, 4 questions were verified (all 4 keys correct), 1 was conceptual and marked unverified, and none were dropped. Of 4 planned exams, the other 3 failed: one because Google's servers were busy (503) and two on the daily limit (429). The limit is shared by everyone using a deployment, and an 18-question exam needs at least 18 requests, more when a question is regenerated, so the free tier can't support even one student a day. The Gemini review was graded by a Claude session. Details are in [`docs/eval/gemini-review.md`](docs/eval/gemini-review.md) and [`docs/eval/gemini-3.6-flash.md`](docs/eval/gemini-3.6-flash.md). Claude has not been measured yet.

## Running it locally

You need Python 3.12+, Node 20+, Docker, [Tesseract OCR](https://github.com/tesseract-ocr/tesseract), and a free [Supabase](https://supabase.com) project for logins. No course material is included in this repo; bring your own PDFs.

### Supabase setup

| Variable | Used by | Value |
|---|---|---|
| `SUPABASE_URL` | backend (runtime) | `https://<project-ref>.supabase.co` |
| `SUPABASE_PUBLISHABLE_KEY` | backend (runtime) | `sb_publishable_...` |
| `VITE_SUPABASE_URL` | frontend (build time) | same URL |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | frontend (build time) | same publishable key |

- Find them in the Supabase dashboard under **Project Settings → API keys** (the project URL is also shown by the **Connect** button). Use the **publishable** key only, never a secret or service-role key.
- In **Authentication → URL Configuration**, set the **Site URL** to the address the app is served from and add it to **Redirect URLs** (locally `http://localhost:5173` for `npm run dev` and `http://localhost:8090` for Docker). The sign-up confirmation email links back there.
- For local development, put the two `VITE_` lines in `frontend/.env.local` (git-ignored) and set the two backend variables in the backend terminal. Without them the login cannot work.

### Run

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
| Google Gemini (free tier) | `LLM_PROVIDER=openai`, `OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/`, `OPENAI_API_KEY=<your Gemini key>`, `LLM_MODEL=gemini-3.6-flash` |

Gemini's free tier allows 20 requests per model per day (per project, reset at midnight Pacific time), and Google may use free-tier requests, including your uploaded pages, to improve its models. `gemini-4-hydrogen` is slower, has the same daily limit, and did not finish an exam in our test. Using Gemini does not change verification: the `verified` badge still comes only from running code in the sandbox.

To run the evaluation:

```bash
cd backend
python scripts/eval.py --course cs350 --runs 10 --difficulty hard --out ../docs/eval-results.md
```

## Tests

```bash
cd backend && python -m pytest            # 133 tests, fake LLM and fake login, no network
cd backend && python -m pytest -m docker  # 10 sandbox tests (needs Docker and the sandbox image)
cd frontend && npm test                   # 35 tests
```

On Windows, Smart App Control can block the native libraries in the backend virtual environment. Run the backend tests in the app's Docker image instead (build it first, see `docs/DEPLOY.md`), from the repo root in PowerShell:

```powershell
docker run --rm -v "${PWD}/backend:/src" -w /src examgen sh -c "pip install -q pytest httpx && python -m pytest -q -p no:cacheprovider"
```

## Stack

Python, FastAPI, Pydantic v2, PyMuPDF, Tesseract (pytesseract), ChromaDB, Docker, pytest; React, Vite, TypeScript, Vitest.

## Repository layout

```
backend/app/       ingest · store · profile · generate · verify · llm · api
backend/sandbox/   Dockerfile for the gcc sandbox
backend/scripts/   eval.py
backend/tests/
frontend/src/      Welcome + login → Upload → Review → Topics → Exam → Key
docs/              design, build plan, deploy guide
```

`docs/` holds the design document and the task-by-task plan the project was built from. Each task was built test-first, and AI coding agents implemented and reviewed it; `AGENTS.md` describes that workflow.

## Known limitations

- Anyone who can reach the app can sign up and spend the server's LLM key. The per-user limits slow this down but don't cap the total across accounts, and they reset when the server restarts. Turn off new sign-ups in Supabase or restrict access if it's reachable from the internet (see `docs/DEPLOY.md`).
- The copy check can miss text copied from OCR'd pages, because OCR introduces small errors.
- Questions about memory layout can't be run, so they stay `unverified`; small models often get them wrong.

---

Built by Steven Martinez.
