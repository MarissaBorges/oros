"""Spector task configuration over the shared Core inference runtime."""

from __future__ import annotations

from backend.config.config_manager import ConfigManager
from backend.contracts.models import ModelMessage, ModelRequest, ModelResponse, RoutingDecision
from backend.infrastructure.models.inference_runtime import InferenceRuntime
from backend.infrastructure.models.provider import ModelProviderError
from backend.intelligence.providers.catalog import (
    FREE_CLOUD_MODELS,
    canonical_model_name,
    is_free_cloud_model,
)

_FREE_CLOUD_PROVIDERS = frozenset({"groq", "gemini", "openrouter"})


class SpectorInference:
    def __init__(self, config: ConfigManager, runtime: InferenceRuntime) -> None:
        self._config = config
        self._runtime = runtime

    @staticmethod
    def _parse_chain_entry(raw: str) -> tuple[str, str] | None:
        if ":" not in raw:
            return None
        provider_id, model_name = raw.split(":", 1)
        pid = provider_id.strip().lower()
        model = model_name.strip()
        if pid not in _FREE_CLOUD_PROVIDERS or not model:
            return None
        return pid, model

    def _free_cloud_candidates(
        self,
        *,
        primary_provider: str,
        primary_model: str | None,
        free_models_only: bool,
        fallback_chain: list[str],
    ) -> list[tuple[str, str]]:
        resolved_model = primary_model or FREE_CLOUD_MODELS[primary_provider][0].model_name
        resolved_model = canonical_model_name(primary_provider, resolved_model)
        if free_models_only and not is_free_cloud_model(primary_provider, resolved_model):
            raise ModelProviderError(
                f"Modelo não gratuito bloqueado no Spector (free_models_only=True): {primary_provider}/{resolved_model}"
            )
        candidates: list[tuple[str, str]] = [(primary_provider, resolved_model)]
        seen: set[tuple[str, str]] = {(primary_provider, resolved_model)}
        for item in fallback_chain:
            parsed = self._parse_chain_entry(item)
            if parsed is None:
                continue
            cand_p, cand_m = parsed
            cand_m = canonical_model_name(cand_p, cand_m)
            if free_models_only and not is_free_cloud_model(cand_p, cand_m):
                continue
            if (cand_p, cand_m) not in seen:
                seen.add((cand_p, cand_m))
                candidates.append((cand_p, cand_m))
        return candidates

    def run(
        self,
        task_kind: str,
        messages: list[ModelMessage],
        *,
        response_schema: dict | None = None,
        tools: list[dict] | None = None,
        attribution: dict[str, str] | None = None,
    ) -> tuple[ModelResponse, RoutingDecision]:
        cfg = self._config.get().spector
        if not cfg.enabled:
            raise RuntimeError("Spector is disabled")
        provider = cfg.task_providers.get(task_kind, cfg.default_provider)
        model = cfg.task_models.get(task_kind)
        base_metadata: dict[str, object] = {"task_kind": task_kind, "module": "spector"}
        if attribution:
            base_metadata.update(
                {
                    key: value
                    for key, value in attribution.items()
                    if key in {"task_id", "campaign_id", "agent_id"}
                }
            )

        if provider in _FREE_CLOUD_PROVIDERS:
            candidates = self._free_cloud_candidates(
                primary_provider=provider,
                primary_model=model,
                free_models_only=cfg.free_models_only,
                fallback_chain=list(cfg.free_fallback_chain),
            )
            last_error: ModelProviderError | None = None
            for cand_provider, cand_model in candidates:
                metadata = {
                    **base_metadata,
                    "preferred_runtime": "openai",
                    "api_provider": cand_provider,
                }
                request = ModelRequest(
                    messages=messages,
                    model_name=cand_model,
                    response_schema=response_schema,
                    tools=tools or [],
                    max_tokens=cfg.max_output_tokens,
                    metadata=metadata,
                )
                try:
                    return self._runtime.infer(request)
                except ModelProviderError as exc:
                    last_error = exc
                    continue
            raise last_error or ModelProviderError("Nenhum provedor gratuito disponível no Spector")

        if provider == "openai" and model is None:
            model = cfg.openai_model
        metadata = {**base_metadata, "preferred_runtime": provider}
        if provider != "openai":
            metadata.update({"available_runtimes": [provider], "strict_capabilities": True})
        request = ModelRequest(
            messages=messages,
            model_name=model,
            response_schema=response_schema,
            tools=tools or [],
            max_tokens=cfg.max_output_tokens,
            metadata=metadata,
        )
        return self._runtime.infer(request)
