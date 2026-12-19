"""Rebuild rows from positioned text, and read figures from statement tables."""
import re
from dataclasses import dataclass

from ..db import LINE_ITEMS


@dataclass
class Box:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str


def group_rows(boxes: list[Box]) -> list[str]:
    """Text lines in reading order; cells on one visual row are joined left to right."""
    rows: list[list[Box]] = []
    for box in sorted(boxes, key=lambda b: ((b.y0 + b.y1) / 2, b.x0)):
        middle = (box.y0 + box.y1) / 2
        if rows:
            last = rows[-1]
            centre = sum((b.y0 + b.y1) / 2 for b in last) / len(last)
            if abs(middle - centre) <= 0.6 * min(box.y1 - box.y0, last[0].y1 - last[0].y0):
                last.append(box)
                continue
        rows.append([box])
    return ["  ".join(b.text for b in sorted(row, key=lambda b: b.x0)) for row in rows]


_LABELS = {item.replace("_", " "): item for item in LINE_ITEMS}
_LABELS |= {
    "total revenue": "revenue", "net sales": "revenue", "turnover": "revenue",
    "cost of sales": "cost_of_goods_sold", "net profit": "net_income", "profit after tax": "net_income",
    "cash": "cash_and_equivalents", "cash and cash equivalents": "cash_and_equivalents",
    "trade receivables": "accounts_receivable", "inventories": "inventory",
    "trade payables": "accounts_payable", "shareholders equity": "total_equity",
    "total shareholders equity": "total_equity", "net cash from operating activities": "operating_cash_flow",
    "capital expenditures": "capital_expenditure", "borrowings": "total_debt",
}
_YEAR = re.compile(r"(?<![\d,.])(?:FY\s?)?(20\d\d)(?![\d,.])", re.IGNORECASE)
_NUMBER = re.compile(r"\(?-?\$?\d[\d,]*(?:\.\d+)?\)?")
_UNIT = re.compile(r"\b(millions?|thousands?|billions?)\b", re.IGNORECASE)


def _value(token: str) -> str:
    negative = token.startswith("(") and token.endswith(")")
    plain = token.strip("()").replace("$", "").replace(",", "")
    return "-" + plain.lstrip("-") if negative else plain


def statement_figures(rows: list[str]) -> tuple[list[dict], str | None]:
    """Figures from a table with a year header row. Rows that do not line up are skipped, not guessed."""
    unit = None
    years: list[int] = []
    out: list[dict] = []
    for row in rows:
        stated = _UNIT.search(row)
        if stated and unit is None:
            unit = stated.group(1).lower().rstrip("s") + "s"
        header = [int(y) for y in _YEAR.findall(row)]
        label_part = _YEAR.sub("", row)
        if len(header) >= 2 and not _NUMBER.search(label_part):
            years = header
            continue
        match = _NUMBER.search(row)
        if not years or not match:
            continue
        label = " ".join(re.sub(r"[^a-z ]", "", row[:match.start()].lower().replace("-", " ")).split())
        item = _LABELS.get(label)
        values = _NUMBER.findall(row[match.start():])
        if item and len(values) == len(years):
            out += [{"line_item": item, "fiscal_year": y, "value": _value(v), "row": row[:200]}
                    for y, v in zip(years, values)]
    return out, unit
