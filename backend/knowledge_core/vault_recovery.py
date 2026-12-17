"""Reconcile durable vault write journals with the PostgreSQL index."""

from __future__ import annotations

from .connection import connect

import json
import os
from contextlib import closing
from pathlib import Path

import psycopg2

from .vault_write import complete, file_hash, file_lock, recover_pending


def reconcile_vault_writes(dsn: str, vault_id: str) -> dict[str, int]:
    result = {"completed": 0, "conflict": 0, "recovered": 0}
    with closing(connect(dsn)) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT v.root_path, f.relative_path, f.entity_id FROM oke.vault_files f
                JOIN oke.vaults v ON v.id = f.vault_id
                WHERE f.vault_id = %s
            """, (vault_id,))
            rows = cur.fetchall()
    for raw_root, relative_path, entity_id in rows:
        root = Path(raw_root).resolve()
        target = root / relative_path
        if not target.parent.resolve().is_relative_to(root):
            continue
        journal_dir = target.parent / ".oros-write-journal"
        if not journal_dir.is_dir():
            continue
        with file_lock(target):
            recover_pending(target, journal_dir)
            for journal in journal_dir.glob("*.json"):
                try:
                    data = json.loads(journal.read_text(encoding="utf-8"))
                    if data.get("target") != str(target):
                        continue
                    expected_hash, new_hash = data["expected_hash"], data["new_hash"]
                    backup, staged = Path(data["backup"]), Path(data["staged"])
                except (OSError, ValueError, KeyError, TypeError):
                    continue
                state = data.get("state")
                if state in {"published", "recovered_published"} and target.is_file() and file_hash(target) == new_hash:
                    published_copy = backup.with_name(f"{data['id']}.new.md")
                    if not published_copy.exists() and staged.is_file() and file_hash(staged) == new_hash:
                        os.link(staged, published_copy)
                    if not backup.is_file() or not published_copy.is_file():
                        state = "conflict"
                    else:
                        stat = target.stat()
                        with closing(connect(dsn)) as conn:
                            with conn:
                                with conn.cursor() as cur:
                                    cur.execute("""
                                        UPDATE oke.vault_files SET content_hash = %s, size_bytes = %s,
                                            mtime_ns = %s, device = %s, inode = %s,
                                            sync_state = 'indexed', indexed_at = now()
                                        WHERE vault_id = %s AND relative_path = %s
                                    """, (new_hash, stat.st_size, stat.st_mtime_ns, stat.st_dev,
                                          stat.st_ino, vault_id, relative_path))
                                    cur.execute("""
                                        INSERT INTO oke.vault_write_history
                                            (id, vault_id, relative_path, entity_id,
                                             previous_hash, new_hash, backup_path)
                                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                                        ON CONFLICT (id) DO NOTHING
                                    """, (data["id"], vault_id, relative_path, entity_id,
                                          expected_hash, new_hash, str(backup)))
                        complete(str(journal))
                        result["completed"] += 1
                        state = "completed"
                if state == "completed" and backup.is_file() and file_hash(backup) != expected_hash:
                    state = "conflict"
                if state in {"conflict", "recovered"}:
                    with closing(connect(dsn)) as conn:
                        with conn:
                            with conn.cursor() as cur:
                                cur.execute("""
                                    UPDATE oke.vault_files SET sync_state = 'conflict'
                                    WHERE vault_id = %s AND relative_path = %s
                                """, (vault_id, relative_path))
                    result["conflict"] += 1
                    if state == "recovered":
                        result["recovered"] += 1
    return result
