"""AI copilot: answers business questions from the database.

    question -> LLM writes one SELECT -> SQL guard -> run as a read-only role -> rows
                    ^                        |                      |
                    +---- reason / DB error, at most 2 retries -----+

The LLM is never trusted with the database. It also gets a short business
glossary ("at risk", "late", "margin" ...), because the hard part of business
questions is knowing what the words mean in this data, not writing SQL syntax.
If the data cannot answer a question, the model must say so instead of guessing.
"""

import json
import re

import psycopg
from dataclasses import dataclass, field

from .risk import today_from_db
from .sqlguard import Blocked, check

SCHEMA = """
stages(code, name, seq, normal_days)            -- cutting, carving, polishing, finishing, qc, packing (seq 1..6)
buyers(id, name, country, port)
products(sku, name, category, cbm_per_unit, material_cost, labour_cost)    -- costs in USD per unit
orders(id, buyer_id -> buyers.id, order_date, ship_by, destination_port, freight_cost,
       status in ('in_production','ready','shipped'), shipped_on)
order_lines(order_id -> orders.id, sku -> products.sku, qty, unit_price)  -- unit_price in USD
order_stage_log(order_id, stage_code -> stages.code, started_on, completed_on, qc_passed)
material_issues(id, order_id, description, raised_on, resolved_on)
risk_snapshot(order_id, level in ('high','medium','low'), slack_days, reasons, as_of)
""".strip()

GLOSSARY = """
- Open / active order: orders.status <> 'shipped'.
- Current stage of an order: its order_stage_log row with completed_on IS NULL.
- At risk: risk_snapshot.level IN ('high','medium'). High risk: level = 'high'. reasons explains why.
- Slack: risk_snapshot.slack_days = working days to spare before ship_by; negative means it will be late.
- Ship by / cut-off: orders.ship_by, the date goods must leave the factory.
- Shipped on time: status = 'shipped' AND shipped_on <= ship_by. Late shipment: shipped_on > ship_by.
- Revenue of an order: sum(order_lines.qty * order_lines.unit_price).
- Cost of an order: sum(qty * (products.material_cost + products.labour_cost)) + orders.freight_cost.
- Margin %: 100 * (revenue - cost) / revenue.
- Volume (CBM) of an order: sum(order_lines.qty * products.cbm_per_unit).
- Open material issue: material_issues.resolved_on IS NULL.
- Days in a stage for a finished stage: completed_on - started_on (calendar days).
""".strip()

SYSTEM = """You answer questions about an export manufacturer's operations by writing ONE read-only
PostgreSQL query.

Schema:
{schema}

Business terms:
{glossary}

Rules:
- Today is {today}. Use DATE '{today}' for "today"; never now() or current_date.
- Use only the tables and columns above. Never invent names. Prefer explicit columns to SELECT *.
- If the data cannot answer the question (forecasts, opinions, data that is not stored), do not guess.
- Reply with JSON only, one of:
  {{"sql": "<one SELECT>", "explanation": "<one short sentence>"}}
  {{"sql": null, "cannot_answer": "<why, in one sentence>"}}"""


@dataclass
class Answer:
    ok: bool
    question: str
    sql: str | None = None
    explanation: str = ""
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    cannot_answer: str | None = None
    attempts: int = 0
    error: str | None = None
    trace: list = field(default_factory=list)


def _parse(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in the reply")
    return json.loads(m.group(0))


class CopilotUnavailable(RuntimeError):
    """The database can't provide the read-only role, so the copilot refuses to run at all."""


def run_readonly(conn, sql, timeout_ms=3000):
    """Second safety layer: read-only transaction, read-only role, statement timeout."""
    with conn.transaction(force_rollback=True):
        conn.execute("SET TRANSACTION READ ONLY")
        try:
            with conn.transaction():                     # savepoint, so a failure here is reported cleanly
                conn.execute("SET LOCAL ROLE copilot_ro")
        except (psycopg.errors.InsufficientPrivilege, psycopg.errors.InvalidParameterValue) as e:
            raise CopilotUnavailable(
                "The copilot's read-only database role is not available, so the copilot is disabled. "
                "A database admin must run: GRANT copilot_ro TO <app user>;") from e
        conn.execute(f"SET LOCAL statement_timeout = {int(timeout_ms)}")
        cur = conn.execute(sql)
        columns = [d.name for d in cur.description]
        rows = [list(r) for r in cur.fetchall()]
    return columns, rows


def ask(llm, conn, question, max_retries=2):
    question = question.strip()
    ans = Answer(ok=False, question=question)
    if not question:
        ans.error = "Ask a question."
        return ans
    today = today_from_db(conn).isoformat()
    system = SYSTEM.format(schema=SCHEMA, glossary=GLOSSARY, today=today)
    feedback = ""
    for attempt in range(1, max_retries + 2):
        ans.attempts = attempt
        prompt = f"Question: {question}" + (f"\n\nYour previous attempt failed. Fix it.\n{feedback}" if feedback else "")
        try:
            reply = _parse(llm.complete(system, prompt))
        except (ValueError, json.JSONDecodeError) as e:
            feedback = f"Your reply was not the required JSON ({e})."
            ans.trace.append({"attempt": attempt, "error": feedback})
            continue
        if reply.get("sql") is None:
            ans.ok, ans.cannot_answer = True, str(reply.get("cannot_answer") or "The data cannot answer this.")
            return ans
        sql = str(reply["sql"]).strip().rstrip(";")
        try:
            safe = check(sql)
        except Blocked as e:
            feedback = f"SQL:\n{sql}\nIt was blocked by the safety check: {e}"
            ans.trace.append({"attempt": attempt, "sql": sql, "blocked": str(e)})
            continue
        try:
            columns, rows = run_readonly(conn, safe)
        except CopilotUnavailable:
            raise                                      # a setup problem, not something the model can fix
        except Exception as e:                     # the database's message is the best hint for a retry
            msg = str(e).strip().splitlines()[0][:300]
            feedback = f"SQL:\n{sql}\nThe database returned an error: {msg}"
            ans.trace.append({"attempt": attempt, "sql": sql, "db_error": msg})
            continue
        ans.trace.append({"attempt": attempt, "sql": sql, "rows": len(rows)})
        ans.ok, ans.sql, ans.columns, ans.rows = True, safe, columns, rows
        ans.explanation = str(reply.get("explanation", ""))
        return ans
    ans.error = f"Could not answer after {ans.attempts} attempts. Last problem: {feedback}"
    return ans
