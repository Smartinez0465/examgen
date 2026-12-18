"""Turn a style profile + chosen topics into a practice exam with sandbox-checked answers."""
import re
from uuid import uuid4

from app.llm import LLM, LLMError, ProviderError
from app.schemas import Exam, Question, StyleProfile
from app.store import all_text, list_topics, search
from app.verify import run_verify

SYSTEM = """You write ONE new exam question for a university course, in the course's style.
Ground it in the provided course material, but never copy 12 or more consecutive words from it.
Match the requested question kind, points and format. Set source_section to the section id you drew on.
For a question whose answer can be checked by running code, set verify:
- language "c": a complete C program whose stdout is exactly the answer.
- language "asm": GNU AT&T x86-64 assembly, then a line `// HARNESS:`, then a C main that calls it and prints the result.
- The program must compute the result from the code in the question, never just print a constant.
- expected_stdout: exactly what the program prints, and the answer must state that exact output.
For a conceptual question that cannot be run, set verify to null."""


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


def _in_topic(section_id: str, topic: str) -> bool:
    return section_id == topic or section_id.startswith(topic + ".")


def generate_exam(course_id: str, profile: StyleProfile, topic_ids: list[str],
                  llm: LLM, verifier=run_verify, reference_texts: list[str] | None = None) -> Exam:
    """reference_texts: other uploaded text (e.g. the past exam) that questions must not copy."""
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
        user = (f"Question kind: {slot.kind}\nPoints: {slot.points}\nFormat: {slot.description}\n"
                f"Topic: {topic} {titles[topic]}\n\nCourse material:\n{context}")
        q = _make_question(llm, verifier, user, uploaded)
        if q is None:
            continue   # failed twice: drop the slot
        source = q.source_section if _in_topic(q.source_section, topic) else topic
        questions.append(q.model_copy(update={"id": f"q{len(questions) + 1}", "kind": slot.kind,
                                              "points": slot.points, "source_section": source}))
    return Exam(id=uuid4().hex, course_id=course_id, questions=questions)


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
            else:
                r = verifier(q.verify)
                if r.ok:
                    return q.model_copy(update={"badge": "verified"})
                why = f"the sandbox check failed ({r.reason}); the program printed:\n{r.stdout}"
        prompt = f"{user}\n\nYour previous question was rejected because {why}. Write a different one."
    return None
