"""Exactly one small live request through the application's provider, before any benchmark.

    CREDPILOT_LLM_PROVIDER=gemini CREDPILOT_LLM_MAX_ATTEMPTS=1 CREDPILOT_FREE_TIER_CONFIRMED=1 \\
        python evaluation/canary.py
"""
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from credpilot.llm import provider as llm  # noqa: E402

from evaluation import pacing  # noqa: E402

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["total"],
          "properties": {"total": {"type": "integer"}}}


def main():
    client = llm.get_provider()
    if client.name == "mock":
        raise SystemExit("set CREDPILOT_LLM_PROVIDER to a live provider")
    pacing.require_confirmation(client.name)
    seen = {}
    send = client.client.models.generate_content

    def observe(**kwargs):
        response = send(**kwargs)
        seen["model_version"] = response.model_version
        return response

    client.client.models.generate_content = observe
    paced = pacing.Paced(client, "canary", 6.5)
    report = {"generated_at": datetime.now(UTC).isoformat(timespec="seconds")}
    try:
        answer, _ = paced.structured("Answer in the required JSON.",
                                     "A synthetic company has loans of 2 and 3. What is the total?", SCHEMA)
        report.update(ok=True, answer=answer)
    except llm.LLMError as exc:
        report.update(ok=False, error=exc.kind, message=str(exc))
    report.update(seen, **paced.report())
    out = ROOT / "evaluation" / "results" / "gemini_canary.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
