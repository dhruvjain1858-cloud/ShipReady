import { useState } from "react";
import { api } from "../api.js";
import { Loading, useLoad } from "../components.jsx";

const pct = (n, d) => (d ? `${Math.round((100 * n) / d)}%` : "—");
const secs = (ms) => (ms == null ? "—" : ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`);
const OUTCOME = { answered: "answered", refused: "declined", failed: "failed" };
const when = (iso) => new Date(iso).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });

function Row({ t }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <tr className="clickable" onClick={() => setOpen(!open)}>
        <td className="muted">{when(t.at)}</td>
        <td><span className="kind">{t.kind === "agent" ? "Agent" : "SQL"}</span></td>
        <td>{t.question}</td>
        <td><span className={`outcome ${t.outcome}`}>{OUTCOME[t.outcome] || t.outcome}</span></td>
        <td>{t.kind === "agent" ? t.steps.length : t.llm_calls}</td>
        <td>{secs(t.latency_ms)}</td>
        <td>{(t.input_tokens + t.output_tokens).toLocaleString()}</td>
      </tr>
      {open && (
        <tr className="detail">
          <td colSpan={7}>
            {t.answer && <p><b>Answer:</b> {t.answer}</p>}
            {t.error && <p className="error"><b>Error:</b> {t.error}</p>}
            {t.steps.length > 0 && <pre>{JSON.stringify(t.steps, null, 2)}</pre>}
            <p className="muted">Model: {t.model || "—"} · {t.llm_calls} model call(s)</p>
          </td>
        </tr>
      )}
    </>
  );
}

export default function AiLog() {
  const state = useLoad(() => api.traces());
  return (
    <>
      <h1>AI log</h1>
      <p className="muted">Every question asked to the agent or the SQL copilot: what it did, whether it worked, how long it took and what it cost in tokens. Use it to spot failures and slow answers. Click a row for details.</p>
      <Loading state={state}>
        {({ summary: s, tools, recent }) => s.calls === 0 ? (
          <div className="card empty">No AI questions logged yet. Ask one on the <a href="#/copilot">Ask AI</a> page and it will show up here.</div>
        ) : (
          <>
            <div className="cards ai">
              <p className="stat card"><b>{s.calls}</b>questions</p>
              <p className="stat card good"><b>{pct(s.answered, s.calls)}</b>answered</p>
              <p className="stat card"><b>{s.refused}</b>declined (no data)</p>
              <p className={`stat card ${s.failed ? "high" : ""}`}><b>{s.failed}</b>failed</p>
              <p className="stat card"><b>{secs(s.avg_latency_ms)}</b>average time (p95 {secs(s.p95_latency_ms)})</p>
              <p className="stat card"><b>{Number(s.avg_tokens || 0).toLocaleString()}</b>tokens per question</p>
            </div>
            {tools.length > 0 && (
              <>
                <h2>Tools the agent used</h2>
                <div className="card">
                  {tools.map((t) => (
                    <div key={t.tool} className="toolbar-row">
                      <span className="toolname">{t.tool}</span>
                      <div className="bar wide"><span style={{ width: `${(100 * t.calls) / tools[0].calls}%` }} /></div>
                      <span className="muted">{t.calls} call{t.calls === 1 ? "" : "s"}{t.errors ? `, ${t.errors} error${t.errors === 1 ? "" : "s"}` : ""}</span>
                    </div>
                  ))}
                </div>
              </>
            )}
            <h2>Recent questions</h2>
            <table>
              <thead><tr><th>When</th><th>Type</th><th>Question</th><th>Outcome</th><th>Steps</th><th>Time</th><th>Tokens</th></tr></thead>
              <tbody>{recent.map((t) => <Row key={t.id} t={t} />)}</tbody>
            </table>
          </>
        )}
      </Loading>
    </>
  );
}
