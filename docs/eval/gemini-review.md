# Gemini free tier: eval review (2026-12-30/31)

Course: CS:APP chapter 3 (42 sections), standard difficulty, 4 planned exams of 5 questions.
Graded by a Claude session (not an independent human review), the same way as the local Qwen run: is the question sound, exam-like, and is its key correct?

## Gemini 4 Hydrogen
No results. The free tier allows **20 requests per day for this model**
(`GenerateRequestsPerDayPerProjectPerModel-FreeTier = 20`). Hydrogen is also slow (minutes per
request), and the run used the whole day's quota before finishing one exam.

## Gemini 3.6 Flash
Run 1 kept 5/5 questions. Runs 2–4 failed: one 503 (Google's servers busy) and two 429s
(the same 20-requests-per-day limit, now reached for this model too).

| Question | Section | Badge | Graded |
|---|---|---|---|
| Trace `%rax` through mov/movl/movw/movb, final value | 3.1 | ✅ verified | Correct (`0x12345599`, with the movl zero-extension trap). Exam-quality. |
| Fill in C for `store_scale`, then the stored value | 3.2 | ✅ verified | Correct (14). Good. |
| Processor state visible in assembly but not C | 3.2.1 | ○ unverified | Correct and conceptual. Fine. |
| Jump-table `switch_prob(5, 22)`, 4 choices | 3.2.2 | ✅ verified | Correct (24, with the fall-through from .L5 to .L6). Exam-quality. |
| Stack-frame layout, return value | 3.2.3 | ✅ verified | Correct (245). Good. |

**5 of 5 kept, all fully correct; 4 of 4 runnable answers verified and correct.** The local Qwen 3.5 9B
model managed 3–5 fully correct questions out of every 8–9 kept.

## What this means
- Quality: Gemini Flash is far better than the local model.
- Capacity: the free tier is **20 requests per model per day, for the whole project** (every
  student shares it). An 18-question exam needs at least 18 requests, more when a question is
  regenerated, so the free tier can't support even one student a day. Quotas reset at midnight
  Pacific time.
- Sample size: one exam of 5 questions. Treat the quality result as promising, not measured.
