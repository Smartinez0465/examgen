from pathlib import Path

import pymupdf
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import api, store
from app.api import app, get_llm, get_verifier
from app.auth import current_user
from app.limits import RateLimiter
from app.llm import BusyError, FakeLLM, LLMError, ProviderError
from app.schemas import Question, QuestionSlot, StyleProfile, VerifyResult, VerifySpec

FIXTURE = Path(__file__).parent / "fixtures" / "ch3_sample.pdf"
PROFILE = StyleProfile(slots=[QuestionSlot(kind="trace", points=10, description="trace it")])


def q(answer="7", verify=True, prompt="What does this switch print for x = 2?") -> str:
    spec = VerifySpec(language="c", source='int main(){printf("%d\\n", 3 + 4);}', expected_stdout="7") if verify else None
    return Question(id="x", kind="k", points=1, prompt=prompt,
                    answer=answer, source_section="3.6.8", verify=spec).model_dump_json()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    state = {"llm": FakeLLM([]), "verify": lambda spec: VerifyResult(ok=True, stdout="7", reason=""),
             "user": "user-a"}
    app.dependency_overrides[current_user] = lambda: state["user"]
    app.dependency_overrides[get_llm] = lambda: state["llm"]
    app.dependency_overrides[get_verifier] = lambda: (lambda spec: state["verify"](spec))
    for limit in (api.generate_limit, api.upload_limit):
        limit._hits.clear()   # module-level counts would leak between tests
    # the early-401 middleware only wants a Bearer header; the override above stands in for the real check
    yield TestClient(app, headers={"Authorization": "Bearer test"}), state
    app.dependency_overrides.clear()


def upload(client, url, name="ch3.pdf", data=None):
    data = FIXTURE.read_bytes() if data is None else data
    return client.post(url, files=[("files" if "materials" in url else "file", (name, data, "application/pdf"))])


def pdf(text: str) -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_textbox(pymupdf.Rect(50, 50, 550, 800), text)
    return doc.tobytes()


PAST = ("Question four asks you to trace the following assembly listing carefully "
        "and report the final value held in register rax after it returns")


def test_end_to_end(env):
    client, state = env
    r = upload(client, "/courses/cs350/materials")
    assert r.status_code == 200 and r.json()["sections"] > 0

    topics = client.get("/courses/cs350/topics").json()
    assert {"id": "3.6.8", "title": "Switch Statements"} in topics
    assert client.get("/courses/nope/topics").json() == []

    state["llm"] = FakeLLM([PROFILE.model_dump_json()])
    r = upload(client, "/courses/cs350/past-exam")
    assert r.status_code == 200 and r.json() == PROFILE.model_dump()

    state["llm"] = FakeLLM([q(), q(verify=False)])
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 2})
    assert r.status_code == 200
    exam = r.json()
    assert [x["badge"] for x in exam["questions"]] == ["verified", "unverified"]
    assert all(x["answer"] == "" and x["verify"] is None for x in exam["questions"])

    key = client.get(f"/exams/{exam['id']}/key").json()
    assert [x["answer"] for x in key["questions"]] == ["7", "7"]
    assert key["questions"][0]["verify"] is not None

    r = client.post(f"/exams/{exam['id']}/grade", json={"answers": {"q1": " 7 "}})
    assert r.json() == {"score": 10, "total": 10, "review": []}
    r = client.post(f"/exams/{exam['id']}/grade", json={"answers": {}})
    assert r.json() == {"score": 0, "total": 10, "review": ["3.6.8"]}


def test_bad_requests(env):
    client, state = env
    upload(client, "/courses/cs350/materials")
    assert client.post("/courses/cs350/exams", json={"topic_ids": [], "num_questions": 1}).status_code == 400
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["9.9"], "num_questions": 1})
    assert r.status_code == 400 and "9.9" in r.json()["detail"]
    assert client.get("/courses/bad.id/topics").status_code == 400
    assert client.get("/exams/bad.id/key").status_code == 400
    assert client.get("/exams/missing/key").status_code == 404
    assert client.post("/courses/cs350/exams", json={"topic_ids": ["3.6"], "num_questions": 0}).status_code == 422


def test_sandbox_down_is_503(env):
    client, state = env
    upload(client, "/courses/cs350/materials")
    def boom(spec):
        raise RuntimeError("docker")
    state["verify"] = boom
    state["llm"] = FakeLLM([q()])
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 1})
    assert r.status_code == 503


def test_llm_setup_failure_is_502(env):
    client, _ = env
    upload(client, "/courses/cs350/materials")
    def broken():
        raise LLMError("could not set up LLM provider 'anthropic': no API key")
    app.dependency_overrides[get_llm] = broken
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 1})
    assert r.status_code == 502 and "no API key" in r.json()["detail"]


