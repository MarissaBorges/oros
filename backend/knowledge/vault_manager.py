"""Verifiable, backup-backed Obsidian/Markdown vault interface for Knowledge Mode."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Sequence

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
