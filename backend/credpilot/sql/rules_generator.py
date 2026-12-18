"""Offline Text-to-SQL: a deterministic semantic parser for the supported question
shapes. It returns None rather than guessing when a question is not understood."""
import re

from .catalog import TERMS

RATIOS = {
    "current ratio": "current_assets / nullif(current_liabilities, 0)",
    "quick ratio": "(current_assets - inventory) / nullif(current_liabilities, 0)",
    "debt-to-equity": "total_debt / nullif(total_equity, 0)",
    "debt to equity": "total_debt / nullif(total_equity, 0)",
    "interest coverage": "operating_income / nullif(interest_expense, 0)",
    "net profit margin": "net_income / nullif(revenue, 0) * 100",
    "operating margin": "operating_income / nullif(revenue, 0) * 100",
    "gross margin": "gross_profit / nullif(revenue, 0) * 100",
}
_COMPARE = {"above": ">", "over": ">", "greater than": ">", "more than": ">", "exceeding": ">",
            "below": "<", "under": "<", "less than": "<", "at least": ">=", "at most": "<="}


def quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def find_metric(q: str) -> tuple[str, str] | None:
    """(column alias, SQL expression) for the first metric named in the question."""
    for phrase, expr in RATIOS.items():
        if phrase in q:
            return re.sub(r"[^a-z]+", "_", phrase), f"round({expr}, 4)"
    hits = []
    taken: list[tuple[int, int]] = []
    for phrase, column in sorted(TERMS.items(), key=lambda kv: -len(kv[0])):
        for m in re.finditer(rf"\b{re.escape(phrase)}\b", q):
            if not any(m.start() < e and s < m.end() for s, e in taken):
                taken.append((m.start(), m.end()))
                hits.append((m.start(), column))
    if not hits:
        return None
    column = min(hits)[1]
    return column, column


def generate(question: str, companies: list[str], industries: list[str]) -> str | None:
    q = re.sub(r"\s+", " ", question.lower().replace("'s", "").replace("’s", ""))
    q = re.sub(r"\bfy ?(?=20\d\d\b)", "", q)  # "FY2023" means 2023
    named = [c for c in companies if re.search(rf"\b{re.escape(c.lower())}\b", q)]
    industry = next((i for i in industries if re.search(rf"\b{re.escape(i.lower())}\b", q)), None)
    years = [int(y) for y in re.findall(r"\b(20\d\d)\b", q)]

    where: list[str] = []
    if named:
        where.append(f"company_name in ({', '.join(quote(c) for c in named)})")
    if industry:
        where.append(f"industry = {quote(industry)}")

    if re.search(r"\bloans?\b|\boutstanding\b|\blending exposure\b", q):
        loan_where = list(where)
        if industry:
            loan_where[-1] = f"company_id in (select company_id from analytics.companies where {where[-1]})"
        if "watchlist" in q:
            loan_where.append("status = 'watchlist'")
        clause = f" where {' and '.join(loan_where)}" if loan_where else ""
        if re.search(r"how many|number of|count", q):
            return f"select count(*) as loan_count from analytics.loans{clause}"
        if re.search(r"\btotal\b|\bsum\b", q):
            return f"select round(sum(outstanding), 1) as total_outstanding from analytics.loans{clause}"
        return (f"select company_name, loan_type, principal, outstanding, interest_rate, status "
                f"from analytics.loans{clause} order by company_name")

    if re.search(r"\b(rating|assessment record|review record)s?\b", q):
        clause = f" where {' and '.join(where)}" if where else ""
        return (f"select company_name, assessment_date, rating, outcome "
                f"from analytics.credit_assessments{clause} order by company_name")

    if re.search(r"how many compan", q) and not find_metric(q):
        clause = f" where {' and '.join(where)}" if where else ""
        return f"select count(*) as company_count from analytics.companies{clause}"
    if re.search(r"\b(list|which) (all )?compan", q) and not find_metric(q):
        clause = f" where {' and '.join(where)}" if where else ""
        return f"select company_name, industry from analytics.companies{clause} order by company_name"

    metric = find_metric(q)
    if not metric:
        return None
    alias, expr = metric
    latest = "fiscal_year = (select max(fiscal_year) from analytics.financials)"

    def select(columns: str, extra: list[str], tail: str = "") -> str:
        conds = where + extra
        clause = f" where {' and '.join(conds)}" if conds else ""
        return f"select {columns} from analytics.financials{clause}{tail}"

    year_clause = [f"fiscal_year = {years[0]}"] if years else [latest]

    agg = re.search(r"\b(average|mean|total|sum|combined)\b", q)
    ranking = re.search(r"\b(highest|largest|most|greatest|best|lowest|smallest|least|worst|top|bottom)\b", q)
    if agg and not ranking:  # "lowest total debt" ranks companies; it does not sum them
        fn = "avg" if agg.group(1) in ("average", "mean") else "sum"
        if fn == "avg" or len(named) != 1:
            name = f"{'average' if fn == 'avg' else 'total'}_{alias.removeprefix('total_')}"
            return select(f"round({fn}({expr}), 4) as {name}", year_clause)

    compare = re.search(rf"({'|'.join(_COMPARE)}) (?:usd )?(-?\d+(?:\.\d+)?)(?!\d)", q)
    if compare:
        cond = f"{expr} {_COMPARE[compare.group(1)]} {compare.group(2)}"
        year = [y for y in years if y != int(float(compare.group(2)))]
        return select(f"company_name, {expr} as {alias}",
                      ([f"fiscal_year = {year[0]}"] if year else [latest]) + [cond],
                      " order by company_name")
    if "negative" in q:
        return select(f"company_name, {expr} as {alias}", year_clause + [f"{expr} < 0"],
                      " order by company_name")

    top = re.search(r"\b(?:top|bottom) (\d+)\b", q)
    superlative = re.search(r"\b(highest|largest|most|greatest|best|lowest|smallest|least|worst)\b", q)
    if top or superlative:
        low = bool(re.search(r"\b(lowest|smallest|least|worst|bottom)\b", q))
        n = int(top.group(1)) if top else 1
        columns = f"company_name, {expr} as {alias}"
        if len(named) == 1 and "year" in q:
            columns = f"fiscal_year, {expr} as {alias}"
            return select(columns, [f"{expr} is not null"], f" order by {alias} "
                          f"{'asc' if low else 'desc'} limit {n}")
        return select(columns, year_clause + [f"{expr} is not null"],
                      f" order by {alias} {'asc' if low else 'desc'} limit {n}")

    trend = re.search(r"\b(trend|over time|history|each year|by year|per year|from 20\d\d to 20\d\d|"
                      r"between 20\d\d and 20\d\d|last \w+ years)\b", q)
    if trend or len(years) >= 2:
        extra = [f"fiscal_year between {min(years)} and {max(years)}"] if len(years) >= 2 else []
        return select(f"company_name, fiscal_year, {expr} as {alias}", extra,
                      " order by company_name, fiscal_year")
    if not named and not industry:
        return None
    return select(f"company_name, fiscal_year, {expr} as {alias}", year_clause, " order by company_name")