def test_provider_error_during_generation_is_502(env):
    client, state = env
    upload(client, "/courses/cs350/materials")
    class Down(FakeLLM):
        def _raw(self, system, user, schema):
            raise ProviderError("Anthropic API error: rate limited")
    state["llm"] = Down([])
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 1})
    assert r.status_code == 502 and "rate limited" in r.json()["detail"]


def test_busy_llm_returns_503(env):
    client, state = env
    upload(client, "/courses/cs350/materials")
    class Busy(FakeLLM):
        def _raw(self, system, user, schema):
            raise BusyError("x")
    state["llm"] = Busy([])
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 1})
    assert r.status_code == 503
    assert r.json()["detail"] == "The AI service is busy or has reached its usage limit. Try again later."


def test_empty_results_are_errors(env):
    client, state = env
    r = upload(client, "/courses/cs350/materials", data=pdf("Just prose here, nothing that looks like a numbered heading."))
    assert r.status_code == 422 and "no section headings" in r.json()["detail"]
    upload(client, "/courses/cs350/materials")
    state["llm"] = FakeLLM([q(answer="8"), q(answer="9")])   # never states expected "7": dropped
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 1})
    assert r.status_code == 502 and "could not produce any questions" in r.json()["detail"]
    assert client.post("/courses/cs350/exams", json={"topic_ids": ["3.6"], "num_questions": 51}).status_code == 422


def test_corrupt_files(env, tmp_path):
    client, state = env
    r = upload(client, "/courses/cs350/materials", data=b"not a pdf")
    assert r.status_code == 422 and r.json()["detail"] == "could not read .pdf file"
    r = upload(client, "/courses/cs350/past-exam", name="exam.png", data=b"not a png")
    assert r.status_code == 422 and r.json()["detail"] == "could not read .png file"
    upload(client, "/courses/cs350/materials")
    (tmp_path / "courses" / "user-a" / "cs350").mkdir(parents=True)
    (tmp_path / "courses" / "user-a" / "cs350" / "profile.json").write_text("{broken")
    state["llm"] = FakeLLM([q()])
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 1})
    assert r.status_code == 200 and r.json()["questions"][0]["kind"] == "trace"   # DEFAULT_PROFILE slot 1
    (tmp_path / "exams" / "user-a").mkdir(parents=True, exist_ok=True)
    (tmp_path / "exams" / "user-a" / "bad.json").write_text("{broken")
    assert client.get("/exams/bad/key").status_code == 404


def test_question_copying_the_past_exam_is_rejected(env):
    client, state = env
    upload(client, "/courses/cs350/materials")
    state["llm"] = FakeLLM([PROFILE.model_dump_json()])
    assert upload(client, "/courses/cs350/past-exam", data=pdf(PAST)).status_code == 200
    copied = q(prompt="Trace the following assembly listing carefully and report the final value held in register rax.")
    state["llm"] = FakeLLM([copied, q()])
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 1})
    assert r.status_code == 200 and len(state["llm"].calls) == 2
    assert r.json()["questions"][0]["prompt"] == "What does this switch print for x = 2?"


def test_missing_tesseract_is_503(env, monkeypatch):
    import pytesseract

    from app import api
    def no_ocr(path):
        raise pytesseract.TesseractNotFoundError()
    monkeypatch.setattr(api, "extract_sections", no_ocr)
    client, _ = env
    r = upload(client, "/courses/cs350/materials", name="slide.png", data=b"png")
    assert r.status_code == 503 and r.json()["detail"] == "OCR unavailable: install Tesseract"


def test_grading_accepts_key_answer_or_verified_stdout_normalized(env):
    client, state = env
    upload(client, "/courses/cs350/materials")
    state["llm"] = FakeLLM([PROFILE.model_dump_json()])
    upload(client, "/courses/cs350/past-exam")
    state["llm"] = FakeLLM([q(answer="It prints  7")])   # key text must state stdout "7" to be verified
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 1})
    assert r.status_code == 200, r.text
    exam = r.json()
    for ans, score in [("  it PRINTS\n 7", 10), ("7", 10), ("8", 0)]:
        r = client.post(f"/exams/{exam['id']}/grade", json={"answers": {"q1": ans}})
        assert r.json()["score"] == score, ans


def test_oversize_upload_is_413(env, monkeypatch):
    from app import api
    client, _ = env
    monkeypatch.setattr(api, "MAX_UPLOAD_BYTES", 100)
    r = upload(client, "/courses/cs350/materials")
    assert r.status_code == 413 and "limit" in r.json()["detail"]
    assert upload(client, "/courses/cs350/past-exam").status_code == 413


def test_difficulties_listed_in_order(env):
    client, _ = env
    r = client.get("/difficulties").json()
    assert [d["id"] for d in r] == ["standard", "hard", "challenge"]
    assert all(set(d) == {"id", "label", "description"} and d["label"] and d["description"] for d in r)


