"""Filesystem and PostgreSQL reconciliation after a write publishes before commit."""

from __future__ import annotations

import os
from contextlib import closing
from pathlib import Path

import psycopg2
import pytest

from backend.knowledge_core import KnowledgeCore, VaultIndex
from backend.knowledge_core.vault_write import publish


@pytest.fixture(scope="module")
def core():
    dsn = os.getenv("OROS_TEST_PG_DSN", "")
    if "dbname=oros_oke_f1" not in dsn:
        pytest.skip("isolated OKE PostgreSQL required")
    service = KnowledgeCore(dsn)
    service.migrate()
    return service


def test_scan_completes_published_journal_and_detects_old_inode_edit(core, tmp_path):
    root = tmp_path / "vault"
    root.mkdir()
    note = root / "note.md"
    note.write_text("original", encoding="utf-8")
    index = VaultIndex(core, backup_root=tmp_path / "backups")
    vault = index.register(root)
    index.scan(vault["id"])
    old_hash = index.list_files(vault["id"])[0]["content_hash"]
    result = publish(note, b"oros", expected_hash=old_hash, backup_root=tmp_path / "backups")
    assert Path(result["journal_path"]).is_file()
    assert Path(result["backup_path"]).read_bytes() == b"original"
    index.scan(vault["id"])
    row = index.list_files(vault["id"])[0]
    assert row["content_hash"] == result["hash"]
    assert row["sync_state"] == "indexed"
    assert '"state": "completed"' in Path(result["journal_path"]).read_text()
    assert Path(result["published_copy"]).read_bytes() == b"oros"
    with closing(psycopg2.connect(core.dsn)) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM oke.vault_write_history WHERE id = %s", (result["edit_id"],))
            assert cur.fetchone()[0] == 1
    Path(result["backup_path"]).write_bytes(b"external late edit")
    index.scan(vault["id"])
    assert index.list_files(vault["id"])[0]["sync_state"] == "conflict"
    assert note.read_bytes() == b"oros"
    assert Path(result["backup_path"]).read_bytes() == b"external late edit"
