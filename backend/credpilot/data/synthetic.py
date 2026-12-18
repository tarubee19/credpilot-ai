"""Seeded generator for fictional companies, statements, loans and documents.

Nothing here describes a real organisation. The same seed always yields the same
data. `POLICY_SPEC` is the ground truth for the generated policy documents and is
what the benchmark scores against.
"""
import random
from datetime import date

SEED = 4387
YEARS = [2021, 2022, 2023, 2024, 2025]

# name, industry, scenario, base revenue (USD millions), organisation
COMPANIES = [
    ("ABC Ltd", "Manufacturing", "growth_cash_decline", 420, "demo"),
    ("Birchwood Foods", "Consumer Staples", "healthy", 610, "demo"),
    ("Cobalt Logistics", "Transportation", "high_leverage", 355, "demo"),
    ("Delta Retail Group", "Retail", "liquidity_decline", 890, "demo"),
    ("Evergreen Software", "Technology", "improving_profit", 140, "demo"),
    ("Fjord Marine", "Transportation", "negative_working_capital", 275, "demo"),
    ("Granite Builders", "Construction", "missing_periods", 505, "demo"),
    ("Harbor Health", "Healthcare", "healthy", 730, "demo"),
    ("Ironclad Metals", "Manufacturing", "restated", 660, "demo"),
    ("Juniper Textiles", "Manufacturing", "conflicting_figures", 215, "demo"),
    ("Keystone Energy", "Energy", "high_leverage", 980, "demo"),
    ("Lumen Devices", "Technology", "healthy", 310, "demo"),
    ("Meridian Agro", "Agriculture", "loss_making", 190, "demo"),
    ("Northwind Hospitality", "Hospitality", "liquidity_decline", 265, "demo"),
    ("Orchid Pharma", "Healthcare", "improving_profit", 450, "other"),
    ("Pinnacle Freight", "Transportation", "healthy", 330, "other"),
]

# metric, operator, threshold, severity
_V1 = [("current_ratio", ">=", 1.10, "hard"), ("debt_to_equity", "<=", 3.50, "hard"),
       ("interest_coverage", ">=", 2.00, "hard"), ("net_profit_margin", ">=", 3.0, "advisory"),
       ("quick_ratio", ">=", 0.70, "advisory")]
_V2 = [("current_ratio", ">=", 1.20, "hard"), ("debt_to_equity", "<=", 3.00, "hard"),
       ("interest_coverage", ">=", 2.50, "hard"), ("net_profit_margin", ">=", 5.0, "advisory"),
       ("quick_ratio", ">=", 0.80, "advisory"), ("operating_cash_flow", ">", 0.0, "hard"),
       ("revenue_growth", ">=", -10.0, "advisory")]


def _spec(key, type_, title, version, start, end, published, approved, status, supersedes, rules):
    return {"key": key, "type": type_, "title": title, "version": version, "from": start, "to": end,
            "published": published, "approved": approved, "status": status,
            "supersedes": supersedes, "rules": rules}


_LP = ("commercial-lending-policy", "lending_policy", "Commercial Lending Policy")
_AM = ("lending-policy-amendment", "policy_amendment")

POLICY_SPEC = [
    _spec(*_LP, "1.0", date(2021, 1, 1), date(2023, 12, 31), date(2020, 11, 15), date(2020, 12, 10),
          "approved", None, _V1),
    _spec(*_LP, "2.0", date(2024, 1, 1), None, date(2023, 10, 2), date(2023, 11, 20),
          "approved", "1.0", _V2),
    _spec(*_AM, "Amendment A1 to the Commercial Lending Policy", "A1", date(2025, 7, 1), None,
          date(2025, 5, 5), date(2025, 6, 12), "approved", None, [("debt_to_equity", "<=", 2.50, "hard")]),
    _spec(*_AM, "Amendment A2 to the Commercial Lending Policy", "A2", date(2027, 4, 1), None,
          date(2026, 9, 1), date(2026, 10, 15), "approved", None,
          [("interest_coverage", ">=", 3.00, "hard")]),
    _spec(*_LP, "3.0-draft", date(2026, 1, 1), None, date(2026, 11, 30), None, "draft", "2.0",
          [("current_ratio", ">=", 1.00, "hard"), ("debt_to_equity", "<=", 4.50, "hard")]),
    # Deliberately disagrees with the lending policy on the current ratio.
    _spec("credit-risk-guidelines", "risk_guideline", "Credit Risk Guidelines", "1.0", date(2024, 3, 1),
          None, date(2024, 1, 20), date(2024, 2, 14), "approved", None,
          [("current_ratio", ">=", 1.25, "advisory")]),
]

PHRASES = {
    "current_ratio": "The current ratio", "quick_ratio": "The quick ratio",
    "debt_to_equity": "The debt-to-equity ratio", "interest_coverage": "Interest coverage",
    "net_profit_margin": "Net profit margin", "operating_cash_flow": "Operating cash flow",
    "revenue_growth": "Annual revenue growth",
}


def rule_sentence(metric: str, op: str, threshold: float, severity: str) -> str:
    modal = "must" if severity == "hard" else "should"
    subject = PHRASES[metric]
    if metric == "operating_cash_flow":
        return f"{subject} {modal} be positive."
    value = f"{threshold:.1f}%" if metric in ("net_profit_margin", "revenue_growth") else f"{threshold:.2f}"
    bound = f"be at least {value}" if op.startswith(">") else f"not exceed {value}"
    return f"{subject} {modal} {bound}."


