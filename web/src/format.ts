const SYMBOL: Record<string, string> = { INR: "₹", GBP: "£", USD: "$", EUR: "€" };
let CURRENCY = "INR";
/** The dataset's currency: rupees show crore and lakh, others K, M and bn. */
export function setCurrency(c: string) { CURRENCY = c || "INR"; }
export const symbol = () => SYMBOL[CURRENCY] ?? CURRENCY + " ";

export function money(v: number | string | null | undefined, sign = false): string {
  if (v === null || v === undefined || v === "") return "–";
  const n = typeof v === "string" ? Number(v) : v;
  const a = Math.abs(n);
  const s = n < 0 ? "−" : sign && n > 0 ? "+" : "";
  const sym = symbol();
  const f2 = (x: number) => x.toLocaleString(CURRENCY === "INR" ? "en-IN" : "en-GB", { maximumFractionDigits: 2, minimumFractionDigits: 2 });
  if (CURRENCY === "INR") {
    if (a >= 1e7) return `${s}${sym}${f2(a / 1e7)} cr`;
    if (a >= 1e5) return `${s}${sym}${f2(a / 1e5)} L`;
    return `${s}${sym}${a.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
  }
  if (a >= 1e9) return `${s}${sym}${f2(a / 1e9)}bn`;
  if (a >= 1e6) return `${s}${sym}${f2(a / 1e6)}M`;
  if (a >= 1e4) return `${s}${sym}${f2(a / 1e3)}K`;
  return `${s}${sym}${f2(a)}`;
}
export const num = (v: number | string) => Number(v).toLocaleString(CURRENCY === "INR" ? "en-IN" : "en-GB", { maximumFractionDigits: 2 });
export const smallestUnit = () => ({ INR: "paisa", GBP: "penny", USD: "cent", EUR: "cent" } as Record<string, string>)[CURRENCY] ?? "cent";
export const pct = (v: number | null, digits = 1) => (v === null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(digits)}%`);
export const label = (s: string) => s.replace(/_id$/, "").replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
export function fmtDate(d: string) {
  const x = new Date(d.slice(0, 10) + "T00:00:00");
  return x.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}
export function fmtCell(k: string, v: unknown): string {
  if (v === null || v === undefined) return "–";
  if (typeof v === "number" || (typeof v === "string" && /^-?\d+(\.\d+)?$/.test(v))) {
    const n = Number(v);
    if (/revenue|contribution|cost|price|aov|amount|value|sales/i.test(k)) return Math.abs(n) >= 1e5 ? money(n) : `${symbol()}${num(n)}`;
    if (/pct|margin/i.test(k)) return `${num(n)}%`;
    return num(n);
  }
  if (typeof v === "string" && /^\d{4}-\d{2}-\d{2}T/.test(v)) return v.slice(0, 7);
  return String(v);
}
