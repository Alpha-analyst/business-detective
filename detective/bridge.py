"""Operating profit bridge between two periods, exact to the paisa.

Internally every quantity is an exact fraction. Results are rounded to the paisa with the
largest-remainder method, so the parts still add up exactly to the whole.

Profit change = volume + mix + price + unit cost + new lines + lines exited + fixed costs.
Every effect is also split by segment, and the parts add up to the whole.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

ZERO = Decimal(0)
CENT = Decimal("0.01")

EFFECTS = {
    "volume": "Sales volume",
    "mix": "Sales mix",
    "price": "Selling price",
    "unit_cost": "Unit cost",
    "new": "New product lines",
    "exited": "Discontinued lines",
    "fixed": "Fixed costs",
}


@dataclass(frozen=True)
class Line:
    segment: tuple
    qty: Decimal
    revenue: Decimal
    cost: Decimal                  # variable cost


@dataclass
class Item:
    segment: tuple
    amount: Decimal
    detail: dict = field(default_factory=dict)


@dataclass
class Effect:
    key: str
    amount: Decimal
    items: list[Item]

    @property
    def name(self) -> str:
        return EFFECTS[self.key]


@dataclass
class Bridge:
    dims: tuple[str, ...]
    revenue0: Decimal
    revenue1: Decimal
    contribution0: Decimal
    contribution1: Decimal
    fixed0: Decimal
    fixed1: Decimal
    effects: list[Effect]

    @property
    def profit0(self) -> Decimal:
        return self.contribution0 - self.fixed0

    @property
    def profit1(self) -> Decimal:
        return self.contribution1 - self.fixed1


def _agg(lines: list[Line]) -> dict[tuple, list[Fraction]]:
    out: dict[tuple, list[Fraction]] = defaultdict(lambda: [Fraction(0), Fraction(0), Fraction(0)])
    for ln in lines:
        a = out[ln.segment]
        a[0] += Fraction(ln.qty)
        a[1] += Fraction(ln.revenue)
        a[2] += Fraction(ln.cost)
    return out


def _round(x: Fraction) -> Decimal:
    return (Decimal(x.numerator) / Decimal(x.denominator)).quantize(CENT, ROUND_HALF_UP) if x.denominator != 1 \
        else Decimal(x.numerator).quantize(CENT)


def allocate(parts: list[Fraction], total: Decimal) -> list[Decimal]:
    """Round each part to the paisa so that the rounded parts add up to `total` exactly (largest remainder)."""
    if not parts:
        return []
    floors = [Decimal(math.floor(p * 100)) / 100 for p in parts]
    short = int(((total - sum(floors, ZERO)) * 100).to_integral_value())
    order = sorted(range(len(parts)), key=lambda i: -(parts[i] * 100 - math.floor(parts[i] * 100)))
    step = 1 if short >= 0 else -1
    k = 0
    while short != 0:
        i = order[k % len(order)] if step > 0 else order[::-1][k % len(order)]
        floors[i] += step * CENT
        short -= step
        k += 1
    return floors


def bridge(before: list[Line], after: list[Line], fixed0: Decimal | dict, fixed1: Decimal | dict,
           dims: tuple[str, ...]) -> Bridge:
    a0, a1 = _agg(before), _agg(after)
    cont = [s for s in a0 if s in a1 and a0[s][0] != 0 and a1[s][0] != 0]
    new = [s for s in a1 if s not in cont]
    old = [s for s in a0 if s not in cont]
    q0t = sum((a0[s][0] for s in cont), Fraction(0))
    m0t = sum((a0[s][1] - a0[s][2] for s in cont), Fraction(0))
    avg_m0 = m0t / q0t if q0t else Fraction(0)
    raw: dict[str, list[tuple[tuple, Fraction, dict]]] = {k: [] for k in EFFECTS}
    for s in sorted(cont, key=str):
        q0, r0, c0 = a0[s]
        q1, r1, c1 = a1[s]
        p0, u0, p1, u1 = r0 / q0, c0 / q0, r1 / q1, c1 / q1
        m0 = p0 - u0
        dq = q1 - q0
        # q1*m1 - q0*m0 = dq*avg + dq*(m0-avg) + q1*(p1-p0) - q1*(u1-u0), exactly
        raw["volume"].append((s, dq * avg_m0, {"qty0": q0, "qty1": q1}))
        raw["mix"].append((s, dq * (m0 - avg_m0), {"margin0": m0, "avg_margin0": avg_m0}))
        raw["price"].append((s, q1 * (p1 - p0), {"price0": p0, "price1": p1, "qty1": q1}))
        raw["unit_cost"].append((s, -q1 * (u1 - u0), {"cost0": u0, "cost1": u1, "qty1": q1}))
    for s in sorted(new, key=str):
        raw["new"].append((s, a1[s][1] - a1[s][2], {"qty1": a1[s][0], "revenue1": a1[s][1]}))
    for s in sorted(old, key=str):
        raw["exited"].append((s, -(a0[s][1] - a0[s][2]), {"qty0": a0[s][0], "revenue0": a0[s][1]}))
    f0 = fixed0 if isinstance(fixed0, dict) else {("Fixed costs",): fixed0}
    f1 = fixed1 if isinstance(fixed1, dict) else {("Fixed costs",): fixed1}
    for h in sorted(set(f0) | set(f1), key=str):
        b, a = Fraction(f0.get(h, ZERO)), Fraction(f1.get(h, ZERO))
        raw["fixed"].append((h, -(a - b), {"before": b, "after": a}))
    rev0 = _round(sum((v[1] for v in a0.values()), Fraction(0)))
    rev1 = _round(sum((v[1] for v in a1.values()), Fraction(0)))
    con0 = _round(sum((v[1] - v[2] for v in a0.values()), Fraction(0)))
    con1 = _round(sum((v[1] - v[2] for v in a1.values()), Fraction(0)))
    fx0 = _round(sum((Fraction(v) for v in f0.values()), Fraction(0)))
    fx1 = _round(sum((Fraction(v) for v in f1.values()), Fraction(0)))
    change = (con1 - fx1) - (con0 - fx0)
    totals = allocate([sum((x[1] for x in raw[k]), Fraction(0)) for k in EFFECTS], change)
    effects = []
    for k, tot in zip(EFFECTS, totals, strict=True):
        amounts = allocate([x[1] for x in raw[k]], tot)
        items = [Item(s, a, {n: _round(v) if n.startswith(("rev", "before", "after")) else
                             (Decimal(v.numerator) / Decimal(v.denominator)) for n, v in d.items()})
                 for (s, _, d), a in zip(raw[k], amounts, strict=True)]
        effects.append(Effect(k, tot, items))
    return Bridge(dims, rev0, rev1, con0, con1, fx0, fx1, effects)
