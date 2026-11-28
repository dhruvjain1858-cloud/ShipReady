"""CSV order import. Small exporters keep orders in Excel, so this is how data gets in.

One row per order line:
    order_id,buyer,country,port,order_date,ship_by,sku,qty,unit_price[,freight_cost]

All-or-nothing: every row is checked first; if any row has a problem, nothing is
written and every problem is reported with its line number.
"""

import csv
import io
from collections import OrderedDict
from datetime import date

from .db import one, rows

REQUIRED = ["order_id", "buyer", "country", "port", "order_date", "ship_by", "sku", "qty", "unit_price"]
MAX_ROWS = 5000


class ImportError_(Exception):
    def __init__(self, errors):
        super().__init__(f"{len(errors)} problem(s) in the file")
        self.errors = errors


def parse(text, known_skus, existing_ids):
    reader = csv.DictReader(io.StringIO(text))
    header = [h.strip().lower() for h in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise ImportError_([f"Missing column(s): {', '.join(missing)}"])
    reader.fieldnames = header

    errors, orders = [], OrderedDict()
    for n, raw in enumerate(reader, start=2):              # line 1 is the header
        if n - 1 > MAX_ROWS:
            errors.append(f"More than {MAX_ROWS} rows; split the file.")
            break
        row = {k: (v or "").strip() for k, v in raw.items() if k}
        problems = []
        try:
            order_date = date.fromisoformat(row["order_date"])
            ship_by = date.fromisoformat(row["ship_by"])
            if ship_by <= order_date:
                problems.append("ship_by must be after order_date")
        except ValueError:
            problems.append("dates must be YYYY-MM-DD")
            order_date = ship_by = None
        try:
            qty = int(row["qty"])
            if qty <= 0:
                problems.append("qty must be more than 0")
        except ValueError:
            problems.append("qty must be a whole number")
            qty = None
        try:
            price = round(float(row["unit_price"]), 2)
            if price <= 0:
                problems.append("unit_price must be more than 0")
        except ValueError:
            problems.append("unit_price must be a number")
            price = None
        freight = None
        if row.get("freight_cost"):
            try:
                freight = round(float(row["freight_cost"]), 2)
                if freight < 0:
                    problems.append("freight_cost cannot be negative")
            except ValueError:
                problems.append("freight_cost must be a number")
        for col in ("order_id", "buyer", "country", "port", "sku"):
            if not row.get(col):
                problems.append(f"{col} is empty")
        if row.get("sku") and row["sku"] not in known_skus:
            problems.append(f"unknown sku {row['sku']!r}")
        if row.get("order_id") in existing_ids:
            problems.append(f"order {row['order_id']} already exists")

        oid = row.get("order_id")
        if oid in orders and not problems:
            o = orders[oid]
            if (o["buyer"], o["order_date"], o["ship_by"], o["port"]) != (row["buyer"], order_date, ship_by, row["port"]):
                problems.append(f"rows for order {oid} disagree on buyer, dates or port")
            if any(l["sku"] == row["sku"] for l in o["lines"]):
                problems.append(f"sku {row['sku']} appears twice in order {oid}")
        if problems:
            errors.append(f"Line {n}: " + "; ".join(problems))
            continue
        o = orders.setdefault(oid, {"order_id": oid, "buyer": row["buyer"], "country": row["country"],
                                    "port": row["port"], "order_date": order_date, "ship_by": ship_by,
                                    "freight": None, "lines": []})
        o["lines"].append({"sku": row["sku"], "qty": qty, "unit_price": price})
        if freight is not None:
            o["freight"] = freight
    if errors:
        raise ImportError_(errors)
    if not orders:
        raise ImportError_(["The file has no order rows."])
    return list(orders.values())


def import_csv(conn, text):
    known = {r["sku"]: float(r["cbm_per_unit"]) for r in rows(conn, "SELECT sku, cbm_per_unit FROM products")}
    existing = {r["id"] for r in rows(conn, "SELECT id FROM orders")}
    orders = parse(text, set(known), existing)
    with conn.transaction():
        for o in orders:
            buyer = one(conn,
                        """INSERT INTO buyers (name, country, port) VALUES (%s, %s, %s)
                           ON CONFLICT (name) DO UPDATE SET name = excluded.name RETURNING id""",
                        (o["buyer"], o["country"], o["port"]))["id"]
            cbm = sum(l["qty"] * known[l["sku"]] for l in o["lines"])
            freight = o["freight"] if o["freight"] is not None else round(max(150, cbm * 42), 2)
            conn.execute("INSERT INTO orders (id, buyer_id, order_date, ship_by, destination_port, freight_cost) "
                         "VALUES (%s, %s, %s, %s, %s, %s)",
                         (o["order_id"], buyer, o["order_date"], o["ship_by"], o["port"], freight))
            for l in o["lines"]:
                conn.execute("INSERT INTO order_lines VALUES (%s, %s, %s, %s)",
                             (o["order_id"], l["sku"], l["qty"], l["unit_price"]))
            conn.execute("INSERT INTO order_stage_log (order_id, stage_code, started_on) VALUES (%s, 'cutting', %s)",
                         (o["order_id"], o["order_date"]))
    return [o["order_id"] for o in orders]
