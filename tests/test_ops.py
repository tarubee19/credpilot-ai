"""Upgrading a database that already holds data, and the operator commands."""
import pytest
from alembic import command
from alembic.config import Config
from credpilot import cli
from credpilot import db as database
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from tests.conftest import ROOT


@pytest.fixture
def empty_database(seeded, monkeypatch):
    """A second database on the same server, so the shared one is left alone."""
    base = make_url(database.database_url())
    name = f"{base.database}_ops"
    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f"drop database if exists {name} with (force)"))
        c.execute(text(f"create database {name}"))
    monkeypatch.setenv("CREDPILOT_DATABASE_URL", base.set(database=name).render_as_string(hide_password=False))
    database.reset_caches()
    yield name
    monkeypatch.undo()
    database.reset_caches()
    with admin.connect() as c:
        c.execute(text(f"drop database if exists {name} with (force)"))
    admin.dispose()


def _upgrade(revision: str) -> None:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(cfg, revision)


def test_upgrade_keeps_existing_rows(empty_database):
    _upgrade("0001")
    with database.get_engine().begin() as c:
        c.execute(text("insert into organisations(id, name) values (50, 'Kept Bank')"))
        c.execute(text("insert into users(org_id, email, password_hash, role, active) "
                       "values (50, 'kept@x.local', 'h', 'viewer', true)"))
    _upgrade("head")
    with database.get_engine().connect() as c:
        row = c.execute(text("select email, token_version, failed_logins, locked_until from users")).one()
    assert tuple(row) == ("kept@x.local", 0, 0, None)


def test_create_first_admin_and_restore_roles(empty_database, monkeypatch, capsys):
    monkeypatch.setenv("CREDPILOT_ADMIN_PASSWORD", "operator-chosen-pass-1")
    assert cli.main(["create-admin", "--org", "New Bank", "--email", "Boss@new.local"]) == 0
    assert cli.main(["create-admin", "--org", "New Bank", "--email", "boss@new.local"]) == 1  # duplicate
    assert cli.main(["ensure-roles"]) == 0
    out = capsys.readouterr()
    assert "operator-chosen-pass-1" not in out.out + out.err
    with database.get_engine().connect() as c:
        assert c.execute(text("select email, role from users")).one() == ("boss@new.local", "admin")