def statements_for(name: str, scenario: str, base: float) -> list[dict]:
    rng = random.Random(f"{SEED}:{name}")
    rows = []
    revenue = float(base)
    equity = base * 0.45
    for i, year in enumerate(YEARS):
        growth = rng.uniform(0.02, 0.09)
        gm, om_cost, debt_mult, ca_mult, ocf_mult = 0.36, 0.23, 0.9, 1.65, 1.15
        if scenario == "growth_cash_decline":
            growth = 0.22 + rng.uniform(-0.02, 0.02)
            ocf_mult = [1.3, 0.95, 0.6, 0.2, -0.35][i]
        elif scenario == "high_leverage":
            debt_mult, om_cost = [1.9, 2.3, 2.7, 2.9, 3.2][i], 0.27
        elif scenario == "liquidity_decline":
            ca_mult = [1.7, 1.45, 1.25, 1.08, 0.92][i]
        elif scenario == "improving_profit":
            om_cost = [0.34, 0.31, 0.27, 0.23, 0.19][i]
        elif scenario == "negative_working_capital":
            ca_mult = 0.82 + rng.uniform(-0.03, 0.03)
        elif scenario == "loss_making":
            gm, om_cost, growth, ocf_mult = 0.24, 0.27, -0.12, -1.0
        if i:
            revenue *= 1 + growth
        cogs = revenue * (1 - gm - rng.uniform(-0.015, 0.015))
        gross = revenue - cogs
        opex = revenue * (om_cost + rng.uniform(-0.008, 0.008))
        op_income = gross - opex
        debt = equity * debt_mult
        interest = debt * 0.068
        net = (op_income - interest) * (0.76 if op_income > interest else 1.0)
        equity = max(equity + net * 0.45, base * 0.08)
        current_liab = revenue * 0.21
        current_assets = current_liab * ca_mult
        inventory = current_assets * rng.uniform(0.27, 0.35)
        receivable = current_assets * rng.uniform(0.33, 0.40)
        cash = current_assets - inventory - receivable - current_assets * 0.08
        total_liab = max(debt * 0.82 + current_liab, debt, current_liab)
        ocf = abs(net) * ocf_mult if scenario != "loss_making" else -abs(net) * 0.7
        capex = revenue * 0.045
        financing = -ocf * 0.3 + (debt * 0.04 if ocf < capex else -debt * 0.02)
        row = {
            "revenue": revenue, "cost_of_goods_sold": cogs, "gross_profit": gross,
            "operating_expenses": opex, "operating_income": op_income, "interest_expense": interest,
            "net_income": net, "cash_and_equivalents": cash, "accounts_receivable": receivable,
            "inventory": inventory, "current_assets": current_assets,
            "total_assets": total_liab + equity, "accounts_payable": current_liab * 0.55,
            "current_liabilities": current_liab, "total_debt": debt, "total_liabilities": total_liab,
            "total_equity": equity, "operating_cash_flow": ocf, "capital_expenditure": capex,
            "investing_cash_flow": -capex, "financing_cash_flow": financing,
        }
        row = {k: round(v, 3) for k, v in row.items()}
        row.update(fiscal_year=year, statement_version=1, is_current=True, is_restatement=False,
                   period_end=date(year, 12, 31), filed_date=date(year + 1, 3, 20))
        rows.append(row)

    if scenario == "missing_periods":
        rows = [r for r in rows if r["fiscal_year"] != 2023]
        rows[-1]["inventory"] = None
        rows[-1]["interest_expense"] = None
    if scenario == "restated":
        original = next(r for r in rows if r["fiscal_year"] == 2024)
        restated = dict(original, statement_version=2, is_restatement=True, filed_date=date(2025, 9, 30))
        delta = original["revenue"] * 0.04
        for key in ("revenue", "gross_profit", "operating_income", "net_income"):
            restated[key] = round(original[key] - delta, 3)
        original["is_current"] = False
        rows.append(restated)
    return rows


def company_records() -> list[dict]:
    out = []
    for name, industry, scenario, base, org in COMPANIES:
        rng = random.Random(f"{SEED}:loan:{name}")
        principal = round(base * rng.uniform(0.08, 0.2), 1)
        start = date(2023, rng.randint(1, 12), 1)
        weak = scenario in ("high_leverage", "liquidity_decline", "loss_making", "negative_working_capital")
        out.append({
            "name": name, "industry": industry, "scenario": scenario, "org": org,
            "ticker": "".join(w[0] for w in name.split())[:3].upper() + "X",
            "description": f"{name} is a fictional {industry.lower()} company generated for testing.",
            "statements": statements_for(name, scenario, base),
            "loans": [{"loan_type": rng.choice(["term loan", "revolving credit", "equipment finance"]),
                       "principal": principal, "outstanding": round(principal * rng.uniform(0.4, 0.95), 1),
                       "interest_rate": round(rng.uniform(5.5, 9.5), 2), "start_date": start,
                       "maturity_date": date(start.year + rng.randint(3, 7), start.month, 1),
                       "status": "watchlist" if weak else "performing"}],
            "assessments": [{"assessment_date": date(2025, 5, rng.randint(1, 28)),
                             "rating": rng.choice(["B", "B-", "CCC"] if weak else ["A", "A-", "BBB"]),
                             "outcome": "referred" if weak else "renewed",
                             "note": "Synthetic historical review record."}],
        })
    return out
