"""Performance, concurrency, Whisper/LLM admission, metrics separation, and recovery tests (OROS-F28)."""

from __future__ import annotations

import array
import io
import math
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.app import create_application
from backend.contracts import (
    Evidence,
    EvidenceType,
    ModelMessage,
    ModelProfile,
    ModelRequest,
    PermissionLevel,
    StandardEventType,
    Task,
    TaskState,
)
from backend.contracts.models import ModelCapabilities, ModelResponse, ModelUsage
from backend.infrastructure.models.provider import ModelProvider
from backend.runtime.background import ResourceSnapshot, TaskExecutionContext


def _healthy_probe() -> ResourceSnapshot:
    return ResourceSnapshot(
        cpu_percent=20.0,
        ram_percent=35.0,
        disk_free_gb=120.0,
        vram_used_mb=256.0,
        gpu_busy=False,
    )


def _tone_wav(ms: int = 700) -> bytes:
    rate = 16000
    n = int(rate * ms / 1000)
    samples = [int(8000 * math.sin(2.0 * math.pi * 220.0 * i / rate)) for i in range(n)]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(array.array("h", samples).tobytes())
    return buf.getvalue()


class _ControlledStubProvider(ModelProvider):
    def __init__(self, *, delay_s: float = 0.08) -> None:
        self.delay_s = delay_s
        self.loaded = False
        self.unloaded: list[str] = []
        self.calls: list[str] = []
        self.entered = threading.Event()
        self.release: threading.Event | None = None

    def capabilities(self) -> ModelCapabilities:
        return ModelCapabilities(
            provider="local",
            model_name="qwen2.5:3b",
            supports_tools=True,
            supports_structured_output=True,
        )

    def infer(self, request: ModelRequest) -> ModelResponse:
        self.loaded = True
        kind = str(request.metadata.get("task_kind") or "conversation")
        self.calls.append(kind)
        self.entered.set()
        if self.release is not None and kind == "indexing":
            self.release.wait(timeout=2.0)
        elif self.delay_s > 0:
            time.sleep(self.delay_s)
        return ModelResponse(
            request_id=request.request_id,
            provider="local",
            model_name=request.model_name or "qwen2.5:3b",
            profile=request.profile,
            content=f"Resposta para {kind}",
            usage=ModelUsage(
                prompt_tokens=20,
                completion_tokens=12,
                total_tokens=32,
                latency_ms=max(10.0, self.delay_s * 1000.0),
                ttft_ms=82.5,
                load_ms=35.0,
                tokens_per_second=48.0,
            ),
        )

    def generate_structured(self, request: ModelRequest, schema: dict[str, Any]) -> ModelResponse:
        return self.infer(request)

    def generate_with_tools(self, request: ModelRequest, tools: list[dict[str, Any]]) -> ModelResponse:
        return self.infer(request)

    def unload(self, model_name: str | None = None) -> bool:
        self.loaded = False
        if model_name:
            self.unloaded.append(model_name)
        return True


@dataclass
class _FakeSeg:
    text: str = "OROS verifique os módulos NOMOS"
    start: float = 0.0
    end: float = 0.7
    avg_logprob: float = -0.18
    no_speech_prob: float = 0.03
    compression_ratio: float = 1.1


@dataclass
class _FakeInfo:
    language: str = "pt"
    duration: float = 0.7


class _FakeWhisperModel:
    def transcribe(self, _stream, **_kwargs):
        return iter([_FakeSeg()]), _FakeInfo()


