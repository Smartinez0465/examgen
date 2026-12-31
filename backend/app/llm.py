import json
import os
import re
from abc import ABC, abstractmethod
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    pass


class ProviderError(LLMError):
    """The provider itself failed (auth, rate limit, network): retrying with a new prompt won't help."""


class BusyError(ProviderError):
    """Still rate limited or overloaded after the SDK's own retries: trying again later should work."""


BUSY_STATUS = {429, 503, 529}
MAX_RETRIES = 4   # the SDKs back off exponentially between tries


class LLM(Protocol):
    def complete_json(self, system: str, user: str, schema: type[T]) -> T: ...


def _strip_fences(text: str) -> str:
    m = re.match(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", text, re.DOTALL)
    return m.group(1) if m else text.strip()


class BaseLLM(ABC):
    @abstractmethod
    def _raw(self, system: str, user: str, schema: type[BaseModel]) -> str: ...

    def complete_json(self, system: str, user: str, schema: type[T]) -> T:
        system = (
            f"{system}\n\nReply with only a JSON object matching this JSON schema, "
            f"no prose:\n{json.dumps(schema.model_json_schema())}"
        )
        prompt = user
        for attempt in range(2):
            reply = self._raw(system, prompt, schema)
            try:
                return schema.model_validate_json(_strip_fences(reply))
            except (ValidationError, ValueError) as e:
                if attempt == 1:
                    raise LLMError(f"invalid reply after retry: {e}") from e
                prompt = (
                    f"{user}\n\nYour previous reply was invalid:\n{e}\n"
                    "Reply again with only a valid JSON object."
                )
        raise AssertionError("unreachable")


class FakeLLM(BaseLLM):
    def __init__(self, responses: list[str]):
        self.responses = list(responses)
        self.calls: list[tuple[str, str]] = []

    def _raw(self, system: str, user: str, schema: type[BaseModel]) -> str:
        self.calls.append((system, user))
        if not self.responses:
            raise LLMError("FakeLLM ran out of responses")
        return self.responses.pop(0)


class AnthropicLLM(BaseLLM):
    def __init__(self, *, client=None):   # client: test seam, skips the real SDK client
        import anthropic

        self.client = client or anthropic.Anthropic(max_retries=MAX_RETRIES)
        self.model = os.environ.get("LLM_MODEL", "claude-opus-5-5")

    def _raw(self, system: str, user: str, schema: type[BaseModel]) -> str:
        import anthropic

        try:
            resp = self.client.beta.messages.create(
                model=self.model, max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                output_config={"effort": "medium"},
                system=system, messages=[{"role": "user", "content": user}],
            )
        except anthropic.APIStatusError as e:
            cls = BusyError if e.status_code in BUSY_STATUS else ProviderError
            raise cls(f"Anthropic API error: {e}") from e
        except anthropic.APIError as e:   # status, auth, rate limit and connection errors
            raise ProviderError(f"Anthropic API error: {e}") from e
        if resp.stop_reason == "refusal":
            raise LLMError("model refused the request")
        return "".join(b.text for b in resp.content if b.type == "text")


class OpenAILLM(BaseLLM):
    """OpenAI, or any server speaking its API: set OPENAI_BASE_URL for a local model (LM Studio, Ollama)."""

    def __init__(self, *, client=None):   # client: test seam, skips the real SDK client
        import openai

        self.client = client or openai.OpenAI(max_retries=MAX_RETRIES)
        self.model = os.environ.get("LLM_MODEL", "gpt-5")

    def _raw(self, system: str, user: str, schema: type[BaseModel]) -> str:
        import openai

        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                # json_schema, not json_object: LM Studio only accepts this, and local servers use it to
                # constrain decoding so even a small model can only emit JSON of this shape
                response_format={"type": "json_schema", "json_schema": {
                    "name": schema.__name__, "schema": schema.model_json_schema()}},
            )
        except openai.APIStatusError as e:
            cls = BusyError if e.status_code in BUSY_STATUS else ProviderError
            raise cls(f"OpenAI API error: {e}") from e
        except openai.OpenAIError as e:
            raise ProviderError(f"OpenAI API error: {e}") from e
        return resp.choices[0].message.content or ""


def get_llm() -> LLM:
    provider = os.environ.get("LLM_PROVIDER", "anthropic")
    cls = {"anthropic": AnthropicLLM, "openai": OpenAILLM}.get(provider)
    if cls is None:
        raise ProviderError(f"unknown LLM_PROVIDER: {provider!r}")
    try:
        return cls()
    except Exception as e:   # SDK not installed, missing API key, ...
        raise ProviderError(f"could not set up LLM provider {provider!r}: {e}") from e
