import { useState } from "react";
import { api } from "../api.js";
import { orderLink } from "../components.jsx";
import Icon from "../icons.jsx";

const COLUMNS = [
  ["order_id", "Your order or proforma number", "NEW-101", "New; must not exist yet"],
  ["buyer", "Buyer company name", "Hudson Home Co", "New buyers are created"],
  ["country", "Buyer country", "USA", "Required"],
  ["port", "Port of discharge", "New York", "Required"],
  ["order_date", "Order confirmation date", "2026-11-18", "YYYY-MM-DD"],
  ["ship_by", "Vessel cut-off at the port of loading", "2026-12-30", "After order_date"],
  ["sku", "Product code from the catalogue", "SH-TBL-01", "Must exist in the catalogue"],
  ["qty", "Pieces on this line", "40", "Whole number above 0"],
  ["unit_price", "Price per piece, USD", "52.00", "Above 0"],
  ["freight_cost", "Sea freight for the whole order, USD (optional)", "780", "Estimated from volume if empty"],
];

const TEMPLATE = `order_id,buyer,country,port,order_date,ship_by,sku,qty,unit_price,freight_cost
NEW-101,Hudson Home Co,USA,New York,2026-11-18,2026-12-30,SH-TBL-01,40,52.00,
NEW-101,Hudson Home Co,USA,New York,2026-11-18,2026-12-30,BR-LMP-01,100,34.50,
NEW-102,Oslo Living AS,Norway,Oslo,2026-11-19,2027-01-15,TX-RUG-01,30,98.00,
`;

export default function Import() {
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const upload = async () => {
    setBusy(true); setResult(null); setError(null);
    try { setResult(await api.importCsv(file)); } catch (e) { setError(e); } finally { setBusy(false); }
  };
  const template = `data:text/csv;charset=utf-8,${encodeURIComponent(TEMPLATE)}`;

  return (
    <>
      <h1>Import order book</h1>
      <p className="lede">Bring confirmed orders in from your spreadsheet: one row per order line, saved as CSV. Every row is checked
        before anything is saved. If one row is wrong, nothing is imported and the validation report lists each problem by line.</p>

      <div className="grid-2">
        <section className="panel" aria-labelledby="up-title">
          <h2 id="up-title">Upload</h2>
          <ol className="how">
            <li><span className="how-icon"><Icon name="orders" size={18} /></span>
              <div><b>Start from the template</b><div className="small muted">
                <a href={template} download="shipready-order-book-template.csv">Download the CSV template</a> with three example lines.</div></div></li>
            <li><span className="how-icon"><Icon name="import" size={18} /></span>
              <div><b>Choose your file</b>
                <div className="filters" style={{ margin: "8px 0 0" }}>
                  <input type="file" accept=".csv,text/csv" aria-label="Order book CSV" onChange={(e) => setFile(e.target.files[0] || null)} />
                </div></div></li>
            <li><span className="how-icon"><Icon name="qc" size={18} /></span>
              <div><b>Check and import</b><div style={{ marginTop: 8 }}>
                <button disabled={!file || busy} onClick={upload}>{busy ? "Checking every row…" : "Check and import"}</button></div></div></li>
          </ol>

          {result && (
            <div className="result ok" role="status">
              <Icon name="check" size={18} /> <div><b>{result.imported} order{result.imported === 1 ? "" : "s"} imported</b>
                <div className="small">{result.order_ids.map((id, i) => <span key={id}>{i > 0 && ", "}{orderLink(id)}</span>)} start at cutting
                  and appear in Export orders with their risk.</div></div>
            </div>
          )}
          {error && (
            <div className="result bad" role="alert">
              <Icon name="alert" size={18} />
              <div><b>Nothing was imported.</b> <span className="small">{error.message}.</span>
                {error.errors.length > 0 && (
                  <table className="data report"><thead><tr><th>Where</th><th>Problem</th></tr></thead>
                    <tbody>{error.errors.map((e, i) => {
                      const m = e.match(/^Line (\d+): (.*)$/);
                      return <tr key={i}><td className="mono nowrap">{m ? `Line ${m[1]}` : "File"}</td><td>{m ? m[2] : e}</td></tr>;
                    })}</tbody></table>
                )}
              </div>
            </div>
          )}
        </section>

        <section className="panel flush" aria-labelledby="cols-title">
          <div className="section-head"><h2 id="cols-title">Columns</h2><span className="muted">Header row required</span></div>
          <div className="table-scroll" style={{ marginTop: 12 }}>
            <table className="data">
              <thead><tr><th>Column</th><th>What goes in it</th><th>Rule</th></tr></thead>
              <tbody>{COLUMNS.map(([c, what, ex, rule]) => (
                <tr key={c}><td className="mono nowrap">{c}</td><td>{what}<div className="small muted mono">{ex}</div></td><td className="small">{rule}</td></tr>
              ))}</tbody>
            </table>
          </div>
        </section>
      </div>
    </>
  );
}