def test_e2_11_e2_16_non_blocking_conversation_separate_metrics_and_discovery(
    tmp_path: Path,
) -> None:
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
        resource_probe=_healthy_probe,
        recover_on_start=False,
    )
    stub = _ControlledStubProvider(delay_s=0.18)
    app.inference_runtime.provider = stub
    app.inference_runtime.providers["local"] = stub

    bg_started = threading.Event()
    bg_release = threading.Event()

    def slow_diag(ctx: TaskExecutionContext) -> dict[str, Any]:
        bg_started.set()
        app.inference_runtime.infer(
            ModelRequest(
                messages=[ModelMessage(role="user", content="Analisar telemetria")],
                profile=ModelProfile.KNOWLEDGE,
                metadata={"task_kind": "diagnostics"},
            )
        )
        bg_release.wait(timeout=3.0)
        ctx.check_cancelled()
        ctx.report_discovery(
            "Anomalia detectada em partição /var.",
            evidence=Evidence(
                task_id=ctx.task.id,
                evidence_type=EvidenceType.SYSTEM_OBSERVATION,
                source="system_diagnostics",
                observed_result="/var usage 92%",
                metadata={
                    "discovery": "Partição /var em 92% de ocupação",
                    "potential_impact": "Risco de falha de gravação de logs",
                    "recommended_action": "Limpar cache antigo de pacotes",
                    "permission": PermissionLevel.P2.value,
                    "relevance": 0.9,
                    "severity": "high",
                },
            ),
        )
        return {"status": "checked", "warning": True}

    app.background_runtime.register_handler("system_diagnostics", slow_diag)
    app.start()
    try:
        # Trigger §9.2 deterministic immediate confirmation while background LLM + diagnostics run
        turn1 = app.conversational_runtime.handle_message("O.R.O.S., verifica meu computador.")
        assert turn1.intent == "background_task"
        assert turn1.response_mode == "deterministic"
        assert turn1.task_id is not None
        assert turn1.ack_latency_ms < 250.0
        assert bg_started.wait(timeout=2.0)

        # Conversation remains immediately responsive while background task is still running
        turn2 = app.conversational_runtime.handle_message(
            "Listar tarefas",
            session_id=turn1.session_id,
        )
        assert turn2.intent == "task_control"
        assert turn2.response_mode == "deterministic"
        assert turn2.ack_latency_ms < 250.0
        assert turn2.active_tasks_count >= 1

        bg_release.set()
        finished = app.background_runtime.wait_for_task(turn1.task_id, timeout=4.0)
        assert finished is not None and finished.state == TaskState.COMPLETED

        # Discovery propagated proactively (E2-16)
        notifs = app.conversational_runtime.consume_notifications(session_id=turn1.session_id)
        assert any(n["kind"] == "discovery" for n in notifs)
        assert any(n["kind"] == "completed" for n in notifs)
        initiative_events = app.context.event_bus.replay(
            event_type=StandardEventType.INITIATIVE_DETECTED.value,
            task_id=turn1.task_id,
        )
        assert len(initiative_events) >= 1

        # Metrics strictly separate deterministic ack vs LLM TTFT / total latency (§13.1)
        sep = app.metrics.inference_metrics_snapshot()
        assert sep["separation_guaranteed"] is True
        assert sep["ack_latency_ms"]["count"] == 2
        assert sep["ack_latency_ms"]["max"] < 250.0
        assert sep["inference_ttft_ms"]["count"] == 1
        assert sep["inference_ttft_ms"]["avg"] == 82.5
        assert sep["inference_total_ms"]["count"] == 1
        assert sep["inference_total_ms"]["avg"] >= 180.0
        assert sep["inference_calls"]["succeeded"] == 1
        assert app.background_runtime.resource_manager.is_inference_active() is False
    finally:
        bg_release.set()
        app.stop()


