"""LLM provider abstraction. `mock` means "no model": callers use deterministic code.

Two kinds of failure are kept apart. `LLMConfigError` (missing or rejected key,
unknown model) must reach the user: live mode never turns into rule-based mode on
its own. Any other `LLMError` is transient, and a caller may fall back provided
the result says so.
"""
import json
import logging
import time
from dataclasses import asdict, dataclass
from functools import lru_cache
from importlib.util import find_spec
from typing import Any

from ..config import get_settings

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    def __init__(self, message: str, kind: str = "error"):
        super().__init__(message)
        self.kind = kind


class LLMConfigError(LLMError):
    """Live mode cannot work until the configuration is fixed."""


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0  # includes thinking tokens, which are billed as output
    thinking_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(*(a + b for a, b in zip(asdict(self).values(), asdict(other).values())))

    def as_dict(self) -> dict:
        return asdict(self)


def call_record(step: str, usage: Usage, error: str | None = None) -> dict:
    """One workflow step's use of the model, kept with the result."""
    return {"step": step, "error": error, **usage.as_dict()}


def summarise(records: list[dict]) -> dict:
    """What the model actually did in one run: rules | live | degraded | not_called."""
    s = get_settings()
    calls = [r for r in records if r.get("step")]
    failed = [{"step": r["step"], "error": r["error"]} for r in calls if r["error"]]
    if s.llm_provider == "mock":
        mode = "rules"
    else:
        mode = "degraded" if failed else "live" if calls else "not_called"
    return {"mode": mode, "provider": s.llm_provider, "model": s.llm_model,
            "steps": [r["step"] for r in calls if not r["error"]], "failures": failed,
            **{k: sum(r[k] for r in calls) for k in Usage().as_dict()}}


class MockProvider:
    name = "mock"
    model = "none"

    def structured(self, system: str, prompt: str, schema: dict) -> tuple[dict, Usage]:
        raise LLMError("no language model is configured")


def _transports() -> list:
    """The HTTP libraries an SDK may raise from. google-genai 3.x uses httpx2 when it is installed, and
    its exceptions do not inherit from httpx's."""
    import importlib

    return [importlib.import_module(name) for name in ("httpx", "httpx2") if find_spec(name)]


