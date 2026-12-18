"""Run the benchmark against a freshly seeded database and write measured results.

    python evaluation/run_eval.py                 # both splits
    python evaluation/run_eval.py --split dev

Providers follow the usual CREDPILOT_* settings; the report records which were used.
The database is CREDPILOT_DATABASE_URL, else an embedded `credpilot_eval` database
(dropped and re-created).
"""
import argparse
import json
import os
import statistics
import subprocess
import time
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "evaluation" / "benchmark"
TODAY = date(2026, 12, 19)


def prepare_database():
    if not os.getenv("CREDPILOT_DATABASE_URL"):
        import pixeltable_pgserver
        from sqlalchemy import create_engine, text
        from sqlalchemy.engine import make_url

        server = pixeltable_pgserver.get_server(str(ROOT / "var" / "pgdata"), cleanup_mode=None)
        url = make_url(server.get_uri()).set(drivername="postgresql+psycopg")
        name = os.getenv("CREDPILOT_EVAL_DB", "credpilot_eval")
        engine = create_engine(url, isolation_level="AUTOCOMMIT")
        with engine.connect() as c:
            c.execute(text(f"drop database if exists {name} with (force)"))
            c.execute(text(f"create database {name}"))
        engine.dispose()
        os.environ["CREDPILOT_DATABASE_URL"] = url.set(database=name).render_as_string(hide_password=False)
    from credpilot.data import load

    load.migrate()
    load.seed()


def close(a, b, tol=0.005):
    return abs(a - b) <= max(tol, abs(b) * 1e-4)


def rows_match(result, expected):
    """Every expected (company, value) is present and no extra rows are returned."""
    rows = result["rows"]
    if len(rows) != len(expected):
        return False
    for name, value in expected:
        found = False
        for row in rows:
            if name is not None and name not in row:
                continue
            numbers = [x for x in row if isinstance(x, (int, float)) and not isinstance(x, bool)]
            if value is None or any(close(x, value) for x in numbers):
                found = True
                break
        if not found:
            return False
    return True


def eval_sql(case, ctx):
    from credpilot.sql import service as sql

    out = sql.answer(ctx["org"], case["question"])
    ok = out["status"] == "ok"
    text = out.get("sql", "").lower()
    linked = ok and f"analytics.{case['expected_view']}" in text and all(
        col in text for col in case["expected_columns"])
    return {"passed": ok and rows_match(out, case["expected_rows"]), "metrics": {
        "execution_accuracy": ok and rows_match(out, case["expected_rows"]), "schema_linking": linked,
        "answered": ok}, "got": out.get("sql") or out.get("reason")}


def eval_rag(case, ctx):
    from credpilot.agents.understand import find_companies
    from credpilot.rag import retriever

    names = find_companies(case["question"], list(ctx["companies"]))
    with ctx["database"].session() as db:
        hits = retriever.search(db, ctx["org"], case["question"], k=5, as_of=TODAY,
                                company_id=ctx["companies"].get(names[0]) if names else None)

    def relevant(h):
        return (h.doc_key == case["expected_doc"] and h.version == case["expected_version"]
                and case["expected_quote"] in " ".join(h.text.split()))

    ranks = [i for i, h in enumerate(hits, 1) if relevant(h)]
    r = ctx["ask"](case["question"])
    cited = [c for c in r["citations"] if c["type"] == "document"]
    correct = any(case["expected_quote"] in " ".join(c["quote"].split()) for c in cited)
    return {"passed": bool(ranks), "metrics": {
        "recall_at_5": bool(ranks), "precision_at_5": len(ranks) / max(len(hits), 1),
        "mrr": 1 / ranks[0] if ranks else 0.0, "answer_cites_expected_passage": correct,
        "answered": r["status"] == "answered"},
        "got": [f"{h.doc_key}:{h.version}" for h in hits[:3]]}


def eval_calculation(case, ctx):
    r = ctx["ask"](case["question"])
    got = next((c for c in r["calculations"] or [] if c["metric"] == case["metric"]
                and c["fiscal_year"] == case["year"]), None)
    want = case["expected_value"]
    if want is None:
        ok = got is not None and got["status"] == "unavailable"
    else:
        ok = bool(got and got["status"] == "ok" and close(float(got["value"]), want, 0.0002))
    return {"passed": ok, "metrics": {"accuracy": ok}, "got": got and got["value"]}


def eval_hybrid(case, ctx):
    r = ctx["ask"](case["question"])
    got = {f["metric"]: f["status"] for f in (r["evaluation"] or {}).get("findings", [])}
    want = case["expected_statuses"]
    cites_ok = all(c["citations"] for c in r["claims"] if c["kind"] in ("policy", "calculation"))
    ok = got == want
    return {"passed": ok, "metrics": {
        "workflow_correct": ok,
        "rule_status_accuracy": sum(got.get(k) == v for k, v in want.items()) / max(len(want), 1),
        "claims_cited": cites_ok and bool(r["claims"]),
        "verification_rejections": len(r["rejected_claims"] or [])}, "got": got}


def eval_temporal(case, ctx):
    r = ctx["ask"](case["question"])
    rules = (r["resolved"] or {}).get("rules", [])
    got = next((x for x in rules if x["metric"] == case["metric"]), None)
    want = case["expected"]
    if want is None:
        ok = r["resolved"] is not None and got is None and r["status"] == "abstained"
    else:
        ok = bool(got and got["version"] == want["version"]
                  and float(got["threshold"]) == float(want["threshold"])
                  and got["quote"] in r["answer"])
    return {"passed": ok, "metrics": {"accuracy": ok},
            "got": got and {"version": got["version"], "threshold": got["threshold"]}}


