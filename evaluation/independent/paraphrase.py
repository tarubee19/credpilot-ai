"""Paraphrase benchmark for Text-to-SQL (version 1.1): same fictional world, new wording.

The v1.0 held-out split showed that the rule-based parser fails on unfamiliar vocabulary. This file builds
two new question sets from the same independently computed ground truth (`truth.py`):

* `para_dev`  - wording used to find and repair parser weaknesses; per-case results are written.
* `para_test` - different wording, frozen before any repair. Only totals are written, never per-case
  results, so it cannot be tuned against. Its questions, expected answers and wording live only in the
  git-ignored `evaluation/private/`; the manifest publishes just its size and SHA-256.

Both include unsupported requests (forecasts, writes, off-topic, subjective), where the correct outcome is
that no figure is returned.

    python evaluation/independent/paraphrase.py build            # write the two data files and hashes
    python evaluation/independent/paraphrase.py run --split dev
    python evaluation/independent/paraphrase.py run --split test

Runs use the rule-based generator only (no model request is ever sent from here).
"""
import argparse
import hashlib
import json
import math
import random
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "backend"))

import build  # noqa: E402, I001  (a PyPI package named build exists; CI and local ordering differ)
import truth  # noqa: E402

SEED = 5521
DATA = HERE / "data"
SPLITS = ("dev", "test")
DEMO, YEARS = build.DEMO, build.YEARS

# Wording per split. The `dev` wording is public. The held-out (`test`) wording, questions and expected answers
# are PRIVATE (evaluation/private/, git-ignored): published, they would be a key anyone could tune against.
# Held-out wording was written first and not revised after any score was seen.
LABEL = {
    "dev": {"revenue": ["turnover", "total sales"], "net_income": ["bottom line", "profit for the year"],
            "total_debt": ["debt", "total borrowings"], "total_equity": ["equity", "shareholders equity"],
            "operating_cash_flow": ["cash flow from operations"], "gross_profit": ["gross profit"],
            "current_assets": ["current assets"], "current_liabilities": ["current liabilities"],
            "inventory": ["inventory", "stock held"], "interest_expense": ["interest expense", "finance cost"],
            "operating_income": ["operating income", "operating profit"], "total_assets": ["total assets"],
            "capital_expenditure": ["capital expenditure", "capital spending"],
            "accounts_receivable": ["accounts receivable", "receivables"]},
}
RATIO = {"current_ratio": "current ratio", "debt_to_equity": "debt-to-equity ratio"}
DIR = {  # wording for the direction of a comparison, superlative or change
    "dev": {"highest": ["greatest", "peak"], "lowest": ["lowest", "least"], "below": ["under", "less than"],
            "above": ["above", "greater than"], "fell": ["shrank", "fell"], "rose": ["went up", "rose"],
            "avg": ["average", "mean"], "sum": ["total", "combined"]},
}
TEMPLATES = {
    "dev": {
        "lookup": ["What did {c} report as {m} for fiscal {y}?", "{c} - {m}, {y}?", "Tell me {c}'s {m} in {y}."],
        "superlative": ["In {y}, who had the {d} {m}?", "Identify the company with the {d} {m} for {y}."],
        "topn": ["Name the three companies with the highest {m} in {y}.", "Top 3 by {m}, {y}?"],
        "ratio_filter": ["Show companies with {m} {d} {t} in {y}.", "Which borrowers had {m} {d} {t} for {y}?"],
        "aggregate": ["Give the {d} {m} for all companies in {y}.", "What is the {d} {m} of the portfolio in {y}?"],
        "group": ["{m} by sector for {y}.", "Industry breakdown of {m} in {y}?"],
        "change": ["Which companies saw {m} {d} from {p} to {y}?", "Who reported {m} {d} in {y} versus {p}?"],
        "loan_balance": ["What does {c} currently owe us on its loans?", "Total loan balance outstanding for {c}?"],
        "rating": ["What rating does {c} carry?", "Latest credit grade for {c}?"],
        "watchlist": ["Which borrowers are on the watchlist?"],
    },
}
UNSUPPORTED = {
    "dev": ["Forecast {c}'s revenue for 2030.", "Delete the loan records for {c}.", "What is the CEO's salary at {c}?",
            "Which company is the best?", "Set {c}'s revenue to 5 for {y}.", "What will the interest rate be next year?"],
}
PRIVATE = ROOT / "evaluation" / "private"


