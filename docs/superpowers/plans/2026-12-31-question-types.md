# Question Types Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Students choose which kinds of questions their practice exam has (multiple choice, true/false, select all, fill in the blank, open ended, page picture) and how many of each; every answer that can be run is sandbox-checked, the rest of the objective ones get an independent AI double-check, and grading follows the new scoring rules.

**Architecture:** A `format` on each question slot drives the prompt, the checks and the grading. `generate.py` plans the slots from the student's mix (or the past exam, or the classic mix), writes each question with format rules, runs format-specific checks, and double-checks objective questions it can't run. Page pictures come from a new `app/pages.py` that keeps uploaded PDFs per student and renders chosen pages; `llm.py` learns to send images. The frontend gets a question-types panel with forgiving count boxes and per-format answer inputs.

**Tech Stack:** Python 3.12, FastAPI, Pydantic v2, PyMuPDF, ChromaDB; React 19 + Vite + TypeScript, Vitest + Testing Library.

**Spec:** `docs/superpowers/specs/2026-12-31-security-question-types-social-design.md`, "Project 3: Question types". Builds on the Gemini plan (`2026-12-31-gemini.md`), whose `BusyError` must keep working.

## Global Constraints
- **Formats** (exact strings): `multiple_choice`, `true_false`, `select_all`, `fill_blank`, `open_ended`, `page_image`. Panel labels, in this order: "Multiple choice", "True/False", "Select all that apply", "Fill in the blank", "Open ended", "Page picture".
- **Counts:** each checked type 1–15; blank = 5; above 15 → 15; 0 or less → blank (5); digits or number words one–fifteen; a misspelling maps to the closest number word (edit distance ≤ 2), otherwise the default 5. The box shows what it understood, like "= 10". The server rejects any count outside 1–15 (422).
- **Total:** at most 60 questions. The panel shows "60 questions at most" and disables Generate when the counts add up to more; the server rejects more than 60 with 422 detail `"at most 60 questions per exam"`.
- **Nothing checked:** if the course has a saved past-exam profile, use its slots as they are (same number and kinds). Otherwise the classic mix: 5 `true_false`, 10 `multiple_choice`, 3 `open_ended`. The old "Number of questions" box is removed.
- **Answer keys:** `multiple_choice` and `page_image` → one letter `A`–`D` (4 choices); `true_false` → `true` or `false`; `select_all` → the correct letters, sorted, comma-separated (`"A,C"`), 4–6 choices; `fill_blank` → the text for the single `____` in the prompt; `open_ended` → text.
- **✅ verified only when code ran and the output matched.** True/False: the statement's claimed value is `claims[0]`; the program prints the real value; the key must be `true` exactly when they are equal. Select all: `claims[i]` is option i's claimed value; the program prints one line per option, in order; the key must be exactly the options whose line equals its claim. Multiple choice / page picture: the correct option's text must state `expected_stdout` (the existing `answer_states_output` rule).
- **AI double-check** for every `multiple_choice`, `true_false`, `select_all`, `page_image` and `fill_blank` question that has no `verify`: a separate request answers it without the key (with the image for page pictures). Different answer → reject (rewrite once, then drop). Same answer → badge `unverified`, `double_checked: true`, and the key shows "double-checked by a second AI pass". `open_ended` without `verify` stays as today (unverified, not double-checked). This narrows the spec's "everything that can't be run": free-text answers can't be compared reliably, and they aren't scored anyway.
- **Scoring:** `multiple_choice`, `true_false`, `select_all`, `page_image` always count. `fill_blank` and `open_ended` count only when `verified`. `select_all` is right only for exactly the right set. The grade response adds `uncounted` (how many questions weren't scored).
- **Page pictures:** pages from the picked topics' page ranges; prefer pages with images or drawings; never the same page twice in one exam; fewer pages than asked → make as many as there are. Rendered about 1000 px wide as JPEG, stored as a `data:image/jpeg;base64,...` URL in the question's `image` field, alt text `"Page N of the textbook"` (N = the PDF page number, 1-based).
- **Images unsupported:** if the provider rejects a request because of images, the API answers 422 `"This AI model can't read images; choose other question types"`.
- **Old exams** without `format` load as `open_ended`.
- Tests never call a real LLM or Supabase. Backend tests run in Docker (command in the Gemini plan). No inline `style` attributes (CSP). No new runtime dependencies.

## Review Focus
- A select-all answer sent as `"c, a"` or `"A,C,"`: grading compares sets of letters, so it's right.
- A true/false key of `"True"` or `" false "` from the model: normalize before comparing with what ran.
- A model that puts the blank as `___` (3) or `_____` (5): the check asks for exactly one run of 3+ underscores, and the prompt says to write `____`.
- A course uploaded before this change has no kept PDFs: page-picture questions for it say "re-upload the materials to use page pictures" (422) instead of crashing.
- A page-picture exam's JSON is large (several 100–200 KB images): it must still save and load; the key route returns it unchanged.

---

### Task 1: Formats on questions, and the new scoring rules

**Files:**
- Modify: `backend/app/schemas.py`, `backend/app/api.py` (`grade`)
- Test: `backend/tests/test_api.py`, `backend/tests/test_schemas.py` (create if missing)

**Interfaces:**
- Produces: `Format = Literal["multiple_choice", "true_false", "select_all", "fill_blank", "open_ended", "page_image"]` in `app.schemas`.
- Produces on `Question`: `format: Format = "open_ended"`, `choices: list[str] = []`, `claims: list[str] = []`, `image: str | None = None`, `double_checked: bool = False`.
- Produces on `QuestionSlot`: `format: Format = "open_ended"`.
- Produces: `POST /exams/{id}/grade` → `{"score", "total", "review", "uncounted"}`.

- [ ] **Step 1: Write the failing tests**
  - `test_old_question_reads_as_open_ended`: `Question.model_validate({...today's fields only...}).format == "open_ended"`.
  - `test_grade_counts_objective_formats` (test_api): save an exam with one unverified `multiple_choice` (answer `"B"`), one unverified `true_false` (`"false"`), one unverified `select_all` (`"A,C"`), one unverified `fill_blank`, one verified `open_ended`; grade with answers `{"b", "False", "c, a", "x", <right>}` → score counts MC + TF + select-all + open-ended, `uncounted == 1`.
  - `test_select_all_needs_exact_set`: `"A"` for key `"A,C"` scores 0.
- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement** the schema fields, then `grade`: skip (and count in `uncounted`) only `fill_blank`/`open_ended` that aren't `verified`; compare `select_all` as sets of letters (split on commas/whitespace, uppercase, drop empties); compare everything else with the existing `_norm` (plus `expected_stdout` for verified questions, as today).
- [ ] **Step 4: Run the full backend suite; all pass.**
- [ ] **Step 5: Commit** `"questions: formats and scoring rules"`.

---

### Task 2: Plan the slots from the student's mix

**Files:**
- Modify: `backend/app/generate.py`, `backend/app/api.py` (`ExamRequest`, `create_exam`)
- Test: `backend/tests/test_generate.py`, `backend/tests/test_api.py`

**Interfaces:**
- Consumes: `Format`, `QuestionSlot.format` (Task 1).
- Produces: `CLASSIC_MIX: dict[Format, int] = {"true_false": 5, "multiple_choice": 10, "open_ended": 3}` and `plan_slots(types: dict[Format, int], profile: StyleProfile | None) -> list[QuestionSlot]` in `app.generate`.
- Produces: `ExamRequest` = `topic_ids: list[str]`, `types: dict[Format, int] = {}`, `difficulty`. `num_questions` is removed.

- [ ] **Step 1: Write the failing tests**
  - `plan_slots({"multiple_choice": 2, "fill_blank": 1}, None)` → 3 slots with those formats, interleaved round-robin (MC, fill, MC), each with points 10 and a short description of the format.
  - `plan_slots({}, None)` → 18 slots matching `CLASSIC_MIX`.
  - `plan_slots({}, profile)` → exactly `profile.slots`, with `format` inferred from `kind` when it names one (`"multiple-choice"` → `multiple_choice`, `"true-false"`/`"true/false"` → `true_false`, `"fill-in…"` → `fill_blank`), else `open_ended`.
  - API: `types={"multiple_choice": 16}` → 422; `{"multiple_choice": 15, "true_false": 15, "select_all": 15, "fill_blank": 15, "open_ended": 1}` → 422 `"at most 60 questions per exam"`; `{"bogus": 2}` → 422.
- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement** `plan_slots`, and a Pydantic validator on `ExamRequest.types` for 1–15 each and ≤ 60 total. `create_exam` passes `plan_slots(req.types, saved_profile_or_None)` to `generate_exam`. `scripts/eval.py` keeps working (it builds its own profile).
- [ ] **Step 4: Run the full backend suite; all pass** (update existing tests that sent `num_questions`).
- [ ] **Step 5: Commit** `"questions: plan slots from the student's mix"`.

---

### Task 3: Write and check each format

**Files:**
- Modify: `backend/app/generate.py`
- Test: `backend/tests/test_generate.py`

**Interfaces:**
- Consumes: Task 1 fields, Task 2 slot formats.
- Produces: `FORMAT_RULES: dict[Format, str]` (per-format instructions appended to the user message as `Question format: <format>\n<rules>`; `SYSTEM` stays constant) and `check_format(q: Question, fmt: Format) -> str | None` (static checks; returns the rejection reason or None) and `key_matches_run(q: Question, stdout: str) -> str | None` (after a successful run) in `app.generate`.

- [ ] **Step 1: Write the failing tests** (FakeLLM replies + a fake verifier returning chosen stdout):
  - MC with 3 choices → rejected, then the second reply accepted.
  - MC whose correct option text doesn't state `expected_stdout` → rejected.
  - TF: claim `"12"`, program prints `12`, key `"true"` → verified; key `"false"` → rejected with a reason naming the printed value.
  - Select-all: 4 choices, claims `["3","5","7","9"]`, program prints `3\n4\n7\n8`, key `"A,C"` → verified; `"A"` → rejected.
  - Fill-blank with two `____` → rejected; with one → accepted.
  - Old-style call (no format) still behaves as today.
- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement** `FORMAT_RULES` (tell the model the exact key shape, the 4 / 4–6 choices, `claims` for TF and select-all with "the program prints the real value, one line per option", and `____` for the blank), `check_format`, `key_matches_run`, and wire both into `_make_question`: `check_format` before the existing checks, `key_matches_run` after `r.ok`. The rejection reasons feed the existing rewrite-once loop. The slot's `format` is copied onto the question.
- [ ] **Step 4: Run the full backend suite; all pass.**
- [ ] **Step 5: Commit** `"questions: write and check each format"`.

---

### Task 4: AI double-check for objective questions that can't run

**Files:**
- Modify: `backend/app/generate.py`
- Test: `backend/tests/test_generate.py`

**Interfaces:**
- Produces: `class Solve(BaseModel): answer: str` and `double_check(llm: LLM, q: Question, images: list[str] = []) -> str | None` (None when the independent answer matches the key; otherwise the reason).

- [ ] **Step 1: Write the failing tests**
  - MC without `verify`, key `"B"`, solver replies `{"answer": "b"}` → badge `unverified`, `double_checked` true, and the solver's prompt contains the question and choices but not the key.
  - Solver replies `"C"` → question rejected, rewritten once, and dropped when the rewrite also disagrees.
  - Select-all compares as letter sets; TF and fill-blank compare normalized text.
  - `open_ended` without `verify` → no solver call (FakeLLM call count unchanged).
  - A `ProviderError`/`BusyError` from the solver propagates (not swallowed as a rejection).
- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement** `double_check` with a fixed system prompt ("Answer this exam question. Reply with only the answer in the requested shape.") and call it in `_make_question` where `q.verify is None` for the five formats in the Global Constraints.
- [ ] **Step 4: Run the full backend suite; all pass.**
- [ ] **Step 5: Commit** `"questions: AI double-check when nothing can run"`.

---

### Task 5: Send images to the model

**Files:**
- Modify: `backend/app/llm.py`, `backend/app/api.py` (exception handler)
- Test: `backend/tests/test_llm.py`, `backend/tests/test_api.py`

**Interfaces:**
- Produces: `LLM.complete_json(system, user, schema, images: Sequence[str] = ())` — `images` are `data:` URLs. `FakeLLM.calls` entries become `(system, user, images)`; update existing assertions.
- Produces: `class ImagesNotSupported(ProviderError)`; API → 422 `"This AI model can't read images; choose other question types"`.

- [ ] **Step 1: Write the failing tests**
  - OpenAI: with one image, the user message `content` is a list: a text part, then `{"type": "image_url", "image_url": {"url": <data url>}}`. Without images it stays a plain string (local LM Studio keeps working).
  - Anthropic: an `{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": <b64>}}` block before the text.
  - A 400 status error on a request that had images → `ImagesNotSupported`; the same 400 without images → plain `ProviderError`.
  - API: an LLM raising `ImagesNotSupported` during exam creation → 422 with the exact message.
- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement** in `BaseLLM.complete_json` (pass `images` through to `_raw`, including on the invalid-JSON retry) and both providers' `_raw`.
- [ ] **Step 4: Run the full backend suite; all pass.**
- [ ] **Step 5: Commit** `"llm: send images"`.

---

### Task 6: Page-picture questions

**Files:**
- Create: `backend/app/pages.py`
- Modify: `backend/app/schemas.py` (`Section.source`), `backend/app/store.py` (keep `source` in metadata), `backend/app/api.py` (`upload_materials` keeps the PDFs; `create_exam` passes the materials folder), `backend/app/generate.py`
- Test: `backend/tests/test_pages.py`, `backend/tests/test_generate.py`, `backend/tests/test_api.py`

**Interfaces:**
- Produces: `Section.source: str = ""` — the kept file's name, `<sha1 of bytes, 12 hex>.pdf`, inside `DATA_DIR/courses/<user>/<course>/materials/`. Images and non-PDF uploads keep `source = ""` (no page pictures from them).
- Produces in `app.pages`: `page_ranges(sections: list[Section]) -> dict[str, list[tuple[str, int]]]` (topic id → `(source, page)` candidates, from each section's page up to the next section's page in the same source), `pick_pages(materials: Path, candidates: list[tuple[str, int]], n: int) -> list[tuple[str, int]]` (prefers pages where `page.get_images()` or `page.get_drawings()` is non-empty; no repeats), `render_page(pdf: Path, page: int) -> str` (JPEG data URL, ~1000 px wide).
- Produces: `generate_exam(..., materials: Path | None = None)`; `page_image` slots get one picked page each; the image goes to the model (Task 5) and to `Question.image`, the page number into the alt text via the frontend.

- [ ] **Step 1: Write the failing tests**
  - `test_pages.py`: build a 3-page PDF in the test with PyMuPDF (page 2 has a drawn rectangle); `pick_pages` with n=1 picks page 2; n=5 returns 3 distinct pages; `render_page` returns a `data:image/jpeg;base64,` string whose decoded image is ~1000 px wide.
  - Upload keeps the PDF once (same bytes twice → one file) and sections carry `source`.
  - `generate_exam` with a `page_image` slot passes exactly one image to FakeLLM and stores it on the question; a course with no kept PDFs → `ValueError("re-upload the materials to use page pictures")` → API 422.
- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement.** Pages are numbered 1-based everywhere outside PyMuPDF.
- [ ] **Step 4: Run the full backend suite; all pass.**
- [ ] **Step 5: Commit** `"questions: page pictures"`.

---

### Task 7: Question-types panel on the Topics page

**Files:**
- Create: `frontend/src/count.ts`, `frontend/src/count.test.ts`, `frontend/src/pages/QuestionTypes.tsx`
- Modify: `frontend/src/api.ts` (`Format`, `Question` fields, `createExam(course, topic_ids, types, difficulty)`, `GradeResult.uncounted`), `frontend/src/pages/Topics.tsx`, `frontend/src/pages/Topics.test.tsx`, `frontend/src/index.css`

**Interfaces:**
- Produces: `parseCount(text: string): number` (always 1–15, per Global Constraints) in `count.ts`.
- Produces: `<QuestionTypes value={Record<Format, string>} onChange=... />` — the raw text per checked type; Topics turns it into `types` with `parseCount` only for checked boxes.

- [ ] **Step 1: Write the failing tests**
  - `parseCount`: `"10"`→10, `"ten"`→10, `"tne"`→10, `"Fifteen"`→15, `"20"`→15, `"0"`→5, `""`→5, `"banana"`→5, `" 7 "`→7.
  - Topics: checking "Fill in the blank" shows a "How many?" box; typing `ten` shows `= 10`; Generate sends `types: {fill_blank: 10}`; nothing checked sends `types: {}` and the page says the exam follows the past exam, or the classic mix (5 True/False, 10 Multiple choice, 3 Open ended) when there's none; five types at 15 shows "60 questions at most" and disables Generate; the old number box is gone.
- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement.** The panel sits beside the topic list and drops below it on narrow screens (CSS grid + media query). Each count box has a label (`How many Multiple choice questions?`) for screen readers.
- [ ] **Step 4: Run `npm test` and `npm run build`; all pass.**
- [ ] **Step 5: Commit** `"frontend: question types panel"`.

---

### Task 8: Answer each format, and show the key and score

**Files:**
- Modify: `frontend/src/pages/Exam.tsx`, `frontend/src/pages/Key.tsx`, `frontend/src/pages/Review.tsx`, their tests, `frontend/src/index.css`

**Interfaces:**
- Consumes: `Question.format`, `choices`, `image`, `double_checked`; `GradeResult.uncounted`.

- [ ] **Step 1: Write the failing tests**
  - Exam: MC shows 4 radio buttons labelled `A. <text>`…; TF shows True/False radios; select-all shows checkboxes and submits `"A,C"`; fill-blank renders the prompt with an inline text box where `____` was (labelled `Answer q3`); page picture shows `<img alt="Page N of the textbook">` above its radios; open ended keeps the textarea.
  - Key: shows each question's choices with the correct one marked, and the text "double-checked by a second AI pass" when `double_checked`.
  - Review: "Score 7 / 9" plus "2 questions weren't counted: unchecked free-text answers" when `uncounted` is 2.
- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement.** Each input group is a `fieldset` with a `legend` (the question id) for keyboard and screen-reader users.
- [ ] **Step 4: Run `npm test` and `npm run build`; all pass.**
- [ ] **Step 5: Commit** `"frontend: answer each question format"`.

---

### Task 9: Docs

**Files:**
- Modify: `README.md`, `AGENTS.md`

- [ ] **Step 1:** README: the six formats, how each is checked (✅ run-checked / ○ double-checked / ○ unverified), what counts toward the score, the 60-question cap, and that page pictures need a model that reads images (Gemini, Claude; not the local Qwen).
- [ ] **Step 2:** AGENTS.md current status and test counts.
- [ ] **Step 3: Commit** `"docs: question types"`.
