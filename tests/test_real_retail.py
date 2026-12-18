"""The real UCI Online Retail data, loaded through the same path as a user upload."""
import csv
import time
from decimal import Decimal as D
from pathlib import Path

import pytest

from detective.data import Workspace, infer_date_format
from detective.investigate import investigate
from detective.overview import presets

HERE = Path(__file__).parent / "real"
DATA = HERE / "online_retail.csv"


@pytest.fixture(scope="module")
def retail(tmp_path_factory):
    if not DATA.exists():
        pytest.skip("online_retail.csv not downloaded (see tests/real/README.md)")
    ws = Workspace(tmp_path_factory.mktemp("r") / "r.duckdb")
    t = time.time()
    rep = ws.load_csv("online_retail", DATA, label="UCI Online Retail", currency="GBP")
    rep.seconds = time.time() - t
    return ws, rep


def test_columns_are_understood(retail):
    _, rep = retail
    assert rep.ok
    assert rep.mapping == {"order_date": "InvoiceDate", "product": "StockCode", "quantity": "Quantity",
                           "unit_price": "UnitPrice", "order_id": "InvoiceNo", "customer_id": "CustomerID"}
    assert {"country", "description"} <= set(rep.dimensions)
    assert rep.seconds < 90


def test_non_sales_lines_are_reported(retail):
    _, rep = retail
    text = " ".join(i.message for i in rep.issues)
    assert "zero or negative price" in text and "returns" in text and "No cost column" in text
    assert rep.rows_read == 541909


def test_gross_sales_match_the_hand_made_key(retail):
    ws, _ = retail
    got = {(q, c, s): (qty, val, n) for q, c, s, qty, val, n in ws.db.execute(
        "select strftime(order_date, '%Y') || '-Q' || quarter(order_date), country, product, sum(quantity), "
        "sum(quantity * unit_price), count(*) from online_retail where quantity > 0 "
        "and order_date between '2011-04-01' and '2011-09-30' group by all").fetchall()}
    key = list(csv.DictReader(open(HERE / "uci_q2_q3_check.csv", encoding="utf-8-sig")))
    assert len(key) == len(got) == 17932
    bad = [r for r in key if got.get((r["quarter"], r["country"], r["stock_code"])) !=
           (D(r["quantity"]), D(r["gross_sales_gbp"]), int(r["sale_lines"]))]
    assert not bad, bad[:3]


def test_quarter_preset_and_investigation(retail):
    ws, _ = retail
    ps = presets(ws, "online_retail")
    q = next(p for p in ps if p["label"] == "Q3 2011 vs Q2 2011")
    inv = investigate(ws, "online_retail", tuple(q["p0"]), tuple(q["p1"]))
    assert inv.drivers and "£" in inv.drivers[0].explain and "₹" not in inv.drivers[0].explain
    assert any("No cost" in n or "revenue" in n.lower() for n in inv.notes)


@pytest.mark.parametrize("values,fmt", [
    (["13/01/2011", "02/03/2011"], "%d/%m/%Y"), (["01/13/2011", "02/03/2011"], "%m/%d/%Y"),
    (["2011-01-13 08:26:00"], "%Y-%m-%d %H:%M:%S"), (["12/1/2010 8:26", "12/13/2010 9:01"], "%m/%d/%Y %H:%M"),
    (["03/04/2011"], "%d/%m/%Y")])                      # ambiguous: Indian day-first default
def test_date_format_inference(values, fmt):
    assert infer_date_format(values) == fmt
