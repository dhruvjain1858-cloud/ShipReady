"""Safety check for SQL written by the copilot's LLM.

The query is parsed into a syntax tree (sqlglot) and checked as a tree, not as
text, so tricks like a DELETE hidden in a WITH clause or a ';' inside a string
are handled correctly. It is the first of two layers: the query also runs as a
read-only database role inside a read-only transaction with a timeout.
"""

import sqlglot
from sqlglot import exp

ALLOWED_TABLES = {"stages", "buyers", "products", "orders", "order_lines", "order_stage_log",
                  "material_issues", "risk_snapshot"}
BLOCKED_FUNCTION_PREFIXES = ("pg_", "dblink", "lo_", "set_config", "current_setting", "query_to_xml",
                             "txid_", "inet_")
ROW_LIMIT = 200

_WRITES = tuple(getattr(exp, n) for n in (
    "Insert", "Update", "Delete", "Merge", "Create", "Drop", "Alter", "TruncateTable", "Command",
    "Copy", "Grant", "Set", "Transaction", "Commit", "Rollback") if hasattr(exp, n))
_SET_OPS = tuple(getattr(exp, n) for n in ("Union", "Intersect", "Except") if hasattr(exp, n))


class Blocked(Exception):
    pass


def check(sql: str) -> str:
    """Return the SQL to run (with a LIMIT added if missing), or raise Blocked with the reason."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except sqlglot.errors.ParseError as e:
        raise Blocked(f"SQL could not be parsed: {str(e).splitlines()[0]}") from None
    if len(statements) != 1:
        raise Blocked("Exactly one statement is allowed.")
    tree = statements[0]
    if not isinstance(tree, (exp.Select,) + _SET_OPS):
        raise Blocked(f"Only SELECT queries are allowed (got {type(tree).__name__.upper()}).")
    hidden = tree.find(*_WRITES)
    if hidden is not None:
        raise Blocked(f"A {type(hidden).__name__.upper()} is hidden inside the query.")
    for select in tree.find_all(exp.Select):
        if select.args.get("into"):
            raise Blocked("SELECT ... INTO creates a table and is not allowed.")
        if select.args.get("locks"):
            raise Blocked("Row locks (FOR UPDATE / FOR SHARE) are not allowed.")
    for fn in tree.find_all(exp.Func):
        name = (fn.name if isinstance(fn, exp.Anonymous) else fn.sql_name()).lower()
        if name.startswith(BLOCKED_FUNCTION_PREFIXES):
            raise Blocked(f"Function {name}() is not allowed.")
    cte_names = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        if table.db and table.db.lower() not in ("public",):
            raise Blocked(f"Schema {table.db!r} is not allowed.")
        if name not in ALLOWED_TABLES and name not in cte_names:
            raise Blocked(f"Table {table.name!r} is not available. Use only: {', '.join(sorted(ALLOWED_TABLES))}.")
    if isinstance(tree, exp.Select) and not tree.args.get("limit"):
        tree = tree.limit(ROW_LIMIT)
    elif isinstance(tree, _SET_OPS):
        return f"SELECT * FROM ({tree.sql(dialect='postgres')}) AS u LIMIT {ROW_LIMIT}"
    return tree.sql(dialect="postgres")
