import { useState } from "react";
import { api } from "../api.js";
import { orderLink } from "../components.jsx";

const SAMPLE = `order_id,buyer,country,port,order_date,ship_by,sku,qty,unit_price
NEW-101,Hudson Home Co,USA,New York,2026-11-18,2026-12-30,SH-TBL-01,40,52.00
NEW-101,Hudson Home Co,USA,New York,2026-11-18,2026-12-30,BR-LMP-01,100,34.50`;

export default function Import() {
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const upload = async () => {
    setBusy(true); setResult(null); setError(null);
    try { setResult(await api.importCsv(file)); } catch (e) { setError(e); } finally { setBusy(false); }
  };

  return (
    <>
      <h1>Import orders from a spreadsheet</h1>
      <p>Save your sheet as CSV with one row per order line. Every row is checked first; if any row has a problem,
        nothing is imported and each problem is listed with its line number.</p>
      <pre>{SAMPLE}</pre>
      <p className="muted">Optional column: freight_cost. Without it, freight is estimated from the order's volume.</p>
      <div className="inline">
        <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files[0] || null)} />
        <button disabled={!file || busy} onClick={upload}>{busy ? "Importing…" : "Import"}</button>
      </div>
      {result && <p className="card">Imported {result.imported} order(s): {result.order_ids.map((id, i) => <span key={id}>{i > 0 && ", "}{orderLink(id)}</span>)}</p>}
      {error && (
        <div className="card error">
          <p>{error.message}. Nothing was imported.</p>
          <ul>{error.errors.map((e, i) => <li key={i}>{e}</li>)}</ul>
        </div>
      )}
    </>
  );
}
