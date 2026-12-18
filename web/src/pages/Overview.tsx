import React, { useEffect, useState } from "react";
import { api, type Overview } from "../api";
import type { Ctx } from "../App";
import { LineChart } from "../components/charts";
import { label, money, num, pct } from "../format";

export function OverviewPage({ ctx }: { ctx: Ctx }) {
  const [o, setO] = useState<Overview | null>(null);
  const [metric, setMetric] = useState("revenue");
  const [err, setErr] = useState("");
  useEffect(() => { setO(null); api.overview(ctx.ds.name, ctx.periods).then(setO).catch((e) => setErr(e.message)); }, [ctx.ds.name, ctx.periods]);
  if (err) return <p className="alert">{err}</p>;
  if (!o) return <p className="muted">Loading…</p>;
  const k = Object.fromEntries(o.kpis.map((x) => [x.key, x]));
  const diverge = k.profit && k.revenue && (k.revenue.change_pct ?? 0) > 0 && (k.profit.change_pct ?? 0) < 0;
  const chartable = ["revenue", "contribution", "profit"];
  const fmt = (key: string, v: string | number) => key === "margin_pct" ? `${num(v)}%` : ["units", "orders"].includes(key) ? num(v) : money(v);
  return (
    <>
      {diverge && (
        <a className="callout" href="#/investigate">
          <span><b>Revenue rose {Math.abs(k.revenue.change_pct ?? 0).toFixed(1)}% but operating profit fell {Math.abs(k.profit.change_pct ?? 0).toFixed(1)}%.</b> See which products,
            regions and costs explain it.</span><span className="btn primary">Investigate</span>
        </a>
      )}
      <div className="kpis six" role="tablist" aria-label="Metric shown in the chart" style={{ ["--n" as string]: o.kpis.length } as React.CSSProperties}>
        {o.kpis.map((x, i) => {
          const good = x.key === "margin_pct" ? (x.change_pts ?? 0) >= 0 : (x.change_pct ?? 0) >= 0;
          const can = chartable.includes(x.key);
          return (
            <button key={x.key} role="tab" aria-selected={metric === x.key} disabled={!can}
              className={`kpi${metric === x.key ? " on" : ""}${can ? "" : " static"}`} onClick={() => can && setMetric(x.key)}>
              <span className="kpi-label">{x.label}{can && <kbd>{i + 1}</kbd>}</span>
              <span className="kpi-n">{fmt(x.key, x.after)}</span>
              <span className="kpi-sub">
                <span className={`chip ${good ? "ok" : "error"}`}>
                  {x.key === "margin_pct" ? `${(x.change_pts ?? 0) >= 0 ? "+" : "−"}${Math.abs(x.change_pts ?? 0).toFixed(1)} pts` : pct(x.change_pct)}
                </span> from {fmt(x.key, x.before)}
              </span>
            </button>
          );
        })}
      </div>
      <section className="panel pad-l">
        <h2 className="h3">{label(metric === "profit" ? "operating_profit" : metric)} by month</h2>
        <p className="muted small">The shaded months are the later period.</p>
        <LineChart name={label(metric)} format={(v) => money(v)} splitAt={ctx.periods.p1[0]}
          points={o.trend.map((t) => ({ x: t.month, y: (t as Record<string, number | string>)[metric] as number ?? 0 }))} />
      </section>
      <div className="grid2">
        {Object.entries(o.breakdown).map(([dim, rows]) => (
          <section key={dim} className="panel">
            <h2 className="h3 pad-h">Revenue by {label(dim).toLowerCase()}</h2>
            <ul className="barlist">
              {rows.map((r) => (
                <li key={r.value}>
                  <span className="bar" style={{ width: `${Math.max(2, r.share * 100)}%` }} />
                  <span className="bl-name">{r.value}</span>
                  <span className="bl-val">{money(r.after)}</span>
                  <span className={`bl-chg ${r.change_pct === null ? "new" : r.change_pct >= 0 ? "up" : "down"}`}>
                    {r.change_pct === null ? "new" : pct(r.change_pct)}</span>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </>
  );
}
