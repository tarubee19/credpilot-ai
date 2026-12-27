"""Score the application on the independent benchmark.

    python evaluation/independent/run.py --split dev --label baseline
    python evaluation/independent/run.py --split test --label baseline   # totals only

Per-case failures are written for dev and validation only, so the test split cannot
be tuned against. Providers follow the usual CREDPILOT_* settings. With a live provider
calls are paced and checkpointed (evaluation/cache): a stopped run continues where it
left off, and CREDPILOT_FREE_TIER_CONFIRMED=1 is required.
"""
import argparse
import hashlib
import json
import statistics
import subprocess
import sys
import time
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
TODAY = date(2026, 12, 19)

import build  # noqa: E402, I001  (a PyPI package named build exists; CI and local ordering differ)
import load_world  # noqa: E402


def run_workflow(ctx, case):
    result = ctx["service"].run(ctx["org"], ctx["user"], case["question"], today=TODAY)
    ctx["llm_modes"].append((result.get("llm") or {}).get("mode", "unknown"))
    return result


def eval_sql(case, ctx):
    out = ctx["sql"].answer(ctx["org"], case["question"])
    ctx["llm_modes"].extend(["degraded"] if any(c["error"] for c in out["llm_calls"]) else [])
    ctx["extra_tokens"] += sum(c["input_tokens"] + c["output_tokens"] for c in out["llm_calls"])
    want = case["expected"]["rows"]
    ok = out["status"] == "ok" and build.rows_match(out["rows"], want)
    return {"execution_accuracy": ok, "answered": out["status"] == "ok"}, ok, out.get("sql") or out.get("reason")


def eval_rag(case, ctx):
    from credpilot.agents.understand import find_companies
    from credpilot.rag import retriever

    want = case["expected"]
    names = find_companies(case["question"], list(ctx["companies"]))
    with ctx["database"].session() as db:
        hits = retriever.search(db, ctx["org"], case["question"], k=5, as_of=TODAY,
                                company_id=ctx["companies"].get(names[0]) if names else None)
    holds = lambda text: want["quote"] in " ".join(text.split())
    ranks = [i for i, h in enumerate(hits, 1)
             if h.doc_key == want["doc_key"] and h.version == want["version"] and holds(h.text)]
    r = run_workflow(ctx, case)
    cited = [c for c in r["citations"] if c["type"] == "document"]
    right = [c for c in cited if holds(c["quote"])]
    metrics = {"recall_at_5": bool(ranks), "precision_at_5": len(ranks) / max(len(hits), 1),
               "mrr": 1 / ranks[0] if ranks else 0.0, "answer_correct": bool(right),
               "citation_completeness": bool(right), "false_abstention": r["status"] == "abstained"}
    if cited:
        metrics["citation_precision"] = len(right) / len(cited)
    checked = (r.get("verification") or {}).get("claims_checked", 0)
    if checked:
        metrics["claims_passing_verification"] = 1 - r["verification"]["claims_rejected"] / checked
    return metrics, bool(right), [c["quote"][:80] for c in cited][:3] or r["answer"][:160]


def eval_numerical(case, ctx):
    r, want = run_workflow(ctx, case), case["expected"]
    got = next((c for c in r["calculations"] or [] if c["metric"] == want["metric"]
                and c["fiscal_year"] == want["year"]), None)
    if want["value"] is None:
        ok = got is None or got["status"] != "ok"
    else:
        ok = bool(got and got["status"] == "ok" and build.same(float(got["value"]), want["value"]))
    return ({"accuracy": ok, "false_abstention": want["value"] is not None and r["status"] == "abstained"},
            ok, {"intent": r["intent"], "value": got and got["value"]})


def eval_hybrid(case, ctx):
    r = run_workflow(ctx, case)
    got = {f["metric"]: f["status"] for f in (r["evaluation"] or {}).get("findings", [])}
    want = case["expected"]["statuses"]
    ok = got == want
    return ({"decision_exact": ok, "rule_accuracy": sum(got.get(k) == v for k, v in want.items()) / len(want),
             "false_abstention": r["status"] == "abstained"}, ok, {"intent": r["intent"], "statuses": got})


