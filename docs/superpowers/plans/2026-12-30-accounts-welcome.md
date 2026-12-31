# Accounts, Welcome Page and Logo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Students sign up or log in with Supabase before using ExamGen. Each student's courses and exams are private. Logged-out visitors see a friendly welcome page with an original robot logo and a "How it works" explainer.

**Architecture:**
- **Login checks:** the backend checks every request's Supabase access token by calling Supabase's `GET /auth/v1/user`, using only Python's standard library (`urllib`). It then scopes all storage to that user id.
- **Logins in the frontend:** `@supabase/supabase-js` handles sign-up, login and the session. `api.ts` adds the token to every call.
- **Navigation:** no router. `App.tsx` keeps switching screens with state, as it does today.

**Tech Stack:** FastAPI, Python stdlib `urllib`, React 19 + Vite + TypeScript, `@supabase/supabase-js`, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-12-30-accounts-welcome-design.md`

## Global Constraints
- Only Supabase's **publishable** key may appear in the frontend, the repo or the Docker image. Never use a service-role or secret key anywhere.
- Tests never call real Supabase or a real LLM. Backend tests override `current_user`; frontend tests mock `src/auth.ts` and `fetch`.
- **Every API route except `GET /difficulties` requires `Authorization: Bearer <token>`.** A missing or invalid token returns 401 with detail `"not logged in"`. If Supabase can't be reached, return 503 with detail `"login service unavailable"`.
- **Configuration names:**
  - Backend env: `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`.
  - Frontend build env: `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`.
- **Per-user storage.** A user's data lives under their Supabase user id `<uid>`:
  - The store key for a course is `f"{uid}_{course_id}"`.
  - The course folder is `DATA_DIR/courses/<uid>/<course_id>/`.
  - Exams are saved at `DATA_DIR/exams/<uid>/<exam_id>.json`.
  - Another user's exam id returns 404, exactly like a missing one.
- An `Exam` returned to the client keeps the plain `course_id` the student typed, never the `<uid>_` key.
- Existing rules still hold: verify badges, sandbox limits, LLM calls only through `llm.py`, and the 12-word copy check.
- Accessibility basics: every input has a label, focus outlines stay visible, and text contrast is at least 4.5:1.

## Review Focus
1. **An expired or revoked session mid-flow:** the API answers 401. The app should sign the student out and show the login card with "Your session ended. Please log in again." Owner: Task 3, test `api signs out on 401`; Task 5, test `session ended message`.
2. **Logging in before confirming the email:** Supabase rejects it with "Email not confirmed". The card should show that message in plain words and keep the typed email. Owner: Task 5, test `login error is shown`.
3. **Supabase is down or unreachable from the server:** expect a 503 "login service unavailable", not a crash or a 500. Owner: Task 1, test `test_supabase_unreachable_is_503`.
4. **Two students using the same course name, such as `cs350`:** each sees only their own topics and exams. Owner: Task 2, test `test_users_are_isolated`.
5. **Reloading the page while logged in:** the student stays logged in and goes straight to the app, not the welcome page. Owner: Task 5, test `existing session skips welcome`.

---

### Task 1: Backend login check

**Files:**
- Create: `backend/app/auth.py`
- Test: `backend/tests/test_auth.py`

**Interfaces:**
- Produces: `current_user(authorization: str | None = Header(None)) -> str`, a FastAPI dependency that returns the Supabase user id (the `id` field of `/auth/v1/user`).

- [ ] **Step 1: Write the failing tests** in `backend/tests/test_auth.py`. Monkeypatch `app.auth.urllib.request.urlopen` and set the env with `monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")` and `monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "pk")`.
  - `test_valid_token_returns_user_id`: the fake `urlopen` returns a body of `{"id": "u1", "email": "a@b.c"}`. Then `current_user("Bearer tok") == "u1"`. The request it received has the URL `https://x.supabase.co/auth/v1/user`, the header `Authorization: Bearer tok` and the header `apikey: pk`.
  - `test_missing_or_malformed_header_is_401`: for each of `None`, `""`, `"tok"` and `"Basic tok"`, the call raises `HTTPException` with status 401 and detail `"not logged in"`, and `urlopen` is never called.
  - `test_rejected_token_is_401`: `urlopen` raises `urllib.error.HTTPError` with code 401 (and again with 403). The result is 401 `"not logged in"`.
  - `test_supabase_unreachable_is_503`: `urlopen` raises `urllib.error.URLError("down")`. The result is 503 `"login service unavailable"`.
  - `test_unconfigured_is_503`: `SUPABASE_URL` is unset. The result is 503 `"login service unavailable"`.

