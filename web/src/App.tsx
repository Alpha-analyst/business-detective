import { useCallback, useEffect, useState } from "react";
import { BarChart3, Search, MessageSquareText, SlidersHorizontal, Database, Cpu } from "lucide-react";
import { api, type Dataset, type Preset, type Periods } from "./api";
import { OverviewPage } from "./pages/Overview";
import { InvestigatePage } from "./pages/Investigate";
import { AskPage } from "./pages/Ask";
import { ScenarioPage } from "./pages/Scenario";
import { DataPage } from "./pages/Data";
import { fmtDate, setCurrency } from "./format";

const NAV = [
  { path: "/", label: "Overview", key: "O", icon: BarChart3 },
  { path: "/investigate", label: "Investigate", key: "I", icon: Search },
  { path: "/ask", label: "Ask your data", key: "A", icon: MessageSquareText },
  { path: "/scenarios", label: "Scenarios", key: "S", icon: SlidersHorizontal },
  { path: "/data", label: "Data", key: "D", icon: Database },
];

export type Ctx = { ds: Dataset; periods: Periods; presets: Preset[] };

function useRoute() {
  const [h, setH] = useState(window.location.hash.slice(1) || "/");
  useEffect(() => {
    const on = () => setH(window.location.hash.slice(1) || "/");
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return h;
}

export default function App() {
  const route = useRoute();
  const [datasets, setDatasets] = useState<Dataset[] | null>(null);
  const [current, setCurrent] = useState<string>(() => localStorageGet("bd.dataset") ?? "");
  const [presets, setPresets] = useState<Preset[]>([]);
  const [periods, setPeriods] = useState<Periods | null>(null);
  const [ai, setAi] = useState("…");
  const [demo, setDemo] = useState<{ hours: number; mb: number } | null>(null);
  const [err, setErr] = useState("");

  const reload = useCallback(async (pick?: string) => {
    try {
      const d = await api.datasets();
      setDatasets(d);
      const name = pick ?? (d.find((x) => x.name === current) ? current : d[0]?.name ?? "");
      setCurrent(name);
    } catch (e) { setErr((e as Error).message); }
  }, [current]);

  useEffect(() => {
    reload();
    const health = () => api.health().then((h) => { setAi(h.ai); if (h.demo) setDemo({ hours: h.demo_hours, mb: h.max_mb }); })
      .catch(() => setAi("unreachable"));
    health();
    window.addEventListener("ai-changed", health);
    return () => window.removeEventListener("ai-changed", health);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!current) return;
    localStorageSet("bd.dataset", current);
    setPeriods(null);
    api.periods(current).then((p) => { setPresets(p); setPeriods(p[0] ? { p0: p[0].p0, p1: p[0].p1 } : null); })
      .catch((e) => setErr(e.message));
  }, [current]);

  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.metaKey || e.ctrlKey || e.altKey || t.closest("input, textarea, select, [contenteditable]")) return;
      const n = NAV.find((x) => x.key.toLowerCase() === e.key.toLowerCase());
      if (n) window.location.hash = n.path;
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, []);

  const ds = datasets?.find((d) => d.name === current);
  setCurrency(ds?.currency ?? "INR");
  const page = NAV.find((n) => n.path === route) ?? NAV[0];
  const ctx = ds && periods ? { ds, periods, presets } : null;

  return (
    <div className="shell">
      <aside className="sidebar" aria-label="Main">
        <a className="brand" href="#/">
          <svg width="22" height="22" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="7" fill="var(--ink)" />
            <circle cx="14" cy="14" r="6.5" fill="none" stroke="#fff" strokeWidth="2.5" />
            <path d="M19 19l5.5 5.5" stroke="var(--mark)" strokeWidth="3" strokeLinecap="round" /></svg>
          Business Detective
        </a>
        {datasets && datasets.length > 0 && (
          <label className="ds-pick">
            <span className="sr">Dataset</span>
            <select value={current} onChange={(e) => setCurrent(e.target.value)}>
              {datasets.map((d) => <option key={d.name} value={d.name}>{d.label}</option>)}
            </select>
          </label>
        )}
        <nav>
          {NAV.map((n) => (
            <a key={n.path} href={`#${n.path}`} className={page.path === n.path ? "nav active" : "nav"} aria-current={page.path === n.path ? "page" : undefined}>
              <n.icon size={16} strokeWidth={1.75} aria-hidden="true" /><span>{n.label}</span><kbd>{n.key}</kbd>
            </a>
          ))}
        </nav>
        <div className="side-foot">
          <p className="ai"><Cpu size={14} strokeWidth={1.75} aria-hidden="true" /> AI: {ai === "off" ? "off (rules only)" : ai}</p>
          <p>Every number is computed by the database or exact decimal arithmetic. AI never supplies a figure.</p>
        </div>
      </aside>
      <main className="main">
        {demo && <p className="demo-note">Public demo. Your uploads are visible only to you and deleted after {demo.hours} hours.
          Do not upload confidential data. Files up to {demo.mb} MB.</p>}
        {err && <p className="alert" role="alert">{err}</p>}
        {page.path === "/data" ? <DataPage datasets={datasets ?? []} onChange={reload} /> :
          datasets && datasets.length === 0 ? (
            <div className="page"><div className="empty"><h2>No data yet</h2>
              <p>Upload a sales CSV, or load the sample: a fictional appliance maker whose revenue rose 35% while operating profit fell.</p>
              <a className="btn primary" href="#/data">Add data</a></div></div>
          ) : !ctx ? <div className="page"><p className="muted">Loading…</p></div> : (
            <div className="page wide">
              <header className="page-head">
                <div>
                  <h1>{page.label}</h1>
                  <p className="lede">{ctx.ds.label}{ctx.ds.sample && <span className="chip quiet">sample, fictional</span>}</p>
                </div>
                {page.path !== "/ask" && page.path !== "/scenarios" && (
                  <PeriodPicker ctx={ctx} onChange={setPeriods} />
                )}
              </header>
              {page.path === "/" && <OverviewPage ctx={ctx} />}
              {page.path === "/investigate" && <InvestigatePage ctx={ctx} />}
              {page.path === "/ask" && <AskPage ctx={ctx} />}
              {page.path === "/scenarios" && <ScenarioPage ctx={ctx} />}
            </div>
          )}
      </main>
    </div>
  );
}

