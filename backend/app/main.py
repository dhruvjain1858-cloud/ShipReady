"""ExportOps Intelligence API.

    uvicorn app.main:app --reload       (from backend/, with EXPORTOPS_DSN set)

Every write recomputes the risk snapshot in the same request, so the order list,
the reports and the copilot always see current risk.
"""

import asyncio
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, copilot, db, reports, tracing
from .importer import ImportError_, import_csv
from .llm import LLMError, client_from_env, model_name, tokens_used
from .seed import seed, seed_if_empty
from .risk import assess, load_open_orders, load_stages, refresh_snapshot, today_from_db

MAX_UPLOAD_BYTES = 1_000_000
# Public demo (on by default on Vercel): data loads itself on first visit, a daily job
# resets it, and the AI copilot is off so visitors can't spend the owner's API credit.
DEMO = os.environ.get("EXPORTOPS_DEMO") == "1" or db.SERVERLESS
PUBLIC_COPILOT = os.environ.get("EXPORTOPS_PUBLIC_COPILOT") == "1"
AI_DAILY_LIMIT = int(os.environ.get("EXPORTOPS_AI_DAILY_LIMIT", "200"))   # caps API spend per 24 h
RESET_MIN_INTERVAL_S = 3600
DEMO_MAX_IMPORT_ROWS = 50        # public demo: small imports only,
DEMO_MAX_ORDERS = 300            # and a ceiling so visitors can't fill the free database
_data_checked = False


@asynccontextmanager
async def lifespan(app):
    yield
    db.close()


app = FastAPI(title="ShipReady", lifespan=lifespan)


@app.get("/api/health")
def health():
    """Says what is configured, without touching the database, so a broken deploy is easy to diagnose."""
    return {"ok": True, "demo": DEMO, "serverless": db.SERVERLESS,
            "database_configured": bool(db.CONFIGURED_DSN)}


@app.middleware("http")
async def ensure_demo_data(request: Request, call_next):
    """In demo mode, load the demo data the first time an empty database is used."""
    global _data_checked
    path = request.url.path
    if not path.startswith("/api/") or path == "/api/health":
        return await call_next(request)
    if db.SERVERLESS and not db.CONFIGURED_DSN:
        return JSONResponse({"detail": "No database is connected. In Vercel, open the project's Storage tab, "
                                       "connect a Neon database, then redeploy."}, status_code=503)
    if DEMO and not _data_checked:
        try:
            await asyncio.to_thread(seed_if_empty, db.DSN)
        except Exception as e:                    # report it instead of crashing the function
            return JSONResponse({"detail": f"Could not prepare the demo database: {type(e).__name__}: "
                                           f"{str(e).splitlines()[0][:200]}"}, status_code=503)
        _data_checked = True
    return await call_next(request)


def _risk_dict(r):
    return {"level": r.level, "slack_days": r.slack_days, "current_stage": r.current_stage,
            "flags": [vars(f) for f in r.flags]}


# ---- dashboard ---------------------------------------------------------------

@app.get("/api/brief")
def brief():
    with db.pool().connection() as conn:
        return reports.daily_brief(conn)


@app.get("/api/meta")
def meta():
    with db.pool().connection() as conn:
        data = db.one(conn, "SELECT value FROM app_meta WHERE key = 'data'")
        return {"today": today_from_db(conn).isoformat(), "data": data["value"] if data else "real",
                "demo": DEMO, "copilot": (not DEMO or PUBLIC_COPILOT) and client_from_env() is not None}


@app.get("/api/demo/reset")
def reset_demo(request: Request):
    """Restore the demo data. Called once a day by a Vercel cron job.
    Only in demo mode; if CRON_SECRET is set it is required, and resets are spaced an hour apart."""
    if not DEMO:
        raise HTTPException(404, "not found")
    secret = os.environ.get("CRON_SECRET")
    if secret and request.headers.get("authorization") != f"Bearer {secret}":
        raise HTTPException(401, "unauthorized")
    with db.pool().connection() as conn:
        last = db.one(conn, "SELECT value FROM app_meta WHERE key = 'reset_at'")
    if last and time.time() - float(last["value"]) < RESET_MIN_INTERVAL_S:
        return {"reset": False, "reason": "reset less than an hour ago"}
    seed(db.DSN)
    with db.pool().connection() as conn:
        conn.execute("INSERT INTO app_meta VALUES ('reset_at', %s)", (str(time.time()),))
    return {"reset": True}


