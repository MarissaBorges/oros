"""Persistent Markdown checkpoints and integrity verification for ``research_session/``."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.contracts.common import utc_now

REQUIRED_SESSION_FILES: tuple[str, ...] = (
    "objective.md",
    "hypotheses.md",
    "sources.md",
    "findings.md",
    "decisions.md",
    "checkpoint.md",
)

CONTENT_SESSION_FILES: tuple[str, ...] = REQUIRED_SESSION_FILES[:-1]

_CHECKPOINT_START = "<!-- OROS_CHECKPOINT_JSON_START -->"
_CHECKPOINT_END = "<!-- OROS_CHECKPOINT_JSON_END -->"
_SAFE_SESSION_RE = re.compile(r"[^A-Za-z0-9._-]+")


class CheckpointIntegrityError(RuntimeError):
    """Raised when ``research_session/*.md`` fails integrity verification."""

    def __init__(self, message: str, report: "IntegrityReport | None" = None) -> None:
        super().__init__(message)
        self.report = report


@dataclass(frozen=True)
class ResearchHypothesis:
    id: str
    statement: str
    status: str = "active"
    rationale: str = ""
    source_refs: tuple[str, ...] = ()
    created_at: str = ""
    updated_at: str = ""


@dataclass(frozen=True)
class ResearchDecision:
    id: str
    decision: str
    rationale: str
    source_refs: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    created_at: str = ""


@dataclass(frozen=True)
class ResearchSource:
    source_ref: str
    title: str
    kind: str
    url: str | None = None
    snippet: str = ""
    evidence_id: str | None = None
    action_ref: str | None = None
    verified: bool = True
    captured_at: str = ""


@dataclass(frozen=True)
class ResearchFinding:
    id: str
    summary: str
    query: str = ""
    source_refs: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    created_at: str = ""


@dataclass(frozen=True)
class IntegrityReport:
    valid: bool
    session_id: str
    session_dir: str
    last_sequence: int
    manifest_sha256: str | None = None
    missing_files: tuple[str, ...] = ()
    tampered_files: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()


@dataclass(frozen=True)
class RecoveredResearchState:
    session_id: str
    topic: str
    objective: str
    status: str
    last_sequence: int
    running_summary: str
    researched_queries: tuple[str, ...] = ()
    findings: tuple[dict[str, Any], ...] = ()
    active_hypotheses: tuple[dict[str, Any], ...] = ()
    discarded_hypotheses: tuple[dict[str, Any], ...] = ()
    confirmed_hypotheses: tuple[dict[str, Any], ...] = ()
    decisions: tuple[dict[str, Any], ...] = ()
    sources: tuple[dict[str, Any], ...] = ()
    open_questions: tuple[str, ...] = ()
    integrity: IntegrityReport = field(
        default_factory=lambda: IntegrityReport(
            valid=True,
            session_id="",
            session_dir="",
            last_sequence=0,
        )
    )
    recovered_from: str = "markdown_files"


def _sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def _sanitize_session_id(session_id: str) -> str:
    cleaned = _SAFE_SESSION_RE.sub("_", str(session_id or "").strip()).strip("._")
    if not cleaned:
        raise ValueError("Invalid research session id")
    return cleaned


def _render_objective(state: dict[str, Any]) -> str:
    open_questions = state.get("open_questions") or []
    lines = [
        f"# Objetivo da Pesquisa: {state['topic']}",
        "",
        f"- **Session ID:** `{state['session_id']}`",
        f"- **Status:** `{state.get('status', 'active')}`",
        f"- **Criada em:** {state.get('created_at', '')}",
        f"- **Atualizada em:** {state.get('updated_at', '')}",
        "",
        "## Objetivo Principal",
        "",
        state.get("objective") or state["topic"],
        "",
        "## Perguntas Abertas",
        "",
    ]
    if open_questions:
        lines.extend(f"- {question}" for question in open_questions)
    else:
        lines.append("_Nenhuma pergunta aberta pendente._")
    lines.append("")
    return "\n".join(lines)


def _render_hypotheses(state: dict[str, Any]) -> str:
    hypotheses = list(state.get("hypotheses") or [])
    active = [h for h in hypotheses if h.get("status", "active") == "active"]
    confirmed = [h for h in hypotheses if h.get("status") == "confirmed"]
    discarded = [h for h in hypotheses if h.get("status") == "discarded"]

    lines = [f"# Hipóteses — {state['topic']}", ""]

    def _emit_group(title: str, items: list[dict[str, Any]], empty_msg: str) -> None:
        lines.extend([f"## {title}", ""])
        if not items:
            lines.extend([empty_msg, ""])
            return
        for item in items:
            refs = ", ".join(item.get("source_refs") or ()) or "nenhuma"
            lines.append(f"- **[{item.get('id', 'hyp')}]** {item.get('statement', '')}")
            if item.get("rationale"):
                lines.append(f"  - Motivo/Justificativa: {item['rationale']}")
            lines.append(f"  - Fontes: {refs}")
        lines.append("")

    _emit_group("Hipóteses Ativas", active, "_Nenhuma hipótese ativa registrada._")
    _emit_group("Hipóteses Confirmadas", confirmed, "_Nenhuma hipótese confirmada até o momento._")
    _emit_group("Hipóteses Descartadas", discarded, "_Nenhuma hipótese descartada até o momento._")
    return "\n".join(lines)


def _render_sources(state: dict[str, Any]) -> str:
    sources = list(state.get("sources") or [])
    lines = [f"# Fontes e Referências — {state['topic']}", ""]
    if not sources:
        lines.extend(["_Nenhuma fonte registrada até o momento._", ""])
        return "\n".join(lines)
    for src in sources:
        lines.append(f"## {src.get('title') or src.get('source_ref')}")
        lines.append(f"- **Source Ref:** `{src.get('source_ref', '')}`")
        lines.append(f"- **Tipo:** `{src.get('kind', 'unknown')}`")
        lines.append(f"- **Verificada:** `{bool(src.get('verified', True))}`")
        if src.get("url"):
            lines.append(f"- **URL:** {src['url']}")
        if src.get("evidence_id"):
            lines.append(f"- **Evidence ID:** `{src['evidence_id']}`")
        if src.get("action_ref"):
            lines.append(f"- **Action Ref:** `{src['action_ref']}`")
        if src.get("captured_at"):
            lines.append(f"- **Capturada em:** {src['captured_at']}")
        if src.get("snippet"):
            lines.extend(["- **Trecho:**", f"  > {str(src['snippet']).replace(chr(10), ' ')[:400]}"])
        lines.append("")
    return "\n".join(lines)


def _render_findings(state: dict[str, Any]) -> str:
    queries = list(state.get("researched_queries") or [])
    findings = list(state.get("findings") or [])
    lines = [
        f"# Descobertas e O Que Já Foi Pesquisado — {state['topic']}",
        "",
        "## Consultas Já Executadas",
        "",
    ]
    if queries:
        lines.extend(f"- {q}" for q in queries)
    else:
        lines.append("_Nenhuma consulta executada até o momento._")
    lines.extend(["", "## Achados Registrados", ""])
    if findings:
        for item in findings:
            refs = ", ".join(item.get("source_refs") or ()) or "nenhuma"
            evids = ", ".join(item.get("evidence_ids") or ()) or "nenhuma"
            lines.append(f"- **[{item.get('id', 'fnd')}]** {item.get('summary', '')}")
            if item.get("query"):
                lines.append(f"  - Consulta: {item['query']}")
            lines.append(f"  - Fontes: {refs}")
            lines.append(f"  - Evidências: {evids}")
    else:
        lines.append("_Nenhum achado registrado até o momento._")
    lines.append("")
    return "\n".join(lines)


def _render_decisions(state: dict[str, Any]) -> str:
    decisions = list(state.get("decisions") or [])
    lines = [f"# Decisões de Pesquisa — {state['topic']}", ""]
    if not decisions:
        lines.extend(["_Nenhuma decisão registrada até o momento._", ""])
        return "\n".join(lines)
    for item in decisions:
        refs = ", ".join(item.get("source_refs") or ()) or "nenhuma"
        evids = ", ".join(item.get("evidence_ids") or ()) or "nenhuma"
        lines.append(f"- **[{item.get('id', 'dec')}]** {item.get('decision', '')}")
        lines.append(f"  - Justificativa: {item.get('rationale', '')}")
        lines.append(f"  - Fontes: {refs}")
        lines.append(f"  - Evidências: {evids}")
        if item.get("created_at"):
            lines.append(f"  - Data: {item['created_at']}")
    lines.append("")
    return "\n".join(lines)


def _render_checkpoint(
    state: dict[str, Any],
    file_hashes: dict[str, str],
    manifest_sha256: str,
) -> str:
    queries = list(state.get("researched_queries") or [])
    discarded = [h for h in (state.get("hypotheses") or []) if h.get("status") == "discarded"]
    decisions = list(state.get("decisions") or [])
    sources = list(state.get("sources") or [])
    open_questions = list(state.get("open_questions") or [])

    envelope = {
        "version": 1,
        "manifest_sha256": manifest_sha256,
        "file_hashes": file_hashes,
        "state": state,
    }

    lines = [
        "---",
        f"session_id: {state['session_id']}",
        f"topic: {json.dumps(state['topic'], ensure_ascii=False)}",
        f"status: {state.get('status', 'active')}",
        f"sequence: {int(state.get('sequence', 0))}",
        f"updated_at: {state.get('updated_at', '')}",
        f"manifest_sha256: {manifest_sha256}",
        "---",
        "",
        f"# Checkpoint #{int(state.get('sequence', 0))} — {state['topic']}",
        "",
        "## Resumo Corrente",
        "",
        state.get("running_summary") or "_Sem resumo consolidado ainda._",
        "",
        f"- **Consultas pesquisadas:** {len(queries)}",
        f"- **Descobertas registradas:** {len(state.get('findings') or [])}",
        f"- **Hipóteses descartadas:** {len(discarded)}",
        f"- **Decisões tomadas:** {len(decisions)}",
        f"- **Fontes registradas:** {len(sources)}",
        f"- **Perguntas abertas:** {len(open_questions)}",
        "",
        "## Integridade dos Arquivos",
        "",
    ]
    for fname, digest in sorted(file_hashes.items()):
        lines.append(f"- `{fname}`: `{digest}`")
    lines.extend(
        [
            "",
            _CHECKPOINT_START,
            "```json",
            json.dumps(envelope, indent=2, sort_keys=True, ensure_ascii=False),
            "```",
            _CHECKPOINT_END,
            "",
        ]
    )
    return "\n".join(lines)


def _extract_checkpoint_envelope(markdown_text: str) -> dict[str, Any]:
    start_idx = markdown_text.find(_CHECKPOINT_START)
    end_idx = markdown_text.find(_CHECKPOINT_END)
    if start_idx == -1 or end_idx == -1 or end_idx <= start_idx:
        raise ValueError("Missing OROS checkpoint JSON markers in checkpoint.md")
    block = markdown_text[start_idx + len(_CHECKPOINT_START) : end_idx].strip()
    if block.startswith("```"):
        lines = block.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        block = "\n".join(lines).strip()
    parsed = json.loads(block)
    if not isinstance(parsed, dict):
        raise ValueError("Checkpoint JSON envelope must be an object")
    return parsed


class ResearchSessionFiles:
    """Manage verifiable Markdown session artifacts under ``research_session/<session_id>/``."""

    def __init__(self, base_dir: str | os.PathLike[str]) -> None:
        self.base_dir = Path(base_dir).expanduser().resolve()

    def session_dir(self, session_id: str) -> Path:
        safe_id = _sanitize_session_id(session_id)
        candidate = (self.base_dir / safe_id).resolve()
        if candidate != self.base_dir and not candidate.is_relative_to(self.base_dir):
            raise ValueError("Invalid research session directory")
        return candidate

    def write_session_snapshot(self, state: dict[str, Any]) -> dict[str, Any]:
        """Atomically persist all 6 normative Markdown files and integrity manifest."""
        session_id = str(state["session_id"])
        sdir = self.session_dir(session_id)
        sdir.mkdir(parents=True, exist_ok=True)

        normalized_state = {
            "session_id": session_id,
            "topic": str(state.get("topic") or ""),
            "objective": str(state.get("objective") or state.get("topic") or ""),
            "status": str(state.get("status") or "active"),
            "sequence": int(state.get("sequence") or 0),
            "running_summary": str(state.get("running_summary") or ""),
            "open_questions": [str(q) for q in (state.get("open_questions") or [])],
            "researched_queries": [str(q) for q in (state.get("researched_queries") or [])],
            "hypotheses": list(state.get("hypotheses") or []),
            "decisions": list(state.get("decisions") or []),
            "sources": list(state.get("sources") or []),
            "findings": list(state.get("findings") or []),
            "created_at": str(state.get("created_at") or utc_now().isoformat()),
            "updated_at": str(state.get("updated_at") or utc_now().isoformat()),
        }

        rendered_contents = {
            "objective.md": _render_objective(normalized_state),
            "hypotheses.md": _render_hypotheses(normalized_state),
            "sources.md": _render_sources(normalized_state),
            "findings.md": _render_findings(normalized_state),
            "decisions.md": _render_decisions(normalized_state),
        }
        file_hashes = {
            name: _sha256_text(content) for name, content in rendered_contents.items()
        }
        manifest_sha256 = _sha256_text(
            _canonical_json({"file_hashes": file_hashes, "state": normalized_state})
        )
        checkpoint_content = _render_checkpoint(
            normalized_state, file_hashes, manifest_sha256
        )

        for name, content in rendered_contents.items():
            _atomic_write(sdir / name, content)
        _atomic_write(sdir / "checkpoint.md", checkpoint_content)

        return {
            "session_dir": str(sdir),
            "sequence": normalized_state["sequence"],
            "manifest_sha256": manifest_sha256,
            "file_hashes": file_hashes,
        }

    def load_session_snapshot(
        self,
        session_id: str,
        *,
        expected_sequence: int | None = None,
        expected_manifest_sha256: str | None = None,
    ) -> tuple[dict[str, Any] | None, IntegrityReport]:
        """Load snapshot state and verify integrity of all 6 Markdown files."""
        sdir = self.session_dir(session_id)
        missing = [fname for fname in REQUIRED_SESSION_FILES if not (sdir / fname).is_file()]
        tampered: list[str] = []
        errors: list[str] = []

        if "checkpoint.md" in missing:
            report = IntegrityReport(
                valid=False,
                session_id=session_id,
                session_dir=str(sdir),
                last_sequence=0,
                manifest_sha256=None,
                missing_files=tuple(missing),
                tampered_files=(),
                errors=("checkpoint.md is missing",),
            )
            return None, report

        try:
            checkpoint_raw = (sdir / "checkpoint.md").read_text(encoding="utf-8")
            envelope = _extract_checkpoint_envelope(checkpoint_raw)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            report = IntegrityReport(
                valid=False,
                session_id=session_id,
                session_dir=str(sdir),
                last_sequence=0,
                manifest_sha256=None,
                missing_files=tuple(missing),
                tampered_files=("checkpoint.md",),
                errors=(f"Unreadable checkpoint.md: {exc}",),
            )
            return None, report

        state = envelope.get("state")
        file_hashes = envelope.get("file_hashes")
        recorded_manifest = envelope.get("manifest_sha256")
        if not isinstance(state, dict) or not isinstance(file_hashes, dict):
            report = IntegrityReport(
                valid=False,
                session_id=session_id,
                session_dir=str(sdir),
                last_sequence=0,
                manifest_sha256=str(recorded_manifest) if recorded_manifest else None,
                missing_files=tuple(missing),
                tampered_files=("checkpoint.md",),
                errors=("Malformed checkpoint envelope structure",),
            )
            return None, report

        sequence = int(state.get("sequence") or 0)
        computed_manifest = _sha256_text(
            _canonical_json({"file_hashes": file_hashes, "state": state})
        )
        if computed_manifest != recorded_manifest:
            tampered.append("checkpoint.md")
            errors.append("Checkpoint manifest checksum mismatch")

        for fname in CONTENT_SESSION_FILES:
            fpath = sdir / fname
            if not fpath.is_file():
                continue
            expected_hash = file_hashes.get(fname)
            actual_hash = _sha256_text(fpath.read_text(encoding="utf-8"))
            if actual_hash != expected_hash:
                tampered.append(fname)
                errors.append(f"SHA-256 mismatch for {fname}")

        if expected_sequence is not None and sequence != expected_sequence:
            errors.append(
                f"Sequence mismatch: markdown={sequence}, sqlite={expected_sequence}"
            )
        if (
            expected_manifest_sha256 is not None
            and recorded_manifest != expected_manifest_sha256
        ):
            errors.append("Manifest SHA-256 diverges from SQLite session metadata")

        if missing:
            errors.append(f"Missing files: {', '.join(missing)}")

        valid = not missing and not tampered and not errors
        report = IntegrityReport(
            valid=valid,
            session_id=session_id,
            session_dir=str(sdir),
            last_sequence=sequence,
            manifest_sha256=str(recorded_manifest) if recorded_manifest else None,
            missing_files=tuple(missing),
            tampered_files=tuple(dict.fromkeys(tampered)),
            errors=tuple(errors),
        )
        return state, report

    def verify_integrity(
        self,
        session_id: str,
        *,
        expected_sequence: int | None = None,
        expected_manifest_sha256: str | None = None,
    ) -> IntegrityReport:
        """Verify integrity of ``research_session/<session_id>/`` without raising."""
        _, report = self.load_session_snapshot(
            session_id,
            expected_sequence=expected_sequence,
            expected_manifest_sha256=expected_manifest_sha256,
        )
        return report
