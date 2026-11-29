import { useState } from "react";
import { api } from "../api.js";
import { Loading, RiskBadge, StageTrack, day, orderLink, useLoad } from "../components.jsx";
import { ORIGIN, portCode, workdaysBetween } from "../domain.js";


const VIEWS = [["", "All orders"], ["in_production", "In production"], ["ready", "Packed"], ["shipped", "Shipped"]];

export default function Orders({ today }) {
  const [risk, setRisk] = useState("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const all = useLoad(() => api.orders(), []);
  const state = useLoad(() => api.orders({ risk, status }), [risk, status]);

  const counts = all.data ? Object.fromEntries(VIEWS.map(([k]) => [k, k ? all.data.filter((o) => o.status === k).length : all.data.length])) : {};

  return (
    <>
      <h1>Export orders</h1>
      <p className="lede">Every order from confirmation to shipment: where it is on the factory floor, which port it sails to,
        how much container space it needs and how many working days remain before its vessel cut-off.
        All orders load at {ORIGIN.name} ({ORIGIN.code}).</p>

      <div className="view-tabs" role="tablist" aria-label="Order status">
        {VIEWS.map(([k, label]) => (
          <button key={k} role="tab" aria-selected={status === k} className={`tab ${status === k ? "on" : ""}`} onClick={() => setStatus(k)}>
            {label} <span className="mono">{counts[k] ?? ""}</span>
          </button>
        ))}
      </div>
      <div className="filters">
        <select value={risk} onChange={(e) => setRisk(e.target.value)} aria-label="Risk">
          <option value="">Any risk</option>
          <option value="high">High risk</option><option value="medium">Watch</option><option value="low">On track</option>
        </select>
        <input type="search" placeholder="Search orders, buyers or ports" value={search} onChange={(e) => setSearch(e.target.value)}
               style={{ minWidth: 280 }} />
      </div>

      <Loading state={state}>{(rows) => {
        const q = search.trim().toLowerCase();
        const shown = q ? rows.filter((r) => [r.id, r.buyer, r.port, portCode(r.port)].some((v) => String(v).toLowerCase().includes(q))) : rows;
        if (!shown.length) return <p className="panel muted">No orders match. Clear the search or choose another status.</p>;
        return (
          <div className="panel flush table-scroll">
            <table className="data">
              <thead>
                <tr><th>Risk</th><th>Order</th><th>Discharge port</th><th>Factory progress</th>
                  <th className="num">Volume</th><th>Cut-off</th><th>Why it is flagged</th></tr>
              </thead>
              <tbody>
                {shown.map((r) => {
                  const left = r.status === "shipped" ? null : workdaysBetween(today || r.ship_by, r.ship_by);
                  return (
                    <tr key={r.id}>
                      <td><RiskBadge level={r.risk} shipped={r.status === "shipped"} /></td>
                      <td className="nowrap">{orderLink(r.id)}<div className="small muted">{r.buyer}</div></td>
                      <td className="nowrap"><span className="mono">{portCode(r.port)}</span> <span className="small muted">{r.port}</span></td>
                      <td><StageTrack order={r} /></td>
                      <td className="num">{Number(r.cbm).toFixed(1)} m³<div className="small muted">{r.containers.length ? r.containers.join(" + ") : "—"}</div></td>
                      <td className="mono nowrap">{day(r.ship_by)}
                        <div className={`small ${left !== null && left < 0 ? "neg" : left !== null && left <= 2 ? "warn" : "muted"}`}>
                          {r.status === "shipped" ? `sailed ${day(r.shipped_on)}` : left < 0 ? "passed" : `${left} d left`}
                        </div>
                      </td>
                      <td className="why">{r.reasons && r.reasons !== "On track." ? r.reasons.split("\n")[0] : ""}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        );
      }}</Loading>
    </>
  );
}
