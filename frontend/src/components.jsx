import { useEffect, useState } from "react";

export function useLoad(load, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const reload = () => {
    setState((s) => ({ ...s, loading: true }));
    load().then((data) => setState({ data, error: null, loading: false }))
          .catch((error) => setState({ data: null, error, loading: false }));
  };
  useEffect(reload, deps);  // eslint-disable-line react-hooks/exhaustive-deps
  return { ...state, reload };
}

export function Loading({ state, children }) {
  if (state.error) return <p className="error">{state.error.message}</p>;
  if (!state.data) return <p className="muted">Loading operations data…</p>;
  return children(state.data);
}

const RISK_LABEL = { high: "High risk", medium: "Watch", low: "On track" };

export function RiskBadge({ level, shipped }) {
  if (shipped) return <span className="chip shipped">Shipped</span>;
  if (!level) return <span className="muted">—</span>;
  return <span className={`chip ${level}`}>{RISK_LABEL[level]}</span>;
}

export const money = (n) =>
  Number(n).toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });

export const day = (iso) =>
  iso ? new Date(String(iso).slice(0, 10) + "T00:00:00").toLocaleDateString("en-GB", { day: "2-digit", month: "short" }) : "—";

export const orderLink = (id) => <a className="mono" href={`#/orders/${encodeURIComponent(id)}`}>{id}</a>;

// Six factory stages plus the shipped mark, for one order.
export function StageTrack({ order }) {
  const STAGE_NAMES = ["Cutting", "Carving", "Polishing", "Finishing", "QC", "Packing"];
  const order_ = ["cutting", "carving", "polishing", "finishing", "qc", "packing"];
  const shipped = order.status === "shipped";
  const ready = order.status === "ready";
  const at = shipped || ready ? 6 : Math.max(0, order_.indexOf(order.current_stage));
  const late = order.risk === "high";
  const qcFailed = order.current_stage === "qc" && (order.qc_passed === false || String(order.reasons || "").includes("Failed QC"));
  const label = shipped ? "Shipped" : ready ? "Packed, awaiting vessel" : qcFailed ? "QC failed, in rework" : STAGE_NAMES[at];
  return (
    <span className="track-wrap" title={label}>
      <span className="track" aria-hidden="true">
        {order_.map((_, i) => (
          <i key={i} className={i < at ? "done" : i === at && !ready && !shipped ? `now ${late ? "late" : ""}` : ""} />
        ))}
        <i className={`ship ${shipped ? "done" : ""}`} />
      </span>
      <span className="track-label">{label}</span>
    </span>
  );
}