# ---- orders ------------------------------------------------------------------

@app.get("/api/orders")
def list_orders(risk: str | None = None, port: str | None = None, status: str | None = None):
    sql = """
        SELECT o.id, b.name AS buyer, o.destination_port AS port, o.order_date, o.ship_by, o.status,
               o.shipped_on, s.stage_code AS current_stage, s.started_on AS stage_started,
               r.level AS risk, r.slack_days, r.reasons
        FROM orders o JOIN buyers b ON b.id = o.buyer_id
        LEFT JOIN order_stage_log s ON s.order_id = o.id AND s.completed_on IS NULL
        LEFT JOIN risk_snapshot r ON r.order_id = o.id
        WHERE (%(risk)s::text IS NULL OR r.level = %(risk)s)
          AND (%(port)s::text IS NULL OR o.destination_port = %(port)s)
          AND (%(status)s::text IS NULL OR o.status = %(status)s)
        ORDER BY CASE r.level WHEN 'high' THEN 0 WHEN 'medium' THEN 1 WHEN 'low' THEN 2 ELSE 3 END,
                 r.slack_days NULLS LAST, o.ship_by"""
    with db.pool().connection() as conn:
        return db.rows(conn, sql, {"risk": risk, "port": port, "status": status})


@app.get("/api/orders/{order_id}")
def get_order(order_id: str):
    with db.pool().connection() as conn:
        order = db.one(conn, """SELECT o.*, b.name AS buyer, b.country FROM orders o
                                JOIN buyers b ON b.id = o.buyer_id WHERE o.id = %s""", (order_id,))
        if order is None:
            raise HTTPException(404, "order not found")
        order["lines"] = db.rows(conn, """SELECT l.sku, p.name, l.qty, l.unit_price,
                                          round(l.qty * p.cbm_per_unit, 2) AS cbm
                                          FROM order_lines l JOIN products p ON p.sku = l.sku
                                          WHERE l.order_id = %s ORDER BY l.sku""", (order_id,))
        order["stages"] = db.rows(conn, """SELECT st.code, st.name, st.normal_days, s.started_on,
                                           s.completed_on, s.qc_passed
                                           FROM stages st LEFT JOIN order_stage_log s
                                             ON s.stage_code = st.code AND s.order_id = %s
                                           ORDER BY st.seq""", (order_id,))
        order["issues"] = db.rows(conn, "SELECT * FROM material_issues WHERE order_id = %s ORDER BY id",
                                  (order_id,))
        order["margin"] = next((m for m in reports.margins(conn) if m["order_id"] == order_id), None)
        open_ = load_open_orders(conn, order_id)
        order["risk"] = _risk_dict(assess(open_[0], load_stages(conn), today_from_db(conn))) if open_ else None
        return order


class Advance(BaseModel):
    qc_passed: bool | None = None


