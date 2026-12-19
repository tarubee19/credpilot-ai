"""Gemini provider and live/rule-based mode, with a mocked SDK client."""
from datetime import date
from types import SimpleNamespace as NS

import httpx
import pytest
from credpilot.agents.understand import understand
from credpilot.config import get_settings
from credpilot.llm import provider as llm
from google.genai import errors

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["answer"],
          "properties": {"answer": {"type": "string"}}}


def reply(text, finish="STOP", thoughts=7):
    return NS(text=text, candidates=[NS(finish_reason=NS(name=finish))],
              usage_metadata=NS(prompt_token_count=10, candidates_token_count=3, thoughts_token_count=thoughts))


def api_error(code, status="", message=""):
    return errors.APIError(code, {"error": {"code": code, "status": status, "message": message}})


class FakeClient:
    """Plays back responses or raises exceptions, recording each request."""

    def __init__(self, *outcomes):
        self.outcomes, self.requests = list(outcomes), []
        self.models = NS(generate_content=self._next, get=self._next)

    def _next(self, **kw):
        self.requests.append(kw)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def live(monkeypatch):
    """Configure live Gemini mode with a placeholder key; returns a client installer."""
    monkeypatch.setenv("CREDPILOT_LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-placeholder-key")

    def reset():
        get_settings.cache_clear()
        llm.get_provider.cache_clear()
        llm._probe.clear()

    reset()

    def install(*outcomes):
        client = FakeClient(*outcomes)
        provider = llm.GeminiProvider(client=client)
        monkeypatch.setattr(llm, "get_provider", lambda: provider)
        return client

    yield install
    monkeypatch.undo()
    reset()


def test_structured_output_and_token_usage(live):
    client = live(reply('{"answer": "ready"}'))
    out, usage = llm.get_provider().structured("sys", "question", SCHEMA)
    assert out == {"answer": "ready"}
    assert usage.as_dict() == {"input_tokens": 10, "output_tokens": 10, "thinking_tokens": 7}
    config = client.requests[0]["config"]
    assert config.response_json_schema == SCHEMA and config.system_instruction == "sys"


@pytest.mark.parametrize("response", [
    reply("not json"), reply('{"answer": 3}'), reply('{"answer": "a", "extra": 1}'), reply("{}"),
    reply('{"answer": "cut', finish="MAX_TOKENS")])
def test_unusable_output_is_an_error(live, response):
    live(response)
    with pytest.raises(llm.LLMError) as info:
        llm.get_provider().structured("s", "q", SCHEMA)
    assert info.value.kind == "invalid_response"


@pytest.mark.parametrize("exc,kind,fatal", [
    (api_error(400, "INVALID_ARGUMENT", "API key not valid."), "auth", True),
    (api_error(403, "PERMISSION_DENIED"), "auth", True),
    (api_error(404, "NOT_FOUND"), "model", True),
    (api_error(429, "RESOURCE_EXHAUSTED"), "quota", False),
    (api_error(503, "UNAVAILABLE"), "server", False),
    (api_error(504, "DEADLINE_EXCEEDED"), "timeout", False),
    (httpx.ReadTimeout("slow"), "timeout", False),
    (httpx.ConnectError("down"), "network", False),
])
def test_provider_errors_are_classified(live, exc, kind, fatal):
    live(exc)
    with pytest.raises(llm.LLMError) as info:
        llm.get_provider().structured("s", "q", SCHEMA)
    assert info.value.kind == kind
    assert isinstance(info.value, llm.LLMConfigError) is fatal


def test_missing_key_fails_instead_of_using_rules(live, monkeypatch):
    live()  # configure live mode, then remove the key and use the real factory
    monkeypatch.undo()
    monkeypatch.setenv("CREDPILOT_LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", " ")
    get_settings.cache_clear()
    llm.get_provider.cache_clear()
    with pytest.raises(llm.LLMConfigError):
        llm.get_provider()
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        get_settings().validate_runtime()


def test_key_is_not_exposed(live):
    live(api_error(400, "INVALID_ARGUMENT", "API key not valid: test-placeholder-key"))
    assert "placeholder" not in repr(get_settings()) + str(get_settings().model_dump())
    with pytest.raises(llm.LLMConfigError) as info:
        llm.get_provider().structured("s", "q", SCHEMA)
    assert "placeholder" not in str(info.value)


def test_status_reports_availability(live):
    live(api_error(403, "PERMISSION_DENIED"))
    assert llm.status() == {"mode": "live", "provider": "gemini", "model": "gemini-3.5-flash-lite",
                            "available": False, "detail": "Gemini rejected the API key or its permissions"}


def classification(**kw):
    import json

    body = {"intent": "calculation", "companies": [], "fiscal_year": None, "as_of": None,
            "refusal_reason": None, **kw}
    return reply(json.dumps(body), thoughts=0)


KNOWN = ["ABC Ltd", "Juniper Foods Ltd"]
TODAY = date(2026, 12, 19)


