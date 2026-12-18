from detective.data import Workspace


def test_upload_validation(tmp_path):
    p = tmp_path / "s.csv"
    p.write_text("Order Date,Item,Qty,Selling Price,Cost Price,State\n"
                 "2025-01-05,Pen,2,10,6,Kerala\n2025-01-06,Pen,-1,10,6,Kerala\n"
                 "not a date,Pen,1,10,6,Kerala\n2025-01-07,,1,10,6,Goa\n2025-01-05,Pen,2,10,6,Kerala\n")
    w = Workspace(tmp_path / "w.duckdb")
    rep = w.load_csv("mine", p)
    assert rep.mapping["order_date"] == "Order Date" and rep.mapping["product"] == "Item"
    assert rep.mapping["quantity"] == "Qty" and rep.mapping["unit_price"] == "Selling Price"
    msgs = " ".join(i.message for i in rep.issues)
    assert "date" in msgs and "negative" in msgs.lower() and "duplicate" in msgs.lower() and "empty" in msgs.lower()
    assert rep.rows_loaded == 3                # bad date and blank product rows are left out, negative kept as a return
    assert "state" in rep.dimensions          # headers are stored in snake_case


def test_missing_required_columns(tmp_path):
    p = tmp_path / "s.csv"
    p.write_text("a,b\n1,2\n")
    rep = Workspace(tmp_path / "w.duckdb").load_csv("x", p)
    assert not rep.ok and "quantity" in rep.issues[0].message
