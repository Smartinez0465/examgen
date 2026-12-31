"""HTTP routes. Each user's data is private: exams live in DATA_DIR/exams/<user>/<id>.json,
profiles in DATA_DIR/courses/<user>/<course>/profile.json."""
import logging
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path

import pymupdf
import pytesseract
from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from PIL import UnidentifiedImageError
from pydantic import BaseModel, Field, ValidationError

from app import store
from app.auth import current_user
from app.generate import LEVELS, generate_exam
from app.ingest import extract_sections, extract_text
from app.limits import RateLimiter
from app.llm import BusyError, LLMError, get_llm
from app.profile import DEFAULT_PROFILE, build_style_profile
from app.schemas import Difficulty, Exam, StyleProfile
from app.verify import run_verify

log = logging.getLogger(__name__)
app = FastAPI(title="ExamGen", docs_url=None, redoc_url=None, openapi_url=None)
generate_limit = RateLimiter(10, 3600)
upload_limit = RateLimiter(20, 3600)


@app.middleware("http")
async def require_bearer(request: Request, call_next):
    # turns anonymous requests away before their body is read; current_user still checks the token
    path = request.scope["path"].removeprefix(request.scope.get("root_path", ""))   # path inside this app
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if path != "/difficulties" and (scheme.lower() != "bearer" or not token.strip()):
        return JSONResponse(status_code=401, content={"detail": "not logged in"})
    return await call_next(request)


def _limit_generate(user: str = Depends(current_user)):
    generate_limit.check(user)


def _limit_upload(user: str = Depends(current_user)):
    upload_limit.check(user)


@app.exception_handler(LLMError)
def _llm_error(request: Request, e: LLMError):
    # also covers get_llm() failing as a dependency, which runs before any route code
    if isinstance(e, BusyError):
        log.warning("LLM busy: %s", e)
        return JSONResponse(status_code=503, content={"detail": "The AI service is busy or has reached its usage limit. Try again later."})
    return JSONResponse(status_code=502, content={"detail": f"LLM error: {e}"})
MAX_UPLOAD_BYTES = 25 * 1024 * 1024   # per file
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
        data = upload.file.read(MAX_UPLOAD_BYTES + 1)   # one extra byte, just to detect oversize
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"file exceeds the {MAX_UPLOAD_BYTES // 2**20} MB upload limit")
        path.write_bytes(data)
        yield path


def _read(extract, upload: UploadFile):
    """Run an extract_* function on an upload; an unreadable file is the client's fault (422)."""
    with _saved(upload) as path:
        try:
            return extract(path)
        except (pymupdf.FileDataError, UnidentifiedImageError):
            error = (422, f"could not read {path.suffix or 'uploaded'} file")
        except pytesseract.TesseractNotFoundError:   # image or scanned page, OCR not installed
            error = (503, "OCR unavailable: install Tesseract")
    # raise after the except block, or the traceback keeps the file open (Windows can't delete it)
    raise HTTPException(*error)


def _store_key(user: str, course_id: str) -> str:
    return f"{user}_{course_id}"


def _course_dir(user: str, course_id: str) -> Path:
    return store.DATA_DIR / "courses" / user / course_id


def _exam_path(user: str, exam_id: str) -> Path:
    return store.DATA_DIR / "exams" / user / f"{_valid(exam_id)}.json"


def _load_exam(user: str, exam_id: str) -> Exam:
    path = _exam_path(user, exam_id)
    try:
        return Exam.model_validate_json(path.read_text())
    except (OSError, ValidationError):   # missing or corrupt file
        raise HTTPException(404, "exam not found")


@app.post("/courses/{course_id}/materials", dependencies=[Depends(_limit_upload)])
def upload_materials(course_id: str, files: list[UploadFile], user: str = Depends(current_user)):
    _valid(course_id)
    sections = []
    for f in files:
        sections += _read(extract_sections, f)
    if not sections:
        raise HTTPException(422, "no section headings found (expected lines like '3.6.8 Title')")
    store.index_sections(_store_key(user, course_id), sections)
    return {"sections": len(sections)}


@app.post("/courses/{course_id}/past-exam", dependencies=[Depends(_limit_upload)])
def upload_past_exam(course_id: str, file: UploadFile, user: str = Depends(current_user),
                     llm=Depends(get_llm)) -> StyleProfile:
    _valid(course_id)
    text = _read(extract_text, file)
    profile = build_style_profile(text, llm)
    out = _course_dir(user, course_id)
    out.mkdir(parents=True, exist_ok=True)
    (out / "profile.json").write_text(profile.model_dump_json())
    (out / "past_exam.txt").write_text(text, encoding="utf-8")   # generated questions must not copy it
    return profile


@app.get("/courses/{course_id}/topics")
def topics(course_id: str, user: str = Depends(current_user)):
    _valid(course_id)
    return [{"id": s.id, "title": s.title} for s in store.list_topics(_store_key(user, course_id))]


@app.get("/difficulties")
def difficulties():
    return [{"id": k, "label": v["label"], "description": v["description"]} for k, v in LEVELS.items()]


class ExamRequest(BaseModel):
    topic_ids: list[str]
    num_questions: int = Field(ge=1, le=50)
    difficulty: Difficulty = "standard"


@app.post("/courses/{course_id}/exams", dependencies=[Depends(_limit_generate)])
def create_exam(course_id: str, req: ExamRequest, user: str = Depends(current_user),
                llm=Depends(get_llm), verifier=Depends(get_verifier)) -> Exam:
    _valid(course_id)
    if not req.topic_ids:
        raise HTTPException(400, "select at least one topic")
    course = _course_dir(user, course_id)
    try:
        base = StyleProfile.model_validate_json((course / "profile.json").read_text())
    except (OSError, ValidationError):   # none saved, or corrupt
        base = DEFAULT_PROFILE
    if not base.slots:
        base = DEFAULT_PROFILE
    past = course / "past_exam.txt"
    refs = [past.read_text(encoding="utf-8")] if past.exists() else []
    slots = [base.slots[i % len(base.slots)] for i in range(req.num_questions)]
    try:
        exam = generate_exam(_store_key(user, course_id), StyleProfile(slots=slots), req.topic_ids, llm,
                             verifier, reference_texts=refs, difficulty=req.difficulty)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError:
        raise HTTPException(503, "sandbox unavailable")
    if not exam.questions:
        raise HTTPException(502, "could not produce any questions; try different topics")
    exam = exam.model_copy(update={"course_id": course_id})   # never expose the per-user store key
    path = _exam_path(user, exam.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(exam.model_dump_json())
    hidden = [q.model_copy(update={"answer": "", "verify": None}) for q in exam.questions]
    return exam.model_copy(update={"questions": hidden})


@app.get("/exams/{exam_id}/key")
def exam_key(exam_id: str, user: str = Depends(current_user)) -> Exam:
    return _load_exam(user, exam_id)


class GradeRequest(BaseModel):
    answers: dict[str, str]


def _norm(s: str) -> str:
    return " ".join(s.split()).lower()


@app.post("/exams/{exam_id}/grade")
def grade(exam_id: str, req: GradeRequest, user: str = Depends(current_user)):
    score = total = 0
    review: list[str] = []
    for q in _load_exam(user, exam_id).questions:
        if q.badge == "unverified":
            continue   # conceptual: self-graded, not scored
        total += q.points
        accepted = {_norm(q.answer)} | ({_norm(q.verify.expected_stdout)} if q.verify else set())
        if _norm(req.answers.get(q.id, "")) in accepted:
            score += q.points
        elif q.source_section not in review:
            review.append(q.source_section)
    return {"score": score, "total": total, "review": review}
