"""AI operations agent: answers questions by choosing and calling read-only tools.

    question -> LLM -> tool calls -> results back to the LLM -> ... -> final answer
                (at most MAX_STEPS rounds; every step is traced)

Tools: daily brief, order list, one order's full detail, four standard reports, and
ask_database, which hands a question to the guarded text-to-SQL copilot for anything
the fixed tools don't cover. The agent can only read; it never changes data.
"""

import json
import time
from dataclasses import dataclass, field

from . import copilot
from .llm import model_name, tokens_used
from .risk import today_from_db
from .tools import TOOLS, jsonable, run

MAX_STEPS = 6
MAX_RESULT_CHARS = 6000

SYSTEM = """You are ShipReady's operations assistant for an export manufacturer (handicraft furniture
and decor). Today is {today}. Answer the user's question using the tools.

- Get facts from tools; never invent order ids, numbers or dates.
- Prefer the specific tools; use ask_database only when they don't cover the question.
- If the data cannot answer (forecasts, opinions, things not stored), say so plainly.
- Answer in a few short lines or bullets. Name order ids, and for risky orders give the
  reason and the recommended action from the tool result."""


@dataclass
class AgentAnswer:
    ok: bool
    question: str
    answer: str = ""
    steps: list = field(default_factory=list)      # [{"tool", "args", "ok", "ms", "preview"}]
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None


def _tools(llm):
    def ask_database(conn, question):
        a = copilot.ask(llm, conn, question)
        if a.cannot_answer:
            return {"cannot_answer": a.cannot_answer}
        if not a.ok:
            return {"error": a.error}
        return {"sql": a.sql, "columns": a.columns, "rows": jsonable(a.rows[:25]), "row_count": len(a.rows)}

    extra = {"name": "ask_database", "fn": ask_database,
             "description": "Answer a data question the other tools don't cover by running one checked, "
                            "read-only SQL query (written for you from the question). Returns rows.",
             "schema": {"type": "object", "properties": {"question": {"type": "string"}},
                        "required": ["question"]}}
    return TOOLS + [extra]


def ask(llm, conn, question):
    question = question.strip()
    ans = AgentAnswer(ok=False, question=question)
    tools = _tools(llm)
    by_name = {t["name"]: t for t in tools}
    system = SYSTEM.format(today=today_from_db(conn).isoformat())
    messages = [{"role": "user", "content": question}]
    start = tokens_used(llm)
    try:
        return _loop(llm, conn, ans, system, messages, tools, by_name)
    finally:
        end = tokens_used(llm)
        ans.input_tokens, ans.output_tokens = end[0] - start[0], end[1] - start[1]


def _loop(llm, conn, ans, system, messages, tools, by_name):
    for _ in range(MAX_STEPS):
        turn = llm.chat(system, messages, tools)
        ans.llm_calls += 1
        if not turn.tool_calls:
            ans.ok, ans.answer = True, turn.text.strip()
            if not ans.answer:
                ans.ok, ans.error = False, "The model returned an empty answer."
            return ans
        messages.append({"role": "assistant", "text": turn.text, "tool_calls": turn.tool_calls})
        results = []
        for call in turn.tool_calls:
            t0 = time.perf_counter()
            ok, result = run(by_name, call["name"], call["args"], conn)
            text = result if isinstance(result, str) else json.dumps(result, default=str)
            if len(text) > MAX_RESULT_CHARS:
                text = text[:MAX_RESULT_CHARS] + " …(truncated)"
            ans.steps.append({"tool": call["name"], "args": call["args"], "ok": ok,
                              "ms": round((time.perf_counter() - t0) * 1000), "preview": text[:160]})
            results.append({"id": call["id"], "name": call["name"], "content": text})
        messages.append({"role": "tool", "results": results})
    ans.error = f"Stopped after {MAX_STEPS} rounds of tool calls without a final answer."
    return ans


def outcome(ans):
    if not ans.ok:
        return "failed"
    refusal = ("can't answer", "cannot answer", "not stored", "don't have", "do not have", "not available")
    return "refused" if any(r in ans.answer.lower() for r in refusal) else "answered"


def trace_fields(ans, llm, latency_ms):
    return dict(kind="agent", question=ans.question, outcome=outcome(ans), answer=ans.answer, error=ans.error,
                steps=ans.steps, model=model_name(llm), llm_calls=ans.llm_calls,
                input_tokens=ans.input_tokens, output_tokens=ans.output_tokens, latency_ms=latency_ms)
