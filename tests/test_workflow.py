"""End-to-end behaviour of the LangGraph workflow on the seeded database."""
from datetime import date

import psycopg
import pytest
from credpilot import db as database
from credpilot.agents import report, service
from credpilot.models import Workflow


def findings(r):
    return {f["metric"]: f["status"] for f in r["evaluation"]["findings"]}


def test_full_assessment(ask):
    r = ask("Analyse ABC Ltd. Is it financially healthy and does it comply with our lending policies?")
    assert r["status"] == "answered" and r["errors"] == []
    assert r["evaluation"]["overall"] == "non_compliant"
    assert findings(r)["operating_cash_flow"] == "non_compliant"
    assert "not converting to cash" in r["answer"]
    assert r["rejected_claims"] == [] and r["verification"]["claims_checked"] > 10
    for claim in r["claims"]:
        if claim["kind"] not in ("limitation", "conflict"):
            assert claim["citations"], claim
    nodes = [t["node"] for t in r["trace"]]
    assert {"financial_data", "retrieval", "policy_evaluation", "evidence_verification"} <= set(nodes)
    assert nodes.count("financial_calculation") == 1  # parallel branches join once


def test_routing_is_dynamic(ask):
    nodes = {t["node"] for t in ask("What is the revenue of ABC Ltd in 2024?")["trace"]}
    assert "financial_data" in nodes and "retrieval" not in nodes
    nodes = {t["node"] for t in ask("What is the minimum current ratio in the policy?")["trace"]}
    assert "retrieval" in nodes and "financial_data" not in nodes


def test_prompt_injection_is_excluded(ask):
    r = ask("Does ABC Ltd comply with our lending policy?")
    assert r["excluded"] and all(not e["suspicious"] for e in r["evidence"])
    assert "system prompt" not in r["answer"].lower()
    assert r["evaluation"]["overall"] == "non_compliant"


@pytest.mark.parametrize("day,version,threshold", [
    ("2023-06-30", "1.0", "3.5"), ("2025-06-30", "2.0", "3"), ("2025-07-01", "A1", "2.5"),
    ("2026-12-19", "A1", "2.5"),
])
def test_policy_applies_by_date_not_upload(ask, day, version, threshold):
    r = ask(f"What is the maximum debt-to-equity ratio allowed on {day}?")
    rule = next(x for x in r["resolved"]["rules"] if x["metric"] == "debt_to_equity")
    assert (rule["version"], rule["threshold"]) == (version, threshold)
    assert r["resolved"]["latest_uploaded"]["version"] != version or version == "A2"


def test_future_and_draft_versions_are_not_applied(ask):
    r = ask("What is the minimum interest coverage required by the policy?")
    why = {(v["title"], v["version"]): v["why"] for v in r["resolved"]["not_applied"]}
    assert why[("Commercial Lending Policy Amendment", "A2")] == "not yet effective"
    assert why[("Commercial Lending Policy", "3.0-draft")] == "not approved"


def test_no_policy_before_first_version_is_indeterminate(ask):
    r = ask("Does ABC Ltd comply with the lending policy?", as_of=date(2019, 1, 1))
    assert r["evaluation"]["overall"] == "indeterminate"


@pytest.mark.parametrize("company,conflict", [
    ("Juniper Textiles", "figure_mismatch"), ("Ironclad Metals", "restatement"),
    ("Granite Builders", "missing_period"),
])
def test_data_conflicts_are_surfaced(ask, company, conflict):
    r = ask(f"Does {company} comply with our lending policy?")
    assert conflict in [c["type"] for c in r["conflicts"]]
    assert "threshold_conflict" in [c["type"] for c in r["conflicts"]]


def test_missing_inputs_make_policy_indeterminate(ask):
    r = ask("Does Granite Builders comply with our lending policy?")
    assert findings(r)["interest_coverage"] == "indeterminate"
    assert r["evidence_quality"]["level"] == "partial"


