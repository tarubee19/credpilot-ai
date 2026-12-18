"""Which policy applied on a given date. Upload order never decides authority."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Document, DocumentVersion, PolicyRule


def _label(v: DocumentVersion) -> dict:
    iso = lambda d: d.isoformat() if d else None  # noqa: E731
    return {"version_id": v.id, "doc_key": v.document.doc_key, "doc_type": v.document.doc_type,
            "title": v.document.title, "version": v.version_label, "status": v.approval_status,
            "effective_from": iso(v.effective_from), "effective_to": iso(v.effective_to),
            "publication_date": iso(v.publication_date), "approval_date": iso(v.approval_date),
            "upload_date": v.upload_date.isoformat()}


def covers(v: DocumentVersion, day: date) -> bool:
    return ((v.effective_from is None or v.effective_from <= day)
            and (v.effective_to is None or v.effective_to >= day))


def versions(db: Session, org_id: int, doc_type: str) -> list[DocumentVersion]:
    return list(db.scalars(
        select(DocumentVersion).join(Document)
        .where(DocumentVersion.org_id == org_id, Document.doc_type == doc_type)
        .order_by(Document.doc_key, DocumentVersion.effective_from, DocumentVersion.id)))


def applicable_base(items: list[DocumentVersion], day: date) -> tuple[list[DocumentVersion], list[str]]:
    """Per document family: the approved version in force on `day`."""
    chosen, issues = [], []
    for key in sorted({v.document.doc_key for v in items}):
        live = [v for v in items if v.document.doc_key == key and v.approval_status == "approved"
                and covers(v, day)]
        superseded = {v.supersedes_id for v in live}
        live = [v for v in live if v.id not in superseded]
        if not live:
            continue
        newest = max(v.effective_from or date.min for v in live)
        top = [v for v in live if (v.effective_from or date.min) == newest]
        if len(live) > 1:
            issues.append(f"{key}: versions {', '.join(sorted(v.version_label for v in live))} all cover "
                          f"{day.isoformat()} without a supersedes link"
                          + ("" if len(top) > 1 else f"; {top[0].version_label} has the later start"))
        chosen.append(max(top, key=lambda v: (v.approval_date or date.min, v.id)))
    return chosen, issues


def resolve(db: Session, org_id: int, day: date) -> dict:
    """Effective rule set on `day`, with provenance and everything that was passed over."""
    base_items = versions(db, org_id, "lending_policy")
    base, issues = applicable_base(base_items, day)
    amendments = []
    if base:
        start = max(v.effective_from or date.min for v in base)
        amendments = [v for v in versions(db, org_id, "policy_amendment")
                      if v.approval_status == "approved" and covers(v, day)
                      and (v.effective_from or date.min) >= start]
        amendments.sort(key=lambda v: (v.effective_from or date.min, v.id))
    guidelines, more = applicable_base(versions(db, org_id, "risk_guideline"), day)
    issues += more

    def rules_of(v: DocumentVersion) -> list[PolicyRule]:
        return list(db.scalars(select(PolicyRule).where(PolicyRule.version_id == v.id)
                               .order_by(PolicyRule.id)))

    def pack(r: PolicyRule, v: DocumentVersion) -> dict:
        return {"metric": r.metric, "operator": r.operator, "threshold": f"{r.threshold.normalize():f}",
                "severity": r.severity, "industry": r.industry, "quote": r.quote,
                "chunk_id": r.chunk_id, **_label(v)}

    rules: dict[tuple, dict] = {}
    overridden: list[dict] = []
    for v in [*base, *amendments]:
        for r in rules_of(v):
            key = (r.metric, r.industry)
            if key in rules:
                overridden.append({**rules[key], "overridden_by": v.version_label})
            rules[key] = pack(r, v)
    guidance = [pack(r, v) for v in guidelines for r in rules_of(v)]

    everything = [*base_items, *versions(db, org_id, "policy_amendment")]
    approved = [v for v in everything if v.approval_status == "approved"]
    latest = lambda items, key: _label(max(items, key=key)) if items else None  # noqa: E731
    used = {v.id for v in [*base, *amendments]}
    return {
        "as_of": day.isoformat(),
        "rules": list(rules.values()),
        "guidance": guidance,
        "overridden": overridden,
        "applied_versions": [_label(v) for v in [*base, *amendments]],
        "latest_uploaded": latest(everything, lambda v: (v.upload_date, v.id)),
        "latest_published": latest([v for v in everything if v.publication_date],
                                   lambda v: (v.publication_date, v.id)),
        "latest_approved": latest([v for v in approved if v.approval_date],
                                  lambda v: (v.approval_date, v.id)),
        "not_applied": [
            {**_label(v), "why": ("not approved" if v.approval_status != "approved"
                                  else "not yet effective" if v.effective_from and v.effective_from > day
                                  else "no longer in force")}
            for v in everything if v.id not in used],
        "issues": issues,
    }
