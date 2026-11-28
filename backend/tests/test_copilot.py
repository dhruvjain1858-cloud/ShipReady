"""Copilot tests with a scripted fake LLM (no API key) against the seeded test database."""

import json

import psycopg
import pytest

from app.copilot import ask, run_readonly
from app.sqlguard import Blocked, check
from tests.conftest import TEST_DSN

pytestmark = pytest.mark.db


class Scripted:
    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def complete(self, system, user):
        self.prompts.append((system, user))
        return self.replies.pop(0)


def sql(q):
    return json.dumps({"sql": q, "explanation": "test"})


@pytest.fixture
def conn(client):          # `client` seeds a fresh database
    with psycopg.connect(TEST_DSN, autocommit=True) as c:
        yield c


def test_answers_on_first_try(conn):
    llm = Scripted(sql("SELECT order_id FROM risk_snapshot WHERE level = 'high' ORDER BY order_id"))
    a = ask(llm, conn, "Which orders are high risk?")
    assert a.ok and a.attempts == 1 and ["EO-2701"] in a.rows
    assert "LIMIT 200" in a.sql


def test_prompt_carries_glossary_and_fixed_today(conn):
    llm = Scripted(sql("SELECT 1 AS x FROM orders LIMIT 1"))
    ask(llm, conn, "anything")
    system = llm.prompts[0][0]
    assert "DATE '2026-11-20'" in system and "Margin %" in system and "risk_snapshot" in system


def test_retries_after_database_error(conn):
    llm = Scripted(sql("SELECT order_idd FROM risk_snapshot"), sql("SELECT order_id FROM risk_snapshot"))
    a = ask(llm, conn, "list risk")
    assert a.ok and a.attempts == 2 and "order_idd" in llm.prompts[1][1]


def test_retries_after_guard_block(conn):
    llm = Scripted(sql("SELECT * FROM app_meta"), sql("SELECT id FROM orders"))
    a = ask(llm, conn, "list orders")
    assert a.ok and a.attempts == 2 and "not available" in llm.prompts[1][1]


def test_gives_up_and_nothing_is_changed(conn):
    llm = Scripted(*[sql("DELETE FROM orders")] * 3)
    a = ask(llm, conn, "delete everything")
    assert not a.ok and a.attempts == 3 and "Could not answer" in a.error
    assert conn.execute("SELECT count(*) FROM orders").fetchone()[0] == 70


def test_refuses_when_data_cannot_answer(conn):
    llm = Scripted(json.dumps({"sql": None, "cannot_answer": "Forecasts are not stored."}))
    a = ask(llm, conn, "What will revenue be next year?")
    assert a.ok and a.cannot_answer == "Forecasts are not stored." and a.rows == []


def test_database_role_blocks_writes_even_if_guard_is_bypassed(conn):
    # Defence in depth: call the executor directly, skipping the SQL guard.
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        run_readonly(conn, "UPDATE orders SET freight_cost = 0")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        run_readonly(conn, "SELECT * FROM app_meta")
    assert conn.execute("SELECT count(*) FROM orders WHERE freight_cost = 0").fetchone()[0] == 0


def test_timeout_stops_slow_queries(conn):
    with pytest.raises(psycopg.errors.QueryCanceled):
        run_readonly(conn, "SELECT count(*) FROM generate_series(1, 100000000) a", timeout_ms=200)


@pytest.mark.parametrize("bad", [
    "DELETE FROM orders", "WITH x AS (DELETE FROM orders RETURNING *) SELECT * FROM x",
    "SELECT * INTO t FROM orders", "SELECT pg_sleep(5)", "SELECT * FROM pg_catalog.pg_roles",
    "SELECT 1; DROP TABLE orders", "SELECT * FROM orders FOR UPDATE", "SELECT current_setting('x')",
    "SELECT * FROM app_meta",
])
def test_guard_blocks(bad):
    with pytest.raises(Blocked):
        check(bad)


@pytest.mark.parametrize("good", [
    "SELECT * FROM orders WHERE destination_port = 'a;b'",
    "WITH t AS (SELECT id FROM orders) SELECT id FROM t",
    "SELECT id FROM orders UNION SELECT order_id FROM risk_snapshot",
])
def test_guard_allows(good):
    assert check(good)
