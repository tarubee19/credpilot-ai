"""Compare calculated metrics with resolved rules. Pure function; no model involved."""
from decimal import Decimal

from ..finance.calc import SPECS, Result, display

_OPS = {">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b,
        "<": lambda a, b: a < b}
_WORDS = {">=": "at least", "<=": "at most", ">": "above", "<": "below"}


def _applies(rule: dict, industry: str | None) -> bool:
    return rule["industry"] is None or rule["industry"].lower() == (industry or "").lower()


def evaluate(results: list[Result], resolved: dict, industry: str | None) -> dict:
    """Statuses per rule: compliant | non_compliant | indeterminate | requires_review."""
    by_metric = {r.metric: r for r in results}
    findings = []
    for rule in [r for r in resolved["rules"] if _applies(r, industry)]:
        res = by_metric.get(rule["metric"])
        unit = SPECS[rule["metric"]].unit
        limit = Decimal(rule["threshold"])
        requirement = (f"{_WORDS[rule['operator']]} "
                       f"{display(limit, unit) if unit != 'amount' else rule['threshold']}")
        notes: list[str] = []
        if res is None or res.status != "ok":
            status = "indeterminate"
            notes.append(res.reason if res else "metric was not calculated")
        elif _OPS[rule["operator"]](res.value, limit):
            status = "compliant"
        else:
            status = "non_compliant" if rule["severity"] == "hard" else "requires_review"
        for guide in resolved["guidance"]:
            if guide["metric"] != rule["metric"] or not _applies(guide, industry):
                continue
            if Decimal(guide["threshold"]) == limit and guide["operator"] == rule["operator"]:
                continue
            if res is not None and res.status == "ok" and status == "compliant" and not _OPS[
                    guide["operator"]](res.value, Decimal(guide["threshold"])):
                status = "requires_review"
                notes.append(f"meets the policy but not the stricter threshold {guide['threshold']} in "
                             f"{guide['title']} {guide['version']}")
        findings.append({
            "metric": rule["metric"], "label": SPECS[rule["metric"]].label, "status": status,
            "severity": rule["severity"], "requirement": requirement,
            "threshold": rule["threshold"], "operator": rule["operator"],
            "actual": None if res is None or res.value is None else str(res.value),
            "actual_display": "n/a" if res is None else display(res.value, unit),
            "fiscal_year": res.fiscal_year if res else None, "notes": notes,
            "source": {k: rule[k] for k in ("title", "version", "effective_from", "chunk_id", "quote")},
        })
    statuses = [f["status"] for f in findings]
    if not findings:
        overall = "indeterminate"
    elif "non_compliant" in statuses:
        overall = "non_compliant"
    elif any(f["status"] == "indeterminate" and f["severity"] == "hard" for f in findings):
        overall = "indeterminate"
    elif "requires_review" in statuses or "indeterminate" in statuses:
        overall = "requires_review"
    else:
        overall = "compliant"
    return {"overall": overall, "findings": findings, "as_of": resolved["as_of"]}
