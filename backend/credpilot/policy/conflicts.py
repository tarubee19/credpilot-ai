"""Detect disagreements between sources. Report them; never silently pick one."""
import re
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..finance.calc import to_decimal
from ..models import Chunk, Document, DocumentVersion

FIGURE = re.compile(r"Fiscal year (20\d\d) (revenue|net income|total debt|total equity):\s*(-?[\d,]+(?:\.\d+)?)",
                    re.IGNORECASE)
TOLERANCE = Decimal("0.005")


def _item(kind: str, severity: str, message: str, **detail) -> dict:
    return {"type": kind, "severity": severity, "message": message, "detail": detail}


# Table and OCR figures below this confidence are not compared; they are only shown for review.
MIN_TABLE_CONFIDENCE = 0.90


def _stated_figures(chunks, hidden: set[int]):
    """(version, document, year, line item, value, chunk id, how it was read)."""
    versions: dict[int, tuple[DocumentVersion, Document, int]] = {}
    for chunk, version, document in chunks:
        if document.id in hidden:
            continue
        versions.setdefault(version.id, (version, document, chunk.id))
        for year, label, raw in FIGURE.findall(chunk.text):
            yield (version, document, int(year), label.lower().replace(" ", "_"),
                   Decimal(raw.replace(",", "")), chunk.id, "text")
    for version, document, first_chunk in versions.values():
        for f in (version.extraction or {}).get("figures", []):
            if f["unit"] == "millions" and f["confidence"] >= MIN_TABLE_CONFIDENCE:
                page_chunk = next((c.id for c, v, _ in chunks
                                   if v.id == version.id and c.page == f["page"]), first_chunk)
                how = "scanned table" if f["method"] == "ocr" else "table"
                yield version, document, f["fiscal_year"], f["line_item"], Decimal(f["value"]), page_chunk, how


def figure_conflicts(db: Session, org_id: int, company_id: int, statements: list[dict],
                     hidden_documents: list[int] | None = None) -> list[dict]:
    current = {s["fiscal_year"]: s for s in statements if s["is_current"]}
    rows = db.execute(
        select(Chunk, DocumentVersion, Document).join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .where(Chunk.org_id == org_id, Document.company_id == company_id,
               DocumentVersion.approval_status == "approved")).all()
    out, seen = [], set()
    for version, document, year, column, stated, chunk_id, how in _stated_figures(
            rows, set(hidden_documents or [])):
        record = to_decimal(current.get(year, {}).get(column))
        if record is None or (version.id, year, column) in seen:
            continue
        seen.add((version.id, year, column))
        if abs(stated - record) > max(abs(record) * TOLERANCE, Decimal("0.01")):
            label = column.replace("_", " ")
            note = "" if how == "text" else f" The figure was read from a {how}; check the original."
            out.append(_item(
                "figure_mismatch", "high",
                f"{document.title} states FY{year} {label} of {stated:,.3f} million; the system "
                f"of record holds {record:,.3f} million. Calculations use the system of record.{note}",
                metric=column, fiscal_year=year, document_value=str(stated),
                record_value=str(record), chunk_id=chunk_id))
    return out


def statement_issues(statements: list[dict]) -> list[dict]:
    out = []
    current = sorted((s for s in statements if s["is_current"]), key=lambda s: s["fiscal_year"])
    years = [s["fiscal_year"] for s in current]
    if years:
        missing = [y for y in range(years[0], years[-1] + 1) if y not in years]
        if missing:
            out.append(_item("missing_period", "high",
                             f"No statement for FY{', FY'.join(map(str, missing))}.", years=missing))
    for s in current:
        if s["is_restatement"]:
            original = next((o for o in statements if o["fiscal_year"] == s["fiscal_year"]
                             and not o["is_current"]), None)
            changed = {} if original is None else {
                k: [str(original[k]), str(s[k])] for k in ("revenue", "net_income")
                if to_decimal(original[k]) != to_decimal(s[k])}
            out.append(_item("restatement", "medium",
                             f"FY{s['fiscal_year']} was restated; version {s['statement_version']} "
                             "(restated) is used.", fiscal_year=s["fiscal_year"], changed=changed))
        a, l, e = (to_decimal(s[k]) for k in ("total_assets", "total_liabilities", "total_equity"))
        if a is not None and l is not None and e is not None and abs(a - l - e) > max(abs(a) * TOLERANCE, Decimal("0.01")):
            out.append(_item("balance_sheet_imbalance", "high",
                             f"FY{s['fiscal_year']} assets do not equal liabilities plus equity.",
                             fiscal_year=s["fiscal_year"]))
    if len({(s["currency"], s["unit"]) for s in current}) > 1:
        out.append(_item("mixed_units", "high", "Statements use different currencies or units."))
    return out


def policy_conflicts(resolved: dict) -> list[dict]:
    out = []
    for rule in resolved["rules"]:
        for guide in resolved["guidance"]:
            if (guide["metric"], guide["industry"]) != (rule["metric"], rule["industry"]):
                continue
            if Decimal(guide["threshold"]) != Decimal(rule["threshold"]):
                out.append(_item(
                    "threshold_conflict", "medium",
                    f"{rule['title']} {rule['version']} sets {rule['metric']} at {rule['threshold']} but "
                    f"{guide['title']} {guide['version']} sets {guide['threshold']}. The lending policy "
                    "takes precedence; the difference is unresolved.",
                    metric=rule["metric"], policy=rule["threshold"], guidance=guide["threshold"]))
    for issue in resolved["issues"]:
        out.append(_item("overlapping_versions", "high", issue))
    for v in resolved["not_applied"]:
        if v["why"] == "not approved":
            out.append(_item("unapproved_version", "info",
                             f"{v['title']} {v['version']} exists but is not approved, so it was not applied.",
                             version_id=v["version_id"]))
    return out
