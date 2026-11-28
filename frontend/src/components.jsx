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
  if (!state.data) return <p className="muted">Loading…</p>;
  return children(state.data);
}

export function RiskBadge({ level }) {
  if (!level) return <span className="badge none">—</span>;
  return <span className={`badge ${level}`}>{level}</span>;
}

export const money = (n) =>
  Number(n).toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });

export const day = (iso) =>
  iso ? new Date(iso + "T00:00:00").toLocaleDateString("en-GB", { day: "2-digit", month: "short" }) : "—";

export const orderLink = (id) => <a href={`#/orders/${encodeURIComponent(id)}`}>{id}</a>;
