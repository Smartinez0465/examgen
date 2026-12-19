"""Turn a style profile + chosen topics into a practice exam with sandbox-checked answers."""
import re
from uuid import uuid4

from app.llm import LLM, LLMError, ProviderError
from app.schemas import Difficulty, Exam, Question, StyleProfile, VerifySpec
from app.store import all_text, list_topics, search
from app.verify import HARNESS_MARKER, run_verify

# One worked "asm" check: small models copy a format from an example far better than from a description.
# Deliberately unlike any exam question (f(5) = 5*3*4 = 60), so it isn't copied as one.
ASM_EXAMPLE = """.globl f
f:
    leaq (%rdi,%rdi,2), %rax
    salq $2, %rax
    ret
// HARNESS:
#include <stdio.h>
long f(long x);
int main(void) { printf("%ld\\n", f(5)); return 0; }"""

# SYSTEM is kept constant across calls (no per-question text) so it is cacheable; caching is not enabled (no cache_control is sent).
SYSTEM = """You write ONE new exam question for a university course, in the course's style.
The request gives, in order: the question slot (kind, points, format), the difficulty level with its
guidance, the topic, and course material from that topic.

Rules:
- Match the requested question kind, points and format. Set source_section to the section id you drew on.
- Pitch the question at the requested difficulty, following its guidance. Difficulty changes what is
  asked, never the rules below.
- Ground it in the course material, but never copy 12 or more consecutive words from it.

Answer checking, at every difficulty level:
- For a question whose answer can be checked by running code, set verify:
  - language "c": a complete C program whose stdout is exactly the answer.
  - language "asm": GNU AT&T x86-64 assembly, then a line `// HARNESS:`, then a C main that calls it and
    prints the result.
  - The program must compute the result from the code in the question, never just print a constant.
    If the question shows assembly, use language "asm" and include those exact instructions.
    Example "asm" source, for a question asking what f(5) returns (expected_stdout "60"):
""" + ASM_EXAMPLE + """
  - expected_stdout: exactly what the program prints. Ask for ONE exact value or one line of output, and
    make the answer state that exact output.
  - The program's output must be deterministic: avoid undefined behaviour in C (signed overflow, shifts
    by >= the type width, uninitialized reads, out-of-bounds access), and never print addresses or
    pointer values (they change every run). Print each value with its matching printf format
    (%d int, %ld long, %u/%lu unsigned, 0x%lx hex).
  - If the answer is code (fill-in C, reconstructed C) or an explanation, the verify program must run
    that code on concrete inputs, and the answer must end with the value it prints,
    e.g. "... so f(3, 5) returns 23."
- For a conceptual question that cannot be run, set verify to null."""

# The one place difficulty is defined: label/description feed GET /difficulties, guidance feeds the prompt.
LEVELS: dict[Difficulty, dict[str, str]] = {
    "standard": {
        "label": "Standard",
        "description": "Typical exam difficulty: one concept per question, ordinary inputs.",
        "guidance": (
            "Exam level: test one concept from the topic in the requested format, with C or assembly of roughly "
            "5-15 lines, ordinary inputs and no tricky edge cases: the kind of question a prepared student "
            "answers in a few minutes."),
    },
    "hard": {
        "label": "Hard",
        "description": "Multi-step questions that combine two concepts, with longer traces and edge cases.",
        "guidance": (
            "Harder than a standard exam question: make it multi-step and combine two concepts from the topic, "
            "e.g. a loop that walks an array with pointer arithmetic, or reconstructing a switch's case labels "
            "from its jump table. Use longer code or traces (roughly 15-30 lines), and include at least one of: "
            "signed vs unsigned comparison (jl vs jb, setg vs seta), sign or zero extension (movsbl/movzbl, "
            "cltq), or a larger stack frame with several saved registers and locals whose offsets from %rsp the "
            "student must work out (ask for the offsets or for the value the function computes, never for an "
            "absolute address)."),
    },
    "challenge": {
        "label": "Challenge",
        "description": "Adversarial edge cases and optimized assembly to reverse-engineer; still doable in exam time.",
        "guidance": (
            "Hardest level: build the question around an adversarial case, such as two's-complement overflow or "
            "unsigned wraparound (in the assembly, or via unsigned types in C), conditional moves (cmov) that "
            "compute both branches, reverse-engineering gcc -O2 style assembly (lea arithmetic, strength-reduced "
            "multiplies, rotated loops) back into C, or nested loops and switches. When the student reconstructs C, "
            "also ask what the function returns for one given input, so the answer has a single checkable value. "
            "Make it hard through the reasoning, not the length (at most about 30 lines); it must be solvable by "
            "hand in about 10 minutes."),
    },
}


