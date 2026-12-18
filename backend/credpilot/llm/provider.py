"""LLM provider abstraction. `mock` means "no model": callers use deterministic code."""
import json
import logging
from dataclasses import asdict, dataclass
from functools import lru_cache

from ..config import get_settings

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def as_dict(self) -> dict:
        return asdict(self)


class MockProvider:
    name = "mock"
    model = "none"

    def structured(self, system: str, prompt: str, schema: dict) -> tuple[dict, Usage]:
        raise LLMError("no language model is configured")


class AnthropicProvider:
    name = "anthropic"

    def __init__(self):
        import anthropic

        self._sdk = anthropic
        self.client = anthropic.Anthropic(timeout=90.0, max_retries=2)
        self.model = get_settings().anthropic_model

    def structured(self, system: str, prompt: str, schema: dict) -> tuple[dict, Usage]:
        extra = {}
        if self.model in ("claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2"):
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        try:
            api = self.client.beta.messages if extra else self.client.messages
            response = api.create(
                model=self.model, max_tokens=16000, system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={"format": {"type": "json_schema", "schema": schema}}, **extra)
        except self._sdk.AuthenticationError as exc:
            raise LLMError("Anthropic authentication failed") from exc
        except self._sdk.RateLimitError as exc:
            raise LLMError("Anthropic rate limit reached") from exc
        except self._sdk.APIStatusError as exc:
            raise LLMError(f"Anthropic API error {exc.status_code}") from exc
        except self._sdk.APIConnectionError as exc:
            raise LLMError("could not reach the Anthropic API") from exc
        if response.stop_reason in ("refusal", "max_tokens"):
            raise LLMError(f"model stopped early: {response.stop_reason}")
        body = next((b.text for b in response.content if b.type == "text"), "")
        usage = Usage(response.usage.input_tokens, response.usage.output_tokens)
        return _parse(body), usage


class OpenAIProvider:
    name = "openai"

    def __init__(self):
        import openai

        self._sdk = openai
        self.client = openai.OpenAI(timeout=90.0, max_retries=2)
        self.model = get_settings().openai_model

    def structured(self, system: str, prompt: str, schema: dict) -> tuple[dict, Usage]:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                response_format={"type": "json_schema", "json_schema": {
                    "name": "response", "schema": schema, "strict": True}})
        except self._sdk.OpenAIError as exc:
            raise LLMError(f"OpenAI request failed: {type(exc).__name__}") from exc
        usage = Usage(response.usage.prompt_tokens, response.usage.completion_tokens)
        return _parse(response.choices[0].message.content or ""), usage


def _parse(body: str) -> dict:
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise LLMError("model did not return valid JSON") from exc


@lru_cache
def get_provider():
    kind = get_settings().llm_provider
    try:
        if kind == "anthropic":
            return AnthropicProvider()
        if kind == "openai":
            return OpenAIProvider()
    except Exception as exc:  # missing SDK or credentials: degrade, visibly
        log.warning("LLM provider %s unavailable (%s); using deterministic mode", kind, type(exc).__name__)
    return MockProvider()