- [ ] **Step 2: Run and see them fail**
  Run: `python -m pytest tests/test_auth.py -v` (from `backend/`; on this PC run it in Docker, see Task 6, Step 1).
  Expected: FAIL with `ModuleNotFoundError: app.auth`.

- [ ] **Step 3: Implement `current_user` in `backend/app/auth.py`.**
  - Accept the `Bearer` scheme case-insensitively.
  - Read the env at call time, so tests can set it.
  - Use `urllib.request.urlopen(req, timeout=5)`.
  - Any other `HTTPError` status from Supabase (such as a 5xx) is a 503.

- [ ] **Step 4: Run and see them pass**
  Run: `python -m pytest tests/test_auth.py -v`. Expected: 5 passed.

- [ ] **Step 5: Commit**
  `git add backend/app/auth.py backend/tests/test_auth.py && git commit -m "auth: check Supabase login on the server"`

### Task 2: Private data per user

**Files:**
- Modify: `backend/app/api.py`
- Test: `backend/tests/test_api.py`

**Interfaces:**
- Consumes: `current_user` from Task 1.
- Produces: the same routes and request/response shapes as today, plus the auth rule. The frontend's calls don't change.

- [ ] **Step 1: Update the tests.**
  - **Fixture:** the `env` fixture sets `app.dependency_overrides[current_user] = lambda: state["user"]`, with `state["user"] = "user-a"`. All existing tests keep passing unchanged.
  - Add `test_users_are_isolated`:
    - As user-a, upload materials and a past exam to `cs350`, then create an exam.
    - Switch `state["user"] = "user-b"`.
    - `GET /courses/cs350/topics` returns `[]`.
    - `GET /exams/<id>/key` returns 404.
    - `POST /exams/<id>/grade` returns 404.
    - Creating an exam for `cs350` as user-b falls back to `DEFAULT_PROFILE`, because user-a's profile isn't visible to user-b.
  - Add `test_exam_keeps_plain_course_id`: the created exam's `course_id == "cs350"`, both in the POST response and in the `/key` response.
  - Add `test_routes_need_login`:
    - Remove the `current_user` override.
    - Each of `GET /courses/cs350/topics`, `POST /courses/cs350/materials`, `POST /courses/cs350/past-exam`, `POST /courses/cs350/exams`, `GET /exams/e/key` and `POST /exams/e/grade`, sent without a header, returns 401.
    - `GET /difficulties` returns 200.

- [ ] **Step 2: Run and see the new tests fail**
  Run: `python -m pytest tests/test_api.py -v`.
  Expected: the 3 new tests fail; the old ones pass.

- [ ] **Step 3: Implement it in `api.py`.**
  - Add `user: str = Depends(current_user)` to every route except `difficulties`.
  - Change the helpers to `_course_dir(user, course_id)` and `_exam_path(user, exam_id)`, using the paths in Global Constraints.
  - Pass `f"{user}_{course_id}"` as the course key to `store.index_sections`, `store.list_topics` and `generate_exam`.
  - Before saving the exam, reset its `course_id` to the plain id.
  - `store.py` doesn't change: the user id contains only `[0-9a-f-]`, so the key stays a valid Chroma name.

