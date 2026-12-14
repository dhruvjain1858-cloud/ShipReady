"""ShipReady MCP server: lets Claude Desktop, Claude Code or any MCP client work with the
export-operations data through the same read-only tools the built-in agent uses.

    EXPORTOPS_DSN=postgresql://... python mcp_server.py          # stdio transport

Claude Desktop config (claude_desktop_config.json):
    {"mcpServers": {"shipready": {"command": "python", "args": ["/path/to/backend/mcp_server.py"],
                                  "env": {"EXPORTOPS_DSN": "postgresql://..."}}}}

The client's own model does the reasoning, so instead of ask_database this server offers
run_sql: the model writes a SELECT, which passes the same SQL guard and runs as the same
read-only role, in a read-only transaction with a 3 s timeout, as the copilot's queries.
"""

import json
import os
import sys
from pathlib import Path
from typing import Literal

import psycopg
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

sys.path.insert(0, str(Path(__file__).resolve().parent))
from app import tools  # noqa: E402
from app.copilot import GLOSSARY, SCHEMA, CopilotUnavailable, run_readonly  # noqa: E402
from app.sqlguard import Blocked, check  # noqa: E402

DSN = os.environ.get("EXPORTOPS_DSN") or os.environ.get("DATABASE_URL") or "postgresql://postgres@localhost:5432/exportops"
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)

server = MCPServer("shipready", instructions=(
    "Export-operations data for a handicraft furniture and decor manufacturer: orders, production "
    "stages, delivery risk, margins, containers. All tools are read-only. Start with daily_brief or "
    "list_orders; use get_order for the reason and recommended action behind an order's risk."))


def _call(tool, **args):
    with psycopg.connect(DSN, autocommit=True, prepare_threshold=None) as conn:
        ok, result = tools.run({t["name"]: t for t in tools.TOOLS}, tool, args, conn)
    if not ok:
        raise ToolError(result.removeprefix("error: "))
    return json.dumps(result, default=str)


def _describe(name):
    return next(t["description"] for t in tools.TOOLS if t["name"] == name)


@server.tool(description=_describe("daily_brief"), annotations=READ_ONLY)
def daily_brief() -> str:
    return _call("daily_brief")


@server.tool(description=_describe("list_orders"), annotations=READ_ONLY)
def list_orders(risk: Literal["high", "medium", "low"] | None = None, port: str | None = None,
                status: Literal["in_production", "ready", "shipped"] | None = None) -> str:
    return _call("list_orders", risk=risk, port=port, status=status)


@server.tool(description=_describe("get_order"), annotations=READ_ONLY)
def get_order(order_id: str) -> str:
    return _call("get_order", order_id=order_id)


@server.tool(description=_describe("get_report"), annotations=READ_ONLY)
def get_report(name: Literal["bottlenecks", "margins", "containers", "on_time"]) -> str:
    return _call("get_report", name=name)


@server.tool(description="Run one read-only PostgreSQL SELECT against the operations data. Read the "
                         "shipready://schema resource first for tables and business terms. Max 200 rows.",
             annotations=READ_ONLY)
def run_sql(sql: str) -> str:
    try:
        safe = check(sql.strip().rstrip(";"))
    except Blocked as e:
        raise ToolError(f"Blocked by the SQL guard: {e}") from None
    with psycopg.connect(DSN, autocommit=True, prepare_threshold=None) as conn:
        try:
            columns, rows = run_readonly(conn, safe)
        except CopilotUnavailable:
            raise
        except psycopg.Error as e:
            raise ToolError(f"Database error: {str(e).strip().splitlines()[0][:300]}") from None
    return json.dumps({"sql": safe, "columns": columns, "rows": tools.jsonable(rows)}, default=str)


@server.resource("shipready://schema", name="schema", description="Tables, columns and business terms",
                 mime_type="text/plain")
def schema() -> str:
    return f"Schema:\n{SCHEMA}\n\nBusiness terms:\n{GLOSSARY}"


if __name__ == "__main__":
    server.run()
