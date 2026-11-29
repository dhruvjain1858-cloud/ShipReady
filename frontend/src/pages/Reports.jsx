import { api } from "../api.js";
import { Loading, day, money, orderLink, useLoad } from "../components.jsx";
import { ORIGIN, PORTS, portCode } from "../domain.js";
import Icon from "../icons.jsx";
import { ContainerOutline } from "../illustrations.jsx";

export default function Reports() {
  const state = useLoad(() => Promise.all([
    api.report("bottlenecks"), api.report("containers"), api.report("margins?only_open=true"), api.report("on-time"),
  ]));
  return (
    <Loading state={state}>{([floor, plan, margins, onTime]) => {
      const worst = floor.stages.find((s) => s.stage === floor.bottleneck);
      const maxDays = Math.max(...floor.stages.map((s) => Math.max(s.avg_days || 0, s.normal_days)), 1);
      const shared = plan.groups.filter((g) => g.orders.length > 1);
      const thin = margins.filter((m) => m.below_target).sort((a, b) => a.margin_pct - b.margin_pct);
      const lanes = [...onTime.by_port].sort((a, b) => a.on_time_pct - b.on_time_pct);

      return (
        <>
          <h1>Performance</h1>
          <p className="lede">
            {worst ? `${worst.name} takes ${worst.avg_days} working days against a ${worst.normal_days}-day standard, the slowest stage on the floor. ` : ""}
            Sharing containers saves {plan.containers_separate - plan.containers_consolidated} of {plan.containers_separate} boxes on open orders,
            and {onTime.on_time_pct}% of shipped orders left by their cut-off.
          </p>

          <section className="panel" aria-labelledby="eff-title">
            <div className="section-head">
              <h2 id="eff-title">Production efficiency</h2>
              <span className="muted">Average working days per stage on completed work; the tick marks the standard</span>
            </div>
            <div className="eff">
              {floor.stages.map((s) => {
                const slow = s.avg_days > s.normal_days * 1.2;
                return (
                  <div key={s.stage} className={`eff-row ${s.stage === floor.bottleneck ? "worst" : ""}`}>
                    <div className="eff-name"><Icon name={s.stage} size={18} />{s.name}</div>
                    <div className="eff-track" aria-label={`${s.name}: ${s.avg_days} days against a ${s.normal_days}-day standard`}>
                      <span className={`eff-bar ${slow ? "slow" : ""}`} style={{ width: `${(100 * (s.avg_days || 0)) / maxDays}%` }} />
                      <span className="eff-std" style={{ left: `${(100 * s.normal_days) / maxDays}%` }} />
                    </div>
                    <div className="eff-fig mono">{s.avg_days ?? "—"} <span className="muted">/ {s.normal_days} d</span></div>
                    <div className="eff-fig small">{s.pct_over_normal ?? "—"}% of runs late</div>
                    <div className="eff-fig small">{s.overdue_now ? <span className="warn">{s.overdue_now} overdue now</span> : <span className="muted">{s.orders_now} in progress</span>}</div>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="panel stack" aria-labelledby="load-title">
            <div className="section-head">
              <h2 id="load-title">Container load plan</h2>
              <span className="muted">Open orders to the same port within a week, packed together</span>
            </div>
            <div className="load-summary">
              <div><span className="mono big">{plan.containers_separate}</span><span className="small muted">containers if every order ships alone</span></div>
              <Icon name="route" size={22} />
              <div><span className="mono big good">{plan.containers_consolidated}</span><span className="small muted">containers with shared loads</span></div>
            </div>
            <div className="loads">
              {shared.map((g, i) => (
                <div key={i} className="load">
                  <div className="load-head">
                    <span className="mono">{ORIGIN.code} → {portCode(g.port)}</span>
                    <span className="small muted">{g.port}, cut-off {day(g.ship_by)}</span>
                  </div>
                  <div className="small">{g.orders.map((o, j) => <span key={o}>{j > 0 && ", "}{orderLink(o)}</span>)}
                    <div className="small muted">{g.total_cbm} m³ in {g.containers.length} {g.containers.length === 1 ? "box" : "boxes"} instead of {g.containers_if_separate}</div></div>
                  <div className="load-boxes">
                    {g.containers.map((c, k) => <ContainerOutline key={k} type={c.type} fillPct={c.fill_pct} compact />)}
                  </div>
                </div>
              ))}
            </div>
            {plan.needs_rebooking.length > 0 && (
              <p className="notice small" style={{ marginBottom: 0 }}>
                Not planned: {plan.needs_rebooking.map((o, i) => <span key={o}>{i > 0 && ", "}{orderLink(o)}</span>)} will miss or
                has missed its cut-off, so it needs a new vessel booking before it can share a container.
              </p>
            )}
          </section>

          <div className="grid-2">
            <section className="panel" aria-labelledby="ot-title">
              <div className="section-head">
                <h2 id="ot-title">On-time shipping by destination</h2>
                <span className="muted">{onTime.shipped} shipped orders</span>
              </div>
              <div className="lanes">
                {lanes.map((p) => (
                  <div key={p.port} className="lane-row ot">
                    <div><span className="codes">{portCode(p.port)}</span> <span className="small muted">{p.port}</span>
                      <div className="small muted">{PORTS[p.port]?.lane}</div></div>
                    <div className="lane-track" aria-hidden="true">
                      <span className={p.on_time_pct < 75 ? "bad" : ""} style={{ width: `${p.on_time_pct}%` }} /></div>
                    <div className="vol">{p.on_time_pct}%<div className="small muted">{p.shipped} sailed</div></div>
                  </div>
                ))}
              </div>
            </section>

            <section className="panel flush" aria-labelledby="mg-title">
              <div className="section-head">
                <h2 id="mg-title">Open orders below the 15% margin target</h2>
              </div>
              {thin.length === 0 ? <p className="muted" style={{ padding: "0 20px" }}>Every open order meets the margin target.</p> : (
                <div className="table-scroll" style={{ marginTop: 12 }}>
                  <table className="data">
                    <thead><tr><th>Order</th><th className="num">Value</th><th className="num">Cost</th><th className="num">Margin</th></tr></thead>
                    <tbody>{thin.map((m) => (
                      <tr key={m.order_id}><td>{orderLink(m.order_id)}<div className="small muted">{m.buyer}</div></td>
                        <td className="num">{money(m.revenue)}</td><td className="num">{money(m.cost)}</td>
                        <td className={`num ${m.margin_pct < 0 ? "neg" : "warn"}`}>{m.margin_pct}%</td></tr>
                    ))}</tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        </>
      );
    }}</Loading>
  );
}
