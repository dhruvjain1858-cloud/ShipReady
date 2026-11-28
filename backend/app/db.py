import os

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

DSN = os.environ.get("EXPORTOPS_DSN", "postgresql://postgres@localhost:5432/exportops")
_pool = None


def pool():
    global _pool
    if _pool is None:
        _pool = ConnectionPool(DSN, min_size=1, max_size=8, open=True, kwargs={"autocommit": True})
    return _pool


def close():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def rows(conn, sql, params=()):
    """Query returning a list of dicts (the rest of the code base uses plain tuples)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def one(conn, sql, params=()):
    r = rows(conn, sql, params)
    return r[0] if r else None
