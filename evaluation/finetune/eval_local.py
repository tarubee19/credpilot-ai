"""Score a local model (base or fine-tuned) on the CredPilot Text-to-SQL benchmarks.

    python evaluation/finetune/eval_local.py --label qwen_base  --set v1_test
    python evaluation/finetune/eval_local.py --label qwen_tuned --set para_test

The model runs in a separate process (serve_local.py, localhost). Everything else is the application's own
pipeline: the same prompt, SQLGlot validator, read-only role, executor and up to two correction retries that
the Gemini benchmark used. Held-out sets (v1_test, para_test) are scored once per model and only totals are
written, never per-case rows.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "evaluation" / "independent"))
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

import build  # noqa: E402, I001  (a PyPI package named build exists)
import load_world  # noqa: E402
import paraphrase  # noqa: E402

SETS = {"v1_dev": ("v1", "dev"), "v1_validation": ("v1", "validation"), "v1_test": ("v1", "test"),
        "para_dev": ("para", "dev"), "para_test": ("para", "test")}
HELD_OUT = {"v1_test", "para_test"}


class LocalProvider:
    name = "local"
    model = "local"

    def __init__(self, port: int):
        self.url = f"http://127.0.0.1:{port}/generate"
        self.seconds = 0.0
        self.calls = 0

    def structured(self, system, prompt, schema):
        from credpilot.llm import provider as llm

        req = urllib.request.Request(self.url, json.dumps({"system": system, "question": prompt}).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as resp:
            body = json.loads(resp.read())
        self.seconds += body["seconds"]
        self.calls += 1
        usage = llm.Usage(body["input_tokens"], body["output_tokens"])
        return parse(body["text"]), usage


def parse(text: str) -> dict:
    """Same lenient reading for every model: JSON object, else a fenced or bare SELECT, else unanswerable."""
    text = text.strip()
    try:
        out = json.loads(text)
        if isinstance(out, dict) and "sql" in out:
            return {"sql": str(out["sql"] or ""), "answerable": bool(out.get("answerable", True))}
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            out = json.loads(m.group(0))
            if isinstance(out, dict) and "sql" in out:
                return {"sql": str(out["sql"] or ""), "answerable": bool(out.get("answerable", True))}
        except json.JSONDecodeError:
            pass
    m = re.search(r"```(?:sql)?\s*(select.*?)```", text, re.S | re.I) or re.search(r"(select\b.*)", text, re.S | re.I)
    if m:
        return {"sql": m.group(1).strip().rstrip(";"), "answerable": True}
    return {"sql": "", "answerable": False}


def load_cases(kind: str, split: str) -> tuple[list[dict], str]:
    if kind == "v1":
        manifest = json.loads((build.DATA / "manifest.json").read_text(encoding="utf-8"))
        body = (build.DATA / f"{split}.json").read_bytes()
        if hashlib.sha256(body).hexdigest() != manifest["sha256"][split]:
            raise SystemExit("benchmark file does not match its manifest")
        cases = [{"id": c["id"], "subtype": c["subtype"], "question": c["question"],
                  "expected": {"answerable": True, "rows": c["expected"]["rows"], "view": c["expected"]["view"]}}
                 for c in json.loads(body) if c["category"] == "sql"]
        return cases, manifest["sha256"][split]
    manifest = json.loads((paraphrase.DATA / "para_manifest.json").read_text(encoding="utf-8"))
    path = paraphrase.data_path(split)
    if not path.exists():
        raise SystemExit("the held-out paraphrase split is private and not on this machine")
    body = path.read_bytes()
    if hashlib.sha256(body).hexdigest() != manifest["sha256"][split]:
        raise SystemExit("benchmark file does not match its manifest")
    return json.loads(body), manifest["sha256"][split]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True)
    parser.add_argument("--set", choices=list(SETS), required=True)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    kind, split = SETS[args.set]
    cases, digest = load_cases(kind, split)
    ctx = load_world.prepare("credpilot_ft_eval")
    from credpilot.llm import provider as llm
    from credpilot.sql import service

    local = LocalProvider(args.port)
    llm.get_provider = lambda: local
    rows_out, started = [], time.time()
    for n, case in enumerate(cases, 1):
        out = service.answer(ctx["org_id"], case["question"])
        want = case["expected"]
        valid = out["status"] in ("ok", "unanswerable")
        if want["answerable"]:
            ok = out["status"] == "ok" and build.rows_match(out["rows"], want["rows"])
            linked = out["status"] == "ok" and paraphrase.tables_in(out.get("sql")) == {want["view"]} | (
                {"companies"} if want["view"] == "loans" and "companies" in paraphrase.tables_in(out.get("sql"))
                else set())
            kind_ = ("pass" if ok else "refused" if out["status"] == "unanswerable"
                     else "error" if out["status"] == "error" else "wrong_result")
        else:
            ok = out["status"] != "ok" or not out["rows"]
            linked = ok
            kind_ = "pass" if ok else "answered_unsupported"
        rows_out.append({"id": case["id"], "subtype": case["subtype"], "ok": ok, "valid": valid, "linked": linked,
                         "kind": kind_, "question": case["question"], "sql": out.get("sql"),
                         "attempts": len(out["attempts"]) + 1})
        if n % 10 == 0:
            print(f"{n}/{len(cases)} passed so far {sum(r['ok'] for r in rows_out)}", flush=True)
    answerable = [r for r in rows_out if r["subtype"] != "unsupported"]
    k, total = sum(r["ok"] for r in rows_out), len(rows_out)
    ka = sum(r["ok"] for r in answerable)
    by_type: dict[str, list[int]] = {}
    for r in rows_out:
        by_type.setdefault(r["subtype"], [0, 0])
        by_type[r["subtype"]][0] += r["ok"]
        by_type[r["subtype"]][1] += 1
    report = {
        "label": args.label, "set": args.set, "benchmark_sha256": digest,
        "commit": subprocess.run(["git", "describe", "--always", "--dirty"], cwd=ROOT, capture_output=True,
                                 text=True).stdout.strip(),
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "cases": total, "passed": k, "accuracy": round(k / total, 4), "accuracy_ci95": paraphrase.wilson(k, total),
        "answerable": {"n": len(answerable), "passed": ka, "ci95": paraphrase.wilson(ka, len(answerable))},
        "unsupported_correctly_declined": {"n": total - len(answerable), "passed": k - ka},
        "sql_validity": round(sum(r["valid"] for r in rows_out) / total, 4),
        "table_linking_accuracy_answerable": round(sum(r["linked"] for r in answerable) / len(answerable), 4),
        "by_subtype": {k_: {"passed": v[0], "n": v[1]} for k_, v in sorted(by_type.items())},
        "failure_kinds": {x: sum(r["kind"] == x for r in rows_out)
                          for x in ("refused", "wrong_result", "error", "answered_unsupported")},
        "first_attempt_correct": sum(r["ok"] and r["attempts"] == 1 for r in rows_out),
        "model_calls": local.calls, "model_seconds": round(local.seconds, 1),
        "wall_seconds": round(time.time() - started, 1),
    }
    if args.set not in HELD_OUT:
        report["failures"] = [{k_: r[k_] for k_ in ("id", "subtype", "kind", "question", "sql")}
                              for r in rows_out if not r["ok"]]
    out_path = HERE / "results" / f"{args.label}_{args.set}.json"
    out_path.parent.mkdir(exist_ok=True)
    out_path.write_text(json.dumps(report, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    print(f"{args.label} {args.set}: {k}/{total} = {report['accuracy']} CI95 {report['accuracy_ci95']}; "
          f"answerable {ka}/{len(answerable)}; validity {report['sql_validity']}")
    print("failure kinds:", report["failure_kinds"], "->", out_path.relative_to(ROOT))


if __name__ == "__main__":
    main()
