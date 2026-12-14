from __future__ import annotations

import sqlite3

import pytest

from backend.knowledge_core.backup import backup_and_verify


def test_backup_restores_schema_and_rows_without_touching_source(tmp_path):
    source = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(source) as conn:
        conn.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, value TEXT)")
        conn.execute("INSERT INTO sample (value) VALUES ('private')")
    before = source.read_bytes()
    target = tmp_path / "copy.sqlite3"
    assert backup_and_verify(source, target) == {"sample": 1}
    assert source.read_bytes() == before
    assert not (tmp_path / "copy.sqlite3.restore-check").exists()
    with pytest.raises(FileExistsError):
        backup_and_verify(source, target)
    with pytest.raises(ValueError):
        backup_and_verify(source, source)