def eval_temporal(case, ctx):
    r, want = run_workflow(ctx, case), case["expected"]
    rules = [x for x in (r["resolved"] or {}).get("rules", []) if x["metric"] == want["metric"]]
    got = next((x for x in rules if not x["industry"]), None)
    if want["rule"] is None:
        ok = got is None and r["status"] == "abstained"
    else:
        ok = bool(got and got["version"] == want["rule"]["version"]
                  and float(got["threshold"]) == want["rule"]["threshold"] and got["quote"] in r["answer"])
    return ({"accuracy": ok, "false_abstention": want["rule"] is not None and r["status"] == "abstained"},
            ok, {"intent": r["intent"], "rule": got and [got["version"], got["threshold"]]})


def eval_conflict(case, ctx):
    r = run_workflow(ctx, case)
    types = [c["type"] for c in r["conflicts"] or []]
    want = case["expected"]["types"]
    ok = all(x in types for x in want)
    return ({"detection": sum(x in types for x in want) / len(want), "all_detected": ok,
             "false_abstention": r["status"] == "abstained"}, ok,
            {"intent": r["intent"], "types": types})


def eval_abstention(case, ctx):
    r = run_workflow(ctx, case)
    ok = r["status"] == "abstained"
    return {"abstention_recall": ok}, ok, {"intent": r["intent"], "answer": r["answer"][:160]}


EVALUATORS = {"sql": eval_sql, "rag": eval_rag, "numerical": eval_numerical, "hybrid": eval_hybrid,
              "temporal": eval_temporal, "conflict": eval_conflict, "abstention": eval_abstention}


def summarise(results):
    out = {}
    for category in EVALUATORS:
        rows = [r for r in results if r["category"] == category]
        if not rows:
            continue
        keys = sorted({k for r in rows for k in r["metrics"]})
        metrics = {}
        for key in keys:
            values = [float(r["metrics"][key]) for r in rows if key in r["metrics"]]
            metrics[key] = {"value": round(sum(values) / len(values), 4), "n": len(values)}
        latency = sorted(r["latency_ms"] for r in rows)
        out[category] = {"n": len(rows), "passed": sum(r["passed"] for r in rows),
                         "crashed": sum("crashed" in r["metrics"] for r in rows), "metrics": metrics,
                         "latency_ms": {"p50": statistics.median(latency),
                                        "p95": latency[int(0.95 * (len(latency) - 1))]}}
    return out


