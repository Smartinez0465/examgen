"""HTTP routes. Exams live in DATA_DIR/exams/<id>.json, profiles in DATA_DIR/courses/<course>/profile.json."""
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app import store
from app.generate import generate_exam
from app.ingest import extract_sections, extract_text
from app.llm import LLMError, get_llm
from app.profile import DEFAULT_PROFILE, build_style_profile
from app.schemas import Exam, StyleProfile
from app.verify import run_verify

app = FastAPI(title="ExamGen")
ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def get_verifier():
    return run_verify


def _valid(value: str) -> str:
    # ids become file paths and collection names: reject anything but a safe charset
    if not ID.fullmatch(value):
        raise HTTPException(400, "id must match [A-Za-z0-9_-]{1,64}")
    return value


@contextmanager
def _saved(upload: UploadFile):
    """Write an upload to a temp file; only its suffix is kept (ingest needs it to spot images)."""
    suffix = Path(upload.filename or "").suffix.lower()
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / f"upload{suffix}"
        path.write_bytes(upload.file.read())
        yield path


def _exam_path(exam_id: str) -> Path:
    return store.DATA_DIR / "exams" / f"{_valid(exam_id)}.json"


def _load_exam(exam_id: str) -> Exam:
    path = _exam_path(exam_id)
    if not path.exists():
        raise HTTPException(404, "exam not found")
    return Exam.model_validate_json(path.read_text())


@app.post("/courses/{course_id}/materials")
def upload_materials(course_id: str, files: list[UploadFile]):
    _valid(course_id)
    sections = []
    for f in files:
        with _saved(f) as path:
            sections += extract_sections(path)
    store.index_sections(course_id, sections)
    return {"sections": len(sections)}


@app.post("/courses/{course_id}/past-exam")
def upload_past_exam(course_id: str, file: UploadFile, llm=Depends(get_llm)) -> StyleProfile:
    _valid(course_id)
    with _saved(file) as path:
        text = extract_text(path)
    try:
        profile = build_style_profile(text, llm)
    except LLMError as e:
        raise HTTPException(502, str(e))
    out = store.DATA_DIR / "courses" / course_id
    out.mkdir(parents=True, exist_ok=True)
    (out / "profile.json").write_text(profile.model_dump_json())
    return profile


@app.get("/courses/{course_id}/topics")
def topics(course_id: str):
    _valid(course_id)
    return [{"id": s.id, "title": s.title} for s in store.list_topics(course_id)]


class ExamRequest(BaseModel):
    topic_ids: list[str]
    num_questions: int = Field(ge=1)


@app.post("/courses/{course_id}/exams")
def create_exam(course_id: str, req: ExamRequest, llm=Depends(get_llm), verifier=Depends(get_verifier)) -> Exam:
    _valid(course_id)
    if not req.topic_ids:
        raise HTTPException(400, "select at least one topic")
    saved = store.DATA_DIR / "courses" / course_id / "profile.json"
    base = StyleProfile.model_validate_json(saved.read_text()) if saved.exists() else DEFAULT_PROFILE
    slots = [base.slots[i % len(base.slots)] for i in range(req.num_questions)]
    try:
        exam = generate_exam(course_id, StyleProfile(slots=slots), req.topic_ids, llm, verifier)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError:
        raise HTTPException(503, "sandbox unavailable")
    except LLMError as e:
        raise HTTPException(502, str(e))
    path = _exam_path(exam.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(exam.model_dump_json())
    hidden = [q.model_copy(update={"answer": "", "verify": None}) for q in exam.questions]
    return exam.model_copy(update={"questions": hidden})


@app.get("/exams/{exam_id}/key")
def exam_key(exam_id: str) -> Exam:
    return _load_exam(exam_id)


class GradeRequest(BaseModel):
    answers: dict[str, str]


@app.post("/exams/{exam_id}/grade")
def grade(exam_id: str, req: GradeRequest):
    score = total = 0
    review: list[str] = []
    for q in _load_exam(exam_id).questions:
        if q.badge == "unverified":
            continue   # conceptual: self-graded, not scored
        total += q.points
        if req.answers.get(q.id, "").strip().lower() == q.answer.strip().lower():
            score += q.points
        elif q.source_section not in review:
            review.append(q.source_section)
    return {"score": score, "total": total, "review": review}