def test_difficulty_passes_through(env):
    from app.generate import LEVELS
    client, state = env
    upload(client, "/courses/cs350/materials")
    state["llm"] = FakeLLM([q()])
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 1, "difficulty": "hard"})
    assert r.status_code == 200 and r.json()["difficulty"] == "hard"
    assert LEVELS["hard"]["guidance"] in state["llm"].calls[0][1]
    assert client.get(f"/exams/{r.json()['id']}/key").json()["difficulty"] == "hard"
    state["llm"] = FakeLLM([q()])
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 1})
    assert r.json()["difficulty"] == "standard"
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 1, "difficulty": "impossible"})
    assert r.status_code == 422


def test_users_are_isolated(env):
    client, state = env
    upload(client, "/courses/cs350/materials")
    one_slot = StyleProfile(slots=[QuestionSlot(kind="mine", points=3, description="user-a style")])
    state["llm"] = FakeLLM([one_slot.model_dump_json()])
    upload(client, "/courses/cs350/past-exam", data=pdf(PAST))
    state["llm"] = FakeLLM([q()])
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 1})
    assert r.json()["questions"][0]["kind"] == "mine"
    exam_id = r.json()["id"]

    state["user"] = "user-b"
    assert client.get("/courses/cs350/topics").json() == []
    assert client.get(f"/exams/{exam_id}/key").status_code == 404
    assert client.post(f"/exams/{exam_id}/grade", json={"answers": {}}).status_code == 404
    upload(client, "/courses/cs350/materials")
    state["llm"] = FakeLLM([q()])
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 1})
    assert r.status_code == 200
    assert r.json()["questions"][0]["kind"] == "trace"   # DEFAULT_PROFILE, not user-a's


def test_exam_keeps_plain_course_id(env):
    client, state = env
    upload(client, "/courses/cs350/materials")
    state["llm"] = FakeLLM([q()])
    r = client.post("/courses/cs350/exams", json={"topic_ids": ["3.6.8"], "num_questions": 1})
    assert r.json()["course_id"] == "cs350"
    assert client.get(f"/exams/{r.json()['id']}/key").json()["course_id"] == "cs350"


def test_routes_need_login(env):
    client, _ = env
    def reject():
        raise HTTPException(401, "rejected by current_user")
    app.dependency_overrides[current_user] = reject   # a header gets past the middleware; routes must still check
    body = {"topic_ids": ["3.6.8"], "num_questions": 1}
    responses = [
        client.get("/courses/cs350/topics"),
        upload(client, "/courses/cs350/materials"),
        upload(client, "/courses/cs350/past-exam"),
        client.post("/courses/cs350/exams", json=body),
        client.get("/exams/e/key"),
        client.post("/exams/e/grade", json={"answers": {}}),
    ]
    assert [r.status_code for r in responses] == [401] * 6
    assert {r.json()["detail"] for r in responses} == {"rejected by current_user"}
    assert client.get("/difficulties").status_code == 200


def test_missing_bearer_is_401_before_route(env):
    client, _ = env
    del app.dependency_overrides[current_user]
    del client.headers["Authorization"]
    r = upload(client, "/courses/cs350/materials")
    assert r.status_code == 401 and r.json() == {"detail": "not logged in"}
    assert client.get("/difficulties").status_code == 200
    r = client.get("/courses/cs350/topics", headers={"Authorization": "Basic x"})
    assert r.status_code == 401 and r.json() == {"detail": "not logged in"}


def test_bearer_scheme_is_case_insensitive(env):
    client, _ = env
    assert client.get("/courses/cs350/topics", headers={"Authorization": "bEaReR x"}).status_code == 200


def test_generate_limit_returns_429(env, monkeypatch):
    client, state = env
    monkeypatch.setattr(api, "generate_limit", RateLimiter(1, 3600))
    upload(client, "/courses/cs350/materials")
    state["llm"] = FakeLLM([q(), q()])
    body = {"topic_ids": ["3.6.8"], "num_questions": 1}
    assert client.post("/courses/cs350/exams", json=body).status_code == 200
    r = client.post("/courses/cs350/exams", json=body)
    assert r.status_code == 429 and r.json()["detail"] == "Too many requests. Try again in 60 minutes."
    assert len(state["llm"].calls) == 1


def test_upload_limit_covers_both_upload_routes(env, monkeypatch):
    client, state = env
    monkeypatch.setattr(api, "upload_limit", RateLimiter(1, 3600))
    assert upload(client, "/courses/cs350/materials").status_code == 200
    assert upload(client, "/courses/cs350/materials").status_code == 429
    assert upload(client, "/courses/cs350/past-exam").status_code == 429
    assert state["llm"].calls == []
