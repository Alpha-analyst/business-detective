"""Plain-English questions become checked, read-only SQL; numbers come from DuckDB."""
import pytest

from detective.ask import ask
from detective.sqlguard import UnsafeSQL, check_sql


@pytest.mark.parametrize("q,expect_sql,chart", [
    ("revenue by region", ["sum(quantity * unit_price)", "group by region"], "bar"),
    ("top 3 products by contribution in FY2025", ["limit 3", ">= '2024-04-01'"], "bar"),
    ("monthly revenue trend", ["date_trunc('month'", "order by 1"], "line"),
    ("units sold by channel for Air Cooler", ["product = 'Air Cooler'", "group by channel"], "bar"),
    ("average selling price of Mixer Grinder by channel in FY2025", ["/ nullif(sum(quantity), 0)", "channel"], "bar"),
    ("how many orders in the South", ["count(distinct order_id)", "region = 'South'"], "number"),
    ("compare revenue FY2024 vs FY2025 by category", ["fy", "category"], "bar"),
    ("which customers bought the most in West", ["customer_id", "region = 'West'", "desc"], "bar"),
])
def test_questions(ws, q, expect_sql, chart):
    r = ask(ws, "sales", q)
    sql = r.sql.lower()
    for bit in expect_sql:
        assert bit.lower() in sql, (q, r.sql)
    assert r.chart == chart and r.rows


def test_numbers_match_direct_sql(ws):
    r = ask(ws, "sales", "revenue by region")
    direct = dict(ws.db.execute("select region, sum(quantity*unit_price) from sales group by 1").fetchall())
    assert {row["region"]: row["revenue"] for row in r.rows} == pytest.approx(direct)


def test_unknown_question_says_what_it_can_do(ws):
    r = ask(ws, "sales", "what is the meaning of life")
    assert not r.rows and "try" in r.message.lower()


@pytest.mark.parametrize("sql", ["drop table sales", "select 1; delete from sales", "copy sales to 'x.csv'",
                                 "attach 'x.db'", "select * from read_csv('/etc/passwd')", "pragma version",
                                 "install httpfs", "select * from sales_secret"])
def test_unsafe_sql_is_refused(ws, sql):
    with pytest.raises(UnsafeSQL):
        check_sql(sql, {"sales", "fixed_costs"})


def test_safe_sql_passes():
    check_sql("select region, sum(quantity) from sales group by 1", {"sales"})


def test_any_column_works_in_plain_english(tmp_path):
    from detective.data import Workspace
    p = tmp_path / "s.csv"
    p.write_text("InvoiceDate,StockCode,Quantity,UnitPrice,Country,Warehouse\n"
                 "2011-01-05,A,2,10,France,W1\n2011-01-06,B,1,5,Germany,W2\n2011-02-01,A,3,10,France,W2\n")
    w = Workspace(tmp_path / "w.duckdb")
    w.load_csv("s", p, currency="GBP")
    a = ask(w, "s", "top 10 countries by revenue in 2011")
    assert "group by country" in a.sql and a.rows[0]["country"] == "France"
    assert "group by warehouse" in ask(w, "s", "units by warehouse").sql
    assert "country = 'Germany'" in ask(w, "s", "revenue in Germany").sql
