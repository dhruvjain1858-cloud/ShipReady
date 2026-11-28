"""Synthetic demo data, modelled on handicraft/furniture export workflows.

    python -m app.seed            # uses EXPORTOPS_DSN

Everything here is generated, not real company data. The generator is seeded,
so the data (and every number in the README) is identical on every run.
Polishing is deliberately made slower than its normal duration in the history,
so the bottleneck report has a real pattern to find.
"""

import os
import random
from datetime import date, timedelta
from pathlib import Path

import psycopg

from .workdays import add_workdays

TODAY = date(2026, 11, 20)          # the demo's reference "today"
RNG_SEED = 42

STAGES = [("cutting", 3), ("carving", 5), ("polishing", 4), ("finishing", 3), ("qc", 1), ("packing", 2)]
# How much slower than normal each stage runs on average in the history (polishing is the planted bottleneck).
SLOWDOWN = {"cutting": 1.0, "carving": 1.1, "polishing": 1.6, "finishing": 1.0, "qc": 1.0, "packing": 1.0}

BUYERS = [
    ("Hudson Home Co", "USA", "New York"), ("Pacific Living", "USA", "Los Angeles"),
    ("Nordhaus Interiors", "Germany", "Hamburg"), ("Maas Decor BV", "Netherlands", "Rotterdam"),
    ("Atelier Lumiere", "France", "Le Havre"), ("Thames Furnishing", "UK", "Felixstowe"),
    ("Casa Verde", "Spain", "Valencia"), ("Brera Design", "Italy", "Genoa"),
    ("Lakeside Rustic", "USA", "New York"), ("Elbe Wohnen", "Germany", "Hamburg"),
]

PRODUCTS = [  # sku, name, category, cbm per unit, material cost, labour cost (USD)
    ("SH-TBL-01", "Sheesham side table", "Furniture", 0.12, 18, 14),
    ("SH-TBL-02", "Carved coffee table", "Furniture", 0.35, 42, 38),
    ("SH-CAB-01", "Two-door cabinet", "Furniture", 0.65, 85, 60),
    ("MG-CHR-01", "Mango wood dining chair", "Furniture", 0.22, 21, 17),
    ("MG-BNC-01", "Mango wood bench", "Furniture", 0.30, 30, 22),
    ("IR-STL-01", "Iron bar stool", "Furniture", 0.15, 16, 10),
    ("SH-SHF-01", "Bookshelf, 5 tier", "Furniture", 0.55, 64, 45),
    ("BR-LMP-01", "Brass table lamp", "Lighting", 0.05, 11, 9),
    ("BR-CND-01", "Brass candle stand", "Decor", 0.02, 5, 4),
    ("WD-MIR-01", "Carved wall mirror", "Decor", 0.08, 14, 16),
    ("WD-BOX-01", "Inlay jewellery box", "Decor", 0.01, 4, 5),
    ("TX-RUG-01", "Handloom rug 5x8", "Textiles", 0.10, 26, 30),
    ("TX-CSH-01", "Block print cushion", "Textiles", 0.01, 2, 2),
    ("ST-PLN-01", "Stone planter", "Garden", 0.06, 9, 7),
    ("WD-TRY-01", "Serving tray set", "Kitchen", 0.03, 6, 5),
]
MARKUP = {"Furniture": 1.55, "Lighting": 1.7, "Decor": 1.8, "Textiles": 1.6, "Garden": 1.5, "Kitchen": 1.7}
ISSUES = ["Brass fittings not delivered", "Polish stock short", "Packing cartons delayed",
          "Mango timber batch rejected (moisture)"]


def _stage_days(rng, code, normal, slow=True):
    factor = SLOWDOWN[code] if slow else 1.0
    return max(1, round(normal * factor * rng.uniform(0.75, 1.3)))


def generate(rng):
    orders, lines, logs, issues = [], [], [], []
    n = 0
    # 1. History: 40 shipped orders placed over the last ~6 months.
    # 2. Active: 24 orders in production at different stages, plus 3 packed and waiting.
    plan = [("shipped", 40), ("active", 24), ("ready", 3)]
    for kind, count in plan:
        for _ in range(count):
            n += 1
            oid = f"EO-{2600 + n}"
            buyer = rng.randrange(len(BUYERS)) + 1
            port = BUYERS[buyer - 1][2]
            chosen = rng.sample(PRODUCTS, rng.randint(1, 4))
            order_lines = []
            for p in chosen:
                qty = rng.choice([10, 20, 25, 40, 50, 60, 80, 100, 120, 150])
                price = round((p[4] + p[5]) * MARKUP[p[2]] * rng.uniform(0.85, 1.15), 2)
                order_lines.append((oid, p[0], qty, price))
            # A few deliberately thin-margin orders (aggressive pricing to win a buyer).
            if rng.random() < 0.12:
                order_lines = [(o, s, q, round(pr * 0.72, 2)) for o, s, q, pr in order_lines]
            cbm = sum(q * next(p[3] for p in PRODUCTS if p[0] == s) for _, s, q, _ in order_lines)
            freight = round(max(150, cbm * 42), 2)            # sea freight, roughly per CBM

            if kind == "shipped":
                order_date = TODAY - timedelta(days=rng.randint(45, 190))
            elif kind == "ready":
                order_date = TODAY - timedelta(days=rng.randint(28, 40))
            else:
                order_date = TODAY - timedelta(days=rng.randint(2, 34))
            lead = sum(nd for _, nd in STAGES) + rng.randint(4, 14)      # promised working days
            ship_by = add_workdays(order_date, lead)

            # Walk the stages.
            day = order_date
            status, shipped_on = "in_production", None
            for i, (code, normal) in enumerate(STAGES):
                dur = _stage_days(rng, code, normal)
                end = add_workdays(day, dur)
                qc = None
                if code == "qc":
                    qc = rng.random() > 0.08
                if kind == "active" and end >= TODAY:
                    logs.append((oid, code, day, None, None))        # current stage, still open
                    break
                if code == "qc" and kind == "active" and not qc:
                    logs.append((oid, code, day, None, False))       # failed QC: stays open for rework
                    break
                logs.append((oid, code, day, end, qc))
                day = end
            else:
                if kind == "shipped":
                    status = "shipped"
                    shipped_on = add_workdays(day, rng.randint(0, 3))
                elif kind == "ready":
                    status = "ready"
                else:
                    status = "ready"                                 # finished all stages already
            # Most packed orders are waiting for a vessel that has not left yet.
            if status == "ready" and ship_by < TODAY and rng.random() < 0.8:
                ship_by = add_workdays(TODAY, rng.randint(2, 9))
            if kind == "active" and rng.random() < 0.15:
                issues.append((oid, rng.choice(ISSUES), TODAY - timedelta(days=rng.randint(1, 6)), None))
            if kind == "shipped" and rng.random() < 0.10:
                raised = order_date + timedelta(days=rng.randint(3, 10))
                issues.append((oid, rng.choice(ISSUES), raised, raised + timedelta(days=rng.randint(2, 6))))
            orders.append((oid, buyer, order_date, ship_by, port, freight, status, shipped_on))
            lines.extend(order_lines)
    _add_scenarios(orders, lines, logs)
    return orders, lines, logs, issues


