"""Policy-evaluation metrics beyond a single accuracy figure, for the independent benchmark (rule mode).

Per split, aggregated only (no per-case output): finding-level confusion matrix, per-class precision,
recall and F1, macro F1, decision-exact accuracy, conflict precision / recall / false positives, and
temporal version selection. Temporal and conflict figures are never combined into one percentage.

    python evaluation/independent/policy_metrics.py
"""
import json
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "backend"))

CLASSES = ["compliant", "non_compliant", "requires_review", "indeterminate", "missing"]
TODAY = date(2026, 12, 19)


def prf(confusion: dict, label: str) -> dict:
    tp = confusion[label][label]
    fp = sum(confusion[a][label] for a in CLASSES if a != label)
    fn = sum(confusion[label][b] for b in CLASSES if b != label)
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f1 = 2 * p * r / (p + r) if p and r else (0.0 if (p is not None and r is not None) else None)
    return {"support": tp + fn, "precision": None if p is None else round(p, 4),
            "recall": None if r is None else round(r, 4), "f1": None if f1 is None else round(f1, 4)}


def main():
    import load_world

    ctx = load_world.prepare("credpilot_policy_metrics")
    from credpilot.agents import service
    from credpilot.llm import provider as llm

    if llm.get_provider().name != "mock":
        raise SystemExit("policy metrics run in rule mode only")
    out = {"generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "provider": "mock (rule-based)",
           "commit": subprocess.run(["git", "describe", "--always", "--dirty"], cwd=ROOT, capture_output=True,
                                    text=True).stdout.strip(), "splits": {}}
    for split in ("dev", "validation", "test"):
        cases = json.loads((HERE / "data" / f"{split}.json").read_text(encoding="utf-8"))
        confusion = {a: dict.fromkeys(CLASSES, 0) for a in CLASSES}  # confusion[expected][predicted]
        hybrid_n = hybrid_exact = 0
        tp = fp = fn = conflict_n = conflict_all = 0
        temporal_n = temporal_ok = temporal_none_n = temporal_none_ok = 0
        for case in cases:
            kind = case["category"]
            if kind not in ("hybrid", "conflict", "temporal"):
                continue
            r = service.run(ctx["org_id"], ctx["user_id"], case["question"], today=TODAY)
            want = case["expected"]
            if kind == "hybrid":
                got = {f["metric"]: f["status"] for f in (r["evaluation"] or {}).get("findings", [])}
                hybrid_n += 1
                hybrid_exact += got == want["statuses"]
                for metric, status in want["statuses"].items():
                    confusion[status][got.get(metric, "missing") if got.get(metric, "missing") in CLASSES
                                      else "missing"] += 1
            elif kind == "conflict":
                found = {c["type"] for c in r["conflicts"] or []}
                expected = set(want["types"])
                tp += len(found & expected)
                fp += len(found - expected)
                fn += len(expected - found)
                conflict_n += 1
                conflict_all += expected <= found
            else:
                rules = [x for x in (r["resolved"] or {}).get("rules", []) if x["metric"] == want["metric"]]
                got_rule = next((x for x in rules if not x["industry"]), None)
                if want["rule"] is None:
                    temporal_none_n += 1
                    temporal_none_ok += got_rule is None and r["status"] == "abstained"
                else:
                    temporal_n += 1
                    temporal_ok += bool(got_rule and got_rule["version"] == want["rule"]["version"]
                                        and float(got_rule["threshold"]) == want["rule"]["threshold"])
        classes = {c: prf(confusion, c) for c in CLASSES}
        scored = [v["f1"] for k, v in classes.items() if k != "missing" and v["support"] and v["f1"] is not None]
        findings = sum(confusion[a][a] for a in CLASSES)
        total = sum(sum(row.values()) for row in confusion.values())
        out["splits"][split] = {
            "hybrid_cases": hybrid_n, "hybrid_decision_exact": hybrid_exact,
            "findings": total, "findings_correct": findings,
            "finding_accuracy": round(findings / total, 4) if total else None,
            "confusion_expected_by_predicted": confusion, "per_class": classes,
            "macro_f1_over_classes_with_support": round(sum(scored) / len(scored), 4) if scored else None,
            "conflict": {"cases": conflict_n, "cases_all_expected_found": conflict_all,
                         "type_true_positive": tp, "type_false_positive": fp, "type_false_negative": fn,
                         "precision": round(tp / (tp + fp), 4) if tp + fp else None,
                         "recall": round(tp / (tp + fn), 4) if tp + fn else None},
            "temporal": {"rule_cases": temporal_n, "right_version_and_threshold": temporal_ok,
                         "no_rule_cases": temporal_none_n, "correctly_abstained": temporal_none_ok}}
        print(split, json.dumps({k: v for k, v in out["splits"][split].items() if k != "per_class"})[:900])
    path = HERE / "results" / "policy_metrics_rules.json"
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("->", path.relative_to(ROOT))


if __name__ == "__main__":
    main()
