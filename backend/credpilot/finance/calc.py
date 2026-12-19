"""Deterministic financial calculations. The only place ratios are computed.

All arithmetic is Decimal. A calculation that cannot be performed returns status
'unavailable' with a reason; it never guesses.
"""
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal(0)


@dataclass(frozen=True)
class Spec:
    label: str
    formula: str
    unit: str  # "ratio" | "percent" | "amount"
    inputs: tuple[str, ...]
    prior: tuple[str, ...] = ()  # inputs taken from the previous fiscal year


SPECS: dict[str, Spec] = {
    "revenue_growth": Spec("Revenue growth", "(revenue - prior revenue) / |prior revenue| * 100",
                           "percent", ("revenue",), ("revenue",)),
    "profit_growth": Spec("Profit growth", "(net income - prior net income) / |prior net income| * 100",
                          "percent", ("net_income",), ("net_income",)),
    "gross_margin": Spec("Gross margin", "gross profit / revenue * 100", "percent",
                         ("gross_profit", "revenue")),
    "operating_margin": Spec("Operating margin", "operating income / revenue * 100", "percent",
                             ("operating_income", "revenue")),
    "net_profit_margin": Spec("Net profit margin", "net income / revenue * 100", "percent",
                              ("net_income", "revenue")),
    "current_ratio": Spec("Current ratio", "current assets / current liabilities", "ratio",
                          ("current_assets", "current_liabilities")),
    "quick_ratio": Spec("Quick ratio", "(current assets - inventory) / current liabilities", "ratio",
                        ("current_assets", "inventory", "current_liabilities")),
    "debt_to_equity": Spec("Debt-to-equity", "total debt / total equity", "ratio",
                           ("total_debt", "total_equity")),
    "interest_coverage": Spec("Interest coverage", "operating income / interest expense", "ratio",
                              ("operating_income", "interest_expense")),
    "operating_cash_flow": Spec("Operating cash flow", "reported operating cash flow", "amount",
                                ("operating_cash_flow",)),
    "free_cash_flow": Spec("Free cash flow", "operating cash flow - capital expenditure", "amount",
                           ("operating_cash_flow", "capital_expenditure")),
    "cash_conversion": Spec("Cash conversion", "operating cash flow / net income", "ratio",
                            ("operating_cash_flow", "net_income")),
    "operating_cash_flow_growth": Spec(
        "Operating cash flow growth", "(OCF - prior OCF) / |prior OCF| * 100", "percent",
        ("operating_cash_flow",), ("operating_cash_flow",)),
    "working_capital": Spec("Working capital", "current assets - current liabilities", "amount",
                            ("current_assets", "current_liabilities")),
}


@dataclass
class Result:
    metric: str
    fiscal_year: int
    status: str  # "ok" | "unavailable"
    value: Decimal | None = None
    reason: str = ""
    inputs: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        spec = SPECS[self.metric]
        return {"metric": self.metric, "label": spec.label, "formula": spec.formula,
                "unit": spec.unit, "fiscal_year": self.fiscal_year, "status": self.status,
                "value": None if self.value is None else str(self.value),
                "reason": self.reason, "inputs": self.inputs}


def to_decimal(x) -> Decimal | None:
    if x is None:
        return None
    d = x if isinstance(x, Decimal) else Decimal(str(x))
    return d if d.is_finite() else None


def _q(d: Decimal) -> Decimal:
    return d.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def calculate(metric: str, current: dict, prior: dict | None = None) -> Result:
    """`current`/`prior` are statement dicts (line items plus fiscal_year, currency, unit, id)."""
    spec = SPECS[metric]
    year = int(current["fiscal_year"])
    res = Result(metric, year, "unavailable")

    def fail(reason: str) -> Result:
        res.reason = reason
        return res

    def take(name: str, stmt: dict) -> Decimal | None:
        v = to_decimal(stmt.get(name))
        res.inputs.append({"name": name, "value": None if v is None else str(v),
                           "fiscal_year": int(stmt["fiscal_year"]), "currency": stmt.get("currency"),
                           "unit": stmt.get("unit"), "statement_id": stmt.get("id")})
        return v

    values = [take(n, current) for n in spec.inputs]
    previous: list[Decimal | None] = []
    if spec.prior:
        if prior is None or int(prior["fiscal_year"]) != year - 1:
            return fail(f"no statement for FY{year - 1}")
        if (prior.get("currency"), prior.get("unit")) != (current.get("currency"), current.get("unit")):
            return fail("currency or unit differs between periods")
        previous = [take(n, prior) for n in spec.prior]
    missing = [f"{n} (FY{year})" for n, v in zip(spec.inputs, values) if v is None]
    missing += [f"{n} (FY{year - 1})" for n, v in zip(spec.prior, previous) if v is None]
    if missing:
        return fail("missing: " + ", ".join(missing))
    # Nothing is missing, so these keep the order and length of spec.inputs and spec.prior.
    values_: list[Decimal] = [v for v in values if v is not None]
    previous_: list[Decimal] = [v for v in previous if v is not None]

    if spec.prior:
        if previous_[0] == ZERO:
            return fail("prior period value is zero")
        value = (values_[0] - previous_[0]) / abs(previous_[0]) * 100
    elif metric in ("gross_margin", "operating_margin", "net_profit_margin"):
        if values_[1] == ZERO:
            return fail("revenue is zero")
        value = values_[0] / values_[1] * 100
    elif metric == "current_ratio":
        if values_[1] == ZERO:
            return fail("current liabilities are zero")
        value = values_[0] / values_[1]
    elif metric == "quick_ratio":
        if values_[2] == ZERO:
            return fail("current liabilities are zero")
        value = (values_[0] - values_[1]) / values_[2]
    elif metric == "debt_to_equity":
        if values_[1] <= ZERO:
            return fail("equity is zero or negative; the ratio is not meaningful")
        value = values_[0] / values_[1]
    elif metric == "interest_coverage":
        if values_[1] == ZERO:
            return fail("interest expense is zero")
        value = values_[0] / values_[1]
    elif metric == "cash_conversion":
        if values_[1] <= ZERO:
            return fail("net income is zero or negative; the ratio is not meaningful")
        value = values_[0] / values_[1]
    elif metric == "free_cash_flow":
        value = values_[0] - abs(values_[1])
    elif metric == "working_capital":
        value = values_[0] - values_[1]
    else:  # operating_cash_flow
        value = values_[0]
    res.status, res.value = "ok", _q(value)
    return res


def calculate_all(statements: list[dict], year: int | None = None,
                  metrics: list[str] | None = None) -> list[Result]:
    by_year = {int(s["fiscal_year"]): s for s in statements}
    if not by_year:
        return []
    year = year or max(by_year)
    if year not in by_year:
        return [Result(m, year, "unavailable", reason=f"no statement for FY{year}")
                for m in (metrics or SPECS)]
    return [calculate(m, by_year[year], by_year.get(year - 1)) for m in (metrics or SPECS)]


def display(value: Decimal | str | None, unit: str, currency: str = "USD") -> str:
    if value is None:
        return "n/a"
    two = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if unit == "percent":
        return f"{two}%"
    if unit == "amount":
        return f"{currency} {two:,} million"
    return f"{two}x"
