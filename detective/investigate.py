"""Explain why operating profit changed between two periods.

1. Build the exact profit bridge (bridge.py) at product x region x channel level.
2. For each effect, find the smallest segment that carries most of it (e.g. "Air Cooler, West").
3. For each such driver, look for evidence: which other columns (supplier, promo code, customer...)
   shifted inside that segment, and in which month the change started.

The arithmetic says where profit moved. The evidence only suggests why, and is labelled as a hypothesis.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from itertools import combinations

from .bridge import EFFECTS, Bridge, Line, bridge
from .data import Workspace
from .money import SYMBOL, money

ZERO = Decimal(0)
GRAIN_PREFERENCE = ["product", "region", "channel", "category", "customer_segment", "state", "zone", "city", "segment"]


@dataclass
class Evidence:
    column: str
    value: str
    share0: float
    share1: float
    note: str


@dataclass
class Driver:
    effect: str
    segment: dict[str, str]
    amount: Decimal
    share_of_effect: float
    explain: str
    metric0: Decimal | None = None
    metric1: Decimal | None = None
    evidence: list[Evidence] = field(default_factory=list)
    started: str | None = None
    period0: tuple[str, str] = ("", "")
    period1: tuple[str, str] = ("", "")
    label: str = ""

    def record_filter(self, which: int = 1) -> dict:
        lo, hi = self.period1 if which == 1 else self.period0
        return {**self.segment, "_from": lo, "_to": hi}

    def to_dict(self) -> dict:
        return {"effect": self.effect, "effect_name": EFFECTS[self.effect], "segment": self.segment,
                "amount": str(self.amount), "share_of_effect": round(self.share_of_effect, 3), "explain": self.explain,
                "metric0": None if self.metric0 is None else str(self.metric0),
                "metric1": None if self.metric1 is None else str(self.metric1), "started": self.started,
                "label": self.label,
                "evidence": [e.__dict__ for e in self.evidence], "filter1": self.record_filter(1),
                "filter0": self.record_filter(0)}


@dataclass
class Investigation:
    table: str
    period0: tuple[str, str]
    period1: tuple[str, str]
    grain: tuple[str, ...]
    bridge: Bridge
    drivers: list[Driver]
    notes: list[str]
    has_cost: bool = True

    revenue0 = property(lambda s: s.bridge.revenue0)
    revenue1 = property(lambda s: s.bridge.revenue1)
    profit0 = property(lambda s: s.bridge.profit0)
    profit1 = property(lambda s: s.bridge.profit1)

    def to_dict(self) -> dict:
        b = self.bridge
        return {
            "table": self.table, "period0": self.period0, "period1": self.period1, "grain": self.grain,
            "totals": {k: str(v) for k, v in {"revenue0": b.revenue0, "revenue1": b.revenue1,
                                               "contribution0": b.contribution0, "contribution1": b.contribution1,
                                               "fixed0": b.fixed0, "fixed1": b.fixed1, "profit0": b.profit0,
                                               "profit1": b.profit1}.items()},
            "effects": [{"key": e.key, "name": e.name, "amount": str(e.amount), "segments": len(e.items)} for e in b.effects],
            "drivers": [d.to_dict() for d in self.drivers],
            "notes": self.notes,
            "has_cost": self.has_cost,
        }


def _grain(ws: Workspace, table: str) -> tuple[str, ...]:
    dims = ws.dims(table)
    ordered = [d for d in GRAIN_PREFERENCE if d in dims]
    # add other low-cardinality columns until there are three
    for d in dims:
        if len(ordered) >= 3:
            break
        if d not in ordered and d != "customer_id":
            n = ws.db.execute(f'select count(distinct "{d}") from {table}').fetchone()[0]
            if 1 < n <= 60:
                ordered.append(d)
    if "category" in ordered and "product" in ordered:
        ordered.remove("category")          # product already implies category
    return tuple(ordered[:3])


def _lines(ws: Workspace, table: str, grain, lo, hi) -> list[Line]:
    cols = ", ".join(f'"{g}"' for g in grain)
    rows = ws.db.execute(f"select {cols}, sum(quantity), sum(quantity * unit_price), sum(quantity * unit_cost) "
                         f"from {table} where order_date between ? and ? group by all", [lo, hi]).fetchall()
    n = len(grain)
    return [Line(tuple(r[:n]), r[n], r[n + 1], r[n + 2]) for r in rows]


def _fixed(ws: Workspace, table: str, lo, hi) -> dict:
    ft = ws.fixed_table(table)
    if not ft:
        return {}
    return {(h,): a for h, a in ws.db.execute(f"select cost_head, sum(amount) from {ft} where month between ? and ? "
                                               "group by 1", [lo, hi]).fetchall()}


def _concentrate(items: dict[tuple, Decimal], grain: tuple[str, ...], min_amount: Decimal, max_drivers=3):
    """Greedy: the largest one-column segment, narrowed while a sub-segment keeps 80% of it."""
    remaining = dict(items)
    total = sum((abs(v) for v in items.values()), ZERO)
    out = []
    while len(out) < max_drivers and remaining:
        best = None
        for k in range(1, min(2, len(grain)) + 1):
            for cols in combinations(range(len(grain)), k):
                agg: dict[tuple, Decimal] = defaultdict(Decimal)
                for seg, v in remaining.items():
                    agg[tuple(seg[c] for c in cols)] += v
                for vals, v in agg.items():
                    if k == 1 and (best is None or abs(v) > abs(best[2])):
                        best = (cols, vals, v)
        if best is None or abs(best[2]) < min_amount:
            break
        cols, vals, v = best
        while len(cols) < len(grain):
            child = None
            for c in range(len(grain)):
                if c in cols:
                    continue
                ncols = tuple(sorted(cols + (c,)))
                agg = defaultdict(Decimal)
                for seg, x in remaining.items():
                    if all(seg[i] == vv for i, vv in zip(cols, vals, strict=True)):
                        agg[tuple(seg[i] for i in ncols)] += x
                for nv, x in agg.items():
                    if (x > 0) == (v > 0) and abs(x) >= abs(v) * Decimal("0.8") and (child is None or abs(x) > abs(child[2])):
                        child = (ncols, nv, x)
            if not child:
                break
            cols, vals, v = child
        seg = {grain[c]: vals[i] for i, c in enumerate(cols)}
        out.append((seg, v, float(abs(v) / total) if total else 0.0))
        for s in list(remaining):
            if all(s[c] == vals[i] for i, c in enumerate(cols)):
                del remaining[s]
    return out


_CURRENCY = {"code": "INR"}


def _money(v: Decimal) -> str:
    return money(v, _CURRENCY["code"], sign=True)


def _where(seg: dict) -> str:
    return ", ".join(seg.values())


def _named(ws: Workspace, table: str, seg: dict) -> dict:
    """Show a product code with its description when the data has one ('85123A' -> '85123A WHITE HANGING HEART...')."""
    if "product" in seg and "description" in ws.columns(table):
        r = ws.db.execute(f"select description, count(*) n from {table} where product = ? and description is not null "
                          "and description <> '' group by 1 order by n desc limit 1", [seg["product"]]).fetchone()
        if r and r[0] and r[0].lower() != str(seg["product"]).lower():
            return {**seg, "product": f"{seg['product']} {r[0].strip().title()}"}
    return seg


class Investigator:
    def __init__(self, ws: Workspace, table: str, p0, p1):
        self.ws, self.t, self.p0, self.p1 = ws, table, tuple(p0), tuple(p1)
        self.cols = [c for c in ws.dims(table)]

    def _avg(self, seg: dict, expr: str, p) -> Decimal | None:
        where = " and ".join(f'"{k}" = ?' for k in seg)
        sql = f"select {expr} from {self.t} where order_date between ? and ?" + (f" and {where}" if where else "")
        return self.ws.db.execute(sql, [p[0], p[1], *seg.values()]).fetchone()[0]

    def evidence(self, seg: dict) -> list[Evidence]:
        """Other columns whose mix changed inside this segment, weighted by units."""
        out = []
        where = " and ".join(f'"{k}" = ?' for k in seg)
        for col in self.cols:
            if col in seg:
                continue
            q = (f'select coalesce(nullif("{col}", \'\'), \'(blank)\') v, '
                 f"sum(case when order_date between ? and ? then quantity else 0 end) q0, "
                 f"sum(case when order_date between ? and ? then quantity else 0 end) q1 from {self.t}"
                 + (f" where {where}" if where else "") + " group by 1")
            rows = self.ws.db.execute(q, [*self.p0, *self.p1, *seg.values()]).fetchall()
            t0 = sum((r[1] for r in rows), ZERO)
            t1 = sum((r[2] for r in rows), ZERO)
            if not t0 or not t1 or len(rows) > 5000:
                continue
            for v, q0, q1 in rows:
                if v == "(blank)":
                    continue
                s0, s1 = float(q0 / t0), float(q1 / t1)
                if abs(s1 - s0) >= 0.2:
                    note = (f"{col.replace('_', ' ')} '{v}' went from {s0:.0%} to {s1:.0%} of units in this segment")
                    out.append(Evidence(col, v, round(s0, 3), round(s1, 3), note))
        return sorted(out, key=lambda e: -abs(e.share1 - e.share0))[:4]

    def started(self, seg: dict, expr: str) -> str | None:
        """First month in the later period where the per-unit value moved more than 3% from the earlier average."""
        base = self._avg(seg, expr, self.p0)
        if not base:
            return None
        where = " and ".join(f'"{k}" = ?' for k in seg)
        rows = self.ws.db.execute(
            f"select date_trunc('month', order_date) m, {expr} from {self.t} where order_date between ? and ?"
            + (f" and {where}" if where else "") + " group by 1 order by 1", [*self.p1, *seg.values()]).fetchall()
        for m, v in rows:
            if v is not None and abs(v - base) / abs(base) > Decimal("0.03"):
                return m.strftime("%b %Y")
        return None


def investigate(ws: Workspace, table: str, p0: tuple[str, str], p1: tuple[str, str]) -> Investigation:
    _CURRENCY["code"] = ws.currency(table)
    sym = SYMBOL.get(_CURRENCY["code"], "")
    grain = _grain(ws, table)
    b = bridge(_lines(ws, table, grain, *p0), _lines(ws, table, grain, *p1),
               _fixed(ws, table, *p0) or Decimal(0), _fixed(ws, table, *p1) or Decimal(0), grain)
    inv = Investigator(ws, table, p0, p1)
    scale = sum((abs(e.amount) for e in b.effects), ZERO)
    notes = []
    no_cost = not ws.db.execute(f"select sum(abs(unit_cost)) from {table}").fetchone()[0]
    if no_cost:
        notes.append("No cost column was loaded, so this bridge explains revenue: price, volume, mix, new and "
                     "discontinued lines. Add unit cost to see profit.")
    elif not ws.fixed_table(table):
        notes.append("No fixed costs were loaded, so profit here means contribution (revenue minus variable cost).")
    drivers: list[Driver] = []
    for e in b.effects:
        items = {i.segment: i.amount for i in e.items}
        gross = sum((abs(v) for v in items.values()), ZERO)
        if abs(e.amount) < scale * Decimal("0.01"):
            continue                      # too small to matter next to the other effects
        min_amount = max(gross * Decimal("0.03"), scale * Decimal("0.002"))
        g = ("cost_head",) if e.key == "fixed" else grain
        if e.key == "fixed" and not ws.fixed_table(table):
            continue
        found = _concentrate(items, g, min_amount)
        spread = sum(abs(a) for _, a, _ in found) < gross * Decimal("0.5") if found else False
        for seg, amt, share in found:
            d = Driver(e.key, seg, amt, share, "", period0=p0, period1=p1)
            where = _where(_named(ws, table, seg))
            d.label = where
            full = len(seg) == len(g)                 # one exact line (product x region x ...) rather than a group
            match = [i for i in e.items if all(i.segment[g.index(k)] == v for k, v in seg.items())]
            noun = "revenue" if no_cost else "operating profit"
            if e.key in ("price", "unit_cost"):
                base = sum((i.detail.get("qty1", ZERO) * i.detail.get("price0" if e.key == "price" else "cost0", ZERO)
                            for i in match), ZERO)
                what = "selling prices" if e.key == "price" else "unit costs"
                move = ""
                if base:
                    lfl = (amt if e.key == "price" else -amt) / base * 100
                    move = f" Like-for-like {what} (same items in both periods) moved {f'{lfl:+.1f}'.replace('-', '−')}%"
                    if full:
                        expr = ("sum(quantity * unit_price) / nullif(sum(quantity), 0)" if e.key == "price"
                                else "sum(quantity * unit_cost) / nullif(sum(quantity), 0)")
                        d.metric0, d.metric1 = inv._avg(seg, expr, p0), inv._avg(seg, expr, p1)
                        d.started = inv.started(seg, expr)
                        move += f", from {sym}{d.metric0:,.2f} to {sym}{d.metric1:,.2f}" if d.metric0 and d.metric1 else ""
                        move += f", starting {d.started}" if d.started else ""
                    move += "."
                d.explain = f"{EFFECTS[e.key]} in {where} moved {noun} by {_money(amt)}.{move}"
            elif e.key in ("volume", "mix"):
                vol = {i.segment: i for i in next(x for x in b.effects if x.key == "volume").items}
                q0 = sum((vol[i.segment].detail.get("qty0", ZERO) for i in match if i.segment in vol), ZERO)
                q1 = sum((vol[i.segment].detail.get("qty1", ZERO) for i in match if i.segment in vol), ZERO)
                d.metric0, d.metric1 = q0, q1
                pct = f" ({(q1 - q0) / q0 * 100:+.1f}%)".replace("-", "−") if q0 else ""
                d.explain = (f"Units sold in {where} (items sold in both periods) went from {q0:,.0f} to {q1:,.0f}{pct}, "
                             f"worth {_money(amt)} of {noun}{' through the product mix' if e.key == 'mix' else ''}.")
            elif e.key == "new":
                d.explain = (f"{where} sold nothing in the earlier period and added {_money(amt)[1:]} of "
                             f"{'revenue' if no_cost else 'contribution'}." if full else
                             f"New lines in {where} ({' and '.join(g)} combinations with no sales in the earlier period) "
                             f"added {_money(amt)[1:]} of {'revenue' if no_cost else 'contribution'}.")
            elif e.key == "exited":
                d.explain = (f"{where} sold in the earlier period but not in the later one, which cost {_money(amt)[1:]} of "
                             f"{'revenue' if no_cost else 'contribution'}." if full else
                             f"Lines in {where} that sold in the earlier period but not the later one "
                             f"({' and '.join(g)} combinations) cost {_money(amt)[1:]} of {'revenue' if no_cost else 'contribution'}.")
            else:
                d.explain = f"Fixed costs under {where} changed operating profit by {_money(amt)}."
            if spread:
                d.explain += (f" This effect is spread across many {'/'.join(g)} values; this is one of the largest, "
                              f"at {share:.0%} of it.")
            if e.key in ("price", "unit_cost", "volume", "mix"):
                d.evidence = inv.evidence(seg)
            if d.evidence:
                d.explain += (" The data suggests a possible reason, to be confirmed (a hypothesis, not a proven cause): "
                              + "; ".join(ev.note for ev in d.evidence[:2]) + ".")
            else:
                d.explain += " This is arithmetic: it shows where the change happened. The reason behind it remains a hypothesis to check."
            drivers.append(d)
    drivers.sort(key=lambda d: -abs(d.amount))
    return Investigation(table, tuple(p0), tuple(p1), grain, b, drivers, notes, not no_cost)
