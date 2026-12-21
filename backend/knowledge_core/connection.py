"""Knowledge Core connection boundary for SQLite (PostgreSQL support is optional)."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

try:
    import psycopg2
    from psycopg2.extras import Json, RealDictCursor
    PSYCOPG2_AVAILABLE = True
except ImportError:  # pragma: no cover - optional dependency
    psycopg2 = None
    RealDictCursor = object  # type: ignore[assignment,misc]
    PSYCOPG2_AVAILABLE = False

    class Json:  # type: ignore[no-redef]
        def __init__(self, adapted: Any) -> None:
            self.adapted = adapted


def is_sqlite(dsn: str) -> bool:
    return dsn.startswith("sqlite:///")


def sqlite_path(dsn: str) -> Path:
    if not is_sqlite(dsn):
        raise ValueError("SQLite URL required")
    path = Path(dsn.removeprefix("sqlite:///"))
    if not path.is_absolute():
        raise ValueError("Knowledge SQLite URL requires an absolute path")
    return path


def _sql(sql: str, params: tuple[Any, ...]) -> tuple[str, tuple[Any, ...]]:
    sql = re.sub(r"\boke\.", "oke_", sql)
    sql = re.sub(r"\bFOR UPDATE(?: OF \w+)?\b|\bFOR SHARE\b", "", sql, flags=re.I)
    sql = re.sub(r"\bILIKE\b", "LIKE", sql, flags=re.I)
    sql = re.sub(r"\bleft\(([^,()]+),\s*(\d+)\)", r"substr(\1, 1, \2)", sql, flags=re.I)
    sql = re.sub(r"\bnow\(\)", "CURRENT_TIMESTAMP", sql, flags=re.I)
    sql = re.sub(r"::jsonb\b", "", sql, flags=re.I)
    sql = re.sub(
        r"to_tsvector\('simple',\s*([\w.]+)\)\s*@@\s*plainto_tsquery\('simple',\s*%s\)",
        r"\1 LIKE '%' || %s || '%'", sql, flags=re.I,
    )
    values = list(params)
    if "= ANY(%s)" in sql:
        members = values.pop()
        if not isinstance(members, (list, tuple)):
            raise TypeError("ANY parameter must be a sequence")
        sql = sql.replace("= ANY(%s)", "IN (" + ", ".join("%s" for _ in members) + ")" if members else "IN (NULL)")
        values.extend(members)
    sql = sql.replace("%s", "?")
    return sql, tuple(json.dumps(v.adapted) if isinstance(v, Json) else int(v) if isinstance(v, bool) else v for v in values)


class SQLiteCursor:
    def __init__(self, conn: sqlite3.Connection, *, mapping: bool) -> None:
        self._cursor = conn.cursor()
        self._mapping = mapping

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self) -> None:
        self._cursor.close()

    @property
    def rowcount(self) -> int:
        return self._cursor.rowcount

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        statement, values = _sql(sql, params)
        self._cursor.execute(statement, values)

    def _row(self, row):
        if row is None:
            return None
        if not self._mapping:
            return tuple(row)
        result = dict(row)
        for key in ("metadata",):
            if key in result and isinstance(result[key], str):
                result[key] = json.loads(result[key])
        if "bidirectional" in result:
            result["bidirectional"] = bool(result["bidirectional"])
        return result

    def fetchone(self):
        return self._row(self._cursor.fetchone())

    def fetchall(self):
        return [self._row(row) for row in self._cursor.fetchall()]


class SQLiteConnection:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, timeout=15, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("PRAGMA busy_timeout=15000")
        self._conn.execute("PRAGMA journal_mode=WAL")

    def __enter__(self):
        self._conn.execute("BEGIN IMMEDIATE")
        return self

    def __exit__(self, exc_type, *_):
        if exc_type is None:
            self._conn.commit()
        else:
            self._conn.rollback()

    def cursor(self, cursor_factory=None) -> SQLiteCursor:
        return SQLiteCursor(self._conn, mapping=cursor_factory is not None)

    def close(self) -> None:
        self._conn.close()


def connect(dsn: str):
    if is_sqlite(dsn):
        return SQLiteConnection(sqlite_path(dsn))
    if not PSYCOPG2_AVAILABLE:
        raise RuntimeError("PostgreSQL support requires psycopg2-binary. Install with: pip install 'oros[postgres]'")
    return psycopg2.connect(dsn)
