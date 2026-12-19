"""Shared plumbing for public-benchmark adapters. Each benchmark keeps its own metric:
results are never combined into one score."""
import json
import random
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

from credpilot.llm import provider as llm

from evaluation import pacing

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
RESULTS = Path(__file__).parent / "results"
SEED = 4387


def sample(items: list, limit: int) -> list:
    """A seeded random sample; 0 means all."""
    return items if not limit else random.Random(SEED).sample(items, min(limit, len(items)))


def live_provider():
    client = llm.get_provider()
    if client.name == "mock":
        raise SystemExit("this benchmark needs a language model: set CREDPILOT_LLM_PROVIDER (it spends quota)")
    pacing.require_confirmation(client.name)
    return client


class Meter:
    """Counts calls and tokens, paces requests, and stops cleanly when quota runs out."""

    def __init__(self, client, pause: float, checkpoint: str | None = None):
        if checkpoint:  # paced, resumable: completed calls are never repeated
            paced = pacing.Paced(client, checkpoint, pause)
            client = SimpleNamespace(name=client.name, model=client.model, structured=paced.structured)
            pause = 0.0
        self.client, self.pause = client, pause
        self.calls, self.errors, self.usage = 0, 0, llm.Usage()

    def ask(self, system: str, prompt: str, schema: dict) -> dict | None:
        time.sleep(self.pause)
        self.calls += 1
        try:
            out, usage = self.client.structured(system, prompt, schema)
        except llm.LLMConfigError:
            raise
        except llm.LLMError as exc:
            if exc.kind == "quota":
                raise
            self.errors += 1
            return None
        self.usage += usage
        return out

    def report(self) -> dict:
        return {"provider": self.client.name, "model": self.client.model, "calls": self.calls,
                "failed_calls": self.errors, **self.usage.as_dict()}


def write(name: str, body: dict) -> Path:
    commit = subprocess.run(["git", "describe", "--always", "--dirty"], cwd=ROOT, capture_output=True, text=True)
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{name}.json"
    path.write_text(json.dumps({"generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
                                "commit": commit.stdout.strip(), "seed": SEED, **body}, indent=1) + "\n",
                    encoding="utf-8", newline="\n")
    return path