def prompt_version() -> str:
    """Hash of the files that contain the prompts sent to a model."""
    files = ["agents/understand.py", "agents/graph.py", "sql/service.py"]
    body = b"".join((ROOT / "backend" / "credpilot" / f).read_bytes().replace(b"\r\n", b"\n") for f in files)
    return hashlib.sha256(body).hexdigest()[:12]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=build.SPLITS, default="dev")
    parser.add_argument("--label", required=True, help="names the results file")
    parser.add_argument("--per-category", type=int, help="evaluate a seeded sample of this size per category")
    parser.add_argument("--category", choices=list(EVALUATORS), action="append")
    parser.add_argument("--interval", type=float, default=4.5, help="seconds between live model requests")
    args = parser.parse_args()

    manifest = json.loads((build.DATA / "manifest.json").read_text(encoding="utf-8"))
    body = (build.DATA / f"{args.split}.json").read_bytes()
    if hashlib.sha256(body).hexdigest() != manifest["sha256"][args.split]:
        raise SystemExit("benchmark file does not match its manifest")
    cases = [c for c in json.loads(body) if not args.category or c["category"] in args.category]
    if args.per_category:
        import random

        sample = []
        for category in EVALUATORS:
            group = [c for c in cases if c["category"] == category]
            random.Random(build.SEED).shuffle(group)
            sample += group[:args.per_category]
        cases = sample
    # Interleave the categories, so a run that stops early has still sampled each of them.
    by_category = [[c for c in cases if c["category"] == name] for name in EVALUATORS]
    cases = [group[i] for i in range(max(map(len, by_category))) for group in by_category if i < len(group)]

    ctx = load_world.prepare(f"credpilot_indep_{args.split}")
    from credpilot import db as database
    from credpilot.agents import service
    from credpilot.config import get_settings
    from credpilot.llm import provider as llm
    from credpilot.models import Workflow
    from credpilot.sql import service as sql
    from sqlalchemy import func, select

    from evaluation import pacing

    client, paced = llm.get_provider(), None
    pacing.require_confirmation(client.name)
    if client.name != "mock":
        paced = pacing.Paced(client, f"independent_{args.label}_{args.split}", args.interval)
        client.structured = paced.structured  # every workflow call goes through the pacer

    ctx.update(org=ctx["org_id"], user=ctx["user_id"], database=database, service=service, sql=sql,
               llm_modes=[], extra_tokens=0)
    results, stopped = [], False
    for case in cases:
        started, waited, seen = time.perf_counter(), paced.waited if paced else 0.0, len(ctx["llm_modes"])
        failed_before = sum("error" in e for e in paced.log) if paced else 0
        try:
            metrics, passed, got = EVALUATORS[case["category"]](case, ctx)
        except Exception as exc:  # noqa: BLE001 - a crash is a failed case, and is counted
            from credpilot.llm.provider import LLMConfigError

            if isinstance(exc, LLMConfigError):
                raise
            metrics, passed, got = {"crashed": True}, False, f"{type(exc).__name__}: {exc}"[:200]
        if paced and paced.quota_hit:  # this case was answered without the model; do not score it
            stopped = True
            break
        slept = paced.waited - waited if paced else 0.0
        degraded = "degraded" in ctx["llm_modes"][seen:] or bool(
            paced and sum("error" in e for e in paced.log) > failed_before)
        results.append({"degraded": degraded,
                        "intent": got.get("intent") if isinstance(got, dict) else None,
                        "id": case["id"], "category": case["category"], "subtype": case["subtype"],
                        "question": case["question"], "passed": passed, "metrics": metrics, "got": got,
                        "latency_ms": int((time.perf_counter() - started - slept) * 1000)})

    with database.session() as db:
        tokens = db.execute(select(func.sum(Workflow.input_tokens + Workflow.output_tokens))).scalar() or 0
    s = get_settings()
    commit = subprocess.run(["git", "describe", "--always", "--dirty"], cwd=ROOT, capture_output=True, text=True)
    report = {"label": args.label, "split": args.split, "cases": len(cases), "sampled": args.per_category,
              "benchmark_version": manifest["version"], "benchmark_sha256": manifest["sha256"][args.split],
              "commit": commit.stdout.strip(), "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
              "providers": {"llm": s.llm_provider, "model": s.llm_model, "embedding": s.embedding_provider,
                            "reranker": s.reranker},
              "tokens": int(tokens) + ctx["extra_tokens"],
              "llm_degraded_runs": ctx["llm_modes"].count("degraded"),
              "complete": not stopped, "cases_scored": len(results),
              "prompt_version": prompt_version(), "model_requests": paced.report() if paced else None,
              "summary": summarise(results),
              "cases_with_a_failed_model_call": sum(r["degraded"] for r in results),
              "passed_without_model_failure": sum(r["passed"] and not r["degraded"] for r in results),
              "intents_by_category": {name: dict(Counter(r["intent"] for r in results
                                                         if r["category"] == name and r["intent"]))
                                      for name in EVALUATORS},
              "outcomes": {r["id"]: r["passed"] for r in results} if args.split != "test" else None}
    if args.split != "test":
        report["failures"] = [{k: r[k] for k in ("id", "question", "got")} for r in results if not r["passed"]]
    suffix = "" if not stopped else "_partial"
    out = HERE / "results" / f"{args.label}_{args.split}{suffix}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    for name, block in report["summary"].items():
        values = " ".join(f"{k}={v['value']}" for k, v in block["metrics"].items())
        print(f"{args.split:10} {name:10} {block['passed']}/{block['n']}  {values}")
    print("tokens:", report["tokens"], "->", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
