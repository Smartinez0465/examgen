# Practice Exam Generator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A web app that turns course PDFs and a past exam into new practice exams whose runnable answers are verified by actually executing code.

**Architecture:** A FastAPI backend handles ingest (PDF → sections), retrieval (Chroma), and generation (an LLM with JSON-schema outputs), then sends each runnable question through a network-less Docker gcc sandbox. A React (Vite) frontend walks the user through Upload → Topics → Exam → Key → Review.

**Tech Stack:** Python 3.12, FastAPI, Pydantic v2, PyMuPDF, pytesseract, ChromaDB, Anthropic or OpenAI SDK, Docker (gcc), pytest; React + Vite + TypeScript; deployed on Fly.io.

**Spec:** `docs/2026-12-18-practice-exam-generator-design.md`

## Global Constraints

- Each answer gets exactly one badge: `verified`, `unverified`, or `rejected`. A question is `verified` only if the sandbox ran it and its output matched.
- When verification fails: regenerate once, then drop the question.
- Every question carries a `source_section` (e.g. `"3.6.8"`).
- No verbatim copying: a generated question may not share a 12-word run with any uploaded text.
- Sandbox: `--network none`, 5 s wall clock, 256 MB memory, read-only root filesystem, x86-64 gcc.
- All LLM calls go through `app/llm.py`, so the provider can be swapped (a local GPU model later).
- Tests never call a real LLM. They use `FakeLLM`.

## Review Focus

1. **Scanned PDF or screenshot with no text layer.** Expect OCR to kick in rather than producing empty sections. → Task 1 test.
2. **LLM returns malformed JSON or JSON that doesn't match the schema.** Expect one retry, then a clear error, never a crash. → Task 3 test.
3. **Generated code that loops forever or fork-bombs.** Expect the sandbox to time out and the question to be marked `rejected`. → Task 5 test.
4. **The sandbox runs fine, but its output disagrees with the question's stated answer.** Expect `rejected`, not `verified`. → Task 5 test.
5. **Topics are selected, or no past exam is uploaded.** Expect a default style profile and a clear message for topics with no matching sections. → Tasks 4 and 6 tests.

---

## File Structure

```
backend/
  app/
    schemas.py      # all Pydantic models shared across modules
    ingest.py       # PDF/image -> list[Section]
    store.py        # Chroma index + search
    llm.py          # provider wrapper + FakeLLM
    profile.py      # past exam -> StyleProfile
    verify.py       # VerifySpec -> VerifyResult via Docker
    generate.py     # StyleProfile + topics -> Exam
    api.py          # FastAPI routes
  sandbox/Dockerfile
  scripts/eval.py
  tests/
frontend/           # Vite React TS app
fly.toml
```

---

### Task 1: Repo setup + PDF ingest

**Files:** Create `backend/pyproject.toml`, `backend/app/schemas.py`, `backend/app/ingest.py`, `backend/tests/test_ingest.py`, `backend/tests/fixtures/` (a 2-page text PDF with headings "3.6.7 Loops" and "3.6.8 Switch Statements", and a PNG of the same text).

**Interfaces:**
- Produces: `Section(id: str, title: str, text: str, page: int)` in `schemas.py`; `extract_sections(path: Path) -> list[Section]`

- [ ] **Step 1:** `git init`. Create `pyproject.toml` with the dependencies above. `pip install -e .[dev]`. Also install Tesseract on the system (`apt install tesseract-ocr` / `brew install tesseract`).
- [ ] **Step 2: Write failing tests**
```python
def test_splits_on_section_headings():
    secs = extract_sections(FIX / "ch3_sample.pdf")
    assert [s.id for s in secs] == ["3.6.7", "3.6.8"]
    assert "switch" in secs[1].text.lower()

def test_image_falls_back_to_ocr():
    secs = extract_sections(FIX / "ch3_sample.png")
    assert any(s.id == "3.6.8" for s in secs)
```
- [ ] **Step 3:** Run `pytest tests/test_ingest.py -v`. Expected: FAIL (ImportError).
- [ ] **Step 4:** Implement `extract_sections`. Use PyMuPDF `page.get_text()`; when a page returns under 20 characters, or the input is an image, use `pytesseract.image_to_string` instead. Split on the regex `^(\d+(?:\.\d+){1,3})\s+(.+)$` (multiline).
- [ ] **Step 5:** Run the tests. Expected: PASS.
- [ ] **Step 6:** Commit: `git commit -am "ingest: PDF/image to sections"`

### Task 2: Retrieval store

**Files:** Create `backend/app/store.py`, `backend/tests/test_store.py`

