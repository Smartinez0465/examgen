# Security and Passwords Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make ExamGen safe to open to classmates. It gets a password rule shown at sign-up, per-user usage limits, an early 401 for anonymous requests, security headers, and a dependency audit.

**Architecture:**
- **Headers:** a small HTTP middleware on the root app in `serve.py`.
- **Early 401:** a middleware on the API app that rejects requests without a Bearer header before the body is read.
- **Usage limits:** an in-memory per-user limiter in a new `backend/app/limits.py`, used as a FastAPI dependency on the upload and generate routes.
- **Password rule:** the frontend shows a live checklist matching the Supabase password setting.

**Tech Stack:** FastAPI/Starlette middleware, Python stdlib (`time`, `collections`, `threading`), React + Vitest, pip-audit, npm audit.

**Spec:** `docs/superpowers/specs/2026-12-31-security-question-types-social-design.md` (Project 1)

## Global Constraints
- **Limits:** generating an exam 10 per hour per user; uploads (materials or past exam) 20 per hour per user.
- **Over the limit:** HTTP 429 with detail `"Too many requests. Try again in N minutes."`, where N is the whole number of minutes, rounded up, until the oldest counted request leaves the 1-hour window (at least 1).
- **No Bearer header:** a request to the API without `Authorization: Bearer ...` (scheme case-insensitive) returns 401 `{"detail": "not logged in"}` before the route runs. `GET /difficulties` is exempt. This middleware only checks that the header is present; `current_user` still does the real check.
- **Headers on every response from the root app:**
  - `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self' <SUPABASE_URL>; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`. `<SUPABASE_URL>` is read from the env at startup; if it's unset, `connect-src 'self'`.
  - `X-Content-Type-Options: nosniff`
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `X-Frame-Options: DENY`
  - `Permissions-Policy: camera=(), microphone=(), geolocation=()`
- **`Cache-Control: no-store`** on every `/api` response.
- **Password rule**, the same as the Supabase setting: at least 6 characters, with at least one lowercase letter, one uppercase letter, one digit and one symbol from ``!@#$%^&*()_+-=[]{};'\:"|<>?,./`~``.
- Tests never call real Supabase or a real LLM. Backend tests run in Docker (see Task 1, Step 2).
- No new runtime dependencies. `pip-audit` is used only for the one-time audit, installed inside the throwaway container.

## Review Focus
1. **A user right at the limit across the window edge:** the 11th exam is refused, then allowed again once the oldest request is more than an hour old. Owner: Task 2, `test_limit_resets_after_window`.
2. **Two users don't share a limit:** user B isn't blocked by user A's usage. Owner: Task 2, `test_limits_are_per_user`.
3. **A refused request costs nothing:** a 429 doesn't call the LLM or the sandbox, and doesn't count against the limit. Owner: Task 2, `test_refused_request_is_not_counted`.
4. **The page still works under the CSP:** no inline `style` attribute in the built HTML. React's style props are set through JavaScript, which `style-src 'self'` allows, but the badge style moves to CSS anyway. Owner: Task 1, `test_csp_and_headers_on_static_and_api`, and the Key badge class.
5. **Password typed with spaces, or only symbols:** the checklist marks exactly the rules that are met, and Sign up stays disabled until all of them are. Owner: Task 3, `password checklist tracks each rule`.

---

### Task 1: Security headers

**Files:**
- Modify: `backend/app/serve.py`, `frontend/src/pages/Key.tsx`, `frontend/src/index.css`
- Test: `backend/tests/test_serve.py`

**Interfaces:**
- Produces: `build_root()` unchanged in signature; every response now carries the headers in Global Constraints.

- [ ] **Step 1: Write the failing test.** Add `test_csp_and_headers_on_static_and_api` to `backend/tests/test_serve.py`.
  - Set `SUPABASE_URL=https://x.supabase.co`, build the root app with a static dir as the existing test does, and request `GET /` and `GET /api/difficulties`.
  - Both responses must carry each header exactly as in Global Constraints, with `connect-src 'self' https://x.supabase.co`.
  - Only the `/api/difficulties` response has `Cache-Control: no-store`.
  - Add a second test, `test_csp_without_supabase_url`: with the env unset, the CSP contains `connect-src 'self';`.
- [ ] **Step 2: Run it and see it fail.** From Git Bash in the repo root:
  `MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W)/backend:/src" -w /src examgen sh -c "pip install -q pytest httpx 2>/dev/null; python -m pytest -q -p no:cacheprovider tests/test_serve.py"`
  Expected: FAIL, because the headers are missing.
- [ ] **Step 3: Implement.** Add an `@root.middleware("http")` inside `build_root()` that sets the headers, and `no-store` when the path starts with `/api`.
  - Read `SUPABASE_URL` when `build_root()` runs.
  - In `Key.tsx`, replace the badge's inline `style={{...}}` with a `badge` class plus `data-badge` colours in `index.css`. Keep the same colours.
- [ ] **Step 4: Run the backend suite in Docker, and `npm test && npm run build` in `frontend/`.** Expected: all pass (backend 116, frontend 30).
- [ ] **Step 5: Commit** with message `security: CSP and safety headers on every response`.

### Task 2: Early 401 and per-user usage limits

**Files:**
- Create: `backend/app/limits.py`
- Modify: `backend/app/api.py`
- Test: `backend/tests/test_limits.py`, `backend/tests/test_api.py`

**Interfaces:**
- Produces:
  - `class RateLimiter(limit: int, window_s: float, clock: Callable[[], float] = time.monotonic)` with `check(key: str) -> None`. It raises `HTTPException(429, "Too many requests. Try again in N minutes.")` when over the limit, and otherwise records the request. Thread-safe with a `threading.Lock`.
  - In `api.py`: `generate_limit = RateLimiter(10, 3600)` and `upload_limit = RateLimiter(20, 3600)`, applied through small dependencies that take `user: str = Depends(current_user)`.
