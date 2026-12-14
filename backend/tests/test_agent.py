"""Agent, tool and tracing tests with a scripted fake LLM (no API key, no network)."""

import json

import psycopg
import pytest

from app import agent, llm as llm_mod
from app.llm import Turn
from tests.conftest import TEST_DSN

pytestmark = pytest.mark.db


class ScriptedChat:
    """Plays back a fixed list of turns; records what the agent sent; reports fake token usage."""

    model = "scripted"

    def __init__(self, *turns, sql_replies=()):
        self.turns, self.sql_replies, self.seen = list(turns), list(sql_replies), []
        self.usage = {"input": 0, "output": 0}

    def chat(self, system, messages, tools):
        self.seen.append(json.loads(json.dumps(messages, default=str)))
        self.usage["input"] += 100
        self.usage["output"] += 10
        return self.turns.pop(0)

    def complete(self, system, user):          # used by the ask_database tool (text-to-SQL copilot)
        return self.sql_replies.pop(0)


def call(tool, i=1, **args):
    return Turn("", [{"id": f"c{i}", "name": tool, "args": args}])


@pytest.fixture
def conn(client):
    with psycopg.connect(TEST_DSN, autocommit=True) as c:
        yield c


def last_tool_result(fake):
    return fake.seen[-1][-1]["results"][0]["content"]


def test_uses_a_tool_then_answers(conn):
    fake = ScriptedChat(call("get_order", order_id="eo-2701"), Turn("EO-2701 is high risk."))
    a = agent.ask(fake, conn, "Why is EO-2701 at risk?")
    assert a.ok and a.answer == "EO-2701 is high risk."
    assert a.steps[0]["tool"] == "get_order" and a.steps[0]["ok"]
    result = json.loads(last_tool_result(fake))
    assert result["id"] == "EO-2701" and result["risk"]["level"] == "high"
    assert all(f["reason"] and f["action"] for f in result["risk"]["flags"])
    assert (a.llm_calls, a.input_tokens, a.output_tokens) == (2, 200, 20)


def test_tool_errors_go_back_to_the_model_so_it_can_recover(conn):
    fake = ScriptedChat(call("get_order", order_id="EO-0000"), call("no_such_tool", 2),
                        call("get_report", 3, name="weather"), Turn("Sorry."))
    a = agent.ask(fake, conn, "?")
    assert a.ok and [s["ok"] for s in a.steps] == [False, False, False]
    assert "No order EO-0000" in a.steps[0]["preview"]
    assert "no tool called" in a.steps[1]["preview"]
    assert "Unknown report" in a.steps[2]["preview"]


def test_wrong_arguments_are_reported_not_raised(conn):
    fake = ScriptedChat(call("get_order", colour="red"), Turn("ok"))
    a = agent.ask(fake, conn, "?")
    assert not a.steps[0]["ok"] and "bad arguments" in a.steps[0]["preview"]


def test_filters_and_reports(conn):
    fake = ScriptedChat(Turn("", [{"id": "a", "name": "list_orders", "args": {"risk": "high"}},
                                  {"id": "b", "name": "get_report", "args": {"name": "bottlenecks"}}]),
                        Turn("done"))
    a = agent.ask(fake, conn, "What should I worry about?")
    results = {r["name"]: json.loads(r["content"]) for r in fake.seen[-1][-1]["results"]}
    assert {o["risk"] for o in results["list_orders"]["orders"]} == {"high"}
    assert results["get_report"]["bottleneck"] == "polishing"
    assert len(a.steps) == 2


def test_ask_database_uses_the_guarded_sql_copilot(conn):
    fake = ScriptedChat(call("ask_database", question="How many buyers?"), Turn("10 buyers."),
                        sql_replies=[json.dumps({"sql": "SELECT count(*) FROM buyers", "explanation": "x"})])
    a = agent.ask(fake, conn, "How many buyers do we have?")
    assert a.ok and json.loads(last_tool_result(fake))["rows"] == [[10]]


def test_ask_database_cannot_write(conn):
    bad = json.dumps({"sql": "DELETE FROM orders", "explanation": "x"})
    fake = ScriptedChat(call("ask_database", question="delete everything"), Turn("I couldn't."),
                        sql_replies=[bad, bad, bad])
    agent.ask(fake, conn, "Delete all orders")
    assert "error" in json.loads(last_tool_result(fake))
    assert conn.execute("SELECT count(*) FROM orders").fetchone()[0] == 70


