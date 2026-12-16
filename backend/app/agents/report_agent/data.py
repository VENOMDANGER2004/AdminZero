"""The Report Agent's data: a read-only SQLite copy of the merchant CSVs, and a guarded query runner.

Every query, whether from a saved report or written by the LLM, goes through `ReportStore.query`:

1. Text checks: one statement, SELECT or WITH only, no 'now' (the data has a fixed end date).
2. The database file is opened read-only (`mode=ro`) with `PRAGMA query_only`.
3. An SQLite authorizer allows only SELECT, reads of the two report tables and a list of
   plain functions. PRAGMA, ATTACH, writes and the schema tables are refused by SQLite itself.
4. A progress handler stops any query that runs longer than the time limit.
5. At most `MAX_ROWS` rows are returned.

Owner names and emails are not loaded into the reporting database at all.
"""

from __future__ import annotations

import csv
import os
import re
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

MAX_ROWS = 200
QUERY_TIMEOUT_S = 2.0

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[3] / "data"

# Columns loaded into the reporting database. Contact details (owner_name, owner_email) are left out.
_MERCHANT_COLUMNS = {
    "merchant_id": "TEXT PRIMARY KEY",
    "business_name": "TEXT",
    "category": "TEXT",
    "city": "TEXT",
    "plan": "TEXT",
    "onboarded_on": "TEXT",
    "account_manager": "TEXT",
    "loyalty_program": "INTEGER",
    "sms_campaigns": "INTEGER",
    "whatsapp_campaigns": "INTEGER",
    "feedback_forms": "INTEGER",
    "online_store": "INTEGER",
    "last_active_on": "TEXT",
}
_METRIC_COLUMNS = {
    "merchant_id": "TEXT",
    "date": "TEXT",
    "orders": "INTEGER",
    "gmv": "REAL",
    "new_customers": "INTEGER",
    "repeat_customers": "INTEGER",
    "campaigns_sent": "INTEGER",
}
TABLES = {"merchants": _MERCHANT_COLUMNS, "daily_metrics": _METRIC_COLUMNS}

ALLOWED_FUNCTIONS = {
    "abs", "avg", "cast", "coalesce", "count", "date", "group_concat", "ifnull", "iif", "instr", "julianday",
    "length", "lower", "max", "min", "nullif", "printf", "replace", "round", "strftime", "substr", "substring",
    "sum", "total", "trim", "upper", "like", "glob",
}

_SQLITE_RECURSIVE = getattr(sqlite3, "SQLITE_RECURSIVE", 33)


class QueryError(ValueError):
    """The query was refused by the guard or failed in SQLite. The message is safe to show and to give the LLM."""


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool = False


@dataclass
class DataInfo:
    start: date
    end: date
    merchants: int
    metric_rows: int
    categories: list[str] = field(default_factory=list)
    cities: list[str] = field(default_factory=list)
    plans: list[str] = field(default_factory=list)
    managers: list[str] = field(default_factory=list)


def _convert(value: str, sql_type: str) -> Any:
    if sql_type.startswith("INTEGER"):
        return int(value)
    if sql_type.startswith("REAL"):
        return float(value)
    return value


def build_database(db_path: str | Path, data_dir: str | Path = DEFAULT_DATA_DIR) -> None:
    """(Re)build the reporting database from merchants.csv and daily_metrics.csv."""
    db_path, data_dir = Path(db_path), Path(data_dir)
    tmp = db_path.with_name(db_path.name + ".tmp")
    tmp.unlink(missing_ok=True)
    with closing(sqlite3.connect(tmp)) as conn:
        for table, columns in TABLES.items():
            cols = ", ".join(f"{c} {t}" for c, t in columns.items())
            conn.execute(f"CREATE TABLE {table} ({cols})")
            marks = ", ".join("?" for _ in columns)
            with open(data_dir / f"{table}.csv", newline="", encoding="utf-8") as fh:
                rows = [[_convert(r[c], t) for c, t in columns.items()] for r in csv.DictReader(fh)]
            conn.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)
        conn.execute("CREATE INDEX idx_metrics_date ON daily_metrics (date)")
        conn.execute("CREATE INDEX idx_metrics_merchant_date ON daily_metrics (merchant_id, date)")
        conn.commit()
    os.replace(tmp, db_path)