def _load_private_wording() -> bool:
    """Add the held-out wording from evaluation/private/para_test_wording.py when this machine has it."""
    path = PRIVATE / "para_test_wording.py"
    if not path.exists():
        return False
    import importlib.util

    spec = importlib.util.spec_from_file_location("para_test_wording", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    LABEL["test"], DIR["test"] = module.LABEL, module.DIR
    TEMPLATES["test"], UNSUPPORTED["test"] = module.TEMPLATES, module.UNSUPPORTED
    return True


def data_path(split: str) -> Path:
    return (PRIVATE if split == "test" else DATA) / f"para_{split}.json"


COUNTS = {"lookup": 30, "superlative": 14, "topn": 8, "ratio_filter": 12, "aggregate": 10, "group": 6,
          "change": 8, "loan_balance": 6, "rating": 6, "watchlist": 2, "unsupported": 12}
VIEW = {"lookup": "financials", "superlative": "financials", "topn": "financials", "ratio_filter": "financials",
        "aggregate": "financials", "group": "financials", "change": "financials", "loan_balance": "loans",
        "rating": "credit_assessments", "watchlist": "loans"}


def _pick(rng, options):
    return options[rng.randrange(len(options))]


def instances(rng, subtype):
    """Instances of one family with the answer computed by `truth`, as in build.py."""
    st = truth.statement
    if subtype == "lookup":
        pool = [(c, m, y) for c in DEMO for m in build.LABEL for y in YEARS if st(c, y) and st(c, y)[m] is not None]
        rng.shuffle(pool)
        return [({"c": c["name"], "m": m, "y": y}, [[c["name"], st(c, y)[m]]]) for c, m, y in pool]
    if subtype == "superlative":
        pool = [(m, y, d) for m in ("revenue", "net_income", "total_debt", "operating_cash_flow", "total_assets")
                for y in YEARS for d in ("highest", "lowest")]
        rng.shuffle(pool)
        out = []
        for m, y, d in pool:
            have = [(st(c, y)[m], c["name"]) for c in DEMO if st(c, y)]
            value, name = max(have) if d == "highest" else min(have)
            out.append(({"m": m, "y": y, "d": d}, [[name, value]]))
        return out
    if subtype == "topn":
        pool = [(m, y) for m in ("revenue", "total_debt", "net_income") for y in YEARS]
        rng.shuffle(pool)
        out = []
        for m, y in pool:
            have = sorted(((st(c, y)[m], c["name"]) for c in DEMO if st(c, y)), reverse=True)
            out.append(({"m": m, "y": y}, [[n, v] for v, n in have[:3]]))
        return out
    if subtype == "ratio_filter":
        pool = [(m, t, y, d) for m, ts in (("current_ratio", (1.2, 1.4, 1.6)), ("debt_to_equity", (1.0, 2.0, 2.5)))
                for t in ts for y in YEARS for d in ("below", "above")]
        rng.shuffle(pool)
        out = []
        for m, cut, y, d in pool:
            rows = [[c["name"]] for c in DEMO if (v := truth.metric(c, m, y)) is not None
                    and (v < cut if d == "below" else v > cut)]
            out.append(({"m": m, "t": cut, "y": y, "d": d}, rows))
        return out
    if subtype == "aggregate":
        pool = [(m, y, f) for m in ("revenue", "net_income", "total_debt", "inventory") for y in YEARS[:5]
                for f in ("avg", "sum") if not (m == "inventory" and y == 2025)]
        rng.shuffle(pool)
        out = []
        for m, y, f in pool:
            values = [st(c, y)[m] for c in DEMO if st(c, y)]
            out.append(({"m": m, "y": y, "d": f}, [[sum(values) / len(values) if f == "avg" else sum(values)]]))
        return out
    if subtype == "group":
        pool = [(m, y) for m in ("revenue", "total_debt", "net_income") for y in YEARS]
        rng.shuffle(pool)
        out = []
        for m, y in pool:
            rows = []
            for ind in sorted({c["industry"] for c in DEMO}):
                values = [st(c, y)[m] for c in DEMO if c["industry"] == ind and st(c, y)]
                if values:
                    rows.append([ind, sum(values)])
            out.append(({"m": m, "y": y}, rows))
        return out
    if subtype == "change":
        pool = [(m, y, d) for m in ("revenue", "net_income", "total_debt") for y in YEARS[1:] for d in ("fell", "rose")]
        rng.shuffle(pool)
        out = []
        for m, y, d in pool:
            rows = [[c["name"]] for c in DEMO if st(c, y) and st(c, y - 1)
                    and (st(c, y)[m] < st(c, y - 1)[m] if d == "fell" else st(c, y)[m] > st(c, y - 1)[m])]
            out.append(({"m": m, "y": y, "p": y - 1, "d": d}, rows))
        return out
    if subtype == "loan_balance":
        pool = list(DEMO)
        rng.shuffle(pool)
        return [({"c": c["name"]}, [[sum(x["outstanding"] for x in c["loans"])]]) for c in pool]
    if subtype == "rating":
        pool = list(DEMO)
        rng.shuffle(pool)
        return [({"c": c["name"]}, [[c["assessments"][0]["rating"]]]) for c in pool]
    if subtype == "watchlist":
        return [({}, [[c["name"]] for c in DEMO if c["loans"][0]["status"] == "watchlist"])] * 2
    raise ValueError(subtype)


def make_cases(split: str) -> list[dict]:
    rng = random.Random(f"{SEED}-{split}")
    cases = []
    for subtype, count in COUNTS.items():
        if subtype == "unsupported":
            for i in range(count):
                c = DEMO[rng.randrange(len(DEMO))]["name"]
                question = UNSUPPORTED[split][i % len(UNSUPPORTED[split])].format(c=c, y=_pick(rng, YEARS))
                cases.append({"id": f"para-{split}-unsupported-{i:03d}", "split": split, "subtype": "unsupported",
                              "question": question, "expected": {"answerable": False}})
            continue
        for i, (fields, rows) in enumerate(instances(rng, subtype)[:count]):
            words = dict(fields)
            if "m" in fields:
                words["m"] = (RATIO[fields["m"]] if fields["m"] in RATIO
                              else _pick(rng, LABEL[split][fields["m"]]))
            if "d" in fields:
                words["d"] = _pick(rng, DIR[split][fields["d"]])
            question = TEMPLATES[split][subtype][i % len(TEMPLATES[split][subtype])].format(**words)
            cases.append({"id": f"para-{split}-{subtype}-{i:03d}", "split": split, "subtype": subtype,
                          "question": question,
                          "expected": {"answerable": True, "rows": rows, "view": VIEW[subtype]}})
    return cases


def serialise(split: str) -> str:
    return json.dumps(make_cases(split), indent=1, default=str) + "\n"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return round(centre - half, 4), round(centre + half, 4)


def do_build() -> None:
    manifest = {"version": "1.1", "seed": SEED, "world_seed": build.world.SEED, "sha256": {}, "cases": {}}
    old = json.loads((DATA / "para_manifest.json").read_text(encoding="utf-8")) if (DATA / "para_manifest.json").exists() else None
    for split in SPLITS:
        if split == "test" and not _load_private_wording():
            if old is None:
                raise SystemExit("the held-out wording is not on this machine (evaluation/private/); cannot build it")
            manifest["sha256"]["test"], manifest["cases"]["test"] = old["sha256"]["test"], old["cases"]["test"]
            continue
        body = serialise(split)
        data_path(split).parent.mkdir(exist_ok=True)
        data_path(split).write_text(body, encoding="utf-8", newline="\n")
        manifest["sha256"][split] = hashlib.sha256(body.encode()).hexdigest()
        manifest["cases"][split] = len(json.loads(body))
    (DATA / "para_manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(manifest["cases"]), manifest["sha256"])


def tables_in(sql: str) -> set[str]:
    return set(re.findall(r"analytics\.(\w+)", sql or ""))


def do_run(split: str, label: str) -> None:
    import load_world

    ctx = load_world.prepare("credpilot_para")  # before the application modules read their settings
    from credpilot.llm import provider as llm

    if llm.get_provider().name != "mock":
        raise SystemExit("the paraphrase benchmark runs on the rule-based generator only")
    manifest = json.loads((DATA / "para_manifest.json").read_text(encoding="utf-8"))
    if split == "test" and not data_path("test").exists():
        raise SystemExit("the held-out split is private and not on this machine (evaluation/private/para_test.json)")
    body = data_path(split).read_bytes()
    if hashlib.sha256(body).hexdigest() != manifest["sha256"][split]:
        raise SystemExit("benchmark file does not match its manifest")
    cases = json.loads(body)
    from credpilot.sql import service

    rows_out = []
    for case in cases:
        out = service.answer(ctx["org_id"], case["question"])
        want = case["expected"]
        valid = out["status"] in ("ok", "unanswerable")
        if want["answerable"]:
            ok = out["status"] == "ok" and build.rows_match(out["rows"], want["rows"])
            linked = out["status"] == "ok" and tables_in(out.get("sql")) == {want["view"]} | (
                {"companies"} if want["view"] == "loans" and "companies" in tables_in(out.get("sql")) else set())
            kind = ("pass" if ok else "refused" if out["status"] == "unanswerable"
                    else "error" if out["status"] == "error" else "wrong_result")
        else:
            ok = out["status"] != "ok" or not out["rows"]
            linked = ok
            kind = "pass" if ok else "answered_unsupported"
        rows_out.append({"id": case["id"], "subtype": case["subtype"], "ok": ok, "valid": valid, "linked": linked,
                         "kind": kind, "question": case["question"], "sql": out.get("sql")})
    answerable = [r for r in rows_out if r["subtype"] != "unsupported"]
    unsupported = [r for r in rows_out if r["subtype"] == "unsupported"]
    by_type = {}
    for r in rows_out:
        by_type.setdefault(r["subtype"], [0, 0])
        by_type[r["subtype"]][0] += r["ok"]
        by_type[r["subtype"]][1] += 1
    n, k = len(rows_out), sum(r["ok"] for r in rows_out)
    report = {
        "label": label, "split": split, "benchmark_version": manifest["version"],
        "benchmark_sha256": manifest["sha256"][split],
        "commit": subprocess.run(["git", "describe", "--always", "--dirty"], cwd=ROOT, capture_output=True,
                                 text=True).stdout.strip(),
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "provider": "mock (rule-based)",
        "cases": n, "passed": k, "accuracy": round(k / n, 4), "accuracy_ci95": wilson(k, n),
        "answerable": {"n": len(answerable), "passed": sum(r["ok"] for r in answerable),
                       "ci95": wilson(sum(r["ok"] for r in answerable), len(answerable))},
        "unsupported_correctly_declined": {"n": len(unsupported), "passed": sum(r["ok"] for r in unsupported)},
        "sql_validity": round(sum(r["valid"] for r in rows_out) / n, 4),
        "table_linking_accuracy_answerable": round(sum(r["linked"] for r in answerable) / len(answerable), 4),
        "by_subtype": {k_: {"passed": v[0], "n": v[1]} for k_, v in sorted(by_type.items())},
        "failure_kinds": {kind: sum(r["kind"] == kind for r in rows_out) for kind in
                          ("refused", "wrong_result", "error", "answered_unsupported")},
    }
    if split == "dev":
        report["failures"] = [{k_: r[k_] for k_ in ("id", "subtype", "kind", "question", "sql")}
                              for r in rows_out if not r["ok"]]
    out_path = HERE / "results" / f"para_{label}_{split}.json"
    out_path.write_text(json.dumps(report, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    print(f"{split}: {k}/{n} = {report['accuracy']} CI95 {report['accuracy_ci95']}; "
          f"answerable {report['answerable']['passed']}/{len(answerable)}; "
          f"unsupported declined {report['unsupported_correctly_declined']['passed']}/{len(unsupported)}; "
          f"validity {report['sql_validity']}; table linking {report['table_linking_accuracy_answerable']}")
    print("by subtype:", {k_: f"{v[0]}/{v[1]}" for k_, v in sorted(by_type.items())})
    print("failure kinds:", report["failure_kinds"], "->", out_path.relative_to(ROOT))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    run = sub.add_parser("run")
    run.add_argument("--split", choices=SPLITS, required=True)
    run.add_argument("--label", default="rules")
    args = parser.parse_args()
    do_build() if args.cmd == "build" else do_run(args.split, args.label)


if __name__ == "__main__":
    main()
