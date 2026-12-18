import { useEffect, useRef, useState } from "react";
import { ArrowUp, Check, Code2, Cpu, ListTree, Table2, TriangleAlert, X } from "lucide-react";
import { api, type AIStatus, type Answer, type ApiPreset, type Bench, type Turn } from "../api";
import type { Ctx } from "../App";
import { BarChart, LineChart } from "../components/charts";
import { fmtCell, label, money, num } from "../format";

const SUGGEST = ["Revenue by region", "Why did operating profit fall in FY2025?", "Which supplier had the highest average unit cost for Air Cooler?",
  "What share of revenue came from Online in FY2025?", "Compare revenue FY2024 vs FY2025 by category", "Margin by channel"];

type Item = Answer | { question: string; pending: true };

export function AskPage({ ctx }: { ctx: Ctx }) {
  const [items, setItems] = useState<Item[]>([]);
  const [q, setQ] = useState("");
  const [ai, setAi] = useState<AIStatus | null>(null);
  const [panel, setPanel] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { api.aiStatus().then(setAi).catch(() => setAi(null)); }, []);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [items.length]);

  const history = (): Turn[] => items.filter((x): x is Answer => !("pending" in x) && !!x.sql)
    .slice(-3).map((x) => ({ question: x.question, sql: x.sql, summary: x.summary }));
  const send = async (question: string) => {
    if (!question.trim()) return;
    setQ("");
    const h = history();
    setItems((x) => [...x, { question, pending: true }]);
    try {
      const a = await api.ask(ctx.ds.name, question, h);
      setItems((x) => [...x.slice(0, -1), a]);
    } catch (e) {
      setItems((x) => [...x.slice(0, -1), { question, sql: "", columns: [], rows: [], chart: "table", x: null, y: null, series: null,
        message: (e as Error).message, engine: "", summary: "", summary_checked: false, trace: [], clarify: "", options: [], drivers: [] }]);
    }
  };
  const on = ai && ai.provider !== "off";
  return (
    <div className="ask">
      <div className="ai-bar">
        <span className={`ai-pill ${on ? (ai?.reachable ? "on" : "warn") : ""}`}>
          <Cpu size={14} /> {!on ? "AI off: answering with rules" : ai!.provider === "shared"
            ? `Free demo AI: ${ai!.model} (${ai!.remaining_hour} questions left this hour)`
            : `${ai!.provider === "api" ? "Online AI" : "Local AI"}: ${ai!.model}${ai!.reachable ? "" : " (not reachable)"}`}
        </span>
        <button className="btn quiet small" onClick={() => setPanel(!panel)} aria-expanded={panel}>AI settings</button>
        {items.length > 0 && <button className="btn quiet small" onClick={() => setItems([])}>New conversation</button>}
      </div>
      {panel && <AIPanel ai={ai} onChange={setAi} sample={ctx.ds.sample && ctx.ds.name === "sales"} dataset={ctx.ds.name} onClose={() => setPanel(false)} />}
      {items.length === 0 && (
        <div className="ask-empty">
          <p className="lede">Ask about {ctx.ds.label} in plain English, and ask follow-ups. Every answer shows the SQL it ran. When the AI
            writes a summary, each number in it is checked against the result before you see it.</p>
          <div className="chips" aria-label="Example questions">
            {(ctx.ds.sample ? SUGGEST : ["Revenue by product", "Monthly revenue trend", "Top 10 customers by revenue", "Why did revenue change?"]).map((s) =>
              <button key={s} className="suggest" onClick={() => send(s)}>{s}</button>)}
          </div>
        </div>
      )}
      <div className="thread">
        {items.map((a, i) => (
          <article key={i} className="turn">
            <p className="you">{a.question}</p>
            {"pending" in a ? <p className="muted">{on ? "The AI is planning the query…" : "Running the query…"}</p> :
              <AnswerView a={a} onPick={(o) => send(`${a.question} (${o})`)} />}
          </article>
        ))}
        <div ref={end} />
      </div>
      <form className="ask-bar" onSubmit={(e) => { e.preventDefault(); send(q); }}>
        <input value={q} onChange={(e) => setQ(e.target.value)} maxLength={500} aria-label="Question"
          placeholder={items.length ? "Ask a follow-up, e.g. 'now only for the South'" : "Ask a question about this data"} />
        <button className="btn primary" aria-label="Ask" disabled={!q.trim()}><ArrowUp size={16} /></button>
      </form>
    </div>
  );
}

