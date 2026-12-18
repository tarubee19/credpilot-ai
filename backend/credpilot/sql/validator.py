"""Allow-list validation of generated SQL. Defence in depth: the database role is
also restricted to SELECT on organisation-filtered views."""
import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from ..db import VIEWS

_ALLOWED_FUNCS = (
    exp.Sum, exp.Avg, exp.Min, exp.Max, exp.Count, exp.Round, exp.Abs, exp.Coalesce, exp.Nullif, exp.Cast,
    exp.Lag, exp.Lead, exp.RowNumber, exp.FirstValue, exp.LastValue, exp.Upper, exp.Lower, exp.Extract,
    exp.Case, exp.Rank, exp.DenseRank, exp.If, exp.TimestampTrunc, exp.DateTrunc, exp.Greatest, exp.Least, exp.Exists,
)
_ALLOWED_ANON = {"rank", "dense_rank"}
_FORBIDDEN = (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter, exp.Command, exp.Merge,
              exp.Into, exp.Lock, exp.Set, exp.Pragma, exp.Copy, exp.Grant, exp.TruncateTable,
              exp.Transaction, exp.Commit, exp.Rollback)


class UnsafeSQL(ValueError):
    pass


def validate(sql: str, max_rows: int) -> str:
    """Return normalised SQL with a row limit, or raise UnsafeSQL."""
    if len(sql) > 4000:
        raise UnsafeSQL("query is too long")
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except SqlglotError as exc:
        raise UnsafeSQL(f"could not parse SQL: {str(exc).splitlines()[0]}") from exc
    if len(statements) != 1:
        raise UnsafeSQL("exactly one statement is allowed")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        raise UnsafeSQL("only SELECT queries are allowed")
    for node in tree.walk():
        if isinstance(node, _FORBIDDEN):
            raise UnsafeSQL(f"forbidden construct: {type(node).__name__}")
        if isinstance(node, exp.With) and node.args.get("recursive"):
            raise UnsafeSQL("recursive queries are not allowed")
        if isinstance(node, exp.Anonymous):
            if node.name.lower() not in _ALLOWED_ANON:
                raise UnsafeSQL(f"function not allowed: {node.name}")
        elif isinstance(node, exp.Func) and not isinstance(node, (exp.Connector, *_ALLOWED_FUNCS)):
            raise UnsafeSQL(f"function not allowed: {node.sql_name()}")
    ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        schema, name = table.db.lower(), table.name.lower()
        if table.catalog:
            raise UnsafeSQL("cross-database references are not allowed")
        if not schema and name in ctes:
            continue
        if schema != "analytics" or name not in VIEWS:
            raise UnsafeSQL(f"table not allowed: {(schema + '.') if schema else ''}{name}")
    limit = tree.args.get("limit")
    current = None
    if limit is not None and isinstance(limit.expression, exp.Literal) and not limit.expression.is_string:
        current = int(limit.expression.this)
    if current is None or current > max_rows:
        tree = tree.limit(max_rows)
    return tree.sql(dialect="postgres", comments=False)
