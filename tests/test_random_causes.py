"""Random datasets with one planted cause each: the investigator must name the right segment."""
import csv
import random

import pytest

from detective.data import Workspace
from detective.investigate import investigate

PRODUCTS, REGIONS, CHANNELS = ["P1", "P2", "P3", "P4", "P5"], ["N", "S", "E", "W"], ["Online", "Store"]


def make(path, rng, cause, target):
    rows = []
    for year, lo in ((0, "2023"), (1, "2024")):
        for m in range(1, 13):
            for p in PRODUCTS:
                for r in REGIONS:
                    for ch in CHANNELS:
                        q = rng.randint(40, 60)
                        price, cost = 100 + PRODUCTS.index(p) * 30, 60 + PRODUCTS.index(p) * 15
                        hit = year == 1 and (p, r) == target
                        if hit and cause == "price":
                            price = round(price * 0.8)
                        if hit and cause == "unit_cost":
                            cost = round(cost * 1.3)
                        if hit and cause == "volume":
                            q *= 3
                        rows.append([f"{lo}-{m:02d}-15", p, r, ch, q, price + rng.choice([-1, 0, 1]), cost])
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["order_date", "product", "region", "channel", "quantity", "unit_price", "unit_cost"])
        w.writerows(rows)


@pytest.mark.parametrize("seed", range(24))
def test_random_planted_cause(tmp_path, seed):
    rng = random.Random(seed)
    cause = ["price", "unit_cost", "volume"][seed % 3]
    target = (rng.choice(PRODUCTS), rng.choice(REGIONS))
    make(tmp_path / "d.csv", rng, cause, target)
    ws = Workspace(tmp_path / "w.duckdb")
    assert ws.load_csv("d", tmp_path / "d.csv").ok
    inv = investigate(ws, "d", ("2023-01-01", "2023-12-31"), ("2024-01-01", "2024-12-31"))
    top = max((d for d in inv.drivers if d.effect == cause), key=lambda d: abs(d.amount))
    assert top.segment.get("product") == target[0] and top.segment.get("region") == target[1], (cause, target, top.segment)
    assert sum(e.amount for e in inv.bridge.effects) == inv.profit1 - inv.profit0
