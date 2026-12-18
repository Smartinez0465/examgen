from app.llm import LLM
from app.schemas import QuestionSlot, StyleProfile

DEFAULT_PROFILE = StyleProfile(slots=[
    QuestionSlot(kind="trace", points=20, description="Trace assembly code and give register/memory values"),
    QuestionSlot(kind="fill-in-C", points=20, description="Fill in blanks in C code matching given assembly"),
    QuestionSlot(kind="short-answer", points=20, description="Short written conceptual answers"),
    QuestionSlot(kind="multiple-choice", points=20, description="Multiple-choice questions"),
    QuestionSlot(kind="layout", points=20, description="Stack frame or data layout diagram"),
])

SYSTEM = (
    "You are given the text of a past exam. Return one slot per exam question, "
    "in order, recording its kind, its points, and a short description of its format."
)


def build_style_profile(exam_text: str | None, llm: LLM) -> StyleProfile:
    if not exam_text or not exam_text.strip():
        return DEFAULT_PROFILE
    return llm.complete_json(SYSTEM, exam_text, StyleProfile)