def _check_text(sql: str, data_end: date) -> str:
    sql = re.sub(r"--[^\n]*", " ", sql)
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S).strip().rstrip(";").strip()
    if not sql:
        raise QueryError("The query is empty.")
    if ";" in sql:
        raise QueryError("Only one SQL statement is allowed.")
    if not re.match(r"(?is)^(select|with)\b", sql):
        raise QueryError("Only SELECT queries are allowed (a query must start with SELECT or WITH).")
    if re.search(r"(?i)'now'|\bcurrent_(date|time|timestamp)\b", sql):
        raise QueryError(f"Do not use the current date: the data ends on {data_end.isoformat()}, "
                         f"so use '{data_end.isoformat()}' as today.")
    return sql


def _authorizer(action: int, arg1: str | None, arg2: str | None, _db: str | None, _trigger: str | None) -> int:
    if action in (sqlite3.SQLITE_SELECT, _SQLITE_RECURSIVE):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ:
        return sqlite3.SQLITE_OK if arg1 in TABLES else sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_OK if (arg2 or "").lower() in ALLOWED_FUNCTIONS else sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_DENY


class ReportStore:
    def __init__(self, db_path: str | Path, data_dir: str | Path = DEFAULT_DATA_DIR, rebuild: bool = True) -> None:
        self.db_path = Path(db_path).resolve()
        if rebuild or not self.db_path.exists():
            build_database(self.db_path, data_dir)
        self.info = self._load_info()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(f"{self.db_path.as_uri()}?mode=ro", uri=True, check_same_thread=False)
        conn.execute("PRAGMA query_only = ON")
        return conn

    def _load_info(self) -> DataInfo:
        with closing(self._connect()) as conn:
            start, end, rows = conn.execute("SELECT MIN(date), MAX(date), COUNT(*) FROM daily_metrics").fetchone()

            def distinct(col: str) -> list[str]:
                return [r[0] for r in conn.execute(f"SELECT DISTINCT {col} FROM merchants ORDER BY {col}")]

            return DataInfo(
                start=date.fromisoformat(start), end=date.fromisoformat(end),
                merchants=conn.execute("SELECT COUNT(*) FROM merchants").fetchone()[0], metric_rows=rows,
                categories=distinct("category"), cities=distinct("city"), plans=distinct("plan"),
                managers=distinct("account_manager"),
            )

    def query(self, sql: str, params: dict[str, Any] | None = None,
              max_rows: int = MAX_ROWS, timeout_s: float = QUERY_TIMEOUT_S) -> QueryResult:
        sql = _check_text(sql, self.info.end)
        with closing(self._connect()) as conn:
            conn.set_authorizer(_authorizer)
            deadline = time.monotonic() + timeout_s
            conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 20_000)
            try:
                cur = conn.execute(sql, params or {})
                rows = cur.fetchmany(max_rows + 1)
            except sqlite3.DatabaseError as exc:
                msg = str(exc)
                if "interrupted" in msg:
                    raise QueryError(f"The query took longer than {timeout_s:g} seconds and was stopped.") from None
                if "not authorized" in msg or "prohibited" in msg:
                    raise QueryError("The query uses something that is not allowed: only reads of the "
                                     "merchants and daily_metrics tables and plain SQL functions are permitted.") from None
                raise QueryError(f"SQLite error: {msg}") from None
            except sqlite3.Warning as exc:  # e.g. more than one statement
                raise QueryError(f"SQLite refused the query: {exc}") from None
            columns = [d[0] for d in cur.description or []]
        return QueryResult(columns=columns, rows=[list(r) for r in rows[:max_rows]], truncated=len(rows) > max_rows)

    def schema_text(self) -> str:
        i = self.info
        return f"""Table merchants: one row per merchant ({i.merchants} rows).
  merchant_id TEXT (e.g. M0001), business_name TEXT,
  category TEXT (one of: {", ".join(i.categories)}),
  city TEXT (one of: {", ".join(i.cities)}),
  plan TEXT (one of: {", ".join(i.plans)}),
  onboarded_on TEXT date YYYY-MM-DD, account_manager TEXT,
  loyalty_program, sms_campaigns, whatsapp_campaigns, feedback_forms, online_store: INTEGER 1 if the merchant uses the feature, else 0,
  last_active_on TEXT date of the merchant's last day with orders.

Table daily_metrics: one row per merchant per day ({i.metric_rows} rows, {i.start.isoformat()} to {i.end.isoformat()}).
  merchant_id TEXT (joins merchants.merchant_id), date TEXT YYYY-MM-DD,
  orders INTEGER, gmv REAL (gross merchandise value in rupees), new_customers INTEGER,
  repeat_customers INTEGER, campaigns_sent INTEGER (campaigns the merchant sent that day)."""
