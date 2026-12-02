"""Unit tests for resource-aware ModelRouter and multi-runtime dispatch (OROS-F22)."""

from __future__ import annotations

import json

import httpx

from backend.config.config_manager import ConfigManager
from backend.contracts.models import ModelCatalogEntry, ModelMessage, ModelProfile, ModelRequest
from backend.core.model_router import DefaultModelRouter
from backend.infrastructure.models import InferenceRuntime, LlamaCppModelProvider, LocalModelProvider


def _cfg() -> ConfigManager:
    mgr = ConfigManager(legacy_json_path=None)
    mgr.load()
    return mgr


def _req(prompt: str = "Olá", **kwargs) -> ModelRequest:
    return ModelRequest(
        messages=[ModelMessage(role="user", content=prompt)],
        max_tokens=64,
        temperature=0.0,
        **kwargs,
    )


def test_router_selects_specialist_knowledge_deep_and_fast_by_catalog() -> None:
    cfg = _cfg()
    router = DefaultModelRouter(cfg)

    spec_decision = router.route(_req("Verificar disco", metadata={"task_kind": "terminal"}))
    assert spec_decision.selected_profile == ModelProfile.SPECIALIST
    assert spec_decision.model_name == "qwen3:4b-instruct"
    assert spec_decision.unload_after_use is True

    fast_decision = router.route(
        _req("Oi", metadata={"priority": "high", "latency": "low"})
    )
    assert fast_decision.selected_profile == ModelProfile.GENERAL
    assert fast_decision.model_name == "qwen2.5:3b"
    assert fast_decision.unload_after_use is False

    know_decision = router.route(_req("Buscar notas", metadata={"task_kind": "vault"}))
    assert know_decision.selected_profile == ModelProfile.KNOWLEDGE
    assert know_decision.model_name == "qwen2.5:3b"


def test_router_is_catalog_driven_not_model_name_hardcoded() -> None:
    cfg = _cfg()
    cfg.update(
        {
            "models": {
                "default_provider": "local",
                "catalog": [
                    ModelCatalogEntry(
                        model_name="alpha-fast:2b",
                        runtime="local",
                        profiles=[ModelProfile.GENERAL, ModelProfile.SPECIALIST],
                        estimated_vram_mb=1500,
                        avg_tokens_per_second=80.0,
                        quality_score=0.72,
                        supports_tools=True,
                        supports_structured_output=True,
                        on_demand=False,
                    ).model_dump(),
                    ModelCatalogEntry(
                        model_name="beta-no-tools:4b",
                        runtime="local",
                        profiles=[ModelProfile.SPECIALIST, ModelProfile.DEEP_REASONING],
                        estimated_vram_mb=2400,
                        avg_tokens_per_second=45.0,
                        quality_score=0.98,
                        supports_tools=False,
                        supports_structured_output=True,
                        on_demand=True,
                    ).model_dump(),
                    ModelCatalogEntry(
                        model_name="gamma-tools:4b",
                        runtime="llama_cpp",
                        profiles=[ModelProfile.SPECIALIST, ModelProfile.DEEP_REASONING],
                        estimated_vram_mb=2600,
                        avg_tokens_per_second=40.0,
                        quality_score=0.92,
                        supports_tools=True,
                        supports_structured_output=True,
                        on_demand=True,
                        gpu_layers=30,
                    ).model_dump(),
                ],
            }
        }
    )
    router = DefaultModelRouter(cfg)

    tool_decision = router.route(
        _req(
            "Execute ferramenta",
            tools=[{"type": "function", "function": {"name": "disk", "parameters": {"type": "object"}}}],
            metadata={"task_kind": "terminal", "available_runtimes": ["local", "llama_cpp"]},
        )
    )
    assert tool_decision.model_name == "gamma-tools:4b"
    assert tool_decision.runtime_name == "llama_cpp"
    assert tool_decision.recommended_gpu_layers == 30


