import os

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

# Local runs set EXPORTOPS_DSN; Vercel's Neon integration provides DATABASE_URL / POSTGRES_URL.
CONFIGURED_DSN = (os.environ.get("EXPORTOPS_DSN") or os.environ.get("DATABASE_URL")
                  or os.environ.get("POSTGRES_URL"))
DSN = CONFIGURED_DSN or "postgresql://postgres@localhost:5432/exportops"
SERVERLESS = os.environ.get("VERCEL") == "1"
# Hosted connection poolers (PgBouncer in transaction mode, as Neon uses) don't support
# server-side prepared statements, so psycopg must never switch to them.
CONNECT_KWARGS = {"autocommit": True, "prepare_threshold": None}
_pool = None


def pool():
    global _pool
    if _pool is None:
        # Serverless: many small instances, so each keeps at most 2 connections.
        size = (0, 2) if SERVERLESS else (1, 8)
        _pool = ConnectionPool(DSN, min_size=size[0], max_size=size[1], open=True, kwargs=CONNECT_KWARGS)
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
