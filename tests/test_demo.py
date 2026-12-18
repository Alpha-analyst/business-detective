"""Public demo mode: the sample is shared and read-only; each visitor's uploads and AI key are their own."""
import io

import pytest
from fastapi.testclient import TestClient

from detective.api import create_app

A = {"X-Session-Id": "a" * 32}
B = {"X-Session-Id": "b" * 32}
CSV = b"date,item,qty,price,cost\n2025-01-01,Tea,10,20,12\n2025-02-01,Tea,12,21,12\n2025-03-01,Tea,9,22,12\n"


@pytest.fixture()
def c(tmp_path, monkeypatch):
    monkeypatch.setenv("DETECTIVE_DEMO", "1")
    monkeypatch.setenv("DETECTIVE_DEMO_UPLOADS_PER_HOUR", "2")
    return TestClient(create_app(tmp_path))


def up(c, h, name="shop"):
    return c.post("/api/datasets", headers=h, data={"name": name}, files={"sales": ("s.csv", io.BytesIO(CSV))})


def test_sample_is_shared_and_read_only(c):
    assert [d["name"] for d in c.get("/api/datasets", headers=A).json()] == ["sales"]
    assert c.get("/api/datasets/sales/overview", headers=B).status_code == 200
    assert c.delete("/api/datasets/sales", headers=A).status_code == 403
    assert c.post("/api/datasets/sample", headers=A).status_code == 403


def test_uploads_are_private(c):
    r = up(c, A).json()
    assert r["ok"]
    name = r["name"]
    assert name in [d["name"] for d in c.get("/api/datasets", headers=A).json()]
    assert name not in [d["name"] for d in c.get("/api/datasets", headers=B).json()]
    for path in ("overview", "periods", "investigate"):
        assert c.get(f"/api/datasets/{name}/{path}", headers=B).status_code == 404
    assert c.post(f"/api/datasets/{name}/ask", headers=B, json={"question": "revenue"}).status_code == 404
    assert c.delete(f"/api/datasets/{name}", headers=B).status_code == 404
    assert c.delete(f"/api/datasets/{name}", headers=A).status_code == 200


def test_two_visitors_can_use_the_same_name(c):
    a, b = up(c, A, "My shop").json(), up(c, B, "My shop").json()
    assert a["ok"] and b["ok"] and a["name"] != b["name"]
    assert [d["label"] for d in c.get("/api/datasets", headers=A).json()].count("My shop") == 1


def test_ask_from_another_visitor_cannot_reach_private_tables(c):
    name = up(c, A).json()["name"]
    r = c.post("/api/datasets/sales/ask", headers=B, json={"question": f"revenue from {name}"}).json()
    assert name not in r["sql"]


def test_uploads_are_limited(c):
    assert up(c, A).status_code == 200 and up(c, A, "two").status_code == 200
    r = up(c, A, "three")
    assert r.status_code == 429 and "hour" in r.json()["detail"]


def test_ai_settings_belong_to_each_visitor(c):
    assert c.post("/api/ai", headers=A, json={"provider": "ollama", "model": "m"}).status_code == 422   # no local AI online
    r = c.post("/api/ai", headers=A, json={"provider": "api", "preset": "groq", "model": "m", "key": "gsk_secret_a_1234"})
    assert r.status_code == 200 and "gsk_secret" not in r.text
    assert c.get("/api/ai", headers=B).json()["provider"] == "off"
    assert c.get("/api/ai", headers=A).json()["provider"] == "api"


def test_old_uploads_are_deleted(c):
    name = up(c, A).json()["name"]
    c.app.state.ws.db.execute("update datasets set created = created - interval 2 day where name = ?", [name])
    assert name not in [d["name"] for d in c.get("/api/datasets", headers=A).json()]
    assert c.app.state.ws.db.execute(f"select count(*) from information_schema.tables where table_name = '{name}'").fetchone()[0] == 0


def test_session_required_and_health(c):
    assert c.get("/api/datasets").status_code == 400
    h = c.get("/api/health").json()
    assert h["demo"] is True and h["ai"] == "off"


@pytest.fixture()
def shared(tmp_path, monkeypatch):
    """Demo with the owner's own key set on the server (as a hosting secret), and tight limits."""
    monkeypatch.setenv("DETECTIVE_DEMO", "1")
    monkeypatch.setenv("DETECTIVE_DEMO_SHARED_AI_PER_HOUR", "2")
    monkeypatch.setenv("DETECTIVE_DEMO_SHARED_AI_PER_DAY", "3")
    client = TestClient(create_app(tmp_path))
    from detective.agent import ScriptedModel
    sql = {"tool": "sql", "sql": "select region, sum(quantity * unit_price) as revenue from sales group by region",
           "chart": "bar", "x": "region", "y": "revenue"}
    m = ScriptedModel([sql, {"summary": "Shown by region."}] * 10)
    m.label = "online AI (gpt-oss)"
    m.provider, m.model, m.api_key, m.base_url = "api", "gpt-oss", "server-secret-key-9999", "https://example/v1"
    client.app.state.shared_ai = m
    return client


def test_shared_key_works_within_limits(shared):
    st = shared.get("/api/ai", headers=A).json()
    assert st["provider"] == "shared" and "server-secret" not in str(st) and st["remaining_hour"] == 2
    ask = lambda h: shared.post("/api/datasets/sales/ask", headers=h, json={"question": "revenue by region"}).json()  # noqa: E731
    assert ask(A)["engine"].startswith("online AI") and ask(A)["engine"].startswith("online AI")
    third = ask(A)
    assert third["engine"] == "rules" and "free AI questions" in third["message"]
    assert ask(B)["engine"].startswith("online AI")          # day total is now 3 of 3
    assert ask(B)["engine"] == "rules"


def test_shared_key_is_never_used_for_the_accuracy_test(shared):
    r = shared.post("/api/datasets/sales/benchmark", headers=A).json()
    assert r["model"] == "rules"


def test_visitor_key_replaces_the_shared_one(shared):
    r = shared.post("/api/ai", headers=A, json={"provider": "api", "preset": "groq", "model": "m", "key": "gsk_mine_12345678"})
    assert r.json()["provider"] == "api"
    assert shared.post("/api/ai", headers=A, json={"provider": "shared"}).json()["provider"] == "shared"


def test_shared_key_never_reaches_the_browser(tmp_path, monkeypatch):
    secret = "sk-test-SECRET-should-never-leak-1234"
    monkeypatch.setenv("DETECTIVE_DEMO", "1")
    monkeypatch.setenv("FINENGINE_AI", "api")
    monkeypatch.setenv("AI_API_URL", "https://api.example.com/v1")
    monkeypatch.setenv("AI_MODEL", "m")
    monkeypatch.setenv("AI_API_KEY", secret)
    from fastapi.testclient import TestClient

    from detective.api import create_app
    c = TestClient(create_app(tmp_path))
    h = {"X-Session-Id": "b" * 32}
    for url in ["/api/health", "/api/ai", "/api/ai/presets", "/api/datasets"]:
        r = c.get(url, headers=h)
        assert secret not in r.text and "1234" not in r.text, url