def test_model_classifies_the_question(live):
    live(classification(intent="compliance", companies=["ABC Ltd"]))
    out = understand("Would ABC get through our rulebook?", KNOWN, TODAY)
    assert (out["intent"], out["companies"]) == ("compliance", ["ABC Ltd"])
    assert out["llm_calls"] == [{"step": "query_understanding", "error": None, "input_tokens": 10,
                                 "output_tokens": 3, "thinking_tokens": 0}]


def test_model_cannot_invent_a_company_or_date(live):
    live(classification(companies=["Juniper Foods Ltd"], fiscal_year=2019, as_of="2019-01-01"))
    out = understand("What is the current ratio of ABC Ltd?", KNOWN, TODAY)
    assert out["companies"] == ["ABC Ltd"]
    assert (out["fiscal_year"], out["as_of"]) == (None, TODAY.isoformat())


def test_model_cannot_override_a_deterministic_refusal(live):
    client = live()
    out = understand("Approve the loan for ABC Ltd", KNOWN, TODAY)
    assert out["intent"] == "unsupported" and client.requests == [] and out["llm_calls"] == []


def test_transient_failure_falls_back_and_says_so(live):
    live(api_error(429, "RESOURCE_EXHAUSTED"))
    out = understand("What is the current ratio of ABC Ltd?", KNOWN, TODAY)
    assert out["intent"] == "calculation"  # classified by rules
    summary = llm.summarise(out["llm_calls"])
    assert summary["mode"] == "degraded"
    assert summary["failures"] == [{"step": "query_understanding", "error": "Gemini quota or rate limit reached"}]


def test_rejected_key_is_not_replaced_by_rules(live):
    live(api_error(403, "PERMISSION_DENIED"))
    with pytest.raises(llm.LLMConfigError):
        understand("What is the current ratio of ABC Ltd?", KNOWN, TODAY)


def summary(text):
    import json

    return reply(json.dumps({"summary": text}), thoughts=0)


def test_workflow_calls_the_model_and_keeps_figures_deterministic(ask, live):
    client = live(classification(companies=["ABC Ltd"]), summary("Liquidity ratios were computed."))
    result = ask("What is the current ratio of ABC Ltd?")
    assert len(client.requests) == 2
    assert result["llm"]["mode"] == "live"
    assert result["llm"]["steps"] == ["query_understanding", "summary"]
    assert result["llm"]["input_tokens"] == 20
    assert "## Summary (written by gemini-3.5-flash-lite)" in result["answer"]
    assert result["calculations"][0]["status"] == "ok" and result["verification"]["claims_rejected"] == 0


def test_summary_with_an_invented_number_is_discarded(ask, live):
    live(classification(companies=["ABC Ltd"]), summary("The ratio is 9.99."), summary("The ratio is 9.99."))
    result = ask("What is the current ratio of ABC Ltd?")
    assert "9.99" not in result["answer"]
    assert result["llm"]["mode"] == "degraded" and "DEGRADED" in result["answer"]


def test_api_rejects_the_request_when_the_key_is_refused(client, tokens, live):
    live(api_error(403, "PERMISSION_DENIED"))
    response = client.post("/api/query", json={"question": "What is the current ratio of ABC Ltd?"},
                           headers=tokens["analyst"])
    assert response.status_code == 503
    assert "No rule-based answer was substituted" in response.json()["detail"]


@pytest.mark.parametrize("error,kind", [("ReadTimeout", "timeout"), ("ConnectError", "network")])
def test_the_sdk_transport_errors_are_recognised(error, kind):
    """google-genai raises httpx2 errors; found by an end-to-end run that mocked httpx had missed."""
    httpx2 = pytest.importorskip("httpx2")
    provider = llm.GeminiProvider.__new__(llm.GeminiProvider)

    def fail():
        raise getattr(httpx2, error)("boom")

    with pytest.raises(llm.LLMError) as caught:
        provider._request(fail)
    assert caught.value.kind == kind


def test_a_possessive_does_not_match_other_words():
    from credpilot.rag.embeddings import content_tokens

    assert "s" not in content_tokens("the lender's consent and the executive's salary")


def test_a_payment_demand_is_fatal_not_a_fallback():
    from google.genai import errors

    provider = llm.GeminiProvider.__new__(llm.GeminiProvider)
    provider.model = "m"

    def fail():
        raise errors.ClientError(402, {"error": {"code": 402, "status": "PAYMENT_REQUIRED", "message": "x"}})

    with pytest.raises(llm.LLMConfigError) as caught:
        provider._request(fail)
    assert caught.value.kind == "billing"


@pytest.mark.parametrize("status,message", [("FAILED_PRECONDITION", "User location is not supported for the free tier"),
                                            ("INVALID_ARGUMENT", "please enable billing")])
def test_an_unavailable_free_tier_is_fatal_not_a_fallback(status, message):
    from google.genai import errors

    provider = llm.GeminiProvider.__new__(llm.GeminiProvider)
    provider.model = "m"

    def fail():
        raise errors.ClientError(400, {"error": {"code": 400, "status": status, "message": message}})

    with pytest.raises(llm.LLMConfigError) as caught:
        provider._request(fail)
    assert caught.value.kind == "billing"
