"""Transactional target restoration and auditable rollback for Self-Evolution."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from backend.cognition.prompt_registry import PromptRegistry
from backend.config.config_manager import ConfigManager
from backend.contracts.common import utc_now
from backend.contracts.events import Event, StandardEventType
from backend.contracts.evidence import Evidence, EvidenceType
from backend.contracts.evolution import EvolutionChangeSet, EvolutionProposal, EvolutionStatus
from backend.core.event_bus import EventBus
from backend.core.protocols import EvidenceStoreProtocol
from backend.infrastructure.persistence.repositories.configs import SQLiteConfigRepository
from backend.infrastructure.persistence.repositories.evolution import SQLiteEvolutionProposalRepository
from backend.infrastructure.persistence.repositories.evolution_changes import SQLiteEvolutionChangeSetRepository

from .patch_generator import REPO_ROOT, digest, safe_target


def atomic_write_text(path: Path, content: str) -> None:
    """Write UTF-8 text via a temporary sibling file and atomic replace."""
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
            tmp_path.unlink()
        raise


def prompt_name_from_path(target_path: str) -> str:
    """Convert a repository-relative prompt path into a PromptRegistry name."""
    return target_path.removeprefix("backend/prompts/").removesuffix(".md")


class RollbackManager:
    """Restore previously active prompt, config, or file baselines with evidence."""

    def __init__(
        self,
        proposals: SQLiteEvolutionProposalRepository,
        changes: SQLiteEvolutionChangeSetRepository,
        prompts: PromptRegistry,
        config: ConfigManager,
        config_store: SQLiteConfigRepository,
        *,
        evidences: EvidenceStoreProtocol | None = None,
        event_bus: EventBus | None = None,
        root: Path = REPO_ROOT,
    ) -> None:
        self.proposals = proposals
        self.changes = changes
        self.prompts = prompts
        self.config = config
        self.config_store = config_store
        self.evidences = evidences
        self.event_bus = event_bus
        self.root = root

    def restore_target(
        self,
        change: EvolutionChangeSet,
        *,
        proposal_id: str,
        check_current: bool = True,
    ) -> None:
        """Restore the exact baseline captured in ``change``."""
        if change.kind == "prompt":
            prompt_name = prompt_name_from_path(change.target_path)
            if check_current and self.prompts.active_version(prompt_name) != change.version_to:
                raise RuntimeError("Cannot roll back: a different prompt version is active")
            if change.version_from is None:
                self.prompts.restore_bundled(prompt_name)
            else:
                self.prompts.activate(prompt_name, change.version_from)
            if digest(self.prompts.current(prompt_name)) != change.baseline_hash:
                raise RuntimeError("Rollback verification failed: prompt baseline mismatch")
            return

        if change.kind == "config":
            baseline = json.loads(change.baseline_text)
            key = baseline["key"]
            field = key.removeprefix("personality.")
            if check_current:
                expected_candidate = json.loads(change.candidate_text)["personality"][field]
                current_val = self.config.get().personality.model_dump(mode="json")[field]
                if current_val != expected_candidate:
                    raise RuntimeError("Cannot roll back: config changed after activation")
            if baseline["override_present"]:
                self.config_store.set_override(
                    key,
                    baseline["override_value"],
                    updated_by=f"evolution:rollback:{proposal_id}",
                )
            else:
                self.config_store.delete_override(key)
            self.config.reload()
            restored_val = self.config.get().personality.model_dump(mode="json")[field]
            if restored_val != baseline["effective_value"]:
                raise RuntimeError("Rollback verification failed: config baseline mismatch")
            return

        target = safe_target(self.root, change.target_path)
        if check_current and digest(target.read_text(encoding="utf-8")) != change.candidate_hash:
            raise RuntimeError("Cannot roll back: target file changed after activation")
        atomic_write_text(target, change.baseline_text)
        if digest(target.read_text(encoding="utf-8")) != change.baseline_hash:
            raise RuntimeError("Rollback verification failed: file baseline mismatch")

    def rollback(
        self,
        proposal_id: str,
        *,
        reason: str = "Explicit rollback requested",
    ) -> EvolutionProposal:
        """Roll back an applied evolution proposal and record verifiable evidence."""
        proposal = self.proposals.get(proposal_id)
        if proposal is None:
            raise KeyError(proposal_id)
        change = self.changes.get(proposal_id)
        if change is None:
            raise ValueError(f"No staged change found for proposal {proposal_id}")
        if proposal.status != EvolutionStatus.APPLIED:
            raise ValueError("Only applied proposals can be rolled back")

        self.restore_target(change, proposal_id=proposal.id, check_current=True)

        evidence = Evidence(
            action_ref=f"evolution:{proposal.id}:rollback",
            evidence_type=EvidenceType.FILE_MODIFICATION,
            source="evolution.rollback_manager",
            observed_result=(
                f"Restored {change.target_path} from {change.version_to} "
                f"to {change.version_from or 'bundled'}: {reason}"
            ),
            artifact_ref=change.target_path,
            verified_by_system=True,
            metadata={
                "version_from": change.version_from,
                "version_to": change.version_to,
                "restored_hash": change.baseline_hash,
                "reason": reason,
            },
        )
        if self.evidences is not None:
            self.evidences.add(evidence)

        updated = self.proposals.save(
            proposal.model_copy(
                update={
                    "status": EvolutionStatus.ROLLED_BACK,
                    "evidences": [*proposal.evidences, evidence],
                    "updated_at": utc_now(),
                }
            )
        )
        if self.event_bus is not None:
            self.event_bus.publish(
                Event(
                    event_type=StandardEventType.EVOLUTION_ROLLED_BACK,
                    source="evolution.rollback_manager",
                    payload={
                        "proposal_id": proposal.id,
                        "target_path": change.target_path,
                        "version_restored": change.version_from or "bundled",
                        "reason": reason,
                    },
                )
            )
        return updated
