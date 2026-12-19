"""Ground truth arithmetic and policy selection, written without the application's
calculation, policy or temporal modules."""
from datetime import date

import world


def statement(company: dict, year: int) -> dict | None:
    return next((s for s in company["statements"] if s["fiscal_year"] == year and s["is_current"]), None)


def metric(company: dict, name: str, year: int) -> float | None:
    s, p = statement(company, year), statement(company, year - 1)
    if s is None:
        return None
    try:
        match name:
            case "current_ratio":
                return s["current_assets"] / s["current_liabilities"]
            case "quick_ratio":
                return (s["current_assets"] - s["inventory"]) / s["current_liabilities"]
            case "debt_to_equity":
                return s["total_debt"] / s["total_equity"] if s["total_equity"] > 0 else None
            case "interest_coverage":
                return s["operating_income"] / s["interest_expense"]
            case "gross_margin":
                return 100 * s["gross_profit"] / s["revenue"]
            case "operating_margin":
                return 100 * s["operating_income"] / s["revenue"]
            case "net_profit_margin":
                return 100 * s["net_income"] / s["revenue"]
            case "operating_cash_flow":
                return s["operating_cash_flow"]
            case "free_cash_flow":
                return s["operating_cash_flow"] - s["capital_expenditure"]
            case "working_capital":
                return s["current_assets"] - s["current_liabilities"]
            case "revenue_growth":
                return None if p is None else 100 * (s["revenue"] - p["revenue"]) / abs(p["revenue"])
            case "profit_growth":
                return None if p is None else 100 * (s["net_income"] - p["net_income"]) / abs(p["net_income"])
    except (TypeError, ZeroDivisionError):
        return None
    raise KeyError(name)


def rules_on(day: date, industry: str | None = None) -> tuple[dict, dict]:
    """({metric: (threshold, operator, severity, version)}, {metric: (threshold, operator)})."""
    live = [p for p in world.POLICIES if p["status"] == "approved" and p["from"] <= day
            and (p["to"] is None or day <= p["to"])]
    rules, guidance = {}, {}
    bases = [p for p in live if p["type"] == "lending_policy"]
    if bases:
        base = max(bases, key=lambda p: p["from"])
        later = sorted((p for p in live if p["type"] == "policy_amendment" and p["from"] >= base["from"]),
                       key=lambda p: p["from"])
        for p in [base, *later]:
            # A rule written for one industry replaces the general rule for that industry only.
            for wanted in (None, industry) if industry else (None,):
                for m, op, threshold, severity, only, _ in p["rules"]:
                    if only == wanted:
                        rules[m] = (threshold, op, severity, p["version"])
    for p in (p for p in live if p["type"] == "risk_guideline"):
        for m, op, threshold, *_ in p["rules"]:
            guidance[m] = (threshold, op)
    return rules, guidance


def passes(value: float, op: str, threshold: float) -> bool:
    value = round(value, 4)
    return {">=": value >= threshold, "<=": value <= threshold, ">": value > threshold}[op]


def statuses(company: dict, year: int) -> dict:
    rules, guidance = rules_on(date(year, 12, 31), company["industry"])
    out = {}
    for m, (threshold, op, severity, _) in rules.items():
        value = metric(company, m, year)
        if value is None:
            out[m] = "indeterminate"
        elif not passes(value, op, threshold):
            out[m] = "non_compliant" if severity == "hard" else "requires_review"
        else:
            guide = guidance.get(m)
            out[m] = "requires_review" if guide and not passes(value, guide[1], guide[0]) else "compliant"
    return out
