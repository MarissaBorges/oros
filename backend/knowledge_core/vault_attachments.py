"""Read-only Obsidian attachment reference resolution for registered vaults."""

from __future__ import annotations

from .connection import connect

import posixpath
import re
from contextlib import closing
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

import psycopg2
from psycopg2.extras import RealDictCursor

from .vault_index import ATTACHMENT_SUFFIXES


_WIKI = re.compile(r"!\[\[([^\]]+)\]\]")
_MARKDOWN = re.compile(r"!?\[[^\]]*\]\((<[^>]+>|[^)]+)\)")


def attachment_refs(markdown: str) -> set[str]:
    refs = {match.split("|", 1)[0].strip() for match in _WIKI.findall(markdown)}
    refs.update(match.strip().strip("<>").split(' "', 1)[0] for match in _MARKDOWN.findall(markdown))
    return {ref for ref in refs if PurePosixPath(unquote(ref).split("#", 1)[0]).suffix.lower() in ATTACHMENT_SUFFIXES}


def resolve_ref(note_path: str, raw_ref: str, assets: dict[str, str]) -> tuple[str, str | None]:
    ref = unquote(raw_ref).split("#", 1)[0].replace("\\", "/").strip()
    if not ref or ref.startswith(("/", "~")) or ":" in ref or "\x00" in ref:
        return "invalid", None
    candidates = []
    for candidate in (ref, posixpath.join(posixpath.dirname(note_path), ref)):
        normal = posixpath.normpath(candidate)
        if normal == ".." or normal.startswith("../") or normal.startswith("/"):
            continue
        if normal in assets and normal not in candidates:
            candidates.append(normal)
    if not candidates and "/" not in ref:
        candidates = [path for path in assets if posixpath.basename(path) == ref]
    if len(candidates) == 1:
        return "resolved", assets[candidates[0]]
    if len(candidates) > 1:
        return "ambiguous", None
    if posixpath.normpath(posixpath.join(posixpath.dirname(note_path), ref)).startswith("../"):
        return "invalid", None
    return "missing", None


class VaultAttachments:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    def _inventory(self, cur, vault_id: str) -> tuple[Path, dict[str, str]]:
        cur.execute("SELECT root_path FROM oke.vaults WHERE id = %s", (vault_id,))
        row = cur.fetchone()
        if row is None:
            raise LookupError("vault is not registered")
        root = Path(row["root_path"]).resolve(strict=True)
        cur.execute("""
            SELECT f.relative_path, f.entity_id FROM oke.vault_files f
            JOIN oke.entities e ON e.id = f.entity_id
            WHERE f.vault_id = %s AND e.entity_type = 'vault_attachment'
                AND f.sync_state <> 'missing' AND e.deleted_at IS NULL
        """, (vault_id,))
        return root, {row["relative_path"]: str(row["entity_id"]) for row in cur.fetchall()}

    def refresh_note(self, vault_id: str, relative_path: str) -> int:
        with closing(connect(self.dsn)) as conn:
            with conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    root, assets = self._inventory(cur, vault_id)
                    cur.execute("""
                        SELECT f.entity_id FROM oke.vault_files f JOIN oke.entities e ON e.id = f.entity_id
                        WHERE f.vault_id = %s AND f.relative_path = %s
                          AND e.entity_type = 'vault_note' AND f.sync_state <> 'missing'
                    """, (vault_id, relative_path))
                    row = cur.fetchone()
                    if row is None:
                        return 0
                    path = root / relative_path
                    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
                        raise PermissionError("unsafe vault note path")
                    if path.stat().st_size > 5 * 1024 * 1024:
                        raise ValueError("vault note exceeds reference parser limit")
                    refs = attachment_refs(path.read_text(encoding="utf-8", errors="replace"))
                    cur.execute("DELETE FROM oke.vault_attachment_refs WHERE source_entity_id = %s", (row["entity_id"],))
                    for ref in sorted(refs):
                        status, target = resolve_ref(relative_path, ref, assets)
                        cur.execute("""
                            INSERT INTO oke.vault_attachment_refs
                                (source_entity_id, raw_ref, target_entity_id, status)
                            VALUES (%s, %s, %s, %s)
                        """, (row["entity_id"], ref, target, status))
                    return len(refs)

    def refresh_existing(self, vault_id: str) -> int:
        """Re-resolve stored references after attachment changes, without rereading notes."""
        with closing(connect(self.dsn)) as conn:
            with conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    _, assets = self._inventory(cur, vault_id)
                    cur.execute("""
                        SELECT r.source_entity_id, r.raw_ref, f.relative_path
                        FROM oke.vault_attachment_refs r
                        JOIN oke.vault_files f ON f.entity_id = r.source_entity_id
                        WHERE f.vault_id = %s
                    """, (vault_id,))
                    refs = list(cur.fetchall())
                    for ref in refs:
                        status, target = resolve_ref(ref["relative_path"], ref["raw_ref"], assets)
                        cur.execute("""
                            UPDATE oke.vault_attachment_refs SET target_entity_id = %s,
                                status = %s, updated_at = now()
                            WHERE source_entity_id = %s AND raw_ref = %s
                        """, (target, status,
                              ref["source_entity_id"], ref["raw_ref"]))
                    return len(refs)

    def list_refs(self, entity_id: str) -> list[dict]:
        with closing(connect(self.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT raw_ref, target_entity_id, status FROM oke.vault_attachment_refs
                    WHERE source_entity_id = %s ORDER BY raw_ref
                """, (entity_id,))
                return [dict(row) for row in cur.fetchall()]
