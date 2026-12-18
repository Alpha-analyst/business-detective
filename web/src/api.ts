export type Dataset = { name: string; label: string; dimensions: string[]; fixed_costs: string | null; sample: boolean;
  first_date: string; last_date: string; rows: number; currency: string };
export type Preset = { label: string; p0: [string, string]; p1: [string, string] };
export type ApiPreset = { name: string; url: string; note: string; keys: string; model?: string };
export type Periods = { p0: [string, string]; p1: [string, string] };
export type Kpi = { key: string; label: string; before: string; after: string; change_pct: number | null; change_pts: number | null };
export type Overview = { kpis: Kpi[]; trend: { month: string; revenue: number; contribution: number; profit?: number }[];
  breakdown: Record<string, { value: string; before: number; after: number; share: number; change_pct: number | null }[]>; has_cost: boolean };
export type Evidence = { column: string; value: string; share0: number; share1: number; note: string };
export type Driver = { effect: string; effect_name: string; segment: Record<string, string>; amount: string; share_of_effect: number;
  explain: string; metric0: string | null; metric1: string | null; started: string | null; evidence: Evidence[]; label: string;
  filter0: Record<string, string>; filter1: Record<string, string> };
export type Investigation = { grain: string[]; totals: Record<string, string>;
  effects: { key: string; name: string; amount: string; segments: number }[]; drivers: Driver[]; notes: string[]; has_cost: boolean;
  period0: [string, string]; period1: [string, string] };
export type Records = { columns: string[]; rows: Record<string, string | number>[]; count: number; revenue: string | null; contribution: string | null };
export type Answer = { question: string; sql: string; columns: string[]; rows: Record<string, string | number>[];
  chart: "number" | "bar" | "line" | "table"; x: string | null; y: string | null; series: string | null; message: string; engine: string;
  summary: string; summary_checked: boolean; trace: { step: string; detail: string; sql?: string }[]; clarify: string; options: string[];
  drivers: Driver[] };
export type AIStatus = { provider: string; model: string | null; url: string | null; reachable: boolean; models: string[];
  preset?: string; key?: string; error?: string; remaining_hour?: number; remaining_day?: number };
export type Bench = { model: string; total: number; correct: number; accuracy: number;
  results: { question: string; ok: boolean; engine: string; sql: string; seconds: number }[] };
export type Turn = { question: string; sql: string; summary: string };
export type LoadReport = { name: string; ok: boolean; mapping: Record<string, string>; dimensions: string[]; rows_read: number;
  rows_loaded: number; period: [string, string] | null; issues: { level: string; message: string; rows: number[] }[] };
export type ChangeIn = { segment: Record<string, string>; price_pct: number; volume_pct: number; cost_pct: number; fixed_abs: number };
export type ScenarioOut = { before: Record<string, string>; after: Record<string, string>; steps: { label: string; profit_change: string; profit_after: string }[] };


/** Public demo: each browser has its own id, sent with every request so visitors never see each other's work. */
export function sid(): string {
  const make = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
  try {
    let v = window.localStorage.getItem("sid");
    if (!v || !/^[a-f0-9]{32}$/.test(v)) { v = make(); window.localStorage.setItem("sid", v); }
    return v;
  } catch {
    const w = window as unknown as { __sid?: string };
    return (w.__sid ??= make());
  }
}
export const withSid = (url: string) => `${url}${url.includes("?") ? "&" : "?"}sid=${sid()}`;

async function call<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, { ...init, headers: { ...(init?.headers ?? {}), "X-Session-Id": sid() } });
  if (!r.ok) {
    let msg = `The server returned ${r.status}.`;
    try { const d = (await r.json()).detail; msg = typeof d === "string" ? d : msg; } catch { /* not JSON */ }
    throw new Error(msg);
  }
  return r.json() as Promise<T>;
}
const q = (p?: Periods) => (p ? `?from0=${p.p0[0]}&to0=${p.p0[1]}&from1=${p.p1[0]}&to1=${p.p1[1]}` : "");
const json = (body: unknown): RequestInit => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  health: () => call<{ ai: string; demo: boolean; demo_hours: number; max_mb: number; shared_ai: boolean }>("/api/health"),
  datasets: () => call<Dataset[]>("/api/datasets"),
  sample: () => call<Dataset>("/api/datasets/sample", { method: "POST" }),
  upload: (name: string, sales: File, fixed?: File, currency = "INR") => {
    const fd = new FormData();
    fd.append("name", name); fd.append("sales", sales); fd.append("currency", currency);
    if (fixed) fd.append("fixed_costs", fixed);
    return call<LoadReport>("/api/datasets", { method: "POST", body: fd });
  },
  remove: (n: string) => call(`/api/datasets/${n}`, { method: "DELETE" }),
  periods: (n: string) => call<Preset[]>(`/api/datasets/${n}/periods`),
  members: (n: string, dim: string) => call<string[]>(`/api/datasets/${n}/members?dim=${encodeURIComponent(dim)}`),
  overview: (n: string, p?: Periods) => call<Overview>(`/api/datasets/${n}/overview${q(p)}`),
  investigate: (n: string, p?: Periods) => call<Investigation>(`/api/datasets/${n}/investigate${q(p)}`),
  reportUrl: (n: string, p?: Periods) => withSid(`/api/datasets/${n}/report.html${q(p)}`),
  records: (n: string, filter: Record<string, string>, offset = 0) =>
    call<Records>(`/api/datasets/${n}/records?limit=50&offset=${offset}&filter=${encodeURIComponent(JSON.stringify(filter))}`),
  ask: (n: string, question: string, history: Turn[] = []) => call<Answer>(`/api/datasets/${n}/ask`, json({ question, history })),
  aiStatus: () => call<AIStatus>("/api/ai"),
  aiSet: (provider: string, model?: string, url?: string) => call<AIStatus>("/api/ai", json({ provider, model, url })),
  aiSetApi: (preset: string, model: string, key: string, url?: string) => call<AIStatus>("/api/ai", json({ provider: "api", preset, model, key, url })),
  aiPresets: () => call<Record<string, ApiPreset>>("/api/ai/presets"),
  benchmark: (n: string) => call<Bench>(`/api/datasets/${n}/benchmark`, { method: "POST" }),
  scenario: (n: string, period: [string, string], changes: ChangeIn[]) => call<ScenarioOut>(`/api/datasets/${n}/scenario`, json({ period, changes })),
};
