# Accounts, welcome page and logo: design

Date: 2026-12-30 · Status: approved in conversation

## Intent
Make ExamGen feel like a real product: something classmates can sign up for and use, and that holds up as a portfolio piece. Today the site opens straight onto a bare upload form with no explanation, anyone can use it, and every user shares the same data.

## Goals
- **A friendly welcome page for visitors who aren't logged in:**
  - An original robot logo.
  - A headline and a short description of what ExamGen does, in the hero area at the top.
  - A "How it works" section that explains what the app is actually doing.
  - A "Ready to start studying?" call to action at the bottom, leading to sign-up.
- **Accounts through Supabase.** Students sign up or log in with email and password, and confirm their email, before they can use the app.
- **Each student's material and exams are private to their account.**
- **One visual style across every page,** so the app matches the welcome page.

## Non-goals
- Social or other login methods, password-strength rules beyond Supabase's defaults, account settings pages, and roles such as teachers or admins.
- Moving exam or course storage into Supabase. Supabase handles accounts only; ExamGen keeps its own storage.
- Deploying the app. Render's limits for the sandbox are a separate decision.

## Anti-goals
These would make it a failure even if it technically works:
- A login screen that only hides the pages while the API still answers anyone. The server has to enforce the login itself.
- One student able to see another student's uploads, topics, exams or answer keys, for example by guessing an exam id.
- A logo that resembles an existing mascot or brand.
- Any secret key committed to the public repo. Only Supabase's publishable key, which is meant to be public, may appear in frontend code.

## Constraints
- The public repo and the portfolio audience.
- Smart App Control blocks running the backend natively on this PC, so the app runs in Docker locally.
- Tests never call real services: no real LLM, and no real Supabase.
- Existing rules still hold: the verify badges, the sandbox limits, and all LLM calls going through `llm.py`.

## Approaches

**How the server checks a login.** Picked: (a).
- **(a) Ask Supabase on each request.** The server sends the student's token to Supabase's `/auth/v1/user` endpoint, using only Python's standard library. It needs no new dependency or key handling. It adds about 100 ms per request and depends on Supabase being up; ExamGen's requests already take seconds, so that's acceptable.
- **(b) Verify the token locally** against Supabase's published signing keys, with PyJWT. It's faster and keeps working while Supabase is down, but needs a new dependency and code to fetch and cache the keys.
- **(c) Check the login in the frontend only.** Rejected, because it's the first anti-goal.

**How data is kept private.** Picked: (a).
- **(a) Namespace by user id on the server.** Every course id is stored as `<user id>/<course id>`, and every saved exam records its owner. Every route works only inside the caller's own namespace, and the answer-key and grading routes check that the caller owns the exam. It's a small change in `api.py` and `store.py`.
- **(b) Move all data into Supabase tables with Row Level Security.** That means a rewrite of storage, which is out of scope.

**The sign-up and login screen.** One card that switches between "Sign up" and "Log in", reached from the welcome page's buttons. There's no router; `App.tsx` already switches between pages with state, and this follows the same pattern.

## The design

**Welcome page** (logged out). From top to bottom:
1. **Header:** the robot logo, the word ExamGen, and a Log in button.
2. **Hero:**
   - Headline: "Practice exams that check their own answers."
   - A short description: upload your textbook or slides and a past exam, and get new practice exams in the same style, where answers are tested by actually running the code.
   - Buttons: Sign up, and a secondary Log in.
3. **How it works:** four steps, each with a small icon.
   - Upload your notes and a past exam.
   - Pick topics and a difficulty level (Standard, Hard or Challenge).
   - Take the exam.
   - Get an answer key where every ✅ answer was compiled and run in a locked sandbox.
4. **What "verified" means:** a short paragraph. Checked answers get ✅. Conceptual ones get ○, honestly marked as unchecked. Every question names the textbook section it came from.
5. **Bottom call to action:** "Ready to start studying?" and a Sign up button.

**Logged in:**
- A top bar with the logo, the student's email and Log out.
- The existing flow, unchanged: Upload → Topics → Exam → Key → Review.

**Auth card:**
- Email and password fields, with a link to switch between sign-up and login.
- After sign-up, it says "Check your email to confirm your account".
- Errors from Supabase are shown in plain words.

**Logo:** an original SVG. A friendly rounded robot head whose antenna ends in a check mark, with a face like an exam sheet: two round eyes above a few short "text" lines. The same file is the browser-tab icon.

**Look:**
- Warm off-white background, white cards with rounded corners and soft shadows.
- One accent color, taken from the robot, used for buttons and highlights.
- A clean sans-serif font with a clear size scale.
- Readable on phones.
- Basic accessibility: labels on every input, visible focus outlines, and enough color contrast.

**Server:**
- Every route except `GET /difficulties` and the static site requires `Authorization: Bearer <token>`. A missing or invalid token gets 401.
- Supabase's URL comes from the environment (`SUPABASE_URL`, plus the publishable key that the `/auth/v1/user` call needs). Both are public values.
- A route-level dependency (`current_user`) returns the user id. Tests replace it with a fake user.

**Frontend:**
- Uses `@supabase/supabase-js` for sign-up, login, logout and the session.
- `api.ts` attaches the session's access token to every request.
- The Supabase URL and publishable key come from Vite environment variables (`VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`), and they're baked into the Docker build.

## Supabase setup
- **Project:** ExamGen's own Supabase project, separate from "Poke Inv".
- **Email confirmation:** on (Supabase's default).
- **Site and redirect URLs:** set to `http://localhost:8090` for now, and the deployed URL later.

## Left to the builder
- The exact accent color and font, and the spacing values.
- The icon artwork for the four steps.
- The exact wording of error messages.
- How existing, pre-account test data is treated. It can simply become unreachable.
