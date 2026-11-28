import { api } from "../api.js";
import { Loading, day, money, orderLink, useLoad } from "../components.jsx";

function Bar({ value, max, warn }) {
  return <div className="bar"><span className={warn ? "warn" : ""} style={{ width: `${Math.min(100, (100 * value) / max)}%` }} /></div>;
}

export default function Reports() {
  const bottlenecks = useLoad(() => api.report("bottlenecks"));
  const containers = useLoad(() => api.report("containers"));
  const margins = useLoad(() => api.report("margins?only_open=true"));
  const onTime = useLoad(() => api.report("on-time"));

  return (
    <>
      <h1>Reports</h1>

      <h2>Where production slows down</h2>
      <Loading state={bottlenecks}>{(b) => {
        const max = Math.max(...b.stages.map((s) => s.avg_days || 0), 1);
        return (
          <table>
            <thead><tr><th>Stage</th><th>Normal</th><th>Actual average</th><th></th><th>Runs over normal</th><th>Overdue now</th></tr></thead>
            <tbody>{b.stages.map((s) => (
              <tr key={s.stage} className={s.stage === b.bottleneck ? "highlight" : ""}>
                <td>{s.name}{s.stage === b.bottleneck && " (bottleneck)"}</td>
                <td>{s.normal_days}d</td><td>{s.avg_days ?? "—"}d</td>
                <td className="barcell"><Bar value={s.avg_days || 0} max={max} warn={s.avg_days > s.normal_days * 1.2} /></td>
                <td>{s.pct_over_normal ?? "—"}%</td><td>{s.overdue_now} of {s.orders_now}</td>
              </tr>
            ))}</tbody>
          </table>
        );
      }}</Loading>
      <p className="muted">Working days, Monday to Saturday.</p>

      <h2>Container plan for open orders</h2>
      <Loading state={containers}>{(c) => (<>
        <p>Shipping each order on its own needs <b>{c.containers_separate}</b> containers; sharing loads to the same port
          in the same week needs <b>{c.containers_consolidated}</b>. Only orders that can be ready by the group's earliest cut-off are combined.</p>
        {c.needs_rebooking?.length > 0 && <p className="muted">Left out because they will miss or have missed their cut-off and need a new vessel first:{" "}
          {c.needs_rebooking.map((o, i) => <span key={o}>{i > 0 && ", "}{orderLink(o)}</span>)}</p>}
        <table>
          <thead><tr><th>Port</th><th>Ship by</th><th>Orders</th><th>Volume</th><th>Containers</th></tr></thead>
          <tbody>{c.groups.filter((g) => g.orders.length > 1).map((g, i) => (
            <tr key={i}>
              <td>{g.port}</td><td>{day(g.ship_by)}</td>
              <td>{g.orders.map((o, j) => <span key={o}>{j > 0 && ", "}{orderLink(o)}</span>)}</td>
              <td>{g.total_cbm} CBM</td>
              <td>{g.containers.map((k) => `${k.type} (${k.fill_pct}% full)`).join(" + ")}
                <span className="muted"> · {g.containers_if_separate} if separate</span></td>
            </tr>
          ))}</tbody>
        </table>
      </>)}</Loading>

      <h2>Open orders below the 15% margin target</h2>
      <Loading state={margins}>{(m) => (
        <table>
          <thead><tr><th>Order</th><th>Buyer</th><th>Revenue</th><th>Cost</th><th>Margin</th></tr></thead>
          <tbody>{m.filter((x) => x.below_target).sort((a, b) => a.margin_pct - b.margin_pct).map((x) => (
            <tr key={x.order_id}><td>{orderLink(x.order_id)}</td><td>{x.buyer}</td><td>{money(x.revenue)}</td>
              <td>{money(x.cost)}</td><td className={x.margin_pct < 0 ? "neg" : ""}>{x.margin_pct}%</td></tr>
          ))}</tbody>
        </table>
      )}</Loading>

      <h2>On-time shipping</h2>
      <Loading state={onTime}>{(t) => (<>
        <p><b>{t.on_time_pct}%</b> of {t.shipped} shipped orders left by their cut-off.</p>
        <table>
          <thead><tr><th>Port</th><th>Shipped</th><th>On time</th></tr></thead>
          <tbody>{t.by_port.map((p) => <tr key={p.port}><td>{p.port}</td><td>{p.shipped}</td><td>{p.on_time_pct}%</td></tr>)}</tbody>
        </table>
      </>)}</Loading>
    </>
  );
}
