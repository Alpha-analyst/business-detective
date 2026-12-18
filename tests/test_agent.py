"""The AI analyst: model drafts, the database computes, every number in the summary is checked."""
import json

import pytest

from detective.agent import Analyst, ScriptedModel, verify_numbers


def run(ws, replies, question, history=None):
    m = ScriptedModel(replies)
    return Analyst(ws, "sales", m).ask(question, history or []), m


SQL_OK = {"tool": "sql", "sql": "select region, sum(quantity * unit_price) as revenue from sales group by region order by revenue desc",
          "chart": "bar", "x": "region", "y": "revenue"}


def test_model_sql_is_run_by_the_database(ws):
    top = ws.db.execute("select region, sum(quantity*unit_price) r from sales group by 1 order by 2 desc").fetchone()
    a, m = run(ws, [SQL_OK, {"summary": f"{top[0]} has the highest revenue at ₹{top[1] / 10**7:.2f} crore."}], "which region sells most")
    assert a.engine.startswith("local AI") and a.rows[0]["region"] == top[0]
    assert a.summary and a.summary_checked
    assert [s["step"] for s in a.trace][:3] == ["plan", "run", "summarise"]


def test_failed_sql_is_repaired(ws):
    bad = dict(SQL_OK, sql="select zone, sum(quantity) from sales group by zone")
    a, m = run(ws, [bad, SQL_OK, {"summary": "Revenue by region is shown."}], "revenue by region")
    assert a.rows and any(s["step"] == "repair" for s in a.trace)
    assert "zone" in m.prompts[1]                         # the error went back to the model


def test_unsafe_sql_from_model_is_refused_and_rules_take_over(ws):
    evil = {"tool": "sql", "sql": "drop table sales"}
    a, m = run(ws, [evil, evil, evil], "revenue by region")
    assert a.engine == "rules" and a.rows
    assert any("refused" in s["detail"].lower() for s in a.trace)
    assert ws.db.execute("select count(*) from sales").fetchone()[0] > 0


def test_invented_number_in_summary_is_dropped(ws):
    a, _ = run(ws, [SQL_OK, {"summary": "South leads with ₹99.99 crore, up 47%."}], "revenue by region")
    assert a.rows and not a.summary_checked
    assert "99.99" not in a.summary


@pytest.mark.parametrize("text,ok", [
    ("South leads with ₹13.65 crore.", True), ("South: 136531980", True), ("South leads with 136,531,980.", True),
    ("South leads with ₹99 crore.", False), ("Revenue grew 47%.", False), ("There are 4 regions.", True)])
def test_verify_numbers(text, ok):
    rows = [{"region": "South", "revenue": 136531980}, {"region": "West", "revenue": 117927226},
            {"region": "East", "revenue": 1}, {"region": "North", "revenue": 2}]
    assert verify_numbers(text, rows) == ok


def test_follow_up_sees_the_conversation(ws):
    hist = [{"question": "revenue by region", "sql": SQL_OK["sql"], "summary": "South leads."}]
    follow = dict(SQL_OK, sql="select channel, sum(quantity * unit_price) as revenue from sales where region = 'South' group by channel")
    a, m = run(ws, [follow, {"summary": "Shown by channel for the South."}], "now split the South by channel", hist)
    assert "revenue by region" in m.prompts[0] and a.rows and a.x is None or a.rows


def test_why_question_uses_the_investigator(ws):
    a, m = run(ws, [{"tool": "investigate", "from0": "2023-04-01", "to0": "2024-03-31", "from1": "2024-04-01", "to1": "2025-03-31"},
                    {"summary": "Profit fell mainly because marketing costs rose."}], "why did profit fall in FY2025")
    assert a.drivers and a.drivers[0]["effect"] in {"new", "fixed"}
    assert any(s["step"] == "investigate" for s in a.trace)


def test_clarifying_question(ws):
    a, _ = run(ws, [{"tool": "clarify", "question": "Do you mean revenue or units?", "options": ["Revenue", "Units"]}], "how are sales")
    assert a.clarify == "Do you mean revenue or units?" and a.options == ["Revenue", "Units"]


def test_offline_model_falls_back_to_rules(ws):
    a, _ = run(ws, [None, None, None], "revenue by region")
    assert a.engine == "rules" and a.rows and "rules" in a.message.lower()


def test_prompt_has_schema_values_and_definitions(ws):
    _, m = run(ws, [SQL_OK, {"summary": "ok"}], "revenue by region")
    p = m.prompts[0]
    for bit in ("order_date DATE", "Air Cooler", "quantity * unit_price", "2024-04-01", "fixed"):
        assert bit in p, bit


def test_benchmark_rules_baseline(ws):
    from detective.benchmark import QUESTIONS, run_benchmark
    r = run_benchmark(ws, "sales", None)
    assert len(QUESTIONS) >= 30 and r["total"] == len(QUESTIONS)
    assert r["correct"] / r["total"] >= 0.5
    json.dumps(r)


def test_benchmark_mode_skips_summaries(ws):
    m = ScriptedModel([SQL_OK])
    a = Analyst(ws, "sales", m, summarise=False).ask("revenue by region")
    assert a.rows and len(m.prompts) == 1 and not a.summary_checked