def _grams(text: str, n: int = 12) -> set[tuple[str, ...]]:
    w = re.findall(r"\w+", text.lower())
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def shares_long_run(a: str, b: str, n: int = 12) -> bool:
    """True if a and b share a run of n consecutive (lowercased) words."""
    return not _grams(a, n).isdisjoint(_grams(b, n))


def _norm(s: str) -> str:
    return " ".join(s.replace("\r\n", "\n").split()).lower()


def answer_states_output(answer: str, expected_stdout: str) -> bool:
    """The Key's answer must contain what the program is checked against, as whole words
    (so "f(5) returns 16" states "16", but "16" does not state "1"). A sign, decimal point or
    0x prefix in front, or a decimal digit after, means a different number: "-5", "3.5", "5.5"
    and "0x10" do not state "5"/"10", while a sentence-ending "returns 5." still states "5"."""
    exp = _norm(expected_stdout)
    return bool(exp) and re.search(rf"(?<![\w.+-]){re.escape(exp)}(?!\w|[.,]\d)", _norm(answer)) is not None


def prints_computed_value(source: str) -> bool:
    """True if a C string literal in the program holds a printf conversion (%d, %ld, %lx, ...).
    A program that only prints fixed text, like printf("30"), always matches its own key,
    so running it proves nothing."""
    # ponytail: printf("%d", 30) still slips through; running the question's own code is the upgrade
    literals = re.findall(r'"((?:[^"\\\n]|\\.)*)"', source)
    return any(re.search(r"%[-+ #0-9.*]*(?:hh|h|ll|l|z|j|t)?[diouxXcs]", lit.replace("%%", ""))
               for lit in literals)


# An x86 instruction anywhere in the text, on its own line or inline in a sentence: a known mnemonic,
# then AT&T operands ($imm, %reg, label, disp(%base,%index,scale)). Prose like "copies %rax" or
# "either %rdi or %rsi" doesn't match: unknown word, or too few operands for the mnemonic.
_OP = r"(?:\$-?\w+|%\w+|-?[\w.]*\(\s*(?:%\w+)?\s*(?:,\s*%\w+)?\s*(?:,\s*\d)?\s*\)|-?[\w.]+)"
_DST = r"(?:%\w+|-?[\w.]*\(\s*(?:%\w+)?\s*(?:,\s*%\w+)?\s*(?:,\s*\d)?\s*\))"   # last operand: reg or memory
_ONE_OP = r"set[a-z]+|j[a-z]+|call[q]?|(?:inc|dec|neg|not|push|pop|idiv|div|mul)[bwlq]?"
_TWO_OP = r"mov[a-z]*|lea[lq]?|cmov[a-z]+|(?:add|sub|imul|and|or|xor|cmp|test|sal|shl|sar|shr)[bwlq]?"
_INSN = re.compile(rf"\b(?:({_ONE_OP})\s+({_OP})|({_TWO_OP})\s+({_OP}(?:\s*,\s*{_OP})?\s*,\s*{_DST}))(?![\w(])",
                   re.IGNORECASE)


def _instructions(text: str) -> set[str]:
    """x86 instructions that touch a register, normalized (case, spacing)."""
    found = set()
    for m in _INSN.finditer(text):
        mnemonic, ops = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        if "%" in ops:
            found.add((mnemonic + " " + re.sub(r"\s+", "", ops)).lower())
    return found


