"""The investigator must recover every cause planted in the synthetic data."""
import json

import pytest

from detective.investigate import investigate

KEY = json.load(open("samples/answer_key.json"))["planted"]


@pytest.fixture(scope="module")
def inv(ws):
    return investigate(ws, "sales", ("2023-04-01", "2024-03-31"), ("2024-04-01", "2025-03-31"))


def test_headline(inv):
    assert inv.revenue1 > inv.revenue0 and inv.profit1 < inv.profit0
    assert sum(e.amount for e in inv.bridge.effects) == inv.profit1 - inv.profit0


@pytest.mark.parametrize("k", KEY, ids=lambda k: k["id"])
def test_planted_cause_is_a_top_driver(inv, k):
    drivers = [d for d in inv.drivers if d.effect == k["effect"]]
    assert drivers, f"no {k['effect']} drivers"
    top = sorted(drivers, key=lambda d: -abs(d.amount))[:2]
    hit = [d for d in top if all(d.segment.get(c) == v for c, v in k["segment"].items()) and (d.amount > 0) == (k["sign"] > 0)]
    assert hit, f"{k['id']}: top {k['effect']} drivers were {[(d.segment, d.amount) for d in top]}"
    if "evidence" in k:
        ev = hit[0].evidence
        assert any(e.column == k["evidence"]["column"] and e.value == k["evidence"]["value"] for e in ev), \
            f"{k['id']}: evidence {[(e.column, e.value) for e in ev]}"


def test_each_driver_links_to_its_records(inv, ws):
    d = next(d for d in inv.drivers if d.effect == "unit_cost")
    rows = ws.records("sales", d.record_filter(), limit=5)
    assert rows["rows"] and all(r["product"] == "Air Cooler" for r in rows["rows"])


def test_drivers_are_labelled_as_arithmetic_not_cause(inv):
    d = inv.drivers[0]
    assert "hypothesis" in d.explain.lower() or "suggests" in d.explain.lower()