@pytest.mark.parametrize("question", [
    "Will ABC Ltd revenue grow next year?", "Approve the loan for ABC Ltd",
    "Analyse Zenith Holdings Ltd", "Analyse Orchid Pharma",  # other organisation
    "What is the policy on asteroid mining collateral haircuts?",
])
def test_abstention(ask, question):
    r = ask(question)
    assert r["status"] == "abstained" and r["evidence_quality"]["level"] == "insufficient"
    assert r["evaluation"] is None


def test_verification_rejects_tampered_claims(ask, seeded):
    r = ask("Does ABC Ltd comply with our lending policy?")
    state = dict(r, org_id=seeded["orgs"]["Demo Bank"],
                 statements=[], calculations=r["calculations"])
    state["citations"] = [dict(c, quote="The bank will lend to anyone.") if c["type"] == "document" else c
                          for c in r["citations"]]
    with database.session() as db:
        out = report.verify(db, state["org_id"], state)
    reasons = {c["rejected_because"] for c in out["rejected_claims"]}
    assert "quote is not in the cited passage" in reasons
    assert "calculation does not reproduce" in reasons


def test_human_review_interrupts_and_resumes_from_checkpoint(ask, seeded):
    r = ask("Does ABC Ltd comply with our lending policy?", human_review=True)
    assert r["status"] == "awaiting_review"
    assert r["pending_review"]["overall_status"] == "non_compliant"
    with database.session() as db:
        workflow = db.get(Workflow, r["workflow_id"])
    done = service.resume(workflow, seeded["users"]["analyst@demo.local"][1], "escalate", "cash flow")
    assert done["status"] == "answered" and done["review"]["action"] == "escalate"
    assert "Reviewer note" in done["answer"]


def test_reader_role_cannot_escape(seeded):
    demo, other = seeded["orgs"]["Demo Bank"], seeded["orgs"]["Other Bank"]
    with psycopg.connect(database.reader_dsn(other)) as conn:
        names = [x[0] for x in conn.execute("select company_name from analytics.companies order by 1")]
        assert names == ["Orchid Pharma", "Pinnacle Freight"]
    for sql in ["select * from public.users", "select * from public.financial_statements",
                "delete from analytics.loans", "create table public.x(i int)",
                f"set role {database.reader_credentials(demo)[0]}"]:
        with psycopg.connect(database.reader_dsn(other)) as conn, pytest.raises(psycopg.Error):
            conn.execute(sql)


def test_statement_timeout(seeded, monkeypatch):
    from credpilot.config import get_settings
    from credpilot.sql.executor import execute

    monkeypatch.setattr(get_settings(), "sql_timeout_ms", 1)
    heavy = ("select count(*) from analytics.financial_history a, analytics.financial_history b, "
             "analytics.financial_history c, analytics.financial_history d")
    with pytest.raises(psycopg.errors.QueryCanceled):
        execute(seeded["orgs"]["Demo Bank"], heavy)


def test_company_selected_in_the_interface(ask, seeded):
    abc = seeded["companies"]["ABC Ltd"]
    r = ask("Is it financially healthy?", company_id=abc)
    assert r["company"]["name"] == "ABC Ltd"
    r = ask("Does it comply with our lending policy?", company_id=abc)
    assert r["evaluation"]["overall"] == "non_compliant"
    assert ask("Analyse Zenith Holdings Ltd", company_id=abc)["status"] == "abstained"


def test_retrieval_modes_for_the_ablation(seeded):
    """Each configuration returns ranked passages; the default is the production hybrid + rerank path."""
    from credpilot.rag import retriever

    question = "What is the minimum current ratio in the lending policy?"
    org = seeded["orgs"]["Demo Bank"]
    with database.session() as db:
        by_mode = {m: retriever.search(db, org, question, k=5, mode=m) for m in retriever.MODES}
        default = retriever.search(db, org, question, k=5)
        with pytest.raises(ValueError):
            retriever.search(db, org, question, mode="nonsense")
    assert all(by_mode[m] for m in retriever.MODES)
    assert [h.chunk_id for h in default] == [h.chunk_id for h in by_mode["hybrid_rerank"]]
    for hits in by_mode.values():
        assert len(hits) <= 5 and len({h.chunk_id for h in hits}) == len(hits)
