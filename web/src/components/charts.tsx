import { useEffect, useRef, useState, type ReactNode } from "react";

/* Colours validated with the dataviz palette checker:
   increase/decrease = #1570ef / #ec4647 (all checks pass), before/after = #84b9f3 -> #1570ef (ordinal pass). */
const UP = "#1570ef", DOWN = "#ec4647", TOTAL = "#667085", BEFORE = "#84b9f3", AFTER = "#1570ef";

function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [w, setW] = useState(640);
  useEffect(() => {
    if (!ref.current) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(280, e.contentRect.width)));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

function niceTicks(max: number, min = 0, n = 4): number[] {
  const span = max - min || 1;
  const step0 = span / n;
  const mag = 10 ** Math.floor(Math.log10(step0));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= step0) ?? mag * 10;
  const out = [];
  let v = Math.floor(min / step) * step;
  out.push(+v.toFixed(10));
  while (v < max - step * 0.001) { v += step; out.push(+v.toFixed(10)); }
  return out;
}

function Tip({ x, y, w, children }: { x: number; y: number; w: number; children: ReactNode }) {
  const left = Math.min(Math.max(x + 12, 4), w - 190);
  return <div className="tip" style={{ left, top: Math.max(0, y - 10) }} role="status">{children}</div>;
}

export function LineChart({ points, splitAt, format, name }: {
  points: { x: string; y: number }[]; splitAt?: string; format: (v: number) => string; name: string;
}) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const H = 260, L = 64, R = 16, T = 16, B = 30;
  if (!points.length) return <p className="muted">No data in this range.</p>;
  const ys = points.map((p) => p.y);
  const ticks = niceTicks(Math.max(...ys, 0), Math.min(0, ...ys));
  const y0 = ticks[0], y1 = ticks[ticks.length - 1];
  const sx = (i: number) => L + (points.length === 1 ? 0 : (i / (points.length - 1)) * (W - L - R));
  const sy = (v: number) => T + (1 - (v - y0) / (y1 - y0 || 1)) * (H - T - B);
  const d = points.map((p, i) => `${i ? "L" : "M"}${sx(i)},${sy(p.y)}`).join("");
  const split = splitAt ? points.findIndex((p) => p.x >= splitAt) : -1;
  const every = Math.ceil(points.length / Math.max(2, Math.floor((W - L) / 70)));
  return (
    <div ref={ref} className="chart" onMouseLeave={() => setHover(null)}>
      <svg width={W} height={H} role="img" aria-label={`${name} by month`}
        onMouseMove={(e) => {
          const r = (e.currentTarget as SVGElement).getBoundingClientRect();
          const i = Math.round(((e.clientX - r.left - L) / (W - L - R)) * (points.length - 1));
          setHover(Math.max(0, Math.min(points.length - 1, i)));
        }}>
        {split > 0 && <rect x={sx(split) - (sx(1) - sx(0)) / 2} y={T} width={W - R - sx(split) + (sx(1) - sx(0)) / 2} height={H - T - B} fill="#f2f6fd" />}
        {ticks.map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={sy(t)} y2={sy(t)} stroke={t === 0 ? "#98a2b3" : "#eaecf0"} />
            <text x={L - 8} y={sy(t) + 4} textAnchor="end" className="axis">{format(t)}</text>
          </g>
        ))}
        {points.map((p, i) => i % every === 0 && (
          <text key={p.x} x={sx(i)} y={H - 10} textAnchor="middle" className="axis">
            {new Date(p.x).toLocaleDateString("en-IN", { month: "short", year: "2-digit" })}</text>))}
        <path d={d} fill="none" stroke={UP} strokeWidth={2} strokeLinejoin="round" />
        {hover !== null && <>
          <line x1={sx(hover)} x2={sx(hover)} y1={T} y2={H - B} stroke="#98a2b3" strokeDasharray="3 3" />
          <circle cx={sx(hover)} cy={sy(points[hover].y)} r={5} fill={UP} stroke="#fff" strokeWidth={2} />
        </>}
      </svg>
      {hover !== null && <Tip x={sx(hover)} y={sy(points[hover].y)} w={W}>
        <b>{new Date(points[hover].x).toLocaleDateString("en-IN", { month: "long", year: "numeric" })}</b>
        <span>{name}: {format(points[hover].y)}</span></Tip>}
    </div>
  );
}

