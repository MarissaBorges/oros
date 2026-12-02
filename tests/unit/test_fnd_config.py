"""Unit tests for the Configuration Manager (FND-02)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.config import ConfigError, ConfigManager
from backend.contracts.policies import AutonomyLevel
from backend.core.event_bus import EventBus
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.infrastructure.persistence.repositories import SQLiteConfigRepository


def test_config_loads_defaults_and_legacy_json(tmp_path: Path) -> None:
    legacy_file = tmp_path / "oros.json"
    legacy_file.write_text(
        json.dumps(
            {
                "vault": "/tmp/custom-vault",
                "allowed_project_dirs": ["/tmp/projects"],
                "allowed_shell_dirs": ["/tmp/projects"],
                "autonomy": "automacao_ampla_com_aprovacao_para_riscos",
                "blocked_shell_patterns": ["rm -rf /"],
            }
        ),
        encoding="utf-8",
    )
    manager = ConfigManager(legacy_json_path=legacy_file)
    cfg = manager.load()
    assert cfg.knowledge.vault_path == "/tmp/custom-vault"
    assert cfg.permissions.allowed_project_dirs == ["/tmp/projects"]
    assert cfg.autonomy.default_level == AutonomyLevel.COLLABORATOR
    assert cfg.evolution.core_changes_require_approval is True
    assert manager.export_legacy_dict()["vault"] == "/tmp/custom-vault"


def test_config_precedence_yaml_db_and_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    override_yaml = tmp_path / "override.yaml"
    override_yaml.write_text(
        "execution:\n  max_concurrent_tasks: 5\nsystem:\n  offline_mode: strict\n",
        encoding="utf-8",
    )
    db = SQLiteDatabase(tmp_path / "cfg.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    repo = SQLiteConfigRepository(db)
    repo.set_override("execution.max_concurrent_tasks", 7, updated_by="test")

    monkeypatch.setenv("OROS_CFG__EXECUTION__MAX_CONCURRENT_TASKS", "9")
    manager = ConfigManager(
        override_yaml_path=override_yaml,
        config_repository=repo,
    )
    cfg = manager.load()
    assert cfg.system.offline_mode == "strict"
    assert cfg.execution.max_concurrent_tasks == 9


def test_config_atomic_reload_preserves_valid_state_and_persists_updates(
    tmp_path: Path,
) -> None:
    override_yaml = tmp_path / "override.yaml"
    override_yaml.write_text("execution:\n  max_concurrent_tasks: 4\n", encoding="utf-8")

    db = SQLiteDatabase(tmp_path / "cfg.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    repo = SQLiteConfigRepository(db)
    bus = EventBus()
    received: list[str] = []
    bus.subscribe("config.*", lambda ev: received.append(ev.event_type))

    manager = ConfigManager(
        override_yaml_path=override_yaml,
        config_repository=repo,
        event_bus=bus,
    )
    initial = manager.load()
    assert initial.execution.max_concurrent_tasks == 4

    override_yaml.write_text("execution:\n  max_concurrent_tasks: -5\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        manager.reload()
    assert manager.get().execution.max_concurrent_tasks == 4

    override_yaml.write_text("execution:\n  max_concurrent_tasks: 4\n", encoding="utf-8")
    updated = manager.update({"execution": {"max_concurrent_tasks": 6}}, persist=True)
    assert updated.execution.max_concurrent_tasks == 6
    assert repo.get_override("execution.max_concurrent_tasks") == 6
    assert "config.reloaded" in received
