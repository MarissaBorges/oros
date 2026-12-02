"""Research & documentation mode with source-grounded synthesis and checkpoints."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Sequence

from backend.cognition.engine import CognitiveEngine
from backend.config.config_manager import ConfigManager
from backend.contracts.models import ModelMessage, ModelProfile
from backend.infrastructure.persistence.repositories.knowledge import SQLiteKnowledgeRepository
from backend.knowledge.context_manager import (
    CitedFact,
    ContextBundle,
    KnowledgeContextManager,
)
from backend.knowledge.retrieval.retriever import RetrievedChunk, SourceRecord
from backend.knowledge.vault_manager import VaultManager, VaultOperationResult
from backend.vault import VaultError


@dataclass(frozen=True)
class SynthesisClaim:
    """Factual claim in a synthesis backed by a verified source reference."""

    statement: str
    source_ref: str


@dataclass(frozen=True)
class ResearchSynthesis:
    """Structured synthesis separating cited facts from inferences and open questions."""

    session_id: str
    topic: str
    title: str
    cited_facts: tuple[SynthesisClaim, ...]
    inferences: tuple[str, ...]
    open_questions: tuple[str, ...]
    sources_used: tuple[str, ...]
    markdown: str


@dataclass(frozen=True)
class ResearchStepResult:
    """Outcome of a single Knowledge Mode research turn."""

    session_id: str
    query: str
    answer: str
    profile: ModelProfile
    bundle: ContextBundle
    checkpoint_created: dict[str, Any] | None
    cited_sources: tuple[str, ...]


class ResearchMode:
    """Coordinate persistent research sessions, recall, synthesis, and vault storage."""

    def __init__(
        self,
        knowledge_store: SQLiteKnowledgeRepository,
        context_manager: KnowledgeContextManager,
        vault_manager: VaultManager,
        *,
        cognitive_engine: CognitiveEngine | None = None,
        config_manager: ConfigManager | None = None,
    ) -> None:
        self._store = knowledge_store
        self.context_manager = context_manager
        self.vault_manager = vault_manager
        self._cognitive_engine = cognitive_engine
        self._config = config_manager

    def start_session(
        self,
        topic: str,
        *,
        session_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        clean = topic.strip()
        if not clean:
            raise ValueError("Research topic is required")
        return self._store.save_session(
            {
                "id": session_id,
                "topic": clean,
                "status": "active",
                "metadata": dict(metadata or {}),
            }
        )

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        return self._store.get_session(session_id)

    def list_sessions(self, *, status: str | None = None) -> list[dict[str, Any]]:
        return self._store.list_sessions(status=status)

    def checkpoint(
        self,
        session_id: str,
        *,
        summary: str,
        key_facts: Iterable[CitedFact] = (),
        source_refs: Iterable[str] = (),
        open_questions: Iterable[str] = (),
        turn_count: int = 0,
    ) -> dict[str, Any]:
        return self.context_manager.create_checkpoint(
            session_id,
            summary=summary,
            key_facts=key_facts,
            source_refs=source_refs,
            open_questions=open_questions,
            turn_count=turn_count,
        )

    def recall(
        self,
        query: str,
        *,
        session_id: str | None = None,
        include_vault: bool = True,
        limit: int = 5,
    ) -> list[RetrievedChunk]:
        chunks, _ = self.context_manager.retriever.search(
            query,
            session_id=session_id,
            include_vault=include_vault,
            limit=limit,
        )
        return chunks

    def research(
        self,
        session_id: str,
        query: str,
        *,
        history: Sequence[ModelMessage] = (),
        include_vault: bool = True,
        extra_sources: Iterable[SourceRecord] = (),
        use_model: bool = False,
        auto_checkpoint: bool = False,
    ) -> ResearchStepResult:
        bundle = self.context_manager.build_context(
            session_id,
            query,
            history=history,
            include_vault=include_vault,
            extra_sources=extra_sources,
        )
        cited_sources = tuple(dict.fromkeys(chunk.source_ref for chunk in bundle.retrieved))

        if use_model:
            if self._cognitive_engine is None:
                raise RuntimeError("CognitiveEngine is not configured for model research")
            cog_result = self._cognitive_engine.answer(
                bundle.query,
                profile=ModelProfile.KNOWLEDGE,
                history=list(bundle.recent_turns),
                context=list(bundle.context_items),
            )
            answer = cog_result.answer
        else:
            lines: list[str] = []
            if bundle.running_summary:
                lines.append(f"Resumo acumulado: {bundle.running_summary}")
            if bundle.retrieved:
                lines.append("Evidências recuperadas:")
                for chunk in bundle.retrieved:
                    lines.append(f"- [{chunk.source_ref}] {chunk.snippet}")
            else:
                lines.append("Nenhuma fonte local verificada correspondeu à consulta.")
            answer = "\n".join(lines)

        created_chk: dict[str, Any] | None = None
        if auto_checkpoint:
            older_count = max(0, len(history) - len(bundle.recent_turns))
            older_summary = (
                self.context_manager.compress_turns(history[:older_count], max_chars=400)
                if older_count
                else ""
            )
            top_snippets = " ".join(chunk.snippet[:160] for chunk in bundle.retrieved[:2])
            summary_text = " | ".join(
                part for part in (f"Consulta: {bundle.query}", older_summary, top_snippets) if part
            )
            key_facts = [
                CitedFact(fact=chunk.snippet[:200], source_ref=chunk.source_ref)
                for chunk in bundle.retrieved[:3]
            ]
            created_chk = self.checkpoint(
                session_id,
                summary=summary_text,
                key_facts=key_facts,
                source_refs=cited_sources,
                turn_count=len(history),
            )

        return ResearchStepResult(
            session_id=session_id,
            query=bundle.query,
            answer=answer,
            profile=ModelProfile.KNOWLEDGE,
            bundle=bundle,
            checkpoint_created=created_chk,
            cited_sources=cited_sources,
        )

    def _known_sources(
        self, session_id: str, available_sources: Iterable[str]
    ) -> set[str]:
        known = {str(src).strip() for src in available_sources if str(src).strip()}
        for chk in self._store.list_checkpoints(session_id):
            known.update(str(ref).strip() for ref in chk.get("source_refs", []) if str(ref).strip())
            for fact in chk.get("key_facts", []):
                if isinstance(fact, dict) and fact.get("source_ref"):
                    known.add(str(fact["source_ref"]).strip())
        try:
            for note in self.vault_manager.list_notes():
                known.add(note["path"])
                known.add(f"vault:{note['path']}")
        except VaultError:
            pass
        return known

    def synthesize(
        self,
        session_id: str,
        *,
        title: str,
        claims: Sequence[SynthesisClaim],
        available_sources: Iterable[str] = (),
        inferences: Sequence[str] = (),
        open_questions: Sequence[str] = (),
    ) -> ResearchSynthesis:
        session = self._store.get_session(session_id)
        if session is None:
            raise KeyError(session_id)
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Synthesis title is required")

        known = self._known_sources(session_id, available_sources)
        verified_claims: list[SynthesisClaim] = []
        sources_used: list[str] = []
        seen_sources: set[str] = set()
        for claim in claims:
            stmt = claim.statement.strip()
            ref = claim.source_ref.strip()
            if not stmt:
                raise ValueError("Synthesis claim statement cannot be empty")
            if not ref or ref not in known:
                raise ValueError(f"Unverified or fabricated source reference: {claim.source_ref}")
            verified_claims.append(SynthesisClaim(statement=stmt, source_ref=ref))
            if ref not in seen_sources:
                seen_sources.add(ref)
                sources_used.append(ref)

        clean_inferences = tuple(str(inf).strip() for inf in inferences if str(inf).strip())
        clean_questions = tuple(str(q).strip() for q in open_questions if str(q).strip())

        lines = [f"# {clean_title}", "", "## Fatos Citados"]
        if verified_claims:
            for claim in verified_claims:
                lines.append(f"- {claim.statement} [{claim.source_ref}]")
        else:
            lines.append("- Nenhum fato citado.")

        lines.extend(["", "## Inferências e Lacunas"])
        if clean_inferences:
            for inf in clean_inferences:
                lines.append(f"- Inferência: {inf}")
        if clean_questions:
            for q in clean_questions:
                lines.append(f"- Questão em aberto: {q}")
        if not clean_inferences and not clean_questions:
            lines.append("- Nenhuma inferência ou lacuna registrada.")

        lines.extend(["", "## Fontes"])
        if sources_used:
            for src in sources_used:
                lines.append(f"- `{src}`")
        else:
            lines.append("- Nenhuma fonte registrada.")

        markdown = "\n".join(lines) + "\n"
        return ResearchSynthesis(
            session_id=session_id,
            topic=session["topic"],
            title=clean_title,
            cited_facts=tuple(verified_claims),
            inferences=clean_inferences,
            open_questions=clean_questions,
            sources_used=tuple(sources_used),
            markdown=markdown,
        )

    def save_synthesis_to_vault(
        self,
        synthesis: ResearchSynthesis,
        relative_path: str,
        *,
        overwrite: bool = False,
        justification: str = "",
    ) -> VaultOperationResult:
        result = self.vault_manager.create_note(
            relative_path,
            synthesis.markdown,
            source_refs=synthesis.sources_used,
            metadata={"topic": synthesis.topic, "session_id": synthesis.session_id},
            justification=justification or f"Synthesis: {synthesis.title}",
            overwrite=overwrite,
        )
        self.context_manager.retriever.invalidate_cache()
        return result
