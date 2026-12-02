"""Research & documentation mode with source-grounded synthesis, web gateway, and checkpoints."""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterable, Sequence

from backend.cognition.engine import CognitiveEngine
from backend.cognition.tool_use import ToolRegistry
from backend.config.config_manager import ConfigManager
from backend.contracts.common import make_id, utc_now
from backend.contracts.models import ModelMessage, ModelProfile
from backend.contracts.tasks import Task
from backend.contracts.tools import ToolCallRequest
from backend.core.protocols import EvidenceStoreProtocol
from backend.infrastructure.persistence.repositories.knowledge import SQLiteKnowledgeRepository
from backend.knowledge.context_manager import (
    CitedFact,
    ContextBundle,
    KnowledgeContextManager,
)
from backend.knowledge.retrieval.retriever import RetrievedChunk, SourceRecord
from backend.knowledge.session_files import (
    CheckpointIntegrityError,
    IntegrityReport,
    RecoveredResearchState,
    ResearchSessionFiles,
)
from backend.knowledge.vault_manager import VaultManager, VaultOperationResult
from backend.security.execution_gateway import ExecutionGateway
from backend.vault import VaultError

if TYPE_CHECKING:
    from backend.runtime.background.task_scheduler import BackgroundExecutionRuntime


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
    web_status: str | None = None
    web_error: str | None = None
    web_evidence_id: str | None = None
    web_action_ref: str | None = None


def _default_research_state(
    topic: str,
    *,
    objective: str | None = None,
    hypotheses: Iterable[dict[str, Any] | str] = (),
) -> dict[str, Any]:
    now = utc_now().isoformat()
    normalized_hyps: list[dict[str, Any]] = []
    for item in hypotheses:
        if isinstance(item, dict):
            stmt = str(item.get("statement") or "").strip()
            if not stmt:
                continue
            normalized_hyps.append(
                {
                    "id": str(item.get("id") or make_id("hyp")),
                    "statement": stmt,
                    "status": str(item.get("status") or "active"),
                    "rationale": str(item.get("rationale") or ""),
                    "source_refs": [str(s) for s in (item.get("source_refs") or ())],
                    "created_at": str(item.get("created_at") or now),
                    "updated_at": str(item.get("updated_at") or now),
                }
            )
        else:
            stmt = str(item).strip()
            if stmt:
                normalized_hyps.append(
                    {
                        "id": make_id("hyp"),
                        "statement": stmt,
                        "status": "active",
                        "rationale": "",
                        "source_refs": [],
                        "created_at": now,
                        "updated_at": now,
                    }
                )
    return {
        "objective": (objective or topic).strip(),
        "researched_queries": [],
        "hypotheses": normalized_hyps,
        "decisions": [],
        "sources": [],
        "findings": [],
    }


def _extract_research_state(session: dict[str, Any]) -> dict[str, Any]:
    meta = dict(session.get("metadata") or {})
    raw = meta.get("research_state")
    if isinstance(raw, dict):
        return {
            "objective": str(raw.get("objective") or session.get("topic") or ""),
            "researched_queries": list(raw.get("researched_queries") or []),
            "hypotheses": [dict(item) for item in (raw.get("hypotheses") or []) if isinstance(item, dict)],
            "decisions": [dict(item) for item in (raw.get("decisions") or []) if isinstance(item, dict)],
            "sources": [dict(item) for item in (raw.get("sources") or []) if isinstance(item, dict)],
            "findings": [dict(item) for item in (raw.get("findings") or []) if isinstance(item, dict)],
        }
    return _default_research_state(str(session.get("topic") or ""))


