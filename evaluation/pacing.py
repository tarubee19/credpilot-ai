"""Paced, resumable model calls for benchmarks, with a record of every request.

A successful response is stored under a hash of (model, system, prompt, schema), so re-running after a
quota stop repeats no completed call, and a changed prompt is never answered from the old record.
"""
import hashlib
import json
import os
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from credpilot.config import get_settings
from credpilot.llm import provider as llm

CACHE = Path(__file__).parent / "cache"  # git-ignored
CONFIRM = "CREDPILOT_FREE_TIER_CONFIRMED"
CAP = 775  # outbound generation requests approved for this evaluation, across all runners and resumes
DAY_CAP = 500  # requests in one quota day; Google resets the daily quota at midnight Pacific time
MAX_FAILURES = 5  # consecutive failed requests before giving up, so an outage cannot drain the budget
REPEATABLE = ("invalid_response", "bad_request")  # asking again would spend a request on the same answer


def quota_day() -> str:
    return datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()


def read_ledger(directory: Path = CACHE) -> dict:
    path = directory / "requests.json"
    body = json.loads(path.read_text()) if path.exists() else {}
    return {"sent": 0, "days": {}, "last_sent": 0.0, "stop": None, **body}


def write_ledger(body: dict, directory: Path = CACHE) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / "requests.json.tmp"
    temporary.write_text(json.dumps(body))
    temporary.replace(directory / "requests.json")  # never leave a half-written count


def require_confirmation(provider_name: str) -> None:
    if provider_name != "mock" and os.getenv(CONFIRM) != "1":
        raise SystemExit(
            f"Refusing to run a benchmark on {provider_name}: set {CONFIRM}=1 only after checking that the "
            "account cannot be charged (AI Studio > Projects shows the Free tier).")
    if provider_name != "mock" and get_settings().llm_max_attempts != 1:
        raise SystemExit("set CREDPILOT_LLM_MAX_ATTEMPTS=1: hidden SDK retries would escape the request cap")


class Paced:
    """Wraps a provider's structured call. Counts live requests separately from reused answers."""

    def __init__(self, client, name: str, interval: float = 4.5, directory: Path = CACHE, sleep=time.sleep):
        self.call, self.model, self.provider = client.structured, client.model, client.name
        self.interval, self.sleep, self.waited = interval, sleep, 0.0
        self.directory, self.failures = directory, 0
        self.path = directory / f"{name}.jsonl"
        self.done: dict[str, dict] = {}
        self.log: list[dict] = []  # requests made or reused in this process
        self.quota_hit = False
        self.cap = int(os.getenv("CREDPILOT_REQUEST_CAP", CAP))
        self.day_cap = int(os.getenv("CREDPILOT_DAILY_CAP", DAY_CAP))
        self.failed: dict[str, dict] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                entry = json.loads(line)
                if "response" in entry:
                    self.done[entry["key"]] = entry
                elif entry["error"] in REPEATABLE:
                    self.failed[entry["key"]] = entry

    def _key(self, system: str, prompt: str, schema: dict) -> str:
        body = json.dumps([self.provider, self.model, system, prompt, schema], sort_keys=True)
        return hashlib.sha256(body.encode()).hexdigest()

    def structured(self, system: str, prompt: str, schema: dict):
        key = self._key(system, prompt, schema)
        if key in self.done:
            entry = self.done[key]
            self.log.append({**entry, "reused": True})
            return entry["response"], llm.Usage(**entry["usage"])
        if key in self.failed:
            self.log.append({**self.failed[key], "reused": True})
            raise llm.LLMError("this request already failed", self.failed[key]["error"])
        if self.quota_hit:  # do not keep knocking after the provider said no
            raise llm.LLMError("stopped: no further requests in this run", "quota")
        ledger = read_ledger(self.directory)  # shared by every runner that uses this directory
        day = quota_day()
        if ledger["sent"] >= self.cap:
            self._stop("cap", f"the cap of {self.cap} requests is used up")
        if ledger["days"].get(day, 0) >= self.day_cap:
            self._stop("daily", f"the daily limit of {self.day_cap} requests is used up")
        wait = max(0.0, ledger["last_sent"] + self.interval - time.time())
        self.waited += wait
        self.sleep(wait)
        ledger["sent"] += 1  # counted before sending, success or not
        ledger["days"][day] = ledger["days"].get(day, 0) + 1
        ledger["last_sent"] = time.time()
        write_ledger(ledger, self.directory)
        started = time.monotonic()
        try:
            response, usage = self.call(system, prompt, schema)
        except llm.LLMError as exc:
            self._record({"key": key, "error": exc.kind, "latency_ms": int((time.monotonic() - started) * 1000)})
            self.failures += 1
            if exc.kind == "quota":
                self._halt("rate_limit")
            elif isinstance(exc, llm.LLMConfigError):
                self._halt(exc.kind)
            elif self.failures >= MAX_FAILURES:
                self._halt("failures")
            raise
        self.failures = 0
        entry = {"key": key, "response": response, "usage": usage.as_dict(),
                 "latency_ms": int((time.monotonic() - started) * 1000)}
        self.done[key] = entry
        self._record(entry)
        return response, usage

    def _halt(self, reason: str) -> None:
        self.quota_hit = True
        write_ledger({**read_ledger(self.directory), "stop": reason}, self.directory)

    def _stop(self, reason: str, message: str):
        self._halt(reason)
        raise llm.LLMError(message, "quota")

    def _record(self, entry: dict) -> None:
        self.log.append(entry)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")

    def report(self) -> dict:
        ok = [e for e in self.log if "response" in e]
        latency = sorted(e["latency_ms"] for e in ok)
        return {"provider": self.provider, "model": self.model,
                "requests_sent": sum(not e.get("reused") for e in self.log),
                "answers_reused_from_checkpoint": sum(bool(e.get("reused")) for e in self.log),
                "successful": len(ok), "failed": len(self.log) - len(ok),
                "rate_limit_responses": sum(e.get("error") == "quota" for e in self.log),
                "input_tokens": sum(e["usage"]["input_tokens"] for e in ok),
                "output_tokens": sum(e["usage"]["output_tokens"] for e in ok),
                "latency_ms_p50": latency[len(latency) // 2] if latency else None,
                "latency_ms_p95": latency[int(0.95 * (len(latency) - 1))] if latency else None,
                "cost": "not reported by the API"}
