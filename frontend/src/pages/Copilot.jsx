import { useEffect, useState } from "react";
import { api } from "../api.js";

const EXAMPLES = [
  "Which high-risk orders are going to New York?",
  "Which orders lost money?",
  "What is the on-time shipping rate for each port?",
  "Which open orders have an unresolved material issue?",
];

export default function Copilot() {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [meta, setMeta] = useState(null);
  useEffect(() => { api.meta().then(setMeta).catch(() => {}); }, []);

  const submit = async (q) => {
    const text = (q ?? question).trim();
    if (text.length < 3) return;
    setQuestion(text); setBusy(true); setError(null); setAnswer(null);
    try { setAnswer(await api.ask(text)); } catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  return (
    <>
      <h1>Ask about your operations</h1>
      <p className="muted">Answers come from the database through a read-only, checked SQL query. The SQL is shown so you can verify it.</p>
      {meta && !meta.copilot && (
        <div className="card">
          <b>The copilot is switched off here.</b>{" "}
          {meta.demo
            ? "This is a public demo, and every question would spend the owner's AI API credit."
            : "No AI provider is configured (set EXPORTOPS_LLM and an API key)."}{" "}
          See the README for how it works, how its accuracy is tested, and how to run it locally.
        </div>
      )}
      <form className="inline" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <input value={question} disabled={meta && !meta.copilot} onChange={(e) => setQuestion(e.target.value)} placeholder="e.g. Which orders to Hamburg are at risk?" />
        <button disabled={busy || (meta && !meta.copilot)}>{busy ? "Thinking…" : "Ask"}</button>
      </form>
      <div className="examples">
        {EXAMPLES.map((q) => <button key={q} className="chip" disabled={busy || (meta && !meta.copilot)} onClick={() => submit(q)}>{q}</button>)}
      </div>
      {error && <p className="error">{error}</p>}
      {answer && !answer.ok && <p className="error">{answer.error}</p>}
      {answer?.ok && answer.cannot_answer && <p className="card">I can't answer that from the data: {answer.cannot_answer}</p>}
      {answer?.ok && !answer.cannot_answer && (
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
      )}
    </>
  );
}
