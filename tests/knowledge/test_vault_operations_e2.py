"""Tests for VaultManager index updating and outdated-note detection (OROS-F24, E2-07)."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.app.bootstrap import create_application
from backend.contracts.evidence import EvidenceType


def test_detect_outdated_notes_checks_age_review_by_and_status(tmp_path: Path):
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir(parents=True, exist_ok=True)
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
    )
    try:
        app.context.config_manager.update({"knowledge": {"vault_path": str(vault_dir)}})
        vm = app.vault_manager
        ref_now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)

        vm.create_note(
            "projetos/atualizada.md",
            "# Atualizada\n\nConteúdo válido e recente.\n",
            metadata={"status": "ativo", "updated": "2026-11-28", "review_by": "2027-01-15"},
        )
        vm.create_note(
            "projetos/status_velho.md",
            "# Status Desatualizado\n\nMarcada manualmente.\n",
            metadata={"status": "outdated", "updated": "2026-11-30"},
        )
        vm.create_note(
            "projetos/revisao_vencida.md",
            "# Revisão Vencida\n\nPassou da data de revisão.\n",
            metadata={"updated": "2026-11-20", "review_by": "2026-11-25"},
        )
        vm.create_note(
            "projetos/antiga_frontmatter.md",
            "# Antiga por Data\n\nFrontmatter muito antigo.\n",
            metadata={"updated": "2026-09-01"},
        )
        vm.create_note(
            "projetos/antiga_mtime.md",
            "# Antiga por MTime\n\nSem frontmatter de data.\n",
        )
        old_ts = (ref_now - timedelta(days=45)).timestamp()
        os.utime(vault_dir / "projetos/antiga_mtime.md", (old_ts, old_ts))

        outdated = vm.detect_outdated_notes(max_age_days=30, reference_time=ref_now)
        by_path = {entry["path"]: entry for entry in outdated}

        assert "projetos/atualizada.md" not in by_path
        assert by_path["projetos/status_velho.md"]["reasons"] == ["stale_status"]
        assert by_path["projetos/revisao_vencida.md"]["reasons"] == ["review_overdue"]
        assert by_path["projetos/antiga_frontmatter.md"]["reasons"] == ["age_exceeded"]
        assert by_path["projetos/antiga_mtime.md"]["reasons"] == ["age_exceeded"]
        assert by_path["projetos/antiga_mtime.md"]["age_days"] >= 45.0
    finally:
        app.stop()


def test_update_index_creates_backup_verifies_sha256_logs_evidence_and_restores(tmp_path: Path):
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir(parents=True, exist_ok=True)
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
    )
    try:
        app.context.config_manager.update({"knowledge": {"vault_path": str(vault_dir)}})
        vm = app.vault_manager
        ref_now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)

        vm.create_note("raiz.md", "# Nota Raiz\n\nVisão geral.\n", metadata={"updated": "2026-12-01"})
        vm.create_note(
            "pesquisas/sqlite.md",
            "# SQLite WAL\n\nConcorrência local.\n",
            metadata={"status": "stale", "updated": "2026-12-01"},
        )

        first = vm.update_index(max_age_days=30, reference_time=ref_now)
        assert first.verified is True
        assert first.operation == "update_index"
        assert first.evidence_id is not None

        first_text = vm.read_note("00 Indice.md")["content"]
        assert "[[raiz]]" in first_text
        assert "[[pesquisas/sqlite|sqlite]]" in first_text
        assert "## Notas Desatualizadas" in first_text
        assert "pesquisas/sqlite.md" in first_text
        assert "stale_status" in first_text

        # Add another note and regenerate index; must preserve backup & audit log
        vm.create_note(
            "pesquisas/whisper.md",
            "# Whisper\n\nASR local.\n",
            metadata={"updated": "2026-12-02"},
        )
        second = vm.update_index(max_age_days=30, reference_time=ref_now)
        assert second.verified is True
        assert second.backup_path is not None
        assert second.backup_path.startswith(".oros_backups/")
        assert (vault_dir / second.backup_path).read_text(encoding="utf-8") == first_text

        second_text = vm.read_note("00 Indice.md")["content"]
        assert "[[pesquisas/whisper|whisper]]" in second_text

        # Verify Evidence & restore back to the first index state
        ev = app.context.evidences.get(second.evidence_id)
        assert ev is not None
        assert ev.evidence_type == EvidenceType.FILE_MODIFICATION
        assert ev.action_ref == f"vault:{second.edit_id}"

        restored = vm.restore(second.edit_id, reason="Restaurar índice anterior")
        assert restored.verified is True
        assert vm.read_note("00 Indice.md")["content"] == first_text

        hist = vm.history("00 Indice.md")
        assert [h["operation"] for h in hist[:3]] == ["restore", "update_index", "update_index"]
    finally:
        app.stop()
