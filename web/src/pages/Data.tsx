import { useState } from "react";
import { Trash2 } from "lucide-react";
import { api, type Dataset, type LoadReport } from "../api";
import { fmtDate, label } from "../format";

export function DataPage({ datasets, onChange }: { datasets: Dataset[]; onChange: (pick?: string) => void }) {
  const [name, setName] = useState("");
  const [sales, setSales] = useState<File | null>(null);
  const [fixed, setFixed] = useState<File | null>(null);
  const [currency, setCur] = useState("INR");
  const [rep, setRep] = useState<LoadReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const upload = async () => {
    if (!sales) return;
    setBusy(true); setErr(""); setRep(null);
    try {
      const r = await api.upload(name || sales.name.replace(/\.csv$/i, ""), sales, fixed ?? undefined, currency);
      setRep(r);
      if (r.ok) onChange(r.name);
    } catch (e) { setErr((e as Error).message); }
    setBusy(false);
  };
  return (
    <div className="page">
      <header className="page-head"><div><h1>Data</h1>
        <p className="lede">Upload order lines as CSV: a date, a product, quantity, and price (or revenue). Cost, region, channel,
          customer and any other columns are optional and become things you can slice by. Files stay on this machine.</p></div></header>
      {datasets.length > 0 && (
        <section className="panel mb">
          <table className="table">
            <thead><tr><th>Dataset</th><th>Dates</th><th className="n">Order lines</th><th>Columns to slice by</th><th>Fixed costs</th><th><span className="sr">Delete</span></th></tr></thead>
            <tbody>{datasets.map((d) => (
              <tr key={d.name}>
                <td>{d.label}{d.sample && <span className="chip quiet">sample, fictional</span>}</td>
                <td className="ink2 nowrap">{fmtDate(d.first_date)} to {fmtDate(d.last_date)}</td>
                <td className="n">{d.rows.toLocaleString("en-IN")}</td>
                <td className="ink2">{d.dimensions.map(label).join(", ")}</td>
                <td className="ink2">{d.fixed_costs ? "Loaded" : "None"}</td>
                <td><button className="icon-btn" aria-label={`Delete ${d.label}`} onClick={async () => {
                  if (confirm(`Delete ${d.label}? This removes the data from this app.`)) { await api.remove(d.name); onChange(); }
                }}><Trash2 size={16} /></button></td>
              </tr>))}
            </tbody>
          </table>
        </section>
      )}
      <section className="panel pad-l form-narrow">
        <h2 className="h3">Add a dataset</h2>
        <label className="field"><span>Name</span><input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Shop sales 2024-25" /></label>
        <label className="field"><span>Currency</span>
          <select value={currency} onChange={(e) => setCur(e.target.value)} className="cur">
            <option value="INR">Indian rupee (₹, crore and lakh)</option><option value="GBP">Pound sterling (£)</option>
            <option value="USD">US dollar ($)</option><option value="EUR">Euro (€)</option>
          </select></label>
        <label className="field"><span>Sales CSV</span><input type="file" accept=".csv" onChange={(e) => setSales(e.target.files?.[0] ?? null)} /></label>
        <label className="field"><span>Fixed costs CSV <em className="muted">optional: month, cost_head, amount</em></span>
          <input type="file" accept=".csv" onChange={(e) => setFixed(e.target.files?.[0] ?? null)} /></label>
        <div className="actions">
          <button className="btn primary" disabled={!sales || busy} onClick={upload}>{busy ? "Checking the file… (large files take up to a minute)" : "Upload and check"}</button>
          {!datasets.some((d) => d.sample) && <button className="btn secondary" onClick={async () => { await api.sample(); onChange("sales"); }}>Load the sample data</button>}
        </div>
        {err && <p className="alert">{err}</p>}
        {rep && (
          <div className="load-report">
            <p className={rep.ok ? "pos" : "neg"}><b>{rep.ok ? `Loaded ${rep.rows_loaded.toLocaleString("en-IN")} of ${rep.rows_read.toLocaleString("en-IN")} rows.` : "The file was not loaded."}</b></p>
            {Object.keys(rep.mapping).length > 0 && <p className="small">Columns understood: {Object.entries(rep.mapping).map(([k, v]) => `${v} as ${label(k).toLowerCase()}`).join(", ")}.</p>}
            <ul>{rep.issues.map((i, k) => <li key={k} className={i.level}>{i.message}{i.rows.length > 0 && <span className="muted"> Lines {i.rows.slice(0, 8).join(", ")}{i.rows.length > 8 ? "…" : ""}.</span>}</li>)}</ul>
            {rep.ok && <a className="btn secondary small" href="#/">Open the overview</a>}
          </div>
        )}
      </section>
    </div>
  );
}
