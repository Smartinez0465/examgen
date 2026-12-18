from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import store
from app.api import app, get_llm, get_verifier
from app.llm import FakeLLM
from app.schemas import Question, QuestionSlot, StyleProfile, VerifyResult, VerifySpec

FIXTURE = Path(__file__).parent / "fixtures" / "ch3_sample.pdf"
PROFILE = StyleProfile(slots=[QuestionSlot(kind="trace", points=10, description="trace it")])


def q(answer="7", verify=True) -> str:
    spec = VerifySpec(language="c", source="x", expected_stdout="7") if verify else None
    return Question(id="x", kind="k", points=1, prompt="What does this switch print for x = 2?",
                    answer=answer, source_section="3.6.8", verify=spec).model_dump_json()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    state = {"llm": FakeLLM([]), "verify": lambda spec: VerifyResult(ok=True, stdout="7", reason="")}
    app.dependency_overrides[get_llm] = lambda: state["llm"]
    app.dependency_overrides[get_verifier] = lambda: (lambda spec: state["verify"](spec))
    yield TestClient(app), state
    app.dependency_overrides.clear()


def upload(client, url, name="ch3.pdf"):
    with open(FIXTURE, "rb") as f:
        return client.post(url, files=[("files" if "materials" in url else "file", (name, f, "application/pdf"))])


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
