import { useState } from "react";
import { api } from "../api.js";
import { Loading, RiskBadge, day, money, useLoad } from "../components.jsx";
import { ORIGIN, PORTS, portCode, workdaysBetween } from "../domain.js";
import Icon from "../icons.jsx";
import { ContainerOutline } from "../illustrations.jsx";

export default function OrderDetail({ id, today }) {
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
      const asOf = today || o.order_date;
      const current = o.stages.find((s) => s.started_on && !s.completed_on);
      const qcFailed = current?.code === "qc" && current?.qc_passed === false;
      const left = o.status === "shipped" ? null : workdaysBetween(asOf, o.ship_by);
      const pod = PORTS[o.destination_port] || {};

      return (
        <>
          <a href="#/orders" className="small">Back to export orders</a>
          <div className="order-head">
            <div>
              <h1><span className="mono">{o.id}</span> <RiskBadge level={o.risk?.level} shipped={o.status === "shipped"} /></h1>
              <p className="lede" style={{ marginBottom: 0 }}>{o.buyer}, {o.country}. Ordered {day(o.order_date)}.</p>
            </div>
            <div className="route-card" aria-label={`Route from ${ORIGIN.name} to ${o.destination_port}`}>
              <div><span className="mono code">{ORIGIN.code}</span><span className="small muted">{ORIGIN.name}, port of loading</span></div>
              <div className="route-line"><Icon name="vessel" size={22} /></div>
              <div><span className="mono code">{portCode(o.destination_port)}</span><span className="small muted">{o.destination_port}, {pod.country}</span></div>
              <div className="cutoff">
                <span className="small muted">Vessel cut-off</span>
                <span className="mono">{day(o.ship_by)}</span>
                <span className={`small ${left !== null && left < 0 ? "neg" : left !== null && left <= 2 ? "warn" : "muted"}`}>
                  {o.status === "shipped" ? `Sailed ${day(o.shipped_on)}` : left < 0 ? `Passed ${-left} working d ago` : `${left} working days left`}
                </span>
              </div>
            </div>
          </div>

          <section className="panel stack" aria-labelledby="life-title">
            <div className="section-head">
              <h2 id="life-title">Factory to vessel</h2>
              <span className="muted">Working days per stage against the standard time</span>
            </div>
            <ol className="lifecycle">
              {o.stages.map((s) => {
                const done = !!s.completed_on;
                const now = s.started_on && !s.completed_on;
                const days = s.started_on ? workdaysBetween(s.started_on, s.completed_on || asOf) : null;
                const over = days !== null && days > s.normal_days;
                const cls = done ? "done" : now ? (qcFailed && s.code === "qc" ? "now fail" : over ? "now over" : "now") : "";
                return (
                  <li key={s.code} className={cls}>
                    <span className="node"><Icon name={s.code} size={22} /></span>
                    <b>{s.name}</b>
                    <span className="small muted">
                      {s.started_on ? `${day(s.started_on)} → ${done ? day(s.completed_on) : "now"}` : "Not started"}
                    </span>
                    {days !== null && <span className={`small ${over ? "warn" : "muted"}`}>{days} of {s.normal_days} d{s.code === "qc" && s.qc_passed === false ? ", failed" : ""}</span>}
                  </li>
                );
              })}
              <li className={o.status === "shipped" ? "done" : o.status === "ready" ? "now" : ""}>
                <span className="node port"><Icon name="vessel" size={22} /></span>
                <b>{o.status === "shipped" ? "Sailed" : "Gate-in and sail"}</b>
                <span className="small muted">{o.status === "shipped" ? day(o.shipped_on) : `Cut-off ${day(o.ship_by)}`}</span>
                <span className="small muted">{ORIGIN.code} → {portCode(o.destination_port)}</span>
              </li>
            </ol>

            <div className="actions">
              {o.status === "in_production" && current && current.code !== "qc" && (
                <button disabled={busy} onClick={() => act(() => api.advance(o.id))}><Icon name="check" size={16} />Complete {current.name.toLowerCase()}</button>
              )}
              {o.status === "in_production" && current?.code === "qc" && (<>
                <button disabled={busy} onClick={() => act(() => api.advance(o.id, true))}><Icon name="check" size={16} />Record QC pass</button>
                <button disabled={busy} className="danger" onClick={() => act(() => api.advance(o.id, false))}>Record QC fail</button>
              </>)}
              {o.status === "ready" && <button disabled={busy} onClick={() => act(() => api.ship(o.id))}><Icon name="vessel" size={16} />Mark as sailed</button>}
              {error && <span className="error">{error}</span>}
            </div>
          </section>

          <div className="grid-2">
            <section className="panel" aria-labelledby="flags-title">
              <div className="section-head"><h2 id="flags-title">Delivery risk</h2>
                {o.risk && <span className="muted">Slack {o.risk.slack_days} working d</span>}</div>
              {!o.risk && <p className="muted">Shipped. No open risk.</p>}
              {o.risk && o.risk.flags.length === 0 && <p className="muted">On schedule. No exceptions on this order.</p>}
              {o.risk && o.risk.flags.length > 0 && (
                <ul className="exceptions">
                  {o.risk.flags.map((f, i) => (
                    <li key={i}><span className={`bar ${f.level}`} />
                      <div><div className="what">{f.reason}</div><div className="action"><b>Next step:</b> {f.action}</div></div></li>
                  ))}
                </ul>
              )}
            </section>

            <section className="panel" aria-labelledby="ship-title">
              <div className="section-head"><h2 id="ship-title">Shipment</h2>
                <span className="muted mono">{o.shipment.cbm} m³</span></div>
              <div className="containers">
                {o.shipment.containers.map((c, i) => (
                  <ContainerOutline key={i} type={c.type} fillPct={c.fill_pct} cbm={c.cbm} />
                ))}
              </div>
              <p className="small muted" style={{ marginBottom: 0 }}>
                Packed volume if shipped on its own. Sea freight booked: {money(o.freight_cost)}.
                The container plan in Performance shows where it can share space.
              </p>
            </section>
          </div>

          <section className="panel flush stack" aria-labelledby="pl-title">
            <div className="section-head"><h2 id="pl-title">Packing list</h2>
              {o.margin && <span className={o.margin.below_target ? "warn" : "muted"}>
                Margin {o.margin.margin_pct}%{o.margin.below_target ? ", below the 15% target" : ""}</span>}
            </div>
            <div className="table-scroll" style={{ marginTop: 12 }}>
              <table className="data">
                <thead><tr><th>SKU</th><th>Description</th><th className="num">Qty</th><th className="num">Unit price</th><th className="num">Line value</th><th className="num">Volume</th></tr></thead>
                <tbody>
                  {o.lines.map((l) => (
                    <tr key={l.sku}><td className="mono">{l.sku}</td><td>{l.name}</td><td className="num">{l.qty}</td>
                      <td className="num">{money(l.unit_price)}</td><td className="num">{money(l.qty * l.unit_price)}</td><td className="num">{l.cbm} m³</td></tr>
                  ))}
                  {o.margin && (
                    <tr className="totals"><td colSpan="4">Order value, cost (materials, labour, freight) and margin</td>
                      <td className="num">{money(o.margin.revenue)}<div className="small muted">cost {money(o.margin.cost)}</div></td>
                      <td className="num">{o.shipment.cbm} m³</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel stack" aria-labelledby="mat-title">
            <div className="section-head"><h2 id="mat-title">Material issues</h2></div>
            {o.issues.length === 0 && <p className="muted" style={{ marginTop: 0 }}>No material problems reported for this order.</p>}
            <ul className="issue-list">
              {o.issues.map((i) => (
                <li key={i.id}>
                  <Icon name="material" size={18} />
                  <span>{i.description} <span className="small muted">raised {day(i.raised_on)}</span></span>
                  {i.resolved_on ? <span className="chip low">Resolved {day(i.resolved_on)}</span> :
                    <button className="secondary" disabled={busy} onClick={() => act(() => api.resolveIssue(i.id))}>Mark resolved</button>}
                </li>
              ))}
            </ul>
            {o.status !== "shipped" && (
              <form className="filters" onSubmit={(e) => { e.preventDefault(); if (issue.trim()) act(async () => { await api.raiseIssue(o.id, issue); setIssue(""); }); }}>
                <input value={issue} onChange={(e) => setIssue(e.target.value)} placeholder="e.g. Brass handles not delivered by supplier"
                       aria-label="Describe a material issue" style={{ flex: 1, minWidth: 240 }} />
                <button className="secondary" disabled={busy || issue.trim().length < 3}>Report material issue</button>
              </form>
            )}
          </section>
        </>
      );
    }}</Loading>
  );
}
