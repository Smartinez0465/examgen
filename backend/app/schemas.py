from typing import Literal

from pydantic import BaseModel

Difficulty = Literal["standard", "hard", "challenge"]


class Section(BaseModel):
    id: str      # e.g. "3.6.8"
    title: str   # e.g. "Switch Statements"
    text: str    # body text under the heading
    page: int    # page number where the heading appears


class VerifySpec(BaseModel):
    language: Literal["c", "asm"]
    source: str
    stdin: str = ""
    expected_stdout: str


class VerifyResult(BaseModel):
    ok: bool
    stdout: str   # program output (stderr and compiler messages are dropped)
    reason: str   # "" when ok, else "mismatch" | "timeout" | "compile_error"


class Question(BaseModel):
    id: str
    kind: str
    points: int
    prompt: str
    answer: str
    source_section: str
    verify: VerifySpec | None = None
    badge: Literal["verified", "unverified", "rejected"] = "unverified"


class QuestionSlot(BaseModel):
    kind: str
    points: int
    description: str


class StyleProfile(BaseModel):
    slots: list[QuestionSlot]


class Exam(BaseModel):
    id: str
    course_id: str
    questions: list[Question]
    difficulty: Difficulty = "standard"