- Mark the limiter with a `ponytail:` comment: in-memory and single-process, so counts reset on restart; move to Redis or the database if there's ever more than one process.

- [ ] **Step 1: Write the failing tests.**
  - **In `test_limits.py`, using a fake clock:**
    - `test_allows_up_to_limit`: 3 calls pass with `RateLimiter(3, 3600)`, and the 4th raises 429.
    - `test_limit_resets_after_window`: after advancing the clock by 3601 s, a call passes again.
    - `test_retry_minutes_rounds_up`: the 4th call at t=0, with the oldest request at t=0, says "Try again in 60 minutes."; at t=3599.5 it says "Try again in 1 minutes." Accept that grammar, since the exact string is in Global Constraints.
    - `test_limits_are_per_user`: keys "a" and "b" are counted separately.
    - `test_refused_request_is_not_counted`: a refused call doesn't extend the window.
  - **In `test_api.py`:**
    - `test_generate_limit_returns_429`: monkeypatch `api.generate_limit` to `RateLimiter(1, 3600)`. The second `POST /courses/cs350/exams` returns 429, and the FakeLLM received no extra calls.
    - `test_missing_bearer_is_401_before_route`: remove the `current_user` override. `POST /courses/cs350/materials` with a file and no header returns 401 `"not logged in"`, `GET /difficulties` returns 200, and `Authorization: Basic x` returns 401.
- [ ] **Step 2: Run them and see them fail** (Docker command as in Task 1, pointed at `tests/test_limits.py tests/test_api.py`). Expected: FAIL, because `app.limits` doesn't exist yet.
- [ ] **Step 3: Implement** `limits.py`; the early-401 `@app.middleware("http")` in `api.py`; and the limit dependencies, applied to `upload_materials`, `upload_past_exam` and `create_exam`.
  - The middleware path check must use the path inside the API app, so it works whether the app is mounted at `/api` or tested directly.
  - The existing `env` fixture must reset both limiters between tests, so earlier tests don't hit the limit.
- [ ] **Step 4: Run the full backend suite in Docker.** Expected: all pass.
- [ ] **Step 5: Commit** with message `security: per-user usage limits and early 401 for anonymous requests`.

### Task 3: Password rule at sign-up

**Files:**
- Modify: `frontend/src/pages/AuthCard.tsx`, `frontend/src/index.css`
- Test: `frontend/src/pages/AuthCard.test.tsx`

**Interfaces:**
- Produces: `export const PASSWORD_RULES: { label: string; test: (p: string) => boolean }[]` in `AuthCard.tsx`, with exactly these labels, in this order:
  1. "At least 6 characters"
  2. "A lowercase letter"
  3. "A capital letter"
  4. "A number"
  5. "A symbol (like ! @ # $)"
- The symbol rule matches only the characters listed in Global Constraints.

- [ ] **Step 1: Write the failing tests.**
  - `password checklist tracks each rule`: in sign-up mode, typing `abc` marks only "A lowercase letter" as met. Each rule is an `<li>` with `aria-checked` or the text "met"/"not met" in a visually hidden span; pick one and assert on it. The Sign up button is disabled.
  - Typing `Abcde1!` marks all 5 rules met and enables Sign up. Typing `ABCDEF1!` leaves "A lowercase letter" unmet.
  - `login mode has no checklist`: in login mode there's no checklist, and the button isn't disabled by the rules.
  - `Supabase password error still shows`: `signUp` rejects with `new Error("Password should contain at least one character of each: ...")`, and the message is shown.
- [ ] **Step 2: Run them and see them fail.** Run `npm test -- AuthCard`. Expected: FAIL.
- [ ] **Step 3: Implement** the checklist below the password field in sign-up mode only. Each item shows ✓ or ○ with its label, and the met or unmet state is announced to screen readers. Disable Sign up until every rule passes.
- [ ] **Step 4: Run `npm test && npm run build`.** Expected: all pass.
- [ ] **Step 5: Commit** with message `frontend: password checklist at sign-up`.

### Task 4: Dependency audit and docs

**Files:**
- Modify: `README.md`, `docs/DEPLOY.md`, `AGENTS.md`, and possibly `backend/pyproject.toml` or `frontend/package.json` if the audit requires an upgrade.

- [ ] **Step 1: Audit.**
  - Python: `MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W)/backend:/src" -w /src examgen sh -c "pip install -q pip-audit && pip-audit"`
  - JavaScript: `npm audit --omit=dev` in `frontend/`.
  - Expected: no high or critical issues. Otherwise upgrade the affected package within its major version and re-run the tests, or record in `AGENTS.md` why the issue doesn't apply.
- [ ] **Step 2: Update the docs.**
  - **README:** a "Security" section listing:
    - login is checked on the server, and data is private per account;
    - the usage limits, and the early 401;
    - the safety headers, and that answer keys aren't cached;
    - the sandbox limits;
    - the password rule;
    - how to report a security issue: open a GitHub issue without exploit details.
  - **DEPLOY.md:** the owner's Supabase dashboard steps:
    - Authentication → Providers → Email: Confirm email on, minimum password length 6, required characters "lowercase, uppercase letters, digits and symbols".
    - Add HSTS at the HTTPS proxy.
  - **AGENTS.md:** status and test counts.
- [ ] **Step 3: Run the full backend suite in Docker, and the frontend tests and build.** Expected: all pass.
- [ ] **Step 4: Commit** with message `security: dependency audit and security docs`.