class GeminiProvider:
    name = "gemini"

    def __init__(self, client=None):
        s = get_settings()
        self.model = s.gemini_model
        if client is None:
            key = s.gemini_api_key.get_secret_value().strip()
            if not key:
                raise LLMConfigError("GEMINI_API_KEY is not set", "config")
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=key, http_options=types.HttpOptions(
                timeout=int(s.llm_timeout_s * 1000),
                retry_options=types.HttpRetryOptions(
                    attempts=s.llm_max_attempts, initial_delay=1.0, max_delay=20.0,
                    http_status_codes=[429, 500, 502, 503, 504])))
        self.client = client

    def check(self) -> None:
        """Confirm the key and model without spending generation quota."""
        self._request(lambda: self.client.models.get(model=self.model))

    def structured(self, system: str, prompt: str, schema: dict) -> tuple[dict, Usage]:
        from google.genai import types

        started = time.perf_counter()
        response = self._request(lambda: self.client.models.generate_content(
            model=self.model, contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system, response_mime_type="application/json",
                response_json_schema=schema, max_output_tokens=8192)))
        meta = response.usage_metadata
        thinking = (meta and meta.thoughts_token_count) or 0
        usage = Usage((meta and meta.prompt_token_count) or 0,
                      ((meta and meta.candidates_token_count) or 0) + thinking, thinking)
        log.info("gemini model=%s input=%s output=%s ms=%d", self.model, usage.input_tokens,
                 usage.output_tokens, (time.perf_counter() - started) * 1000)
        candidate = response.candidates[0] if response.candidates else None
        finish = getattr(candidate and candidate.finish_reason, "name", None)
        if candidate is None or finish not in (None, "STOP"):
            raise LLMError(f"Gemini returned no complete answer ({finish or 'no candidate'})", "invalid_response")
        return _checked(response.text or "", schema), usage

    def _request(self, call):
        from google.genai import errors

        transports = _transports()
        try:
            return call()
        except errors.APIError as exc:
            code, status = exc.code, exc.status or ""
            log.warning("gemini request failed: %s %s", code, status)
            # An invalid key is reported as 400, not 401.
            if code in (401, 403) or (code == 400 and "api key" in str(exc.message).lower()):
                raise LLMConfigError("Gemini rejected the API key or its permissions", "auth") from None
            if code == 402:  # never carry on, or fall back, when the provider asks for payment
                raise LLMConfigError("Gemini requires payment for this request", "billing") from None
            if code == 400 and (status == "FAILED_PRECONDITION" or "billing" in str(exc.message).lower()):
                raise LLMConfigError("Gemini says the free tier is unavailable or billing is required",
                                     "billing") from None
            if code == 404:
                raise LLMConfigError(f"Gemini model '{self.model}' is not available", "model") from None
            if code == 429:
                raise LLMError("Gemini quota or rate limit reached", "quota") from None
            if code == 504 or status == "DEADLINE_EXCEEDED":
                raise LLMError("Gemini request timed out", "timeout") from None
            kind = "server" if code >= 500 else "bad_request"
            raise LLMError(f"Gemini API error {code} {status}".strip(), kind) from None
        except tuple(t.TimeoutException for t in transports):
            raise LLMError("Gemini request timed out", "timeout") from None
        except tuple(t.HTTPError for t in transports):
            raise LLMError("could not reach the Gemini API", "network") from None


class AnthropicProvider:
    name = "anthropic"

    def __init__(self):
        import anthropic

        s = get_settings()
        self._sdk = anthropic
        self.client = anthropic.Anthropic(timeout=s.llm_timeout_s, max_retries=s.llm_max_attempts - 1)
        self.model = s.anthropic_model

    def check(self) -> None:
        try:
            self.client.models.retrieve(self.model)
        except self._sdk.AnthropicError as exc:
            raise self._error(exc) from None

    def _error(self, exc: Exception) -> LLMError:
        sdk = self._sdk
        if isinstance(exc, sdk.AuthenticationError | sdk.PermissionDeniedError):
            return LLMConfigError("Anthropic authentication failed", "auth")
        if isinstance(exc, sdk.NotFoundError):
            return LLMConfigError(f"Anthropic model '{self.model}' is not available", "model")
        if isinstance(exc, sdk.RateLimitError):
            return LLMError("Anthropic rate limit reached", "quota")
        if isinstance(exc, sdk.APIStatusError):
            return LLMError(f"Anthropic API error {exc.status_code}", "server")
        if isinstance(exc, sdk.APIConnectionError):
            return LLMError("could not reach the Anthropic API", "network")
        return LLMConfigError("Anthropic credentials are not usable", "auth")

    def structured(self, system: str, prompt: str, schema: dict) -> tuple[dict, Usage]:
        extra: dict[str, Any] = {}
        if self.model in ("claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2"):
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        try:
            api: Any = self.client.beta.messages if extra else self.client.messages
            response = api.create(
                model=self.model, max_tokens=16000, system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={"format": {"type": "json_schema", "schema": schema}}, **extra)
        except (self._sdk.AnthropicError, TypeError) as exc:  # TypeError: no credentials
            raise self._error(exc) from None
        if response.stop_reason in ("refusal", "max_tokens"):
            raise LLMError(f"model stopped early: {response.stop_reason}", "invalid_response")
        body = next((b.text for b in response.content if b.type == "text"), "")
        usage = Usage(response.usage.input_tokens, response.usage.output_tokens)
        return _checked(body, schema), usage


