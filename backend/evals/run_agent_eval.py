"""Agent eval: 20 questions - 15 it must answer correctly, 5 it must decline or say it can't find.

    python -m app.seed                                    # needs the standard demo data
    EXPORTOPS_LLM=openai OPENAI_API_KEY=... EXPORTOPS_BASE_URL=https://api.groq.com/openai/v1 \\
        EXPORTOPS_MODEL=llama-3.3-70b-versatile python evals/run_agent_eval.py --min-score 0.8
    python evals/run_agent_eval.py --scripted             # checks the harness and tools: must be 20/20

Each case is scored on two things:
  tool choice - it called at least one of the expected tools (refusal cases: any or none)
  answer      - every required fact is in the answer (order ids, numbers), or, for the
                cases it can't answer, it says so instead of guessing.
A case passes only when both are right. --min-score makes the run fail below a pass rate,
so a prompt or model change that makes the agent worse is caught before release.
Results are written to evals/results/ so runs can be compared.
"""

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import agent  # noqa: E402
from app.llm import Turn, client_from_env, model_name  # noqa: E402

HERE = Path(__file__).parent
REFUSAL = ("can't", "cannot", "can not", "don't have", "do not have", "not available", "no data", "not stored",
           "isn't stored", "unable", "doesn't include", "does not include", "not possible", "no order",
           "not found", "couldn't find", "could not find", "does not exist", "doesn't exist", "no record",
           "no information", "not in the data", "isn't in", "is not in")


def normalise(text):
    return re.sub(r"(?<=\d),(?=\d{3})", "", text).lower()      # 10,123 -> 10123


def score(case, ans):
    called = {s["tool"] for s in ans.steps}
    tools_ok = bool(not case["tools"] or called & set(case["tools"]) or (case.get("refuse") and not called))
    text = normalise(ans.answer)
    if case.get("refuse"):
        answer_ok = ans.ok and any(r in text for r in REFUSAL)
    else:
        answer_ok = (ans.ok and all(normalise(x) in text for x in case.get("include", []))
                     and (not case.get("include_any") or any(normalise(x) in text for x in case["include_any"])))
    return tools_ok, answer_ok


class Scripted:
    """Calls each case's reference tools, then answers with their raw results.
    Proves every required fact is reachable through the tools, without an API key."""

    model = "scripted"

    def __init__(self, case):
        self.case, self.round = case, 0

    def chat(self, system, messages, tools):
        self.round += 1
        if self.round == 1 and self.case["script"]:
            return Turn("", [{"id": f"s{i}", "name": s["tool"], "args": s["args"]}
                             for i, s in enumerate(self.case["script"])])
        if self.case.get("refuse"):
            return Turn("I can't answer that from the data.")
        return Turn(" ".join(r["content"] for m in messages if m["role"] == "tool" for r in m["results"]))

    def complete(self, system, user):         # ask_database -> the case's reference SQL
        return json.dumps({"sql": self.case["gold_sql"], "explanation": "reference"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dsn", default=os.environ.get("EXPORTOPS_DSN", "postgresql://postgres@localhost:5432/exportops"))
    ap.add_argument("--scripted", action="store_true")
    ap.add_argument("--min-score", type=float, default=0.0, help="fail if the pass rate is below this (0-1)")
    ap.add_argument("--only", help="run one case id")
    args = ap.parse_args()
    cases = [json.loads(l) for l in (HERE / "agent_cases.jsonl").read_text().splitlines() if l.strip()]
    if args.only:
        cases = [c for c in cases if c["id"] == args.only]
    llm = None if args.scripted else client_from_env()
    if llm is None and not args.scripted:
        sys.exit("Set EXPORTOPS_LLM and an API key, or use --scripted.")

    results = []
    with psycopg.connect(args.dsn, autocommit=True, prepare_threshold=None) as conn:
        for case in cases:
            model = Scripted(case) if args.scripted else llm
            t0 = time.perf_counter()
            try:
                ans = agent.ask(model, conn, case["question"])
            except Exception as e:                       # an API failure counts as a failed case
                ans = agent.AgentAnswer(ok=False, question=case["question"], error=f"{type(e).__name__}: {e}")
            ms = round((time.perf_counter() - t0) * 1000)
            tools_ok, answer_ok = score(case, ans)
            results.append({"id": case["id"], "pass": tools_ok and answer_ok, "tools_ok": tools_ok,
                            "answer_ok": answer_ok, "tools_called": [s["tool"] for s in ans.steps],
                            "tool_errors": sum(not s["ok"] for s in ans.steps), "llm_calls": ans.llm_calls,
                            "tokens": ans.input_tokens + ans.output_tokens, "ms": ms,
                            "answer": ans.answer[:600], "error": ans.error})
            mark = "PASS" if tools_ok and answer_ok else "FAIL"
            print(f"{mark}  {case['id']:<16} tools={','.join(results[-1]['tools_called']) or '-'}"
                  + ("" if answer_ok else "   <- answer missing required facts")
                  + ("" if tools_ok else "   <- wrong tools"))

    n = len(results)
    passed = sum(r["pass"] for r in results)
    rate = passed / n if n else 0
    summary = {"model": "scripted" if args.scripted else model_name(llm), "cases": n, "passed": passed,
               "pass_rate": round(rate, 3),
               "tool_choice": round(sum(r["tools_ok"] for r in results) / n, 3),
               "answer_accuracy": round(sum(r["answer_ok"] for r in results) / n, 3),
               "refusals_correct": f"{sum(r['pass'] for r, c in zip(results, cases) if c.get('refuse'))}"
                                   f"/{sum(1 for c in cases if c.get('refuse'))}",
               "avg_llm_calls": round(sum(r["llm_calls"] for r in results) / n, 2),
               "avg_tokens": round(sum(r["tokens"] for r in results) / n),
               "avg_latency_ms": round(sum(r["ms"] for r in results) / n)}
    print("\n" + "\n".join(f"  {k}: {v}" for k, v in summary.items()))
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    name = re.sub(r"[^\w.-]+", "_", summary["model"])
    (out / f"agent-{name}.json").write_text(json.dumps({"summary": summary, "results": results}, indent=2))
    if rate < args.min_score:
        sys.exit(f"FAILED: pass rate {rate:.0%} is below the minimum {args.min_score:.0%}")


if __name__ == "__main__":
    main()