function AIPanel({ ai, onChange, sample, dataset, onClose }: { ai: AIStatus | null; onChange: (s: AIStatus) => void; sample: boolean; dataset: string; onClose: () => void }) {
  const [mode, setMode] = useState<"api" | "ollama">(ai?.provider === "ollama" ? "ollama" : "api");
  const [demo, setDemo] = useState(false);
  const [sharedAi, setSharedAi] = useState(false);
  useEffect(() => { api.health().then((h) => { setDemo(h.demo); setSharedAi(h.shared_ai); }).catch(() => setDemo(false)); }, []);
  const [presets, setPresets] = useState<Record<string, ApiPreset>>({});
  const [preset, setPreset] = useState(ai?.preset ?? "groq");
  const [key, setKey] = useState("");
  const [model, setModel] = useState(ai?.model ?? "openai/gpt-oss-120b");
  const [url, setUrl] = useState(ai?.provider === "ollama" ? ai.url ?? "http://localhost:11434" : "http://localhost:11434");
  const [customUrl, setCustomUrl] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [bench, setBench] = useState<Bench | null>(null);
  const [running, setRunning] = useState(false);
  useEffect(() => { api.aiPresets().then(setPresets).catch(() => setPresets({})); }, []);
  const p = presets[preset];
  const act = async (fn: () => Promise<AIStatus>) => {
    setErr(""); setBusy(true);
    try { const st = await fn(); onChange(st); setKey(""); if (st.error) setErr(st.error); window.dispatchEvent(new Event("ai-changed")); }
    catch (e) { setErr((e as Error).message); }
    setBusy(false);
  };
  const models = ai?.models ?? [];
  return (
    <section className="panel ai-panel" aria-label="AI settings">
      <div className="row-between"><h2 className="h3">AI settings</h2><button className="icon-btn" aria-label="Close" onClick={onClose}><X size={16} /></button></div>
      {ai?.provider === "shared" && (
        <p className="small ink2">This demo includes a limited amount of free AI ({ai.model}): {ai.remaining_hour} questions left for you this
          hour, {ai.remaining_day} left for everyone today. After that, answers come from the rules. To keep using AI, add your own key below.</p>
      )}
      {!demo && (
        <div className="seg" role="group" aria-label="Where the AI runs">
          <button aria-pressed={mode === "api"} onClick={() => setMode("api")}>Online API</button>
          <button aria-pressed={mode === "ollama"} onClick={() => setMode("ollama")}>On this computer (Ollama)</button>
        </div>
      )}
      {mode === "api" ? (
        <>
          <p className="small ink2">Uses an AI service over the internet with your own API key. To plan each answer, the service receives your
            question, the column names, sample values from each column, and up to 40 result rows. The database still does every calculation.</p>
          <div className="ai-form api">
            <label className="field"><span>Provider</span>
              <select value={preset} onChange={(e) => { setPreset(e.target.value); setModel(presets[e.target.value]?.model ?? ""); }}>
                {Object.entries(presets).map(([k, v]) => <option key={k} value={k}>{v.name}</option>)}
                <option value="custom">Other (OpenAI-compatible)</option>
              </select></label>
            {preset === "custom" && <label className="field"><span>API address</span>
              <input value={customUrl} onChange={(e) => setCustomUrl(e.target.value)} placeholder="https://…/v1" /></label>}
            <label className="field"><span>API key</span>
              <input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)}
                placeholder={ai?.provider === "api" && ai.key ? `Key ${ai.key}` : "Paste your key"} /></label>
            <label className="field"><span>Model</span>
              <input list="api-models" value={model} onChange={(e) => setModel(e.target.value)} placeholder="Model name" />
              <datalist id="api-models">{models.map((m) => <option key={m} value={m} />)}</datalist></label>
          </div>
          {p && <p className="small ink2">{p.note} <a href={p.keys} target="_blank" rel="noreferrer">Get a key from {p.name}</a>. The key is kept
            in memory only: it is not saved, and you enter it again after the app restarts.</p>}
          <div className="actions">
            <button className="btn primary small" disabled={busy || (!key && ai?.provider !== "api")}
              onClick={() => act(() => api.aiSetApi(preset, model, key, preset === "custom" ? customUrl : undefined))}>
              {busy ? "Connecting…" : ai?.provider === "api" ? "Update" : "Connect"}</button>
            {ai?.provider !== "off" && <button className="btn secondary small" onClick={() => act(() => api.aiSet("off"))}>Turn AI off</button>}
            {demo && sharedAi && ai?.provider !== "shared" && <button className="btn quiet small" onClick={() => act(() => api.aiSet("shared"))}>Use the free demo AI</button>}
            {ai?.provider === "api" && ai.reachable && <span className="small pos"><Check size={13} /> Connected to {ai.model}</span>}
          </div>
        </>
      ) : (
        <>
          <p className="small ink2">Runs a free model on your own computer through Ollama. Nothing leaves the computer.</p>
          <div className="ai-form">
            <label className="field"><span>Ollama address</span><input value={url} onChange={(e) => setUrl(e.target.value)} /></label>
            <label className="field"><span>Model</span><input list="ollama-models" value={model} onChange={(e) => setModel(e.target.value)} />
              <datalist id="ollama-models">{models.map((m) => <option key={m} value={m} />)}</datalist></label>
            <div className="actions">
              <button className="btn primary small" onClick={() => act(() => api.aiSet("ollama", model, url))}>{ai?.provider === "ollama" ? "Use this model" : "Turn AI on"}</button>
              {ai?.provider !== "off" && <button className="btn secondary small" onClick={() => act(() => api.aiSet("off"))}>Turn AI off</button>}
            </div>
          </div>
          {ai && ai.provider === "ollama" && !ai.reachable && (
            <p className="alert soft">Ollama is not answering at {ai.url}. Install it from ollama.com, run <code>ollama pull {model}</code>, and keep the app open.</p>
          )}
        </>
      )}
      {err && <p className="alert">{err}</p>}
      {sample && (
        <div className="bench">
          <div className="row-between">
            <p className="small ink2">Accuracy test: 32 questions about the sample data, each with a hand-written reference answer (about 32 AI requests).</p>
            <button className="btn secondary small" disabled={running} onClick={async () => {
              setRunning(true); setBench(null);
              try { setBench(await api.benchmark(dataset)); } catch (e) { setErr((e as Error).message); }
              setRunning(false);
            }}>{running ? "Running…" : "Run accuracy test"}</button>
          </div>
          {bench && (
            <>
              <p className="bench-score"><b>{bench.correct} of {bench.total}</b> correct with {bench.model === "rules" ? "rules only" : bench.model}</p>
              <ul className="bench-list">{bench.results.map((r) => (
                <li key={r.question} className={r.ok ? "ok" : "no"}>{r.ok ? <Check size={14} /> : <X size={14} />} {r.question}
                  <span className="muted small">{r.engine === "rules" ? "rules" : "AI"}, {r.seconds}s</span></li>))}
              </ul>
            </>
          )}
        </div>
      )}
    </section>
  );
}