- [ ] **Step 4: Run all backend tests**
  Run: `python -m pytest`. Expected: all pass (105 existing plus 8 new).

- [ ] **Step 5: Commit**
  `git commit -am "api: require login and keep each user's courses and exams private"`

### Task 3: Frontend login module and token on API calls

**Files:**
- Create: `frontend/src/auth.ts`
- Modify: `frontend/src/api.ts`, `frontend/package.json` (add `@supabase/supabase-js`)
- Test: `frontend/src/api.test.ts`

**Interfaces:**
- Produces, from `src/auth.ts` (the only file that imports `@supabase/supabase-js`):
  - `signUp(email: string, password: string): Promise<void>`
  - `signIn(email: string, password: string): Promise<void>`
  - `signOut(): Promise<void>`
  - `getSession(): Promise<{ email: string; token: string } | null>`
  - `onAuthChange(cb: (s: { email: string; token: string } | null) => void): () => void` (returns the unsubscribe function)
- Errors are thrown as `Error`, with Supabase's message unchanged.
- The client is built from `import.meta.env.VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY`. `signUp` passes `emailRedirectTo: window.location.origin`.

- [ ] **Step 1: Write the failing tests** in `src/api.test.ts`. Use `vi.mock("./auth")` with `getSession` resolving to `{ email: "a@b.c", token: "tok" }`, and a stubbed `fetch`.
  - `api sends the bearer token`: after `getTopics("cs350")`, the fetch init's headers contain `Authorization: Bearer tok`.
  - `api signs out on 401`: fetch returns 401 `{"detail":"not logged in"}`. `getTopics` rejects, and `signOut` was called once.

- [ ] **Step 2: Run and see them fail**
  Run: `npm test -- api.test`. Expected: FAIL, because there is no Authorization header and `auth.ts` is missing.

- [ ] **Step 3: Implement `auth.ts`, and change `call()` in `api.ts`.**
  - Merge `Authorization: Bearer <token>` into the request headers when there is a session. Keep any existing headers, such as `Content-Type`.
  - On a 401, `await signOut()` before throwing.

- [ ] **Step 4: Run all frontend tests**
  Run: `npm test`. Expected: all pass. Existing tests that stub `fetch` may need `vi.mock("./auth")` (or `../auth`), with `getSession` resolving to a session.

- [ ] **Step 5: Commit**
  `git add -A frontend && git commit -m "frontend: Supabase login module; send the token with every API call"`

### Task 4: Robot logo, new look, and the welcome page

**Files:**
- Create: `frontend/public/robot.svg`, `frontend/src/pages/Welcome.tsx`
- Modify: `frontend/src/index.css` (full restyle), `frontend/index.html` (add `<link rel="icon" type="image/svg+xml" href="/robot.svg">`)
- Test: `frontend/src/pages/Welcome.test.tsx`

**Interfaces:**
- Produces: `Welcome({ onSignUp, onLogIn }: { onSignUp: () => void; onLogIn: () => void })`.
- Shared CSS classes that Task 5 reuses: `.topbar`, `.brand`, `.card`, `.btn`, `.btn-secondary`.

**The logo** (`robot.svg`, viewBox `0 0 64 64`, original artwork):
- A rounded robot head, with an antenna whose tip is a check mark.
- A face like an exam sheet: two round eyes above three short horizontal "text" lines.
- One accent color plus dark outline strokes.
- No text inside the SVG.
- `<img src="/robot.svg" alt="ExamGen robot logo">` wherever it's shown.

**Look:**
- Warm off-white page background; white `.card` with about 16px radius and a soft shadow.
- The accent color, taken from the robot, is used for `.btn` and links, and must reach at least 4.5:1 contrast with white text.
- System sans-serif font, comfortable line height, sizes for headings and body text, and a layout that works at 360px wide.
- The existing classes keep working: `.q`, `.row`, `.error`, `pre`, `textarea`, `label`.

