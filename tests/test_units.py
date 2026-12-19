"""Pure functions: no database."""
import io
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest
from credpilot.agents.report import numbers_in
from credpilot.agents.understand import classify, find_companies, parse_date, refusal
from credpilot.data import render, sec, synthetic
from credpilot.documents.ingest import IngestError, chunk_pages, extract_pages
from credpilot.documents.rules import extract_rules
from credpilot.finance.calc import calculate, calculate_all
from credpilot.sql.rules_generator import generate
from credpilot.sql.validator import UnsafeSQL, validate


def stmt(year, **kw):
    return {"fiscal_year": year, "currency": "USD", "unit": "millions", **kw}


@pytest.mark.parametrize("metric,current,prior,expected", [
    ("current_ratio", stmt(2025, current_assets="150", current_liabilities="100"), None, "1.5000"),
    ("quick_ratio", stmt(2025, current_assets="150", inventory="30", current_liabilities="100"), None,
     "1.2000"),
    ("debt_to_equity", stmt(2025, total_debt="300", total_equity="120"), None, "2.5000"),
    ("interest_coverage", stmt(2025, operating_income="50", interest_expense="8"), None, "6.2500"),
    ("net_profit_margin", stmt(2025, net_income="1", revenue="3"), None, "33.3333"),
    ("revenue_growth", stmt(2025, revenue="120"), stmt(2024, revenue="100"), "20.0000"),
    ("profit_growth", stmt(2025, net_income="5"), stmt(2024, net_income="-10"), "150.0000"),
    ("free_cash_flow", stmt(2025, operating_cash_flow="10", capital_expenditure="-4"), None, "6.0000"),
])
def test_formulas(metric, current, prior, expected):
    result = calculate(metric, current, prior)
    assert (result.status, result.value) == ("ok", Decimal(expected))


@pytest.mark.parametrize("metric,current,prior,reason", [
    ("current_ratio", stmt(2025, current_assets="1", current_liabilities="0"), None, "zero"),
    ("current_ratio", stmt(2025, current_assets=None, current_liabilities="1"), None, "missing"),
    ("debt_to_equity", stmt(2025, total_debt="10", total_equity="-5"), None, "negative"),
    ("revenue_growth", stmt(2025, revenue="10"), stmt(2023, revenue="5"), "no statement for FY2024"),
    ("revenue_growth", stmt(2025, revenue="10"),
     {"fiscal_year": 2024, "revenue": "5", "currency": "EUR", "unit": "millions"}, "currency"),
])
def test_calculation_refuses_rather_than_guesses(metric, current, prior, reason):
    result = calculate(metric, current, prior)
    assert result.status == "unavailable" and result.value is None and reason in result.reason


def test_missing_year_is_reported():
    assert calculate_all([stmt(2024, revenue="1")], 2023, ["gross_margin"])[0].status == "unavailable"


def test_rule_extraction_keeps_the_source_sentence():
    text = ("The current ratio must be at least 1.20. Interest coverage should be at least 2.50. "
            "For Retail borrowers, the debt-to-equity ratio must not exceed 2.00. "
            "Operating cash flow must be positive. The committee meets monthly.")
    rules = extract_rules(text)
    assert [(r.metric, r.operator, r.threshold, r.severity, r.industry) for r in rules] == [
        ("current_ratio", ">=", 1.2, "hard", None), ("interest_coverage", ">=", 2.5, "advisory", None),
        ("debt_to_equity", "<=", 2.0, "hard", "Retail"), ("operating_cash_flow", ">", 0.0, "hard", None)]
    assert all(r.quote in text for r in rules)


@pytest.mark.parametrize("sql", [
    "delete from analytics.companies", "drop view analytics.companies",
    "select * from analytics.companies; drop table users", "select * from public.users",
    "select * from users", "select * from pg_catalog.pg_roles", "select pg_sleep(10)",
    "select set_config('statement_timeout', '0', false)", "select pg_read_file('postgresql.conf')",
    "select * into temp t from analytics.companies", "select * from analytics.companies for update",
    "with recursive r as (select 1) select * from r", "update analytics.companies set company_name='x'",
    "select current_setting('data_directory')",
    "with x as (delete from analytics.companies returning *) select * from x",
])
def test_unsafe_sql_is_rejected(sql):
    with pytest.raises(UnsafeSQL):
        validate(sql, 100)


@pytest.mark.parametrize("sql", [
    "select company_name from analytics.companies",
    "with a as (select fiscal_year, sum(revenue) r from analytics.financials group by 1) select * from a",
    "select company_name, rank() over (order by revenue desc) from analytics.financials "
    "where fiscal_year = 2025 and revenue > 1 and total_debt < 500",
])
def test_safe_sql_is_allowed_and_limited(sql):
    assert "LIMIT 100" in validate(sql, 100)


def test_oversized_limit_is_capped():
    assert "LIMIT 100" in validate("select * from analytics.loans limit 100000", 100)


def test_sql_parser_quotes_names_and_refuses_unknown_questions():
    sql = generate("Revenue of O'Neil Ltd in 2024", ["O'Neil Ltd"], [])
    assert sql is None or "O''Neil" in sql
    assert generate("What colour is the logo?", ["ABC Ltd"], []) is None