def runs_question_asm(prompt: str, spec: VerifySpec) -> bool:
    """If the question shows x86 instructions, the check must assemble and run those exact
    instructions; a C rewrite of them only shows the model agrees with itself."""
    shown = _instructions(prompt)
    if not shown:
        return True
    asm, sep, _ = spec.source.partition(HARNESS_MARKER)
    return spec.language == "asm" and bool(sep) and shown <= _instructions(asm)


def _in_topic(section_id: str, topic: str) -> bool:
    return section_id == topic or section_id.startswith(topic + ".")


def generate_exam(course_id: str, profile: StyleProfile, topic_ids: list[str],
                  llm: LLM, verifier=run_verify, reference_texts: list[str] | None = None,
                  *, difficulty: Difficulty = "standard") -> Exam:
    """reference_texts: other uploaded text (e.g. the past exam) that questions must not copy."""
    level = LEVELS[difficulty]   # KeyError on an unknown level: never fall back silently
    if not topic_ids:
        raise ValueError("no topics selected")
    sections = list_topics(course_id)
    titles = {}
    for t in topic_ids:
        match = [s for s in sections if _in_topic(s.id, t)]
        if not match:
            raise ValueError(f"no material for topic {t}")
        titles[t] = next((s.title for s in match if s.id == t), match[0].title)

    # No-copy check covers every uploaded text, not just what retrieval returned
    uploaded = set().union(*(_grams(t) for t in [*all_text(course_id), *(reference_texts or [])]))
    questions = []
    for i, slot in enumerate(profile.slots):
        topic = topic_ids[i % len(topic_ids)]
        found = search(course_id, f"{titles[topic]} {slot.kind} {slot.description}", k=8)
        context = "\n\n".join(s.text for s in ([s for s in found if _in_topic(s.id, topic)] or found))
        user = (f"Question kind: {slot.kind}\nPoints: {slot.points}\nFormat: {slot.description}\n\n"
                f"Difficulty: {difficulty} ({level['label']})\n{level['guidance']}\n\n"
                f"Topic: {topic} {titles[topic]}\n\nCourse material:\n{context}")
        q = _make_question(llm, verifier, user, uploaded)
        if q is None:
            continue   # failed twice: drop the slot
        source = q.source_section if _in_topic(q.source_section, topic) else topic
        questions.append(q.model_copy(update={"id": f"q{len(questions) + 1}", "kind": slot.kind,
                                              "points": slot.points, "source_section": source}))
    return Exam(id=uuid4().hex, course_id=course_id, questions=questions, difficulty=difficulty)


def _make_question(llm: LLM, verifier, user: str, uploaded: set) -> Question | None:
    """One attempt plus one regeneration; returns None if both are rejected."""
    prompt = user
    for _ in range(2):
        try:
            q = llm.complete_json(SYSTEM, prompt, Question)
        except ProviderError:
            raise   # the API itself is down: surface it instead of dropping every slot
        except LLMError as e:
            why = f"your reply was not a valid question ({e})"
        else:
            if not (_grams(q.prompt) | _grams(q.answer)).isdisjoint(uploaded):
                why = "it copied 12+ consecutive words from the course material"
            elif q.verify is None:
                return q.model_copy(update={"badge": "unverified"})
            elif not answer_states_output(q.answer, q.verify.expected_stdout):
                why = (f"the answer ({q.answer!r}) does not state the program's expected_stdout "
                       f"({q.verify.expected_stdout!r}); the answer must say exactly what the program prints")
            elif not runs_question_asm(q.prompt, q.verify):
                why = ("the question shows assembly but the verify program does not run it; use language "
                       "\"asm\": the question's exact instructions as a function, then `// HARNESS:`, then a C "
                       "main that calls it with the question's inputs and prints the result")
            elif not prints_computed_value(q.verify.source):
                why = ("the verify program only prints fixed text, so running it proves nothing; it must "
                       "compute the value from the question's code and print it with a printf conversion "
                       "such as %d or %ld")
            else:
                r = verifier(q.verify)
                if r.ok:
                    return q.model_copy(update={"badge": "verified"})
                why = f"the sandbox check failed ({r.reason}); the program printed:\n{r.stdout}"
        prompt = f"{user}\n\nYour previous question was rejected because {why}. Write a different one."
    return None
