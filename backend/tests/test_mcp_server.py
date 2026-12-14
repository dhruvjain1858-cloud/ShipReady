"""The MCP server, exercised through a real MCP client connected in-process."""

import json

import anyio
import pytest
from mcp import Client

pytestmark = pytest.mark.db


def session(fn):
    import mcp_server

    async def main():
        async with Client(mcp_server.server) as c:
            return await fn(c)
    return anyio.run(main)


def text(result):
    return result.content[0].text


def test_lists_read_only_tools(client):
    tools = session(lambda c: c.list_tools()).tools
    assert {t.name for t in tools} == {"daily_brief", "list_orders", "get_order", "get_report", "run_sql"}
    assert all(t.annotations.read_only_hint for t in tools)


def test_get_order_explains_risk(client):
    r = session(lambda c: c.call_tool("get_order", {"order_id": "EO-2701"}))
    order = json.loads(text(r))
    assert not r.is_error and order["risk"]["level"] == "high" and order["risk"]["flags"][0]["action"]


def test_filters_and_reports(client):
    high = json.loads(text(session(lambda c: c.call_tool("list_orders", {"risk": "high"}))))
    assert high["count"] >= 1 and {o["risk"] for o in high["orders"]} == {"high"}
    b = json.loads(text(session(lambda c: c.call_tool("get_report", {"name": "bottlenecks"}))))
    assert b["bottleneck"] == "polishing"


def test_errors_are_tool_errors(client):
    r = session(lambda c: c.call_tool("get_order", {"order_id": "EO-0000"}))
    assert r.is_error and "No order EO-0000" in text(r)


def test_run_sql_is_guarded_and_read_only(client):
    ok = json.loads(text(session(lambda c: c.call_tool("run_sql", {"sql": "SELECT count(*) FROM orders"}))))
    assert ok["rows"] == [[70]]
    bad = session(lambda c: c.call_tool("run_sql", {"sql": "DELETE FROM orders"}))
    assert bad.is_error and "Blocked" in text(bad)
    logs = session(lambda c: c.call_tool("run_sql", {"sql": "SELECT * FROM ai_traces"}))
    assert logs.is_error                          # outside the read-only role's grants


def test_schema_resource(client):
    r = session(lambda c: c.read_resource("shipready://schema"))
    assert "risk_snapshot" in r.contents[0].text
