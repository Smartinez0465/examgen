# ExamGen Refinement Plan: hardening + difficulty levels

> **For agentic workers:** Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Fix the issues deferred during the first build, and add selectable difficulty levels so a student can take a standard exam or harder versions of it.

**Spec:** `docs/2026-12-18-practice-exam-generator-design.md` ("The user ticks the topics they want and picks the exam length and difficulty.")

## Global Constraints

- Everything in the original plan's Global Constraints still holds (one badge per answer; `verified` only after a passing sandbox run whose output the shown answer states; regenerate once then drop; `source_section` on every question; no 12-word copying; sandbox limits; all LLM calls via `app/llm.py`; tests use `FakeLLM`, never a real LLM).
- Difficulty levels are exactly `"standard"`, `"hard"`, `"challenge"`; default `"standard"`. Harder levels change what is asked, never how answers are verified.
- Existing public signatures stay compatible: new parameters are keyword-only with defaults.
- Backend tests: `cd backend && .venv/Scripts/python.exe -m pytest -q` (Docker tests: `-m docker`). Frontend: `cd frontend && npm test && npm run build`.

---

### Task 1: Ingest heading hardening

**Files:** Modify `backend/app/ingest.py`, `backend/tests/test_ingest.py`

Real textbook PDFs contain body lines that look like headings ("2.5 times faster", table rows, cross-references that wrap to the start of a line).

- [ ] **Step 1: Failing tests** (build small PDFs in the test with pymupdf, like `tests/make_fixtures.py`):
  - a body line `3.14 0.5 2.7` and a line `2.5 times faster than before` are not headings
  - a section id lower than the one before it (e.g. `3.4 Accessing Information` appearing after `3.6.8`) is treated as body text of the current section
  - a heading whose title is longer than 80 characters is body text
  - real headings `3.6.7 Loops` / `3.6.8 Switch Statements` still split as before
- [ ] **Step 2:** Implement: a heading's title must start with an uppercase letter and be at most 80 characters; its id (as a tuple of ints) must be greater than the previous accepted heading's id. Rejected matches stay in the body text.
- [ ] **Step 3:** Tests pass. Commit.

### Task 2: Sandbox hardening

**Files:** Modify `backend/app/verify.py`, `backend/tests/test_verify.py`

- [ ] **Step 1:** In the container script, bound compilation: `timeout -s KILL 10 gcc ...`; a compile timeout reports `compile_error`.
- [ ] **Step 2:** The `docker rm -f` cleanup gets its own `timeout=` and runs in a `finally` (any exception out of the `docker run` call still removes the named container).
- [ ] **Step 3:** Docker tests: after the timeout and fork-bomb tests, assert `docker ps -aq --filter name=<prefix>` is empty. Run `pytest -m docker`. Commit.

### Task 3: Store, grading and upload hardening

**Files:** Modify `backend/app/store.py`, `backend/app/api.py`, `backend/pyproject.toml`, tests

- [ ] **Step 1: Failing tests:**
  - uploading the identical PDF twice leaves `search`/`list_topics` results unchanged (no duplicate chunks); uploading different content with the same section id keeps both
  - grading accepts an answer equal (after normalizing whitespace/case) to either the key's answer or the question's `verify.expected_stdout`
  - an upload larger than 25 MB returns 413
- [ ] **Step 2:** Implement: chunk id = `f"{section.id}#{sha1(section.text)[:12]}"` with `upsert` (idempotent re-upload), order assigned only to new chunks; grading normalization as above; per-file size limit 25 MB → 413. Add a comment explaining the `tokenizers<1` pin.
- [ ] **Step 3:** Tests pass. Commit.

### Task 4: Difficulty levels and generation prompt refinement (backend)

**Files:** Modify `backend/app/schemas.py`, `backend/app/generate.py`, `backend/app/api.py`, `backend/scripts/eval.py`, tests

**Interfaces:**
- `Difficulty = Literal["standard", "hard", "challenge"]` in `schemas.py`; `Exam.difficulty: Difficulty = "standard"`
- `generate_exam(..., *, reference_texts=None, difficulty: Difficulty = "standard")`
- `POST /courses/{id}/exams` body gains `difficulty` (default `"standard"`; invalid → 422)
- `GET /difficulties` → `[{id, label, description}]` for the UI
- `scripts/eval.py --difficulty`

- [ ] **Step 1: Failing tests:** the generation system or user prompt contains level-specific guidance for each level (and different guidance per level); the returned `Exam.difficulty` matches; the API passes `difficulty` through, defaults to `standard`, rejects `"impossible"` with 422; `GET /difficulties` lists the three levels in order.
- [ ] **Step 2:** Implement level guidance as data (a dict in `generate.py`, one place), concrete to the course material:
  - `standard`: match the past exam's difficulty and length of code/trace.
  - `hard`: multi-step questions combining two concepts from the topic (e.g. loop + pointer arithmetic, switch + jump-table reconstruction), longer traces, signed/unsigned and sign-extension edge cases, larger stack frames.
  - `challenge`: adversarial edge cases (overflow, wraparound, conditional moves, reverse-engineering optimized assembly back to C, nested control flow), still answerable in exam time and still with a single checkable output.
- [ ] **Step 3:** Refine the generation prompt: put the stable instructions (format rules, verify rules, copy rule) first and the per-question parts (slot kind/points/format description, difficulty guidance, topic, context) after, so the stable prefix can be cached; tell the model the answer must be one exact value or line when the question is runnable. Keep the retry feedback.
- [ ] **Step 4:** Tests pass. Commit.

### Task 5: Frontend difficulty selector and UI fixes

**Files:** Modify `frontend/src/api.ts`, `frontend/src/pages/Topics.tsx`, `Exam.tsx`, `Key.tsx`, `App.tsx`, tests

- [ ] **Step 1: Failing tests (Vitest):** Topics renders the three levels from `GET /difficulties` as a radio group with `standard` selected by default and sends the chosen level when generating; the number-of-questions input rejects non-integers; Key shows the exam's difficulty.
- [ ] **Step 2:** Implement. Exam and Key headers show the level. "Start over" returns to Upload. Keep styling plain.
- [ ] **Step 3:** `npm test` and `npm run build` pass. Commit.

### Task 6: Test gaps, eval and deploy polish

**Files:** tests, `backend/scripts/eval.py`, `docs/DEPLOY.md`, `fly.toml`, `Dockerfile`

- [ ] **Step 1: Tests:** FakeLLM exhaustion raises LLMError; `get_llm` unknown provider raises LLMError; AnthropicLLM refusal → LLMError using a stub client (no network); retry prompt contains the validation error text; generate drop test asserts exact LLM/verifier call counts; LLMError on first attempt then success → kept.
- [ ] **Step 2:** eval: metrics show `n/a` when there is no data; `--out` creates parent directories.
- [ ] **Step 3:** Deploy: DEPLOY.md uses `--env-file` (chmod 600, never committed) and binds `127.0.0.1:8080:8080` behind the reverse proxy; `fly.toml` sets `[[vm]] memory = "1gb"`; the Dockerfile pre-downloads Chroma's default embedding model at build time.
- [ ] **Step 4:** All suites pass; `docker build -t examgen .` succeeds. Commit.
