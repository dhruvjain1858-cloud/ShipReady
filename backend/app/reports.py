"""Operational reports: bottlenecks, margins, container planning, on-time rate, daily brief."""

import math
from collections import defaultdict
from datetime import timedelta

from .risk import load_stages, today_from_db
from .workdays import workdays_between

MARGIN_TARGET = 0.15                     # flag orders below 15% margin
# Usable packed volume (CBM) per container, after allowing for gaps between cartons.
CONTAINERS = [("20ft", 28.0), ("40ft", 58.0), ("40ft HC", 68.0)]
SAILING_WINDOW_DAYS = 7                  # orders to one port within a week can share a container


def bottlenecks(conn):
    """Per stage: how long it really takes vs normal, and how many orders are stuck there now."""
    stages = load_stages(conn)
    today = today_from_db(conn)
    done, open_now = defaultdict(list), defaultdict(list)
    for code, started, completed in conn.execute(
            "SELECT stage_code, started_on, completed_on FROM order_stage_log"):
        if completed:
            done[code].append(workdays_between(started, completed))
        else:
            open_now[code].append(workdays_between(started, today))
    out = []
    for code, name, normal in stages:
        runs = done[code]
        out.append({
            "stage": code, "name": name, "normal_days": normal,
            "avg_days": round(sum(runs) / len(runs), 1) if runs else None,
            "pct_over_normal": round(100 * sum(d > normal for d in runs) / len(runs)) if runs else None,
            "orders_now": len(open_now[code]),
            "overdue_now": sum(d > normal for d in open_now[code]),
        })
    worst = max((s for s in out if s["avg_days"]), key=lambda s: s["avg_days"] / s["normal_days"], default=None)
    return {"stages": out, "bottleneck": worst["stage"] if worst else None}


def margins(conn, only_open=False):
    sql = """
        SELECT o.id, b.name AS buyer, o.status,
               sum(l.qty * l.unit_price)                          AS revenue,
               sum(l.qty * (p.material_cost + p.labour_cost)) + o.freight_cost AS cost
        FROM orders o JOIN buyers b ON b.id = o.buyer_id
        JOIN order_lines l ON l.order_id = o.id JOIN products p ON p.sku = l.sku
        {where}
        GROUP BY o.id, b.name, o.status, o.freight_cost
        ORDER BY o.id"""
    rows = conn.execute(sql.format(where="WHERE o.status <> 'shipped'" if only_open else "")).fetchall()
    out = []
    for oid, buyer, status, revenue, cost in rows:
        revenue, cost = float(revenue), float(cost)
        margin = (revenue - cost) / revenue
        out.append({"order_id": oid, "buyer": buyer, "status": status, "revenue": round(revenue, 2),
                    "cost": round(cost, 2), "margin_pct": round(100 * margin, 1),
                    "below_target": margin < MARGIN_TARGET})
    return out


def _pack(volumes):
    """First-fit decreasing into the biggest container, then shrink each bin to the smallest that fits."""
    big = CONTAINERS[-1][1]
    bins = []
    for v in sorted(volumes, reverse=True):
        while v > big:                       # an order larger than one container fills whole ones first
            bins.append(big)
            v -= big
        for i, used in enumerate(bins):
            if used + v <= big:
                bins[i] += v
                break
        else:
            bins.append(v)
    result = []
    for used in bins:
        kind, cap = next((k, c) for k, c in CONTAINERS if used <= c)
        result.append({"type": kind, "cbm": round(used, 2), "fill_pct": round(100 * used / cap)})
    return result


