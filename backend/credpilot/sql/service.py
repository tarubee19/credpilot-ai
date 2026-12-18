"""Question -> validated, executed SQL, with bounded correction retries."""
import psycopg
from sqlalchemy import select

from .. import db as database
from ..config import get_settings
from ..llm import provider as llm
from ..models import Company
from . import rules_generator
from .catalog import NOTES, schema_text
from .executor import execute
from .validator import UnsafeSQL

_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["sql", "answerable"],
           "properties": {"sql": {"type": "string"}, "answerable": {"type": "boolean"}}}


def _vocabulary(org_id: int) -> tuple[list[str], list[str]]:
    with database.session() as db:
        rows = db.execute(select(Company.name, Company.industry).where(Company.org_id == org_id)).all()
    return sorted(r[0] for r in rows), sorted({r[1] for r in rows})


def answer(org_id: int, question: str) -> dict:
    """Returns {status: ok|unanswerable|error, ...}."""
    client = llm.get_provider()
    attempts: list[dict] = []
    feedback = ""
    for _ in range(get_settings().sql_max_retries + 1):
        if client.name == "mock":
            sql = rules_generator.generate(question, *_vocabulary(org_id))
            usage = llm.Usage()
        else:
            system = ("You write one PostgreSQL SELECT statement over the schema below. If the schema "
                      "cannot answer the question, set answerable to false. Never invent columns.\n"
                      f"{schema_text()}\n{NOTES}")
            out, usage = client.structured(system, question + feedback, _SCHEMA)
            sql = out["sql"] if out.get("answerable") else None
        if not sql:
            return {"status": "unanswerable", "reason": "the question does not map to the available data",
                    "attempts": attempts, "usage": usage.as_dict()}
        try:
            result = execute(org_id, sql)
            return {"status": "ok", "generator": client.name, **result, "attempts": attempts,
                    "usage": usage.as_dict()}
        except (UnsafeSQL, psycopg.Error) as exc:
            message = str(exc).splitlines()[0]
            attempts.append({"sql": sql, "error": message})
            feedback = f"\n\nThe previous query failed: {message}\nQuery: {sql}\nCorrect it."
            if client.name == "mock":
                break
    return {"status": "error", "reason": attempts[-1]["error"], "attempts": attempts}
