"""SYNTHETIC demo data for Business Detective AI.

"Kestrel Home Appliances" is a fictional company. Every row is generated with a fixed seed and
six planted causes (listed in answer_key.json), so the investigator can be tested against a
known truth. Do not read anything in it as real business data.

Run: python samples/make_sample.py
"""
from __future__ import annotations

import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).parent
SEED = 7

PRODUCTS = {  # product: (category, price, cost, base monthly units per region-channel)
    "Air Cooler": ("Cooling", 8500, 6000, 9),
    "Ceiling Fan": ("Cooling", 2800, 1900, 26),
    "Mixer Grinder": ("Kitchen", 3600, 2300, 16),
    "Induction Cooktop": ("Kitchen", 2900, 2000, 12),
    "Room Heater": ("Heating", 2400, 1600, 10),
    "Water Heater": ("Heating", 7200, 5100, 8),
    "Smart Fan": ("Cooling", 4500, 2900, 0),
}
REGIONS = ["North", "South", "East", "West"]
CHANNELS = ["Dealer", "Online", "Modern Trade"]
SEASON = {"Cooling": [1.6, 1.8, 1.4, 1.0, 0.8, 0.7, 0.6, 0.5, 0.5, 0.7, 1.0, 1.4],   # Apr..Mar
          "Heating": [0.4, 0.4, 0.5, 0.6, 0.8, 1.1, 1.5, 1.9, 1.8, 1.4, 0.8, 0.5],
          "Kitchen": [1.0, 0.9, 0.9, 1.0, 1.1, 1.3, 1.4, 1.2, 1.0, 0.9, 0.9, 1.0]}
SUPPLIER = {"Air Cooler": "Arctic Components", "Ceiling Fan": "Voltline", "Mixer Grinder": "Bharat Motors Pvt",
            "Induction Cooktop": "Voltline", "Room Heater": "Thermacore", "Water Heater": "Thermacore",
            "Smart Fan": "Voltline"}
FY24 = (date(2023, 4, 1), date(2024, 3, 31))
FY25 = (date(2024, 4, 1), date(2025, 3, 31))


def months(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def build():
    rng = random.Random(SEED)
    rows = []
    oid = 100000
    customers = {r: [f"C{r[0]}{i:03d}" for i in range(1, 61)] for r in REGIONS}
    for fy, (start, end) in (("FY2024", FY24), ("FY2025", FY25)):
        new_year = fy == "FY2025"
        for mi, m in enumerate(months(start, end)):
            for prod, (cat, price, cost, base) in PRODUCTS.items():
                for region in REGIONS:
                    for ch in CHANNELS:
                        units = 6 * base * SEASON[cat][mi] * {"Dealer": 1.0, "Online": 0.7, "Modern Trade": 0.5}[ch]
                        p, c, supplier, promo = price, cost, SUPPLIER[prod], ""
                        cust_pool = customers[region]
                        if new_year:
                            units *= 1.04
                            # P3: new distributor in the South lifts volume ~35%
                            if region == "South":
                                units *= 1.35
                                cust_pool = cust_pool + ["CS-COASTAL"] * 20
                            # P4: Smart Fan launched this year
                            if prod == "Smart Fan":
                                units = 6 * 14 * SEASON[cat][mi] * {"Dealer": 1.0, "Online": 1.2, "Modern Trade": 0.6}[ch]
                            # P5: Room Heater discontinued in the North
                            if prod == "Room Heater" and region == "North":
                                units = 0
                            # P1: Air Cooler West switched supplier from July 2024, cost +18%
                            if prod == "Air Cooler" and region == "West" and m >= date(2024, 7, 1):
                                c, supplier = round(cost * 1.18), "Polar Imports"
                            # P2: Mixer Grinder discounted 12% online under a promo code
                            if prod == "Mixer Grinder" and ch == "Online":
                                p, promo = round(price * 0.88), "MIXFEST"
                        elif prod == "Smart Fan":
                            units = 0
                        n_orders = max(0, round(units / 9 + rng.uniform(-0.5, 0.5)))
                        left = max(0, round(units * rng.uniform(0.92, 1.08)))
                        for k in range(n_orders):
                            q = left if k == n_orders - 1 else max(1, min(left, rng.randint(5, 13)))
                            if q <= 0:
                                break
                            left -= q
                            day = m + timedelta(days=rng.randrange(28))
                            oid += 1
                            seg = "Distributor" if cust_pool[-1] == "CS-COASTAL" and rng.random() < 0.3 else rng.choice(
                                ["Retail", "Retail", "Distributor", "Institutional"])
                            cust = rng.choice(cust_pool)
                            if cust == "CS-COASTAL":
                                seg = "Distributor"
                            rows.append({"order_id": f"KH{oid}", "order_date": day.isoformat(), "customer_id": cust,
                                         "customer_segment": seg, "region": region, "channel": ch, "category": cat,
                                         "product": prod, "supplier": supplier, "promo_code": promo, "quantity": q,
                                         "unit_price": p + rng.choice([0, 0, 0, -50, 50]),
                                         "unit_cost": c})
    fixed = []
    heads = {"Salaries": 0.34, "Marketing": 0.16, "Rent": 0.12, "Logistics": 0.18}
    contrib24 = sum((r["unit_price"] - r["unit_cost"]) * r["quantity"] for r in rows if r["order_date"] < "2024-04-01")
    base_month = contrib24 * 0.78 / 12
    for fy, (start, end) in (("FY2024", FY24), ("FY2025", FY25)):
        for m in months(start, end):
            for head, share in heads.items():
                amt = base_month * share / sum(heads.values())
                if fy == "FY2025":
                    amt *= {"Salaries": 1.18, "Marketing": 2.6, "Rent": 1.06, "Logistics": 1.35}[head]  # P6
                fixed.append({"month": m.isoformat(), "cost_head": head, "amount": round(amt)})
    return rows, fixed


KEY = {
    "note": "Planted causes in the SYNTHETIC Kestrel Home Appliances data (FY2025 vs FY2024).",
    "planted": [
        {"id": "P1", "effect": "unit_cost", "segment": {"product": "Air Cooler", "region": "West"}, "sign": -1,
         "evidence": {"column": "supplier", "value": "Polar Imports"}},
        {"id": "P2", "effect": "price", "segment": {"product": "Mixer Grinder", "channel": "Online"}, "sign": -1,
         "evidence": {"column": "promo_code", "value": "MIXFEST"}},
        {"id": "P3", "effect": "volume", "segment": {"region": "South"}, "sign": 1,
         "evidence": {"column": "customer_id", "value": "CS-COASTAL"}},
        {"id": "P4", "effect": "new", "segment": {"product": "Smart Fan"}, "sign": 1},
        {"id": "P5", "effect": "exited", "segment": {"product": "Room Heater", "region": "North"}, "sign": -1},
        {"id": "P6", "effect": "fixed", "segment": {"cost_head": "Marketing"}, "sign": -1},
    ],
}


def main():
    rows, fixed = build()
    with open(OUT / "kestrel_sales.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with open(OUT / "kestrel_fixed_costs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(fixed[0]))
        w.writeheader()
        w.writerows(fixed)
    (OUT / "answer_key.json").write_text(json.dumps(KEY, indent=2))
    (OUT / "README.md").write_text(
        "# SYNTHETIC sample data\n\nKestrel Home Appliances is a fictional company. All rows are generated by "
        "`make_sample.py` (seed 7) with six planted causes listed in `answer_key.json`. Not real data.\n")
    print(len(rows), "order lines,", len(fixed), "fixed cost rows")


if __name__ == "__main__":
    main()
