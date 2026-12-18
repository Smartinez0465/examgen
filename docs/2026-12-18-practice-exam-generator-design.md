# Practice Exam Generator — Design

Date: 2026-12-18 · Owner: Steven Martinez · Status: draft for approval

## Intent and why
A web app that turns a student's course material into new practice exams that look like the real ones, with answer keys that are **checked, not just generated**. It's one of two projects replacing the photo-to-nutrition model as Steven's standout resume project for AI/ML internships. (The other is the football play tracker, which gets its own design next.)

First real test case: NJIT CS350 / CS:APP ch.3 (x86-64 assembly). That means practice problems 3.1–3.13 and the Spring 2023 Test 2.

## What the user sees
1. **Upload**: drop in lecture/textbook PDFs plus, optionally, a past exam (PDF or screenshots).
2. **Topic map**: the app lists the topics it found, each tagged with its book section (e.g. "3.6.8 switch / jump tables"). The user ticks the topics they want and picks the exam length and difficulty.
3. **Exam**: a new exam in the past exam's style, with the same kinds of questions (fill in the C, trace a call/ret table, match jump instructions to flags, stack frame/canary layout) and similar point weights.
4. **Answer key**: each answer has a badge saying **Verified** (the code was actually compiled or run and the result matched), **Unverified** (a conceptual question that can't be run), or **Rejected** (the check failed, so the question was regenerated or dropped).
5. **Review list**: once the user enters their answers, the app shows which sections to go back to.

## Goals
- Generated exams match the style and difficulty of the past exam they're modeled on.
- Every question that can be run (C, assembly, numeric) has an answer key confirmed by execution.
- Every question cites the source section it was drawn from.

## Non-goals (v1)
- Multiple courses or user accounts beyond a simple login, LMS integration, a mobile app.
- Grading free-form written answers.

## Anti-goals
- An answer key that's confidently wrong. A question that can't be verified is labeled that way; it's never passed off as verified.
- Questions copied word-for-word from the uploaded exam or textbook.

## How it works
- **Ingest**: extract text from the PDFs (PyMuPDF); OCR any screenshots. Split the text by section headings and store the chunks with embeddings (pgvector or Chroma) so each question can pull in the right passages.
- **Style profile**: the LLM reads the past exam and writes a JSON profile describing each question type, its points, and its format.
- **Generate**: for each slot in the profile, the LLM produces a structured question (JSON schema): prompt, answer, source section, and, for runnable questions, a `verify` block (C source, assembly, test inputs, expected output).
- **Verify**: a locked-down Docker sandbox (gcc for x86-64, no network, time and memory limits) compiles and runs the `verify` block. If the result doesn't match, the question is regenerated once and then dropped.
- **Eval script**: generate N exams, then report the verified percentage, how many questions came out duplicated or off-topic, and how close the mix is to the past exam's. That gives a number for the resume.

## Stack (my calls)
- Backend: Python + FastAPI. Frontend: React (Vite). Deployed on a small VPS or Fly.io, because the sandbox needs Docker. A static site on Netlify can't run it.
- LLM: a hosted API with structured outputs (Claude or OpenAI). The code goes through one wrapper so a model running locally on your GPU can be swapped in later.

## Left to the builder
- Exact prompts, chunk sizes, and the UI styling.
- How to handle the 3.10.3–3.10.4 material that's missing from the current PDF (the canary/stack-protector question needs it).

## Resume note
"Trained a model" will come from the football tracker (fine-tuning YOLO on football footage). This project's story is LLM engineering: retrieval, structured generation, and execution-verified outputs with a measured eval.
