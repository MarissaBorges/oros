"""Admission ordering, re-entrancy, state listeners, and idle lifecycle under concurrent inference (OROS-F28)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Event
import time
from typing import Any

import pytest

from backend.config.config_manager import ConfigManager
from backend.contracts.models import (
    ModelCapabilities,
    ModelMessage,
    ModelProfile,
    ModelRequest,
    ModelResponse,
    ModelUsage,
)
from backend.core.event_bus import EventBus
from backend.core.model_router import DefaultModelRouter
from backend.infrastructure.models.inference_manager import InferenceManager
from backend.infrastructure.models.inference_runtime import InferenceRuntime
from backend.infrastructure.models.model_lifecycle import ModelLifecycle
from backend.infrastructure.models.provider import ModelProvider
from backend.speech import FasterWhisperEngine, SpeechPipeline


class _StubModelProvider(ModelProvider):
    def __init__(self) -> None:
        self.unloaded: list[str] = []

    def capabilities(self) -> ModelCapabilities:
        return ModelCapabilities(
            provider="local",
            model_name="qwen2.5:3b",
            supports_tools=True,
            supports_structured_output=True,
        )

    def infer(self, request: ModelRequest) -> ModelResponse:
        return ModelResponse(
            request_id=request.request_id,
            provider="local",
            model_name=request.model_name or "qwen2.5:3b",
            profile=request.profile,
            content="ok",
            usage=ModelUsage(
                prompt_tokens=5,
                completion_tokens=3,
                total_tokens=8,
                latency_ms=12.0,
                ttft_ms=5.0,
                load_ms=2.0,
                tokens_per_second=50.0,
            ),
        )

    def generate_structured(self, request: ModelRequest, schema: dict[str, Any]) -> ModelResponse:
        return self.infer(request)

    def generate_with_tools(self, request: ModelRequest, tools: list[dict[str, Any]]) -> ModelResponse:
        return self.infer(request)

    def unload(self, model_name: str | None = None) -> bool:
        if model_name:
            self.unloaded.append(model_name)
        return True


@dataclass
class _FakeSeg:
    text: str = "OROS status"
    start: float = 0.0
    end: float = 0.5
    avg_logprob: float = -0.15
    no_speech_prob: float = 0.02
    compression_ratio: float = 1.1


@dataclass
class _FakeInfo:
    language: str = "pt"
    duration: float = 0.5


class _FakeWhisperModel:
    def transcribe(self, _stream, **_kwargs):
        return iter([_FakeSeg()]), _FakeInfo()


def test_waiting_conversation_precedes_indexing():
    manager = InferenceManager()
    entered = Event()
    release = Event()
    order: list[str] = []

    def first():
        with manager.lease("research"):
            entered.set()
            assert release.wait(2)

    def waiter(kind: str):
        with manager.lease(kind):
            order.append(kind)

    with ThreadPoolExecutor(max_workers=3) as pool:
        a = pool.submit(first)
        assert entered.wait(2)
        b = pool.submit(waiter, "indexing")
        c = pool.submit(waiter, "conversation")
        deadline = time.monotonic() + 2
        while int(manager.status()["waiting"]) < 2 and time.monotonic() < deadline:
            time.sleep(0.001)
        assert manager.status()["waiting"] == 2
        release.set()
        a.result(timeout=2)
        b.result(timeout=2)
        c.result(timeout=2)
    assert order == ["conversation", "indexing"]


def test_idle_unload_waits_for_active_inference():
    now = [0.0]
    manager = InferenceManager(idle_seconds=10, clock=lambda: now[0])
    calls: list[bool] = []
    with manager.lease():
        now[0] = 20
        assert manager.unload_if_idle(lambda: calls.append(True) or True) is False
    now[0] = 29
    assert manager.unload_if_idle(lambda: calls.append(True) or True) is False
    now[0] = 31
    assert manager.unload_if_idle(lambda: calls.append(True) or True) is True
    assert calls == [True]


def test_same_thread_reentrant_lease_and_state_listener():
    states: list[bool] = []
    manager = InferenceManager(on_state_change=states.append)
    assert manager.holds_lease() is False

    with manager.lease("whisper"):
        assert manager.holds_lease() is True
        assert manager.status()["recursion_depth"] == 1
        with manager.lease("whisper"):
            assert manager.holds_lease() is True
            assert manager.status()["recursion_depth"] == 2
        assert manager.status()["busy"] is True
        assert manager.status()["recursion_depth"] == 1

    assert manager.holds_lease() is False
    assert manager.status()["busy"] is False
    assert manager.status()["recursion_depth"] == 0
    assert states == [True, False]


def test_lease_timeout_cleans_up_waiters():
    manager = InferenceManager()
    entered = Event()
    release = Event()

    def holder():
        with manager.lease("conversation"):
            entered.set()
            assert release.wait(2)

    with ThreadPoolExecutor(max_workers=1) as pool:
        fut = pool.submit(holder)
        assert entered.wait(2)
        with pytest.raises(TimeoutError):
            with manager.lease("indexing", timeout=0.05):
                pass
        assert manager.status()["waiting"] == 0
        release.set()
        fut.result(timeout=2)


def test_model_lifecycle_unloads_idle_llm_and_whisper_and_emits_event():
    now = [0.0]
    clock = lambda: now[0]
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    provider = _StubModelProvider()
    manager = InferenceManager(idle_seconds=15.0, clock=clock)
    runtime = InferenceRuntime(
        provider,
        DefaultModelRouter(cfg),
        providers={"local": provider},
        inference_manager=manager,
    )
    engine = FasterWhisperEngine(
        cfg,
        model_factory=lambda *_: _FakeWhisperModel(),
        clock=clock,
    )
    speech = SpeechPipeline(
        cfg,
        inference_runtime=runtime,
        inference_manager=manager,
        engine=engine,
    )
    bus = EventBus()
    events: list[dict[str, Any]] = []
    bus.subscribe("model.unloaded", lambda ev: events.append(ev.payload))

    lifecycle = ModelLifecycle(
        runtime,
        speech_pipeline=speech,
        config_manager=cfg,
        event_bus=bus,
        idle_seconds=15.0,
        poll_interval_seconds=0.02,
        clock=clock,
    )

    runtime.infer(
        ModelRequest(
            messages=[ModelMessage(role="user", content="Olá")],
            profile=ModelProfile.GENERAL,
        )
    )
    engine.ensure_loaded()
    assert runtime.active_state()[0] == "qwen2.5:3b"
    assert speech.status()["loaded"] is True

    # Still within idle threshold
    now[0] = 10.0
    assert lifecycle.check_idle_once() == {"llm_unloaded": False, "whisper_unloaded": False}

    # Past idle threshold -> both unloaded cleanly
    now[0] = 20.0
    res = lifecycle.check_idle_once()
    assert res == {"llm_unloaded": True, "whisper_unloaded": True}
    assert runtime.active_state() == (None, None)
    assert speech.status()["loaded"] is False
    assert provider.unloaded == ["qwen2.5:3b"]
    assert lifecycle.status()["unload_count"] == 2
    assert len(events) == 1
    assert events[0]["llm_unloaded"] is True and events[0]["whisper_unloaded"] is True

    # Background thread starts and stops cleanly
    lifecycle.start()
    assert lifecycle.status()["running"] is True
    lifecycle.stop()
    assert lifecycle.status()["running"] is False
