"""Load business data into DuckDB, check it, and fetch the records behind any number."""
from __future__ import annotations

import csv
import hashlib
import itertools
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import duckdb

STANDARD = {
    "order_date": ["order date", "date", "invoice date", "transaction date", "txn date", "bill date", "sale date", "order_date"],
    "product": ["product", "item", "product name", "item name", "sku", "product_name", "stock code", "item code",
                "product code", "product id", "item id"],
    "quantity": ["quantity", "qty", "units", "volume", "units sold", "quantity sold"],
    "unit_price": ["unit price", "price", "selling price", "rate", "sale price", "unit_price", "price per unit"],
    "unit_cost": ["unit cost", "cost", "cost price", "purchase price", "cogs per unit", "unit_cost", "cost per unit"],
    "revenue": ["revenue", "sales", "amount", "net sales", "sales amount", "line total", "value"],
    "total_cost": ["total cost", "cogs", "cost of goods sold", "line cost"],
    "order_id": ["order id", "invoice no", "invoice number", "bill no", "order number", "order_id", "order no", "invoice id",
                 "invoice"],
    "customer_id": ["customer id", "customer", "client", "customer name", "customer_id", "buyer"],
}
REQUIRED = ["order_date", "product", "quantity"]
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,60}$")


def snake(s: str) -> str:
    s = re.sub(r"[^0-9a-zA-Z]+", "_", s.strip()).strip("_").lower()
    return s if s and s[0].isalpha() else f"c_{s}"


@dataclass
class Issue:
    level: str            # error | warning | info
    message: str
    rows: list[int] = field(default_factory=list)   # 1-based line numbers in the file


@dataclass
class LoadReport:
    name: str
    ok: bool
    mapping: dict[str, str]
    dimensions: list[str]
    rows_read: int = 0
    rows_loaded: int = 0
    issues: list[Issue] = field(default_factory=list)
    period: tuple[str, str] | None = None

    def to_dict(self):
        return {"name": self.name, "ok": self.ok, "mapping": self.mapping, "dimensions": self.dimensions,
                "rows_read": self.rows_read, "rows_loaded": self.rows_loaded, "period": self.period,
                "issues": [{"level": i.level, "message": i.message, "rows": i.rows[:20]} for i in self.issues]}


DATE_FORMATS = ["%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%d-%m-%Y", "%d/%m/%Y",
                "%m/%d/%Y", "%d/%m/%Y %H:%M", "%m/%d/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%m/%d/%Y %H:%M:%S", "%d.%m.%Y",
                "%Y/%m/%d", "%d-%b-%Y", "%d %b %Y", "%b %d, %Y", "%d-%b-%y"]


def infer_date_format(values: list[str]) -> str | None:
    """The one format that reads the column. Slash dates are day-first unless a value proves month-first."""
    vals = [v.strip() for v in values if v and v.strip()][:3000]
    if not vals:
        return None
    ok = []
    for f in DATE_FORMATS:
        good = 0
        for v in vals:
            try:
                datetime.strptime(v, f)
                good += 1
            except ValueError:
                pass
        if good >= len(vals) * 0.98:
            ok.append(f)
    if not ok:
        return None
    # if both day-first and month-first read everything, the data cannot tell: India's day-first wins (listed first)
    return ok[0]


def norm_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]", "", h.lower())


def parse_date(s: str) -> date | None:
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%Y/%m/%d", "%d-%b-%Y", "%d %b %Y", "%b %d, %Y",
                "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_num(s: str) -> Decimal | None:
    t = re.sub(r"[₹,\s]|Rs\.?|INR", "", s.strip())
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    if not t:
        return None
    try:
        v = Decimal(t)
    except InvalidOperation:
        return None
    return -v if neg else v


