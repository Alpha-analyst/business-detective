from decimal import Decimal as D

from detective.scenario import Change, simulate


def test_no_change_is_baseline(ws):
    s = simulate(ws, "sales", ("2024-04-01", "2025-03-31"), [])
    assert s.after.profit == s.before.profit


def test_price_rise_on_one_product(ws):
    base = simulate(ws, "sales", ("2024-04-01", "2025-03-31"), [])
    rev = ws.db.execute("select sum(quantity*unit_price) from sales where product='Air Cooler' "
                        "and order_date between '2024-04-01' and '2025-03-31'").fetchone()[0]
    s = simulate(ws, "sales", ("2024-04-01", "2025-03-31"), [Change({"product": "Air Cooler"}, price_pct=D(5))])
    assert s.after.revenue - base.after.revenue == D(rev) * D("0.05")
    assert s.after.profit - base.after.profit == D(rev) * D("0.05")


def test_volume_and_fixed(ws):
    s = simulate(ws, "sales", ("2024-04-01", "2025-03-31"), [Change({}, volume_pct=D(-10)), Change({}, fixed_abs=D(-1000000))])
    assert s.after.contribution == s.before.contribution * D("0.9")
    assert s.after.fixed == s.before.fixed - 1000000