@app.post("/api/orders/{order_id}/advance")
def advance(order_id: str, body: Advance):
    """Finish the current stage and start the next one. QC needs a pass/fail result."""
    with db.pool().connection() as conn:
        with conn.transaction():
            # Lock the order so two people clicking at once can't both advance it.
            order = db.one(conn, "SELECT status FROM orders WHERE id = %s FOR UPDATE", (order_id,))
            if order is None:
                raise HTTPException(404, "order not found")
            current = db.one(conn, """SELECT s.stage_code, st.seq FROM order_stage_log s
                                      JOIN stages st ON st.code = s.stage_code
                                      WHERE s.order_id = %s AND s.completed_on IS NULL""", (order_id,))
            if order["status"] != "in_production" or current is None:
                raise HTTPException(409, "order is not in production")
            today = today_from_db(conn)
            if current["stage_code"] == "qc":
                if body.qc_passed is None:
                    raise HTTPException(422, "QC needs qc_passed: true or false")
                if not body.qc_passed:
                    conn.execute("UPDATE order_stage_log SET qc_passed = false "
                                 "WHERE order_id = %s AND stage_code = 'qc'", (order_id,))
                    refresh_snapshot(conn)
                    return {"order_id": order_id, "stage": "qc", "result": "failed; rework needed"}
            conn.execute("""UPDATE order_stage_log SET completed_on = %s,
                            qc_passed = CASE WHEN stage_code = 'qc' THEN true ELSE qc_passed END
                            WHERE order_id = %s AND completed_on IS NULL""", (today, order_id))
            nxt = db.one(conn, "SELECT code FROM stages WHERE seq = %s", (current["seq"] + 1,))
            if nxt:
                conn.execute("INSERT INTO order_stage_log (order_id, stage_code, started_on) VALUES (%s, %s, %s)",
                             (order_id, nxt["code"], today))
            else:
                conn.execute("UPDATE orders SET status = 'ready' WHERE id = %s", (order_id,))
            refresh_snapshot(conn)
            return {"order_id": order_id, "completed": current["stage_code"],
                    "now": nxt["code"] if nxt else "ready to ship"}


@app.post("/api/orders/{order_id}/ship")
def ship(order_id: str):
    with db.pool().connection() as conn:
        with conn.transaction():
            row = db.one(conn, "SELECT status FROM orders WHERE id = %s FOR UPDATE", (order_id,))
            if row is None:
                raise HTTPException(404, "order not found")
            if row["status"] != "ready":
                raise HTTPException(409, "only packed (ready) orders can be shipped")
            conn.execute("UPDATE orders SET status = 'shipped', shipped_on = %s WHERE id = %s",
                         (today_from_db(conn), order_id))
            refresh_snapshot(conn)
    return {"order_id": order_id, "status": "shipped"}


class Issue(BaseModel):
    description: str = Field(min_length=3, max_length=200)


@app.post("/api/orders/{order_id}/issues", status_code=201)
def raise_issue(order_id: str, body: Issue):
    with db.pool().connection() as conn:
        with conn.transaction():
            if db.one(conn, "SELECT 1 AS x FROM orders WHERE id = %s", (order_id,)) is None:
                raise HTTPException(404, "order not found")
            issue = db.one(conn, """INSERT INTO material_issues (order_id, description, raised_on)
                                    VALUES (%s, %s, %s) RETURNING *""",
                           (order_id, body.description.strip(), today_from_db(conn)))
            refresh_snapshot(conn)
            return issue


@app.post("/api/issues/{issue_id}/resolve")
def resolve_issue(issue_id: int):
    with db.pool().connection() as conn:
        with conn.transaction():
            row = db.one(conn, """UPDATE material_issues SET resolved_on = %s
                                  WHERE id = %s AND resolved_on IS NULL RETURNING id""",
                         (today_from_db(conn), issue_id))
            if row is None:
                raise HTTPException(404, "open issue not found")
            refresh_snapshot(conn)
    return {"id": issue_id, "resolved": True}


# ---- reports -----------------------------------------------------------------

@app.get("/api/reports/bottlenecks")
def bottlenecks():
    with db.pool().connection() as conn:
        return reports.bottlenecks(conn)


@app.get("/api/reports/margins")
def margins(only_open: bool = False):
    with db.pool().connection() as conn:
        return reports.margins(conn, only_open)


@app.get("/api/reports/containers")
def containers():
    with db.pool().connection() as conn:
        return reports.container_plan(conn)


@app.get("/api/reports/on-time")
def on_time():
    with db.pool().connection() as conn:
        return reports.on_time(conn)


# ---- AI copilot --------------------------------------------------------------

