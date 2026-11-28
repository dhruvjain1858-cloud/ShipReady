"""Public demo mode: what the deployed site does differently."""

import pytest

import app.main as main

pytestmark = pytest.mark.db

CSV_HEAD = "order_id,buyer,country,port,order_date,ship_by,sku,qty,unit_price\n"


@pytest.fixture
def demo(client, monkeypatch):
    monkeypatch.setattr(main, "DEMO", True)
    monkeypatch.setattr(main, "PUBLIC_COPILOT", False)
    return client


def test_copilot_is_off_in_public_demo(demo):
    r = demo.post("/api/copilot", json={"question": "which orders are late?"})
    assert r.status_code == 503 and "switched off" in r.json()["detail"]
    meta = demo.get("/api/meta").json()
    assert meta["demo"] is True and meta["copilot"] is False


def test_reset_restores_data_and_is_rate_limited(demo):
    demo.post("/api/orders/EO-2702/advance", json={"qc_passed": True})
    assert demo.get("/api/demo/reset").json() == {"reset": True}
    assert demo.get("/api/orders/EO-2702").json()["risk"]["current_stage"] == "qc"   # back to the seeded state
    assert demo.get("/api/demo/reset").json()["reset"] is False


def test_reset_requires_cron_secret_when_set(demo, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    assert demo.get("/api/demo/reset").status_code == 401
    assert demo.get("/api/demo/reset", headers={"authorization": "Bearer s3cret"}).status_code == 200


def test_reset_does_not_exist_outside_demo(client):
    assert client.get("/api/demo/reset").status_code == 404


def test_demo_import_limits(demo, monkeypatch):
    rows = "".join(f"D-{i},A,UK,Felixstowe,2026-11-18,2026-12-30,SH-TBL-01,1,50\n" for i in range(60))
    r = demo.post("/api/import", files={"file": ("a.csv", CSV_HEAD + rows)})
    assert r.status_code == 413
    monkeypatch.setattr(main, "DEMO_MAX_ORDERS", 70)                 # seeded data already has 70
    r = demo.post("/api/import", files={"file": ("a.csv", CSV_HEAD + rows.splitlines(True)[0])})
    assert r.status_code == 409


def test_empty_database_is_seeded_once(client):
    import psycopg

    from app.seed import seed_if_empty
    from tests.conftest import TEST_DSN
    with psycopg.connect(TEST_DSN, autocommit=True) as c:
        c.execute("DROP TABLE app_meta CASCADE")
    assert seed_if_empty(TEST_DSN) is True
    assert seed_if_empty(TEST_DSN) is False


def test_health_and_clear_error_without_a_database(client, monkeypatch):
    import app.db as dbmod
    assert client.get("/api/health").json()["ok"] is True
    monkeypatch.setattr(dbmod, "SERVERLESS", True)
    monkeypatch.setattr(dbmod, "CONFIGURED_DSN", None)
    r = client.get("/api/brief")
    assert r.status_code == 503 and "Storage tab" in r.json()["detail"]
    assert client.get("/api/health").json()["database_configured"] is False