def test_e2_13_llm_whisper_shared_admission_no_deadlock_and_idle_unload(
    tmp_path: Path,
) -> None:
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
        resource_probe=_healthy_probe,
        recover_on_start=False,
    )
    stub = _ControlledStubProvider(delay_s=0.04)
    stub.release = threading.Event()
    app.inference_runtime.provider = stub
    app.inference_runtime.providers["local"] = stub
    app.speech_pipeline.engine._model_factory = lambda *_: _FakeWhisperModel()  # type: ignore[attr-defined]
    app.speech_pipeline.vram_coordinator._vram_probe = lambda: 900 if stub.loaded else 3200  # type: ignore[attr-defined]
    app.speech_pipeline.vram_coordinator._cuda_probe = lambda: True  # type: ignore[attr-defined]

    app.start()
    try:
        # 1. Start slow indexing inference holding InferenceManager lease
        with ThreadPoolExecutor(max_workers=3) as pool:
            idx_future = pool.submit(
                app.inference_runtime.infer,
                ModelRequest(
                    messages=[ModelMessage(role="user", content="Indexar vault")],
                    profile=ModelProfile.KNOWLEDGE,
                    metadata={"task_kind": "indexing"},
                ),
            )
            assert stub.entered.wait(timeout=2.0)
            assert app.background_runtime.resource_manager.is_inference_active() is True

            # Queue Whisper (allow_llm_unload=True) and a lower-priority indexing call concurrently.
            # Whisper re-enters InferenceManager on its own thread to call unload_active() without deadlock!
            whisper_future = pool.submit(
                app.speech_pipeline.transcribe,
                _tone_wav(),
                requested_device="auto",
                allow_llm_unload=True,
            )
            second_idx_future = pool.submit(
                app.inference_runtime.infer,
                ModelRequest(
                    messages=[ModelMessage(role="user", content="Indexar extra")],
                    profile=ModelProfile.KNOWLEDGE,
                    metadata={"task_kind": "indexing"},
                ),
            )
            deadline = time.monotonic() + 2.0
            while int(app.inference_runtime.inference_manager.status()["waiting"]) < 2 and time.monotonic() < deadline:
                time.sleep(0.002)
            assert app.inference_runtime.inference_manager.status()["waiting"] >= 2

            stub.release.set()
            idx_future.result(timeout=3.0)
            w_res = whisper_future.result(timeout=3.0)
            second_idx_future.result(timeout=3.0)

        assert w_res.ok is True
        assert w_res.vram_plan is not None
        assert w_res.vram_plan.llm_unloaded is True
        assert w_res.vram_plan.selected_device == "cuda"
        assert "qwen2.5:3b" in stub.unloaded
        assert app.background_runtime.resource_manager.is_inference_active() is False

        # Whisper telemetry recorded separately
        sep = app.metrics.inference_metrics_snapshot()
        assert sep["whisper_latency_ms"]["count"] == 1
        assert sep["inference_calls"]["succeeded"] == 2

        # Idle unload via ModelLifecycle when idle_seconds=0
        app.context.config_manager.update({"resources": {"model_idle_unload_seconds": 0.0}})
        idle_outcome = app.model_lifecycle.check_idle_once()
        assert idle_outcome["llm_unloaded"] is True
        assert idle_outcome["whisper_unloaded"] is True
        assert app.inference_runtime.active_state() == (None, None)
        assert app.speech_pipeline.status()["loaded"] is False
    finally:
        if stub.release is not None:
            stub.release.set()
        app.stop()


def test_e2_12_task_recovery_under_load_across_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "oros.sqlite3"
    log_dir = tmp_path / "logs"

    app1 = create_application(
        db_path=db_path,
        log_dir=log_dir,
        legacy_json_path=None,
        auto_start=True,
        resource_probe=_healthy_probe,
        recover_on_start=False,
    )
    recovered_ids: list[str] = []
    for idx in range(3):
        t = app1.orchestrator.create_task(
            Task(
                description=f"Recuperar job {idx}",
                origin="test",
                state=TaskState.RUNNING,
                metadata={
                    "handler_name": "checkpoint_worker",
                    "idempotent": True,
                    "recoverable": True,
                    "checkpoint": {"step": idx + 1},
                },
            )
        )
        recovered_ids.append(t.id)

    non_idem = app1.orchestrator.create_task(
        Task(
            description="Ação sensível interrompida",
            origin="test",
            state=TaskState.RUNNING,
            metadata={
                "handler_name": "checkpoint_worker",
                "idempotent": False,
                "recoverable": True,
            },
        )
    )
    app1.stop()

    seen_steps: list[int] = []
    app2 = create_application(
        db_path=db_path,
        log_dir=log_dir,
        legacy_json_path=None,
        auto_start=False,
        resource_probe=_healthy_probe,
        recover_on_start=True,
    )

    def checkpoint_worker(ctx: TaskExecutionContext) -> dict[str, Any]:
        step = int(ctx.checkpoint.get("step", 0))
        seen_steps.append(step)
        ctx.add_evidence(
            Evidence(
                task_id=ctx.task.id,
                evidence_type=EvidenceType.SYSTEM_OBSERVATION,
                source="recovery_worker",
                observed_result=f"Resumed at step {step}",
            )
        )
        return {"resumed_step": step}

    app2.background_runtime.register_handler("checkpoint_worker", checkpoint_worker)
    app2.start()
    try:
        for tid in recovered_ids:
            done = app2.background_runtime.wait_for_task(tid, timeout=4.0)
            assert done is not None and done.state == TaskState.COMPLETED

        assert sorted(seen_steps) == [1, 2, 3]
        gated = app2.context.tasks.get(non_idem.id)
        assert gated is not None and gated.state == TaskState.AWAITING_APPROVAL

        snap = app2.metrics.baseline_snapshot()
        assert snap["task_recovery_rate"]["recovered"] == 3
        assert snap["task_recovery_rate"]["rate"] == 1.0
    finally:
        app2.stop()
