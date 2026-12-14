import { useEffect, useState } from "react";
import { api } from "../api.js";

const MODES = {
  agent: {
    label: "Agent",
    blurb: "Picks the right tools (orders, risk, reports, or a checked SQL query), then answers. Every step is shown.",
    examples: [
      "What needs my attention today?",
      "Why is EO-2701 at risk, and what should we do?",
      "Which orders to Felixstowe can share a container?",
      "Which open orders are losing money?",
    ],
  },
  sql: {
    label: "SQL copilot",
    blurb: "Turns one question into one read-only, checked SQL query. The SQL is shown so you can verify it.",
    examples: [
      "Which high-risk orders are going to New York?",
      "What is the on-time shipping rate for each port?",
      "Which open orders have an unresolved material issue?",
    ],
  },
};

const TOOL_LABEL = {
  daily_brief: "Daily brief", list_orders: "List orders", get_order: "Open order",
  get_report: "Run report", ask_database: "Query database",
};

// Order ids in the answer become links to the order page.
function Rich({ text }) {
  return text.split("\n").filter((l) => l.trim()).map((raw, i) => {
    const bullet = /^\s*[-*•]\s+/.test(raw);
    const line = raw.replace(/^\s*[-*•]\s+/, "");
    return (
    <p key={i} className={bullet ? "answer-line bullet" : "answer-line"}>
      {line.split(/(EO-\d{3,5})/g).map((part, j) =>
        /^EO-\d{3,5}$/.test(part) ? <a key={j} href={`#/orders/${part}`}>{part}</a> : part.replace(/\*\*/g, ""))}
    </p>
    );
  });
}

function argText(args) {
  const parts = Object.entries(args || {}).filter(([, v]) => v !== null && v !== undefined && v !== "");
  return parts.map(([k, v]) => `${k}: ${v}`).join(", ");
}

function AgentResult({ a }) {
  return (
    <div className="card answer">
      {a.ok ? <Rich text={a.answer} /> : <p className="error">{a.error}</p>}
      {a.steps.length > 0 && (
        <>
          <div className="steps-title">How it got there</div>
          <ol className="steps">
            {a.steps.map((s, i) => (
              <li key={i} className={s.ok ? "" : "failed"}>
                <span className="step-n">{i + 1}</span>
                <b>{TOOL_LABEL[s.tool] || s.tool}</b>
                {argText(s.args) && <span className="muted"> · {argText(s.args)}</span>}
                <span className="step-ms">{s.ok ? `${s.ms} ms` : "error, retried"}</span>
              </li>
            ))}
          </ol>
        </>
      )}
      <div className="answer-meta">
        {a.llm_calls} model call{a.llm_calls === 1 ? "" : "s"} · {(a.input_tokens + a.output_tokens).toLocaleString()} tokens
        · {a.latency_ms < 1000 ? `${a.latency_ms} ms` : `${(a.latency_ms / 1000).toFixed(1)} s`} · logged in <a href="#/ai-log">AI log</a>
      </div>
    </div>
  );
}

function SqlResult({ answer }) {
  if (!answer.ok) return <p className="error">{answer.error}</p>;
  if (answer.cannot_answer) return <p className="card">I can't answer that from the data: {answer.cannot_answer}</p>;
  return (
    <div className="card">
      <p>{answer.explanation}{answer.retries > 0 && <span className="muted"> (fixed its own query after {answer.retries} failed attempt{answer.retries > 1 ? "s" : ""})</span>}</p>
      <pre>{answer.sql}</pre>
      {answer.rows.length === 0 ? <p className="muted">No matching rows.</p> : (
        <table>
          <thead><tr>{answer.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
          <tbody>{answer.rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j}>{v === null ? "—" : String(v)}</td>)}</tr>)}</tbody>
        </table>
      )}
    </div>
  );
}

export default function Copilot() {
  const [mode, setMode] = useState("agent");
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [meta, setMeta] = useState(null);
  useEffect(() => { api.meta().then(setMeta).catch(() => {}); }, []);
  const off = meta && !meta.copilot;

  const submit = async (q) => {
    const text = (q ?? question).trim();
    if (text.length < 3) return;
    setQuestion(text); setBusy(true); setError(null); setResult(null);
    try {
      const data = mode === "agent" ? await api.agent(text) : await api.ask(text);
      setResult({ mode, data });
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  return (
    <>
      <h1>Ask about your operations</h1>
      <div className="segmented">
        {Object.entries(MODES).map(([key, m]) => (
          <button key={key} className={mode === key ? "on" : ""} onClick={() => { setMode(key); setResult(null); }}>{m.label}</button>
        ))}
      </div>
      <p className="muted">{MODES[mode].blurb} It can only read data, never change it.</p>
      {off && (
        <div className="card">
          <b>AI is switched off here.</b>{" "}
          {meta.demo
            ? "This is a public demo, and every question would spend the owner's AI API credit."
            : "No AI provider is configured (set EXPORTOPS_LLM and an API key)."}{" "}
          The README shows how it works, how its accuracy is tested, and how to run it locally or connect it to Claude through MCP.
        </div>
      )}
      <form className="inline" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <input value={question} disabled={off} onChange={(e) => setQuestion(e.target.value)} placeholder="e.g. Which orders to Hamburg are at risk?" />
        <button disabled={busy || off}>{busy ? "Working…" : "Ask"}</button>
      </form>
      <div className="examples">
        {MODES[mode].examples.map((q) => <button key={q} className="chip" disabled={busy || off} onClick={() => submit(q)}>{q}</button>)}
      </div>
      {busy && <p className="muted thinking">{mode === "agent" ? "Choosing tools and reading the data…" : "Writing and checking a query…"}</p>}
      {error && <p className="error">{error}</p>}
      {result?.mode === "agent" && <AgentResult a={result.data} />}
      {result?.mode === "sql" && <SqlResult answer={result.data} />}
    </>
  );
}
