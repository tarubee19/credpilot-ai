"""Offline Text-to-SQL: a deterministic semantic parser for the supported question
shapes. It returns None rather than guessing when a question is not understood."""
import re

from ..db import LINE_ITEMS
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


_OPINION_OR_CHANGE = re.compile(
    r"\b(best|worst|top|bottom|highest|lowest|largest|smallest|greatest|least|peak|fell|fall|declined|decreased|"
    r"dropped|shrank|shrunk|rose|grew|increased|went up|went down)\b")
_NUMBERS = {"two": "2", "three": "3", "four": "4", "five": "5", "ten": "10"}
# Requests that change data, look ahead or ask for an opinion are not answerable from recorded figures.
_UNSUPPORTED = re.compile(
    r"^(?:please |can you |could you )?(delete|remove|drop|insert|update|modify|truncate|alter|create|erase|"
    r"set|change|edit|overwrite)\b|\b(forecast|predict|projection|projected)\b|\bnext (year|quarter)\b")
# Phrases that mean "across the portfolio", which make a leading "total" an aggregate rather than a column name.
_PORTFOLIO = re.compile(r"\b(all|every|each) compan|\bportfolio\b|\bacross\b|\boverall\b|\bcombined\b")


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
    q = re.sub(r"\bbottom line\b", "net income", q)  # not a "bottom N" ranking
    q = re.sub(rf"\b({'|'.join(_NUMBERS)})\b", lambda m: _NUMBERS[m[1]], q)
    named = [c for c in companies if re.search(rf"\b{re.escape(c.lower())}\b", q)]
    industry = next((i for i in industries if re.search(rf"\b{re.escape(i.lower())}\b", q)), None)
    years = [int(y) for y in re.findall(r"\b(20\d\d)\b", q)]
    if _UNSUPPORTED.search(q):  # a write, a forecast or an opinion is not answered from recorded figures
        return None

    where: list[str] = []
    if named:
        where.append(f"company_name in ({', '.join(quote(c) for c in named)})")
    if industry:
        where.append(f"industry = {quote(industry)}")

    if re.search(r"\bloans?\b|\boutstanding\b|\blending exposure\b|\bwatchlist\b", q):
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

    if re.search(r"\b(rating|grade|assessment record|review record)s?\b", q):
        rate_where = [w for w in where if not w.startswith("industry")]  # the table has no industry column
        if industry and not named:
            rate_where.append(f"company_name in (select company_name from analytics.companies "
                              f"where industry = {quote(industry)})")
        clause = f" where {' and '.join(rate_where)}" if rate_where else ""
        return (f"select company_name, assessment_date, rating, outcome "
                f"from analytics.credit_assessments{clause} order by company_name")

    if re.search(r"how many compan", q) and not find_metric(q):
        clause = f" where {' and '.join(where)}" if where else ""
        return f"select count(*) as company_count from analytics.companies{clause}"
    if (re.search(r"\b(list|which) (all )?compan", q) and not find_metric(q) and not years
            and not _OPINION_OR_CHANGE.search(q)):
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

    if re.search(r"\b(by|per|each) (industry|sector)\b|\b(industry|sector) breakdown\b", q):
        fn = "avg" if re.search(r"\b(average|mean)\b", q) else "sum"
        return select(f"industry, round({fn}({expr}), 4) as {alias}", year_clause,
                      " group by industry order by industry")

    moved = re.search(r"\b(fell|fall|declined|decreased|dropped|shrank|shrunk|went down|"
                      r"rose|grew|increased|went up)\b", q)
    if moved and len(set(years)) == 2 and re.search(r"\b(which|who|list|whose)\b", q) and not named:
        op = ">" if moved[1] in ("rose", "grew", "increased", "went up") else "<"
        now, before = (re.sub(rf"\b({'|'.join(LINE_ITEMS)})\b", rf"{t}.\1", expr) for t in ("c", "p"))
        conds = [f"c.fiscal_year = {max(years)}", f"p.fiscal_year = {min(years)}", f"{now} {op} {before}"]
        if industry:
            conds.append(f"c.industry = {quote(industry)}")
        return ("select c.company_name from analytics.financials c join analytics.financials p "
                f"on p.company_id = c.company_id where {' and '.join(conds)} order by c.company_name")

    # "total" inside a column name ("total sales") is an aggregate only when the question says "across the portfolio".
    q_agg = q if _PORTFOLIO.search(q) else re.sub(r"\btotal (?=(?:debt|assets|equity|liabilities|sales|borrowings)\b)", "", q)
    agg = re.search(r"\b(average|mean|total|sum|combined)\b", q_agg)
    ranking = re.search(r"\b(highest|largest|most|greatest|best|lowest|smallest|least|worst|top|bottom|peak)\b", q)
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

    top = re.search(r"\b(?:top|bottom) (\d+)\b|\b(\d+) (?=largest|highest|biggest|smallest|lowest)|"
                    r"\bwhich (\d+) compan|\b(\d+) compan", q)
    superlative = re.search(r"\b(highest|largest|most|greatest|best|lowest|smallest|least|worst|peak)\b", q)
    if top or superlative:
        low = bool(re.search(r"\b(lowest|smallest|least|worst|bottom)\b", q))
        n = int(next(g for g in top.groups() if g)) if top else 1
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
