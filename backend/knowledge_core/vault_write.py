"""Recoverable vault publication without replacing an unexpected path occupant."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4


class PublishConflict(ValueError):
    """A concurrent writer changed or occupied the target path."""


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _record(path: Path, data: dict) -> None:
    temporary = path.with_name(f".{path.name}.{uuid4()}.tmp")
    try:
        with temporary.open("x", encoding="utf-8") as handle:
            json.dump(data, handle, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        _sync_dir(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def file_lock(target: Path, *, timeout: float = 30.0, lease_seconds: float = 60.0):
    """Process lock; expired metadata is refreshed only after flock is acquired."""
    directory = target.parent / ".oros-locks"
    directory.mkdir(mode=0o700, exist_ok=True)
    name = hashlib.sha256(str(target).encode()).hexdigest() + ".lock"
    fd = os.open(directory / name, os.O_RDWR | os.O_CREAT, 0o600)
    deadline = time.monotonic() + timeout
    try:
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("vault file lock timed out")
                time.sleep(0.05)
        os.ftruncate(fd, 0)
        os.write(fd, json.dumps({"pid": os.getpid(), "expires_at": time.time() + lease_seconds}).encode())
        os.fsync(fd)
        yield
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def recover_pending(target: Path, journal_dir: Path) -> list[dict]:
    """Restore a claimed original only if nobody else occupies its path."""
    recovered = []
    for journal in journal_dir.glob("*.json") if journal_dir.exists() else ():
        try:
            data = json.loads(journal.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if data.get("target") != str(target) or data.get("state") in {"completed", "conflict", "recovered", "recovered_published"}:
            continue
        backup = Path(data["backup"])
        staged = Path(data["staged"])
        if not target.exists() and backup.exists():
            try:
                os.link(backup, target)
                _sync_dir(target.parent)
            except FileExistsError:
                pass
        if target.exists() and file_hash(target) == data["new_hash"]:
            data["state"] = "recovered_published"
        elif target.exists() and backup.exists() and file_hash(target) == file_hash(backup):
            data["state"] = "recovered"
        else:
            data["state"] = "conflict"
        data["recovered_at"] = time.time()
        _record(journal, data)
        recovered.append(data)
    return recovered


def publish(target: Path, content: bytes, *, expected_hash: str, backup_root: Path | None = None) -> dict:
    """Claim the old path, then publish only if the path is still absent.

    An external writer can ignore our flock. Its competing path is never replaced;
    edits to an open old inode remain in the backup. This is not atomic CAS.
    """
    with file_lock(target):
        journal_dir = target.parent / ".oros-write-journal"
        journal_dir.mkdir(mode=0o700, exist_ok=True)
        pending = recover_pending(target, journal_dir)
        if pending:
            raise PublishConflict("pending vault operation recovered; rescan before writing")
        if not target.is_file() or target.is_symlink():
            raise PublishConflict("vault file is missing or unsafe")
        old_stat = target.stat()
        if file_hash(target) != expected_hash:
            raise PublishConflict("vault file changed before write")
        new_hash = hashlib.sha256(content).hexdigest()
        if new_hash == expected_hash:
            return {"changed": False, "hash": new_hash}
        backup_dir = Path(backup_root) if backup_root is not None else target.parent / ".oros-backups"
        backup_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        if backup_dir.stat().st_dev != old_stat.st_dev:
            backup_dir = target.parent / ".oros-backups"
            backup_dir.mkdir(mode=0o700, exist_ok=True)
        operation_id = str(uuid4())
        backup = backup_dir / f"{operation_id}.md"
        published_copy = backup_dir / f"{operation_id}.new.md"
        staged = target.parent / f".oros-write-{operation_id}.tmp"
        journal = journal_dir / f"{operation_id}.json"
        fd = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        data = {"id": operation_id, "target": str(target), "backup": str(backup),
                "staged": str(staged), "expected_hash": expected_hash,
                "new_hash": new_hash, "state": "prepared", "created_at": time.time()}
        _record(journal, data)
        try:
            check = target.stat()
            if (check.st_dev, check.st_ino) != (old_stat.st_dev, old_stat.st_ino) or file_hash(target) != expected_hash:
                raise PublishConflict("vault file changed before claim")
            os.rename(target, backup)
            _sync_dir(target.parent)
            data["state"] = "claimed"
            _record(journal, data)
            if file_hash(backup) != expected_hash:
                raise PublishConflict("vault file changed during claim")
            try:
                os.link(staged, target)
            except FileExistsError as exc:
                raise PublishConflict("external writer occupied vault path") from exc
            _sync_dir(target.parent)
            data["state"] = "published"
            _record(journal, data)
            if file_hash(target) != new_hash or file_hash(backup) != expected_hash:
                raise PublishConflict("vault version changed during publication")
            os.link(staged, published_copy)
            _sync_dir(backup_dir)
            return {"changed": True, "hash": new_hash, "edit_id": operation_id,
                    "backup_path": str(backup), "published_copy": str(published_copy),
                    "journal_path": str(journal)}
        except BaseException:
            if not target.exists() and backup.exists():
                try:
                    os.link(backup, target)
                    _sync_dir(target.parent)
                except FileExistsError:
                    pass
            data["state"] = "conflict"
            _record(journal, data)
            raise


def complete(journal_path: str) -> None:
    journal = Path(journal_path)
    data = json.loads(journal.read_text(encoding="utf-8"))
    data["state"] = "completed"
    data["completed_at"] = time.time()
    _record(journal, data)
    Path(data["staged"]).unlink(missing_ok=True)
