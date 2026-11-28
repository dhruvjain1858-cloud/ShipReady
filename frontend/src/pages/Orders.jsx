import { useState } from "react";
import { api } from "../api.js";
import { Loading, RiskBadge, day, orderLink, useLoad } from "../components.jsx";

export default function Orders() {
  const [risk, setRisk] = useState("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const state = useLoad(() => api.orders({ risk, status }), [risk, status]);

  return (
    <>
      <h1>Orders</h1>
      <div className="filters">
        <select value={risk} onChange={(e) => setRisk(e.target.value)} aria-label="Risk">
          <option value="">All risk levels</option>
          <option value="high">High risk</option><option value="medium">Medium risk</option><option value="low">Low risk</option>
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
          <option value="">All statuses</option>
          <option value="in_production">In production</option><option value="ready">Packed</option><option value="shipped">Shipped</option>
        </select>
        <input placeholder="Search order, buyer or port" value={search} onChange={(e) => setSearch(e.target.value)} />
      </div>
      <Loading state={state}>{(rows) => {
        const q = search.trim().toLowerCase();
        const shown = q ? rows.filter((r) => [r.id, r.buyer, r.port].some((v) => v.toLowerCase().includes(q))) : rows;
        return (
          <table>
            <thead><tr><th>Risk</th><th>Order</th><th>Buyer</th><th>Port</th><th>Stage</th><th>Ship by</th><th>Slack</th><th>Why</th></tr></thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.id}>
                  <td><RiskBadge level={r.risk} /></td>
                  <td>{orderLink(r.id)}</td>
                  <td>{r.buyer}</td>
                  <td>{r.port}</td>
                  <td>{r.status === "shipped" ? "Shipped" : r.status === "ready" ? "Packed" : r.current_stage}</td>
                  <td>{day(r.ship_by)}</td>
                  <td className={r.slack_days < 0 ? "neg" : ""}>{r.slack_days ?? "—"}</td>
                  <td className="why">{r.reasons && r.reasons !== "On track." ? r.reasons.split("\n")[0] : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        );
      }}</Loading>
    </>
  );
}
