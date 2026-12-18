import { useEffect, useState } from "react";
import { Printer, Table2, X } from "lucide-react";
import { api, type Driver, type Investigation, type Records } from "../api";
import type { Ctx } from "../App";
import { Waterfall } from "../components/charts";
import { fmtCell, fmtDate, label, money, smallestUnit } from "../format";

export function InvestigatePage({ ctx }: { ctx: Ctx }) {
  const [inv, setInv] = useState<Investigation | null>(null);
  const [err, setErr] = useState("");
  const [table, setTable] = useState(false);
  const [open, setOpen] = useState<Driver | null>(null);
  const [focus, setFocus] = useState<string | null>(null);
  useEffect(() => { setInv(null); setErr(""); api.investigate(ctx.ds.name, ctx.periods).then(setInv).catch((e) => setErr(e.message)); },
    [ctx.ds.name, ctx.periods]);
  if (err) return <p className="alert">{err}</p>;
  if (!inv) return <p className="muted">Working out the bridge…</p>;
  const t = inv.totals;
  const hasFixed = inv.effects.some((e) => e.key === "fixed" && Number(e.amount) !== 0) || Number(t.fixed0) !== 0;
  const pname = !inv.has_cost ? "Revenue" : hasFixed ? "Operating profit" : "Contribution";
  const effects = inv.effects.filter((e) => Number(e.amount) !== 0);
  const steps: { label: string; value: number; total?: boolean }[] = [{ label: `${pname} before`, value: Number(t.profit0), total: true },
    ...effects.map((e) => ({ label: e.name, value: Number(e.amount) })),
    { label: `${pname} after`, value: Number(t.profit1), total: true }];
  const change = Number(t.profit1) - Number(t.profit0);
  const shown = focus ? inv.drivers.filter((d) => d.effect === focus) : inv.drivers;
  return (
    <>
      <p className="headline">
        {inv.has_cost && <>Revenue went from <b>{money(t.revenue0)}</b> to <b>{money(t.revenue1)}</b>. </>}{pname} went
        from <b>{money(t.profit0)}</b> to <b>{money(t.profit1)}</b>, a change of <b className={change < 0 ? "neg" : "pos"}>{money(change, true)}</b>.
        The bridge below splits that change exactly, to the {smallestUnit()}.
      </p>
      {inv.notes.map((n) => <p key={n} className="alert soft">{n}</p>)}
      <section className="panel pad-l">
        <div className="row-between">
          <h2 className="h3">{pname} bridge</h2>
          <div className="actions">
            <button className="btn quiet small" onClick={() => setTable(!table)} aria-pressed={table}><Table2 size={15} /> {table ? "Chart" : "Table"}</button>
            <a className="btn secondary small" href={api.reportUrl(ctx.ds.name, ctx.periods)} target="_blank" rel="noreferrer"><Printer size={15} /> Report</a>
          </div>
        </div>
        {table ? (
          <table className="table compact">
            <tbody>
              {steps.map((s) => <tr key={s.label}><td>{s.total ? <b>{s.label}</b> : s.label}</td><td className="n">{s.total ? <b>{money(s.value)}</b> : money(s.value, true)}</td></tr>)}
            </tbody>
          </table>
        ) : <div className="waterfall-wrap"><Waterfall steps={steps} format={(v, s) => money(v, s)} onPick={(i) => setFocus(effects[i - 1]?.key === focus ? null : effects[i - 1]?.key ?? null)} /></div>}
        <p className="muted small">Blue raised {pname.toLowerCase()}, red lowered it. Click a bar to see only its drivers.</p>
      </section>

      <div className="row-between drivers-head">
        <h2 className="h3">Where it happened{focus && <span className="chip quiet big">{effects.find((e) => e.key === focus)?.name}</span>}</h2>
        {focus && <button className="btn quiet small" onClick={() => setFocus(null)}>Show all drivers</button>}
      </div>
      <ol className="drivers">
        {shown.map((d, i) => (
          <li key={i} className="panel driver">
            <div className="driver-top">
              <span className={`amt ${Number(d.amount) < 0 ? "neg" : "pos"}`}>{money(d.amount, true)}</span>
              <span className="chip quiet">{d.effect_name}</span>
              <h3>{d.label || Object.values(d.segment).join(", ")}</h3>
              <span className="muted small">{Math.round(d.share_of_effect * 100)}% of this effect</span>
            </div>
            <p className="explain">{d.explain}</p>
            {d.evidence.length > 0 && (
              <ul className="evidence-list" aria-label="Possible reasons in the data">
                {d.evidence.slice(0, 3).map((e) => (
                  <li key={e.column + e.value}>
                    <span className="ev-col">{label(e.column)}</span> <b>{e.value}</b>
                    <span className="shift"><span className="s0" style={{ width: `${e.share0 * 100}%` }} /></span>
                    <span className="muted small">{Math.round(e.share0 * 100)}%</span> to
                    <span className="shift"><span className="s1" style={{ width: `${e.share1 * 100}%` }} /></span>
                    <span className="small">{Math.round(e.share1 * 100)}% of units</span>
                  </li>
                ))}
              </ul>
            )}
            <button className="btn secondary small" onClick={() => setOpen(d)}>Show the records</button>
          </li>
        ))}
      </ol>
      {open && <RecordsDrawer ds={ctx.ds.name} driver={open} onClose={() => setOpen(null)} />}
    </>
  );
}