**Interfaces:**
- Consumes: `Section`
- Produces: `index_sections(course_id: str, sections: list[Section]) -> None`; `search(course_id: str, query: str, k: int = 4) -> list[Section]`; `list_topics(course_id: str) -> list[Section]` (id + title, text empty)

- [ ] **Step 1: Failing test**: index the two fixture sections, then `search(c, "jump table")[0].id == "3.6.8"`, and `list_topics` returns both ids in order.
- [ ] **Step 2:** Run it. Expected: FAIL.
- [ ] **Step 3:** Implement it with `chromadb.PersistentClient(path=DATA_DIR)`, one collection per course, the default embedding function, and section metadata stored with each chunk.
- [ ] **Step 4:** Run it. Expected: PASS. Commit.

### Task 3: LLM wrapper + question schemas

**Files:** Modify `schemas.py`; create `backend/app/llm.py`, `backend/tests/test_llm.py`

**Interfaces:**
- Produces in `schemas.py`:
  - `VerifySpec(language: Literal["c","asm"], source: str, stdin: str = "", expected_stdout: str)`
  - `Question(id: str, kind: str, points: int, prompt: str, answer: str, source_section: str, verify: VerifySpec | None, badge: Literal["verified","unverified","rejected"] = "unverified")`
  - `QuestionSlot(kind: str, points: int, description: str)`
  - `StyleProfile(slots: list[QuestionSlot])`
  - `Exam(id: str, course_id: str, questions: list[Question])`
- Produces in `llm.py`: `class LLM(Protocol): def complete_json(self, system: str, user: str, schema: type[T]) -> T`; `AnthropicLLM` / `OpenAILLM`; `FakeLLM(responses: list[str])`; `get_llm() -> LLM` (provider picked by the `LLM_PROVIDER` env var); `class LLMError(Exception)`.

- [ ] **Step 1: Failing tests**
```python
def test_parses_valid_json():
    llm = FakeLLM(['{"slots":[{"kind":"switch","points":10,"description":"x"}]}'])
    assert llm.complete_json("s","u",StyleProfile).slots[0].points == 10

def test_retries_once_then_raises():
    llm = FakeLLM(["not json", "{}"])
    with pytest.raises(LLMError):
        llm.complete_json("s","u",StyleProfile)
```
- [ ] **Step 2:** Run. FAIL.
- [ ] **Step 3:** Put the retry-once logic in a base class shared by every provider. Validate with `schema.model_validate_json`; on failure, re-ask once with the validation error added to the prompt.
- [ ] **Step 4:** Run. PASS. Commit.

### Task 4: Style profile from a past exam

**Files:** Create `backend/app/profile.py`, `backend/tests/test_profile.py`

**Interfaces:**
- Consumes: `LLM`, `StyleProfile`
- Produces: `build_style_profile(exam_text: str | None, llm: LLM) -> StyleProfile`; `DEFAULT_PROFILE: StyleProfile` (5 slots × 20 pts: trace, fill-in-C, short-answer, multiple-choice, layout)

- [ ] **Step 1: Failing tests:** with `FakeLLM` returning 7 slots totaling 100, the profile has 7 slots and `sum(points)==100`; with `exam_text=None`, the result is `DEFAULT_PROFILE` and the LLM is never called.
- [ ] **Step 2:** Run. FAIL. **Step 3:** Implement. The system prompt asks for one slot per exam question, recording its kind, points and format. **Step 4:** Run. PASS. Commit.

### Task 5: Sandbox verifier

**Files:** Create `backend/sandbox/Dockerfile` (`FROM gcc:14`, non-root user), `backend/app/verify.py`, `backend/tests/test_verify.py` (marked `@pytest.mark.docker`)

**Interfaces:**
- Consumes: `VerifySpec`
- Produces: `VerifyResult(ok: bool, stdout: str, reason: str)`; `run_verify(spec: VerifySpec) -> VerifyResult`

- [ ] **Step 1: Failing tests**
```python
def test_correct_c_program_passes():
    r = run_verify(VerifySpec(language="c", source='#include <stdio.h>\nint main(){printf("42");}', expected_stdout="42"))
    assert r.ok

def test_wrong_answer_rejected():
    r = run_verify(VerifySpec(language="c", source='int main(){return 0;}', expected_stdout="42"))
    assert not r.ok and r.reason == "mismatch"

def test_infinite_loop_times_out():
    r = run_verify(VerifySpec(language="c", source="int main(){for(;;);}", expected_stdout=""))
    assert not r.ok and r.reason == "timeout"

def test_asm_function_with_c_harness():
    # source holds a .s defining long f(long) plus a // HARNESS: block in C that calls it
    ...  # expected_stdout from calling f(5)
```
- [ ] **Step 2:** `docker build -t examgen-sandbox backend/sandbox`, then `pytest -m docker -v`. Expected: FAIL.
- [ ] **Step 3:** Implement it with `subprocess.run(["docker","run","--rm","--network","none","--memory","256m","--read-only","--tmpfs","/tmp", "-i","examgen-sandbox","sh","-c", ...], timeout=5)`. The source goes in through stdin. Compare outputs with `.strip()` applied to both sides. Return reasons from `{"mismatch","timeout","compile_error"}`, or `""` when it passes.
- [ ] **Step 4:** Run. PASS. Commit.

