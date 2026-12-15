"""Read-only incremental inventory of an explicitly registered Obsidian vault."""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import threading
from contextlib import closing
from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg2
from psycopg2.extras import RealDictCursor

from .repository import KnowledgeCore


SKIPPED_DIRS = {".obsidian", ".git", ".trash", ".oros-backups", "node_modules", ".venv", "__pycache__"}
_WRITE_LOCK = threading.RLock()


class VaultConflict(ValueError):
    """The vault file changed since the caller last read it."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class VaultIndex:
    def __init__(self, core: KnowledgeCore, *, backup_root: Path | None = None) -> None:
        self.core = core
        self.backup_root = Path(backup_root or Path(__file__).resolve().parents[2] / "data" / "vault-backups").resolve()

    def register(self, root: Path) -> dict[str, Any]:
        root = Path(root).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise NotADirectoryError(root)
        with closing(psycopg2.connect(self.core.dsn)) as conn:
            with conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("""
                        INSERT INTO oke.vaults (id, root_path) VALUES (%s, %s)
                        ON CONFLICT (root_path) DO UPDATE SET root_path = EXCLUDED.root_path
                        RETURNING *
                    """, (str(uuid4()), str(root)))
                    return dict(cur.fetchone())

    def scan(self, vault_id: str) -> dict[str, int]:
        with closing(psycopg2.connect(self.core.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM oke.vaults WHERE id = %s", (vault_id,))
                vault = cur.fetchone()
                if vault is None:
                    raise LookupError("vault is not registered")
                root = Path(vault["root_path"]).resolve(strict=True)
                cur.execute("SELECT * FROM oke.vault_files WHERE vault_id = %s", (vault_id,))
                existing = [dict(row) for row in cur.fetchall()]
        by_path = {row["relative_path"]: row for row in existing}
        found: dict[str, tuple[Path, os.stat_result]] = {}
        for directory, dirs, filenames in os.walk(root, followlinks=False):
            dirs[:] = sorted(d for d in dirs if d not in SKIPPED_DIRS and not d.startswith(".") and not (Path(directory) / d).is_symlink())
            for name in sorted(filenames):
                if name.startswith(".") or not name.lower().endswith((".md", ".markdown")):
                    continue
                path = Path(directory) / name
                if path.is_symlink() or not path.is_file():
                    continue
                stat = path.stat()
                found[path.relative_to(root).as_posix()] = (path, stat)
        missing = {row["relative_path"]: row for row in existing if row["relative_path"] not in found}
        by_inode = {(row["device"], row["inode"]): row for row in missing.values()}
        result = {"created": 0, "changed": 0, "renamed": 0, "missing": 0, "unchanged": 0}
        for relpath, (path, stat) in found.items():
            old = by_path.get(relpath)
            rename = False
            if old is None:
                old = by_inode.pop((stat.st_dev, stat.st_ino), None)
                rename = old is not None
            if old and old["mtime_ns"] == stat.st_mtime_ns and old["size_bytes"] == stat.st_size and not rename and old["sync_state"] == "indexed":
                result["unchanged"] += 1
                continue
            digest = _sha256_file(path)
            if old is None:
                entity = self.core.register_entity(
                    entity_type="vault_note", origin_system=f"vault:{vault_id}",
                    origin_key=str(uuid4()), title=path.stem,
                    metadata={"relative_path": relpath},
                )
                entity_id = entity["id"]
                result["created"] += 1
            else:
                entity_id = old["entity_id"]
                if rename:
                    identity = self.core.get_entity(entity_id)
                    if identity is not None:
                        self.core.register_entity(
                            entity_type="vault_note", origin_system=identity["origin_system"],
                            origin_key=identity["origin_key"], title=path.stem,
                            metadata={"relative_path": relpath},
                        )
                if rename:
                    result["renamed"] += 1
                elif digest != old["content_hash"]:
                    result["changed"] += 1
                else:
                    result["unchanged"] += 1
            with closing(psycopg2.connect(self.core.dsn)) as conn:
                with conn:
                    with conn.cursor() as cur:
                        if rename:
                            cur.execute("DELETE FROM oke.vault_files WHERE vault_id = %s AND relative_path = %s", (vault_id, old["relative_path"]))
                        cur.execute("""
                            INSERT INTO oke.vault_files (vault_id, relative_path, entity_id,
                                device, inode, content_hash, size_bytes, mtime_ns, sync_state)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'indexed')
                            ON CONFLICT (vault_id, relative_path) DO UPDATE SET
                                device = EXCLUDED.device, inode = EXCLUDED.inode,
                                content_hash = EXCLUDED.content_hash,
                                size_bytes = EXCLUDED.size_bytes, mtime_ns = EXCLUDED.mtime_ns,
                                sync_state = CASE WHEN oke.vault_files.content_hash <> EXCLUDED.content_hash
                                    THEN 'changed' ELSE 'indexed' END,
                                indexed_at = now()
                        """, (vault_id, relpath, entity_id, stat.st_dev, stat.st_ino, digest, stat.st_size, stat.st_mtime_ns))
        with closing(psycopg2.connect(self.core.dsn)) as conn:
            with conn:
                with conn.cursor() as cur:
                    still_missing = {row["relative_path"] for row in by_inode.values()}
                    for relpath in still_missing:
                        cur.execute("""
                            UPDATE oke.vault_files SET sync_state = 'missing', indexed_at = now()
                            WHERE vault_id = %s AND relative_path = %s AND sync_state <> 'missing'
                        """, (vault_id, relpath))
                        result["missing"] += cur.rowcount
                    cur.execute("UPDATE oke.vaults SET last_scan_at = now() WHERE id = %s", (vault_id,))
        return result

    def list_files(self, vault_id: str) -> list[dict[str, Any]]:
        with closing(psycopg2.connect(self.core.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM oke.vault_files WHERE vault_id = %s ORDER BY relative_path", (vault_id,))
                return [dict(row) for row in cur.fetchall()]

    def _file_for_write(self, vault_id: str, relative_path: str) -> tuple[Path, dict[str, Any]]:
        with closing(psycopg2.connect(self.core.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT f.*, v.root_path FROM oke.vault_files f JOIN oke.vaults v ON v.id = f.vault_id
                    WHERE f.vault_id = %s AND f.relative_path = %s
                """, (vault_id, relative_path))
                row = cur.fetchone()
                if row is None:
                    raise FileNotFoundError("indexed vault file not found")
                root = Path(row["root_path"]).resolve(strict=True)
                candidate = root / relative_path
                if (candidate.is_symlink() or not candidate.resolve().is_relative_to(root)
                        or any(part in SKIPPED_DIRS or part.startswith(".") for part in Path(relative_path).parts)
                        or candidate.suffix.lower() not in {".md", ".markdown"}):
                    raise PermissionError("unsafe vault path")
                return candidate, dict(row)

    def _mark_conflict(self, vault_id: str, relative_path: str) -> None:
        with closing(psycopg2.connect(self.core.dsn)) as conn:
            with conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        UPDATE oke.vault_files SET sync_state = 'conflict'
                        WHERE vault_id = %s AND relative_path = %s
                    """, (vault_id, relative_path))

    def write_note(self, vault_id: str, relative_path: str, content: str, *, expected_hash: str) -> dict[str, Any]:
        """Explicit compare, backup, atomic write and post-write verification."""
        if not isinstance(content, str):
            raise TypeError("content must be text")
        with _WRITE_LOCK:
            target, indexed = self._file_for_write(vault_id, relative_path)
            if not target.is_file() or indexed["sync_state"] in {"missing", "conflict"}:
                self._mark_conflict(vault_id, relative_path)
                raise VaultConflict("vault file is missing or already conflicted")
            previous = target.read_bytes()
            previous_hash = hashlib.sha256(previous).hexdigest()
            if previous_hash != expected_hash or indexed["content_hash"] != expected_hash:
                self._mark_conflict(vault_id, relative_path)
                raise VaultConflict("vault file changed since it was indexed")
            output = content.encode("utf-8")
            new_hash = hashlib.sha256(output).hexdigest()
            if new_hash == previous_hash:
                return {"ok": True, "path": relative_path, "hash": new_hash, "changed": False}
            self.backup_root.mkdir(parents=True, exist_ok=True)
            backup_path = self.backup_root / f"{uuid4()}.md"
            fd = os.open(backup_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as backup:
                backup.write(previous)
                backup.flush()
                os.fsync(backup.fileno())
            temp_path: Path | None = None
            replaced = False
            try:
                with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".oros-write-", delete=False) as temp:
                    temp_path = Path(temp.name)
                    temp.write(output)
                    temp.flush()
                    os.fsync(temp.fileno())
                if _sha256_file(target) != expected_hash:
                    self._mark_conflict(vault_id, relative_path)
                    raise VaultConflict("vault file changed during write")
                os.replace(temp_path, target)
                replaced = True
                if _sha256_file(target) != new_hash:
                    raise IOError("vault write verification failed")
                stat = target.stat()
                edit_id = str(uuid4())
                with closing(psycopg2.connect(self.core.dsn)) as conn:
                    with conn:
                        with conn.cursor() as cur:
                            cur.execute("""
                                UPDATE oke.vault_files SET content_hash = %s, size_bytes = %s,
                                    mtime_ns = %s, device = %s, inode = %s, sync_state = 'indexed',
                                    indexed_at = now() WHERE vault_id = %s AND relative_path = %s
                            """, (new_hash, stat.st_size, stat.st_mtime_ns, stat.st_dev, stat.st_ino,
                                  vault_id, relative_path))
                            cur.execute("""
                                INSERT INTO oke.vault_write_history (id, vault_id, relative_path, entity_id,
                                    previous_hash, new_hash, backup_path)
                                VALUES (%s, %s, %s, %s, %s, %s, %s)
                            """, (edit_id, vault_id, relative_path, indexed["entity_id"],
                                  previous_hash, new_hash, str(backup_path)))
                return {"ok": True, "path": relative_path, "hash": new_hash,
                        "changed": True, "edit_id": edit_id, "backup_path": str(backup_path)}
            except BaseException:
                if replaced:
                    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".oros-restore-", delete=False) as restore:
                        restore_path = Path(restore.name)
                        with backup_path.open("rb") as backup:
                            shutil.copyfileobj(backup, restore)
                        restore.flush()
                        os.fsync(restore.fileno())
                    os.replace(restore_path, target)
                raise
            finally:
                if temp_path is not None:
                    temp_path.unlink(missing_ok=True)