**Exact copy for the welcome page:**
- Top bar: the logo, "ExamGen", and a "Log in" button.
- Hero:
  - `<h1>`: "Practice exams that check their own answers"
  - Paragraph: "Upload your textbook or lecture slides and a past exam. ExamGen writes brand-new practice exams in the same style, then tests the answers by actually running the code, so you study from a key you can trust."
  - Buttons: "Sign up" (primary) and "Log in" (secondary).
- `<h2>` "How it works", with four numbered steps, each a title plus one sentence:
  1. "Upload your material": "Add textbook chapters, slides or screenshots, plus a past exam so new questions match its style."
  2. "Pick topics and a level": "Choose the sections to study and a difficulty: Standard, Hard or Challenge."
  3. "Take the exam": "Answer fresh questions written for you, never copied from your material."
  4. "Get a checked answer key": "Every ✅ answer was compiled and run in a locked-down sandbox, and each question names the textbook section to review."
- `<h2>` "What “verified” means", then: "A ✅ means ExamGen ran the code and the output matched the key. A ○ means the question is conceptual and can't be run, so it's honestly marked as unchecked. Answers that fail the check are rewritten once, then dropped."
- Bottom section:
  - `<h2>`: "Ready to start studying?"
  - Paragraph: "Create a free account and make your first practice exam in minutes."
  - A "Sign up" button.

- [ ] **Step 1: Write the failing tests** in `Welcome.test.tsx`:
  - `welcome shows the pitch and steps`: the heading "Practice exams that check their own answers" is present, "How it works" is present with 4 list items, "Ready to start studying?" is present, and the image with alt "ExamGen robot logo" is present.
  - `sign up buttons call onSignUp`: there are 2 buttons named "Sign up", and clicking each one calls `onSignUp`.
  - `log in buttons call onLogIn`: there are 2 buttons named "Log in" (top bar and hero), and clicking one calls `onLogIn`.

- [ ] **Step 2: Run and see them fail**
  Run: `npm test -- Welcome`. Expected: FAIL, because the module is missing.

- [ ] **Step 3: Implement `robot.svg`, `Welcome.tsx`, `index.css` and the favicon link.**

- [ ] **Step 4: Run all frontend tests and build**
  Run: `npm test && npm run build`. Expected: all pass, and the build succeeds.

- [ ] **Step 5: Commit**
  `git add -A frontend && git commit -m "frontend: robot logo, new look, welcome page"`

### Task 5: Auth card and app wiring

**Files:**
- Create: `frontend/src/pages/AuthCard.tsx`, `frontend/src/pages/AuthCard.test.tsx`
- Modify: `frontend/src/App.tsx`, `frontend/src/App.test.tsx`

**Interfaces:**
- Consumes: `auth.ts` (Task 3); `Welcome` and the CSS classes (Task 4).
- Produces: `AuthCard({ mode, notice, onBack }: { mode: "signup" | "login"; notice?: string; onBack: () => void })`. The card switches between modes internally. A successful login comes back to `App` through `onAuthChange`, so the card has no `onDone`.

**Behavior:**
- **The card:**
  - Heading "Create your account" or "Log in".
  - An Email field (`type=email`, required) and a Password field (`type=password`, `minLength=6`). The submit button is labeled "Sign up" or "Log in".
  - A link-style button to switch modes ("Already have an account? Log in" or "New here? Sign up"), and a "Back" button that calls `onBack`.
