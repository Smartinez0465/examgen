# Security, question types, and social features: design

Date: 2026-12-31 · Status: approved in conversation · Builds on: `2026-12-30-accounts-welcome-design.md`

There are three projects here, built in this order, each with its own plan:
1. Security and passwords
2. Question types
3. Names, tags, profile pictures, sidebar, friends and sharing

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

## Project 2: Question types

**Where:** on the Topics page, a "Question types" panel beside the topic list, which moves below it on narrow screens.

**The four types:** Multiple choice, True/False, Select all that apply, Open ended. Each has a checkbox; checking one shows a "How many?" text box next to it.

**Reading the count:**
- The box accepts digits ("10") or number words ("ten", "fifteen").
- A misspelling is matched to the closest number word between one and fifteen ("tne" becomes 10). If nothing is close, it falls back to the default.
- Blank means 5. Anything above 15 is capped at 15, and 0 or less counts as blank.
- The box shows what it understood, like "= 10".
- The server enforces the same limits: each count must be 1–15.

**Nothing checked:**
- **If the student uploaded a past exam,** generate in its style, with the same number and kinds of questions as the past exam. This is the owner's call; the separate "number of questions" box goes away.
- **If there's no past exam,** use the classic mix: 5 True/False, 10 Multiple choice, 3 Open ended.
- **Total size:** at most 60 questions (4 types × 15). The server's limit rises from 50 to 60.

**Question formats** (a new `format` field on `Question`, plus `choices`):

| Format | Choices | Answer | The student sees | Graded |
|---|---|---|---|---|
| `multiple_choice` | 4 options | the letter of the correct option | radio buttons | exact match |
| `true_false` | none | "true" or "false" | True / False buttons | exact match |
| `select_all` | 4–6 options | the set of correct letters | checkboxes | exactly the right set |
| `open_ended` | none | text | a text box | as today |

**Answer checking:**
- **Multiple choice** gets ✅ only if the sandbox output equals the text of the correct option.
- **Open ended** is verified as today.
- **True/False and select-all** are ○ unverified: one program run can't confirm several claims at once. Their unverified status is shown honestly.
- **Old exams** saved without a `format` are read as open ended.

---

## Project 3: Names, tags, profile pictures, sidebar, friends and sharing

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
- **A left sidebar** with Home, New exam, Past exams and Friends. On narrow screens it becomes a top bar.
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
- **Unfriending:** removing a friend stops new shares between you. Exams already shared stay shared. This is the owner's call; it is the simplest rule and it's easy to understand.

## Left to the builder
- Exact layout, spacing and the icon artwork.
- SQLite table design, as long as it enforces the rules above.
- The exact error wording, kept plain.
- How the 429 retry time is worked out.
