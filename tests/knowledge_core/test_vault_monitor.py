"""Real inotify event handling with incremental reconciliation."""

from __future__ import annotations

import os
import time

import pytest

from backend.knowledge_core import KnowledgeCore, VaultIndex
from backend.knowledge_core.vault_monitor import VaultMonitor


def _until(predicate, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    assert predicate()


@pytest.fixture(scope="module")
def core():
    dsn = os.getenv("OROS_TEST_PG_DSN", "")
    if "dbname=oros_oke_f1" not in dsn:
        pytest.skip("isolated OKE PostgreSQL required")
    service = KnowledgeCore(dsn)
    service.migrate()
    return service


def test_monitor_reconciles_file_events_without_repeated_full_scan(core, tmp_path, monkeypatch):
    root = tmp_path / "vault"
    root.mkdir()
    note = root / "note.md"
    note.write_text("first", encoding="utf-8")
    index = VaultIndex(core)
    vault = index.register(root)
    counts = {"full": 0, "partial": 0}
    original_scan = index.scan
    original_paths = index.scan_paths

    def full(*args):
        if args[0] == vault["id"]:
            counts["full"] += 1
        return original_scan(*args)

    def partial(*args):
        if args[0] == vault["id"]:
            counts["partial"] += 1
        return original_paths(*args)

    monkeypatch.setattr(index, "scan", full)
    monkeypatch.setattr(index, "scan_paths", partial)
    monitor = VaultMonitor(index, debounce=0.08, discovery_interval=0.1, audit_interval=60)
    monitor.start()
    try:
        _until(lambda: len(index.list_files(vault["id"])) == 1)
        assert counts["full"] == 1
        note.write_text("second", encoding="utf-8")
        _until(lambda: index.list_files(vault["id"])[0]["sync_state"] == "changed")
        image = root / "figure.png"
        image.write_bytes(b"asset")
        _until(lambda: len(index.list_files(vault["id"])) == 2)
        renamed = root / "renamed.png"
        image.rename(renamed)
        _until(lambda: any(item["relative_path"] == "renamed.png" for item in index.list_files(vault["id"])))
        renamed.unlink()
        _until(lambda: any(item["relative_path"] == "renamed.png" and item["sync_state"] == "missing"
                       for item in index.list_files(vault["id"])))
        assert counts["partial"] >= 3
        assert counts["full"] == 1
    finally:
        monitor.stop()
    previous_hash = index.list_files(vault["id"])[0]["content_hash"]
    note.write_text("offline change", encoding="utf-8")
    restarted = VaultMonitor(index, debounce=0.08, discovery_interval=0.1, audit_interval=60)
    restarted.start()
    try:
        _until(lambda: index.list_files(vault["id"])[0]["content_hash"] != previous_hash)
        assert note.read_text(encoding="utf-8") == "offline change"
    finally:
        restarted.stop()
