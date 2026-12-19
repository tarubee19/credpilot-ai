"""Tests run against a real PostgreSQL database named credpilot_test.

Uses CREDPILOT_TEST_DATABASE_URL when set (CI), otherwise the embedded server.
"""
import os
from datetime import date
from pathlib import Path

import pytest

# No test may spend live quota by accident, whatever .env says.
os.environ["CREDPILOT_LLM_PROVIDER"] = "mock"

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 19)
PASSWORD = "test-password-123"


def _test_database_url() -> str:
    if os.getenv("CREDPILOT_TEST_DATABASE_URL"):
        return os.environ["CREDPILOT_TEST_DATABASE_URL"]
    import pixeltable_pgserver
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    name = os.getenv("CREDPILOT_TEST_DB", "credpilot_test")  # distinct names allow parallel runs
    server = pixeltable_pgserver.get_server(str(ROOT / "var" / "pgdata"), cleanup_mode=None)
    url = make_url(server.get_uri()).set(drivername="postgresql+psycopg")
    engine = create_engine(url, isolation_level="AUTOCOMMIT")
    with engine.connect() as c:
        c.execute(text(f"drop database if exists {name} with (force)"))
        c.execute(text(f"create database {name}"))
    engine.dispose()
    return url.set(database=name).render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def seeded(tmp_path_factory):
    os.environ.update({
        "CREDPILOT_DATABASE_URL": _test_database_url(), "CREDPILOT_LLM_PROVIDER": "mock",
        "CREDPILOT_EMBEDDING_PROVIDER": "hash", "CREDPILOT_RERANKER": "lexical",
        "CREDPILOT_VAR_DIR": str(tmp_path_factory.mktemp("var")),
        "CREDPILOT_DEMO_PASSWORD": PASSWORD, "CREDPILOT_RATE_LIMIT_PER_MINUTE": "100000",
        "CREDPILOT_LOGIN_RATE_LIMIT_PER_MINUTE": "100000",
        "CREDPILOT_JWT_SECRET": "test-secret-" + "x" * 40,
    })
    from credpilot import db as database
    from credpilot.data import load
    from credpilot.models import Company, Organisation, User
    from sqlalchemy import select

    database.reset_caches()
    load.migrate()
    load.reset()
    load.seed()
    with database.session() as db:
        orgs = {o.name: o.id for o in db.scalars(select(Organisation))}
        users = {u.email: (u.org_id, u.id) for u in db.scalars(select(User))}
        companies = {c.name: c.id for c in db.scalars(select(Company))}
    return {"orgs": orgs, "users": users, "companies": companies}


@pytest.fixture(scope="session")
def ask(seeded):
    from credpilot.agents import service

    org, user = seeded["users"]["analyst@demo.local"]

    def run(question, **kw):
        kw.setdefault("today", TODAY)
        return service.run(org, user, question, **kw)

    return run


@pytest.fixture(scope="session")
def client(seeded):
    from credpilot.api import main
    from fastapi.testclient import TestClient

    with TestClient(main.app) as c:
        yield c


@pytest.fixture(scope="session")
def tokens(client):
    out = {}
    for email in ("admin@demo.local", "analyst@demo.local", "viewer@demo.local", "analyst@other.local"):
        main_hits = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        out[email.split("@")[0] if "demo" in email else "other"] = {
            "Authorization": f"Bearer {main_hits.json()['access_token']}"}
    return out
