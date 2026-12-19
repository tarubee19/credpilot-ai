"""Benchmark pacing: confirmation gate, checkpoint reuse and stopping at a rate limit."""
from types import SimpleNamespace

import pytest
from credpilot.llm import provider as llm

from evaluation import pacing


def _client(replies):
    def structured(system, prompt, schema):
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply, llm.Usage(10, 2)

    return SimpleNamespace(name="gemini", model="m", structured=structured)


def test_live_runs_need_confirmation(monkeypatch):
    monkeypatch.delenv(pacing.CONFIRM, raising=False)
    pacing.require_confirmation("mock")
    with pytest.raises(SystemExit, match="Refusing"):
        pacing.require_confirmation("gemini")
    monkeypatch.setenv(pacing.CONFIRM, "1")
    monkeypatch.setattr(pacing, "get_settings", lambda: SimpleNamespace(llm_max_attempts=3))
    with pytest.raises(SystemExit, match="MAX_ATTEMPTS"):
        pacing.require_confirmation("gemini")
    monkeypatch.setattr(pacing, "get_settings", lambda: SimpleNamespace(llm_max_attempts=1))
    pacing.require_confirmation("gemini")


def test_completed_calls_are_not_repeated(tmp_path):
    first = pacing.Paced(_client([{"a": 1}]), "run", 0, tmp_path)
    assert first.structured("s", "p", {})[0] == {"a": 1}
    resumed = pacing.Paced(_client([{"a": 2}]), "run", 0, tmp_path)
    assert resumed.structured("s", "p", {})[0] == {"a": 1}
    assert resumed.structured("s", "another prompt", {})[0] == {"a": 2}
    report = resumed.report()
    assert (report["requests_sent"], report["answers_reused_from_checkpoint"]) == (1, 1)


def test_a_rate_limit_stops_further_requests(tmp_path):
    paced = pacing.Paced(_client([llm.LLMError("limit", "quota"), {"a": 1}]), "run", 0, tmp_path)
    for _ in range(2):
        with pytest.raises(llm.LLMError):
            paced.structured("s", "p", {})
    report = paced.report()
    assert paced.quota_hit and report["requests_sent"] == 1 and report["rate_limit_responses"] == 1


def test_requests_are_spaced(tmp_path):
    waits = []
    paced = pacing.Paced(_client([{}, {}]), "run", 30, tmp_path, sleep=waits.append)
    paced.structured("s", "one", {})
    paced.structured("s", "two", {})
    assert waits[0] == 0.0 and 29 < waits[1] <= 30


def test_the_request_cap_holds_across_runners_and_counts_failures(tmp_path, monkeypatch):
    monkeypatch.setenv("CREDPILOT_REQUEST_CAP", "2")
    first = pacing.Paced(_client([llm.LLMError("x", "server")]), "a", 0, tmp_path)
    with pytest.raises(llm.LLMError):
        first.structured("s", "p", {})
    second = pacing.Paced(_client([{"ok": 1}, {"ok": 2}]), "b", 0, tmp_path)
    second.structured("s", "one", {})
    with pytest.raises(llm.LLMError, match="cap"):
        second.structured("s", "two", {})
    assert second.quota_hit and second.structured("s", "one", {})[0] == {"ok": 1}  # reuse is free


def test_the_daily_limit_stops_before_sending_and_frees_up_the_next_day(tmp_path, monkeypatch):
    monkeypatch.setenv("CREDPILOT_DAILY_CAP", "1")
    monkeypatch.setattr(pacing, "quota_day", lambda: "2026-01-01")
    paced = pacing.Paced(_client([{"ok": 1}]), "run", 0, tmp_path)
    paced.structured("s", "one", {})
    with pytest.raises(llm.LLMError, match="daily"):
        paced.structured("s", "two", {})
    assert pacing.read_ledger(tmp_path)["stop"] == "daily" and pacing.read_ledger(tmp_path)["sent"] == 1
    monkeypatch.setattr(pacing, "quota_day", lambda: "2026-01-02")
    pacing.Paced(_client([{"ok": 2}]), "run", 0, tmp_path).structured("s", "two", {})
    assert pacing.read_ledger(tmp_path)["days"] == {"2026-01-01": 1, "2026-01-02": 1}


def test_repeated_failures_stop_the_run_and_bad_answers_are_not_asked_again(tmp_path):
    replies = [llm.LLMError("bad", "invalid_response") for _ in range(pacing.MAX_FAILURES)]
    paced = pacing.Paced(_client(replies), "run", 0, tmp_path)
    for number in range(pacing.MAX_FAILURES):
        with pytest.raises(llm.LLMError):
            paced.structured("s", str(number), {})
    assert paced.quota_hit and pacing.read_ledger(tmp_path)["stop"] == "failures"
    resumed = pacing.Paced(_client([]), "run", 0, tmp_path)
    with pytest.raises(llm.LLMError, match="already failed"):
        resumed.structured("s", "0", {})
    assert resumed.report()["requests_sent"] == 0
