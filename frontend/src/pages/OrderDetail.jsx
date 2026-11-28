import { useState } from "react";
import { api } from "../api.js";
import { Loading, RiskBadge, day, money, useLoad } from "../components.jsx";

export default function OrderDetail({ id }) {
  const state = useLoad(() => api.order(id), [id]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [issue, setIssue] = useState("");

  const act = async (fn) => {
    setBusy(true); setError(null);
    try { await fn(); state.reload(); } catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  return (
    <Loading state={state}>{(o) => {
      const current = o.stages.find((s) => s.started_on && !s.completed_on);
      return (
        <>
          <a href="#/orders" className="muted">← All orders</a>
          <h1>{o.id} <RiskBadge level={o.risk?.level} /></h1>
          <p className="muted">
            {o.buyer} ({o.country}) · to {o.destination_port} · ordered {day(o.order_date)} · ship by <b>{day(o.ship_by)}</b>
            {o.status === "shipped" && <> · shipped {day(o.shipped_on)}</>}
          </p>

          {o.risk && o.risk.flags.length > 0 && (
            <div className="card">
              <h2>Why it is flagged</h2>
              <ul className="attention">
                {o.risk.flags.map((f, i) => (
                  <li key={i}><div><RiskBadge level={f.level} /> {f.reason}</div><div className="action">→ {f.action}</div></li>
                ))}
              </ul>
              <p className="muted">Slack: {o.risk.slack_days} working day(s) before the cut-off.</p>
            </div>
          )}

          <h2>Production</h2>
          <ol className="timeline">
            {o.stages.map((s) => (
              <li key={s.code} className={s.completed_on ? "done" : s.started_on ? "current" : ""}>
                <b>{s.name}</b> <span className="muted">normal {s.normal_days}d</span>
                <div className="muted">
                  {s.started_on ? `${day(s.started_on)} → ${s.completed_on ? day(s.completed_on) : "in progress"}` : "not started"}
                  {s.qc_passed === false && " · failed QC"}
                </div>
              </li>
            ))}
          </ol>
          <div className="actions">
            {o.status === "in_production" && current?.code !== "qc" && (
              <button disabled={busy} onClick={() => act(() => api.advance(o.id))}>Finish {current?.name}</button>
            )}
            {o.status === "in_production" && current?.code === "qc" && (<>
              <button disabled={busy} onClick={() => act(() => api.advance(o.id, true))}>QC passed</button>
              <button disabled={busy} className="secondary" onClick={() => act(() => api.advance(o.id, false))}>QC failed</button>
            </>)}
            {o.status === "ready" && <button disabled={busy} onClick={() => act(() => api.ship(o.id))}>Mark shipped</button>}
          </div>
          {error && <p className="error">{error}</p>}

          <h2>Material issues</h2>
          {o.issues.length === 0 && <p className="muted">None.</p>}
          <ul>
            {o.issues.map((i) => (
              <li key={i.id}>
                {i.description} <span className="muted">raised {day(i.raised_on)}</span>
                {i.resolved_on ? <span className="muted"> · resolved {day(i.resolved_on)}</span> :
                  <button className="link" disabled={busy} onClick={() => act(() => api.resolveIssue(i.id))}>Mark resolved</button>}
              </li>
            ))}
          </ul>
          {o.status !== "shipped" && (
            <form className="inline" onSubmit={(e) => { e.preventDefault(); if (issue.trim()) act(async () => { await api.raiseIssue(o.id, issue); setIssue(""); }); }}>
              <input value={issue} onChange={(e) => setIssue(e.target.value)} placeholder="e.g. Brass handles not delivered" />
              <button disabled={busy || issue.trim().length < 3}>Raise issue</button>
            </form>
          )}

          <h2>Lines</h2>
          <table>
            <thead><tr><th>SKU</th><th>Product</th><th>Qty</th><th>Unit price</th><th>CBM</th></tr></thead>
            <tbody>{o.lines.map((l) => (
              <tr key={l.sku}><td>{l.sku}</td><td>{l.name}</td><td>{l.qty}</td><td>{money(l.unit_price)}</td><td>{l.cbm}</td></tr>
            ))}</tbody>
          </table>
          {o.margin && (
            <p>Revenue {money(o.margin.revenue)} · cost {money(o.margin.cost)} ·{" "}
              <b className={o.margin.below_target ? "neg" : ""}>margin {o.margin.margin_pct}%</b>
              {o.margin.below_target && " (below the 15% target)"}</p>
          )}
        </>
      );
    }}</Loading>
  );
}