class ResearchMode:
    """Coordinate persistent research sessions, gateway web research, checkpoints, synthesis, and vault storage."""

    def __init__(
        self,
        knowledge_store: SQLiteKnowledgeRepository,
        context_manager: KnowledgeContextManager,
        vault_manager: VaultManager,
        *,
        cognitive_engine: CognitiveEngine | None = None,
        config_manager: ConfigManager | None = None,
        tool_registry: ToolRegistry | None = None,
        execution_gateway: ExecutionGateway | None = None,
        evidences: EvidenceStoreProtocol | None = None,
        research_sessions_dir: Path | str | None = None,
        background_runtime: "BackgroundExecutionRuntime | None" = None,
    ) -> None:
        self._store = knowledge_store
        self.context_manager = context_manager
        self.vault_manager = vault_manager
        self._cognitive_engine = cognitive_engine
        self._config = config_manager
        self._tool_registry = tool_registry
        self._gateway = execution_gateway
        self._evidences = evidences
        self._background_runtime = background_runtime
        self._session_files = (
            ResearchSessionFiles(research_sessions_dir)
            if research_sessions_dir is not None
            else None
        )
        self._lock = threading.RLock()

    def attach_background_runtime(self, runtime: "BackgroundExecutionRuntime") -> None:
        """Attach BackgroundExecutionRuntime so ResearchMode can enqueue long-running tasks."""
        self._background_runtime = runtime

    def _require_session(self, session_id: str) -> dict[str, Any]:
        session = self._store.get_session(session_id)
        if session is None:
            raise KeyError(session_id)
        return session

    def _snapshot_payload(
        self,
        session: dict[str, Any],
        state: dict[str, Any],
        *,
        sequence: int,
    ) -> dict[str, Any]:
        return {
            "session_id": session["id"],
            "topic": session["topic"],
            "objective": state.get("objective") or session["topic"],
            "status": session.get("status", "active"),
            "sequence": sequence,
            "running_summary": session.get("running_summary", ""),
            "open_questions": list(session.get("open_questions") or []),
            "researched_queries": list(state.get("researched_queries") or []),
            "hypotheses": list(state.get("hypotheses") or []),
            "decisions": list(state.get("decisions") or []),
            "sources": list(state.get("sources") or []),
            "findings": list(state.get("findings") or []),
            "created_at": session.get("created_at", ""),
            "updated_at": session.get("updated_at", ""),
        }

    def _persist_state(
        self,
        session: dict[str, Any],
        state: dict[str, Any],
        *,
        sequence: int | None = None,
        open_questions: Iterable[str] | None = None,
        status: str | None = None,
        running_summary: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        checkpoints = self._store.list_checkpoints(session["id"])
        resolved_seq = (
            sequence
            if sequence is not None
            else (checkpoints[-1]["sequence"] if checkpoints else 0)
        )
        meta = dict(session.get("metadata") or {})
        meta["research_state"] = state
        updated_session = {
            **session,
            "status": status or session.get("status", "active"),
            "running_summary": running_summary
            if running_summary is not None
            else session.get("running_summary", ""),
            "open_questions": (
                list(dict.fromkeys(str(q).strip() for q in open_questions if str(q).strip()))
                if open_questions is not None
                else list(session.get("open_questions") or [])
            ),
            "metadata": meta,
            "updated_at": utc_now().isoformat(),
        }
        snapshot_info: dict[str, Any] | None = None
        if self._session_files is not None:
            snapshot_info = self._session_files.write_session_snapshot(
                self._snapshot_payload(updated_session, state, sequence=resolved_seq)
            )
            meta["last_checkpoint_sequence"] = resolved_seq
            meta["checkpoint_manifest_sha256"] = snapshot_info["manifest_sha256"]
            meta["session_dir"] = snapshot_info["session_dir"]
            updated_session["metadata"] = meta

        saved = self._store.save_session(updated_session)
        return saved, snapshot_info

    def start_session(
        self,
        topic: str,
        *,
        session_id: str | None = None,
        objective: str | None = None,
        open_questions: Iterable[str] = (),
        hypotheses: Iterable[dict[str, Any] | str] = (),
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        clean = topic.strip()
        if not clean:
            raise ValueError("Research topic is required")
        with self._lock:
            meta = dict(metadata or {})
            if "research_state" not in meta:
                meta["research_state"] = _default_research_state(
                    clean, objective=objective, hypotheses=hypotheses
                )
            questions = list(
                dict.fromkeys(str(q).strip() for q in open_questions if str(q).strip())
            )
            saved = self._store.save_session(
                {
                    "id": session_id,
                    "topic": clean,
                    "status": "active",
                    "open_questions": questions,
                    "metadata": meta,
                }
            )
            if self._session_files is not None:
                state = _extract_research_state(saved)
                saved, _ = self._persist_state(saved, state, sequence=0)
            return saved

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        return self._store.get_session(session_id)

    def list_sessions(self, *, status: str | None = None) -> list[dict[str, Any]]:
        return self._store.list_sessions(status=status)

    def add_hypothesis(
        self,
        session_id: str,
        statement: str,
        *,
        status: str = "active",
        rationale: str = "",
        source_refs: Sequence[str] = (),
    ) -> dict[str, Any]:
        clean = statement.strip()
        if not clean:
            raise ValueError("Hypothesis statement is required")
        if status not in {"active", "confirmed", "discarded"}:
            raise ValueError(f"Invalid hypothesis status: {status}")
        with self._lock:
            session = self._require_session(session_id)
            state = _extract_research_state(session)
            now = utc_now().isoformat()
            entry = {
                "id": make_id("hyp"),
                "statement": clean,
                "status": status,
                "rationale": rationale.strip(),
                "source_refs": [str(r).strip() for r in source_refs if str(r).strip()],
                "created_at": now,
                "updated_at": now,
            }
            state["hypotheses"].append(entry)
            self._persist_state(session, state)
            return entry

    def discard_hypothesis(
        self,
        session_id: str,
        hypothesis_ref: str,
        *,
        reason: str,
        source_refs: Sequence[str] = (),
    ) -> dict[str, Any]:
        clean_reason = reason.strip()
        if not clean_reason:
            raise ValueError("Discard reason is required")
        ref = hypothesis_ref.strip()
        with self._lock:
            session = self._require_session(session_id)
            state = _extract_research_state(session)
            now = utc_now().isoformat()
            target: dict[str, Any] | None = None
            for item in state["hypotheses"]:
                if item.get("id") == ref or item.get("statement") == ref:
                    target = item
                    break
            if target is None:
                raise KeyError(hypothesis_ref)
            merged_refs = list(
                dict.fromkeys(
                    [
                        *(target.get("source_refs") or []),
                        *(str(r).strip() for r in source_refs if str(r).strip()),
                    ]
                )
            )
            target["status"] = "discarded"
            target["rationale"] = clean_reason
            target["source_refs"] = merged_refs
            target["updated_at"] = now
            self._persist_state(session, state)
            return target

    def record_decision(
        self,
        session_id: str,
        decision: str,
        *,
        rationale: str,
        source_refs: Sequence[str] = (),
        evidence_ids: Sequence[str] = (),
    ) -> dict[str, Any]:
        clean_dec = decision.strip()
        if not clean_dec:
            raise ValueError("Decision text is required")
        with self._lock:
            session = self._require_session(session_id)
            state = _extract_research_state(session)
            entry = {
                "id": make_id("dec"),
                "decision": clean_dec,
                "rationale": rationale.strip(),
                "source_refs": [str(r).strip() for r in source_refs if str(r).strip()],
                "evidence_ids": [str(e).strip() for e in evidence_ids if str(e).strip()],
                "created_at": utc_now().isoformat(),
            }
            state["decisions"].append(entry)
            self._persist_state(session, state)
            return entry

    def record_source(
        self,
        session_id: str,
        *,
        source_ref: str,
        title: str,
        kind: str,
        url: str | None = None,
        snippet: str = "",
        evidence_id: str | None = None,
        action_ref: str | None = None,
        verified: bool = True,
    ) -> dict[str, Any]:
        clean_ref = source_ref.strip()
        if not clean_ref:
            raise ValueError("source_ref is required")
        with self._lock:
            session = self._require_session(session_id)
            state = _extract_research_state(session)
            now = utc_now().isoformat()
            payload = {
                "source_ref": clean_ref,
                "title": title.strip() or clean_ref,
                "kind": kind.strip() or "unknown",
                "url": url.strip() if url else None,
                "snippet": snippet.strip()[:600],
                "evidence_id": evidence_id,
                "action_ref": action_ref,
                "verified": bool(verified),
                "captured_at": now,
            }
            for idx, existing in enumerate(state["sources"]):
                if existing.get("source_ref") == clean_ref:
                    state["sources"][idx] = {
                        **existing,
                        **{k: v for k, v in payload.items() if v is not None},
                    }
                    self._persist_state(session, state)
                    return state["sources"][idx]
            state["sources"].append(payload)
            self._persist_state(session, state)
            return payload

    def record_finding(
        self,
        session_id: str,
        summary: str,
        *,
        query: str = "",
        source_refs: Sequence[str] = (),
        evidence_ids: Sequence[str] = (),
    ) -> dict[str, Any]:
        clean_summary = summary.strip()
        if not clean_summary:
            raise ValueError("Finding summary is required")
        with self._lock:
            session = self._require_session(session_id)
            state = _extract_research_state(session)
            entry = {
                "id": make_id("fnd"),
                "summary": clean_summary,
                "query": query.strip(),
                "source_refs": list(dict.fromkeys(str(r).strip() for r in source_refs if str(r).strip())),
                "evidence_ids": list(dict.fromkeys(str(e).strip() for e in evidence_ids if str(e).strip())),
                "created_at": utc_now().isoformat(),
            }
            state["findings"].append(entry)
            self._persist_state(session, state)
            return entry

    def _execute_gateway_web_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        task_id: str | None = None,
    ) -> tuple[str, bool, Any, str | None, str | None, str | None]:
        resolved_task = (task_id or "").strip() or make_id("webtask")
        req = ToolCallRequest(
            call_id=make_id("call"),
            tool_name=tool_name,
            arguments=arguments,
            specialist="knowledge",
            task_id=resolved_task,
        )
        if self._tool_registry is not None:
            if getattr(self._tool_registry, "_gateway", None) is None:
                raise RuntimeError("Web tools require an ExecutionGateway-backed ToolRegistry")
            obs = self._tool_registry.execute(
                req,
                allowed_names={tool_name},
                task_id=resolved_task,
                specialist="knowledge",
            )
            return (
                obs.status,
                obs.allowed,
                obs.result,
                obs.error,
                obs.action_ref,
                obs.evidence_id,
            )
        if self._gateway is not None:
            gw_out = self._gateway.execute_tool_request(req)
            return (
                gw_out.status.value,
                gw_out.allowed,
                gw_out.result,
                gw_out.error,
                gw_out.action_ref,
                gw_out.evidence_id,
            )
        raise RuntimeError("Web search requires an ExecutionGateway or gateway-backed ToolRegistry")

    def _extract_failure_detail(self, evidence_id: str | None, fallback_error: str | None) -> str:
        if evidence_id and self._evidences is not None:
            record = self._evidences.get(evidence_id)
            if record is not None and record.observed_result:
                try:
                    parsed = json.loads(record.observed_result)
                    if isinstance(parsed, dict) and parsed.get("error"):
                        return str(parsed["error"])
                except (json.JSONDecodeError, TypeError):
                    pass
        return fallback_error or "Web tool execution failed"

    def web_search(
        self,
        session_id: str,
        query: str,
        *,
        max_results: int = 5,
        task_id: str | None = None,
    ) -> dict[str, Any]:
        """Execute a web search strictly through ExecutionGateway and register verified sources."""
        self._require_session(session_id)
        status, allowed, result, error, action_ref, evidence_id = (
            self._execute_gateway_web_tool(
                "web_search",
                {"query": query.strip(), "max_results": max_results},
                task_id=task_id,
            )
        )
        if not allowed or status not in {"completed", "partially_completed"} or not isinstance(result, dict):
            return {
                "ok": False,
                "status": status,
                "allowed": allowed,
                "error": self._extract_failure_detail(evidence_id, error),
                "action_ref": action_ref,
                "evidence_id": evidence_id,
                "results": [],
                "source_records": [],
            }

        results = list(result.get("results") or [])
        source_records: list[SourceRecord] = []
        for item in results:
            if not isinstance(item, dict):
                continue
            source_ref = str(item.get("source_ref") or f"web:{item.get('url', '')}")
            title = str(item.get("title") or source_ref)
            url = str(item.get("url") or "")
            snippet = str(item.get("snippet") or "")
            isolated_record = str(item.get("isolated_record") or snippet)
            self.record_source(
                session_id,
                source_ref=source_ref,
                title=title,
                kind="web",
                url=url,
                snippet=snippet,
                evidence_id=evidence_id,
                action_ref=action_ref,
                verified=True,
            )
            source_records.append(
                SourceRecord(
                    source_ref=source_ref,
                    kind="web",
                    title=title,
                    content=isolated_record,
                    metadata={
                        "url": url,
                        "trust": "untrusted",
                        "evidence_id": evidence_id,
                        "action_ref": action_ref,
                        "sha256": item.get("sha256"),
                    },
                )
            )
        self.context_manager.retriever.invalidate_cache()
        return {
            "ok": True,
            "status": status,
            "allowed": allowed,
            "error": None,
            "action_ref": action_ref,
            "evidence_id": evidence_id,
            "results": results,
            "source_records": source_records,
        }

    def web_extract(
        self,
        session_id: str,
        url: str,
        *,
        max_chars: int = 6000,
        task_id: str | None = None,
    ) -> dict[str, Any]:
        """Extract web page content strictly through ExecutionGateway and register source."""
        self._require_session(session_id)
        status, allowed, result, error, action_ref, evidence_id = (
            self._execute_gateway_web_tool(
                "web_extract",
                {"url": url.strip(), "max_chars": max_chars},
                task_id=task_id,
            )
        )
        if not allowed or status not in {"completed", "partially_completed"} or not isinstance(result, dict):
            return {
                "ok": False,
                "status": status,
                "allowed": allowed,
                "error": self._extract_failure_detail(evidence_id, error),
                "action_ref": action_ref,
                "evidence_id": evidence_id,
                "result": None,
                "source_record": None,
            }

        source_ref = str(result.get("source_ref") or f"web:{url}")
        title = str(result.get("title") or source_ref)
        snippet = str(result.get("snippet") or result.get("text") or "")[:400]
        self.record_source(
            session_id,
            source_ref=source_ref,
            title=title,
            kind="web",
            url=str(result.get("url") or url),
            snippet=snippet,
            evidence_id=evidence_id,
            action_ref=action_ref,
            verified=True,
        )
        record = SourceRecord(
            source_ref=source_ref,
            kind="web",
            title=title,
            content=str(result.get("isolated_record") or snippet),
            metadata={
                "url": result.get("url") or url,
                "trust": "untrusted",
                "evidence_id": evidence_id,
                "action_ref": action_ref,
                "sha256": result.get("sha256"),
            },
        )
        self.context_manager.retriever.invalidate_cache()
        return {
            "ok": True,
            "status": status,
            "allowed": allowed,
            "error": None,
            "action_ref": action_ref,
            "evidence_id": evidence_id,
            "result": result,
            "source_record": record,
        }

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
        with self._lock:
            saved_chk = self.context_manager.create_checkpoint(
                session_id,
                summary=summary,
                key_facts=key_facts,
                source_refs=source_refs,
                open_questions=open_questions,
                turn_count=turn_count,
            )
            session = self._require_session(session_id)
            state = _extract_research_state(session)
            _, snapshot_info = self._persist_state(
                session, state, sequence=int(saved_chk["sequence"])
            )
            if snapshot_info is not None:
                return {**saved_chk, "checkpoint_files": snapshot_info}
            return saved_chk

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
        persist_checkpoint: bool = False,
        use_web: bool = False,
        max_web_results: int = 3,
        task_id: str | None = None,
    ) -> ResearchStepResult:
        extra_list = list(extra_sources)
        web_status: str | None = None
        web_error: str | None = None
        web_evidence_id: str | None = None
        web_action_ref: str | None = None

        if use_web:
            web_outcome = self.web_search(
                session_id, query, max_results=max_web_results, task_id=task_id
            )
            web_status = str(web_outcome["status"])
            web_error = web_outcome.get("error")
            web_evidence_id = web_outcome.get("evidence_id")
            web_action_ref = web_outcome.get("action_ref")
            if web_outcome["ok"]:
                extra_list.extend(web_outcome["source_records"])

        bundle = self.context_manager.build_context(
            session_id,
            query,
            history=history,
            include_vault=include_vault,
            extra_sources=extra_list,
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
            if web_error:
                lines.append(f"Aviso de busca web ({web_status}): {web_error}")
            answer = "\n".join(lines)

        query_completed = not use_web or web_status in {"completed", "partially_completed"}
        with self._lock:
            if bundle.retrieved:
                evidence_ids = [web_evidence_id] if web_evidence_id else []
                for chunk in bundle.retrieved[:3]:
                    if chunk.kind == "vault":
                        self.record_source(
                            session_id,
                            source_ref=chunk.source_ref,
                            title=chunk.title,
                            kind="vault",
                            snippet=chunk.snippet,
                            verified=True,
                        )
                session = self._require_session(session_id)
                state = _extract_research_state(session)
                top_summary = "; ".join(
                    f"[{chunk.source_ref}] {chunk.snippet[:160]}"
                    for chunk in bundle.retrieved[:2]
                )
                state["findings"].append(
                    {
                        "id": make_id("fnd"),
                        "summary": top_summary,
                        "query": bundle.query,
                        "source_refs": list(cited_sources),
                        "evidence_ids": evidence_ids,
                        "created_at": utc_now().isoformat(),
                    }
                )
            else:
                session = self._require_session(session_id)
                state = _extract_research_state(session)
            if query_completed and bundle.query not in state["researched_queries"]:
                state["researched_queries"].append(bundle.query)
            self._persist_state(session, state)

        created_chk: dict[str, Any] | None = None
        if auto_checkpoint or persist_checkpoint:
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
            web_status=web_status,
            web_error=web_error,
            web_evidence_id=web_evidence_id,
            web_action_ref=web_action_ref,
        )

    def verify_session_integrity(self, session_id: str) -> IntegrityReport:
        """Verify Markdown checkpoint files against their manifest and SQLite metadata."""
        session = self._require_session(session_id)
        if self._session_files is None:
            checkpoints = self._store.list_checkpoints(session_id)
            last_seq = checkpoints[-1]["sequence"] if checkpoints else 0
            return IntegrityReport(
                valid=True,
                session_id=session_id,
                session_dir="",
                last_sequence=last_seq,
                manifest_sha256=None,
            )
        meta = dict(session.get("metadata") or {})
        expected_seq = meta.get("last_checkpoint_sequence")
        expected_manifest = meta.get("checkpoint_manifest_sha256")
        return self._session_files.verify_integrity(
            session_id,
            expected_sequence=int(expected_seq) if expected_seq is not None else None,
            expected_manifest_sha256=str(expected_manifest)
            if expected_manifest is not None
            else None,
        )

    def resume_session(
        self,
        session_id: str,
        *,
        allow_sqlite_fallback: bool = True,
    ) -> RecoveredResearchState:
        """Recover a research session from ``research_session/*.md`` or SQLite fallback."""
        session = self._require_session(session_id)
        meta = dict(session.get("metadata") or {})
        expected_seq = meta.get("last_checkpoint_sequence")
        expected_manifest = meta.get("checkpoint_manifest_sha256")

        if self._session_files is not None:
            snapshot, report = self._session_files.load_session_snapshot(
                session_id,
                expected_sequence=int(expected_seq) if expected_seq is not None else None,
                expected_manifest_sha256=str(expected_manifest)
                if expected_manifest is not None
                else None,
            )
            if report.valid and snapshot is not None:
                return self._build_recovered_state(
                    snapshot, integrity=report, recovered_from="markdown_files"
                )
            if not allow_sqlite_fallback:
                raise CheckpointIntegrityError(
                    f"Integrity verification failed for session {session_id}: {'; '.join(report.errors)}",
                    report=report,
                )
            fallback_payload = self._rebuild_from_sqlite(session)
            return self._build_recovered_state(
                fallback_payload, integrity=report, recovered_from="sqlite_fallback"
            )

        sqlite_payload = self._rebuild_from_sqlite(session)
        report = IntegrityReport(
            valid=True,
            session_id=session_id,
            session_dir="",
            last_sequence=int(sqlite_payload.get("sequence") or 0),
        )
        return self._build_recovered_state(
            sqlite_payload, integrity=report, recovered_from="sqlite_only"
        )

    def _rebuild_from_sqlite(self, session: dict[str, Any]) -> dict[str, Any]:
        checkpoints = self._store.list_checkpoints(session["id"])
        state = _extract_research_state(session)
        seq = checkpoints[-1]["sequence"] if checkpoints else 0
        if not state["findings"] and checkpoints:
            rebuilt_findings: list[dict[str, Any]] = []
            for chk in checkpoints:
                for idx, item in enumerate(chk.get("key_facts") or []):
                    if isinstance(item, dict) and item.get("fact"):
                        rebuilt_findings.append(
                            {
                                "id": f"{chk['id']}_{idx}",
                                "summary": str(item["fact"]),
                                "query": "",
                                "source_refs": [str(item["source_ref"])]
                                if item.get("source_ref")
                                else list(chk.get("source_refs") or []),
                                "evidence_ids": [],
                                "created_at": str(chk.get("created_at") or ""),
                            }
                        )
            state["findings"] = rebuilt_findings
        return self._snapshot_payload(session, state, sequence=seq)

    @staticmethod
    def _build_recovered_state(
        payload: dict[str, Any],
        *,
        integrity: IntegrityReport,
        recovered_from: str,
    ) -> RecoveredResearchState:
        hyps = [dict(h) for h in (payload.get("hypotheses") or []) if isinstance(h, dict)]
        active = tuple(h for h in hyps if h.get("status", "active") == "active")
        discarded = tuple(h for h in hyps if h.get("status") == "discarded")
        confirmed = tuple(h for h in hyps if h.get("status") == "confirmed")
        return RecoveredResearchState(
            session_id=str(payload.get("session_id") or ""),
            topic=str(payload.get("topic") or ""),
            objective=str(payload.get("objective") or payload.get("topic") or ""),
            status=str(payload.get("status") or "active"),
            last_sequence=int(payload.get("sequence") or 0),
            running_summary=str(payload.get("running_summary") or ""),
            researched_queries=tuple(str(q) for q in (payload.get("researched_queries") or [])),
            findings=tuple(dict(f) for f in (payload.get("findings") or []) if isinstance(f, dict)),
            active_hypotheses=active,
            discarded_hypotheses=discarded,
            confirmed_hypotheses=confirmed,
            decisions=tuple(dict(d) for d in (payload.get("decisions") or []) if isinstance(d, dict)),
            sources=tuple(dict(s) for s in (payload.get("sources") or []) if isinstance(s, dict)),
            open_questions=tuple(str(q) for q in (payload.get("open_questions") or [])),
            integrity=integrity,
            recovered_from=recovered_from,
        )

    def submit_background_research(
        self,
        *,
        queries: Sequence[str],
        topic: str | None = None,
        session_id: str | None = None,
        objective: str | None = None,
        use_web: bool = True,
        max_web_results: int = 3,
        save_to_vault_path: str | None = None,
        update_vault_index: bool = False,
        step_delay_seconds: float = 0.0,
        conversation_session_id: str | None = None,
        priority: int = 3,
    ) -> tuple[Task, str]:
        """Enqueue a multi-step research session in BackgroundExecutionRuntime."""
        if self._background_runtime is None:
            raise RuntimeError("BackgroundExecutionRuntime is not attached to ResearchMode")
        clean_queries = [str(q).strip() for q in queries if str(q).strip()]
        if not clean_queries:
            raise ValueError("At least one research query is required")

        if session_id is None:
            resolved_topic = (topic or clean_queries[0]).strip()
            session = self.start_session(resolved_topic, objective=objective)
            resolved_session_id = session["id"]
        else:
            session = self._require_session(session_id)
            resolved_session_id = session["id"]

        task = Task(
            description=f"Pesquisa ({session['topic']}): {len(clean_queries)} consultas",
            origin="knowledge.research_mode",
            priority=priority,
            session_id=conversation_session_id,
        )
        queued, _ = self._background_runtime.submit_task(
            task,
            handler_name="knowledge_research",
            handler_args={
                "session_id": resolved_session_id,
                "queries": clean_queries,
                "use_web": use_web,
                "max_web_results": max_web_results,
                "save_to_vault_path": save_to_vault_path,
                "update_vault_index": update_vault_index,
                "step_delay_seconds": float(step_delay_seconds),
            },
            recoverable=True,
            idempotent=True,
            pausable=True,
        )
        return queued, resolved_session_id

    def _known_sources(
        self, session_id: str, available_sources: Iterable[str]
    ) -> set[str]:
        known = {str(src).strip() for src in available_sources if str(src).strip()}
        session = self._store.get_session(session_id)
        if session is not None:
            state = _extract_research_state(session)
            for src in state.get("sources", []):
                ref = str(src.get("source_ref") or "").strip()
                if ref and src.get("verified", True):
                    known.add(ref)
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
        title: str | None = None,
        claims: Sequence[SynthesisClaim] | None = None,
        available_sources: Iterable[str] = (),
        inferences: Sequence[str] = (),
        open_questions: Sequence[str] | None = None,
    ) -> ResearchSynthesis:
        session = self._require_session(session_id)
        clean_title = (title if title is not None else f"Síntese: {session['topic']}").strip()
        if not clean_title:
            raise ValueError("Synthesis title is required")

        known = self._known_sources(session_id, available_sources)
        if claims is None:
            auto_claims: list[SynthesisClaim] = []
            state = _extract_research_state(session)
            for finding in state.get("findings", []):
                refs = [r for r in (finding.get("source_refs") or []) if r in known]
                if refs and finding.get("summary"):
                    auto_claims.append(
                        SynthesisClaim(statement=str(finding["summary"]), source_ref=refs[0])
                    )
            if not auto_claims:
                for chk in self._store.list_checkpoints(session_id):
                    for fact in chk.get("key_facts", []):
                        ref = str(fact.get("source_ref") or "").strip()
                        stmt = str(fact.get("fact") or "").strip()
                        if stmt and ref in known:
                            auto_claims.append(SynthesisClaim(statement=stmt, source_ref=ref))
            claims_to_verify: Sequence[SynthesisClaim] = auto_claims
        else:
            claims_to_verify = claims

        verified_claims: list[SynthesisClaim] = []
        sources_used: list[str] = []
        seen_sources: set[str] = set()
        for claim in claims_to_verify:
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
        resolved_questions = (
            session.get("open_questions", ()) if open_questions is None else open_questions
        )
        clean_questions = tuple(str(q).strip() for q in resolved_questions if str(q).strip())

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
