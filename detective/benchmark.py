"""How often does "Ask your data" get the right numbers? Each question has a reference query written by hand.

An answer counts as correct when every column of the reference result appears, with the same values,
among the columns of the answer (column names and order may differ; numbers are compared to 2 decimals).

Run:  detective benchmark                     (rules only)
      FINENGINE_AI=ollama detective benchmark (with the local model)
"""
from __future__ import annotations

import time
from decimal import Decimal

from .agent import Analyst
from .data import Workspace

FY25 = "order_date between '2024-04-01' and '2025-03-31'"
FY24 = "order_date between '2023-04-01' and '2024-03-31'"
R = "sum(quantity * unit_price)"
C = "sum(quantity * (unit_price - unit_cost))"
FY_LABEL = "'FY' || cast(year(order_date) + case when month(order_date) >= 4 then 1 else 0 end as varchar)"
# Some questions have more than one fair layout; ALTERNATIVES lists other accepted reference queries.
ALTERNATIVES = {
    "compare revenue FY2024 vs FY2025 by category":
        f"select category, {FY_LABEL}, {R} from sales where order_date between '2023-04-01' and '2025-03-31' group by all",
}
QUESTIONS: list[tuple[str, str]] = [
    ("revenue by region", f"select region, {R} from sales group by 1"),
    ("total revenue in FY2025", f"select {R} from sales where {FY25}"),
    ("how many orders in the South", "select count(distinct order_id) from sales where region = 'South'"),
    ("top 3 products by contribution in FY2025", f"select product, {C} c from sales where {FY25} group by 1 order by c desc limit 3"),
    ("units sold by channel for Air Cooler", "select channel, sum(quantity) from sales where product = 'Air Cooler' group by 1"),
    ("contribution margin by channel", f"select channel, round(100.0 * {C} / {R}, 2) from sales group by 1"),
    ("average selling price of Mixer Grinder by channel in FY2025",
     f"select channel, round({R} / sum(quantity), 2) from sales where product = 'Mixer Grinder' and {FY25} group by 1"),
    ("monthly revenue trend", f"select date_trunc('month', order_date), {R} from sales group by 1"),
    ("which customers bought the most in West", f"select customer_id, {R} r from sales where region = 'West' group by 1 order by r desc limit 10"),
    ("revenue by category in FY2024", f"select category, {R} from sales where {FY24} group by 1"),
    ("what share of revenue came from online in FY2025",
     f"select round(100.0 * sum(case when channel = 'Online' then quantity * unit_price end) / {R}, 2) from sales where {FY25}"),
    ("how many customers bought Smart Fan", "select count(distinct customer_id) from sales where product = 'Smart Fan'"),
    ("revenue growth by region from FY2024 to FY2025",
     f"select region, round(100.0 * (sum(case when {FY25} then quantity * unit_price end) / sum(case when {FY24} then quantity * unit_price end) - 1), 2) from sales group by 1"),
    ("which supplier had the highest average unit cost for Air Cooler",
     "select supplier, round(sum(quantity * unit_cost) / sum(quantity), 2) c from sales where product = 'Air Cooler' group by 1 order by c desc limit 1"),
    ("total marketing spend in FY2025", "select sum(amount) from sales_fixed where cost_head = 'Marketing' and month between '2024-04-01' and '2025-03-31'"),
    ("operating profit in FY2025",
     f"select (select {C} from sales where {FY25}) - (select sum(amount) from sales_fixed where month between '2024-04-01' and '2025-03-31')"),
    ("orders with the promo code MIXFEST", "select count(distinct order_id) from sales where promo_code = 'MIXFEST'"),
    ("best selling product by units in the North", "select product, sum(quantity) u from sales where region = 'North' group by 1 order by u desc limit 1"),
    ("average order value in FY2025", f"select round({R} / count(distinct order_id), 2) from sales where {FY25}"),
    ("revenue by customer segment", f"select customer_segment, {R} from sales group by 1"),
    ("quarterly units for Ceiling Fan in FY2025",
     f"select date_trunc('quarter', order_date), sum(quantity) from sales where product = 'Ceiling Fan' and {FY25} group by 1"),
    ("contribution by region and channel in FY2025", f"select region, channel, {C} from sales where {FY25} group by 1, 2"),
    ("which month in FY2025 had the highest revenue",
     f"select date_trunc('month', order_date) m, {R} r from sales where {FY25} group by 1 order by r desc limit 1"),
    ("how many units of Room Heater were sold in the North in FY2025",
     f"select coalesce(sum(quantity), 0) from sales where product = 'Room Heater' and region = 'North' and {FY25}"),
    ("revenue from Distributor customers in the South in FY2025",
     f"select {R} from sales where customer_segment = 'Distributor' and region = 'South' and {FY25}"),
    ("bottom 2 products by margin percent", f"select product, round(100.0 * {C} / {R}, 2) m from sales group by 1 order by m asc limit 2"),
    ("compare revenue FY2024 vs FY2025 by category",
     f"select category, sum(case when {FY24} then quantity * unit_price end), sum(case when {FY25} then quantity * unit_price end) from sales group by 1"),
    ("number of products", "select count(distinct product) from sales"),
    ("fixed costs by head in FY2025", "select cost_head, sum(amount) from sales_fixed where month between '2024-04-01' and '2025-03-31' group by 1"),
    ("average unit cost of Air Cooler in West by month in FY2025",
     f"select date_trunc('month', order_date), round(sum(quantity * unit_cost) / sum(quantity), 2) from sales where product = 'Air Cooler' and region = 'West' and {FY25} group by 1"),
    ("revenue per customer in the South in FY2025",
     f"select round({R} / count(distinct customer_id), 2) from sales where region = 'South' and {FY25}"),
    ("top 5 customers by units in FY2025", f"select customer_id, sum(quantity) u from sales where {FY25} group by 1 order by u desc limit 5"),
]


def _norm(v):
    if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool):
        return round(float(v), 2)
    if hasattr(v, "isoformat"):
        return v.isoformat()[:10]
    return v


def _columns(rows: list[tuple]) -> list[list]:
    if not rows:
        return []
    return [sorted((_norm(r[i]) for r in rows), key=str) for i in range(len(rows[0]))]


def correct(ref: list[tuple], got: list[dict]) -> bool:
    if not ref:
        return not got
    want = _columns(ref)
    have = _columns([tuple(r.values()) for r in got])
    if len(got) != len(ref):
        return False
    pool = list(have)
    for col in want:
        if col in pool:
            pool.remove(col)
        else:
            return False
    return True


def run_benchmark(ws: Workspace, table: str, model, summarise: bool = False) -> dict:
    """Summaries are not scored, so by default they are skipped: half the requests, kinder to free-tier limits."""
    an = Analyst(ws, table, model, summarise=summarise)
    results = []
    for q, ref_sql in QUESTIONS:
        refs = [ws.db.execute(ref_sql).fetchall()] + ([ws.db.execute(ALTERNATIVES[q]).fetchall()] if q in ALTERNATIVES else [])
        t = time.time()
        a = an.ask(q)
        results.append({"question": q, "ok": any(correct(ref, a.rows) for ref in refs), "engine": a.engine, "sql": a.sql,
                        "seconds": round(time.time() - t, 2), "summary_checked": a.summary_checked, "message": a.message})
    ok = sum(r["ok"] for r in results)
    return {"model": getattr(model, "model", None) or "rules", "total": len(results), "correct": ok,
            "accuracy": round(ok / len(results), 3), "results": results}
