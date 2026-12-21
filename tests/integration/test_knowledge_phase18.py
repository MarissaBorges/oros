"""KNOW-01..05: Knowledge Mode, context economy, selective retrieval, and verifiable vault."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from backend.app.bootstrap import create_application
from backend.cognition.context_engine import ContextEngine
from backend.cognition.engine import CognitiveEngine
from backend.cognition.tool_use import ToolRegistry
from backend.contracts.evidence import EvidenceType
from backend.contracts.models import ModelMessage, ModelProfile, ModelRequest, ModelResponse
from backend.core.policy_manager import PolicyManager
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import (
    ALL_MIGRATIONS,
    MIGRATION_V001,
    MIGRATION_V002,
    MIGRATION_V003,
)
from backend.knowledge import (
    CitedFact,
    KnowledgeContextManager,
    KnowledgeRetriever,
    ResearchMode,
    SourceRecord,
    SynthesisClaim,
    VaultManager,
)
from backend.vault import VaultError


class _StubRuntime:
    def __init__(self, content: str = "Resposta fundamentada em [vault:04 Journal/01 Diário/nota.md].") -> None:
        self.content = content
        self.requests: list[ModelRequest] = []

    def infer(self, request: ModelRequest):
        self.requests.append(request.model_copy(deep=True))
        return (
            ModelResponse(
                request_id="req_know",
                provider="stub",
                model_name="qwen2.5:3b",
                profile=request.profile,
                content=self.content,
            ),
            None,
        )


def _app(tmp_path: Path, vault_dir: Path | None = None):
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
    )
    if vault_dir is not None:
        vault_dir.mkdir(parents=True, exist_ok=True)
        app.context.config_manager.update(
            {"knowledge": {"vault_path": str(vault_dir), "backup_before_edit": True}}
        )
    return app


def test_v004_migration_upgrades_existing_database(tmp_path: Path):
    db = SQLiteDatabase(tmp_path / "upgrade.sqlite3")
    assert MigrationRunner(db, [MIGRATION_V001, MIGRATION_V002, MIGRATION_V003]).apply_pending() == [1, 2, 3]
    applied = MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    assert 4 in applied
    assert MigrationRunner(db, ALL_MIGRATIONS).apply_pending() == []


def test_know01_long_research_checkpoints_and_restart_persistence(tmp_path: Path):
    vault_dir = tmp_path / "vault"
    db_path = tmp_path / "oros.sqlite3"
    log_dir = tmp_path / "logs"

    app = create_application(
        db_path=db_path, log_dir=log_dir, legacy_json_path=None, recover_on_start=False
    )
    try:
        app.context.config_manager.update({"knowledge": {"vault_path": str(vault_dir)}})
        vault_dir.mkdir(parents=True, exist_ok=True)
        session = app.research_mode.start_session("Arquitetura SQLite WAL e PipeWire")
        history = [
            ModelMessage(
                role="user" if i % 2 == 0 else "assistant",
                content=f"Turno {i}: discussão longa sobre PipeWire, latência de áudio e WAL no SQLite.",
            )
            for i in range(12)
        ]

        chk1 = app.research_mode.checkpoint(
            session["id"],
            summary="SQLite WAL permite leituras concorrentes enquanto uma escrita ocorre.",
            key_facts=[CitedFact("WAL separa leitores de escritores.", "docs/sqlite_wal.md")],
            open_questions=["Qual o impacto de busy_timeout?"],
            turn_count=6,
        )
        step = app.research_mode.research(
            session["id"],
            "Como manter baixa latência no PipeWire com WAL?",
            history=history,
            extra_sources=[
                SourceRecord(
                    source_ref="docs/pipewire.md",
                    kind="doc",
                    title="PipeWire Tuning",
                    content="PipeWire usa quantum configurável para manter baixa latência em áudio.",
                )
            ],
            auto_checkpoint=True,
        )
        assert chk1["sequence"] == 1
        assert step.checkpoint_created is not None
        assert step.checkpoint_created["sequence"] == 2
        assert len(step.bundle.recent_turns) == app.knowledge_context_manager.max_recent_turns
    finally:
        app.stop()

    restarted = create_application(
        db_path=db_path, log_dir=log_dir, legacy_json_path=None, recover_on_start=False
    )
    try:
        loaded = restarted.research_mode.get_session(session["id"])
        assert loaded is not None
        assert "SQLite WAL" in loaded["running_summary"]
        assert "Qual o impacto de busy_timeout?" in loaded["open_questions"]
        checkpoints = restarted.knowledge_store.list_checkpoints(session["id"])
        assert [c["sequence"] for c in checkpoints] == [1, 2]
        assert "docs/sqlite_wal.md" in checkpoints[0]["source_refs"]
    finally:
        restarted.stop()


def test_know02_verifiable_vault_edits_backups_links_metadata_duplicates_and_restore(tmp_path: Path):
    vault_dir = tmp_path / "vault"
    app = _app(tmp_path, vault_dir)
    try:
        vm = app.vault_manager
        created = vm.create_note(
            "projetos/oros.md",
            "# OROS\n\nAssistente local modular.\n",
            source_refs=["docs/ARCHITECTURE.md"],
            metadata={"status": "ativo"},
            justification="Nota inicial",
        )
        assert created.verified is True
        assert created.evidence_id is not None
        disk_text = (vault_dir / "projetos/oros.md").read_text(encoding="utf-8")
        assert created.new_hash == hashlib.sha256(disk_text.encode("utf-8")).hexdigest()

        updated = vm.update_note(
            "projetos/oros.md",
            "\n## Atualização\nExecução em background.\n",
            mode="append",
            justification="Adicionar seção",
        )
        assert updated.backup_path is not None
        assert updated.backup_path.startswith(".oros_backups/")
        assert (vault_dir / updated.backup_path).read_text(encoding="utf-8") == disk_text
        assert all(".oros_backups" not in note["path"] for note in vm.list_notes())

        vm.create_note("projetos/memoria.md", "# Memória\n\nFTS5 local.\n")
        linked = vm.link_notes("projetos/oros.md", "projetos/memoria.md", relation="Depende de")
        linked_again = vm.link_notes("projetos/oros.md", "projetos/memoria.md", relation="Depende de")
        linked_content = vm.read_note("projetos/oros.md")["content"]
        assert linked_content.count("- Depende de: [[memoria]]") == 1
        assert linked.verified and linked_again.verified

        meta_res = vm.update_metadata("projetos/oros.md", {"status": "validado", "fase": "1.8"})
        read_after_meta = vm.read_note("projetos/oros.md")
        assert read_after_meta["metadata"]["status"] == "validado"
        assert read_after_meta["metadata"]["fase"] == "1.8"
        assert meta_res.verified is True

        # Duplicate detection (both identical content and duplicate title)
        dup_body = "Conteúdo suficientemente longo para detectar duplicação exata no vault local.\n"
        vm.create_note("notas/a/copia.md", dup_body)
        vm.create_note("notas/b/copia.md", dup_body)
        dups = vm.find_duplicates()
        assert any(d["reason"] == "identical_content" for d in dups)
        assert any(d["reason"] == "duplicate_title" for d in dups)

        # Restore back to state prior to `updated`
        restored = vm.restore(updated.edit_id, reason="Reverter append")
        assert restored.verified is True
        assert vm.read_note("projetos/oros.md")["content"] == disk_text

        history = vm.history("projetos/oros.md")
        assert history[0]["operation"] == "restore"
        assert len(history) >= 5
        assert any(
            ev.evidence_type == EvidenceType.FILE_MODIFICATION and ev.action_ref == f"vault:{updated.edit_id}"
            for ev in app.context.evidences.list_by_action(f"vault:{updated.edit_id}")
        )

        # Hidden directories and duplicate creation without overwrite are rejected
        with pytest.raises(VaultError):
            vm.create_note(".oros_backups/hack.md", "nope")
        with pytest.raises(VaultError):
            vm.create_note("projetos/oros.md", "overwrite blocked")
    finally:
        app.stop()


def test_know03_recall_prior_knowledge_and_cache_invalidation(tmp_path: Path):
    vault_dir = tmp_path / "vault"
    db_path = tmp_path / "oros.sqlite3"
    log_dir = tmp_path / "logs"

    app = create_application(
        db_path=db_path, log_dir=log_dir, legacy_json_path=None, recover_on_start=False
    )
    try:
        vault_dir.mkdir(parents=True, exist_ok=True)
        app.context.config_manager.update({"knowledge": {"vault_path": str(vault_dir)}})
        s1 = app.research_mode.start_session("Observabilidade OROS")
        app.research_mode.checkpoint(
            s1["id"],
            summary="StructuredLogger grava JSONL com redação automática de tokens.",
            key_facts=[CitedFact("Logs JSONL redigem segredos.", "backend/observability/logging/")],
        )
        app.vault_manager.create_note(
            "arquitetura/logging.md",
            "# Logging\n\nStructuredLogger usa JSONL thread-safe com redação.\n",
        )

        # First search is cache miss; second identical search hits cache
        chunks1, hit1 = app.knowledge_retriever.search("StructuredLogger JSONL redação")
        chunks2, hit2 = app.knowledge_retriever.search("StructuredLogger JSONL redação")
        assert hit1 is False and hit2 is True
        assert {c.kind for c in chunks1} >= {"checkpoint", "vault"}
        assert app.knowledge_retriever.stats["cache_hits"] >= 1

        # Creating a new checkpoint invalidates cache automatically
        app.research_mode.checkpoint(
            s1["id"],
            summary="StructuredLogger suporta correlação por task_id.",
        )
        _, hit3 = app.knowledge_retriever.search("StructuredLogger JSONL redação")
        assert hit3 is False
    finally:
        app.stop()

    restarted = create_application(
        db_path=db_path, log_dir=log_dir, legacy_json_path=None, recover_on_start=False
    )
    try:
        restarted.context.config_manager.update({"knowledge": {"vault_path": str(vault_dir)}})
        s2 = restarted.research_mode.start_session("Nova sessão de auditoria")
        recalled = restarted.research_mode.recall("StructuredLogger JSONL", include_vault=True)
        assert any("checkpoint:" in item.source_ref for item in recalled)
        assert any(item.source_ref == "vault:arquitetura/logging.md" for item in recalled)
        assert s2["id"] != s1["id"]
    finally:
        restarted.stop()


def test_know04_synthesis_blocks_fabricated_sources_and_routes_knowledge_profile(tmp_path: Path):
    vault_dir = tmp_path / "vault"
    app = _app(tmp_path, vault_dir)
    try:
        accented_path = "04 Journal/01 Diário/nota.md"
        app.vault_manager.create_note(
            accented_path,
            "# Nota Diária\n\nExecução local usa Ollama com qwen2.5:3b em modo Knowledge.\n",
        )

        stub_runtime = _StubRuntime()
        cog = CognitiveEngine(
            stub_runtime,
            ContextEngine(app.prompt_registry.current, max_context_chars=3200),
            ToolRegistry(PolicyManager(app.context.config_manager)),
        )
        research = ResearchMode(
            app.knowledge_store,
            KnowledgeContextManager(app.knowledge_store, app.knowledge_retriever),
            app.vault_manager,
            cognitive_engine=cog,
            config_manager=app.context.config_manager,
        )
        session = research.start_session("Modelos locais")
        step = research.research(session["id"], "Qual modelo local atende Knowledge?", use_model=True)
        assert step.profile == ModelProfile.KNOWLEDGE
        assert len(stub_runtime.requests) == 1
        req = stub_runtime.requests[0]
        assert req.profile == ModelProfile.KNOWLEDGE
        # Isolated external data record uses sanitized source ID while preserving exact provenance in content
        ext_msg = next(m.content for m in req.messages if m.content.startswith("External data records:"))
        payload = json.loads(ext_msg.split("\n", 1)[1])
        assert payload["trust"] == "untrusted"
        assert accented_path in payload["content"]

        # Valid synthesis separates cited facts from inferences and saves traceably to vault
        synthesis = research.synthesize(
            session["id"],
            title="Resumo Modelos Locais",
            claims=[
                SynthesisClaim(
                    statement="Execução local utiliza qwen2.5:3b para perfil Knowledge.",
                    source_ref=f"vault:{accented_path}",
                )
            ],
            inferences=["Modelos maiores podem aumentar VRAM acima do limite."],
            open_questions=["Testar quantização alternativa?"],
        )
        assert "## Fatos Citados" in synthesis.markdown
        assert "## Inferências e Lacunas" in synthesis.markdown
        saved = research.save_synthesis_to_vault(synthesis, "sinteses/modelos.md")
        assert saved.verified is True
        assert f"vault:{accented_path}" in saved.source_refs

        # Fabricated or unknown source reference is rejected without touching the vault
        with pytest.raises(ValueError, match="Unverified or fabricated"):
            research.synthesize(
                session["id"],
                title="Síntese Inválida",
                claims=[
                    SynthesisClaim(
                        statement="Dado inventado",
                        source_ref="vault:fonte_inexistente.md",
                    )
                ],
            )
    finally:
        app.stop()


def test_know05_context_economy_selects_relevant_items_within_budget(tmp_path: Path):
    vault_dir = tmp_path / "vault"
    app = _app(tmp_path, vault_dir)
    try:
        for idx in range(16):
            app.vault_manager.create_note(
                f"ruido/culinaria_{idx:02d}.md",
                f"# Receita {idx}\n\n"
                + ("Ingredientes de padaria artesanal, farinha, fermento e forno a lenha. " * 12),
            )
        app.vault_manager.create_note(
            "tecnico/hyprland_pipewire.md",
            "# Hyprland e PipeWire\n\nPipeWire controla captura de áudio em baixa latência no Arch Linux.\n",
        )
        app.vault_manager.create_note(
            "tecnico/sqlite_wal.md",
            "# SQLite WAL\n\nModo WAL permite concorrência segura no banco local OROS.\n",
        )

        session = app.research_mode.start_session("Áudio PipeWire")
        app.research_mode.checkpoint(
            session["id"],
            summary="Configuração inicial de PipeWire validada.",
            key_facts=[CitedFact("PipeWire usa node.latency.", "tecnico/hyprland_pipewire.md")],
        )
        history = [
            ModelMessage(
                role="user" if i % 2 == 0 else "assistant",
                content=f"Histórico antigo turno {i}: " + ("detalhe longo irrelevante " * 15),
            )
            for i in range(12)
        ]

        bundle = app.knowledge_context_manager.build_context(
            session["id"],
            "Como funciona captura de áudio no PipeWire e SQLite WAL?",
            history=history,
            limit=3,
        )
        assert bundle.total_chars <= bundle.budget_chars
        assert bundle.total_chars < bundle.raw_candidate_chars
        assert len(bundle.recent_turns) <= app.knowledge_context_manager.max_recent_turns
        retrieved_refs = {chunk.source_ref for chunk in bundle.retrieved}
        assert "vault:tecnico/hyprland_pipewire.md" in retrieved_refs
        assert "vault:tecnico/sqlite_wal.md" in retrieved_refs
        assert not any("culinaria_" in ref for ref in retrieved_refs)
        assert any(item.kind == "checkpoint_summary" for item in bundle.context_items)
    finally:
        app.stop()