function RecordsDrawer({ ds, driver, onClose }: { ds: string; driver: Driver; onClose: () => void }) {
  const [which, setWhich] = useState<0 | 1>(driver.effect === "exited" ? 0 : 1);
  const [r, setR] = useState<Records | null>(null);
  const [offset, setOffset] = useState(0);
  const f = which === 1 ? driver.filter1 : driver.filter0;
  useEffect(() => { setR(null); api.records(ds, f, offset).then(setR); }, [ds, which, offset]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const on = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [onClose]);
  const cols = r?.columns ?? [];
  return (
    <div className="drawer-bg" onClick={onClose}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-label="Records behind this driver" onClick={(e) => e.stopPropagation()}>
        <header>
          <div>
            <h2 className="h3">{driver.label || Object.values(driver.segment).join(", ")}</h2>
            <p className="muted small">{driver.effect_name}: {money(driver.amount, true)}</p>
          </div>
          <button className="icon-btn" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </header>
        <div className="seg" role="group" aria-label="Period">
          <button aria-pressed={which === 0} onClick={() => { setWhich(0); setOffset(0); }}>Earlier: {fmtDate(driver.filter0._from)} to {fmtDate(driver.filter0._to)}</button>
          <button aria-pressed={which === 1} onClick={() => { setWhich(1); setOffset(0); }}>Later: {fmtDate(driver.filter1._from)} to {fmtDate(driver.filter1._to)}</button>
        </div>
        {!r ? <p className="muted">Loading…</p> : (
          <>
            <dl className="rec-sum"><div><dt>Order lines</dt><dd>{r.count.toLocaleString("en-IN")}</dd></div><div><dt>Revenue</dt><dd>{money(r.revenue)}</dd></div><div><dt>Contribution</dt><dd>{money(r.contribution)}</dd></div></dl>
            <div className="scroll">
              <table className="table compact">
                <thead><tr>{cols.map((c) => <th key={c} className={/quantity|price|cost/.test(c) ? "n" : ""}>{label(c)}</th>)}</tr></thead>
                <tbody>{r.rows.map((row, i) => <tr key={i}>{cols.map((c) => <td key={c} className={/quantity|price|cost/.test(c) ? "n" : ""}>{fmtCell(c, row[c])}</td>)}</tr>)}</tbody>
              </table>
            </div>
            <div className="actions">
              <button className="btn secondary small" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))}>Previous</button>
              <span className="muted small">{offset + 1}–{Math.min(offset + 50, r.count)} of {r.count}</span>
              <button className="btn secondary small" disabled={offset + 50 >= r.count} onClick={() => setOffset(offset + 50)}>Next</button>
            </div>
          </>
        )}
      </aside>
    </div>
  );
}
