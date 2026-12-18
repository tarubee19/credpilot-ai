"""Engine, sessions, the read-only analytics views and per-organisation reader roles."""
import hashlib
import hmac
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings


@lru_cache
def database_url() -> str:
    """SQLAlchemy URL. Starts the embedded server when no URL is configured."""
    s = get_settings()
    if s.database_url:
        url = make_url(s.database_url)
        return url.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)
    import pixeltable_pgserver  # optional dependency, development only

    s.var_dir.mkdir(parents=True, exist_ok=True)
    server = pixeltable_pgserver.get_server(str(s.var_dir / "pgdata"), cleanup_mode=None)
    name = "credpilot"
    admin = create_engine(make_url(server.get_uri()).set(drivername="postgresql+psycopg"),
                          isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        if not c.execute(text("select 1 from pg_database where datname=:n"), {"n": name}).first():
            c.execute(text(f"create database {name}"))
    admin.dispose()
    return (make_url(server.get_uri()).set(drivername="postgresql+psycopg", database=name)
            .render_as_string(hide_password=False))


def libpq_url(url: URL | str | None = None) -> str:
    """Plain postgresql:// form for psycopg."""
    u = make_url(url or database_url()).set(drivername="postgresql")
    return u.render_as_string(hide_password=False)


@lru_cache
def get_engine():
    return create_engine(database_url(), pool_pre_ping=True, pool_size=10, max_overflow=10)


@lru_cache
def _factory():
    return sessionmaker(get_engine(), expire_on_commit=False)


def session() -> Session:
    return _factory()()


def reset_caches() -> None:
    if get_engine.cache_info().currsize:
        get_engine().dispose()
    for fn in (get_engine, _factory, database_url, get_settings):
        fn.cache_clear()


# --- read-only analytics surface used by Text-to-SQL ---------------------------------
# Views filter on the *connected role*, which a query cannot change, so organisation
# isolation holds even if the SQL validator were bypassed.
_ORG = "(select org_id from public.role_orgs where role_name = current_user)"

LINE_ITEMS = [
    "revenue", "cost_of_goods_sold", "gross_profit", "operating_expenses", "operating_income",
    "interest_expense", "net_income", "cash_and_equivalents", "accounts_receivable", "inventory",
    "current_assets", "total_assets", "accounts_payable", "current_liabilities", "total_debt",
    "total_liabilities", "total_equity", "operating_cash_flow", "capital_expenditure",
    "investing_cash_flow", "financing_cash_flow",
]
_cols = ", ".join(f"f.{c}" for c in LINE_ITEMS)

VIEWS = {
    "companies": f"""select id as company_id, name as company_name, industry, ticker, is_synthetic
        from public.companies where org_id = {_ORG}""",
    "financials": f"""select f.company_id, c.name as company_name, c.industry, f.fiscal_year,
        f.period_end, f.currency, f.unit, f.statement_version, f.is_restatement, {_cols}
        from public.financial_statements f join public.companies c on c.id = f.company_id
        where f.org_id = {_ORG} and f.is_current""",
    "financial_history": f"""select f.company_id, c.name as company_name, f.fiscal_year,
        f.statement_version, f.is_current, f.is_restatement, f.filed_date, f.currency, f.unit, {_cols}
        from public.financial_statements f join public.companies c on c.id = f.company_id
        where f.org_id = {_ORG}""",
    "loans": f"""select l.id as loan_id, l.company_id, c.name as company_name, l.loan_type,
        l.principal, l.outstanding, l.currency, l.unit, l.interest_rate, l.start_date,
        l.maturity_date, l.status
        from public.loans l join public.companies c on c.id = l.company_id where l.org_id = {_ORG}""",
    "credit_assessments": f"""select a.id as assessment_id, a.company_id, c.name as company_name,
        a.assessment_date, a.rating, a.outcome, a.note
        from public.credit_assessments a join public.companies c on c.id = a.company_id
        where a.org_id = {_ORG}""",
}


def install_views(conn) -> None:
    conn.execute(text("create schema if not exists analytics"))
    for name, body in VIEWS.items():
        conn.execute(text(f"drop view if exists analytics.{name}"))
        conn.execute(text(f"create view analytics.{name} with (security_barrier) as {body}"))


def reader_credentials(org_id: int) -> tuple[str, str]:
    db = make_url(database_url()).database
    role = f"cp_reader_{db}_{int(org_id)}"
    password = hmac.new(get_settings().secret.encode(), role.encode(), hashlib.sha256).hexdigest()
    return role, password


def ensure_reader_role(org_id: int) -> None:
    """Create (or re-password) the SELECT-only login role bound to one organisation."""
    role, password = reader_credentials(org_id)  # generated, identifier-safe values
    with get_engine().begin() as c:
        exists = c.execute(text("select 1 from pg_roles where rolname=:r"), {"r": role}).first()
        verb = "alter" if exists else "create"
        c.exec_driver_sql(
            f"{verb} role {role} with login password '{password}' nosuperuser nocreatedb nocreaterole noinherit")
        c.exec_driver_sql(f"alter role {role} set default_transaction_read_only = on")
        c.exec_driver_sql(f"alter role {role} set statement_timeout = {int(get_settings().sql_timeout_ms)}")
        c.exec_driver_sql(f"alter role {role} connection limit 10")
        c.exec_driver_sql(f"grant usage on schema analytics to {role}")
        c.exec_driver_sql(f"grant select on all tables in schema analytics to {role}")
        c.execute(text("insert into public.role_orgs(role_name, org_id) values (:r, :o) "
                       "on conflict (role_name) do update set org_id = excluded.org_id"),
                  {"r": role, "o": org_id})


def reader_dsn(org_id: int) -> str:
    role, password = reader_credentials(org_id)
    return libpq_url(make_url(database_url()).set(username=role, password=password))
