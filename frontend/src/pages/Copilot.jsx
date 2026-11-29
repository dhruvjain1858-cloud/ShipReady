import { useState } from "react";
import { api } from "../api.js";
import Icon from "../icons.jsx";

const TOPICS = [
  ["Cut-offs and vessels", ["Which high-risk orders are going to New York?", "Which open orders must ship in the next 7 days?",
                            "How many orders were shipped late?"]],
  ["Production floor", ["Which orders are currently in polishing?", "How many open orders are in each production stage?",
                        "Which open orders have an unresolved material issue?"]],
  ["Buyers and margins", ["Which orders lost money?", "Which buyer has brought the most revenue?",
                          "What is the on-time shipping rate for each destination port?"]],
];

const HOW = [
  ["assistant", "You ask in plain English", "About orders, ports, stages, buyers or margins."],
  ["orders", "It writes one database query", "Using export terms defined for this company: at risk, late, margin, CBM."],
  ["qc", "The query is inspected", "Read-only, approved tables only, no system functions, row limit added."],
  ["warehouse", "It runs with read-only access", "A database role that can only read, inside a read-only transaction, 3-second limit."],
];

export default function Copilot({ meta }) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const off = meta && !meta.copilot;

  const submit = async (q) => {
    const text = (q ?? question).trim();
    if (text.length < 3 || off) return;
    setQuestion(text); setBusy(true); setError(null); setAnswer(null);
    try { setAnswer(await api.ask(text)); } catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  return (
    <>
      <h1>Ops assistant</h1>
      <p className="lede">Ask about the order book in the words you would use on the floor or with a forwarder. Every answer comes from
        the operations database and shows the query it ran, so you can check it.</p>

      {off && (
        <div className="notice" role="status">
          <b>The assistant is switched off in this public demo.</b>{" "}
          {meta.demo ? "Each question would spend the owner's AI credit, so it runs only in a local install with an API key."
                     : "No AI provider is configured. Set EXPORTOPS_LLM and an API key to turn it on."}{" "}
          Its accuracy is measured on 40 test questions; see the project README.
        </div>
      )}

      <div className="grid-2">
        <section className="panel" aria-labelledby="ask-title">
          <h2 id="ask-title">Ask a question</h2>
          <form className="filters" style={{ marginTop: 12 }} onSubmit={(e) => { e.preventDefault(); submit(); }}>
            <input value={question} disabled={off} onChange={(e) => setQuestion(e.target.value)} aria-label="Question"
                   placeholder="e.g. Which orders to Hamburg are at risk this week?" style={{ flex: 1, minWidth: 240 }} />
            <button disabled={busy || off}>{busy ? "Checking the order book…" : "Ask"}</button>
          </form>
          {TOPICS.map(([topic, qs]) => (
            <div key={topic} className="topic">
              <div className="topic-name">{topic}</div>
              {qs.map((q) => <button key={q} className="suggestion" disabled={busy || off} onClick={() => submit(q)}>{q}</button>)}
            </div>
          ))}
        </section>

        <section className="panel" aria-labelledby="how-title">
          <h2 id="how-title">How an answer is produced</h2>
          <ol className="how">
            {HOW.map(([icon, title, text]) => (
              <li key={title}><span className="how-icon"><Icon name={icon} size={18} /></span>
                <div><b>{title}</b><div className="small muted">{text}</div></div></li>
            ))}
          </ol>
          <p className="small muted" style={{ marginBottom: 0 }}>If the data can't answer a question, such as a forecast or an opinion,
            the assistant says so instead of guessing.</p>
        </section>
      </div>

      {error && <p className="error">{error}</p>}
      {answer && !answer.ok && <p className="error">{answer.error}</p>}
      {answer?.ok && answer.cannot_answer && <p className="panel stack">The order book can't answer that: {answer.cannot_answer}</p>}
      {answer?.ok && !answer.cannot_answer && (
        <section className="panel stack" aria-label="Answer">
          <p style={{ marginTop: 0 }}>{answer.explanation}
            {answer.retries > 0 && <span className="muted"> It corrected its own query after {answer.retries} failed attempt{answer.retries > 1 ? "s" : ""}.</span>}</p>
          <pre>{answer.sql}</pre>
          {answer.rows.length === 0 ? <p className="muted">No matching records.</p> : (
            <div className="table-scroll" style={{ marginTop: 14 }}>
              <table className="data">
                <thead><tr>{answer.columns.map((c) => <th key={c}>{c.replaceAll("_", " ")}</th>)}</tr></thead>
                <tbody>{answer.rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j}>{v === null ? "—" : String(v)}</td>)}</tr>)}</tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </>
  );
}
