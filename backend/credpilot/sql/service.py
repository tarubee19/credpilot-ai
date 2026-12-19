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
    total = llm.Usage()

    def done(status: str, error: str | None = None, **extra) -> dict:
        calls = [] if client.name == "mock" else [llm.call_record("text_to_sql", total, error)]
        return {"status": status, "attempts": attempts, "llm_calls": calls, **extra}

    for _ in range(get_settings().sql_max_retries + 1):
        if client.name == "mock":
            sql = rules_generator.generate(question, *_vocabulary(org_id))
        else:
            system = ("You write one PostgreSQL SELECT statement over the schema below. If the schema "
                      "cannot answer the question, set answerable to false. Never invent columns.\n"
                      f"{schema_text()}\n{NOTES}")
            try:
                out, usage = client.structured(system, question + feedback, _SCHEMA)
            except llm.LLMConfigError:
                raise
            except llm.LLMError as exc:
                return done("error", str(exc), reason=f"the language model is unavailable: {exc}")
            total += usage
            sql = out["sql"] if out["answerable"] else None
        if not sql:
            return done("unanswerable", reason="the question does not map to the available data")
        try:
            result = execute(org_id, sql)
            return done("ok", generator=client.name, **result)
        except (UnsafeSQL, psycopg.Error) as exc:
            message = str(exc).splitlines()[0]
            attempts.append({"sql": sql, "error": message})
            feedback = f"\n\nThe previous query failed: {message}\nQuery: {sql}\nCorrect it."
            if client.name == "mock":
                break
    return done("error", reason=attempts[-1]["error"])
