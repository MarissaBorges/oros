"""Verifiable, backup-backed Obsidian/Markdown vault interface for Knowledge Mode."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Sequence

from backend.config.config_manager import ConfigManager
from backend.contracts.common import make_id
from backend.contracts.evidence import Evidence, EvidenceType
from backend.core.protocols import EvidenceStoreProtocol, ExecutionLogStoreProtocol
from backend.infrastructure.persistence.repositories.knowledge import SQLiteKnowledgeRepository
from backend.vault import Vault, VaultError


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _reject_hidden_segments(relative_path: str) -> str:
    clean = relative_path.strip().replace("\\", "/")
    if not clean or "\x00" in clean:
        raise VaultError("Invalid vault path")
    parts = PurePosixPath(clean).parts
    if any(part.startswith(".") for part in parts):
        raise VaultError("Hidden or system vault path is not permitted")
    return clean


def _render_frontmatter(metadata: dict[str, str], body: str) -> str:
    if not metadata:
        return body
    lines = ["---"]
    for key, value in metadata.items():
        clean_key = str(key).strip().replace("\n", " ")
        clean_val = str(value).strip().replace("\n", " ")
        if clean_key:
            lines.append(f"{clean_key}: {clean_val}")
    lines.append("---")
    trimmed_body = body.lstrip("\r\n")
    return "\n".join(lines) + ("\n\n" + trimmed_body if trimmed_body else "\n")


def _parse_date_utc(raw: Any) -> datetime | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
            try:
                parsed = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
        else:
            return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class VaultOperationResult:
    """Auditable outcome of a verified vault write or restore."""

    edit_id: str
    operation: str
    path: str
    previous_hash: str | None
    new_hash: str
    backup_path: str | None
    source_refs: tuple[str, ...]
    verified: bool
    bytes_written: int
    evidence_id: str | None


class VaultManager:
    """Wrap ``backend.vault.Vault`` with backups, hashes, history, and Evidence."""

    def __init__(
        self,
        config_manager: ConfigManager,
        knowledge_store: SQLiteKnowledgeRepository,
        *,
        vault_root: Path | str | None = None,
        evidences: EvidenceStoreProtocol | None = None,
        execution_logs: ExecutionLogStoreProtocol | None = None,
    ) -> None:
        self._config = config_manager
        self._store = knowledge_store
        self._vault_root = Path(vault_root) if vault_root is not None else None
        self._evidences = evidences
        self._execution_logs = execution_logs

    def _vault(self) -> Vault:
        root = self._vault_root if self._vault_root is not None else Path(self._config.get().knowledge.vault_path)
        return Vault(root)

    def _backup_content(self, vault: Vault, relative_path: str, content: str, edit_id: str) -> str | None:
        if not self._config.get().knowledge.backup_before_edit:
            return None
        backup_dir = vault.root / ".oros_backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safe_name = relative_path.replace("/", "__")
        target = backup_dir / f"{stamp}_{edit_id}_{safe_name}"
        target.write_text(content, encoding="utf-8")
        return str(target.relative_to(vault.root))

    def _commit_verified_write(
        self,
        vault: Vault,
        relative_path: str,
        new_content: str,
        *,
        operation: str,
        previous_content: str | None,
        previous_hash: str | None,
        source_refs: Sequence[str] = (),
        justification: str = "",
        expected_hash: str | None = None,
    ) -> VaultOperationResult:
        edit_id = make_id("ved")
        backup_path = (
            self._backup_content(vault, relative_path, previous_content, edit_id)
            if previous_content is not None
            else None
        )
        write_info = vault.write(relative_path, new_content, mode="write")
        actual = vault.read(relative_path)["content"]
        actual_hash = _sha256(actual)
        target_hash = expected_hash if expected_hash is not None else _sha256(new_content)
        verified = actual_hash == target_hash
        if not verified:
            raise VaultError(f"Vault write verification failed for {relative_path}")

        refs = tuple(str(ref).strip() for ref in source_refs if str(ref).strip())
        self._store.record_vault_edit(
            {
                "id": edit_id,
                "vault_root": str(vault.root),
                "note_path": relative_path,
                "operation": operation,
                "previous_hash": previous_hash,
                "new_hash": actual_hash,
                "previous_content": previous_content,
                "backup_path": backup_path,
                "source_refs": list(refs),
                "justification": justification,
                "verified": verified,
            }
        )

        evidence_id: str | None = None
        if self._evidences is not None:
            ev = self._evidences.add(
                Evidence(
                    action_ref=f"vault:{edit_id}",
                    evidence_type=EvidenceType.FILE_MODIFICATION,
                    source="knowledge.vault_manager",
                    observed_result=(
                        f"Vault {operation} on {relative_path} verified "
                        f"(sha256={actual_hash[:12]}, bytes={write_info['bytes']})"
                    ),
                    artifact_ref=relative_path,
                    verified_by_system=True,
                    metadata={
                        "edit_id": edit_id,
                        "operation": operation,
                        "previous_hash": previous_hash,
                        "new_hash": actual_hash,
                        "backup_path": backup_path,
                        "source_refs": list(refs),
                    },
                )
            )
            evidence_id = ev.id

        if self._execution_logs is not None:
            self._execution_logs.record(
                component="knowledge.vault_manager",
                action=f"vault.{operation}",
                status="completed",
                details={
                    "edit_id": edit_id,
                    "path": relative_path,
                    "new_hash": actual_hash,
                    "backup_path": backup_path,
                },
            )

        return VaultOperationResult(
            edit_id=edit_id,
            operation=operation,
            path=relative_path,
            previous_hash=previous_hash,
            new_hash=actual_hash,
            backup_path=backup_path,
            source_refs=refs,
            verified=verified,
            bytes_written=int(write_info["bytes"]),
            evidence_id=evidence_id,
        )

    def list_notes(self, directory: str = "") -> list[dict[str, Any]]:
        vault = self._vault()
        if directory:
            _reject_hidden_segments(directory)
        return vault.list_notes(directory)

    def search_notes(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        return self._vault().search(query, limit=limit)

    def read_note(self, relative_path: str) -> dict[str, Any]:
        clean = _reject_hidden_segments(relative_path)
        vault = self._vault()
        data = vault.read(clean)
        fm = vault.frontmatter(clean)
        return {
            **data,
            "sha256": _sha256(data["content"]),
            "metadata": fm["metadata"],
            "body": fm["body"],
        }

    def find_duplicates(self, *, min_chars: int = 40) -> list[dict[str, Any]]:
        vault = self._vault()
        notes = vault.list_notes()
        by_hash: dict[str, list[str]] = {}
        by_title: dict[str, list[str]] = {}
        for note in notes:
            rel = note["path"]
            title_key = " ".join(note["name"].casefold().split())
            by_title.setdefault(title_key, []).append(rel)
            try:
                text = vault.read(rel)["content"]
            except (VaultError, OSError, UnicodeDecodeError):
                continue
            normalized = " ".join(text.split())
            if len(normalized) >= min_chars:
                by_hash.setdefault(_sha256(normalized), []).append(rel)

        duplicates: list[dict[str, Any]] = []
        for digest, paths in sorted(by_hash.items()):
            if len(paths) > 1:
                duplicates.append({"reason": "identical_content", "key": digest, "paths": paths})
        for title_key, paths in sorted(by_title.items()):
            if len(paths) > 1:
                duplicates.append({"reason": "duplicate_title", "key": title_key, "paths": paths})
        return duplicates

    def create_note(
        self,
        relative_path: str,
        content: str,
        *,
        source_refs: Sequence[str] = (),
        metadata: dict[str, str] | None = None,
        justification: str = "",
        overwrite: bool = False,
    ) -> VaultOperationResult:
        clean = _reject_hidden_segments(relative_path)
        vault = self._vault()
        resolved = vault._resolve(clean)
        previous_content: str | None = None
        previous_hash: str | None = None
        if resolved.exists():
            if not overwrite:
                raise VaultError(f"Note already exists: {clean}")
            previous_content = resolved.read_text(encoding="utf-8")
            previous_hash = _sha256(previous_content)

        final_content = content
        fm = dict(metadata or {})
        if source_refs and "sources" not in fm:
            fm["sources"] = ", ".join(str(ref) for ref in source_refs if str(ref).strip())
        if fm and not content.lstrip().startswith("---"):
            final_content = _render_frontmatter(fm, content)

        return self._commit_verified_write(
            vault,
            clean,
            final_content,
            operation="create",
            previous_content=previous_content,
            previous_hash=previous_hash,
            source_refs=source_refs,
            justification=justification,
        )

    def update_note(
        self,
        relative_path: str,
        content: str,
        *,
        mode: str = "write",
        source_refs: Sequence[str] = (),
        justification: str = "",
    ) -> VaultOperationResult:
        clean = _reject_hidden_segments(relative_path)
        if mode not in {"write", "append"}:
            raise VaultError("Mode must be 'write' or 'append'")
        vault = self._vault()
        existing = vault.read(clean)
        previous_content = existing["content"]
        previous_hash = _sha256(previous_content)
        new_content = previous_content + content if mode == "append" else content
        return self._commit_verified_write(
            vault,
            clean,
            new_content,
            operation="append" if mode == "append" else "update",
            previous_content=previous_content,
            previous_hash=previous_hash,
            source_refs=source_refs,
            justification=justification,
        )

    def link_notes(
        self,
        source_path: str,
        target_path: str,
        *,
        relation: str = "Relacionado",
        justification: str = "",
    ) -> VaultOperationResult:
        clean_source = _reject_hidden_segments(source_path)
        clean_target = _reject_hidden_segments(target_path)
        vault = self._vault()
        source_data = vault.read(clean_source)
        vault.read(clean_target)
        previous_content = source_data["content"]
        previous_hash = _sha256(previous_content)

        target_stem = Path(clean_target).stem
        link_line = f"- {relation}: [[{target_stem}]]"
        if link_line in previous_content:
            new_content = previous_content
        elif "## Referências" in previous_content:
            suffix = "" if previous_content.endswith("\n") else "\n"
            new_content = f"{previous_content}{suffix}{link_line}\n"
        else:
            sep = "\n" if previous_content.endswith("\n") else "\n\n"
            new_content = f"{previous_content}{sep}## Referências\n{link_line}\n"

        return self._commit_verified_write(
            vault,
            clean_source,
            new_content,
            operation="link",
            previous_content=previous_content,
            previous_hash=previous_hash,
            source_refs=[clean_target],
            justification=justification or f"Link to {clean_target}",
        )

    def update_metadata(
        self,
        relative_path: str,
        updates: dict[str, str],
        *,
        justification: str = "",
    ) -> VaultOperationResult:
        clean = _reject_hidden_segments(relative_path)
        if not updates:
            raise VaultError("Metadata updates cannot be empty")
        vault = self._vault()
        existing = vault.read(clean)
        previous_content = existing["content"]
        previous_hash = _sha256(previous_content)
        parsed = vault.frontmatter(clean)
        merged = dict(parsed["metadata"])
        for key, value in updates.items():
            merged[str(key)] = str(value)
        new_content = _render_frontmatter(merged, parsed["body"])
        return self._commit_verified_write(
            vault,
            clean,
            new_content,
            operation="metadata",
            previous_content=previous_content,
            previous_hash=previous_hash,
            justification=justification or "Update note metadata",
        )

    def history(
        self, relative_path: str | None = None, *, limit: int = 50
    ) -> list[dict[str, Any]]:
        vault = self._vault()
        clean = _reject_hidden_segments(relative_path) if relative_path is not None else None
        return self._store.list_vault_edits(
            vault_root=str(vault.root), note_path=clean, limit=limit
        )

    def restore(
        self, edit_id: str, *, reason: str = "Explicit vault restore"
    ) -> VaultOperationResult:
        record = self._store.get_vault_edit(edit_id)
        if record is None:
            raise KeyError(edit_id)
        if record["previous_content"] is None or record["previous_hash"] is None:
            raise ValueError(f"Edit {edit_id} has no previous content to restore")

        vault = self._vault()
        if record["vault_root"] != str(vault.root):
            raise VaultError("Edit belongs to a different vault root")
        relative_path = record["note_path"]
        current_content = vault.read(relative_path)["content"]
        return self._commit_verified_write(
            vault,
            relative_path,
            record["previous_content"],
            operation="restore",
            previous_content=current_content,
            previous_hash=_sha256(current_content),
            source_refs=record["source_refs"],
            justification=reason,
            expected_hash=record["previous_hash"],
        )

    def detect_outdated_notes(
        self,
        *,
        max_age_days: int = 30,
        directory: str = "",
        reference_time: datetime | None = None,
        stale_statuses: Iterable[str] = ("outdated", "stale", "deprecated", "review_needed"),
        exclude_paths: Iterable[str] = (),
    ) -> list[dict[str, Any]]:
        """Detect vault notes with stale status, expired review dates, or age past ``max_age_days``."""
        if max_age_days < 0:
            raise ValueError("max_age_days must be non-negative")
        now = (
            reference_time.astimezone(timezone.utc)
            if reference_time is not None and reference_time.tzinfo is not None
            else (
                reference_time.replace(tzinfo=timezone.utc)
                if reference_time is not None
                else datetime.now(timezone.utc)
            )
        )
        stale_set = {str(s).strip().casefold() for s in stale_statuses if str(s).strip()}
        excluded = {str(p).strip().replace("\\", "/") for p in exclude_paths if str(p).strip()}
        vault = self._vault()
        notes = self.list_notes(directory)
        outdated: list[dict[str, Any]] = []

        for note in notes:
            rel = note["path"]
            if rel in excluded:
                continue
            try:
                loaded = self.read_note(rel)
            except (VaultError, OSError, UnicodeDecodeError):
                continue
            meta = loaded.get("metadata") or {}
            status_val = str(meta.get("status") or "").strip()
            review_raw = meta.get("review_by") or meta.get("expires_at") or meta.get("valid_until")
            updated_raw = (
                meta.get("updated") or meta.get("updated_at") or meta.get("last_reviewed")
            )

            disk_path = vault.root / rel
            mtime_dt = datetime.fromtimestamp(disk_path.stat().st_mtime, tz=timezone.utc)
            updated_dt = _parse_date_utc(updated_raw)
            effective_dt = updated_dt if updated_dt is not None else mtime_dt
            review_dt = _parse_date_utc(review_raw)
            age_days = max(0.0, (now - effective_dt).total_seconds() / 86400.0)

            reasons: list[str] = []
            if status_val and status_val.casefold() in stale_set:
                reasons.append("stale_status")
            if review_dt is not None and review_dt < now:
                reasons.append("review_overdue")
            if age_days > float(max_age_days):
                reasons.append("age_exceeded")

            if reasons:
                outdated.append(
                    {
                        "path": rel,
                        "name": note["name"],
                        "reasons": reasons,
                        "age_days": round(age_days, 2),
                        "last_updated": effective_dt.isoformat(),
                        "status": status_val or None,
                        "review_by": str(review_raw).strip() if review_raw else None,
                        "sha256": loaded["sha256"],
                    }
                )

        outdated.sort(key=lambda item: item["path"])
        return outdated

    def update_index(
        self,
        index_path: str = "00 Indice.md",
        *,
        directory: str = "",
        title: str = "Índice do Vault",
        group_by_folder: bool = True,
        include_outdated_summary: bool = True,
        max_age_days: int = 30,
        reference_time: datetime | None = None,
        source_refs: Sequence[str] = (),
        justification: str = "Atualizar índice do vault",
    ) -> VaultOperationResult:
        """Create or update a Markdown vault index with verified backup, hash, and Evidence."""
        clean = _reject_hidden_segments(index_path)
        vault = self._vault()
        resolved = vault._resolve(clean)
        previous_content: str | None = None
        previous_hash: str | None = None
        if resolved.exists():
            previous_content = resolved.read_text(encoding="utf-8")
            previous_hash = _sha256(previous_content)

        notes = [n for n in self.list_notes(directory) if n["path"] != clean]
        outdated = (
            self.detect_outdated_notes(
                max_age_days=max_age_days,
                directory=directory,
                reference_time=reference_time,
                exclude_paths=(clean,),
            )
            if include_outdated_summary
            else []
        )

        now = (
            reference_time.astimezone(timezone.utc)
            if reference_time is not None and reference_time.tzinfo is not None
            else (
                reference_time.replace(tzinfo=timezone.utc)
                if reference_time is not None
                else datetime.now(timezone.utc)
            )
        )
        body_lines = [
            f"# {title.strip() or 'Índice do Vault'}",
            "",
            f"Notas indexadas: {len(notes)}",
            "",
        ]
        if not notes:
            body_lines.append("_Nenhuma nota encontrada no diretório._")
            body_lines.append("")
        elif group_by_folder:
            grouped: dict[str, list[dict[str, Any]]] = {}
            for note in notes:
                parent = PurePosixPath(note["path"]).parent
                folder = "Raiz" if str(parent) == "." else str(parent)
                grouped.setdefault(folder, []).append(note)
            for folder in sorted(grouped, key=lambda key: ("" if key == "Raiz" else key)):
                body_lines.extend([f"## {folder}", ""])
                for item in grouped[folder]:
                    rel_no_ext = str(PurePosixPath(item["path"]).with_suffix(""))
                    wikilink = (
                        f"[[{item['name']}]]"
                        if folder == "Raiz"
                        else f"[[{rel_no_ext}|{item['name']}]]"
                    )
                    body_lines.append(f"- {wikilink} (`{item['path']}`)")
                body_lines.append("")
        else:
            body_lines.extend(["## Notas", ""])
            for item in notes:
                rel_no_ext = str(PurePosixPath(item["path"]).with_suffix(""))
                body_lines.append(f"- [[{rel_no_ext}|{item['name']}]] (`{item['path']}`)")
            body_lines.append("")

        if include_outdated_summary:
            body_lines.extend(["## Notas Desatualizadas", ""])
            if outdated:
                for entry in outdated:
                    reasons_text = ", ".join(entry["reasons"])
                    body_lines.append(
                        f"- `{entry['path']}` — motivos: {reasons_text} (idade: {entry['age_days']}d)"
                    )
            else:
                body_lines.append("_Nenhuma nota desatualizada detectada._")
            body_lines.append("")

        rendered = _render_frontmatter(
            {
                "type": "index",
                "updated": now.strftime("%Y-%m-%d"),
                "total_notes": str(len(notes)),
                "outdated_count": str(len(outdated)),
            },
            "\n".join(body_lines),
        )
        refs = list(source_refs) if source_refs else [n["path"] for n in notes[:50]]
        return self._commit_verified_write(
            vault,
            clean,
            rendered,
            operation="update_index",
            previous_content=previous_content,
            previous_hash=previous_hash,
            source_refs=refs,
            justification=justification,
        )