def test_stops_after_max_steps(conn):
    fake = ScriptedChat(*[call("daily_brief", i) for i in range(agent.MAX_STEPS)])
    a = agent.ask(fake, conn, "loop forever")
    assert not a.ok and "Stopped after" in a.error and agent.outcome(a) == "failed"


def test_api_runs_the_agent_and_traces_it(client, monkeypatch):
    fake = ScriptedChat(call("daily_brief"), Turn("2 orders need attention."))
    monkeypatch.setattr("app.main.client_from_env", lambda: fake)
    r = client.post("/api/agent", json={"question": "What needs attention today?"})
    assert r.status_code == 200 and r.json()["answer"] == "2 orders need attention."
    t = client.get("/api/ai/traces").json()
    assert t["summary"]["calls"] == 1 and t["summary"]["answered"] == 1
    assert t["tools"] == [{"tool": "daily_brief", "calls": 1, "errors": 0}]
    assert t["recent"][0]["input_tokens"] == 200 and t["recent"][0]["model"] == "scripted"


def test_api_traces_the_sql_copilot_too(client, monkeypatch):
    fake = ScriptedChat(sql_replies=[json.dumps({"sql": None, "cannot_answer": "Not stored."})])
    monkeypatch.setattr("app.main.client_from_env", lambda: fake)
    assert client.post("/api/copilot", json={"question": "Will it rain in Hamburg?"}).status_code == 200
    assert client.get("/api/ai/traces").json()["recent"][0]["outcome"] == "refused"


def test_daily_limit(client, monkeypatch):
    monkeypatch.setattr("app.main.AI_DAILY_LIMIT", 1)
    monkeypatch.setattr("app.main.client_from_env",
                        lambda: ScriptedChat(Turn("hi"), Turn("hi")))
    assert client.post("/api/agent", json={"question": "hello?"}).status_code == 200
    assert client.post("/api/agent", json={"question": "hello?"}).status_code == 429


# ---- provider formats (network replaced by a fake _post) ------------------------------

def test_openai_tool_calling_format(monkeypatch):
    sent = {}

    def fake_post(url, headers, body, timeout=60):
        sent.update(body)
        return {"usage": {"prompt_tokens": 7, "completion_tokens": 3}, "choices": [{"message": {
            "content": None, "tool_calls": [{"id": "t1", "type": "function",
                                             "function": {"name": "get_order", "arguments": '{"order_id": "EO-1"}'}}]}}]}

    monkeypatch.setattr(llm_mod, "_post", fake_post)
    c = llm_mod.OpenAICompatible("m")
    history = [{"role": "user", "content": "q"},
               {"role": "assistant", "text": "", "tool_calls": [{"id": "t0", "name": "daily_brief", "args": {}}]},
               {"role": "tool", "results": [{"id": "t0", "name": "daily_brief", "content": "{}"}]}]
    turn = c.chat("sys", history, [{"name": "get_order", "description": "d", "schema": {"type": "object"}}])
    assert turn.tool_calls == [{"id": "t1", "name": "get_order", "args": {"order_id": "EO-1"}}]
    assert [m["role"] for m in sent["messages"]] == ["system", "user", "assistant", "tool"]
    assert sent["messages"][3]["tool_call_id"] == "t0" and sent["tools"][0]["function"]["name"] == "get_order"
    assert c.usage == {"input": 7, "output": 3}


def test_anthropic_tool_calling_format(monkeypatch):
    sent = {}

    def fake_post(url, headers, body, timeout=60):
        sent.update(body)
        return {"usage": {"input_tokens": 5, "output_tokens": 2}, "content": [
            {"type": "text", "text": "Checking."},
            {"type": "tool_use", "id": "u1", "name": "list_orders", "input": {"risk": "high"}}]}

    monkeypatch.setattr(llm_mod, "_post", fake_post)
    c = llm_mod.Anthropic("m", "key")
    history = [{"role": "user", "content": "q"},
               {"role": "assistant", "text": "", "tool_calls": [{"id": "u0", "name": "daily_brief", "args": {}}]},
               {"role": "tool", "results": [{"id": "u0", "name": "daily_brief", "content": "{}"}]}]
    turn = c.chat("sys", history, [{"name": "list_orders", "description": "d", "schema": {"type": "object"}}])
    assert turn.text == "Checking." and turn.tool_calls[0]["args"] == {"risk": "high"}
    assert sent["system"] == "sys" and sent["messages"][2]["content"][0]["tool_use_id"] == "u0"
    assert sent["tools"][0]["input_schema"] == {"type": "object"} and c.usage == {"input": 5, "output": 2}
