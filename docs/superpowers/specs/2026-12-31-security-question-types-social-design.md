# Security, question types, and social features: design

Date: 2026-12-31 · Status: approved in conversation · Builds on: `2026-12-30-accounts-welcome-design.md`

There are five projects here, built in this order, each with its own plan:
1. Security and passwords (done, merged)
2. Gemini as the exam-writing model
3. Question types
4. Names, tags, profile pictures, sidebar, friends, sharing and score history
5. Polish of ExamGen's own styling

**Addendum, 2026-12-30.** After comparing ExamGen with another public "PDF to exam" project, the owner added:
- fill-in-the-blank and page-picture question types (Project 3),
- a score history (Project 4),
- Gemini as the model (Project 2),
- a polish pass on our own styling (Project 5), rather than switching to a component kit.

These are built our own way; no code from that project is used.

## Intent
ExamGen is a portfolio project that classmates will actually use. It needs to be safe to open up to them, so it must not run up the owner's AI bill and must not expose anyone's data. It should let a student shape their own practice exam, and it should be social: students find friends, share practice exams, and choose what they reveal about their scores.

## Anti-goals
These would make it a failure even if it technically works:
- A student seeing anything another student didn't share: an exam, an answer key, a score, a profile picture outside friends and shares.
- A score shown to someone other than its owner without the owner choosing to share it.
- One account able to run up the owner's AI bill without limit.
- A profile picture upload becoming a way to attack other users, for example an HTML or SVG file running script.
- Downloaded images with unclear licences. The default profile pictures are original artwork.

## Constraints
- Same as before:
  - Tests never call a real LLM or real Supabase.
  - Only the publishable Supabase key is used.
  - The backend is tested in Docker on this PC, because Smart App Control blocks running it natively.
