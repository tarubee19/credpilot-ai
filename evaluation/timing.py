"""Wall-clock time of complete CredPilot analyses (rule mode, local machine), per task, repeated.

This measures the AUTOMATED side only. A manual baseline needs a person doing the same tasks with a clock;
`evaluation/results/manual_baseline_template.csv` (see MANUAL_BASELINE_PROTOCOL.md) is the sheet to fill in. Until it is filled, no percentage of
time saved can be computed, and none is reported.

    python evaluation/timing.py --repeats 5
"""
import argparse
import csv
import json
import statistics
import subprocess
import sys
import time
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation" / "independent"))
sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "evaluation" / "results"


def pct(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(q * len(s)))]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--per-category", type=int, default=10)
    args = parser.parse_args()
    import load_world

    ctx = load_world.prepare("credpilot_timing")  # before the application reads its settings
    from credpilot.agents import service

    cases = json.loads((ROOT / "evaluation" / "independent" / "data" / "dev.json").read_text(encoding="utf-8"))
    chosen = []
    for category in ("hybrid", "numerical", "temporal", "conflict", "rag", "sql"):
        chosen += [c for c in cases if c["category"] == category][:args.per_category]
    service.run(ctx["org_id"], ctx["user_id"], chosen[0]["question"], today=date(2026, 12, 19))  # warm-up, discarded
    import threading

    import psutil

    peak = {"rss_mb": 0.0, "stop": False}
    proc = psutil.Process()

    def sample():
        while not peak["stop"]:
            peak["rss_mb"] = max(peak["rss_mb"], proc.memory_info().rss / 2**20)
            time.sleep(0.05)

    threading.Thread(target=sample, daemon=True).start()
    rows = []
    for case in chosen:
        for repeat in range(args.repeats):
            start = time.perf_counter()
            r = service.run(ctx["org_id"], ctx["user_id"], case["question"], today=date(2026, 12, 19))
            rows.append({"task_id": case["id"], "category": case["category"], "repeat": repeat,
                         "seconds": round(time.perf_counter() - start, 4), "status": r["status"]})
    peak["stop"] = True
    OUT.mkdir(exist_ok=True)
    with (OUT / "workflow_timing_raw.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = {}
    for category in sorted({r["category"] for r in rows}):
        v = [r["seconds"] for r in rows if r["category"] == category]
        summary[category] = {"runs": len(v), "mean_s": round(statistics.mean(v), 3),
                             "median_s": round(statistics.median(v), 3), "p90_s": round(pct(v, 0.9), 3)}
    allv = [r["seconds"] for r in rows]
    result = {"what": "automated wall-clock time per analysis, rule mode, one local machine, single user",
              "tasks": len(chosen), "repeats": args.repeats, "runs": len(rows),
              "mean_s": round(statistics.mean(allv), 3), "median_s": round(statistics.median(allv), 3),
              "p90_s": round(pct(allv, 0.9), 3), "p95_s": round(pct(allv, 0.95), 3),
              "max_s": round(max(allv), 3), "non_answered_runs": sum(r["status"] not in ("answered", "abstained") for r in rows),
              "peak_process_rss_mb": round(peak["rss_mb"], 1), "by_category": summary,
              "human_review_time": "not measured", "manual_baseline": "NOT MEASURED - template provided",
              "commit": subprocess.run(["git", "describe", "--always", "--dirty"], cwd=ROOT, capture_output=True,
                                       text=True).stdout.strip(),
              "generated_at": datetime.now(UTC).isoformat(timespec="seconds")}
    (OUT / "workflow_timing.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in result.items() if k != "by_category"}, indent=1))
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
