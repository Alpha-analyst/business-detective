import json

import pytest
from fastapi.testclient import TestClient

from detective.api import create_app


@pytest.fixture(scope="module")
def c(tmp_path_factory):
    return TestClient(create_app(tmp_path_factory.mktemp("d")))


def test_sample_loaded_and_presets(c):
    assert c.get("/api/datasets").json()[0]["name"] == "sales"
    ps = c.get("/api/datasets/sales/periods").json()
    assert ps[0]["label"] == "FY2025 vs FY2024"


def test_overview_and_investigation(c):
    o = c.get("/api/datasets/sales/overview").json()
    k = {x["key"]: x for x in o["kpis"]}
    assert k["revenue"]["change_pct"] > 30 and k["profit"]["change_pct"] < 0
    inv = c.get("/api/datasets/sales/investigate").json()
    assert len(inv["drivers"]) >= 6
    d = inv["drivers"][0]
    r = c.get("/api/datasets/sales/records", params={"filter": json.dumps(d["filter1"]), "limit": 3}).json()
    assert r["count"] > 0 and len(r["rows"]) == 3
    assert "Profit bridge" in c.get("/api/datasets/sales/report.html").text


def test_ask_and_scenario(c):
    a = c.post("/api/datasets/sales/ask", json={"question": "revenue by channel in FY2025"}).json()
    assert a["chart"] == "bar" and len(a["rows"]) == 3 and "select" in a["sql"]
    s = c.post("/api/datasets/sales/scenario", json={"period": ["2024-04-01", "2025-03-31"],
               "changes": [{"segment": {"product": "Air Cooler", "region": "West"}, "cost_pct": -15}]}).json()
    assert float(s["after"]["profit"]) > float(s["before"]["profit"])


def test_upload_and_errors(c, tmp_path):
    p = tmp_path / "shop.csv"
    p.write_text("date,item,qty,price,cost,city\n2025-01-01,Tea,10,20,12,Kolkata\n2025-02-01,Tea,12,21,12,Kolkata\n")
    r = c.post("/api/datasets", data={"name": "My shop"}, files={"sales": ("shop.csv", p.read_bytes())}).json()
    assert r["ok"] and r["rows_loaded"] == 2 and r["name"] == "my_shop"
    bad = c.post("/api/datasets", data={"name": "x"}, files={"sales": ("x.xlsx", b"PK")})
    assert bad.status_code == 422 and "csv" in bad.json()["detail"].lower()
    assert c.get("/api/datasets/nope/overview").status_code == 404
    assert c.get("/api/datasets/sales/records", params={"filter": '{"x; drop": 1}'}).status_code == 422
    assert c.delete("/api/datasets/my_shop").status_code == 200


def test_cli(capsys):
    from detective.cli import main
    assert main(["investigate", "samples/kestrel_sales.csv", "--fixed", "samples/kestrel_fixed_costs.csv"]) == 0
    assert "Polar Imports" in capsys.readouterr().out


def test_ai_settings_and_history(c):
    st = c.get("/api/ai").json()
    assert st["provider"] == "off"
    assert c.post("/api/ai", json={"provider": "openai", "model": "x"}).status_code == 422
    assert c.post("/api/ai", json={"provider": "ollama", "model": "m", "url": "http://evil.example.com"}).status_code == 422
    assert c.post("/api/ai", json={"provider": "ollama"}).status_code == 422
    r = c.post("/api/datasets/sales/ask", json={"question": "revenue by region",
               "history": [{"question": "units by region", "sql": "select 1", "summary": ""}]}).json()
    assert r["engine"] == "rules" and r["trace"] and r["rows"]


def test_benchmark_endpoint(c):
    r = c.post("/api/datasets/sales/benchmark").json()
    assert r["model"] == "rules" and r["total"] >= 30
