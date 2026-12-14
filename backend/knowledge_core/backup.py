"""Non-destructive SQLite backup and restore checks before any OKE cutover."""

from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from pathlib import Path


def _read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.resolve(strict=True)}?mode=ro", uri=True)


def _snapshot(conn: sqlite3.Connection) -> dict[str, int]:
    if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise ValueError("SQLite integrity check failed")
    tables = [row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )]
    # Names come only from SQLite's own schema and are quoted before interpolation.
    return {
        table: conn.execute(f'SELECT COUNT(*) FROM "{table.replace(chr(34), chr(34) * 2)}"').fetchone()[0]
        for table in tables
    }


def backup_and_verify(source: Path, destination: Path) -> dict[str, int]:
    """Create an exclusive backup and verify a second restore copy by table counts."""
    source = Path(source).resolve(strict=True)
    destination = Path(destination).resolve()
    if source == destination:
        raise ValueError("backup destination must differ from source")
    if destination.exists():
        raise FileExistsError(destination)
    restore = destination.with_name(destination.name + ".restore-check")
    if restore.exists():
        raise FileExistsError(restore)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
    os.close(fd)
    verified = False
    try:
        with closing(_read_only(source)) as original, closing(sqlite3.connect(destination)) as backup:
            original.backup(backup)
        fd = os.open(restore, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        os.close(fd)
        with closing(_read_only(destination)) as backup, closing(sqlite3.connect(restore)) as restored:
            backup.backup(restored)
        with closing(_read_only(source)) as original, closing(_read_only(destination)) as backup, closing(_read_only(restore)) as restored:
            source_snapshot = _snapshot(original)
            if source_snapshot != _snapshot(backup) or source_snapshot != _snapshot(restored):
                raise ValueError("SQLite backup/restore row counts differ")
            verified = True
            return source_snapshot
    finally:
        restore.unlink(missing_ok=True)
        if not verified:
            destination.unlink(missing_ok=True)