export function BarChart({ rows, x, y, series, format }: {
  rows: Record<string, string | number>[]; x: string; y: string; series?: string | null; format: (v: number) => string;
}) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<string | null>(null);
  const cats = [...new Set(rows.map((r) => String(r[x])))].slice(0, 20);
  const sers = series ? [...new Set(rows.map((r) => String(r[series])))].sort() : [""];
  const val = (c: string, s: string) => Number(rows.find((r) => String(r[x]) === c && (!series || String(r[series]) === s))?.[y] ?? 0);
  const all = cats.flatMap((c) => sers.map((s) => val(c, s)));
  const ticks = niceTicks(Math.max(...all, 0), Math.min(0, ...all));
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  const L = Math.min(180, Math.max(70, Math.max(...cats.map((c) => c.length)) * 7.2 + 12)), R = 70;
  const band = sers.length > 1 ? 34 : 26, gap = 2, bh = (band - 10 - gap * (sers.length - 1)) / sers.length;
  const H = cats.length * band + 28;
  const sx = (v: number) => L + ((v - lo) / (hi - lo || 1)) * (W - L - R);
  const colours = sers.length === 2 ? [BEFORE, AFTER] : [UP];
  return (
    <div ref={ref} className="chart" onMouseLeave={() => setHover(null)}>
      {sers.length > 1 && <p className="legend">{sers.map((s, i) => <span key={s}><i style={{ background: colours[i] ?? UP }} />{s}</span>)}</p>}
      <svg width={W} height={H} role="img" aria-label={`${y} by ${x}`}>
        {ticks.map((t) => <g key={t}><line x1={sx(t)} x2={sx(t)} y1={0} y2={H - 22} stroke={t === 0 ? "#98a2b3" : "#eaecf0"} />
          <text x={sx(t)} y={H - 6} textAnchor="middle" className="axis">{format(t)}</text></g>)}
        {cats.map((c, ci) => (
          <g key={c} onMouseEnter={() => setHover(c)}>
            <rect x={0} y={ci * band} width={W} height={band} fill={hover === c ? "#f6f7f9" : "transparent"} />
            <text x={L - 8} y={ci * band + band / 2 + 4} textAnchor="end" className="cat">{c.length > 24 ? c.slice(0, 23) + "…" : c}</text>
            {sers.map((s, si) => {
              const v = val(c, s), x0 = sx(Math.min(0, v)), x1 = sx(Math.max(0, v));
              return <rect key={s} x={x0} y={ci * band + 5 + si * (bh + gap)} width={Math.max(1, x1 - x0)} height={bh} rx={3}
                fill={sers.length === 1 ? (v < 0 ? DOWN : UP) : colours[si] ?? UP} />;
            })}
            {sers.length === 1 && <text x={sx(Math.max(0, val(c, "")) ) + 6} y={ci * band + band / 2 + 4} className="val">{format(val(c, ""))}</text>}
          </g>
        ))}
      </svg>
      {hover && sers.length > 1 && <div className="tip static"><b>{hover}</b>{sers.map((s) => <span key={s}>{s}: {format(val(hover, s))}</span>)}</div>}
    </div>
  );
}

export type Step = { label: string; value: number; total?: boolean };

/** Profit bridge: starting total, each effect as a floating bar, closing total. Every bar carries its value. */
export function Waterfall({ steps, format, onPick }: { steps: Step[]; format: (v: number, sign?: boolean) => string; onPick?: (i: number) => void }) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const H = 300, L = 64, R = 8, T = 26, B = 46;
  let run = 0;
  const bars = steps.map((s) => {
    if (s.total) { run = s.value; return { ...s, a: 0, b: s.value }; }
    const a = run; run += s.value; return { ...s, a, b: run };
  });
  const ext = bars.flatMap((b) => [b.a, b.b]);
  const ticks = niceTicks(Math.max(...ext, 0), Math.min(0, ...ext));
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  const sy = (v: number) => T + (1 - (v - lo) / (hi - lo || 1)) * (H - T - B);
  const bw = (W - L - R) / bars.length;
  return (
    <div ref={ref} className="chart" onMouseLeave={() => setHover(null)}>
      <svg width={W} height={H} role="img" aria-label="Operating profit bridge">
        {ticks.map((t) => <g key={t}><line x1={L} x2={W - R} y1={sy(t)} y2={sy(t)} stroke={t === 0 ? "#98a2b3" : "#eaecf0"} />
          <text x={L - 8} y={sy(t) + 4} textAnchor="end" className="axis">{format(t)}</text></g>)}
        {bars.map((b, i) => {
          const x = L + i * bw + bw * 0.18, w = bw * 0.64;
          const top = sy(Math.max(b.a, b.b)), h = Math.max(1.5, Math.abs(sy(b.a) - sy(b.b)));
          const fill = b.total ? TOTAL : b.value >= 0 ? UP : DOWN;
          return (
            <g key={b.label} className={onPick && !b.total ? "pick" : undefined} onMouseEnter={() => setHover(i)}
              onClick={() => onPick && !b.total && onPick(i)}>
              <rect x={L + i * bw} y={T} width={bw} height={H - T - B} fill={hover === i ? "#f6f7f9" : "transparent"} />
              <rect x={x} y={top} width={w} height={h} rx={3} fill={fill} />
              {i < bars.length - 1 && <line x1={x + w} x2={x + bw} y1={sy(b.b)} y2={sy(b.b)} stroke="#98a2b3" strokeDasharray="2 2" />}
              <text x={x + w / 2} y={top - 7} textAnchor="middle" className="val">{format(b.total ? b.value : b.value, !b.total)}</text>
              {b.label.split(" ").reduce<string[]>((acc, word) => {
                const last = acc[acc.length - 1];
                if (last && (last + " " + word).length <= Math.max(8, bw / 6.5)) acc[acc.length - 1] = last + " " + word; else acc.push(word);
                return acc;
              }, []).slice(0, 2).map((ln, k) => <text key={k} x={x + w / 2} y={H - B + 16 + k * 13} textAnchor="middle" className="axis">{ln}</text>)}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
