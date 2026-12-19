"""Extract numeric thresholds from policy text. Extracted, never invented: each rule
keeps the exact sentence it came from."""
import re
from dataclasses import dataclass

METRIC_PHRASES = [
    (r"quick ratio", "quick_ratio"), (r"current ratio", "current_ratio"),
    (r"debt[- ]to[- ]equity(?: ratio)?", "debt_to_equity"), (r"interest coverage", "interest_coverage"),
    (r"net profit margin", "net_profit_margin"), (r"operating margin", "operating_margin"),
    (r"gross margin", "gross_margin"), (r"operating cash flow", "operating_cash_flow"),
    (r"revenue growth", "revenue_growth"),
]
_BOUNDS = [
    (r"(?:be )?(?:at least|no less than|not be (?:less|lower) than|a minimum of)", ">="),
    (r"(?:not exceed|be at most|be no more than|be no higher than)", "<="),
    (r"(?:exceed|be greater than|be above)", ">"),
    (r"(?:be less than|be below)", "<"),
]


@dataclass
class Extracted:
    metric: str
    operator: str
    threshold: float
    severity: str
    industry: str | None
    quote: str


def sentences(text: str) -> list[str]:
    flat = re.sub(r"\s+", " ", text)
    # A single capital before the full stop is an initial ("J. Whitfield"), not the end of a sentence.
    return [s.strip() for s in re.split(r"(?<=[.;])(?<!\b[A-Z]\.)\s+(?=[A-Z])", flat) if s.strip()]


def extract_rules(text: str) -> list[Extracted]:
    found: list[Extracted] = []
    for sentence in sentences(text):
        low = sentence.lower()
        metric = next((m for pat, m in METRIC_PHRASES if re.search(pat, low)), None)
        modal = re.search(r"\b(must|shall|should)\b", low)
        if not metric or not modal:
            continue
        severity = "advisory" if modal.group(1) == "should" else "hard"
        ind = re.match(r"for ([a-z ]+?) borrowers", low)
        industry = ind.group(1).title() if ind else None
        tail = low[modal.end():]
        if re.match(r"\s*(?:remain |be )positive", tail):
            found.append(Extracted(metric, ">", 0.0, severity, industry, sentence))
            continue
        for pattern, op in _BOUNDS:
            m = re.match(rf"\s*{pattern}\s+(-?\d+(?:\.\d+)?)", tail)
            if m:
                found.append(Extracted(metric, op, float(m.group(1)), severity, industry, sentence))
                break
    return found