function PeriodPicker({ ctx, onChange }: { ctx: Ctx; onChange: (p: Periods) => void }) {
  const [custom, setCustom] = useState(false);
  const cur = ctx.presets.findIndex((p) => p.p0[0] === ctx.periods.p0[0] && p.p1[1] === ctx.periods.p1[1]);
  return (
    <div className="periods">
      <select aria-label="Compare" value={custom || cur < 0 ? "custom" : String(cur)}
        onChange={(e) => { if (e.target.value === "custom") setCustom(true); else { setCustom(false); const p = ctx.presets[+e.target.value]; onChange({ p0: p.p0, p1: p.p1 }); } }}>
        {ctx.presets.map((p, i) => <option key={p.label} value={i}>{p.label}</option>)}
        <option value="custom">Custom dates</option>
      </select>
      {custom || cur < 0 ? (
        <span className="custom-dates">
          {(["p0", "p1"] as const).map((k) => (
            <span key={k}>
              <input type="date" aria-label={`${k === "p0" ? "Earlier" : "Later"} period start`} value={ctx.periods[k][0]}
                onChange={(e) => onChange({ ...ctx.periods, [k]: [e.target.value, ctx.periods[k][1]] })} />
              <input type="date" aria-label={`${k === "p0" ? "Earlier" : "Later"} period end`} value={ctx.periods[k][1]}
                onChange={(e) => onChange({ ...ctx.periods, [k]: [ctx.periods[k][0], e.target.value] })} />
            </span>
          ))}
        </span>
      ) : <span className="muted small">{fmtDate(ctx.periods.p1[0])} to {fmtDate(ctx.periods.p1[1])}, against {fmtDate(ctx.periods.p0[0])} to {fmtDate(ctx.periods.p0[1])}</span>}
    </div>
  );
}

function localStorageGet(k: string) { try { return window.localStorage.getItem(k); } catch { return null; } }
function localStorageSet(k: string, v: string) { try { window.localStorage.setItem(k, v); } catch { /* storage unavailable */ } }
