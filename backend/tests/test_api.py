"""API tests against a real, freshly seeded PostgreSQL database."""

import pytest

pytestmark = pytest.mark.db

GOOD_CSV = """order_id,buyer,country,port,order_date,ship_by,sku,qty,unit_price
NEW-1,Hudson Home Co,USA,New York,2026-11-18,2026-12-30,SH-TBL-01,40,52.00
NEW-1,Hudson Home Co,USA,New York,2026-11-18,2026-12-30,BR-LMP-01,100,34.50
NEW-2,Oslo Living AS,Norway,Oslo,2026-11-19,2027-01-15,TX-RUG-01,30,98.00
"""


def test_brief_names_risks_with_reasons_and_actions(client):
    b = client.get("/api/brief").json()
    assert b["date"] == "2026-11-20" and b["risk_counts"]["high"] >= 3
    assert all(a["reason"] and a["action"] for a in b["needs_attention"])
    assert "EO-2701" in [a["order_id"] for a in b["needs_attention"]]


def test_orders_are_sorted_riskiest_first_and_filterable(client):
    rows = client.get("/api/orders").json()
    levels = [r["risk"] for r in rows if r["risk"]]
    rank = {"high": 0, "medium": 1, "low": 2}
    assert levels == sorted(levels, key=rank.get)
    high = client.get("/api/orders", params={"risk": "high"}).json()
    assert high and all(r["risk"] == "high" for r in high)
    ny = client.get("/api/orders", params={"port": "New York"}).json()
    assert ny and all(r["port"] == "New York" for r in ny)


def test_order_detail(client):
    o = client.get("/api/orders/EO-2701").json()
    assert o["risk"]["level"] == "high" and o["risk"]["slack_days"] == -1
    assert {f["code"] for f in o["risk"]["flags"]} == {"stage_overdue", "will_miss_cutoff"}
    assert [s["code"] for s in o["stages"]] == ["cutting", "carving", "polishing", "finishing", "qc", "packing"]
    assert o["margin"]["revenue"] == 30 * 230 + 20 * 170
    assert client.get("/api/orders/NOPE").status_code == 404


def test_advancing_through_qc_to_shipped(client):
    # EO-2702 failed QC; a QC pass is required to move on.
    assert client.post("/api/orders/EO-2702/advance", json={}).status_code == 422
    assert client.post("/api/orders/EO-2702/advance", json={"qc_passed": True}).json()["now"] == "packing"
    after_qc = client.get("/api/orders/EO-2702").json()["risk"]
    assert after_qc["current_stage"] == "packing" and "qc_failed" not in {f["code"] for f in after_qc["flags"]}
    assert client.post("/api/orders/EO-2702/advance", json={}).json()["now"] == "ready to ship"
    assert client.post("/api/orders/EO-2702/advance", json={}).status_code == 409
    assert client.post("/api/orders/EO-2702/ship").json()["status"] == "shipped"
    assert client.post("/api/orders/EO-2702/ship").status_code == 409


def test_failed_qc_keeps_the_order_at_qc(client):
    client.post("/api/orders/EO-2702/advance", json={"qc_passed": False})
    o = client.get("/api/orders/EO-2702").json()
    assert o["risk"]["current_stage"] == "qc" and "qc_failed" in {f["code"] for f in o["risk"]["flags"]}


def test_material_issue_raises_risk_until_resolved(client):
    before = client.get("/api/orders/EO-2662").json()["risk"]
    issue = client.post("/api/orders/EO-2662/issues", json={"description": "Brass handles not delivered"}).json()
    during = client.get("/api/orders/EO-2662").json()["risk"]
    assert "material_issue" in {f["code"] for f in during["flags"]}
    client.post(f"/api/issues/{issue['id']}/resolve")
    after = client.get("/api/orders/EO-2662").json()["risk"]
    assert after["level"] == before["level"]
    assert client.post(f"/api/issues/{issue['id']}/resolve").status_code == 404


def test_reports(client):
    b = client.get("/api/reports/bottlenecks").json()
    assert b["bottleneck"] == "polishing"
    c = client.get("/api/reports/containers").json()
    assert c["containers_consolidated"] <= c["containers_separate"]
    planned = {o for g in c["groups"] for o in g["orders"]}
    assert {"EO-2701", "EO-2703"} <= set(c["needs_rebooking"]) and not planned & set(c["needs_rebooking"])
    m = client.get("/api/reports/margins").json()
    assert any(x["below_target"] for x in m) and all("margin_pct" in x for x in m)
    assert 0 <= client.get("/api/reports/on-time").json()["on_time_pct"] <= 100


def test_csv_import_creates_orders_buyers_and_risk(client):
    r = client.post("/api/import", files={"file": ("orders.csv", GOOD_CSV, "text/csv")})
    assert r.status_code == 200 and r.json() == {"imported": 2, "order_ids": ["NEW-1", "NEW-2"]}
    o = client.get("/api/orders/NEW-1").json()
    assert len(o["lines"]) == 2 and o["risk"]["current_stage"] == "cutting"
    assert client.get("/api/orders/NEW-2").json()["buyer"] == "Oslo Living AS"


def test_csv_import_is_all_or_nothing(client):
    bad = GOOD_CSV + "NEW-3,X,UK,Felixstowe,2026-11-20,2026-11-01,NOT-A-SKU,-5,abc\n"
    r = client.post("/api/import", files={"file": ("orders.csv", bad, "text/csv")})
    assert r.status_code == 422
    errors = r.json()["detail"]["errors"]
    assert len(errors) == 1 and errors[0].startswith("Line 5:")
    for problem in ("ship_by must be after", "qty must be more than 0", "unit_price must be a number", "unknown sku"):
        assert problem in errors[0]
    assert client.get("/api/orders/NEW-1").status_code == 404      # the good rows were not written either


def test_csv_import_rejects_duplicates_and_missing_columns(client):
    dup = "order_id,buyer,country,port,order_date,ship_by,sku,qty,unit_price\n" \
          "EO-2601,A,USA,New York,2026-11-01,2026-12-01,SH-TBL-01,1,10\n"
    assert "already exists" in client.post("/api/import", files={"file": ("a.csv", dup)}).json()["detail"]["errors"][0]
    r = client.post("/api/import", files={"file": ("a.csv", "order_id,qty\nX,1\n")})
    assert r.status_code == 422 and "Missing column" in r.json()["detail"]["errors"][0]


def test_orders_carry_volume_and_container_hint(client):
    rows = {r["id"]: r for r in client.get("/api/orders").json()}
    assert float(rows["EO-2701"]["cbm"]) == 30.5 and rows["EO-2701"]["containers"] == ["40ft"]
    detail = client.get("/api/orders/EO-2701").json()["shipment"]
    assert detail["cbm"] == 30.5 and detail["containers"][0]["type"] == "40ft"
