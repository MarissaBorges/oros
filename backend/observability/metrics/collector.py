"""Baseline metric collector covering all Section 14.3 observability metrics."""

from __future__ import annotations

import math
import statistics
import threading
import time
from dataclasses import asdict, is_dataclass
from typing import Any, Callable

from backend.contracts.events import Event, StandardEventType
from backend.core.event_bus import EventBus
from backend.core.protocols import (
    EventStoreProtocol,
    EvidenceStoreProtocol,
    ExecutionLogStoreProtocol,
    TaskStoreProtocol,
)
from backend.infrastructure.persistence.repositories.knowledge import SQLiteKnowledgeRepository
from backend.observability.evidence.auditor import evaluate_task_integrity


def _latency_stats(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"count": 0, "avg": None, "p95": None, "max": None}
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil(0.95 * len(ordered)) - 1))
    return {
        "count": len(ordered),
        "avg": round(sum(ordered) / len(ordered), 3),
        "p95": round(ordered[idx], 3),
        "max": round(ordered[-1], 3),
    }


class MetricsCollector:
    """Thread-safe collector for Section 14.3 baseline operational metrics."""

    def __init__(
        self,
        *,
        tasks: TaskStoreProtocol | None = None,
        evidences: EvidenceStoreProtocol | None = None,
        events: EventStoreProtocol | None = None,
        execution_logs: ExecutionLogStoreProtocol | None = None,
        knowledge_store: SQLiteKnowledgeRepository | None = None,
        resource_probe: Callable[[], Any] | None = None,
    ) -> None:
        self._tasks = tasks
        self._evidences = evidences
        self._events = events
        self._execution_logs = execution_logs
        self._knowledge_store = knowledge_store
        self._resource_probe = resource_probe
        self._lock = threading.Lock()
        self._ack_latencies: list[float] = []
        self._task_latencies: list[float] = []
        self._task_start_perf: dict[str, float] = {}
        self._tool_total = 0
        self._tool_succeeded = 0
        self._recovered_count = 0
        self._recovery_events_total = 0
        self._seen_recovery_event_ids: set[str] = set()
        self._behavioral_total = 0
        self._behavioral_failed = 0
        self._research_citations: list[float] = []
        self._research_economies: list[float] = []
        self._session_costs: dict[str, float] = {}
        self._inference_ttft_ms: list[float] = []
        self._inference_total_ms: list[float] = []
        self._inference_load_ms: list[float] = []
        self._inference_tps: list[float] = []
        self._inference_total = 0
        self._inference_succeeded = 0
        self._inference_failed = 0
        self._inference_by_kind: dict[str, int] = {}
        self._whisper_latencies: list[float] = []
        self._whisper_confidences: list[float] = []
        self._whisper_confirmations = 0
        self._voice_latencies: dict[str, list[float]] = {
            "capture_ms": [],
            "vad_ms": [],
            "asr_partial_ms": [],
            "asr_final_ms": [],
            "llm_ttft_ms": [],
            "tts_first_audio_ms": [],
            "tts_segment_ms": [],
            "barge_in_ms": [],
        }
        self._voice_counters: dict[str, int] = {
            "dropped_frames": 0,
            "cancellations": 0,
            "provider_failures": 0,
            "profile_switches": 0,
        }
        self._voice_queue_depths: dict[str, int] = {}

    def record_initial_ack(
        self, latency_ms: float, *, session_id: str | None = None
    ) -> None:
        del session_id
        with self._lock:
            self._ack_latencies.append(max(0.0, float(latency_ms)))

    def record_task_latency(
        self, latency_ms: float, *, task_id: str | None = None
    ) -> None:
        del task_id
        with self._lock:
            self._task_latencies.append(max(0.0, float(latency_ms)))

    def record_tool_call(
        self, tool_name: str, *, success: bool, duration_ms: float | None = None
    ) -> None:
        del tool_name, duration_ms
        with self._lock:
            self._tool_total += 1
            if success:
                self._tool_succeeded += 1

    def record_behavioral_check(self, name: str, *, passed: bool) -> None:
        del name
        with self._lock:
            self._behavioral_total += 1
            if not passed:
                self._behavioral_failed += 1

    def record_research_quality(
        self,
        *,
        cited_claims: int,
        total_claims: int,
        context_economy_ratio: float | None = None,
    ) -> None:
        if total_claims < 0 or cited_claims < 0:
            raise ValueError("Claim counts cannot be negative")
        ratio = (cited_claims / total_claims) if total_claims > 0 else 1.0
        with self._lock:
            self._research_citations.append(min(1.0, ratio))
            if context_economy_ratio is not None:
                self._research_economies.append(max(0.0, float(context_economy_ratio)))

    def record_external_cost(
        self, session_id: str, cost_usd: float, *, provider: str = "external"
    ) -> None:
        del provider
        with self._lock:
            self._session_costs[session_id] = self._session_costs.get(session_id, 0.0) + max(
                0.0, float(cost_usd)
            )

    def record_inference(
        self,
        latency_ms: float,
        *,
        ttft_ms: float | None = None,
        tokens_per_second: float | None = None,
        load_ms: float | None = None,
        model_name: str | None = None,
        task_kind: str = "conversation",
        success: bool = True,
    ) -> None:
        """Record LLM inference metrics separately from deterministic ack latency."""
        del model_name
        with self._lock:
            self._inference_total += 1
            if success:
                self._inference_succeeded += 1
            else:
                self._inference_failed += 1
            self._inference_by_kind[task_kind] = self._inference_by_kind.get(task_kind, 0) + 1
            self._inference_total_ms.append(max(0.0, float(latency_ms)))
            if ttft_ms is not None:
                self._inference_ttft_ms.append(max(0.0, float(ttft_ms)))
            if load_ms is not None:
                self._inference_load_ms.append(max(0.0, float(load_ms)))
            if tokens_per_second is not None:
                self._inference_tps.append(max(0.0, float(tokens_per_second)))

    def record_whisper(
        self,
        latency_ms: float,
        *,
        model_name: str | None = None,
        confidence: float | None = None,
        requires_confirmation: bool = False,
    ) -> None:
        """Record Whisper transcription telemetry separately from LLM inference."""
        del model_name
        with self._lock:
            self._whisper_latencies.append(max(0.0, float(latency_ms)))
            if confidence is not None:
                self._whisper_confidences.append(max(0.0, min(1.0, float(confidence))))
            if requires_confirmation:
                self._whisper_confirmations += 1

    def inference_metrics_snapshot(self) -> dict[str, Any]:
        """Return Etapa 2 §13.1 metrics separating deterministic ack from LLM/Whisper latencies."""
        with self._lock:
            return {
                "ack_latency_ms": _latency_stats(self._ack_latencies),
                "inference_ttft_ms": _latency_stats(self._inference_ttft_ms),
                "inference_total_ms": _latency_stats(self._inference_total_ms),
                "inference_load_ms": _latency_stats(self._inference_load_ms),
                "tokens_per_second": _latency_stats(self._inference_tps),
                "inference_calls": {
                    "total": self._inference_total,
                    "succeeded": self._inference_succeeded,
                    "failed": self._inference_failed,
                    "by_kind": dict(self._inference_by_kind),
                },
                "whisper_latency_ms": _latency_stats(self._whisper_latencies),
                "whisper_confidence": _latency_stats(self._whisper_confidences),
                "whisper_confirmations": self._whisper_confirmations,
                "separation_guaranteed": True,
            }

    def record_voice_event_metric(self, metric_name: str, value: float) -> None:
        """Record a realtime voice latency sample or counter increment."""
        with self._lock:
            if metric_name in self._voice_latencies:
                buf = self._voice_latencies[metric_name]
                buf.append(max(0.0, float(value)))
                if len(buf) > 2000:
                    del buf[: len(buf) - 2000]
            elif metric_name in self._voice_counters:
                self._voice_counters[metric_name] += max(0, int(round(value)))

    def record_voice_queue_depths(self, depths: dict[str, int], *, dropped_frames: int | None = None) -> None:
        """Update latest queue depths and optional dropped capture frame total."""
        with self._lock:
            self._voice_queue_depths = {str(k): max(0, int(v)) for k, v in depths.items()}
            if dropped_frames is not None:
                self._voice_counters["dropped_frames"] = max(
                    self._voice_counters["dropped_frames"], int(dropped_frames)
                )

    def voice_metrics_snapshot(self) -> dict[str, Any]:
        """Return all 15 mandatory §11 realtime voice telemetry metrics."""
        def _rich_stats(vals: list[float]) -> dict[str, Any]:
            if not vals:
                return {"count": 0, "avg": None, "median": None, "p95": None, "max": None}
            ordered = sorted(vals)
            idx = max(0, min(len(ordered) - 1, math.ceil(0.95 * len(ordered)) - 1))
            return {
                "count": len(ordered),
                "avg": round(sum(ordered) / len(ordered), 3),
                "median": round(float(statistics.median(ordered)), 3),
                "p95": round(ordered[idx], 3),
                "max": round(ordered[-1], 3),
            }

        res = self._resource_dict() or {}
        with self._lock:
            return {
                "capture_ms": _rich_stats(self._voice_latencies["capture_ms"]),
                "vad_ms": _rich_stats(self._voice_latencies["vad_ms"]),
                "asr_partial_ms": _rich_stats(self._voice_latencies["asr_partial_ms"]),
                "asr_final_ms": _rich_stats(self._voice_latencies["asr_final_ms"]),
                "llm_ttft_ms": _rich_stats(self._voice_latencies["llm_ttft_ms"]),
                "tts_first_audio_ms": _rich_stats(self._voice_latencies["tts_first_audio_ms"]),
                "tts_segment_ms": _rich_stats(self._voice_latencies["tts_segment_ms"]),
                "barge_in_ms": _rich_stats(self._voice_latencies["barge_in_ms"]),
                "cpu_percent": res.get("cpu_percent"),
                "ram_percent": res.get("ram_percent"),
                "vram_used_mb": res.get("vram_used_mb"),
                "dropped_frames": self._voice_counters["dropped_frames"],
                "queue_depths": dict(self._voice_queue_depths),
                "cancellations": self._voice_counters["cancellations"],
                "provider_failures": self._voice_counters["provider_failures"],
                "profile_switches": self._voice_counters["profile_switches"],
            }

    def _on_task_event(self, event: Event) -> None:
        if event.event_type == StandardEventType.TASK_STARTED.value and event.task_id:
            with self._lock:
                self._task_start_perf[event.task_id] = time.perf_counter()
        elif event.event_type in (
            StandardEventType.TASK_COMPLETED.value,
            StandardEventType.TASK_FAILED.value,
        ) and event.task_id:
            with self._lock:
                started = self._task_start_perf.pop(event.task_id, None)
                if started is not None:
                    self._task_latencies.append(
                        round((time.perf_counter() - started) * 1000.0, 3)
                    )
        elif event.event_type == StandardEventType.TASK_RECOVERED.value:
            with self._lock:
                if event.id not in self._seen_recovery_event_ids:
                    self._seen_recovery_event_ids.add(event.id)
                    self._recovery_events_total += 1
                    if event.payload.get("recovered", True):
                        self._recovered_count += 1

    def attach_event_bus(self, event_bus: EventBus) -> None:
        event_bus.subscribe(
            "task.*",
            self._on_task_event,
            subscriber_name="metrics_collector",
        )

    def _resource_dict(self) -> dict[str, Any] | None:
        if self._resource_probe is None:
            return None
        snapshot = self._resource_probe()
        if snapshot is None:
            return None
        if is_dataclass(snapshot) and not isinstance(snapshot, type):
            return asdict(snapshot)
        if isinstance(snapshot, dict):
            return dict(snapshot)
        return None

    def baseline_snapshot(self) -> dict[str, Any]:
        """Compute current observed baseline values for all 11 Section 14.3 metrics."""
        if self._events is not None:
            persisted_rec = self._events.list_events(
                event_type=StandardEventType.TASK_RECOVERED.value, limit=500
            )
            with self._lock:
                for ev in persisted_rec:
                    if ev.id not in self._seen_recovery_event_ids:
                        self._seen_recovery_event_ids.add(ev.id)
                        self._recovery_events_total += 1
                        if ev.payload.get("recovered", True):
                            self._recovered_count += 1

        with self._lock:
            ack_stats = _latency_stats(self._ack_latencies)
            task_lat_stats = _latency_stats(self._task_latencies)
            tool_total = self._tool_total
            tool_ok = self._tool_succeeded
            recovered = self._recovered_count
            recovery_total = self._recovery_events_total
            behav_total = self._behavioral_total
            behav_failed = self._behavioral_failed
            citations = list(self._research_citations)
            economies = list(self._research_economies)
            sessions_cost_count = len(self._session_costs)
            total_usd = round(sum(self._session_costs.values()), 6)

        if self._tasks is not None and self._evidences is not None:
            integrity = evaluate_task_integrity(self._tasks, self._evidences)
            exec_accuracy = {
                "checked_tasks": integrity["total_tasks"],
                "consistent_tasks": integrity["consistent_tasks"],
                "rate": integrity["execution_state_accuracy"],
            }
            false_completion = {
                "completed_tasks": integrity["completed_tasks"],
                "unverified_completed": len(integrity["unverified_completed_task_ids"]),
                "rate": integrity["false_completion_rate"],
            }
        else:
            exec_accuracy = {"checked_tasks": 0, "consistent_tasks": 0, "rate": None}
            false_completion = {"completed_tasks": 0, "unverified_completed": 0, "rate": None}

        vault_edits = (
            self._knowledge_store.list_vault_edits(limit=1000)
            if self._knowledge_store is not None
            else []
        )
        total_vault = len(vault_edits)
        verified_vault = sum(1 for item in vault_edits if item.get("verified"))
        backed_up_updates = sum(
            1
            for item in vault_edits
            if item.get("operation") != "create" and item.get("backup_path")
        )

        return {
            "initial_ack_latency_ms": ack_stats,
            "task_total_latency_ms": task_lat_stats,
            "tool_success_rate": {
                "total": tool_total,
                "succeeded": tool_ok,
                "rate": round(tool_ok / tool_total, 4) if tool_total else None,
            },
            "task_recovery_rate": {
                "recovered": recovered,
                "total_recovery_events": recovery_total,
                "rate": round(recovered / recovery_total, 4) if recovery_total else None,
            },
            "execution_state_accuracy": exec_accuracy,
            "false_completion_rate": false_completion,
            "resource_usage": self._resource_dict(),
            "behavioral_regressions": {
                "total_checks": behav_total,
                "failed_checks": behav_failed,
                "regression_rate": (
                    round(behav_failed / behav_total, 4) if behav_total else None
                ),
            },
            "research_quality": {
                "samples": len(citations),
                "avg_citation_ratio": (
                    round(sum(citations) / len(citations), 4) if citations else None
                ),
                "avg_context_economy_ratio": (
                    round(sum(economies) / len(economies), 4) if economies else None
                ),
            },
            "vault_edit_quality": {
                "total_edits": total_vault,
                "verified_edits": verified_vault,
                "backed_up_updates": backed_up_updates,
                "verification_rate": (
                    round(verified_vault / total_vault, 4) if total_vault else None
                ),
            },
            "external_session_cost_usd": {
                "sessions": sessions_cost_count,
                "total_usd": total_usd,
            },
        }
