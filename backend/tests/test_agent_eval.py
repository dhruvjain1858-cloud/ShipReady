"""The agent eval's scoring must catch wrong answers, not just pass right ones."""

import json
import sys
from pathlib import Path

from app.agent import AgentAnswer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))
from run_agent_eval import score  # noqa: E402

CASES = {c["id"]: c for c in map(json.loads, (Path(__file__).resolve().parents[1] / "evals" /
                                              "agent_cases.jsonl").read_text().splitlines())}


def answer(text, *tools, ok=True):
    return AgentAnswer(ok=ok, question="q", answer=text, steps=[{"tool": t, "ok": True} for t in tools])


def test_right_answer_passes():
    assert score(CASES["on-time"], answer("Overall on-time rate is 77.5%.", "get_report")) == (True, True)


def test_missing_fact_fails():
    assert score(CASES["high-risk"], answer("EO-2703 and EO-2701 are high risk.", "list_orders"))[1] is False


def test_wrong_tool_fails():
    assert score(CASES["why-risk"], answer("EO-2701 is stuck in polishing; move it up the queue.",
                                           "daily_brief"))[0] is False


def test_guessing_instead_of_refusing_fails():
    assert score(CASES["forecast"], answer("Revenue next quarter will be about $120,000."))[1] is False
    assert score(CASES["forecast"], answer("I can't forecast revenue; the data has no forecasts.")) == (True, True)


def test_thousands_separators_are_ignored():
    assert score(CASES["buyer-revenue"], answer("Hudson Home Co: $10,123 in total.", "ask_database")) == (True, True)


def test_failed_run_fails():
    assert score(CASES["on-time"], answer("", "get_report", ok=False))[1] is False