class Question(BaseModel):
    question: str = Field(min_length=3, max_length=300)


def _ai_client(conn):
    if DEMO and not PUBLIC_COPILOT:
        raise HTTPException(503, "The AI features are switched off in this public demo so visitors can't use the "
                                 "owner's API credit. Run ShipReady locally with an API key to try them (see README).")
    llm = client_from_env()
    if llm is None:
        raise HTTPException(503, "The AI features need an LLM. Set EXPORTOPS_LLM and an API key (see README).")
    if tracing.calls_today(conn) >= AI_DAILY_LIMIT:
        raise HTTPException(429, f"The daily limit of {AI_DAILY_LIMIT} AI questions is used up. Try again tomorrow.")
    return llm


@app.post("/api/copilot")
def ask_copilot(body: Question):
    with db.pool().connection() as conn:
        llm = _ai_client(conn)
        t0 = time.perf_counter()
        start = tokens_used(llm)
        try:
            ans = copilot.ask(llm, conn, body.question)
        except LLMError as e:
            tracing.record(conn, kind="sql", question=body.question, outcome="failed", error=str(e),
                           model=model_name(llm), latency_ms=round((time.perf_counter() - t0) * 1000))
            raise HTTPException(502, str(e))
        except copilot.CopilotUnavailable as e:
            raise HTTPException(503, str(e))
        end = tokens_used(llm)
        tracing.record(conn, kind="sql", question=ans.question,
                       outcome="failed" if not ans.ok else "refused" if ans.cannot_answer else "answered",
                       answer=ans.cannot_answer or ans.explanation, error=ans.error, steps=ans.trace,
                       model=model_name(llm), llm_calls=ans.attempts, input_tokens=end[0] - start[0],
                       output_tokens=end[1] - start[1], latency_ms=round((time.perf_counter() - t0) * 1000))
    return {k: v for k, v in vars(ans).items() if k != "trace"} | {"retries": ans.attempts - 1}


@app.post("/api/agent")
def ask_agent(body: Question):
    with db.pool().connection() as conn:
        llm = _ai_client(conn)
        t0 = time.perf_counter()
        try:
            ans = agent.ask(llm, conn, body.question)
        except LLMError as e:
            tracing.record(conn, kind="agent", question=body.question, outcome="failed", error=str(e),
                           model=model_name(llm), latency_ms=round((time.perf_counter() - t0) * 1000))
            raise HTTPException(502, str(e))
        except copilot.CopilotUnavailable as e:
            raise HTTPException(503, str(e))
        ms = round((time.perf_counter() - t0) * 1000)
        tracing.record(conn, **agent.trace_fields(ans, llm, ms))
    return vars(ans) | {"latency_ms": ms}


@app.get("/api/ai/traces")
def ai_traces():
    with db.pool().connection() as conn:
        return tracing.summary(conn)


# ---- import ------------------------------------------------------------------

@app.post("/api/import")
async def upload(file: UploadFile):
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "file is larger than 1 MB")
    try:
        text = data.decode("utf-8-sig")             # Excel adds a BOM to UTF-8 CSVs
    except UnicodeDecodeError:
        raise HTTPException(400, "file must be a UTF-8 CSV")
    if DEMO and text.count("\n") > DEMO_MAX_IMPORT_ROWS + 1:
        raise HTTPException(413, f"The public demo accepts at most {DEMO_MAX_IMPORT_ROWS} rows per file.")
    with db.pool().connection() as conn:
        if DEMO and db.one(conn, "SELECT count(*) AS n FROM orders")["n"] >= DEMO_MAX_ORDERS:
            raise HTTPException(409, "The public demo is full for today; it resets every night.")
        try:
            ids = import_csv(conn, text)
        except ImportError_ as e:
            raise HTTPException(422, {"message": str(e), "errors": e.errors})
        refresh_snapshot(conn)
    return {"imported": len(ids), "order_ids": ids}


# ---- frontend (built React app), if present ---------------------------------

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        return FileResponse(DIST / "index.html")
