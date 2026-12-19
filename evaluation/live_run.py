"""Run the approved benchmarks in order under one request budget, resuming after the daily quota reset.

A rate-limit response, a billing or permission error, repeated failures or the total cap stop the run.
Finished stages are remembered, and completed requests are replayed from evaluation/cache, so
starting this again never sends the same request twice.
"""
import json
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluation import pacing  # noqa: E402

INTERVAL = "6.5"  # under 10 requests a minute
INDEPENDENT = ["evaluation/independent/run.py", "--label", "gemini", "--interval", INTERVAL, "--split"]
STAGES = {"dev": [*INDEPENDENT, "dev"], "test": [*INDEPENDENT, "test"],
          "convfinqa": ["evaluation/public/convfinqa.py", "--limit", "25", "--pause", INTERVAL],
          "spider": ["evaluation/public/spider.py", "--limit", "50", "--pause", INTERVAL]}
STATE = pacing.CACHE / "stages.json"


def seconds_to_reset() -> float:
    now = datetime.now(ZoneInfo("America/Los_Angeles"))
    reset = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), now.tzinfo)
    return (reset - now).total_seconds() + 300


def say(text: str) -> None:
    ledger = pacing.read_ledger()
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {text} (requests so far: {ledger['sent']}, "
          f"by quota day: {ledger['days']})", flush=True)


def main():
    finished = json.loads(STATE.read_text()) if STATE.exists() else []
    for name, command in STAGES.items():
        while name not in finished:
            pacing.write_ledger({**pacing.read_ledger(), "stop": None})
            say(f"start {name}")
            code = subprocess.run([sys.executable, *command], cwd=ROOT).returncode
            stop = pacing.read_ledger()["stop"]
            if stop == "daily":
                wait = seconds_to_reset()
                say(f"{name} paused at the daily limit; sleeping {wait / 3600:.1f} h until the quota resets")
                time.sleep(wait)
            elif stop or code:
                say(f"STOPPED in {name}: {stop or f'exit code {code}'}")
                raise SystemExit(1)
            else:
                finished.append(name)
                STATE.write_text(json.dumps(finished))
                say(f"finished {name}")
    say("all stages finished")


if __name__ == "__main__":
    main()
