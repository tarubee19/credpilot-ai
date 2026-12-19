"""Load the evaluation world into its own database (dropped and re-created)."""
import os
from pathlib import Path

import world

ROOT = Path(__file__).resolve().parents[2]


def prepare(db_name: str = "credpilot_indep") -> dict:
    """Returns {org_id, user_id, companies: {name: id}} for the demo organisation."""
    if not os.getenv("CREDPILOT_DATABASE_URL"):
        import pixeltable_pgserver
        from sqlalchemy import create_engine, text
        from sqlalchemy.engine import make_url

        server = pixeltable_pgserver.get_server(str(ROOT / "var" / "pgdata"), cleanup_mode=None)
        url = make_url(server.get_uri()).set(drivername="postgresql+psycopg")
        engine = create_engine(url, isolation_level="AUTOCOMMIT")
        with engine.connect() as c:
            c.execute(text(f"drop database if exists {db_name} with (force)"))
            c.execute(text(f"create database {db_name}"))
        engine.dispose()
        os.environ["CREDPILOT_DATABASE_URL"] = url.set(database=db_name).render_as_string(hide_password=False)

    from credpilot import db as database
    from credpilot.data import load
    from credpilot.documents.ingest import ingest
    from credpilot.models import (
        Company,
        CreditAssessment,
        FinancialStatement,
        Loan,
        Organisation,
        User,
    )
    from credpilot.security import hash_password
    from sqlalchemy import func, select

    load.migrate()
    records = world.companies()
    with database.session() as db:
        if db.scalar(select(func.count()).select_from(Organisation)):
            raise RuntimeError("the evaluation database must be empty")
        orgs = {k: Organisation(name=n) for k, n in load.ORGS.items()}
        db.add_all(orgs.values())
        db.flush()
        user = User(org_id=orgs["demo"].id, email="analyst@demo.local",
                    password_hash=hash_password("evaluation-only"), role="analyst")
        db.add(user)
        ids = {}
        for rec in records:
            org_id = orgs[rec["org"]].id
            company = Company(org_id=org_id, name=rec["name"], industry=rec["industry"], ticker=rec["ticker"],
                              description=rec["description"], is_synthetic=True)
            db.add(company)
            db.flush()
            ids[rec["name"]] = company.id
            db.add_all(FinancialStatement(org_id=org_id, company_id=company.id, source_type="synthetic",
                                          source_ref=f"evaluation world seed {world.SEED}", **s)
                       for s in rec["statements"])
            db.add_all(Loan(org_id=org_id, company_id=company.id, **x) for x in rec["loans"])
            db.add_all(CreditAssessment(org_id=org_id, company_id=company.id, **x) for x in rec["assessments"])
        db.commit()
        org_ids = {k: o.id for k, o in orgs.items()}
        user_id = user.id

    for key, org_id in org_ids.items():
        with database.session() as db:
            versions = {}
            for d in world.documents(records, key):
                prior = versions.get((d["key"], d["supersedes"])) if d["supersedes"] else None
                version, _ = ingest(
                    db, org_id=org_id, filename=f"{d['key']}-{d['version']}.pdf", data=d["data"],
                    title=d["title"], doc_key=d["key"], doc_type=d["type"], version_label=d["version"],
                    company_id=ids.get(d["company"]), effective_from=d["from"], effective_to=d["to"],
                    publication_date=d["approved"], approval_date=d["approved"], approval_status=d["status"],
                    supersedes_id=prior, source="evaluation-world")
                versions[(d["key"], d["version"])] = version.id
            db.commit()
    for org_id in org_ids.values():
        database.ensure_reader_role(org_id)
    return {"org_id": org_ids["demo"], "user_id": user_id,
            "companies": {r["name"]: ids[r["name"]] for r in records if r["org"] == "demo"}}