def test_router_preserves_vram_for_whisper_and_signals_unload_before_load() -> None:
    cfg = _cfg()
    router = DefaultModelRouter(
        cfg,
        vram_probe=lambda: {
            "active_model": "qwen2.5:3b",
            "available_vram_mb": 3400,
        },
    )

    # Reserving 1400 MiB for Whisper leaves 2000 MiB -> heavy 2666 MiB model triggers fallback to lightest.
    whisper_decision = router.route(
        _req(
            "Planejar tarefa complexa",
            metadata={"complexity": "high", "preserve_vram_for": "whisper", "whisper_uses_gpu": True},
        )
    )
    assert whisper_decision.preserve_vram_for == "whisper"
    assert whisper_decision.fallback_used is True
    assert whisper_decision.model_name == "qwen2.5:3b"
    assert whisper_decision.criteria_evaluated["reserve_vram_mb"] == 1400

    # Switching from active qwen2.5:3b (2200) to qwen3:4b-instruct (2666) > 3400 triggers unload_before_load.
    swap_decision = router.route(
        _req(
            "Analise profunda",
            metadata={"complexity": "high", "available_runtimes": ["local", "llama_cpp"]},
        )
    )
    assert swap_decision.model_name == "qwen3:4b-instruct"
    assert swap_decision.runtime_name == "llama_cpp"
    assert swap_decision.unload_before_load is True
    assert swap_decision.unload_after_use is True


def test_inference_runtime_executes_swap_unload_and_multi_runtime_dispatch() -> None:
    cfg = _cfg()
    events: list[str] = []

    def ollama_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/generate":
            payload = json.loads(req.content)
            events.append(f"ollama_unload:{payload['model']}")
            return httpx.Response(200, json={"done": True})
        payload = json.loads(req.content)
        events.append(f"ollama_infer:{payload['model']}")
        return httpx.Response(
            200,
            json={
                "model": payload["model"],
                "message": {"content": "ok rapido"},
                "prompt_eval_count": 5,
                "eval_count": 2,
            },
        )

    def llama_handler(req: httpx.Request) -> httpx.Response:
        payload = json.loads(req.content)
        events.append(f"llama_infer:{payload['model']}")
        return httpx.Response(
            200,
            json={
                "model": payload["model"],
                "choices": [{"message": {"content": "analise profunda"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 3},
            },
        )

    with (
        httpx.Client(transport=httpx.MockTransport(ollama_handler), base_url="http://localhost") as c_ol,
        httpx.Client(transport=httpx.MockTransport(llama_handler), base_url="http://localhost") as c_ll,
    ):
        local_p = LocalModelProvider(cfg, client=c_ol)
        llama_p = LlamaCppModelProvider(
            cfg,
            client=c_ll,
            on_unload=lambda m: events.append(f"llama_unload:{m}") or True,
        )
        runtime = InferenceRuntime(
            local_p,
            DefaultModelRouter(cfg),
            providers={"local": local_p, "llama_cpp": llama_p},
        )

        # 1. Resident fast main model
        r1, d1 = runtime.infer(_req("Oi", metadata={"latency": "low"}))
        assert r1.provider == "local"
        assert d1.model_name == "qwen2.5:3b"

        # 2. On-demand deep reasoning on llama_cpp -> must unload qwen2.5:3b first, then unload qwen3 after use
        r2, d2 = runtime.infer(
            _req(
                "Resolver problema complexo",
                metadata={"complexity": "high", "available_runtimes": ["local", "llama_cpp"]},
            )
        )
        assert r2.provider == "llama_cpp"
        assert d2.model_name == "qwen3:4b-instruct"
        assert events == [
            "ollama_infer:qwen2.5:3b",
            "ollama_unload:qwen2.5:3b",
            "llama_infer:qwen3:4b-instruct",
            "llama_unload:qwen3:4b-instruct",
        ]


def test_local_provider_forwards_optional_think_flag() -> None:
    seen: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        payload = json.loads(req.content)
        seen.append(payload)
        return httpx.Response(
            200,
            json={"model": payload["model"], "message": {"content": "ok"}},
        )

    cfg = _cfg()
    with httpx.Client(transport=httpx.MockTransport(handler), base_url="http://localhost") as client:
        provider = LocalModelProvider(cfg, client=client)
        provider.infer(_req("Teste", metadata={"think": False}))
        assert seen[0]["think"] is False
