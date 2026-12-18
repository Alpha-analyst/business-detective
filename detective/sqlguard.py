"""Only one read-only SELECT over the user's own tables gets through."""
from __future__ import annotations

import re

import duckdb


class UnsafeSQL(ValueError):
    pass


BANNED = re.compile(r"\b(read_\w+|glob|sniff_csv|parquet_\w+|csv_\w+|json_\w+|query_table|query|iceberg_\w+|delta_scan|"
                    r"getenv|current_setting|duckdb_\w+|pragma_\w+|which_secret|load|install|attach|copy|export|import|"
                    r"set|pragma|call|checkpoint|vacuum)\s*\(?", re.I)


def check_sql(sql: str, allowed_tables: set[str]) -> str:
    try:
        stmts = duckdb.extract_statements(sql)
    except duckdb.Error as e:
        raise UnsafeSQL(f"The SQL could not be read: {e}") from e
    if len(stmts) != 1:
        raise UnsafeSQL("Only one statement is allowed.")
    if stmts[0].type != duckdb.StatementType.SELECT:
        raise UnsafeSQL("Only SELECT queries are allowed.")
    body = re.sub(r"'(?:[^']|'')*'", "''", sql)          # ignore text inside quotes
    m = BANNED.search(body)
    if m:
        raise UnsafeSQL(f"'{m.group(1)}' is not allowed in questions.")
    try:
        tables = duckdb.get_table_names(sql)
    except duckdb.Error as e:
        raise UnsafeSQL(f"The SQL could not be read: {e}") from e
    bad = {t for t in tables if t.lower() not in allowed_tables}
    if bad or not tables:
        raise UnsafeSQL(f"Unknown table: {', '.join(sorted(bad)) or 'none given'}.")
    return sql.strip().rstrip(";")
