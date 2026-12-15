"""Filesystem contracts for cooperating and non-cooperating vault writers."""

from __future__ import annotations

import hashlib
import json
import multiprocessing
from pathlib import Path

import pytest

from backend.knowledge_core.vault_write import PublishConflict, publish, recover_pending


def _write_process(path: str, expected_hash: str, content: bytes, start, results) -> None:
    start.wait()
    try:
        result = publish(Path(path), content, expected_hash=expected_hash)
        results.put(("ok", result["hash"]))
    except PublishConflict as exc:
        results.put(("conflict", str(exc)))


def test_two_processes_cannot_silently_overwrite_each_other(tmp_path):
    target = tmp_path / "note.md"
    target.write_bytes(b"original")
    expected = hashlib.sha256(b"original").hexdigest()
    context = multiprocessing.get_context("fork")
    start = context.Event()
    results = context.Queue()
    workers = [context.Process(target=_write_process, args=(str(target), expected, data, start, results))
               for data in (b"first", b"second")]
    for worker in workers:
        worker.start()
    start.set()
    for worker in workers:
        worker.join(timeout=10)
        assert worker.exitcode == 0
    outcomes = [results.get(timeout=2)[0] for _ in workers]
    assert sorted(outcomes) == ["conflict", "ok"]
    assert target.read_bytes() in {b"first", b"second"}
    assert any(path.read_bytes() == b"original" for path in (tmp_path / ".oros-backups").glob("*.md"))


def test_external_writer_occupying_path_is_preserved(tmp_path, monkeypatch):
    target = tmp_path / "note.md"
    target.write_bytes(b"original")
    expected = hashlib.sha256(b"original").hexdigest()
    from backend.knowledge_core import vault_write
    original_link = vault_write.os.link

    def competing_link(source, destination, *args, **kwargs):
        if Path(destination) == target and Path(source).name.startswith(".oros-write-"):
            target.write_bytes(b"external")
        return original_link(source, destination, *args, **kwargs)

    monkeypatch.setattr(vault_write.os, "link", competing_link)
    with pytest.raises(PublishConflict):
        publish(target, b"oros", expected_hash=expected)
    assert target.read_bytes() == b"external"
    assert any(path.read_bytes() == b"original" for path in (tmp_path / ".oros-backups").glob("*.md"))
    assert any(path.read_bytes() == b"oros" for path in tmp_path.glob(".oros-write-*.tmp"))


def test_recovery_restores_claimed_original_after_interruption(tmp_path):
    target = tmp_path / "note.md"
    backups = tmp_path / ".oros-backups"
    journals = tmp_path / ".oros-write-journal"
    backups.mkdir()
    journals.mkdir()
    backup = backups / "interrupted.md"
    backup.write_bytes(b"original")
    staged = tmp_path / ".oros-write-interrupted.tmp"
    staged.write_bytes(b"oros")
    journal = journals / "interrupted.json"
    journal.write_text(json.dumps({"target": str(target), "backup": str(backup), "staged": str(staged),
                                   "new_hash": hashlib.sha256(b"oros").hexdigest(), "state": "claimed"}))
    result = recover_pending(target, journals)
    assert result[0]["state"] == "recovered"
    assert target.read_bytes() == b"original"
    assert staged.read_bytes() == b"oros"


def test_abandoned_lock_metadata_is_refreshed_after_process_exits(tmp_path):
    target = tmp_path / "note.md"
    target.write_bytes(b"original")
    lock_dir = tmp_path / ".oros-locks"
    lock_dir.mkdir()
    name = hashlib.sha256(str(target).encode()).hexdigest() + ".lock"
    lock_path = lock_dir / name
    lock_path.write_text(json.dumps({"pid": 99999999, "expires_at": 1}))
    result = publish(target, b"new", expected_hash=hashlib.sha256(b"original").hexdigest())
    assert result["changed"] is True
    assert json.loads(lock_path.read_text())["pid"] != 99999999
