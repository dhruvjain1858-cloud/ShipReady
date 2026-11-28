"""Copilot accuracy eval: 35 answerable questions + 5 it must refuse.

    python -m app.seed                                   # the eval needs the standard demo data
    EXPORTOPS_LLM=openai OPENAI_API_KEY=... EXPORTOPS_BASE_URL=https://api.groq.com/openai/v1 \\
        EXPORTOPS_MODEL=llama-3.3-70b-versatile python evals/run_eval.py
    python evals/run_eval.py --oracle                    # checks the harness itself: must score 40/40

An answerable question is correct when the copilot's rows match the rows of a
hand-written gold query (column names, extra columns and row order are ignored
unless the question asks for an order). An unanswerable question is correct only
when the copilot refuses instead of guessing.
"""

import argparse
import datetime
import decimal
import itertools
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.copilot import ask  # noqa: E402
from app.llm import client_from_env  # noqa: E402

HERE = Path(__file__).parent


def norm(v):
    if isinstance(v, (int, float, decimal.Decimal)) and not isinstance(v, bool):
        return round(float(v), 1)
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.isoformat()[:10]
    return v


def rows_match(gold, pred, ordered):
    gold = [tuple(norm(v) for v in r) for r in gold]
    pred = [tuple(norm(v) for v in r) for r in pred]
    if not gold or not pred or len(gold) != len(pred):
        return gold == pred
    width = len(gold[0])
    if len(pred[0]) < width:
        return False
    for cols in itertools.permutations(range(len(pred[0])), width):
        projected = [tuple(r[i] for i in cols) for r in pred]
        if (projected == gold) if ordered else (Counter(projected) == Counter(gold)):
            return True
    return False


class Oracle:
    def __init__(self, questions):
        self.gold = {q["question"]: q["gold_sql"] for q in questions}

    def complete(self, system, user):
        q = user.split("Question: ", 1)[1].split("\n", 1)[0]
        sql = self.gold[q]
        return json.dumps({"sql": sql, "explanation": "gold"} if sql else {"sql": None, "cannot_answer": "not stored"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dsn", default=os.environ.get("EXPORTOPS_DSN", "postgresql://postgres@localhost:5432/exportops"))
    ap.add_argument("--oracle", action="store_true")
    args = ap.parse_args()
    questions = [json.loads(l) for l in (HERE / "questions.jsonl").read_text().splitlines()]
    llm = Oracle(questions) if args.oracle else client_from_env()
    if llm is None:
        sys.exit("Set EXPORTOPS_LLM and an API key, or use --oracle.")

    results, t0 = [], time.perf_counter()
    with psycopg.connect(args.dsn, autocommit=True) as conn:
        for q in questions:
            ans = ask(llm, conn, q["question"])
            if q["gold_sql"] is None:
                correct = ans.ok and ans.cannot_answer is not None
            else:
                gold = conn.execute(q["gold_sql"]).fetchall()
                correct = ans.ok and ans.cannot_answer is None and rows_match(gold, ans.rows, q["ordered"])
            results.append({"id": q["id"], "difficulty": q["difficulty"], "correct": correct,
                            "attempts": ans.attempts, "sql": ans.sql, "refused": ans.cannot_answer,
                            "error": ans.error})
            print(f"{'PASS' if correct else 'FAIL'}  #{q['id']:<3} {q['difficulty']:<12} "
                  f"attempts={ans.attempts}  {q['question'][:58]}")

    def pct(rs):
        k = sum(r["correct"] for r in rs)
        return f"{k}/{len(rs)} ({100 * k / len(rs):.0f}%)"

    print("\noverall:", pct(results))
    for d in ("easy", "medium", "hard", "unanswerable"):
        print(f"  {d:<13}", pct([r for r in results if r["difficulty"] == d]))
    print("  correct only after self-correction:", sum(r["correct"] and r["attempts"] > 1 for r in results))
    print(f"  time: {time.perf_counter() - t0:.1f}s")
    (HERE / "results.json").write_text(json.dumps(results, indent=2, default=str))


if __name__ == "__main__":
    main()
