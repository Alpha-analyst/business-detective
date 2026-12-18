import { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { api, type ChangeIn, type ScenarioOut } from "../api";
import type { Ctx } from "../App";
import { label, money, symbol } from "../format";

type Row = ChangeIn & { dim: string; value: string };
const blank = (): Row => ({ dim: "", value: "", segment: {}, price_pct: 0, volume_pct: 0, cost_pct: 0, fixed_abs: 0 });

export function ScenarioPage({ ctx }: { ctx: Ctx }) {
  const period = ctx.periods.p1;
  const [rows, setRows] = useState<Row[]>(() => ctx.ds.sample
    ? [{ ...blank(), dim: "product", value: "Air Cooler", cost_pct: -10 }, { ...blank(), fixed_abs: -5000000 }]
    : [blank()]);
  const [members, setMembers] = useState<Record<string, string[]>>({});
  const [out, setOut] = useState<ScenarioOut | null>(null);
  const [err, setErr] = useState("");
  const dims = ctx.ds.dimensions.filter((d) => d !== "customer_id");

  useEffect(() => {
    rows.forEach((r) => {
      if (r.dim && !members[r.dim]) api.members(ctx.ds.name, r.dim).then((m) => setMembers((x) => ({ ...x, [r.dim]: m })));
    });
  }, [rows, ctx.ds.name]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const t = setTimeout(() => {
      const changes = rows.map((r) => ({ ...r, segment: r.dim && r.value ? { [r.dim]: r.value } : {} }))
        .map(({ dim: _d, value: _v, ...c }) => c); // eslint-disable-line @typescript-eslint/no-unused-vars
      api.scenario(ctx.ds.name, period, changes).then((o) => { setOut(o); setErr(""); }).catch((e) => setErr(e.message));
    }, 250);
    return () => clearTimeout(t);
  }, [rows, ctx.ds.name, period[0], period[1]]); // eslint-disable-line react-hooks/exhaustive-deps

  const set = (i: number, p: Partial<Row>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...p } : r)));
  const b = out?.before, a = out?.after;
  const delta = (k: string) => (a && b ? Number(a[k]) - Number(b[k]) : 0);
  return (
    <>
      <p className="lede tight">What happens to profit in the latest period ({period[0]} to {period[1]}) if prices, volumes or costs change?
        Each change applies on top of the ones above it.</p>
      {err && <p className="alert">{err}</p>}
      <div className="scenario">
        <section className="panel">
          <table className="table changes">
            <thead><tr><th>Applies to</th><th className="n">Price %</th><th className="n">Volume %</th><th className="n">Unit cost %</th><th className="n">Fixed costs {symbol().trim()}</th><th /></tr></thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}>
                  <td className="applies">
                    <select aria-label="Column" value={r.dim} onChange={(e) => set(i, { dim: e.target.value, value: "" })}>
                      <option value="">All sales</option>
                      {dims.map((d) => <option key={d} value={d}>{label(d)}</option>)}
                    </select>
                    {r.dim && (
                      <select aria-label="Value" value={r.value} onChange={(e) => set(i, { value: e.target.value })}>
                        <option value="">Choose…</option>
                        {(members[r.dim] ?? []).map((m) => <option key={m} value={m}>{m}</option>)}
                      </select>
                    )}
                  </td>
                  {(["price_pct", "volume_pct", "cost_pct"] as const).map((k) => (
                    <td key={k} className="n"><input type="number" step="0.5" aria-label={label(k)} value={r[k]}
                      onChange={(e) => set(i, { [k]: Number(e.target.value) })} /></td>
                  ))}
                  <td className="n"><input type="number" step="100000" className="wide-in" aria-label="Fixed costs change" value={r.fixed_abs}
                    onChange={(e) => set(i, { fixed_abs: Number(e.target.value) })} /></td>
                  <td><button className="icon-btn" aria-label="Remove change" onClick={() => setRows(rows.filter((_, j) => j !== i))}><Trash2 size={15} /></button></td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="pad-h pad-v"><button className="btn secondary small" onClick={() => setRows([...rows, blank()])}><Plus size={15} /> Add a change</button></div>
        </section>
        <section className="panel result">
          {out && b && a ? (
            <>
              <p className="muted small">Operating profit</p>
              <p className="result-n">{money(a.profit)}</p>
              <p className={delta("profit") >= 0 ? "pos" : "neg"}>{money(delta("profit"), true)} against actual {money(b.profit)}</p>
              <table className="table compact">
                <thead><tr><th /><th className="n">Actual</th><th className="n">Scenario</th></tr></thead>
                <tbody>
                  {(["revenue", "contribution", "fixed", "profit"] as const).map((k) => (
                    <tr key={k}><td>{k === "fixed" ? "Fixed costs" : label(k === "profit" ? "operating_profit" : k)}</td>
                      <td className="n">{money(b[k])}</td><td className="n">{money(a[k])}</td></tr>))}
                </tbody>
              </table>
              <h3 className="h4">Step by step</h3>
              <ol className="steps">{out.steps.map((s, i) => <li key={i}><span>{s.label}</span><b className={Number(s.profit_change) >= 0 ? "pos" : "neg"}>{money(s.profit_change, true)}</b></li>)}</ol>
            </>
          ) : <p className="muted">Calculating…</p>}
        </section>
      </div>
    </>
  );
}