function AnswerView({ a, onPick }: { a: Answer; onPick: (o: string) => void }) {
  const [sql, setSql] = useState(false);
  const [trace, setTrace] = useState(false);
  const [table, setTable] = useState(a.chart === "table");
  const fmt = (v: number) => (a.y && /revenue|contribution|cost|price|aov|amount|spend|profit/.test(a.y) ? money(v) : a.y && /pct|share|margin/.test(a.y) ? `${num(v)}%` : num(v));
  const first = a.rows[0];
  if (a.clarify) {
    return (
      <div className="answer">
        <p>{a.clarify}</p>
        <div className="chips">{a.options.map((o) => <button key={o} className="suggest" onClick={() => onPick(o)}>{o}</button>)}</div>
      </div>
    );
  }
  return (
    <div className="answer">
      {a.summary && (
        <p className="summary">{a.summary}
          <span className={`check ${a.summary_checked ? "ok" : ""}`}>
            {a.summary_checked ? <><Check size={13} /> Numbers checked against the result</> : <><TriangleAlert size={13} /> Plain summary</>}
          </span>
        </p>
      )}
      {a.message && <p className={a.rows.length ? "muted small" : ""}>{a.message}</p>}
      {a.rows.length > 0 && (a.chart === "number" && first && (a.y ?? a.columns[0]) ? (
        <p className="big-number">{fmt(Number(first[a.y ?? a.columns[0]]))}<span className="muted small"> {label(a.y ?? a.columns[0])}</span></p>
      ) : table || !a.x || !a.y ? (
        <div className="scroll"><table className="table compact">
          <thead><tr>{a.columns.map((c) => <th key={c}>{label(c)}</th>)}</tr></thead>
          <tbody>{a.rows.map((r, i) => <tr key={i}>{a.columns.map((c) => <td key={c}>{fmtCell(c, r[c])}</td>)}</tr>)}</tbody>
        </table></div>
      ) : a.chart === "line" && !a.series ? (
        <LineChart name={label(a.y)} format={fmt} points={a.rows.map((r) => ({ x: String(r[a.x!]), y: Number(r[a.y!]) }))} />
      ) : (
        <BarChart rows={a.rows} x={a.x} y={a.y} series={a.series} format={fmt} />
      ))}
      {a.drivers.length > 0 && (
        <ol className="mini-drivers">{a.drivers.map((d, i) => (
          <li key={i}><b className={Number(d.amount) < 0 ? "neg" : "pos"}>{money(d.amount, true)}</b> {d.effect_name}: {Object.values(d.segment).join(", ")}</li>))}
          <li className="more"><a href="#/investigate">Open the full investigation</a></li>
        </ol>
      )}
      <div className="answer-tools">
        {a.sql && <button className="btn quiet small" onClick={() => setSql(!sql)} aria-expanded={sql}><Code2 size={14} /> {sql ? "Hide SQL" : "Show SQL"}</button>}
        {a.chart !== "number" && a.rows.length > 0 && a.x && <button className="btn quiet small" onClick={() => setTable(!table)}><Table2 size={14} /> {table ? "Chart" : "Table"}</button>}
        {a.trace.length > 0 && <button className="btn quiet small" onClick={() => setTrace(!trace)} aria-expanded={trace}><ListTree size={14} /> How this answer was made</button>}
        <span className="muted small">{a.engine === "rules" ? "Answered by rules" : a.engine ? `Answered by ${a.engine}` : ""}</span>
      </div>
      {sql && <pre className="sql">{a.sql}</pre>}
      {trace && (
        <ol className="trace">{a.trace.map((s, i) => (
          <li key={i}><b>{label(s.step)}</b> {s.detail}{s.sql && <pre className="sql">{s.sql}</pre>}</li>))}</ol>
      )}
    </div>
  );
}
