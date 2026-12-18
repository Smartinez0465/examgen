"""Turn a style profile + chosen topics into a practice exam with sandbox-checked answers."""
import re
from uuid import uuid4

from app.llm import LLM, LLMError
from app.schemas import Exam, Question, StyleProfile
from app.store import list_topics, search
from app.verify import run_verify

SYSTEM = """You write ONE new exam question for a university course, in the course's style.
Ground it in the provided course material, but never copy 12 or more consecutive words from it.
Match the requested question kind, points and format. Set source_section to the section id you drew on.
For a question whose answer can be checked by running code, set verify:
- language "c": a complete C program whose stdout is exactly the answer.
- language "asm": GNU AT&T x86-64 assembly, then a line `// HARNESS:`, then a C main that calls it and prints the result.
- expected_stdout: exactly what the answer says the program prints.
For a conceptual question that cannot be run, set verify to null."""


def shares_long_run(a: str, b: str, n: int = 12) -> bool:
    """True if a and b share a run of n consecutive (lowercased) words."""
    wa, wb = re.findall(r"\w+", a.lower()), re.findall(r"\w+", b.lower())
    grams = {tuple(wb[i:i + n]) for i in range(len(wb) - n + 1)}
    return any(tuple(wa[i:i + n]) in grams for i in range(len(wa) - n + 1))


def _in_topic(section_id: str, topic: str) -> bool:
    return section_id == topic or section_id.startswith(topic + ".")


def generate_exam(course_id: str, profile: StyleProfile, topic_ids: list[str],
                  llm: LLM, verifier=run_verify) -> Exam:
    if not topic_ids:
        raise ValueError("no topics selected")
    sections = list_topics(course_id)
    titles = {}
    for t in topic_ids:
        match = [s for s in sections if _in_topic(s.id, t)]
        if not match:
            raise ValueError(f"no material for topic {t}")
        titles[t] = next((s.title for s in match if s.id == t), match[0].title)

    questions = []
    for i, slot in enumerate(profile.slots):
        topic = topic_ids[i % len(topic_ids)]
        found = search(course_id, f"{titles[topic]} {slot.kind} {slot.description}", k=8)
        context = "\n\n".join(s.text for s in ([s for s in found if _in_topic(s.id, topic)] or found))
        user = (f"Question kind: {slot.kind}\nPoints: {slot.points}\nFormat: {slot.description}\n"
                f"Topic: {topic} {titles[topic]}\n\nCourse material:\n{context}")
        q = _make_question(llm, verifier, user, context)
        if q is None:
            continue   # failed twice: drop the slot
        source = q.source_section if _in_topic(q.source_section, topic) else topic
        questions.append(q.model_copy(update={"id": f"q{len(questions) + 1}", "kind": slot.kind,
                                              "points": slot.points, "source_section": source}))
    return Exam(id=uuid4().hex, course_id=course_id, questions=questions)


def _make_question(llm: LLM, verifier, user: str, context: str) -> Question | None:
    """One attempt plus one regeneration; returns None if both are rejected."""
    prompt = user
    for _ in range(2):
        try:
            q = llm.complete_json(SYSTEM, prompt, Question)
        except LLMError as e:
            why = f"your reply was not a valid question ({e})"
        else:
            if shares_long_run(q.prompt, context) or shares_long_run(q.answer, context):
                why = "it copied 12+ consecutive words from the course material"
            elif q.verify is None:
                return q.model_copy(update={"badge": "unverified"})
            else:
                r = verifier(q.verify)
                if r.ok:
                    return q.model_copy(update={"badge": "verified"})
                why = f"the sandbox check failed ({r.reason}); the program printed:\n{r.stdout}"
        prompt = f"{user}\n\nYour previous question was rejected because {why}. Write a different one."
    return None
