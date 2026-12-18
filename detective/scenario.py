"""What-if: change price, volume, unit cost or fixed costs for any segment and see profit move, exactly."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from .data import Workspace

ZERO, HUNDRED = Decimal(0), Decimal(100)


@dataclass
class Change:
    segment: dict[str, str] = field(default_factory=dict)
    price_pct: Decimal = ZERO
    volume_pct: Decimal = ZERO
    cost_pct: Decimal = ZERO
    fixed_abs: Decimal = ZERO
    label: str = ""


@dataclass
class Totals:
    revenue: Decimal
    variable_cost: Decimal
    fixed: Decimal

    @property
    def contribution(self) -> Decimal:
        return self.revenue - self.variable_cost

    @property
    def profit(self) -> Decimal:
        return self.contribution - self.fixed

    def to_dict(self):
        return {"revenue": str(self.revenue), "variable_cost": str(self.variable_cost), "contribution": str(self.contribution),
                "fixed": str(self.fixed), "profit": str(self.profit)}


@dataclass
class Scenario:
    before: Totals
    after: Totals
    steps: list[dict]

    def to_dict(self):
        return {"before": self.before.to_dict(), "after": self.after.to_dict(), "steps": self.steps}


def simulate(ws: Workspace, table: str, period: tuple[str, str], changes: list[Change]) -> Scenario:
    cols = set(ws.columns(table))
    keys = sorted({k for c in changes for k in c.segment})
    for k in keys:
        if k not in cols:
            raise ValueError(f"Unknown column: {k}")
    sel = ", ".join(f'"{k}"' for k in keys)
    rows = ws.db.execute(f"select {sel + ', ' if sel else ''}sum(quantity), sum(quantity * unit_price), sum(quantity * unit_cost) "
                         f"from {table} where order_date between ? and ? {'group by all' if sel else ''}", list(period)).fetchall()
    lines = [{"seg": dict(zip(keys, r[:len(keys)], strict=True)), "q": r[-3] or ZERO, "rev": r[-2] or ZERO, "cost": r[-1] or ZERO}
             for r in rows]
    ft = ws.fixed_table(table)
    fixed = (ws.db.execute(f"select sum(amount) from {ft} where month between ? and ?", list(period)).fetchone()[0] or ZERO) if ft else ZERO
    before = Totals(sum((x["rev"] for x in lines), ZERO), sum((x["cost"] for x in lines), ZERO), fixed)
    steps = []
    prev = before
    for c in changes:
        for x in lines:
            if all(x["seg"].get(k) == v for k, v in c.segment.items()):
                vf = 1 + c.volume_pct / HUNDRED
                x["rev"] = x["rev"] * vf * (1 + c.price_pct / HUNDRED)
                x["cost"] = x["cost"] * vf * (1 + c.cost_pct / HUNDRED)
        fixed += c.fixed_abs
        now = Totals(sum((x["rev"] for x in lines), ZERO), sum((x["cost"] for x in lines), ZERO), fixed)
        steps.append({"label": c.label or _label(c), "profit_change": str(now.profit - prev.profit), "profit_after": str(now.profit)})
        prev = now
    return Scenario(before, prev, steps)


def _label(c: Change) -> str:
    def sign(v):
        return "+" if v > 0 else "−"
    parts = [f"{n} {sign(v)}{abs(v).normalize():f}%" for n, v in (("price", c.price_pct), ("volume", c.volume_pct),
                                                                    ("unit cost", c.cost_pct)) if v]
    if c.fixed_abs:
        a = abs(c.fixed_abs)
        amt = f"₹{a / 10**7:,.2f} crore" if a >= 10**7 else f"₹{a / 10**5:,.2f} lakh" if a >= 10**5 else f"₹{a:,.0f}"
        parts.append(f"fixed costs {sign(c.fixed_abs)}{amt}")
    where = ", ".join(c.segment.values()) or "All sales"
    return f"{where}: {', '.join(parts) or 'no change'}"