- **After a successful sign-up,** the form is replaced by: "Check your email to confirm your account, then log in."
- **On an error,** `.error` shows the error's message, and the fields keep their values.
- **`App`:**
  - On mount, it calls `getSession()` and subscribes with `onAuthChange`.
  - While the session is loading it renders nothing.
  - With no session, it shows `Welcome` or `AuthCard`.
  - With a session, it shows the `.topbar` (logo, "ExamGen", the user's email, and a "Log out" button that calls `signOut`), followed by the existing Upload → … → Review flow.
- **Session ended:** if the session becomes null while the student was in the app (not after they clicked "Log out"), show `AuthCard` in login mode with the notice "Your session ended. Please log in again."

- [ ] **Step 1: Write the failing tests.** Mock `../auth` in `AuthCard.test.tsx`; mock `./auth` in `App.test.tsx`.
  - **AuthCard tests:**
    - `sign up then confirm message`: filling the email and password and clicking "Sign up" calls `signUp("a@b.c", "secret1")`, and the text "Check your email to confirm your account, then log in." appears.
    - `login error is shown`: `signIn` rejects with `new Error("Email not confirmed")`. "Email not confirmed" is shown, and the email field still has `a@b.c`.
    - `switches modes`: clicking "Already have an account? Log in" changes the heading to "Log in".
  - **App tests:**
    - `logged out shows welcome`: `getSession` resolves `null`. The heading "Practice exams that check their own answers" is shown.
    - `existing session skips welcome`: `getSession` resolves `{ email: "a@b.c", token: "t" }`. The "Upload" heading and the text "a@b.c" are shown, and the welcome heading is absent.
    - `log out returns to welcome`: with a session, clicking "Log out" calls `signOut`. Then the test fires the `onAuthChange` callback with `null`, and the welcome heading is shown.
    - `session ended message`: with a session, the test fires the `onAuthChange` callback with `null` without clicking "Log out". The text "Your session ended. Please log in again." is shown.
    - The two existing App tests still pass, with a session mocked.

- [ ] **Step 2: Run and see them fail**
  Run: `npm test`. Expected: the new tests fail.

- [ ] **Step 3: Implement `AuthCard.tsx`, and change `App.tsx` as described.** Remove the old bare `<h1>ExamGen</h1>`; the top bar replaces it.

- [ ] **Step 4: Run all frontend tests and build**
  Run: `npm test && npm run build`. Expected: all pass, and the build succeeds.

- [ ] **Step 5: Commit**
  `git add -A frontend && git commit -m "frontend: sign-up and login card; app requires a session"`

### Task 6: Build, configuration and docs

**Files:**
- Modify: `Dockerfile`, `README.md`, `docs/DEPLOY.md`, `AGENTS.md`

- [ ] **Step 1: Run the backend tests in Docker** (Smart App Control blocks the native venv on this PC).
  Run: `docker run --rm -v "$PWD/backend:/src" -w /src examgen sh -c "pip install -q pytest httpx && python -m pytest -q"`.
  Expected: all pass.

- [ ] **Step 2: Add build arguments to the web stage of the Dockerfile.**
  Add `ARG VITE_SUPABASE_URL` and `ARG VITE_SUPABASE_PUBLISHABLE_KEY`, and expose them to `npm run build` with `ENV`. These are public values.

- [ ] **Step 3: Update the docs.**
  - **README:**
    - Add accounts to "How it works".
    - Add the four env names, with where to find them: Supabase dashboard → Project Settings → API keys, publishable key only.
    - Add a note that the Site URL and redirect URLs must be set in Supabase → Authentication → URL Configuration.
  - **DEPLOY.md:** the same env vars, `--build-arg` in the build command, and the redirect-URL step.
  - **AGENTS.md:** status and test counts.

- [ ] **Step 4: Rebuild the image and smoke-test it.**
  - Build: `docker build -t examgen --build-arg VITE_SUPABASE_URL=… --build-arg VITE_SUPABASE_PUBLISHABLE_KEY=… .`
  - Run the container with `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` set.
  - Expected: `GET /` returns 200; `GET /api/courses/cs350/topics` without a token returns 401; `GET /api/difficulties` returns 200.

- [ ] **Step 5: Commit**
  `git commit -am "build and docs: Supabase configuration"`
