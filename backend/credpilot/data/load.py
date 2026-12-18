"""Seed the database with the synthetic environment."""
import os
import secrets

from alembic import command
from alembic.config import Config
from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import func, select, text

from .. import db as database
from ..config import ROOT, get_settings
from ..documents.ingest import ingest
from ..models import Company, CreditAssessment, FinancialStatement, Loan, Organisation, User
from ..security import hash_password
from . import render, synthetic

ORGS = {"demo": "Demo Bank", "other": "Other Bank"}


def migrate() -> None:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(cfg, "head")
    # LangGraph's checkpoint tables. setup() builds indexes CONCURRENTLY, which would deadlock
    # against an open request transaction, so it belongs here and never in a request.
    with PostgresSaver.from_conn_string(database.libpq_url()) as saver:
        saver.setup()


def demo_password() -> str:
    """From CREDPILOT_DEMO_PASSWORD, else generated once into var/ (git-ignored)."""
    if os.getenv("CREDPILOT_DEMO_PASSWORD"):
        return os.environ["CREDPILOT_DEMO_PASSWORD"]
    path = get_settings().var_dir / "demo_password.txt"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_urlsafe(12))
    return path.read_text().strip()


def reset() -> None:
    with database.get_engine().begin() as c:
        c.execute(text("truncate organisations restart identity cascade"))


def seed(documents: bool = True) -> dict:
    migrate()
    counts = {"companies": 0, "statements": 0, "documents": 0}
    records = synthetic.company_records()
    with database.session() as db:
        if db.scalar(select(func.count()).select_from(Organisation)):
            return {"skipped": "database already seeded (use --reset)"}
        password = hash_password(demo_password())
        orgs = {key: Organisation(name=name) for key, name in ORGS.items()}
        db.add_all(orgs.values())
        db.flush()
        for role in ("admin", "analyst", "viewer"):
            db.add(User(org_id=orgs["demo"].id, email=f"{role}@demo.local", password_hash=password,
                        role=role))
        db.add(User(org_id=orgs["other"].id, email="analyst@other.local", password_hash=password,
                    role="analyst"))
        ids: dict[str, int] = {}
        for rec in records:
            org_id = orgs[rec["org"]].id
            company = Company(org_id=org_id, name=rec["name"], industry=rec["industry"],
                              ticker=rec["ticker"], description=rec["description"], is_synthetic=True)
            db.add(company)
            db.flush()
            ids[rec["name"]] = company.id
            counts["companies"] += 1
            for s in rec["statements"]:
                db.add(FinancialStatement(org_id=org_id, company_id=company.id, source_type="synthetic",
                                          source_ref=f"generator seed {synthetic.SEED}", **s))
                counts["statements"] += 1
            for loan in rec["loans"]:
                db.add(Loan(org_id=org_id, company_id=company.id, **loan))
            for a in rec["assessments"]:
                db.add(CreditAssessment(org_id=org_id, company_id=company.id, **a))
        db.commit()
        org_ids = {k: o.id for k, o in orgs.items()}

    if documents:
        for key, org_id in org_ids.items():
            with database.session() as db:
                versions: dict[tuple[str, str], int] = {}
                for d in render.document_set(records, key):
                    prior = versions.get((d["key"], d["supersedes"])) if d["supersedes"] else None
                    version, created = ingest(
                        db, org_id=org_id, filename=d["filename"], data=d["data"], title=d["title"],
                        doc_key=d["key"], doc_type=d["type"], version_label=d["version"],
                        company_id=ids.get(d["company"]), effective_from=d["from"], effective_to=d["to"],
                        publication_date=d["published"], approval_date=d["approved"],
                        approval_status=d["status"], supersedes_id=prior, source="synthetic-generator")
                    versions[(d["key"], d["version"])] = version.id
                    counts["documents"] += created
                db.commit()
    for org_id in org_ids.values():
        database.ensure_reader_role(org_id)
    return counts
