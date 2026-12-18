import pytest

from app.llm import FakeLLM, LLMError
from app.schemas import StyleProfile


def test_parses_valid_json():
    llm = FakeLLM(['{"slots":[{"kind":"switch","points":10,"description":"x"}]}'])
    assert llm.complete_json("s", "u", StyleProfile).slots[0].points == 10


def test_retries_once_then_raises():
    llm = FakeLLM(["not json", "{}"])
    with pytest.raises(LLMError):
        llm.complete_json("s", "u", StyleProfile)
    assert len(llm.calls) == 2


def test_retry_prompt_includes_error():
    llm = FakeLLM(["not json", '{"slots":[]}'])
    assert llm.complete_json("s", "u", StyleProfile).slots == []
    assert len(llm.calls) == 2
    assert llm.calls[1][1] != llm.calls[0][1]
    assert llm.calls[1][1].startswith("u")


def test_strips_code_fences():
    llm = FakeLLM(['```json\n{"slots":[]}\n```'])
    assert llm.complete_json("s", "u", StyleProfile).slots == []
