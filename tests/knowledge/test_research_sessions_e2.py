"""Tests for research_session/*.md checkpoints, integrity, recovery, and non-blocking background runs."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from backend.app.bootstrap import create_application
from backend.contracts.tasks import TaskState
from backend.knowledge import CheckpointIntegrityError, REQUIRED_SESSION_FILES
from backend.knowledge.context_manager import CitedFact


def _wait_until(predicate, *, timeout: float = 5.0, interval: float = 0.02) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return bool(predicate())


def test_research_session_creates_all_six_markdown_files_and_recovers_full_state(tmp_path: Path):
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "oros.sqlite3"
    log_dir = tmp_path / "logs"
    sessions_dir = tmp_path / "research_session"

    app = create_application(
        db_path=db_path,
        log_dir=log_dir,
        legacy_json_path=None,
        recover_on_start=False,
        research_sessions_dir=sessions_dir,
        web_search_fn=lambda q, n: [
            {
                "title": "Faster-Whisper Bench",
                "url": "https://example.org/whisper-bench",
                "snippet": "Whisper small int8 runs efficiently on CPU.",
            }
        ],
    )
    try:
        app.context.config_manager.update({"knowledge": {"vault_path": str(vault_dir)}})
        session = app.research_mode.start_session(
            "Pipeline Whisper e LLM",
            objective="Avaliar coexistência de Whisper Small com LLM 4B em 4 GB VRAM.",
            open_questions=["Whisper Medium cabe em CPU?"],
        )
        session_id = session["id"]

        hyp1 = app.research_mode.add_hypothesis(
            session_id,
            "Manter Whisper Base na GPU reduz latência sem perder termos.",
        )
        app.research_mode.add_hypothesis(
            session_id,
            "Executar Whisper Small int8 em CPU preserva VRAM do LLM.",
        )
        app.research_mode.discard_hypothesis(
            session_id,
            hyp1["id"],
            reason="Whisper Base erra termos técnicos como O.R.O.S. e NOMOS.",
            source_refs=["docs/voice/VOICE_RUNTIME_ARCHITECTURE.md"],
        )

        step = app.research_mode.research(
            session_id,
            "faster-whisper cpu int8 benchmark",
            use_web=True,
            persist_checkpoint=True,
        )
        assert step.checkpoint_created is not None
        assert "checkpoint_files" in step.checkpoint_created

        app.research_mode.record_decision(
            session_id,
            "Usar Whisper Small em CPU int8 com fallback sob demanda.",
            rationale="Preserva 1400 MiB de margem para inferência principal.",
            source_refs=["https://example.org/whisper-bench"],
            evidence_ids=[step.web_evidence_id] if step.web_evidence_id else (),
        )

        sdir = sessions_dir / session_id
        assert sdir.is_dir()
        for fname in REQUIRED_SESSION_FILES:
            assert (sdir / fname).is_file(), f"Missing {fname}"

        integrity = app.research_mode.verify_session_integrity(session_id)
        assert integrity.valid is True
        assert integrity.missing_files == ()
        assert integrity.tampered_files == ()
    finally:
        app.stop()

    restarted = create_application(
        db_path=db_path,
        log_dir=log_dir,
        legacy_json_path=None,
        recover_on_start=False,
        research_sessions_dir=sessions_dir,
    )
    try:
        recovered = restarted.research_mode.resume_session(session_id)
        assert recovered.recovered_from == "markdown_files"
        assert recovered.integrity.valid is True
        assert "Avaliar coexistência" in recovered.objective
        assert "faster-whisper cpu int8 benchmark" in recovered.researched_queries
        assert len(recovered.findings) >= 1
        assert len(recovered.active_hypotheses) == 1
        assert len(recovered.discarded_hypotheses) == 1
        assert "Whisper Base erra termos técnicos" in recovered.discarded_hypotheses[0]["rationale"]
        assert len(recovered.decisions) == 1
        assert "Whisper Small em CPU int8" in recovered.decisions[0]["decision"]
        assert any(s.get("url") == "https://example.org/whisper-bench" for s in recovered.sources)
        assert "Whisper Medium cabe em CPU?" in recovered.open_questions
    finally:
        restarted.stop()


def test_checkpoint_integrity_detects_tampering_and_missing_files(tmp_path: Path):
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir(parents=True, exist_ok=True)
    sessions_dir = tmp_path / "research_session"

    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
        research_sessions_dir=sessions_dir,
    )
    try:
        app.context.config_manager.update({"knowledge": {"vault_path": str(vault_dir)}})
        session = app.research_mode.start_session("Integridade de checkpoints")
        session_id = session["id"]
        app.research_mode.checkpoint(
            session_id,
            summary="Fato confirmado no SQLite.",
            key_facts=[CitedFact("SQLite WAL garante durabilidade.", "docs/sqlite.md")],
        )

        findings_path = sessions_dir / session_id / "findings.md"
        findings_path.write_text("# Adulterado\nConteúdo corrompido.\n", encoding="utf-8")

        report = app.research_mode.verify_session_integrity(session_id)
        assert report.valid is False
        assert "findings.md" in report.tampered_files

        with pytest.raises(CheckpointIntegrityError):
            app.research_mode.resume_session(session_id, allow_sqlite_fallback=False)

        fallback = app.research_mode.resume_session(session_id, allow_sqlite_fallback=True)
        assert fallback.recovered_from == "sqlite_fallback"
        assert fallback.integrity.valid is False
        assert "Fato confirmado no SQLite." in fallback.running_summary

        (sessions_dir / session_id / "sources.md").unlink()
        report_missing = app.research_mode.verify_session_integrity(session_id)
        assert report_missing.valid is False
        assert "sources.md" in report_missing.missing_files
    finally:
        app.stop()


def test_long_research_runs_in_background_without_blocking_conversation(tmp_path: Path):
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir(parents=True, exist_ok=True)

    def fake_search(query: str, max_results: int) -> list[dict[str, Any]]:
        slug = query.replace(" ", "-")
        return [
            {
                "title": f"Doc {query}",
                "url": f"https://example.org/{slug}",
                "snippet": f"Resultado verificado para {query}.",
            }
        ]

    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
        research_sessions_dir=tmp_path / "research_session",
        web_search_fn=fake_search,
    )
    try:
        app.context.config_manager.update({"knowledge": {"vault_path": str(vault_dir)}})
        task, research_sid = app.research_mode.submit_background_research(
            topic="Arquitetura Knowledge Mode",
            queries=["sqlite wal checkpoints", "obsidian markdown vault"],
            use_web=True,
            save_to_vault_path="pesquisas/arquitetura_km.md",
            update_vault_index=True,
            step_delay_seconds=0.18,
            conversation_session_id="conv_nonblock",
        )

        # Send conversational turns immediately while the long research is still running
        turn1 = app.conversational_runtime.handle_message(
            "Oi OROS, qual é o status atual?", session_id="conv_nonblock"
        )
        turn2 = app.conversational_runtime.handle_message(
            "Me responda rápido sem esperar a pesquisa.", session_id="conv_nonblock"
        )
        assert turn1.ack_latency_ms < 200.0
        assert turn2.ack_latency_ms < 200.0
        assert turn1.intent == "direct"

        assert _wait_until(
            lambda: (
                (t := app.context.tasks.get(task.id)) is not None
                and t.state == TaskState.COMPLETED
            ),
            timeout=6.0,
        )

        final_task = app.context.tasks.get(task.id)
        assert final_task is not None
        assert final_task.state == TaskState.COMPLETED
        assert len(final_task.evidences) >= 1
        assert final_task.result is not None
        assert final_task.result["integrity_valid"] is True
        assert (vault_dir / "pesquisas/arquitetura_km.md").is_file()
        assert (vault_dir / "00 Indice.md").is_file()

        recovered = app.research_mode.resume_session(research_sid)
        assert list(recovered.researched_queries) == [
            "sqlite wal checkpoints",
            "obsidian markdown vault",
        ]
    finally:
        app.stop()


def test_interrupted_background_research_resumes_from_last_checkpoint(tmp_path: Path):
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir(parents=True, exist_ok=True)
    executed_queries: list[str] = []

    def tracking_search(query: str, max_results: int) -> list[dict[str, Any]]:
        executed_queries.append(query)
        slug = query.replace(" ", "-")
        return [
            {
                "title": f"Fonte {query}",
                "url": f"https://example.org/{slug}",
                "snippet": f"Evidência real sobre {query}.",
            }
        ]

    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
        research_sessions_dir=tmp_path / "research_session",
        web_search_fn=tracking_search,
    )
    try:
        app.context.config_manager.update({"knowledge": {"vault_path": str(vault_dir)}})
        queries = ["consulta alfa", "consulta beta", "consulta gama"]
        task1, research_sid = app.research_mode.submit_background_research(
            topic="Pesquisa interrompida e retomada",
            queries=queries,
            use_web=True,
            step_delay_seconds=0.16,
        )

        # Wait until the first query finishes and persists its checkpoint, then cancel cleanly
        assert _wait_until(lambda: len(executed_queries) >= 1, timeout=4.0)
        assert _wait_until(
            lambda: len(app.knowledge_store.list_checkpoints(research_sid)) >= 1,
            timeout=4.0,
        )
        app.background_runtime.cancel_task(task1.id, reason="Simulação de queda no meio")
        assert _wait_until(
            lambda: (
                (t := app.context.tasks.get(task1.id)) is not None
                and t.state == TaskState.CANCELLED
            ),
            timeout=4.0,
        )

        before_resume = app.research_mode.resume_session(research_sid)
        assert "consulta alfa" in before_resume.researched_queries
        assert before_resume.integrity.valid is True
        count_alpha_before = executed_queries.count("consulta alfa")
        assert count_alpha_before == 1

        # Resume the same research session cleanly in background; already-checkpointed queries are skipped
        task2, same_sid = app.research_mode.submit_background_research(
            session_id=research_sid,
            queries=queries,
            use_web=True,
            step_delay_seconds=0.02,
        )
        assert same_sid == research_sid
        assert _wait_until(
            lambda: (
                (t := app.context.tasks.get(task2.id)) is not None
                and t.state == TaskState.COMPLETED
            ),
            timeout=5.0,
        )

        after_resume = app.research_mode.resume_session(research_sid)
        assert after_resume.integrity.valid is True
        assert list(after_resume.researched_queries) == queries
        # Idempotency check: "consulta alfa" was NOT re-executed
        assert executed_queries.count("consulta alfa") == 1
        assert executed_queries.count("consulta beta") == 1
        assert executed_queries.count("consulta gama") == 1
    finally:
        app.stop()
