"""Read-only tools over the ShipReady data, shared by the AI agent and the MCP server.

Each tool is a plain function fn(conn, **args) -> JSON-ready dict, plus a JSON schema
the model sees. None of them write anything. Lists are capped so a tool result can't
flood the model's context.
"""

import datetime
import decimal

from . import db, reports
from .risk import assess, load_open_orders, load_stages, today_from_db

MAX_ROWS = 25


def jsonable(v):
    if isinstance(v, dict):
        return {k: jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [jsonable(x) for x in v]
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.isoformat()
    if isinstance(v, decimal.Decimal):
        return float(v)
    return v


class ToolError(ValueError):
    """A problem the model can fix (bad order id, unknown report), returned to it as text."""


def daily_brief(conn):
    return reports.daily_brief(conn)


def list_orders(conn, risk=None, port=None, status=None):
    rows = db.rows(conn, """
        SELECT o.id, b.name AS buyer, o.destination_port AS port, o.ship_by, o.status,
               s.stage_code AS current_stage, r.level AS risk, r.slack_days
        FROM orders o JOIN buyers b ON b.id = o.buyer_id
        LEFT JOIN order_stage_log s ON s.order_id = o.id AND s.completed_on IS NULL
        LEFT JOIN risk_snapshot r ON r.order_id = o.id
        WHERE (%(risk)s::text IS NULL OR r.level = %(risk)s)
          AND (%(port)s::text IS NULL OR o.destination_port ILIKE %(port)s)
          AND (%(status)s::text IS NULL OR o.status = %(status)s)
        ORDER BY CASE r.level WHEN 'high' THEN 0 WHEN 'medium' THEN 1 WHEN 'low' THEN 2 ELSE 3 END,
                 r.slack_days NULLS LAST, o.ship_by""", {"risk": risk, "port": port, "status": status})
    return {"count": len(rows), "orders": rows[:MAX_ROWS], "truncated": len(rows) > MAX_ROWS}


def get_order(conn, order_id):
    order_id = str(order_id).strip().upper()
    o = db.one(conn, """SELECT o.id, b.name AS buyer, b.country, o.destination_port AS port, o.order_date,
                               o.ship_by, o.status, o.shipped_on
                        FROM orders o JOIN buyers b ON b.id = o.buyer_id WHERE o.id = %s""", (order_id,))
    if o is None:
        raise ToolError(f"No order {order_id}. Order ids look like EO-2701; use list_orders to find them.")
    o["stages"] = db.rows(conn, """SELECT st.code, s.started_on, s.completed_on
                                   FROM stages st LEFT JOIN order_stage_log s
                                     ON s.stage_code = st.code AND s.order_id = %s ORDER BY st.seq""", (order_id,))
    o["open_issues"] = db.rows(conn, """SELECT description, raised_on FROM material_issues
                                        WHERE order_id = %s AND resolved_on IS NULL""", (order_id,))
    o["margin"] = next((m for m in reports.margins(conn) if m["order_id"] == order_id), None)
    open_ = load_open_orders(conn, order_id)
    if open_:
        r = assess(open_[0], load_stages(conn), today_from_db(conn))
        o["risk"] = {"level": r.level, "slack_days": r.slack_days, "current_stage": r.current_stage,
                     "flags": [{"reason": f.reason, "action": f.action} for f in r.flags]}
    return o


REPORTS = {"bottlenecks": reports.bottlenecks, "margins": lambda c: reports.margins(c, only_open=True),
           "containers": reports.container_plan, "on_time": reports.on_time}


def get_report(conn, name):
    if name not in REPORTS:
        raise ToolError(f"Unknown report {name!r}; choose one of {', '.join(REPORTS)}.")
    data = REPORTS[name](conn)
    if name == "margins":                       # worst first, and the full below-target list survives the cap
        data = sorted(data, key=lambda m: m["margin_pct"])
        return {"target_pct": round(reports.MARGIN_TARGET * 100), "below_target": [m["order_id"] for m in data if m["below_target"]],
                "count": len(data), "rows": data[:MAX_ROWS], "truncated": len(data) > MAX_ROWS}
    if isinstance(data, list):
        return {"count": len(data), "rows": data[:MAX_ROWS], "truncated": len(data) > MAX_ROWS}
    return data


TOOLS = [
    {"name": "daily_brief", "fn": daily_brief,
     "description": "Today's summary: risk counts, orders needing attention with reason and action, "
                    "orders shipping in the next 7 days, the current bottleneck stage, low-margin orders.",
     "schema": {"type": "object", "properties": {}}},
    {"name": "list_orders", "fn": list_orders,
     "description": "List orders, riskiest first, optionally filtered by risk level, destination port or status. "
                    "Returns id, buyer, port, ship_by, status, current stage, risk and slack days.",
     "schema": {"type": "object", "properties": {
         "risk": {"type": "string", "enum": ["high", "medium", "low"]},
         "port": {"type": "string", "description": "Destination port, e.g. Hamburg"},
         "status": {"type": "string", "enum": ["in_production", "ready", "shipped"]}}}},
    {"name": "get_order", "fn": get_order,
     "description": "Everything about one order: buyer, dates, stage history, open material issues, margin, "
                    "and its risk with the reason and the recommended action for each risk flag.",
     "schema": {"type": "object", "properties": {"order_id": {"type": "string", "description": "e.g. EO-2701"}},
                "required": ["order_id"]}},
    {"name": "get_report", "fn": get_report,
     "description": "A standard report. bottlenecks: which production stage runs slow and how many orders it "
                    "holds up. margins: margin of open orders against the 15% target. containers: how to pack "
                    "shipments into containers. on_time: on-time shipping rate overall and per port.",
     "schema": {"type": "object", "properties": {"name": {"type": "string", "enum": list(REPORTS)}},
                "required": ["name"]}},
]


def run(tool_by_name, name, args, conn):
    """Call a tool by name; returns (ok, result). Problems come back as text the model can act on."""
    tool = tool_by_name.get(name)
    if tool is None:
        return False, f"error: there is no tool called {name!r}"
    try:
        return True, jsonable(tool["fn"](conn, **args))
    except ToolError as e:
        return False, f"error: {e}"
    except TypeError as e:                       # wrong or missing arguments
        return False, f"error: bad arguments for {name}: {e}"
