"""Validated, approval-gated version activation with automatic rollback."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from backend.autonomy.permissions import ApprovalManager
from backend.cognition.prompt_registry import PromptRegistry
from backend.config.config_manager import ConfigManager
from backend.contracts.common import utc_now
from backend.contracts.events import Event, StandardEventType
from backend.contracts.evidence import Evidence, EvidenceType
from backend.contracts.evolution import EvolutionChangeSet, EvolutionProposal, EvolutionStatus
from backend.contracts.policies import PermissionLevel
from backend.core.event_bus import EventBus
from backend.core.protocols import EvidenceStoreProtocol
from backend.infrastructure.persistence.repositories.configs import SQLiteConfigRepository
from backend.infrastructure.persistence.repositories.evolution import SQLiteEvolutionProposalRepository
from backend.infrastructure.persistence.repositories.evolution_changes import SQLiteEvolutionChangeSetRepository

from .component_mapper import is_critical_path
from .patch_generator import REPO_ROOT, config_baseline_snapshot, digest, safe_target
from .rollback_manager import RollbackManager, atomic_write_text, prompt_name_from_path
from .test_runner import TestRunner


class VersionManager:
    """Orchestrate isolated validation, approval gates, activation, and rollback."""

    def __init__(
        self,
        proposals: SQLiteEvolutionProposalRepository,
        changes: SQLiteEvolutionChangeSetRepository,
        prompts: PromptRegistry,
        config: ConfigManager,
        config_store: SQLiteConfigRepository,
        approvals: ApprovalManager,
        test_runner: TestRunner,
        rollback_manager: RollbackManager,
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
        self.approvals = approvals
        self.test_runner = test_runner
        self.rollback_manager = rollback_manager
        self.evidences = evidences
        self.event_bus = event_bus
        self.root = root

    def _load_pair(self, proposal_id: str) -> tuple[EvolutionProposal, EvolutionChangeSet]:
        proposal = self.proposals.get(proposal_id)
        if proposal is None:
            raise KeyError(proposal_id)
        change = self.changes.get(proposal_id)
        if change is None:
            raise ValueError(f"No staged change found for proposal {proposal_id}")
        return proposal, change

    def _record_evidence(self, evidence: Evidence) -> Evidence:
        if self.evidences is not None:
            return self.evidences.add(evidence)
        return evidence

    def _requires_approval(
        self, proposal: EvolutionProposal, change: EvolutionChangeSet
    ) -> bool:
        evolution_cfg = self.config.get().evolution
        return (
            proposal.requires_approval
            or is_critical_path(change.target_path)
            or change.kind == "file"
            or (change.kind == "prompt" and evolution_cfg.prompt_changes != "configurable")
            or (change.kind == "config" and evolution_cfg.personality_changes != "configurable")
        )

    @staticmethod
    def _approval_spec(
        proposal: EvolutionProposal, change: EvolutionChangeSet
    ) -> tuple[str, str, PermissionLevel, dict[str, Any], str]:
        critical = is_critical_path(change.target_path)
        return (
            "evolution.activate",
            "security" if critical else "evolution",
            PermissionLevel.P4 if critical else PermissionLevel.P3,
            {
                "proposal_id": proposal.id,
                "target_path": change.target_path,
                "baseline_hash": change.baseline_hash,
                "candidate_hash": change.candidate_hash,
                "version_to": change.version_to,
            },
            proposal.id,
        )

    def _check_evolution_allowed(self, change: EvolutionChangeSet) -> None:
        evolution_cfg = self.config.get().evolution
        if not evolution_cfg.enabled:
            raise PermissionError("Self-evolution is disabled")
        if change.kind == "prompt" and evolution_cfg.prompt_changes == "disabled":
            raise PermissionError("Prompt evolution is disabled")
        if change.kind == "config" and evolution_cfg.personality_changes == "disabled":
            raise PermissionError("Personality evolution is disabled")

    def _verify_live_baseline(self, change: EvolutionChangeSet) -> None:
        if change.kind == "prompt":
            prompt_name = prompt_name_from_path(change.target_path)
            if (
                digest(self.prompts.current(prompt_name)) != change.baseline_hash
                or self.prompts.active_version(prompt_name) != change.version_from
            ):
                raise RuntimeError("Live prompt baseline drifted since staging")
            return
        if change.kind == "config":
            field = json.loads(change.baseline_text)["key"].removeprefix("personality.")
            if digest(config_baseline_snapshot(self.config, self.config_store, field)) != change.baseline_hash:
                raise RuntimeError("Live config baseline drifted since staging")
            return
        target = safe_target(self.root, change.target_path)
        if digest(target.read_text(encoding="utf-8")) != change.baseline_hash:
            raise RuntimeError("Live file baseline drifted since staging")

    def _verify_applied_state(
        self,
        change: EvolutionChangeSet,
        post_verify: Callable[[EvolutionChangeSet], bool] | None,
    ) -> None:
        if change.kind == "prompt":
            prompt_name = prompt_name_from_path(change.target_path)
            if (
                self.prompts.active_version(prompt_name) != change.version_to
                or digest(self.prompts.current(prompt_name)) != change.candidate_hash
            ):
                raise RuntimeError("Activated prompt does not match candidate")
        elif change.kind == "config":
            field, expected_val = next(iter(json.loads(change.candidate_text)["personality"].items()))
            if self.config.get().personality.model_dump(mode="json")[field] != expected_val:
                raise RuntimeError("Activated config does not match candidate")
        else:
            target = safe_target(self.root, change.target_path)
            if digest(target.read_text(encoding="utf-8")) != change.candidate_hash:
                raise RuntimeError("Activated file does not match candidate")
        if post_verify is not None and post_verify(change) is not True:
            raise RuntimeError("Post-activation check returned falsy")

    def validate(self, proposal_id: str) -> EvolutionProposal:
        """Run isolated validation for a staged candidate and persist test evidence."""
        proposal, change = self._load_pair(proposal_id)
        if proposal.status != EvolutionStatus.PROPOSED:
            raise ValueError("Only proposed changes can be validated")
        if (
            digest(change.baseline_text) != change.baseline_hash
            or digest(change.candidate_text) != change.candidate_hash
        ):
            raise ValueError("Staged change integrity check failed")

        testing = self.proposals.save(
            proposal.model_copy(
                update={
                    "status": EvolutionStatus.TESTING,
                    "version_from": change.version_from,
                    "version_to": change.version_to,
                    "updated_at": utc_now(),
                }
            )
        )
        report = self.test_runner.run(change)
        test_evidence = self._record_evidence(
            Evidence(
                action_ref=f"evolution:{proposal.id}:test",
                evidence_type=EvidenceType.TEST_RESULT,
                source="evolution.test_runner",
                observed_result=report.result,
                artifact_ref=change.target_path,
                verified_by_system=True,
                metadata={
                    "passed": report.passed,
                    "checks": list(report.checks),
                    "baseline_hash": change.baseline_hash,
                    "candidate_hash": change.candidate_hash,
                    "version_from": change.version_from,
                    "version_to": change.version_to,
                },
            )
        )
        evidences = [*testing.evidences, test_evidence]
        if not report.passed:
            return self.proposals.save(
                testing.model_copy(
                    update={
                        "status": EvolutionStatus.REJECTED,
                        "evidences": evidences,
                        "updated_at": utc_now(),
                    }
                )
            )
        needs_approval = self._requires_approval(testing, change)
        next_status = (
            EvolutionStatus.AWAITING_APPROVAL if needs_approval else EvolutionStatus.VALIDATED
        )
        return self.proposals.save(
            testing.model_copy(
                update={
                    "status": next_status,
                    "requires_approval": needs_approval,
                    "evidences": evidences,
                    "updated_at": utc_now(),
                }
            )
        )

    def request_approval(self, proposal_id: str) -> str:
        """Create a persistent single-use approval request bound to candidate hashes."""
        proposal, change = self._load_pair(proposal_id)
        if proposal.status not in {EvolutionStatus.VALIDATED, EvolutionStatus.AWAITING_APPROVAL}:
            raise ValueError("Only validated proposals can request approval")
        if proposal.status == EvolutionStatus.VALIDATED:
            proposal = self.proposals.save(
                proposal.model_copy(
                    update={"status": EvolutionStatus.AWAITING_APPROVAL, "updated_at": utc_now()}
                )
            )
        return self.approvals.request(*self._approval_spec(proposal, change))

    def approve(
        self, proposal_id: str, approval_id: str, *, approved_by: str
    ) -> EvolutionProposal:
        """Record trusted human approval for an awaiting proposal."""
        proposal, change = self._load_pair(proposal_id)
        if proposal.status != EvolutionStatus.AWAITING_APPROVAL:
            raise ValueError("Proposal is not awaiting approval")
        if not self.approvals.approve(approval_id, approved_by=approved_by):
            raise PermissionError("Approval could not be granted")
        approval_ev = self._record_evidence(
            Evidence(
                action_ref=f"evolution:{proposal.id}:approval",
                evidence_type=EvidenceType.EXTERNAL_CONFIRMATION,
                source="evolution.approval_manager",
                observed_result=f"Approved by {approved_by} for {change.target_path}",
                artifact_ref=change.target_path,
                verified_by_system=True,
                metadata={
                    "approval_id": approval_id,
                    "approved_by": approved_by,
                    "candidate_hash": change.candidate_hash,
                },
            )
        )
        updated = self.proposals.save(
            proposal.model_copy(
                update={
                    "status": EvolutionStatus.APPROVED,
                    "evidences": [*proposal.evidences, approval_ev],
                    "updated_at": utc_now(),
                }
            )
        )
        if self.event_bus is not None:
            self.event_bus.publish(
                Event(
                    event_type=StandardEventType.EVOLUTION_APPROVED,
                    source="evolution.version_manager",
                    payload={
                        "proposal_id": proposal.id,
                        "approval_id": approval_id,
                        "approved_by": approved_by,
                        "target_path": change.target_path,
                    },
                )
            )
        return updated

    def reject_approval(self, proposal_id: str, approval_id: str) -> EvolutionProposal:
        """Reject a pending approval request and mark the proposal rejected."""
        proposal, _ = self._load_pair(proposal_id)
        if proposal.status != EvolutionStatus.AWAITING_APPROVAL:
            raise ValueError("Proposal is not awaiting approval")
        self.approvals.reject(approval_id)
        return self.proposals.save(
            proposal.model_copy(
                update={"status": EvolutionStatus.REJECTED, "updated_at": utc_now()}
            )
        )

    def activate(
        self,
        proposal_id: str,
        *,
        approval_id: str | None = None,
        post_verify: Callable[[EvolutionChangeSet], bool] | None = None,
    ) -> EvolutionProposal:
        """Activate a validated change, consuming approval if required, with auto-rollback."""
        proposal, change = self._load_pair(proposal_id)
        self._check_evolution_allowed(change)
        if proposal.status == EvolutionStatus.REJECTED:
            raise PermissionError("Rejected proposals cannot be activated")
        if proposal.status not in {
            EvolutionStatus.VALIDATED,
            EvolutionStatus.AWAITING_APPROVAL,
            EvolutionStatus.APPROVED,
        }:
            raise ValueError(f"Proposal in state '{proposal.status.value}' cannot be activated")

        passing_test = next(
            (
                ev
                for ev in reversed(proposal.evidences)
                if ev.evidence_type == EvidenceType.TEST_RESULT
                and ev.verified_by_system
                and ev.metadata.get("passed") is True
                and ev.metadata.get("candidate_hash") == change.candidate_hash
            ),
            None,
        )
        if passing_test is None:
            raise PermissionError("Activation requires verified passing test evidence")

        needs_approval = self._requires_approval(proposal, change)
        if needs_approval:
            if not approval_id:
                if proposal.status == EvolutionStatus.VALIDATED:
                    self.proposals.save(
                        proposal.model_copy(
                            update={
                                "status": EvolutionStatus.AWAITING_APPROVAL,
                                "requires_approval": True,
                                "updated_at": utc_now(),
                            }
                        )
                    )
                raise PermissionError("Explicit human approval is required before activation")
            if not self.approvals.consume(approval_id, *self._approval_spec(proposal, change)):
                raise PermissionError("Valid single-use approval token is required")

        self._verify_live_baseline(change)

        checks = list(passing_test.metadata.get("checks") or ["isolated_regression"])
        if change.kind == "prompt":
            prompt_name = prompt_name_from_path(change.target_path)
            self.prompts.register(
                prompt_name,
                change.version_to,
                change.candidate_text,
                origin=f"evolution:{proposal.id}",
                justification=proposal.justification,
                tests_run=checks,
                evaluation_result={"passed": True, "candidate_hash": change.candidate_hash},
                activate=True,
            )
        elif change.kind == "config":
            self.config.update(
                json.loads(change.candidate_text),
                persist=True,
                updated_by=f"evolution:{proposal.id}",
            )
        else:
            atomic_write_text(safe_target(self.root, change.target_path), change.candidate_text)

        try:
            self._verify_applied_state(change, post_verify)
        except Exception as exc:
            self.rollback_manager.restore_target(
                change, proposal_id=proposal.id, check_current=False
            )
            rb_ev = self._record_evidence(
                Evidence(
                    action_ref=f"evolution:{proposal.id}:rollback",
                    evidence_type=EvidenceType.FILE_MODIFICATION,
                    source="evolution.version_manager",
                    observed_result=(
                        f"Automatic rollback after post-activation verification failed "
                        f"for {change.target_path}: {exc}"
                    ),
                    artifact_ref=change.target_path,
                    verified_by_system=True,
                    metadata={
                        "version_from": change.version_from,
                        "version_to": change.version_to,
                        "restored_hash": change.baseline_hash,
                    },
                )
            )
            self.proposals.save(
                proposal.model_copy(
                    update={
                        "status": EvolutionStatus.ROLLED_BACK,
                        "evidences": [*proposal.evidences, rb_ev],
                        "updated_at": utc_now(),
                    }
                )
            )
            if self.event_bus is not None:
                self.event_bus.publish(
                    Event(
                        event_type=StandardEventType.EVOLUTION_ROLLED_BACK,
                        source="evolution.version_manager",
                        payload={
                            "proposal_id": proposal.id,
                            "target_path": change.target_path,
                            "version_restored": change.version_from or "bundled",
                            "reason": "Post-activation verification failed",
                        },
                    )
                )
            raise RuntimeError("Post-activation verification failed; rolled back automatically") from exc

        activate_ev = self._record_evidence(
            Evidence(
                action_ref=f"evolution:{proposal.id}:activate",
                evidence_type=EvidenceType.FILE_MODIFICATION,
                source="evolution.version_manager",
                observed_result=(
                    f"Activated {change.target_path} version {change.version_to} "
                    f"(from {change.version_from or 'bundled'})"
                ),
                artifact_ref=change.target_path,
                verified_by_system=True,
                metadata={
                    "version_from": change.version_from,
                    "version_to": change.version_to,
                    "candidate_hash": change.candidate_hash,
                },
            )
        )
        applied = self.proposals.save(
            proposal.model_copy(
                update={
                    "status": EvolutionStatus.APPLIED,
                    "version_from": change.version_from,
                    "version_to": change.version_to,
                    "evidences": [*proposal.evidences, activate_ev],
                    "updated_at": utc_now(),
                }
            )
        )
        if self.event_bus is not None:
            self.event_bus.publish(
                Event(
                    event_type=StandardEventType.EVOLUTION_APPLIED,
                    source="evolution.version_manager",
                    payload={
                        "proposal_id": proposal.id,
                        "target_path": change.target_path,
                        "version_from": change.version_from,
                        "version_to": change.version_to,
                    },
                )
            )
        return applied
