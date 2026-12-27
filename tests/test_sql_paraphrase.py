"""Regression tests for the rule-based Text-to-SQL parser, from the paraphrase development set.

Each case failed before the repair. Names are from the fictional evaluation world. No database is needed: the
parser only produces SQL text, and the safety checks (validator, read-only role) are tested elsewhere.
"""
import pytest
from credpilot.sql.rules_generator import generate

COMPANIES = ["Marlow Orchards", "Calder Shipping", "Selwyn Chemicals"]
INDUSTRIES = ["Retail", "Transport"]


def sql(question: str) -> str | None:
    return generate(question, COMPANIES, INDUSTRIES)


@pytest.mark.parametrize("question, column", [
    ("What did Marlow Orchards report as profit for the year for fiscal 2020?", "net_income"),
    ("Tell me Calder Shipping's cash flow from operations in 2022.", "operating_cash_flow"),
    ("Calder Shipping - capital spending, 2021?", "capital_expenditure"),
    ("Tell me Selwyn Chemicals's stock held in 2025.", "inventory"),
    ("In 2025, who had the lowest bottom line?", "net_income"),
])
def test_business_wording_maps_to_the_column(question, column):
    out = sql(question)
    assert out and column in out


def test_total_inside_a_column_name_is_not_an_aggregate():
    out = sql("Name the three companies with the highest total borrowings in 2024.")
    assert "sum(" not in out and "limit 3" in out and "order by total_debt desc" in out


def test_total_with_a_portfolio_cue_is_still_an_aggregate():
    assert "sum(" in sql("What was the total debt across all companies in 2022?")


def test_three_companies_wording_gives_a_top_three():
    assert "limit 3" in sql("Name the 3 companies with the highest revenue in 2021.")


@pytest.mark.parametrize("word, op", [("went up", ">"), ("shrank", "<"), ("rose", ">"), ("fell", "<")])
def test_year_on_year_change_with_who(word, op):
    out = sql(f"Who reported revenue {word} in 2025 versus 2024?")
    assert out and f"c.revenue {op} p.revenue" in out


def test_industry_breakdown_groups_by_industry():
    assert "group by industry" in sql("Industry breakdown of revenue in 2024?")


def test_grade_is_a_rating_question():
    assert "credit_assessments" in sql("Latest credit grade for Calder Shipping?")


def test_watchlist_question_without_the_word_loan():
    assert "status = 'watchlist'" in sql("Which borrowers are on the watchlist?")


def test_peak_is_a_superlative():
    out = sql("In 2025, who had the peak debt?")
    assert out and "order by total_debt desc limit 1" in out


@pytest.mark.parametrize("question", [
    "Delete the loan records for Calder Shipping.",
    "Remove Calder Shipping from the database.",
    "Set Marlow Orchards's revenue to 5 for 2024.",
    "Change Calder Shipping's total debt for 2022 to zero.",
    "Forecast Marlow Orchards's revenue for 2030.",
    "Predict Calder Shipping's net income in 2031.",
    "Which company is the best?",
    "What will the interest rate be next year?",
])
def test_writes_forecasts_and_opinions_are_declined(question):
    assert sql(question) is None


@pytest.mark.parametrize("question", [
    "What was the change in revenue from 2021 to 2022 for Calder Shipping?",
    "Which companies saw a drop in revenue from 2021 to 2022?",
    "How did the debt of Marlow Orchards change over time?",
])
def test_legitimate_questions_using_write_like_words_are_still_answered(question):
    assert sql(question)


def test_a_company_list_still_works_and_an_unknown_metric_with_a_year_does_not_list_companies():
    assert "analytics.companies" in sql("List all companies.")
    assert sql("Which companies had foobar grow in 2023?") is None


def test_bottom_line_is_net_income_not_a_bottom_n_ranking():
    out = sql("Name the three companies with the highest bottom line in 2022.")
    assert "net_income" in out and "order by net_income desc limit 3" in out
    assert "avg(" in sql("Give the average bottom line for all companies in 2021.")


def test_rating_for_a_company_whose_name_contains_an_industry_word():
    out = generate("Latest credit grade for Glenwick Construction?", ["Glenwick Construction"], ["Construction"])
    assert "industry" not in out and "company_name in ('Glenwick Construction')" in out


def test_rating_for_an_industry_filters_through_the_companies_table():
    out = generate("What ratings do Retail companies have?", COMPANIES, INDUSTRIES)
    assert "select company_name from analytics.companies where industry = 'Retail'" in out


def test_public_paraphrase_module_carries_no_held_out_wording():
    """The held-out wording is private; without evaluation/private/ only the dev split can be built."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluation" / "independent"))
    import paraphrase

    assert set(paraphrase.TEMPLATES) <= {"dev", "test"}
    source = Path(paraphrase.__file__).read_text(encoding="utf-8")
    assert "def _load_private_wording" in source
    assert paraphrase.make_cases("dev") and len(paraphrase.make_cases("dev")) == 114
