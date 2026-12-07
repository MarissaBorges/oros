"""Tests for F07 InferenceManager voice priorities, cancel-while-waiting, anti-starvation, 15 metrics, and OrosApplication wiring."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from backend.app.bootstrap import create_application
from backend.contracts.voice import VoiceProfile
from backend.infrastructure.models.inference_manager import InferenceManager
from backend.runtime.background import ResourceSnapshot
from backend.speech.realtime import (
    SimulatedAudioCapture,
    SimulatedAudioPlayback,
    SimulatedIncrementalTtsEngine,
    VoiceRuntimeManager,
)


def _healthy_probe() -> ResourceSnapshot:
    return ResourceSnapshot(
        cpu_percent=22.0,
        ram_percent=38.0,
        disk_free_gb=120.0,
        vram_used_mb=240.0,
        gpu_busy=False,
    )


def test_inference_manager_voice_priorities_cancellation_and_anti_starvation() -> None:
    now = [0.0]
    im = InferenceManager(starvation_age_seconds=1.0, clock=lambda: now[0])

    # 1. Cancel while waiting aborts cleanly without leaking _waiters
    cancel_ev = threading.Event()
    err_box: list[BaseException] = []
    started = threading.Event()

    with im.lease("voice_llm"):
        def _waiter() -> None:
            started.set()
            try:
                with im.lease("voice_asr", cancel_event=cancel_ev):
                    pass
            except BaseException as exc:
                err_box.append(exc)

        t = threading.Thread(target=_waiter, daemon=True)
        t.start()
        assert started.wait(timeout=1.0)
        time.sleep(0.03)
        cancel_ev.set()
        t.join(timeout=1.0)

    assert len(err_box) == 1 and isinstance(err_box[0], InterruptedError)
    st = im.status()
    assert st["waiting"] == 0
    assert st["cancellations"] == 1

    # 2. Aging prevents starvation of background indexing when aged >= 2.0s
    order: list[str] = []
    with im.lease("conversation"):
        now[0] = 0.0
        t_idx = threading.Thread(target=lambda: (im.lease("indexing").__enter__(), order.append("indexing")), daemon=True)
        # Simpler explicit context usage:
        def _run_bg():
            with im.lease("indexing"):
                order.append("indexing")

        def _run_voice():
            with im.lease("voice_llm"):
                order.append("voice_llm")

        t_bg = threading.Thread(target=_run_bg, daemon=True)
        t_bg.start()
        time.sleep(0.03)
        # Advance clock past 2*starvation_age_seconds so indexing ages down to priority 0, earlier sequence!
        now[0] = 3.0
        t_v = threading.Thread(target=_run_voice, daemon=True)
        t_v.start()
        time.sleep(0.03)

    t_bg.join(timeout=1.0)
    t_v.join(timeout=1.0)
    assert order == ["indexing", "voice_llm"]


def test_metrics_collector_15_voice_metrics_and_application_lifecycle(tmp_path: Path) -> None:
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
        resource_probe=_healthy_probe,
        recover_on_start=False,
    )
    try:
        # Lazy initialization: no active session or loaded models on startup
        assert app.voice_runtime is not None
        assert app.voice_runtime.is_session_active() is False

        # Capture & playback run independently of InferenceManager GPU lease
        with app.inference_runtime.inference_manager.lease("indexing"):
            sim_cap = SimulatedAudioCapture(sample_rate=16000, frame_ms=20)
            sim_cap.start()
            sim_cap.push_silence_ms(60)
            frame = sim_cap.read_frame(timeout=0.1)
            sim_cap.stop()
            assert frame is not None

        # ModelLifecycle does NOT unload while voice session is active
        vr = VoiceRuntimeManager(
            app.context.config_manager,
            app.conversational_runtime,
            app.inference_runtime,
            event_bus=app.context.event_bus,
            metrics_collector=app.metrics,
            capture_factory=lambda: SimulatedAudioCapture(sample_rate=16000, frame_ms=20),
            playback_factory=lambda: SimulatedAudioPlayback(),
            tts_factory=lambda: SimulatedIncrementalTtsEngine(),
        )
        app.model_lifecycle._voice_runtime = vr  # type: ignore[attr-defined]
        vr.start_session(simulate=True)
        assert vr.is_session_active() is True
        app.context.config_manager.update({"resources": {"model_idle_unload_seconds": 0.0}})
        idle_while_active = app.model_lifecycle.check_idle_once()
        assert idle_while_active["voice_unloaded"] is False
        vr.stop_session()

        # Verify all 15 mandatory §11 voice metrics + untouched 11 baseline keys
        for metric, vals in (
            ("capture_ms", (0.4, 0.8, 1.2)),
            ("vad_ms", (0.2, 0.3, 0.5)),
            ("asr_partial_ms", (210.0, 290.0, 350.0)),
            ("asr_final_ms", (420.0, 510.0, 620.0)),
            ("llm_ttft_ms", (65.0, 80.0, 95.0)),
            ("tts_first_audio_ms", (90.0, 110.0, 140.0)),
            ("tts_segment_ms", (70.0, 85.0, 100.0)),
            ("barge_in_ms", (12.0, 18.0, 25.0)),
        ):
            for v in vals:
                app.metrics.record_voice_event_metric(metric, v)
        app.metrics.record_voice_event_metric("cancellations", 2.0)
        app.metrics.record_voice_event_metric("provider_failures", 1.0)
        app.metrics.record_voice_queue_depths({"capture": 3, "playback": 1}, dropped_frames=2)

        snap = app.metrics.voice_metrics_snapshot()
        expected_keys = {
            "capture_ms",
            "vad_ms",
            "asr_partial_ms",
            "asr_final_ms",
            "llm_ttft_ms",
            "tts_first_audio_ms",
            "tts_segment_ms",
            "barge_in_ms",
            "cpu_percent",
            "ram_percent",
            "vram_used_mb",
            "dropped_frames",
            "queue_depths",
            "cancellations",
            "provider_failures",
        }
        assert expected_keys <= set(snap.keys())
        assert snap["asr_partial_ms"]["median"] == 290.0
        assert snap["dropped_frames"] == 2
        assert snap["cancellations"] == 2
        assert snap["provider_failures"] == 1
        assert snap["cpu_percent"] == 22.0

        # Baseline 11 keys remain intact
        base = app.metrics.baseline_snapshot()
        assert len(base) == 11
    finally:
        app.stop()