- Storage (chosen approach A): exams, attempts, profiles, friendships and shares live on the ExamGen server, in files and a SQLite database (`DATA_DIR/social.db`, Python's standard `sqlite3`). Supabase only handles accounts. All privacy rules are enforced in Python on the server and tested.

---

## Project 1: Security and passwords

**Passwords**
- **Supabase dashboard (owner's step):**
  - Minimum length 6.
  - Required characters: "lowercase, uppercase letters, digits and symbols".
  - Confirm email stays on.
- **Why this setting:** the password goes straight from the browser to Supabase and never reaches ExamGen's server, so Supabase's setting is the only rule that can't be bypassed. It is a little stricter than the owner's rule of one capital and one symbol, because Supabase has no option for "capital and symbol without a digit". That trade-off was accepted.
- **Sign-up form:** a live checklist of the same four requirements plus "at least 6 characters". The Sign up button stays disabled until every item is met. Supabase's own error message is still shown if it rejects the password.

**Usage limits** (per user, counted in memory on the server):
- Generating an exam: 10 per hour.
- Uploads (materials or a past exam): 20 per hour.
- Going over a limit returns 429 with "Too many requests. Try again in N minutes."
- The frontend shows that message as is.
- A known limit, marked in the code: the counts reset when the server restarts, and they only work with a single server process.

**Reject early:** any request to the API without an `Authorization: Bearer` header, except `GET /difficulties`, gets 401 before the server reads its body, so anonymous visitors can't send 25 MB uploads.

**Security headers** on every response:
- `Content-Security-Policy`:
  - `default-src 'self'`
  - `script-src 'self'`
  - `style-src 'self'`, plus `'unsafe-inline'` only if React's inline styles need it
  - `img-src 'self' data:`
  - `connect-src 'self' <SUPABASE_URL>`
  - `frame-ancestors 'none'`
  - `base-uri 'self'`
  - `form-action 'self'`
- `X-Content-Type-Options: nosniff`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `X-Frame-Options: DENY`
- `Permissions-Policy: camera=(), microphone=(), geolocation=()`
- `Cache-Control: no-store` on `/api` responses, so answer keys aren't cached.
- HSTS is left to the HTTPS proxy, and the deploy guide says so.

**Dependency audit:** run `pip-audit` and `npm audit` once. Fix anything high or critical, or record why it doesn't apply.

---

## Project 2: Gemini as the exam-writing model

**Why:** the free local model (Qwen 3.5 9B) works but writes weak questions slowly. Gemini's free tier should write better ones at no cost, and it can read images, which page-picture questions need.

**How:**
- ExamGen already speaks the OpenAI-style API, and Gemini offers one. Switching should be settings only: `LLM_PROVIDER=openai`, `OPENAI_BASE_URL` set to Gemini's OpenAI-compatible endpoint, `OPENAI_API_KEY` set to the owner's Gemini key, and `LLM_MODEL` set to the current free Gemini model, checked at build time.
- **First, measure.** Run the eval on the owner's chapter 3 PDF with Gemini, have a reviewer grade the exams as was done for Qwen, and compare the two. Gemini becomes the documented default only if it wins.
- If Gemini rejects part of the request (for example the JSON-schema format, or optional fields), fix it in `llm.py` with a test, keeping every provider working.
- **Checked on 2026-12-30 with the owner's key:** `gemini-4-hydrogen` and `gemini-3.5-flash` both accept ExamGen's exact `json_schema` request, including an optional field, through the OpenAI-compatible endpoint with the key as a Bearer token. `gemini-2.5-flash` is retired for new users. Several models answered `503 "This model is currently experiencing high demand"`.
- **Retry busy errors:** a 503 "high demand" or a 429 from the provider is retried up to 3 times with a growing wait (about 2, 4 and 8 seconds), then reported as today's plain "the AI service is busy" error. Tests use a fake client; they never wait for real.

**Constraints:**
- The key is the owner's. It never goes in the repo or the chat; it's set in the terminal or in the git-ignored env file.
- Tell the owner plainly that Google may use free-tier requests (their uploaded pages) to improve its models, and that the free tier has a daily request limit.
- The eval makes real API calls, which are free here but count against the daily limit. Say roughly how many before running it.

---

## Project 3: Question types

**Where:** on the Topics page, a "Question types" panel beside the topic list, which moves below it on narrow screens.

**The six types:** Multiple choice, True/False, Select all that apply, Fill in the blank, Open ended, Page picture. Each has a checkbox; checking one shows a "How many?" text box next to it.

**Reading the count:**
- The box accepts digits ("10") or number words ("ten", "fifteen").
- A misspelling is matched to the closest number word between one and fifteen ("tne" becomes 10). If nothing is close, it falls back to the default.
- Blank means 5. Anything above 15 is capped at 15, and 0 or less counts as blank.
- The box shows what it understood, like "= 10".
- The server enforces the same limits: each count must be 1–15.

**Nothing checked:**
- **If the student uploaded a past exam,** generate in its style, with the same number and kinds of questions as the past exam. This is the owner's call; the separate "number of questions" box goes away.
- **If there's no past exam,** use the classic mix: 5 True/False, 10 Multiple choice, 3 Open ended.
- **Total size:** at most 60 questions across all types, even though six types × 15 could reach 90. The server's limit rises from 50 to 60. This is the builder's call: every question is at least one AI request, and 90 would use up much of a free daily Gemini limit in one exam. The panel says "60 questions at most" when the boxes add up to more, and the server rejects more than 60 with a plain message.

**Question formats** (a new `format` field on `Question`, plus `choices`):

| Format | Choices | Answer | The student sees | Graded |
|---|---|---|---|---|
| `multiple_choice` | 4 options | the letter of the correct option | radio buttons | exact match |
| `true_false` | none | "true" or "false" | True / False buttons | exact match |
| `select_all` | 4–6 options | the set of correct letters | checkboxes | exactly the right set |
| `fill_blank` | none | the missing word, number or short phrase | the prompt with a blank (`____`) and a short text box in its place | normalized exact match, as open ended |
| `open_ended` | none | text | a text box | as today |
| `page_image` | 4 options | the letter of the correct option | a picture of a textbook page above the question, then radio buttons | exact match |

**Fill in the blank:**
- The prompt contains exactly one blank, written `____`. The answer is what goes in it.
- The best ones for ExamGen make the blank a value a program prints ("after these instructions `%rax` holds ____"). Those are verified in the sandbox like open-ended questions and can earn ✅.

**Page picture:**
- **Which pages:** pages from the uploaded materials that belong to the topics the student picked. Prefer pages with a figure, table or code listing over plain text (PyMuPDF can tell whether a page has images or drawings). Never the same page twice in one exam. If there aren't enough pages, make as many as there are and say so.
- **The image:** the page rendered with PyMuPDF and shrunk to about 1000 pixels wide (WebP or JPEG, roughly 100–200 KB), stored in the exam as a `data:` URL, which the CSP already allows (`img-src 'self' data:`). It has alt text: "Page N of the textbook".
- **Keeping the pages:** today the uploaded PDFs are only read and then discarded. To render pages later, the material files are kept in the student's own private course folder. A section needs to record which file it came from as well as its page.
- **The AI sees the image:** `llm.py` gains a way to send images alongside the text, for the OpenAI-style and Anthropic providers. `FakeLLM` records the images it was given so tests can check them.
- **A model that can't see images:** if the provider rejects images, page-picture questions fail with a clear message ("This AI model can't read images; choose other question types") instead of a vague error. The local Qwen model may be in this case.
- **Badge:** ✅ only when the page shows code and the question is run-checked; otherwise ○ unverified after the AI double-check (see Answer checking).

**Answer checking** (owner's decision, 2026-12-30: check everything that can be run, double-check the rest with a second AI pass):
- **Multiple choice** gets ✅ only if the sandbox output equals the text of the correct option.
- **Open ended and fill in the blank** are verified as open ended is today.
- **True/False** gets ✅ when the statement is about a value code computes ("after these instructions `%rax` holds 12"). The question carries the claimed value; the sandbox program prints the real value; the key must be "true" exactly when they are equal. If the key disagrees with what ran, the question is rejected, as today.
- **Select all** gets ✅ when every option is a claim about a computed value. The program prints one line per option, in order, and the key must be exactly the set of options whose claim matches its line.
- **Page picture** gets ✅ only when the page shows code and the question is checked like multiple choice. Questions about a diagram, table or prose have nothing to run.
- **Everything that can't be run gets an AI double-check:** a separate request asks the model to answer the question without seeing the key (for page pictures, with the image). If its answer differs from the key, the question is rewritten once, then dropped, the same rule as a failed sandbox check. If it agrees, the badge stays ○ unverified and the key shows "double-checked by a second AI pass". This never earns ✅: ✅ means code ran. It costs one extra request per such question, which is part of why an exam is capped at 60 questions.
- **Old exams** saved without a `format` are read as open ended.

**What counts toward the score** (owner's decision):
- Multiple choice, True/False, select all and page picture always count, checked or double-checked.
- Open ended and fill in the blank count when ✅ verified, as today. Unverified ones are shown with the key but left out of the score, because exact matching on free text marks correctly reworded answers wrong.
- The result page shows the score out of the counted questions, and says how many weren't counted and why.

---

## Project 4: Names, tags, profile pictures, sidebar, friends, sharing and score history

**Profile**
- **Name:** on first login, the student picks a display name, 1–30 characters (letters, digits, spaces, `_`, `-`). They can change it later.
- **Tag:**
  - The server assigns a permanent tag of exactly 4 characters from capital letters and digits, like `#NA12`.
  - It's unique across all accounts, with no reuse, and stored in SQLite with a unique constraint.
  - The student is shown as `Steven#NA12`.
- **Profile picture:** optional. The student picks one of 10 original default icons, or uploads their own.
  - **The defaults:** cute animal faces (cat, dog, fox, panda, owl, frog, bunny, bear, penguin, koala), drawn as small hand-made SVGs in `frontend/public/avatars/`, in the same style family as the robot logo.
  - **Uploads:**
    - PNG, JPEG or WebP only, and at most 2 MB.
    - Opened with Pillow, then cropped and resized to a 128×128 square.
    - Re-saved as WebP, which drops metadata and anything hidden in the file.
    - Stored on the server and sent to the browser as a `data:image/webp;base64,...` URL. SVG uploads are never accepted.
- **Hovering over any profile picture** shows a tooltip with `Name#TAG`. Keyboard users get the same tooltip when the picture has focus.
- **"Add a friend" panel:** it shows the student's own `Name#TAG` with a Copy button, so they can give it to friends.

**Layout after login**
- **A left sidebar** with Home, New exam, Past exams, History and Friends. On narrow screens it becomes a top bar.
- **Home:** "Ready to start a new guide?" and a button to start a new exam.
- **New exam:** the existing Upload → Topics → Exam → Key → Review flow.
- **Past exams:** two lists, "My exams" and "Shared with me". Each entry shows the date, course, difficulty and question count. Shared entries also show the sharer's picture and `Name#TAG`.

**Friends**
- **Adding:** enter `Name#TAG`. The match is by tag, case-insensitive, and the name has to match too, as a check against typos. That sends a request, which the other student can accept or decline.
- **Removing:** either side can remove a friend.
- **Friend requests:** you can't request yourself, an existing friend, or someone who already has a pending request with you.
- **Lists:** Friends shows your friends, incoming requests and outgoing requests.

**Sharing and scores**
- **Who can share:** only an exam's owner can share it, and only with accepted friends.
- **What a friend can do:** see and take a shared exam. They get the questions without answers, and the answer key only after submitting, as for the owner.
- **Attempts:** every graded submission is stored on the server with its score, and the server computes the score. Each student sees their own attempts.
- **Score visibility:**
  - **The owner:** when sharing an exam, they can include their own best score (off by default).
  - **A friend who takes it:** after their result, they choose "Share my score with Name#TAG" or "Keep it hidden" (hidden by default), and can change it later.
  - **Who sees a score:** only the people it was explicitly shared with.
  - **Two ways to share a score** (owner's decision), offered wherever a score can be shared:
    - **"Share this score":** one attempt's score, fixed at that moment. It never updates when the student tries again.
    - **"Keep sharing my scores on this exam":** the friend always sees the student's latest and best score on that exam, including future attempts. The student opts into this explicitly, so later attempts are shown by their choice.
  - Either kind can be withdrawn at any time by the student who shared it, and switched from one kind to the other. Withdrawing hides the score at once.
- **Unfriending:** removing a friend stops new shares between you. Exams already shared stay shared. This is the owner's call; it is the simplest rule and it's easy to understand.

**Score history**
- **The History page** lists every attempt the student has made, newest first: date and time, the exam (course and topics), difficulty, question count, and score as a percentage and as points.
- **A line chart** above the list shows the score over time. It's an inline SVG drawn by our own code, with no chart library. It's hidden when there are fewer than 2 attempts.
- **Opening an attempt** shows the student's own answers next to the answer key, with each question marked right or wrong and its badge.
- **Attempts store the answers** as well as the score, so that view works later.
- **Private:** a student sees only their own attempts. A friend's score appears only where it was shared with them, as described above, and never on the History page.
- **Taking an exam again** adds a new attempt; nothing is overwritten.

---

## Project 5: Polish of ExamGen's own styling

The owner chose to polish ExamGen's existing look rather than switch to a component kit like shadcn/ui on Tailwind.

- **Icons:** add one small icon library (`lucide-react`) for buttons, the sidebar, badges and empty states.
- **Components:** smoother cards and buttons, with consistent spacing, hover and focus states, and clear disabled states.
- **Waiting:** generating an exam can take minutes. Show a loading animation with a plain message ("Writing your exam: this can take a few minutes") instead of a page that looks frozen.
- **Dark mode:** follows the computer's setting by default, with a toggle in the top bar that's remembered in the browser.
- **Rules:** keep the robot logo and the teal accent, keep text contrast at WCAG AA in both modes, and keep the CSP (no inline style attributes in markup, no outside fonts or scripts).

## Left to the builder
- Exact layout, spacing and the icon artwork.
- SQLite table design, as long as it enforces the rules above.
- The exact error wording, kept plain.
- How the 429 retry time is worked out.
