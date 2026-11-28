import { api } from "../api.js";
import { Loading, RiskBadge, day, orderLink, useLoad } from "../components.jsx";

export default function Brief() {
  const state = useLoad(api.brief);
  return (
    <Loading state={state}>{(b) => (
      <>
        <h1>Today, {day(b.date)}</h1>
        <p className="headline">{b.headline}</p>
        <div className="cards">
          <div className="card stat high"><b>{b.risk_counts.high}</b>high risk</div>
          <div className="card stat medium"><b>{b.risk_counts.medium}</b>medium risk</div>
          <div className="card stat"><b>{b.shipping_this_week.length}</b>shipping in 7 days</div>
          <div className="card stat"><b>{b.low_margin_orders.length}</b>open orders below margin target</div>
        </div>

        <h2>Needs attention</h2>
        {b.needs_attention.length === 0 ? <p className="muted">Nothing needs attention.</p> : (
          <ul className="attention">
            {b.needs_attention.map((a) => (
              <li key={a.order_id}>
                <div><RiskBadge level={a.level} /> {orderLink(a.order_id)} — {a.reason}</div>
                <div className="action">→ {a.action}</div>
              </li>
            ))}
          </ul>
        )}

        <h2>Shipping in the next 7 days</h2>
        <table>
          <thead><tr><th>Order</th><th>Port</th><th>Ship by</th></tr></thead>
          <tbody>
            {b.shipping_this_week.map((s) => (
              <tr key={s.order_id}><td>{orderLink(s.order_id)}</td><td>{s.port}</td><td>{day(s.ship_by)}</td></tr>
            ))}
          </tbody>
        </table>
      </>
    )}</Loading>
  );
}