def container_plan(conn):
    """Group open orders by port and sailing week; only orders that can be ready by the group's
    earliest cut-off (per the risk engine's slack) are put in the shared container."""
    rows = conn.execute("""
        SELECT o.id, o.destination_port, o.ship_by, r.slack_days,
               sum(l.qty * p.cbm_per_unit) AS cbm
        FROM orders o JOIN order_lines l ON l.order_id = o.id JOIN products p ON p.sku = l.sku
        LEFT JOIN risk_snapshot r ON r.order_id = o.id
        WHERE o.status <> 'shipped'
        GROUP BY o.id, o.destination_port, o.ship_by, r.slack_days
        ORDER BY o.destination_port, o.ship_by""").fetchall()
    today = today_from_db(conn)
    by_port, needs_rebooking = defaultdict(list), []
    for oid, port, ship_by, slack, cbm in rows:
        # Orders that already missed, or will miss, their cut-off need a new vessel first.
        if ship_by < today or (slack is not None and slack < 0):
            needs_rebooking.append(oid)
            continue
        by_port[port].append({"order_id": oid, "ship_by": ship_by, "slack": slack, "cbm": float(cbm)})

    groups, separate_total, combined_total = [], 0, 0
    for port, orders in by_port.items():
        while orders:
            first = orders[0]
            window_end = first["ship_by"] + timedelta(days=SAILING_WINDOW_DAYS)
            members, rest = [first], []
            for o in orders[1:]:
                # Shipping early means being ready by the first order's cut-off.
                lost = workdays_between(first["ship_by"], o["ship_by"])
                if o["ship_by"] <= window_end and (o["slack"] is None or o["slack"] - lost >= 0):
                    members.append(o)
                else:
                    rest.append(o)
            orders = rest
            separate = sum(len(_pack([m["cbm"]])) for m in members)
            combined = _pack([m["cbm"] for m in members])
            separate_total += separate
            combined_total += len(combined)
            groups.append({"port": port, "ship_by": first["ship_by"].isoformat(),
                           "orders": [m["order_id"] for m in members],
                           "total_cbm": round(sum(m["cbm"] for m in members), 2),
                           "containers": combined, "containers_if_separate": separate})
    return {"groups": groups, "containers_separate": separate_total,
            "containers_consolidated": combined_total, "needs_rebooking": needs_rebooking}


def on_time(conn):
    rows = conn.execute("""SELECT destination_port, count(*), count(*) FILTER (WHERE shipped_on <= ship_by)
                           FROM orders WHERE status = 'shipped' GROUP BY 1 ORDER BY 1""").fetchall()
    total = sum(r[1] for r in rows)
    on = sum(r[2] for r in rows)
    return {"shipped": total, "on_time": on, "on_time_pct": round(100 * on / total, 1) if total else None,
            "by_port": [{"port": p, "shipped": n, "on_time_pct": round(100 * k / n, 1)} for p, n, k in rows]}


def daily_brief(conn):
    """One screen for the morning: what needs attention today."""
    from .risk import assess, load_open_orders
    today = today_from_db(conn)
    stages = load_stages(conn)
    risks = sorted((assess(o, stages, today) for o in load_open_orders(conn)),
                   key=lambda r: (-{"high": 2, "medium": 1, "low": 0}[r.level], r.slack_days or 0))
    counts = {lvl: sum(r.level == lvl for r in risks) for lvl in ("high", "medium", "low")}
    due = conn.execute("""SELECT id, destination_port, ship_by FROM orders
                          WHERE status <> 'shipped' AND ship_by BETWEEN %s AND %s ORDER BY ship_by""",
                       (today, today + timedelta(days=7))).fetchall()
    b = bottlenecks(conn)
    stuck = max(b["stages"], key=lambda s: s["overdue_now"])
    low_margin = [m for m in margins(conn, only_open=True) if m["below_target"]]
    attention = [{"order_id": r.order_id, "level": r.level, "reason": r.flags[0].reason,
                  "action": r.flags[0].action} for r in risks if r.level != "low"][:5]
    parts = [f"{counts['high']} order(s) at high risk" if counts["high"] else "No high-risk orders",
             f"{len(due)} shipping in the next 7 days"]
    if stuck["overdue_now"]:
        parts.append(f"{stuck['name']} is holding up {stuck['overdue_now']} order(s)")
    if low_margin:
        parts.append(f"{len(low_margin)} open order(s) below the {int(MARGIN_TARGET * 100)}% margin target")
    return {"date": today.isoformat(), "headline": "; ".join(parts) + ".", "risk_counts": counts,
            "needs_attention": attention,
            "shipping_this_week": [{"order_id": i, "port": p, "ship_by": d.isoformat()} for i, p, d in due],
            "bottleneck_now": stuck["stage"] if stuck["overdue_now"] else None,
            "low_margin_orders": [m["order_id"] for m in low_margin]}
