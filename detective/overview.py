"""Headline numbers for two periods, the monthly trend, and where the change sits."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from .data import Workspace

ZERO = Decimal(0)


def presets(ws: Workspace, table: str) -> list[dict]:
    lo, hi = ws.db.execute(f"select min(order_date), max(order_date) from {table}").fetchone()
    out = []
    # a month counts as complete once the data reaches its last week (daily data often stops a few days short)
    complete = hi if hi.day >= 25 else date(hi.year, hi.month, 1) - timedelta(days=1)
    fy_end = date(complete.year if complete.month <= 3 else complete.year + 1, 3, 31)
    if complete.month != 3 or complete.day < 25:      # latest FY not finished: use the last complete one
        fy_end = date(fy_end.year - 1, 3, 31)
    fy_start = date(fy_end.year - 1, 4, 1)
    if date(fy_start.year - 1, 4, 1) >= lo - timedelta(days=31):
        out.append({"label": f"FY{fy_end.year} vs FY{fy_end.year - 1}",
                    "p0": [str(date(fy_start.year - 1, 4, 1)), str(date(fy_end.year - 1, 3, 31))],
                    "p1": [str(fy_start), str(fy_end)]})
    def month_start(d: date, back: int) -> date:
        y, m = d.year, d.month - back
        while m <= 0:
            m, y = m + 12, y - 1
        return date(y, m, 1)
    q_end = date(complete.year, complete.month, 1) + timedelta(days=32)
    q_end = date(q_end.year, q_end.month, 1) - timedelta(days=1)        # month end of the last complete month
    q1s = month_start(q_end, 2)
    q0e, q0s = q1s - timedelta(days=1), month_start(q1s - timedelta(days=1), 2)
    if q0s >= lo - timedelta(days=31):
        out.append({"label": "Last 3 months vs the 3 before", "p0": [str(q0s), str(q0e)], "p1": [str(q1s), str(q_end)]})
        yoy0s = date(q1s.year - 1, q1s.month, 1)
        if yoy0s >= lo - timedelta(days=31):
            out.append({"label": "Last 3 months vs same months last year", "p0": [str(yoy0s), str(date(q_end.year - 1, q_end.month, q_end.day if q_end.month != 2 else 28))],
                        "p1": [str(q1s), str(q_end)]})
    # latest complete calendar quarter against the one before
    qs = (complete.month - 1) // 3 * 3 + 1
    q_last_end = date(complete.year, qs + 2, 1) + timedelta(days=32)
    q_last_end = date(q_last_end.year, q_last_end.month, 1) - timedelta(days=1)
    if q_last_end > complete:                       # current quarter unfinished: step back one
        qs -= 3
        if qs < 1:
            qs += 12
            complete = date(complete.year - 1, 12, 31)
    q1s = date(complete.year if qs <= complete.month else complete.year - 1, qs, 1)
    q1e = date(q1s.year + (q1s.month + 3 > 12), (q1s.month + 2) % 12 + 1, 1) - timedelta(days=1)
    q0s = date(q1s.year - (q1s.month == 1), (q1s.month - 4) % 12 + 1, 1)
    q0e = q1s - timedelta(days=1)
    if q0s >= lo - timedelta(days=31):
        name = lambda d: f"Q{(d.month - 1) // 3 + 1} {d.year}"  # noqa: E731
        out.append({"label": f"{name(q1s)} vs {name(q0s)}", "p0": [str(q0s), str(q0e)], "p1": [str(q1s), str(q1e)]})
    return out


def _totals(ws, table, lo, hi):
    r = ws.db.execute(f"select coalesce(sum(quantity * unit_price), 0), coalesce(sum(quantity * (unit_price - unit_cost)), 0), "
                      f"coalesce(sum(quantity), 0), count(distinct order_id), count(distinct customer_id) from {table} "
                      "where order_date between ? and ?", [lo, hi]).fetchone()
    ft = ws.fixed_table(table)
    fixed = (ws.db.execute(f"select coalesce(sum(amount), 0) from {ft} where month between ? and ?", [lo, hi]).fetchone()[0]
             if ft else None)
    d = {"revenue": r[0], "contribution": r[1], "units": r[2], "orders": Decimal(r[3]), "customers": Decimal(r[4])}
    d["margin_pct"] = (r[1] / r[0] * 100).quantize(Decimal("0.01")) if r[0] else ZERO
    if fixed is not None:
        d["fixed"] = fixed
        d["profit"] = r[1] - fixed
    return d


def overview(ws: Workspace, table: str, p0, p1) -> dict:
    t0, t1 = _totals(ws, table, *p0), _totals(ws, table, *p1)
    kpis = []
    has_cost = bool(ws.db.execute(f"select sum(abs(unit_cost)) from {table}").fetchone()[0])
    for k, label in (("revenue", "Revenue"), ("contribution", "Contribution"), ("profit", "Operating profit"),
                     ("margin_pct", "Contribution margin"), ("units", "Units sold"), ("orders", "Orders")):
        if k not in t1 or (not has_cost and k in ("contribution", "margin_pct")):
            continue
        a, b = t0[k], t1[k]
        chg = None if k == "margin_pct" or not a else float((b - a) / abs(a) * 100)
        kpis.append({"key": k, "label": label, "before": str(a), "after": str(b),
                     "change_pct": None if chg is None else round(chg, 1),
                     "change_pts": float(b - a) if k == "margin_pct" else None})
    trend = [{"month": m.isoformat(), "revenue": float(r), "contribution": float(c)} for m, r, c in ws.db.execute(
        f"select date_trunc('month', order_date) m, sum(quantity * unit_price), sum(quantity * (unit_price - unit_cost)) "
        f"from {table} where order_date between ? and ? group by 1 order by 1", [p0[0], p1[1]]).fetchall()]
    ft = ws.fixed_table(table)
    if ft:
        fx = dict(ws.db.execute(f"select month, sum(amount) from {ft} group by 1").fetchall())
        for t in trend:
            t["profit"] = t["contribution"] - float(fx.get(date.fromisoformat(t["month"][:10]), 0))
    breakdown = {}
    for d in [x for x in ws.dims(table) if x != "customer_id"][:6]:
        rows = ws.db.execute(
            f'select "{d}", sum(case when order_date between ? and ? then quantity * unit_price else 0 end) r0, '
            f"sum(case when order_date between ? and ? then quantity * unit_price else 0 end) r1 from {table} "
            "group by 1 order by r1 desc limit 8", [*p0, *p1]).fetchall()
        tot = sum((r[2] for r in rows), ZERO) or Decimal(1)
        breakdown[d] = [{"value": v, "before": float(a), "after": float(b), "share": float(b / tot),
                         "change_pct": round(float((b - a) / a * 100), 1) if a else None} for v, a, b in rows]
    return {"period0": p0, "period1": p1, "kpis": kpis, "trend": trend, "breakdown": breakdown, "has_cost": has_cost}