class Workspace:
    """One DuckDB file holding every dataset the user loads."""

    def __init__(self, path: str | Path):
        self.db = duckdb.connect(str(path))
        if limit := os.getenv("DETECTIVE_DB_MEMORY"):       # e.g. 200MB on a 512 MB free host
            self.db.execute(f"set memory_limit = '{int(limit.rstrip('MBmb'))}MB'")
        self.db.execute("""create table if not exists datasets (
            name varchar primary key, label varchar, dims json, fixed_table varchar, created timestamp, sample boolean,
            report json, currency varchar default 'INR')""")
        cols = [r[0] for r in self.db.execute("describe datasets").fetchall()]
        if "currency" not in cols:                       # workspaces made before currencies existed
            self.db.execute("alter table datasets add column currency varchar default 'INR'")
        if "owner" not in cols:
            self.db.execute("alter table datasets add column owner varchar")

    # ---------------------------------------------------------------- catalogue
    def datasets(self, owner: str | None = None) -> list[dict]:
        """All datasets, or (public demo) the shared samples plus this visitor's own."""
        import json
        where = "where sample or owner = ? " if owner is not None else ""
        rows = self.db.execute("select name, label, dims, fixed_table, created, sample, coalesce(currency, 'INR') "
                               f"from datasets {where}order by created", [owner] if owner is not None else []).fetchall()
        out = []
        for n, label, dims, ft, created, sample, cur in rows:
            lo, hi, cnt = self.db.execute(f"select min(order_date), max(order_date), count(*) from {n}").fetchone()
            out.append({"name": n, "label": label, "dimensions": json.loads(dims), "fixed_costs": ft, "sample": sample,
                        "first_date": str(lo), "last_date": str(hi), "rows": cnt, "created": created.isoformat(),
                        "currency": cur})
        return out

    def owner_of(self, name: str) -> tuple[bool, str] | None:
        r = self.db.execute("select sample, coalesce(owner, '') from datasets where name = ?", [name]).fetchone()
        return None if r is None else (bool(r[0]), r[1])

    def purge(self, hours: float) -> list[str]:
        """Delete uploaded (non-sample) datasets older than `hours`."""
        from datetime import timedelta
        old = [r[0] for r in self.db.execute("select name from datasets where not sample and created < now() - ?",
                                              [timedelta(hours=hours)]).fetchall()]
        for n in old:
            self.delete(n)
        return old

    def info(self, name: str) -> dict:
        d = next((x for x in self.datasets() if x["name"] == name), None)
        if not d:
            raise KeyError(name)
        return d

    def dims(self, name: str) -> list[str]:
        return self.info(name)["dimensions"]

    def currency(self, name: str) -> str:
        return self.info(name)["currency"]

    def fixed_table(self, name: str) -> str | None:
        return self.info(name)["fixed_costs"]

    def columns(self, table: str) -> list[str]:
        return [r[0] for r in self.db.execute(f"describe {self._t(table)}").fetchall()]

    def _t(self, name: str) -> str:
        if not NAME_RE.match(name):
            raise ValueError("bad table name")
        return name

    # ---------------------------------------------------------------- loading
    def load_csv(self, name: str, path: str | Path, label: str | None = None, sample: bool = False,
                 currency: str = "INR", owner: str | None = None) -> LoadReport:
        name = snake(name)[:40]
        if owner:
            name = f"u{owner[:10]}_{name}"[:60]          # visitors in the public demo never share table names
        # Stream the file instead of holding it in memory: free hosting gives a demo about 512 MB.
        encoding = "utf-8-sig"
        try:
            with open(path, encoding=encoding) as fh:
                while fh.read(1 << 20):
                    pass
        except UnicodeDecodeError:
            encoding = "cp1252"
        fh = open(path, encoding=encoding, errors="replace", newline="")
        try:
            return self._load_rows(fh, name, label, sample, currency, owner)
        finally:
            fh.close()

    def _load_rows(self, fh, name, label, sample, currency, owner) -> LoadReport:
        head = fh.read(4096)
        fh.seek(0)
        try:
            dialect = csv.Sniffer().sniff(head, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        reader = csv.reader(fh, dialect)
        header = next(reader, [])
        rep = LoadReport(name, False, {}, [])
        lookup = {norm_header(h): h for h in header}
        for std, names in STANDARD.items():
            for n in names:
                hit = lookup.get(norm_header(n))
                if hit and hit not in rep.mapping.values():
                    rep.mapping[std] = hit
                    break
        has_price = "unit_price" in rep.mapping or "revenue" in rep.mapping
        missing = [r for r in REQUIRED if r not in rep.mapping] + ([] if has_price else ["unit_price or revenue"])
        if missing:
            rep.issues.append(Issue("error", f"Could not find a column for: {', '.join(missing)}. Rename the column "
                                    f"headers (for example 'order_date', 'product', 'quantity', 'unit_price') and upload again."))
            return rep
        mapped = set(rep.mapping.values())
        dim_src = [h for h in header if h not in mapped and h.strip()]
        dims = []
        for h in dim_src:
            s = snake(h)
            while s in dims or s in STANDARD:
                s += "_"
            dims.append(s)
        idx = {h: i for i, h in enumerate(header)}
        first = list(itertools.islice(reader, 3000))
        rows_all = itertools.chain(first, reader)
        di = idx[rep.mapping["order_date"]]
        date_fmt = infer_date_format([r[di] for r in first if len(r) > di])
        if date_fmt in ("%d/%m/%Y", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S"):
            rep.issues.append(Issue("info", "Dates are read as day/month/year. If they are month/day/year, change the file."))
        bad_date, blank, negative, bad_num, loss, nonsale = [], [], [], [], [], []
        seen: set[bytes] = set()
        dup = []
        loaded = 0
        cols = ["order_id", "order_date", "customer_id", "product", "quantity", "unit_price", "unit_cost"] + dims
        tmp = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="")
        w = csv.writer(tmp)
        w.writerow(cols)
        numeric_dims = {d: True for d in dims}
        for ln, row in enumerate(rows_all, start=2):
            if not any(c.strip() for c in row):
                continue
            rep.rows_read += 1
            row = row + [""] * (len(header) - len(row))
            def get(k, row=row):
                return row[idx[rep.mapping[k]]] if k in rep.mapping else ""
            raw_d = get("order_date").strip()
            d = None
            if date_fmt:
                try:
                    d = datetime.strptime(raw_d, date_fmt).date()
                except ValueError:
                    d = None
            d = d or parse_date(raw_d)
            if not d:
                bad_date.append(ln)
                continue
            prod = get("product").strip()
            if not prod:
                blank.append(ln)
                continue
            q = parse_num(get("quantity"))
            if q is None or q == 0:
                bad_num.append(ln)
                continue
            if "unit_price" in rep.mapping:
                p = parse_num(get("unit_price"))
            else:
                r = parse_num(get("revenue"))
                p = r / q if r is not None else None
            if "unit_cost" in rep.mapping:
                c = parse_num(get("unit_cost"))
            elif "total_cost" in rep.mapping:
                tc = parse_num(get("total_cost"))
                c = tc / q if tc is not None else None
            else:
                c = Decimal(0)
            if p is None or c is None:
                bad_num.append(ln)
                continue
            if p <= 0:
                nonsale.append(ln)            # adjustments, free samples, write-offs: not sales
                continue
            if q < 0:
                negative.append(ln)
            if c > p:
                loss.append(ln)
            key = hashlib.blake2b("\x1f".join(row).encode(), digest_size=16).digest()
            if key in seen:
                dup.append(ln)
            seen.add(key)
            extra = [row[idx[h]].strip() for h in dim_src]
            for dname, v in zip(dims, extra, strict=True):
                if v and parse_num(v) is None:
                    numeric_dims[dname] = False
            loaded += 1
            w.writerow([get("order_id").strip() or f"L{ln}", d.isoformat(), get("customer_id").strip() or "(unknown)",
                        prod, str(q), str(p.quantize(Decimal("0.0001"))), str(c.quantize(Decimal("0.0001")))] + extra)
        if bad_date:
            rep.issues.append(Issue("warning", f"{len(bad_date)} row(s) have a date that could not be read and were left out.", bad_date))
        if blank:
            rep.issues.append(Issue("warning", f"{len(blank)} row(s) have an empty product and were left out.", blank))
        if bad_num:
            rep.issues.append(Issue("warning", f"{len(bad_num)} row(s) have a missing or zero quantity, price or cost and were left out.", bad_num))
        if nonsale:
            rep.issues.append(Issue("info", f"{len(nonsale)} row(s) have a zero or negative price (adjustments, free items, "
                                    "write-offs) and were left out of sales.", nonsale))
        if negative:
            rep.issues.append(Issue("info", f"{len(negative)} row(s) have a negative quantity. They are kept and treated as returns.", negative))
        if dup:
            rep.issues.append(Issue("warning", f"{len(dup)} row(s) are exact duplicates of an earlier row. They are kept; remove them "
                                    "from the file if they were entered twice.", dup))
        if loss:
            rep.issues.append(Issue("info", f"{len(loss)} row(s) sell below cost.", loss))
        if "unit_cost" not in rep.mapping and "total_cost" not in rep.mapping:
            rep.issues.append(Issue("warning", "No cost column was found, so cost is taken as zero and contribution equals revenue."))
        tmp.close()
        del seen
        if not loaded:
            Path(tmp.name).unlink()
            rep.issues.append(Issue("error", "No usable rows were found."))
            return rep
        # numeric extra columns are measures, not dimensions: keep them out of the dimension list
        dim_keep = [d for d in dims if not numeric_dims[d]]
        types = {"order_id": "VARCHAR", "order_date": "DATE", "customer_id": "VARCHAR", "product": "VARCHAR",
                 "quantity": "DECIMAL(18,4)", "unit_price": "DECIMAL(18,4)", "unit_cost": "DECIMAL(18,4)"}
        types.update({d: "VARCHAR" for d in dims})
        self.db.execute(f"drop table if exists {name}")
        self.db.execute(f"create table {name} as select * from read_csv(?, header=true, columns=?)", [tmp.name, types])
        Path(tmp.name).unlink()
        import json
        dim_all = ["product"] + (["customer_id"] if "customer_id" in rep.mapping else []) + dim_keep
        self.db.execute("insert or replace into datasets (name, label, dims, fixed_table, created, sample, report, currency, owner) "
                        "values (?, ?, ?, ?, now(), ?, ?, ?, ?)",
                        [name, label or name, json.dumps(dim_all), None, sample, json.dumps(rep.to_dict()), currency, owner])
        rep.ok, rep.dimensions, rep.rows_loaded = True, dim_all, loaded
        rep.period = tuple(str(x) for x in self.db.execute(f"select min(order_date), max(order_date) from {name}").fetchone())
        return rep

    def load_fixed(self, dataset: str, path: str | Path) -> int:
        """Monthly fixed costs: columns month, cost_head, amount."""
        t = f"{self._t(dataset)}_fixed"
        self.db.execute(f"drop table if exists {t}")
        self.db.execute(f"create table {t} as select cast(month as date) as month, cast(cost_head as varchar) as cost_head, "
                        f"cast(amount as decimal(18,4)) as amount from read_csv(?, header=true)", [str(path)])
        self.db.execute("update datasets set fixed_table = ? where name = ?", [t, dataset])
        return self.db.execute(f"select count(*) from {t}").fetchone()[0]

    def load_sample(self, folder: str | Path) -> None:
        folder = Path(folder)
        self.load_csv("sales", folder / "kestrel_sales.csv", "Kestrel Home Appliances", sample=True)
        self.load_fixed("sales", folder / "kestrel_fixed_costs.csv")

    def delete(self, name: str) -> None:
        t = self._t(name)
        self.db.execute(f"drop table if exists {t}")
        self.db.execute(f"drop table if exists {t}_fixed")
        self.db.execute("delete from datasets where name = ?", [t])

    # ---------------------------------------------------------------- evidence
    def records(self, table: str, flt: dict, limit: int = 200, offset: int = 0) -> dict:
        """The order lines behind a number. flt: {column: value, '_from': date, '_to': date}."""
        t = self._t(table)
        cols = set(self.columns(t))
        where, args = [], []
        for k, v in flt.items():
            if k == "_from":
                where.append("order_date >= ?")
            elif k == "_to":
                where.append("order_date <= ?")
            elif k in cols:
                where.append(f'"{k}" = ?')
            else:
                raise ValueError(f"unknown column {k}")
            args.append(v)
        w = (" where " + " and ".join(where)) if where else ""
        total = self.db.execute(f"select count(*), sum(quantity * unit_price), sum(quantity * (unit_price - unit_cost)) from {t}{w}", args).fetchone()
        cur = self.db.execute(f"select * from {t}{w} order by order_date, order_id limit ? offset ?", args + [limit, offset])
        names = [d[0] for d in cur.description]
        return {"columns": names, "rows": [dict(zip(names, r, strict=True)) for r in cur.fetchall()],
                "count": total[0], "revenue": total[1], "contribution": total[2]}
