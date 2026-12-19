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


def test_anthropic_sdk_errors_become_llm_error():
    import anthropic
    import httpx

    from app.llm import AnthropicLLM

    class Boom:
        def create(self, **kw):
            raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))

    llm = AnthropicLLM.__new__(AnthropicLLM)   # skip __init__: no API key needed
    llm.model = "m"
    llm.client = type("C", (), {"beta": type("B", (), {"messages": Boom()})()})()
    with pytest.raises(LLMError, match="Connection"):
        llm.complete_json("s", "u", StyleProfile)


def test_get_llm_setup_errors_are_llm_errors(monkeypatch):
    from app.llm import get_llm

    monkeypatch.setenv("LLM_PROVIDER", "nope")
    with pytest.raises(LLMError, match="nope"):
        get_llm()


def test_fake_llm_exhaustion_raises_llm_error():
    with pytest.raises(LLMError, match="ran out"):
        FakeLLM([]).complete_json("s", "u", StyleProfile)


def test_retry_prompt_contains_validation_error_text():
    llm = FakeLLM(["not json", '{"slots":[]}'])
    llm.complete_json("s", "u", StyleProfile)
    assert "previous reply was invalid" in llm.calls[1][1]
    assert "Invalid JSON" in llm.calls[1][1]   # pydantic's own error text


def test_anthropic_refusal_becomes_llm_error():
    from types import SimpleNamespace

    from app.llm import AnthropicLLM

    class Messages:
        def create(self, **kw):
            return SimpleNamespace(stop_reason="refusal", content=[])

    llm = AnthropicLLM(client=SimpleNamespace(beta=SimpleNamespace(messages=Messages())))
    with pytest.raises(LLMError, match="refused"):
        llm.complete_json("s", "u", StyleProfile)


def test_openai_sends_the_reply_schema_as_json_schema():
    # LM Studio rejects response_format json_object; json_schema also lets it constrain the output
    from types import SimpleNamespace

    from app.llm import OpenAILLM

    sent = {}

    class Completions:
        def create(self, **kw):
            sent.update(kw)
            msg = SimpleNamespace(content='{"slots":[]}')
            return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    llm = OpenAILLM(client=SimpleNamespace(chat=SimpleNamespace(completions=Completions())))
    assert llm.complete_json("s", "u", StyleProfile).slots == []
    fmt = sent["response_format"]
    assert fmt["type"] == "json_schema"
    assert fmt["json_schema"]["name"] == "StyleProfile"
    assert fmt["json_schema"]["schema"] == StyleProfile.model_json_schema()
