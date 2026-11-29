import { api } from "../api.js";
import { Loading, RiskBadge, day, orderLink, useLoad } from "../components.jsx";
import { ORIGIN, PORTS, STAGES, STATUS_LABEL, portCode, stageName, workdaysBetween } from "../domain.js";
import Icon from "../icons.jsx";
import { PortScene } from "../illustrations.jsx";

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

export default function Brief({ today }) {
  const state = useLoad(() => Promise.all([api.brief(), api.orders(), api.report("bottlenecks")]));
  return (
    <Loading state={state}>{([brief, orders, floor]) => {
      const byId = Object.fromEntries(orders.map((o) => [o.id, o]));
      const asOf = today || brief.date;
      const stuck = floor.stages.find((s) => s.stage === brief.bottleneck_now);
      const headline = [
        brief.risk_counts.high ? `${plural(brief.risk_counts.high, "order needs", "orders need")} action today` : "No order needs urgent action",
        `${plural(brief.shipping_this_week.length, "order reaches", "orders reach")} vessel cut-off in the next 7 days`,
        stuck ? `${stuck.name.toLowerCase()} is holding up ${plural(stuck.overdue_now, "order", "orders")}` : null,
      ].filter(Boolean);
      const sentence = headline.length > 1
        ? headline.slice(0, -1).join(", ") + " and " + headline.at(-1) + "."
        : headline[0] + ".";

      // Open volume per destination port: what the yard has to move out.
      const open = orders.filter((o) => o.status !== "shipped");
      const lanes = Object.values(open.reduce((acc, o) => {
        const k = o.port;
        acc[k] ??= { port: k, cbm: 0, orders: 0 };
        acc[k].cbm += Number(o.cbm || 0);
        acc[k].orders += 1;
        return acc;
      }, {})).sort((a, b) => b.cbm - a.cbm);
      const maxCbm = Math.max(...lanes.map((l) => l.cbm), 1);

      return (
        <>
          <section className="hero" aria-labelledby="today-title">
            <div className="hero-text">
              <h1 id="today-title">Operations for {new Date(asOf + "T00:00:00").toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}</h1>
              <p>{sentence[0].toUpperCase() + sentence.slice(1)}</p>
            </div>
            <PortScene />
          </section>

          <div className="grid-2">
            <section className="panel flush" aria-labelledby="board-title">
              <div className="section-head">
                <h2 id="board-title">Vessel cut-offs, next 7 days</h2>
                <span className="muted">Loading at {ORIGIN.name} ({ORIGIN.code})</span>
              </div>
              <div className="table-scroll" style={{ marginTop: 12 }}>
              <table className="board">
                <thead><tr><th>Cut-off</th><th>Port of discharge</th><th>Order</th><th>Status</th><th>Days left</th></tr></thead>
                <tbody>
                  {brief.shipping_this_week.map((s) => {
                    const o = byId[s.order_id] || {};
                    const left = workdaysBetween(asOf, s.ship_by);
                    const cls = left < 0 ? "late" : left <= 2 ? "close" : "";
                    const status = o.status === "in_production" ? stageName(o.current_stage) : STATUS_LABEL[o.status] || "—";
                    return (
                      <tr key={s.order_id}>
                        <td>{day(s.ship_by)}</td>
                        <td>{portCode(s.port)} <span className="status muted">{s.port}</span></td>
                        <td>{orderLink(s.order_id)}</td>
                        <td className="status">{status} {o.risk && o.risk !== "low" && <RiskBadge level={o.risk} />}</td>
                        <td className={`countdown ${cls}`}>{left < 0 ? "Passed" : `${left} d`}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              </div>
            </section>

            <section className="panel" aria-labelledby="exceptions-title">
              <div className="section-head">
                <h2 id="exceptions-title">Exceptions to clear</h2>
                <a href="#/orders" className="small">All orders</a>
              </div>
              {brief.needs_attention.length === 0 ? <p className="muted">No exceptions. Every order is on schedule.</p> : (
                <ul className="exceptions">
                  {brief.needs_attention.map((a) => (
                    <li key={a.order_id}>
                      <span className={`bar ${a.level}`} />
                      <div>
                        <div className="what">{orderLink(a.order_id)} {a.reason}</div>
                        <div className="action"><b>Next step:</b> {a.action}</div>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          <section className="panel stack" aria-labelledby="floor-title">
            <div className="section-head">
              <h2 id="floor-title">Production floor</h2>
              <span className="muted">Orders at each station now; standard time in working days</span>
            </div>
            <div className="floor">
              {STAGES.map((st) => {
                const s = floor.stages.find((x) => x.stage === st.code) || {};
                const hot = s.overdue_now > 0 && st.code === floor.bottleneck;
                return (
                  <div key={st.code} className={`station ${hot ? "hot" : ""}`}>
                    <div className="disc"><Icon name={st.code} size={30} /><span className="count">{s.orders_now ?? 0}</span></div>
                    <div className="name">{st.name}</div>
                    <div className="meta">
                      {s.overdue_now ? `${s.overdue_now} over standard` : `Standard ${s.normal_days} d`}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="panel stack" aria-labelledby="lanes-title">
            <div className="section-head">
              <h2 id="lanes-title">Open volume by destination</h2>
              <span className="muted">Cubic metres still to ship from {ORIGIN.code}</span>
            </div>
            <div className="lanes">
              {lanes.map((l) => (
                <div key={l.port} className="lane-row">
                  <div><span className="codes">{ORIGIN.code} → {portCode(l.port)}</span><br /><span className="small muted">{l.port}, {PORTS[l.port]?.country}</span></div>
                  <div className="lane-track" aria-hidden="true"><span style={{ width: `${(100 * l.cbm) / maxCbm}%` }} /></div>
                  <div className="vol">{l.cbm.toFixed(1)} m³<br /><span className="small muted">{plural(l.orders, "order", "orders")}</span></div>
                </div>
              ))}
            </div>
          </section>
        </>
      );
    }}</Loading>
  );
}
