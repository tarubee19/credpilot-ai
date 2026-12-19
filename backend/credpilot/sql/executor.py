"""Run validated SQL as the organisation's read-only role, with a timeout."""
import logging
import time
from datetime import date
from decimal import Decimal

import psycopg

from .. import db as database
from ..config import get_settings
from .validator import validate

log = logging.getLogger("credpilot.sql")


def _plain(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, date):
        return v.isoformat()
    return v


def execute(org_id: int, sql: str) -> dict:
    s = get_settings()
    safe = validate(sql, s.sql_max_rows)
    started = time.perf_counter()
    with psycopg.connect(database.reader_dsn(org_id), connect_timeout=10) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(f"set local statement_timeout = {int(s.sql_timeout_ms)}")
            cur.execute(safe)
            columns = [d.name for d in cur.description or []]
            rows = [[_plain(v) for v in r] for r in cur.fetchall()]
        conn.rollback()
    log.info("org=%s rows=%d %.0fms sql=%s", org_id, len(rows), (time.perf_counter() - started) * 1000, safe)
    return {"sql": safe, "columns": columns, "rows": rows, "row_count": len(rows),
            "truncated": len(rows) >= s.sql_max_rows,
            "duration_ms": int((time.perf_counter() - started) * 1000)}
