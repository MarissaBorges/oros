"""SQLite database connection manager (WAL mode) and versioned migration runner."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator, Sequence


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class Migration:
    """Single idempotent SQLite schema migration."""

    version: int
    name: str
    apply: Callable[[sqlite3.Connection], None]


class SQLiteDatabase:
    """Thread-safe connection factory enforcing WAL mode and foreign keys."""

    def __init__(self, db_path: Path, *, timeout: float = 15.0) -> None:
        self.db_path = Path(db_path)
        self.timeout = timeout
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _open_connection(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=self.timeout, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=15000")
        return conn

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = self._open_connection()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self._open_connection()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def ping(self) -> bool:
        try:
            with self.connect() as conn:
                row = conn.execute("SELECT 1").fetchone()
                return bool(row and row[0] == 1)
        except sqlite3.Error:
            return False


class MigrationRunner:
    """Tracks and applies ordered SQLite schema migrations."""

    def __init__(self, db: SQLiteDatabase, migrations: Sequence[Migration]) -> None:
        self.db = db
        self.migrations = sorted(migrations, key=lambda m: m.version)

    @staticmethod
    def ensure_migrations_table(conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )

    def applied_versions(self) -> list[int]:
        with self.db.transaction() as conn:
            self.ensure_migrations_table(conn)
            rows = conn.execute(
                "SELECT version FROM schema_migrations ORDER BY version ASC"
            ).fetchall()
            return [int(row["version"]) for row in rows]

    def apply_pending(self) -> list[int]:
        applied_now: list[int] = []
        with self.db.transaction() as conn:
            self.ensure_migrations_table(conn)
            existing = {
                int(row["version"])
                for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }
            for migration in self.migrations:
                if migration.version in existing:
                    continue
                migration.apply(conn)
                conn.execute(
                    "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                    (migration.version, migration.name, _utc_iso()),
                )
                applied_now.append(migration.version)
        return applied_now
