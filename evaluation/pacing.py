"""Paced, resumable model calls for benchmarks, with a record of every request.

A successful response is stored under a hash of (model, system, prompt, schema), so re-running after a
quota stop repeats no completed call, and a changed prompt is never answered from the old record.
"""
import hashlib
import json
import os
import time
from pathlib import Path

from credpilot.llm import provider as llm

CACHE = Path(__file__).parent / "cache"  # git-ignored
CONFIRM = "CREDPILOT_FREE_TIER_CONFIRMED"


def require_confirmation(provider_name: str) -> None:
    if provider_name != "mock" and os.getenv(CONFIRM) != "1":
        raise SystemExit(
            f"Refusing to run a benchmark on {provider_name}: set {CONFIRM}=1 only after checking that the "
            "account cannot be charged (no billing account linked to the Google project).")


class Paced:
    """Wraps a provider's structured call. Counts live requests separately from reused answers."""

    def __init__(self, client, name: str, interval: float = 4.5, directory: Path = CACHE, sleep=time.sleep):
        self.call, self.model, self.provider = client.structured, client.model, client.name
        self.interval, self.sleep, self.last = interval, sleep, 0.0
        self.path = directory / f"{name}.jsonl"
        self.done: dict[str, dict] = {}
        self.log: list[dict] = []  # requests made or reused in this process
        self.quota_hit = False
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                entry = json.loads(line)
                if "response" in entry:
                    self.done[entry["key"]] = entry

    def _key(self, system: str, prompt: str, schema: dict) -> str:
        body = json.dumps([self.provider, self.model, system, prompt, schema], sort_keys=True)
        return hashlib.sha256(body.encode()).hexdigest()

    def structured(self, system: str, prompt: str, schema: dict):
        key = self._key(system, prompt, schema)
        if key in self.done:
            entry = self.done[key]
            self.log.append({**entry, "reused": True})
            return entry["response"], llm.Usage(**entry["usage"])
        if self.quota_hit:  # do not keep knocking after the provider said no
            raise llm.LLMError("stopped after a rate-limit response", "quota")
        self.sleep(max(0.0, self.last + self.interval - time.monotonic()))
        self.last = started = time.monotonic()
        try:
            response, usage = self.call(system, prompt, schema)
        except llm.LLMError as exc:
            self.quota_hit = exc.kind == "quota"
            self._record({"key": key, "error": exc.kind, "latency_ms": int((time.monotonic() - started) * 1000)})
            raise
        entry = {"key": key, "response": response, "usage": usage.as_dict(),
                 "latency_ms": int((time.monotonic() - started) * 1000)}
        self.done[key] = entry
        self._record(entry)
        return response, usage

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
