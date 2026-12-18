from app.llm import FakeLLM
from app.profile import DEFAULT_PROFILE, build_style_profile
from app.schemas import QuestionSlot, StyleProfile


def test_profile_from_exam():
    slots = [QuestionSlot(kind=f"k{i}", points=p, description="d")
             for i, p in enumerate([10, 10, 10, 10, 20, 20, 20])]
    llm = FakeLLM([StyleProfile(slots=slots).model_dump_json()])
    p = build_style_profile("Q1 ...", llm)
    assert len(p.slots) == 7
    assert sum(s.points for s in p.slots) == 100


def test_no_exam_gives_default_without_llm():
    for text in (None, "", "  \n"):
        llm = FakeLLM([])
        assert build_style_profile(text, llm) is DEFAULT_PROFILE
        assert len(llm.calls) == 0
    assert len(DEFAULT_PROFILE.slots) == 5
    assert sum(s.points for s in DEFAULT_PROFILE.slots) == 100