def _add_scenarios(orders, lines, logs):
    """Three hand-written orders, one per rule that random data rarely triggers."""
    from .workdays import add_workdays as aw
    back = lambda n: TODAY - timedelta(days=n)  # noqa: E731
    # EO-2701: stuck in polishing for 9 working days, vessel leaves in 6 -> will miss the cut-off.
    orders.append(("EO-2701", 3, back(40), aw(TODAY, 6), "Hamburg", 1650.00, "in_production", None))
    lines += [("EO-2701", "SH-CAB-01", 30, 230.00), ("EO-2701", "SH-SHF-01", 20, 170.00)]
    logs += [("EO-2701", "cutting", back(40), back(36), None), ("EO-2701", "carving", back(36), back(29), None),
             ("EO-2701", "polishing", back(10), None, None)]
    # EO-2702: failed QC inspection, vessel leaves in 7 working days.
    orders.append(("EO-2702", 1, back(35), aw(TODAY, 7), "New York", 980.00, "in_production", None))
    lines += [("EO-2702", "MG-CHR-01", 120, 60.00)]
    logs += [("EO-2702", "cutting", back(35), back(31), None), ("EO-2702", "carving", back(31), back(25), None),
             ("EO-2702", "polishing", back(25), back(19), None), ("EO-2702", "finishing", back(19), back(15), None),
             ("EO-2702", "qc", back(2), None, False)]
    # EO-2703: packed and ready, but its cut-off passed 3 days ago -> missed the vessel.
    orders.append(("EO-2703", 6, back(45), back(3), "Felixstowe", 720.00, "ready", None))
    lines += [("EO-2703", "BR-LMP-01", 200, 34.00), ("EO-2703", "BR-CND-01", 300, 16.50)]
    for code, a, b in [("cutting", 45, 41), ("carving", 41, 34), ("polishing", 34, 27),
                       ("finishing", 27, 23), ("qc", 23, 22), ("packing", 22, 19)]:
        logs.append(("EO-2703", code, back(a), back(b), True if code == "qc" else None))


def seed(dsn):
    rng = random.Random(RNG_SEED)
    schema = Path(__file__).with_name("schema.sql").read_text()
    orders, lines, logs, issues = generate(rng)
    with psycopg.connect(dsn, autocommit=False, prepare_threshold=None) as conn:
        conn.execute(schema)
        conn.execute("INSERT INTO app_meta VALUES ('today', %s), ('data', 'synthetic')", (TODAY.isoformat(),))
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO buyers (name, country, port) VALUES (%s, %s, %s)", BUYERS)
            cur.executemany("INSERT INTO products VALUES (%s, %s, %s, %s, %s, %s)", PRODUCTS)
            cur.executemany("INSERT INTO orders VALUES (%s, %s, %s, %s, %s, %s, %s, %s)", orders)
            cur.executemany("INSERT INTO order_lines VALUES (%s, %s, %s, %s)", lines)
            cur.executemany("INSERT INTO order_stage_log VALUES (%s, %s, %s, %s, %s)", logs)
            cur.executemany("INSERT INTO material_issues (order_id, description, raised_on, resolved_on) "
                            "VALUES (%s, %s, %s, %s)", issues)
        conn.commit()
    from .risk import refresh_snapshot          # compute risk for the fresh data
    with psycopg.connect(dsn, prepare_threshold=None) as conn:
        refresh_snapshot(conn)
    return len(orders)


SEED_LOCK = 724_001        # any constant; identifies the "seeding" advisory lock


def seed_if_empty(dsn):
    """Load the demo data the first time the app starts on an empty database.
    An advisory lock makes concurrent cold starts wait instead of seeding twice."""
    with psycopg.connect(dsn, autocommit=True, prepare_threshold=None) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (SEED_LOCK,))
        try:
            exists = conn.execute("SELECT to_regclass('public.app_meta') IS NOT NULL").fetchone()[0]
            if not exists:
                seed(dsn)
                return True
            return False
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (SEED_LOCK,))


if __name__ == "__main__":
    n = seed(os.environ.get("EXPORTOPS_DSN", "postgresql://postgres@localhost:5432/exportops"))
    print(f"seeded {n} orders (synthetic)")
