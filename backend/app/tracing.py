"""Every AI call is logged to ai_traces: question, outcome, tool steps, tokens, latency.

This is what makes the AI features operable after launch: the AI log page shows the
success rate, slow or failing calls and which tools the agent leans on, so failures can
be triaged from real usage instead of guessed at.
"""

import json

from . import db

DDL = """
CREATE TABLE IF NOT EXISTS ai_traces (
    id            bigserial PRIMARY KEY,
    at            timestamptz NOT NULL DEFAULT now(),
    kind          text NOT NULL,                -- 'agent' or 'sql'
    question      text NOT NULL,
    outcome       text NOT NULL,                -- answered | refused | failed
    answer        text,
    error         text,
    steps         jsonb NOT NULL DEFAULT '[]',  -- tool calls or SQL attempts
    model         text,
    llm_calls     int NOT NULL DEFAULT 0,
    input_tokens  int NOT NULL DEFAULT 0,
    output_tokens int NOT NULL DEFAULT 0,
    latency_ms    int NOT NULL DEFAULT 0
)"""
_ready = False


def ensure(conn):
    global _ready
    if not _ready:
        conn.execute(DDL)
        _ready = True


def record(conn, *, kind, question, outcome, answer=None, error=None, steps=(), model=None,
           llm_calls=0, input_tokens=0, output_tokens=0, latency_ms=0):
    ensure(conn)
    conn.execute("""INSERT INTO ai_traces (kind, question, outcome, answer, error, steps, model, llm_calls,
                                           input_tokens, output_tokens, latency_ms)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                 (kind, question, outcome, (answer or "")[:2000] or None, (error or "")[:500] or None,
                  json.dumps(list(steps), default=str), model, llm_calls, input_tokens, output_tokens,
                  latency_ms))


def calls_today(conn):
    ensure(conn)
    return db.one(conn, "SELECT count(*) AS n FROM ai_traces WHERE at > now() - interval '1 day'")["n"]


def summary(conn, limit=30):
    ensure(conn)
    s = db.one(conn, """SELECT count(*) AS calls,
                               count(*) FILTER (WHERE outcome = 'answered') AS answered,
                               count(*) FILTER (WHERE outcome = 'refused') AS refused,
                               count(*) FILTER (WHERE outcome = 'failed') AS failed,
                               round(avg(latency_ms)) AS avg_latency_ms,
                               percentile_disc(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95_latency_ms,
                               round(avg(input_tokens + output_tokens)) AS avg_tokens
                        FROM ai_traces""")
    tools = db.rows(conn, """SELECT step->>'tool' AS tool, count(*) AS calls,
                                    count(*) FILTER (WHERE (step->>'ok')::boolean IS false) AS errors
                             FROM ai_traces, jsonb_array_elements(steps) step
                             WHERE kind = 'agent' GROUP BY 1 ORDER BY 2 DESC""")
    recent = db.rows(conn, """SELECT id, at, kind, question, outcome, answer, error, steps, model, llm_calls,
                                     input_tokens, output_tokens, latency_ms
                              FROM ai_traces ORDER BY id DESC LIMIT %s""", (limit,))
    return {"summary": s, "tools": tools, "recent": recent}
