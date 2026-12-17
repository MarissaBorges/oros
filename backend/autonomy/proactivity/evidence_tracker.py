"""Verify actual execution logs before persisting or claiming action completion."""

from __future__ import annotations

from dataclasses import dataclass

from backend.contracts.evidence import Evidence, EvidenceType
from backend.core.protocols import EvidenceStoreProtocol, ExecutionLogStoreProtocol


@dataclass(frozen=True)
class ExecutionAssessment:
    status: str
    reason: str
    evidence: tuple[Evidence, ...] = ()


class EvidenceTracker:
    def __init__(self, evidences: EvidenceStoreProtocol, logs: ExecutionLogStoreProtocol) -> None:
        self._evidences = evidences
        self._logs = logs

    def record_observation(self, *, task_id: str, action_ref: str, source: str,
                           output: str, success: bool, goal_met: bool,
                           side_effects: tuple[str, ...] = (),
                           verification_status: str | None = None,
                           observed_effect: str | None = None) -> Evidence:
        matching = [entry for entry in self._logs.list_by_task(task_id)
                    if entry["details"].get("action_ref") == action_ref
                    and entry["status"] in {"executed", "failed"}
                    and entry["details"].get("return_received") is True]
        if not matching or not output.strip():
            raise ValueError("Cannot record evidence without actual execution and return")
        latest = matching[-1]
        if (bool(latest["details"].get("success")) != success
                or bool(latest["details"].get("goal_met")) != goal_met
                or tuple(latest["details"].get("side_effects", ())) != side_effects):
            raise ValueError("Observed result contradicts execution log")
        resolved_verification = verification_status or (
            "failed" if not success else "verified"
        )
        verified_flag = resolved_verification in ("verified", "not_applicable")
        evidence = Evidence(
            task_id=task_id, action_ref=action_ref, evidence_type=EvidenceType.TOOL_OUTPUT,
            source=source, observed_result=output, verified_by_system=verified_flag,
            metadata={"success": success, "goal_met": goal_met,
                      "verification_status": resolved_verification,
                      **({"observed_effect": observed_effect} if observed_effect else {}),
                      "side_effects": list(side_effects), "execution_log_id": latest["id"]},
        )
        return self._evidences.add(evidence)

    def assess(self, *, task_id: str, action_ref: str) -> ExecutionAssessment:
        all_for_action = tuple(item for item in self._evidences.list_by_action(action_ref)
                               if item.task_id == task_id)
        relevant = tuple(item for item in all_for_action if item.verified_by_system)
        if not relevant:
            if all_for_action:
                last_unverified = all_for_action[-1]
                if not last_unverified.metadata.get("success", True):
                    return ExecutionAssessment("failed", "Tool reported failure", all_for_action)
                return ExecutionAssessment(
                    "unverified",
                    "Execution completed without independent effect verification",
                    all_for_action,
                )
            return ExecutionAssessment("unverified", "No verified execution evidence")
        logs = {entry["id"]: entry for entry in self._logs.list_by_task(task_id)}
        valid = tuple(item for item in relevant if item.metadata.get("execution_log_id") in logs
                      and logs[item.metadata["execution_log_id"]]["details"].get("action_ref") == action_ref
                      and logs[item.metadata["execution_log_id"]]["status"] in {"executed", "failed"}
                      and logs[item.metadata["execution_log_id"]]["details"].get("return_received") is True)
        if not valid:
            return ExecutionAssessment("unverified", "Evidence has no matching execution log")
        last = valid[-1]
        if not last.metadata.get("success"):
            return ExecutionAssessment("failed", "Tool reported failure", valid)
        if not last.metadata.get("goal_met") or last.metadata.get("side_effects"):
            return ExecutionAssessment("partially_completed", "Goal or side effects need review", valid)
        return ExecutionAssessment("completed", "Observed result matches goal", valid)