def test_fiscal_year_prefix_and_checking_against_rules():
    sql = generate("Total equity of ABC Ltd for FY2023", ["ABC Ltd"], [])
    assert "fiscal_year = 2023" in sql
    assert classify("Check ABC Ltd against the lending rules", True) == "compliance"
    assert "order by total_debt asc" in generate("Which company had the lowest total debt in 2025?", [], [])


def test_understanding():
    known = ["ABC Ltd", "Juniper Textiles"]
    assert find_companies("How is juniper doing?", known) == ["Juniper Textiles"]
    assert parse_date("policy on 30 June 2023") == date(2023, 6, 30)
    assert parse_date("policy in March 2024") == date(2024, 3, 31)
    assert refusal("Approve the loan for ABC Ltd") and refusal("Will revenue grow next year?")
    assert refusal("Does ABC Ltd comply with the policy?") is None
    assert classify("Analyse ABC Ltd", True) == "assessment"
    assert classify("Does it comply with policy", True) == "compliance"
    assert classify("What is the minimum current ratio?", False) == "policy_question"


def test_synthetic_data_is_reproducible_and_balances():
    a, b = synthetic.company_records(), synthetic.company_records()
    assert a == b and len(a) == 16
    for company in a:
        for s in company["statements"]:
            assert s["total_assets"] == pytest.approx(s["total_liabilities"] + s["total_equity"], abs=0.01)
    assert render.policy_document(synthetic.POLICY_SPEC[0]) == render.policy_document(synthetic.POLICY_SPEC[0])


def test_ingestion_rejects_bad_files():
    for name, data in [("a.exe", b"x"), ("a.pdf", b"not a pdf"), ("a.txt", b"   ")]:
        with pytest.raises(IngestError):
            extract_pages(name, data)


def test_spreadsheets_and_long_lines_chunk():
    pages, _ = extract_pages("a.csv", b"year,revenue\n2024,10\n")
    assert "revenue: 10" in pages[0]
    assert all(len(body) <= 900 for _, _, body in chunk_pages(["word " * 1000]))


def test_sec_normalisation():
    def fact(val, end, start=None, form="10-K", filed="2025-02-01"):
        return {"val": val, "end": end, "form": form, "filed": filed, "accn": "a-1",
                **({"start": start} if start else {})}

    def usd(*facts):
        return {"units": {"USD": list(facts)}}

    facts = {"facts": {"us-gaap": {
        "Revenues": usd(fact(2_000_000, "2024-12-31", "2024-01-01"),
                        fact(500_000, "2024-12-31", "2024-10-01"),      # quarter: ignored
                        fact(9, "2024-06-30", "2024-01-01", "10-Q")),   # not a 10-K: ignored
        "NetIncomeLoss": usd(fact(100_000, "2024-12-31", "2024-01-01"),
                             fact(120_000, "2024-12-31", "2024-01-01", filed="2026-02-01")),  # restated
        "Assets": usd(fact(5_000_000, "2024-12-31")),
        "LongTermDebtNoncurrent": usd(fact(1_000_000, "2024-12-31")),
        "ShortTermBorrowings": usd(fact(250_000, "2024-12-31")),
    }}}
    (row,) = sec.normalise(facts)
    assert (row["fiscal_year"], row["revenue"], row["net_income"], row["total_debt"]) == (2024, 2.0, 0.12, 1.25)
    assert row["inventory"] is None and row["filed_date"] == date(2026, 2, 1)


def test_number_extraction():
    assert numbers_in("revenue 1,234.50 rose 5%") == {"1234.5", "5"}


def test_excel_ingestion():
    buffer = io.BytesIO()
    pd.DataFrame({"year": [2024], "revenue": [10]}).to_excel(buffer, index=False, sheet_name="P and L")
    pages, warnings = extract_pages("figures.xlsx", buffer.getvalue())
    assert "Sheet P and L" in pages[0] and "revenue: 10" in pages[0] and not warnings


def test_sentences_keep_initials_together():
    from credpilot.documents.rules import sentences

    assert sentences("The manager is J. Whitfield. Reviews are annual.") == [
        "The manager is J. Whitfield.", "Reviews are annual."]


@pytest.mark.parametrize("question,expected", [
    ("Break down 2022 revenue by industry.", "group by industry"),
    ("Which three companies had the largest net income in 2024?", "limit 3"),
    ("List companies where net income fell from 2020 to 2021.", "c.net_income < p.net_income"),
    ("Which companies' total debt rose between 2024 and 2025?", "c.total_debt > p.total_debt"),
])
def test_grouped_ranked_and_year_over_year_sql(question, expected):
    sql = generate(question, ["ABC Ltd"], ["Retail"])
    assert expected in sql
    validate(sql, 100)


def test_lending_vocabulary_matches_different_wording():
    from credpilot.rag.embeddings import rerank

    repay, other = rerank("When does the loan mature?", ["Repayment of the loan is due in May.", "The loan is large."])
    assert repay > other
