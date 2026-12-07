"""Tests for F04 streaming LLM providers, hybrid fallback, and VoiceTurnManager."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import httpx
import pytest

from backend.app.bootstrap import create_application
from backend.config.config_manager import ConfigManager
from backend.contracts.events import StandardEventType
from backend.contracts.models import ModelMessage, ModelProfile, ModelRequest
from backend.contracts.voice import AsrEvent, AsrEventType, VoiceProfile
from backend.infrastructure.models import (
    CloudBudgetExceededError,
    LlamaCppModelProvider,
    LocalModelProvider,
    ModelProviderError,
    OpenAIModelProvider,
)
from backend.speech.realtime import (
    VoiceCancellationToken,
    VoiceEventDispatcher,
    VoiceProfileManager,
    VoiceTurnManager,
)


def _ndjson_stream_client(lines: list[dict]) -> httpx.Client:
    body = ("\n".join(json.dumps(item) for item in lines) + "\n").encode("utf-8")

    def _handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, content=body, headers={"Content-Type": "application/x-ndjson"})

    return httpx.Client(base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(_handler))


def _sse_stream_client(events: list[str], *, base_url: str = "http://127.0.0.1:8080") -> httpx.Client:
    body = ("\n\n".join(events) + "\n\n").encode("utf-8")

    def _handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, content=body, headers={"Content-Type": "text/event-stream"})

    return httpx.Client(base_url=base_url, transport=httpx.MockTransport(_handler))


def test_local_and_llamacpp_providers_stream_and_cancel() -> None:
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    req = ModelRequest(messages=[ModelMessage(role="user", content="Olá")], profile=ModelProfile.GENERAL)

    # 1. Local Ollama NDJSON streaming
    ollama_client = _ndjson_stream_client([
        {"model": "qwen2.5:3b", "message": {"role": "assistant", "content": "Olá "}, "done": False},
        {"model": "qwen2.5:3b", "message": {"role": "assistant", "content": "Senhor."}, "done": False},
        {"model": "qwen2.5:3b", "message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop", "prompt_eval_count": 12, "eval_count": 4, "eval_duration": 80_000_000},
    ])
    local_p = LocalModelProvider(cfg, client=ollama_client)
    chunks = list(local_p.stream_infer(req))
    assert [c.delta for c in chunks if c.delta] == ["Olá ", "Senhor."]
    assert chunks[-1].done is True
    assert chunks[-1].accumulated_text == "Olá Senhor."
    assert chunks[-1].ttft_ms is not None and chunks[-1].ttft_ms >= 0.0

    # 2. llama.cpp SSE streaming + mid-stream cancellation
    llama_client = _sse_stream_client([
        'data: {"model":"qwen3:4b-instruct","choices":[{"delta":{"content":"Primeiro "}}]}',
        'data: {"model":"qwen3:4b-instruct","choices":[{"delta":{"content":"segundo"}}]}',
        'data: {"model":"qwen3:4b-instruct","choices":[{"delta":{},"finish_reason":"stop"}],"usage":{"prompt_tokens":10,"completion_tokens":2}}',
        "data: [DONE]",
    ])
    llama_p = LlamaCppModelProvider(cfg, client=llama_client)
    cancel_ev = threading.Event()
    got = []
    for ch in llama_p.stream_infer(req, cancel_event=cancel_ev):
        got.append(ch)
        cancel_ev.set()
    assert len(got) == 1
    assert got[0].delta == "Primeiro "


def test_openai_stream_budget_and_secret_safety() -> None:
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    req = ModelRequest(
        messages=[ModelMessage(role="user", content="Diagnóstico")],
        model_name="gpt-4o-mini",
        max_tokens=128,
    )

    sse_client = _sse_stream_client(
        [
            'data: {"type":"response.output_text.delta","delta":"Tudo "}',
            'data: {"type":"response.output_text.delta","delta":"operacional."}',
            'data: {"type":"response.completed","response":{"model":"gpt-4o-mini","usage":{"input_tokens":15,"output_tokens":3,"estimated_cost_usd":0.0001}}}',
        ],
        base_url="https://api.openai.com",
    )
    oai = OpenAIModelProvider(cfg, client=sse_client)
    chunks = list(oai.stream_infer(req))
    assert chunks[-1].done is True
    assert chunks[-1].accumulated_text == "Tudo operacional."
    assert oai.budget_status().requests_recorded == 1

    # Budget exhaustion blocks subsequent stream
    oai.record_cost(10.0)
    with pytest.raises(CloudBudgetExceededError):
        list(oai.stream_infer(req))

    # Error sanitization: secret in header must never appear in raised error text
    secret = "sk-test-never-leak-this-secret-9999"

    def _fail_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"failed with header {secret}", request=request)

    err_client = httpx.Client(
        base_url="https://api.openai.com",
        headers={"Authorization": f"Bearer {secret}"},
        transport=httpx.MockTransport(_fail_handler),
    )
    oai_err = OpenAIModelProvider(cfg, client=err_client)
    with pytest.raises(ModelProviderError) as exc_info:
        list(oai_err.stream_infer(req))
    assert secret not in str(exc_info.value)


def test_hybrid_stream_bypasses_local_gpu_lease_and_falls_back_preserving_context(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-dummy-env-only-for-test")
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
        recover_on_start=False,
    )
    try:
        cfg = app.context.config_manager
        cfg.update({"voice": {"profile": "hybrid", "llm": {"provider": "api", "fallback": "local"}}})

        # Track whether InferenceManager GPU lease is acquired during remote OpenAI streaming
        lease_acquired_during_openai: list[bool] = []
        oai_sse = _sse_stream_client(
            [
                'data: {"type":"response.output_text.delta","delta":"Resposta "}',
                'data: {"type":"response.output_text.delta","delta":"remota."}',
                'data: {"type":"response.completed","response":{"model":"gpt-4o-mini","usage":{"input_tokens":10,"output_tokens":2}}}',
            ],
            base_url="https://api.openai.com",
        )
        oai_provider = OpenAIModelProvider(cfg, client=oai_sse)

        # Wrap stream_infer to observe holds_lease() during remote stream
        orig_oai_stream = oai_provider.stream_infer

        def _spied_oai_stream(request, *, cancel_event=None):
            lease_acquired_during_openai.append(app.inference_runtime.inference_manager.holds_lease())
            return orig_oai_stream(request, cancel_event=cancel_event)

        oai_provider.stream_infer = _spied_oai_stream  # type: ignore[method-assign]
        app.inference_runtime.providers["openai"] = oai_provider

        local_ndjson = _ndjson_stream_client([
            {"model": "qwen2.5:3b", "message": {"role": "assistant", "content": "Fallback "}, "done": False},
            {"model": "qwen2.5:3b", "message": {"role": "assistant", "content": "local ativo."}, "done": False},
            {"model": "qwen2.5:3b", "message": {"role": "assistant", "content": ""}, "done": True, "prompt_eval_count": 20, "eval_count": 4},
        ])
        local_provider = LocalModelProvider(cfg, client=local_ndjson)
        app.inference_runtime.provider = local_provider
        app.inference_runtime.providers["local"] = local_provider

        dispatcher = VoiceEventDispatcher(app.context.event_bus)
        pm = VoiceProfileManager(cfg, dispatcher=dispatcher, has_api_client=True)
        pm.validate_startup(session_id="vs_hyb")
        turns = VoiceTurnManager(app.conversational_runtime, app.inference_runtime, pm, dispatcher=dispatcher)

        # 1. Partial ASR event prepares context WITHOUT calling LLM
        prep = turns.handle_asr_event(
            AsrEvent(event_type=AsrEventType.PARTIAL, turn_id=1, session_id="vs_hyb", text="Qual o", is_final=False)
        )
        assert prep is not None
        assert turns.has_responded_for_turn("vs_hyb", 1) is False

        # 2. Final ASR event streams via remote OpenAI WITHOUT holding local GPU lease
        chunks1 = list(
            turns.stream_turn_response(
                AsrEvent(event_type=AsrEventType.FINAL, turn_id=1, session_id="vs_hyb", text="Qual o status?", is_final=True)
            )
        )
        assert chunks1[-1].accumulated_text == "Resposta remota."
        assert lease_acquired_during_openai == [False]

        # 3. Remote connection fails on turn 2 -> explicit fallback to local preserving turn 1 context!
        def _broken_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectTimeout("timeout", request=request)

        app.inference_runtime.providers["openai"] = OpenAIModelProvider(
            cfg,
            client=httpx.Client(base_url="https://api.openai.com", transport=httpx.MockTransport(_broken_handler)),
        )
        seen_requests: list[ModelRequest] = []
        orig_local_stream = local_provider.stream_infer

        def _capture_local_stream(request, *, cancel_event=None):
            seen_requests.append(request)
            return orig_local_stream(request, cancel_event=cancel_event)

        local_provider.stream_infer = _capture_local_stream  # type: ignore[method-assign]

        chunks2 = list(
            turns.stream_turn_response(
                AsrEvent(event_type=AsrEventType.FINAL, turn_id=2, session_id="vs_hyb", text="Continue por favor.", is_final=True)
            )
        )
        assert chunks2[-1].fallback_used is True
        assert chunks2[-1].accumulated_text == "Fallback local ativo."
        assert pm.status().active_profile == VoiceProfile.LOCAL
        assert pm.status().fallback_active is True
        assert any(
            ev.event_type == StandardEventType.VOICE_PROVIDER_FALLBACK.value
            for ev in app.context.event_bus.replay(event_type=StandardEventType.VOICE_PROVIDER_FALLBACK.value)
        )
        # Verify turn 1 user+assistant messages were preserved in turn 2 request history
        hist_contents = [m.content for m in seen_requests[0].messages]
        assert "Qual o status?" in hist_contents
        assert "Resposta remota." in hist_contents
        assert "Continue por favor." in hist_contents

        # 4. Mid-stream cancellation preserves context cleanly
        cancel_tok = VoiceCancellationToken(turn_id=3, generation_id=3)
        cancel_tok.cancel("barge_in")
        assert (
            list(
                turns.stream_turn_response(
                    AsrEvent(event_type=AsrEventType.FINAL, turn_id=3, session_id="vs_hyb", text="Interrompido", is_final=True),
                    cancel_token=cancel_tok,
                )
            )
            == []
        )
    finally:
        app.stop()
