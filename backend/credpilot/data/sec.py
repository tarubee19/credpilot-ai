"""Import real company facts from SEC EDGAR (public domain, fair-access rules apply).

SEC asks automated clients to identify themselves with a contact address in the
User-Agent: set CREDPILOT_SEC_USER_AGENT to one you are happy to send.
API: https://www.sec.gov/search-filings/edgar-application-programming-interfaces
"""
import json
import time
from datetime import date
from pathlib import Path

import httpx
from sqlalchemy import delete, select

from .. import db as database
from ..config import ROOT, get_settings
from ..db import LINE_ITEMS
from ..models import Company, FinancialStatement, SecFact

URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
MILLION = 1_000_000

# First tag with a value wins. Instant tags are balance-sheet values.
TAGS: dict[str, list[str]] = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"],
    "cost_of_goods_sold": ["CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold"],
    "gross_profit": ["GrossProfit"],
    "operating_expenses": ["OperatingExpenses"],
    "operating_income": ["OperatingIncomeLoss"],
    "interest_expense": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "cash_and_equivalents": ["CashAndCashEquivalentsAtCarryingValue"],
    "accounts_receivable": ["AccountsReceivableNetCurrent"],
    "inventory": ["InventoryNet"],
    "current_assets": ["AssetsCurrent"],
    "total_assets": ["Assets"],
    "accounts_payable": ["AccountsPayableCurrent"],
    "current_liabilities": ["LiabilitiesCurrent"],
    "total_liabilities": ["Liabilities"],
    "total_equity": ["StockholdersEquity",
                     "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities"],
    "capital_expenditure": ["PaymentsToAcquirePropertyPlantAndEquipment"],
    "investing_cash_flow": ["NetCashProvidedByUsedInInvestingActivities"],
    "financing_cash_flow": ["NetCashProvidedByUsedInFinancingActivities"],
}
# total_debt is a sum of components; it stays empty unless at least one is reported.
DEBT_PARTS = [["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"],
              ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"],
              ["ShortTermBorrowings", "CommercialPaper"]]


class SecError(RuntimeError):
    pass


def fetch(cik: int, cache: Path | None = None) -> dict:
    cache = cache or ROOT / "data" / "raw" / "sec"
    path = cache / f"CIK{cik:010d}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    response = httpx.get(URL.format(cik=cik), timeout=60,
                         headers={"User-Agent": get_settings().sec_user_agent})
    if response.status_code != 200:
        raise SecError(f"SEC returned HTTP {response.status_code} for CIK {cik}. SEC expects "
                       "CREDPILOT_SEC_USER_AGENT to include a contact address.")
    cache.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)
    time.sleep(0.2)  # stay well under the 10 requests/second fair-access limit
    return response.json()


def annual_values(facts: dict, tag: str) -> dict[date, dict]:
    """period end -> latest-filed 10-K USD fact (a full year, or a balance-sheet instant)."""
    entries = facts.get("facts", {}).get("us-gaap", {}).get(tag, {}).get("units", {}).get("USD", [])
    out: dict[date, dict] = {}
    for e in entries:
        if not str(e.get("form", "")).startswith("10-K"):
            continue
        end = date.fromisoformat(e["end"])
        if "start" in e and not 340 <= (end - date.fromisoformat(e["start"])).days <= 380:
            continue
        if end not in out or e["filed"] > out[end]["filed"]:
            out[end] = {**e, "tag": tag}
    return out


def normalise(facts: dict, years: int = 5) -> list[dict]:
    """One row per fiscal year end, in USD millions, with the source facts attached."""
    series = {tag: annual_values(facts, tag)
              for tags in [*TAGS.values(), *DEBT_PARTS] for tag in tags}
    ends = sorted({d for tags in (TAGS["revenue"], TAGS["total_assets"]) for t in tags for d in series[t]})
    # Keep only dates that are fiscal year ends (they carry a full-year duration fact).
    year_ends = sorted({d for t in TAGS["net_income"] for d in series[t]} & set(ends))[-years:]
    rows = []
    for end in year_ends:
        row: dict = {k: None for k in LINE_ITEMS}
        used: list[dict] = []
        for column, tags in TAGS.items():
            fact = next((series[t][end] for t in tags if end in series[t]), None)
            if fact:
                row[column] = round(fact["val"] / MILLION, 3)
                used.append(fact)
        debt = []
        for tags in DEBT_PARTS:
            fact = next((series[t][end] for t in tags if end in series[t]), None)
            if fact:
                debt.append(fact)
        if debt:
            row["total_debt"] = round(sum(f["val"] for f in debt) / MILLION, 3)
            used += debt
        # The fiscal year is labelled by the calendar year holding most of the period.
        row["fiscal_year"] = end.year if end.month > 5 else end.year - 1
        row["period_end"] = end
        row["filed_date"] = max(date.fromisoformat(f["filed"]) for f in used)
        row["facts"] = used
        rows.append(row)
    return rows


def import_company(org_id: int, cik: int, industry: str = "Unclassified", years: int = 5) -> dict:
    facts = fetch(cik)
    rows = normalise(facts, years)
    if not rows:
        raise SecError(f"no annual US-GAAP data found for CIK {cik}")
    name = facts.get("entityName", f"CIK {cik}")
    with database.session() as db:
        company = db.scalar(select(Company).where(Company.org_id == org_id, Company.cik == str(cik)))
        if company is None:
            company = Company(org_id=org_id, name=name, cik=str(cik), industry=industry,
                              is_synthetic=False, description="Imported from SEC EDGAR Company Facts.")
            db.add(company)
            db.flush()
        db.execute(delete(FinancialStatement).where(FinancialStatement.company_id == company.id))
        db.execute(delete(SecFact).where(SecFact.company_id == company.id))
        for row in rows:
            used = row.pop("facts")
            accession = used[0]["accn"]
            db.add(FinancialStatement(org_id=org_id, company_id=company.id, source_type="sec",
                                      source_ref=f"SEC CIK {cik} accession {accession}", **row))
            for f in used:
                db.add(SecFact(org_id=org_id, company_id=company.id, tag=f["tag"], unit="USD", value=f["val"],
                               fiscal_year=row["fiscal_year"], end_date=row["period_end"],
                               start_date=date.fromisoformat(f["start"]) if "start" in f else None,
                               filed=date.fromisoformat(f["filed"]), form=f["form"], accession=f["accn"]))
        db.commit()
    return {"company": name, "years": [r["fiscal_year"] for r in rows]}