class OpenAIProvider:
    name = "openai"

    def __init__(self):
        import openai

        s = get_settings()
        self._sdk = openai
        try:
            self.client = openai.OpenAI(timeout=s.llm_timeout_s, max_retries=s.llm_max_attempts - 1)
        except openai.OpenAIError:
            raise LLMConfigError("OPENAI_API_KEY is not set", "config") from None
        self.model = s.openai_model

    def check(self) -> None:
        try:
            self.client.models.retrieve(self.model)
        except self._sdk.OpenAIError as exc:
            raise self._error(exc) from None

    def _error(self, exc: Exception) -> LLMError:
        sdk = self._sdk
        if isinstance(exc, sdk.AuthenticationError | sdk.PermissionDeniedError | sdk.NotFoundError):
            return LLMConfigError(f"OpenAI rejected the key or model: {type(exc).__name__}", "auth")
        return LLMError(f"OpenAI request failed: {type(exc).__name__}",
                        "quota" if isinstance(exc, sdk.RateLimitError) else "server")

    def structured(self, system: str, prompt: str, schema: dict) -> tuple[dict, Usage]:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                response_format={"type": "json_schema", "json_schema": {
                    "name": "response", "schema": schema, "strict": True}})
        except self._sdk.OpenAIError as exc:
            raise self._error(exc) from None
        counted = response.usage
        usage = Usage(counted.prompt_tokens, counted.completion_tokens) if counted else Usage()
        return _checked(response.choices[0].message.content or "", schema), usage


_TYPES = {"object": dict, "array": list, "string": str, "integer": int, "boolean": bool, "null": type(None)}


def _matches(value, schema: dict) -> bool:
    """The subset of JSON Schema this application uses."""
    kinds = schema.get("type")
    if kinds:
        kinds = [kinds] if isinstance(kinds, str) else kinds
        if not any(isinstance(value, _TYPES[k]) and not (k == "integer" and isinstance(value, bool))
                   for k in kinds):
            return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    if isinstance(value, dict):
        props = schema.get("properties", {})
        if any(k not in value for k in schema.get("required", [])):
            return False
        if schema.get("additionalProperties") is False and set(value) - set(props):
            return False
        return all(_matches(v, props[k]) for k, v in value.items() if k in props)
    if isinstance(value, list):
        return all(_matches(v, schema.get("items", {})) for v in value)
    return True


def _checked(body: str, schema: dict) -> dict:
    try:
        value = json.loads(body)
    except json.JSONDecodeError:
        raise LLMError("model did not return valid JSON", "invalid_response") from None
    if not _matches(value, schema):
        raise LLMError("model output does not match the required schema", "invalid_response")
    return value


@lru_cache
def get_provider():
    """The configured provider. Raises LLMConfigError rather than substituting another."""
    kind = get_settings().llm_provider
    if kind == "mock":
        return MockProvider()
    factory = {"gemini": GeminiProvider, "anthropic": AnthropicProvider, "openai": OpenAIProvider}[kind]
    try:
        return factory()
    except ImportError:
        raise LLMConfigError(f"the SDK for provider '{kind}' is not installed", "config") from None


_probe: dict = {}


def status(ttl: float = 300.0) -> dict:
    """Configured mode and whether the provider answers. Never contains secrets."""
    s = get_settings()
    out = {"mode": "rules" if s.llm_provider == "mock" else "live", "provider": s.llm_provider,
           "model": s.llm_model, "available": None, "detail": None}
    if s.llm_provider == "mock":
        return out
    key = (s.llm_provider, s.llm_model)
    cached = _probe.get(key)
    if cached is None or time.monotonic() - cached[0] > ttl:
        try:
            get_provider().check()
            cached = (time.monotonic(), True, None)
        except LLMError as exc:
            cached = (time.monotonic(), False, str(exc))
        _probe[key] = cached
    return {**out, "available": cached[1], "detail": cached[2]}