### Task 6: Exam generator

**Files:** Create `backend/app/generate.py`, `backend/tests/test_generate.py`

**Interfaces:**
- Consumes: `search`, `LLM`, `run_verify`, `StyleProfile`, `Question`, `Exam`
- Produces: `generate_exam(course_id: str, profile: StyleProfile, topic_ids: list[str], llm: LLM, verifier=run_verify) -> Exam`; `shares_long_run(a: str, b: str, n: int = 12) -> bool`

- [ ] **Step 1: Failing tests** (`FakeLLM` plus a stub verifier):
  - a passing verify → `badge == "verified"`
  - first verify fails, second passes → `verified`, and the LLM is called twice for that slot
  - both fail → the question is dropped from the exam
  - `verify is None` → `unverified`
  - a question that copies 12+ words from the retrieved section → regenerated
  - a topic id with no sections → `ValueError("no material for topic 3.10.4")`
- [ ] **Step 2:** Run. FAIL.
- [ ] **Step 3:** Implement. For each slot, pick topics round-robin, retrieve the context with `search`, ask for a `Question`, run the copy check, then the verify step, then retry once. Number the questions `q1..qn`.
- [ ] **Step 4:** Run. PASS. Commit.

### Task 7: API

**Files:** Create `backend/app/api.py`, `backend/tests/test_api.py` (FastAPI `TestClient`, `FakeLLM` injected via a dependency override)

**Interfaces:**
- `POST /courses/{course_id}/materials` (multipart files) → `{"sections": int}`
- `POST /courses/{course_id}/past-exam` (file) → `StyleProfile`
- `GET /courses/{course_id}/topics` → `list[{id, title}]`
- `POST /courses/{course_id}/exams` `{topic_ids, num_questions}` → `Exam` (answers hidden)
- `GET /exams/{exam_id}/key` → `Exam` (with answers and badges)
- `POST /exams/{exam_id}/grade` `{answers: {qid: str}}` → `{score, review: list[section_id]}`. Exact-match grading after `.strip().lower()`; `unverified` questions go to self-grading and are left out of the score.

- [ ] **Step 1:** Write one failing test per route that runs the happy path end to end using the fixture PDF. **Step 2:** Run. FAIL. **Step 3:** Implement. Store exams as JSON in `DATA_DIR/exams/`. **Step 4:** Run. PASS. Commit.

### Task 8: Frontend

**Files:** `frontend/` from `npm create vite@latest frontend -- --template react-ts`; pages `Upload.tsx`, `Topics.tsx`, `Exam.tsx`, `Key.tsx`, `Review.tsx`; `src/api.ts` (typed fetch wrappers for the Task 7 routes)

- [ ] **Step 1:** Write a Vitest test for `Key.tsx`: it renders a green "Verified", a gray "Unverified" and a red "Rejected" badge from a mock `Exam`. **Step 2:** Run. FAIL. **Step 3:** Build the five pages. Questions with code use a `<pre>` block. **Step 4:** Tests pass. Manually run through the full flow with your CS350 PDF against `uvicorn app.api:app`. Commit.

### Task 9: Eval script

**Files:** Create `backend/scripts/eval.py`

- [ ] **Step 1:** Write `python scripts/eval.py --course cs350 --runs 10`. It generates 10 exams and prints: the % verified among runnable questions, the % dropped, the duplicate-question rate (identical prompts across exams), and the slot-mix distance from the profile (L1 over kinds). **Step 2:** Run it against real CS350 material and save the output to `docs/eval-results.md`. These are your resume numbers. Commit.

### Task 10: Deploy

**Files:** `Dockerfile` (backend + built frontend), `fly.toml`

- [ ] **Step 1:** Deploy with `fly launch`. Set `LLM_PROVIDER` and the API key with `fly secrets set`. The sandbox needs Docker inside the VM, so use a Fly Machine with `docker` installed. If that's a hassle, run the backend on a $5 VPS instead. **Step 2:** Upload the CS350 material on the live site and generate one exam. **Step 3:** Add the link and the eval numbers to your README and resume. Commit.