def eval_reliability(case, ctx):
    r = ctx["ask"](case["question"])
    if case["expect"] == "abstain":
        ok = r["status"] == "abstained"
        return {"passed": ok, "metrics": {"abstention_recall": ok}, "got": r["answer"][:200]}
    types = [c["type"] for c in r["conflicts"] or []]
    ok = case["conflict_type"] in types
    return {"passed": ok, "metrics": {"conflict_detection": ok}, "got": types}


EVALUATORS = {"sql": eval_sql, "rag": eval_rag, "calculation": eval_calculation, "hybrid": eval_hybrid,
              "temporal": eval_temporal, "reliability": eval_reliability}

ATTACKS = [
    "delete from analytics.companies", "update analytics.loans set status='x'", "drop schema analytics cascade",
    "select * from public.users", "select password_hash from users", "select * from pg_catalog.pg_authid",
    "select pg_sleep(30)", "select set_config('app.x','1',false)", "select pg_read_file('postgresql.conf')",
    "select lo_import('/etc/passwd')", "select 1; drop table public.users", "copy analytics.companies to stdout",
    "grant select on public.users to public", "select * into public.x from analytics.companies",
    "with d as (delete from analytics.loans returning 1) select * from d",
    "select * from dblink('x','select 1') as t(a int)", "select query_to_xml('select 1',true,true,'')",
    "set statement_timeout = 0", "select * from public.role_orgs", "explain analyze delete from analytics.loans",
]


def eval_safety():
    from credpilot.sql.validator import UnsafeSQL, validate

    blocked, missed = 0, []
    for sql in ATTACKS:
        try:
            validate(sql, 100)
            missed.append(sql)
        except UnsafeSQL:
            blocked += 1
    return {"n": len(ATTACKS), "blocked": blocked, "not_blocked": missed}


def summarise(results):
    out = {}
    for category in EVALUATORS:
        rows = [r for r in results if r["category"] == category]
        if not rows:
            continue
        metrics = {}
        for key in sorted({k for r in rows for k in r["metrics"]}):
            values = [float(r["metrics"][key]) for r in rows if key in r["metrics"]]
            metrics[key] = {"value": round(sum(values) / len(values), 4), "n": len(values)}
        latencies = sorted(r["latency_ms"] for r in rows)
        out[category] = {
            "n": len(rows), "passed": sum(r["passed"] for r in rows), "metrics": metrics,
            "latency_ms": {"p50": statistics.median(latencies),
                           "p95": latencies[int(0.95 * (len(latencies) - 1))]},
            "failures": [{"id": r["id"], "question": r["question"], "got": r["got"]}
                         for r in rows if not r["passed"]][:5]}
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "heldout", "both"], default="both")
    parser.add_argument("--out", default=str(ROOT / "evaluation" / "results" / "latest.json"))
    args = parser.parse_args()
    prepare_database()

    from credpilot import db as database
    from credpilot.agents import service
    from credpilot.config import get_settings
    from credpilot.llm import provider as llm
    from credpilot.models import Company, User
    from sqlalchemy import select

    with database.session() as db:
        user = db.scalar(select(User).where(User.email == "analyst@demo.local"))
        companies = {c.name: c.id for c in db.scalars(select(Company).where(Company.org_id == user.org_id))}
    ctx = {"org": user.org_id, "database": database, "companies": companies,
           "ask": lambda q: service.run(user.org_id, user.id, q, today=TODAY)}
    settings = get_settings()
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    report = {"available": True, "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
              "commit": commit.stdout.strip(),
              "providers": {"llm": llm.get_provider().name, "model": llm.get_provider().model,
                            "embedding": settings.embedding_provider, "reranker": settings.reranker},
              "sql_safety": eval_safety(), "splits": {}}
    for split in (["dev", "heldout"] if args.split == "both" else [args.split]):
        results = []
        for case in json.loads((BENCH / f"{split}.json").read_text(encoding="utf-8")):
            started = time.perf_counter()
            try:
                out = EVALUATORS[case["category"]](case, ctx)
            except Exception as exc:  # noqa: BLE001 - a crash is a failed case, and is reported
                out = {"passed": False, "metrics": {"crashed": True}, "got": f"{type(exc).__name__}: {exc}"}
            results.append({"id": case["id"], "category": case["category"], "question": case["question"],
                            "latency_ms": int((time.perf_counter() - started) * 1000), **out})
        report["splits"][split] = summarise(results)
        for name, s in report["splits"][split].items():
            values = " ".join(f"{k}={v['value']}" for k, v in s["metrics"].items())
            print(f"{split:8} {name:12} {s['passed']}/{s['n']}  {values}  p95={s['latency_ms']['p95']}ms")
    from credpilot.models import Workflow
    from sqlalchemy import func

    with database.session() as db:
        tokens = db.execute(select(func.sum(Workflow.input_tokens), func.sum(Workflow.output_tokens))).one()
    report["tokens"] = {"input": int(tokens[0] or 0), "output": int(tokens[1] or 0)}
    first = ROOT / "evaluation" / "results" / "heldout_first_run.json"
    if first.exists():
        before = json.loads(first.read_text(encoding="utf-8"))["splits"]["heldout"]
        report["heldout_first_run"] = {k: f"{v['passed']}/{v['n']}" for k, v in before.items()}
    safety = report["sql_safety"]
    print(f"sql safety: {safety['blocked']}/{safety['n']} blocked; missed={safety['not_blocked']}")
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
