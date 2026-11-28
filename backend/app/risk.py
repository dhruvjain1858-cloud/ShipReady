"""Delivery-risk engine: plain rules, each with a reason and a suggested action.

No machine learning on purpose. The data is synthetic, and an operations
manager needs to see *why* an order is flagged to act on it.

Core calculation for an order still in production:
    remaining  = working days left in the current stage + normal days of every later stage
    available  = working days from today to the ship-by (vessel cut-off) date
    slack      = available - remaining          (negative = will miss the cut-off)
"""

from dataclasses import dataclass, field
from datetime import date

from .workdays import workdays_between

LEVELS = {"low": 0, "medium": 1, "high": 2}
TIGHT_SLACK = 2          # 0..2 working days to spare counts as a tight schedule
MATERIAL_URGENT = 10     # an open material issue is high risk when the cut-off is this close


@dataclass
class Flag:
    code: str
    level: str
    reason: str
    action: str


@dataclass
class Risk:
    order_id: str
    level: str = "low"
    slack_days: int | None = None
    current_stage: str | None = None
    flags: list = field(default_factory=list)

    def add(self, flag):
        self.flags.append(flag)
        if LEVELS[flag.level] > LEVELS[self.level]:
            self.level = flag.level


def assess(order: dict, stages: list, today: date) -> Risk:
    """order: {id, status, ship_by, log: [{stage_code, started_on, completed_on, qc_passed}],
               open_issues: [{description, raised_on}]}
    stages: [(code, name, normal_days)] in production order."""
    risk = Risk(order["id"])
    if order["status"] == "shipped":
        return risk
    available = workdays_between(today, order["ship_by"])
    normal = {c: n for c, _, n in stages}
    names = {c: name for c, name, _ in stages}
    order_of = [c for c, _, _ in stages]

    current = next((l for l in order["log"] if l["completed_on"] is None), None)
    if order["status"] == "ready" or current is None:
        remaining = 0
    else:
        code = current["stage_code"]
        risk.current_stage = code
        days_in = workdays_between(current["started_on"], today)
        later = order_of[order_of.index(code) + 1:]
        if code == "qc" and current["qc_passed"] is False:
            # Failed inspection: rework at finishing, inspect again, then pack.
            remaining = normal["finishing"] + normal["qc"] + normal["packing"]
            risk.add(Flag("qc_failed", "high", "Failed QC inspection; rework is needed before packing.",
                          "Fix the defects at finishing and re-inspect; do not pack until QC passes."))
        else:
            remaining = max(normal[code] - days_in, 1) + sum(normal[c] for c in later)
            if days_in > normal[code]:
                level = "high" if days_in >= 2 * normal[code] else "medium"
                risk.add(Flag("stage_overdue", level,
                              f"{days_in} working days in {names[code]} (normal is {normal[code]}).",
                              f"Check {names[code].lower()} capacity and move this order up the queue."))

    risk.slack_days = available - remaining
    if remaining == 0 and available < 0:
        risk.add(Flag("missed_cutoff", "high",
                      f"Packed and ready, but the {order['ship_by']:%d %b} cut-off has passed; it missed its vessel.",
                      "Book the next vessel to this port and send the buyer the new arrival date."))
    elif risk.slack_days < 0:
        risk.add(Flag("will_miss_cutoff", "high",
                      f"Needs about {remaining} more working days but only {max(available, 0)} remain "
                      f"before the {order['ship_by']:%d %b} cut-off.",
                      "Add an extra shift on the current stage, or rebook a later vessel and tell the buyer now."))
    elif risk.slack_days <= TIGHT_SLACK and remaining > 0:
        risk.add(Flag("tight_schedule", "medium",
                      f"Only {risk.slack_days} working day(s) to spare before the {order['ship_by']:%d %b} cut-off.",
                      "Watch daily; any further delay will miss the vessel."))

    for issue in order["open_issues"]:
        level = "high" if available <= MATERIAL_URGENT else "medium"
        risk.add(Flag("material_issue", level,
                      f"Open material issue: {issue['description']} (raised {issue['raised_on']:%d %b}).",
                      "Chase the supplier today or approve a substitute material."))
    return risk


# ---- database glue ---------------------------------------------------------

def today_from_db(conn) -> date:
    import os
    if os.environ.get("EXPORTOPS_TODAY"):
        return date.fromisoformat(os.environ["EXPORTOPS_TODAY"])
    row = conn.execute("SELECT value FROM app_meta WHERE key = 'today'").fetchone()
    return date.fromisoformat(row[0]) if row else date.today()


def load_open_orders(conn, order_id=None):
    where = "WHERE o.status <> 'shipped'" + (" AND o.id = %s" if order_id else "")
    params = (order_id,) if order_id else ()
    orders = {r[0]: {"id": r[0], "status": r[1], "ship_by": r[2], "log": [], "open_issues": []}
              for r in conn.execute(f"SELECT o.id, o.status, o.ship_by FROM orders o {where}", params)}
    if not orders:
        return []
    ids = list(orders)
    for oid, code, started, completed, qc in conn.execute(
            "SELECT order_id, stage_code, started_on, completed_on, qc_passed FROM order_stage_log "
            "WHERE order_id = ANY(%s)", (ids,)):
        orders[oid]["log"].append({"stage_code": code, "started_on": started,
                                   "completed_on": completed, "qc_passed": qc})
    for oid, desc, raised in conn.execute(
            "SELECT order_id, description, raised_on FROM material_issues "
            "WHERE resolved_on IS NULL AND order_id = ANY(%s)", (ids,)):
        orders[oid]["open_issues"].append({"description": desc, "raised_on": raised})
    return list(orders.values())


def load_stages(conn):
    return [tuple(r) for r in conn.execute("SELECT code, name, normal_days FROM stages ORDER BY seq")]


def refresh_snapshot(conn):
    """Recompute risk for every open order and store it (one transaction)."""
    today = today_from_db(conn)
    stages = load_stages(conn)
    results = [assess(o, stages, today) for o in load_open_orders(conn)]
    with conn.transaction():
        conn.execute("DELETE FROM risk_snapshot")
        for r in results:
            conn.execute("INSERT INTO risk_snapshot VALUES (%s, %s, %s, %s, %s)",
                         (r.order_id, r.level, r.slack_days,
                          "\n".join(f.reason for f in r.flags) or "On track.", today))
    return results
