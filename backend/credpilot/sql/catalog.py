"""Schema catalogue and business vocabulary shared by both SQL generators."""
from functools import lru_cache

from sqlalchemy import text

from .. import db as database

# Longest phrases first so "operating cash flow" wins over "cash".
TERMS: dict[str, str] = {
    "operating cash flow": "operating_cash_flow", "cash from operations": "operating_cash_flow",
    "investing cash flow": "investing_cash_flow", "financing cash flow": "financing_cash_flow",
    "capital expenditure": "capital_expenditure", "capex": "capital_expenditure",
    "cost of goods sold": "cost_of_goods_sold", "cogs": "cost_of_goods_sold",
    "gross profit": "gross_profit", "operating expenses": "operating_expenses",
    "operating income": "operating_income", "operating profit": "operating_income",
    "interest expense": "interest_expense", "net income": "net_income", "net profit": "net_income",
    "earnings": "net_income", "cash and equivalents": "cash_and_equivalents",
    "cash balance": "cash_and_equivalents", "accounts receivable": "accounts_receivable",
    "receivables": "accounts_receivable", "inventory": "inventory", "current assets": "current_assets",
    "total assets": "total_assets", "accounts payable": "accounts_payable",
    "current liabilities": "current_liabilities", "total debt": "total_debt", "borrowings": "total_debt",
    "total liabilities": "total_liabilities", "total equity": "total_equity",
    "shareholders equity": "total_equity", "revenue": "revenue", "sales": "revenue",
    "turnover": "revenue", "debt": "total_debt", "equity": "total_equity",
    # Wording found missing on the paraphrase development set (see evaluation/independent/paraphrase.py).
    "total sales": "revenue", "total borrowings": "total_debt", "bottom line": "net_income",
    "profit for the year": "net_income", "cash flow from operations": "operating_cash_flow",
    "capital spending": "capital_expenditure", "stock held": "inventory", "finance cost": "interest_expense",
}

NOTES = """Money columns are in millions of the row's currency. `financials` holds one current row per
company and fiscal_year (restatements applied). `financial_history` holds every statement version.
`loans.status` is 'performing' or 'watchlist'. Always reference tables with the analytics. prefix."""


@lru_cache
def schema_text() -> str:
    with database.get_engine().connect() as c:
        rows = c.execute(text(
            "select table_name, column_name, data_type from information_schema.columns "
            "where table_schema='analytics' order by table_name, ordinal_position")).all()
    tables: dict[str, list[str]] = {}
    for t, col, typ in rows:
        tables.setdefault(t, []).append(f"{col} {typ}")
    return "\n".join(f"analytics.{t}({', '.join(cols)})" for t, cols in tables.items())
