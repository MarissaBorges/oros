"""Provider-independent entry point for routed inference."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

from backend.contracts.models import ModelRequest, ModelResponse, ProviderHealth, RoutingDecision
from backend.core.model_router import ModelRouter
from .consumption import ConsumptionManager
from .provider import ModelProvider, ModelProviderError
from .inference_manager import InferenceManager


@dataclass
class InferenceRuntime:
    provider: ModelProvider
    router: ModelRouter
    providers: dict[str, ModelProvider] = field(default_factory=dict)
    inference_manager: InferenceManager = field(default_factory=InferenceManager)
    consumption_manager: ConsumptionManager | None = None
    metrics_collector: Any | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _active_model: str | None = field(default=None, init=False, repr=False)
    _active_provider_name: str | None = field(default=None, init=False, repr=False)

    def _select_provider(self, decision: RoutingDecision) -> ModelProvider:
        if decision.runtime_name:
            if decision.runtime_name in self.providers:
                return self.providers[decision.runtime_name]
            if decision.runtime_name == "openai":
                raise ModelProviderError("OpenAI provider is unavailable")
        return self.provider

    def _prepare_and_route(
        self, request: ModelRequest
    ) -> tuple[ModelRequest, RoutingDecision, ModelProvider, str | None, ModelProvider | None]:
        with self._lock:
            active_model = self._active_model
            active_provider_name = self._active_provider_name

        enriched = request
        if active_model and "active_model" not in request.metadata:
            meta = dict(request.metadata)
            meta["active_model"] = active_model
            enriched = request.model_copy(deep=True, update={"metadata": meta})

        decision = self.router.route(enriched)
        target_provider = self._select_provider(decision)
        prev_provider = (
            self.providers.get(active_provider_name, self.provider)
            if active_provider_name
            else self.provider
        )
        routed = enriched.model_copy(
            deep=True,
            update={
                "profile": decision.selected_profile,
                "model_name": decision.model_name,
            },
        )
        return routed, decision, target_provider, active_model, prev_provider

    def _execute(
        self,
        request: ModelRequest,
        call: Any,
    ) -> tuple[ModelResponse, RoutingDecision]:
        kind = str(request.metadata.get("task_kind") or "conversation")
        with self.inference_manager.lease(kind):
            return self._execute_under_lease(request, call)

    def _execute_under_lease(
        self, request: ModelRequest, call: Any
    ) -> tuple[ModelResponse, RoutingDecision]:
        routed, decision, target_provider, prev_model, prev_provider = self._prepare_and_route(
            request
        )
        if decision.runtime_name == "openai" and self.consumption_manager is None:
            raise ModelProviderError("Cloud budget manager is required")
        if self.consumption_manager is not None:
            self.consumption_manager.reserve(routed, decision.runtime_name or decision.provider_name, decision.model_name)
        manage_lifecycle = bool(self.providers) or bool(decision.preserve_vram_for)
        if manage_lifecycle and decision.unload_before_load and prev_model and prev_provider is not None:
            prev_provider.unload(prev_model)
            with self._lock:
                if self._active_model == prev_model:
                    self._active_model = None
                    self._active_provider_name = None

        started = time.perf_counter()
        try:
            try:
                response = call(target_provider, routed)
            except ModelProviderError as initial_error:
                if decision.runtime_name == "openai" or request.model_name or not request.metadata.get("strict_capabilities"):
                    if self.metrics_collector is not None and hasattr(self.metrics_collector, "record_inference"):
                        self.metrics_collector.record_inference(
                            (time.perf_counter() - started) * 1000.0,
                            model_name=decision.model_name,
                            task_kind=str(request.metadata.get("task_kind") or "conversation"),
                            success=False,
                        )
                    raise
                retry_metadata = dict(request.metadata)
                retry_metadata["exclude_models"] = [decision.model_name]
                retry = request.model_copy(deep=True, update={"metadata": retry_metadata})
                try:
                    retry_routed, retry_decision, retry_provider, _, _ = self._prepare_and_route(retry)
                except ValueError:
                    if self.metrics_collector is not None and hasattr(self.metrics_collector, "record_inference"):
                        self.metrics_collector.record_inference(
                            (time.perf_counter() - started) * 1000.0,
                            model_name=decision.model_name,
                            task_kind=str(request.metadata.get("task_kind") or "conversation"),
                            success=False,
                        )
                    raise initial_error
                if retry_decision.model_name == decision.model_name:
                    if self.metrics_collector is not None and hasattr(self.metrics_collector, "record_inference"):
                        self.metrics_collector.record_inference(
                            (time.perf_counter() - started) * 1000.0,
                            model_name=decision.model_name,
                            task_kind=str(request.metadata.get("task_kind") or "conversation"),
                            success=False,
                        )
                    raise
                response = call(retry_provider, retry_routed)
                target_provider = retry_provider
                decision = retry_decision.model_copy(update={"fallback_used": True, "reason": "local provider failure fallback"})
            if self.consumption_manager is not None:
                costs = self.consumption_manager.settle(response)
                if costs is not None:
                    response = response.model_copy(update={"usage": response.usage.model_copy(update={
                        "estimated_cost_usd": costs[0], "actual_cost_usd": costs[1],
                    })})
            if self.metrics_collector is not None and hasattr(self.metrics_collector, "record_inference"):
                self.metrics_collector.record_inference(
                    response.usage.latency_ms or ((time.perf_counter() - started) * 1000.0),
                    ttft_ms=response.usage.ttft_ms,
                    tokens_per_second=response.usage.tokens_per_second,
                    load_ms=response.usage.load_ms,
                    model_name=response.model_name,
                    task_kind=str(request.metadata.get("task_kind") or "conversation"),
                    success=True,
                )
        finally:
            if manage_lifecycle and decision.unload_after_use:
                target_provider.unload(decision.model_name)
                with self._lock:
                    self._active_model = None
                    self._active_provider_name = None
            else:
                with self._lock:
                    self._active_model = decision.model_name
                    self._active_provider_name = decision.runtime_name or decision.provider_name
        return response, decision

    def infer(self, request: ModelRequest) -> tuple[ModelResponse, RoutingDecision]:
        return self._execute(request, lambda p, r: p.infer(r))

    def generate_structured(
        self, request: ModelRequest, schema: dict[str, Any]
    ) -> tuple[ModelResponse, RoutingDecision]:
        return self._execute(request, lambda p, r: p.generate_structured(r, schema))

    def generate_with_tools(
        self, request: ModelRequest, tools: list[dict[str, Any]]
    ) -> tuple[ModelResponse, RoutingDecision]:
        return self._execute(request, lambda p, r: p.generate_with_tools(r, tools))

    def health_check(self) -> ProviderHealth:
        return self.provider.health_check()

    def active_state(self) -> tuple[str | None, str | None]:
        """Return currently resident ``(model_name, provider_name)`` if tracked."""
        with self._lock:
            return self._active_model, self._active_provider_name

    def unload_active(self) -> bool:
        """Explicitly unload the currently resident model to free VRAM."""
        with self.inference_manager.lease("whisper"):
            return self._unload_active_under_lease()

    def _unload_active_under_lease(self) -> bool:
        with self._lock:
            model_name = self._active_model
            provider_name = self._active_provider_name
        if not model_name:
            return False
        target = self.providers.get(provider_name, self.provider) if provider_name else self.provider
        unloaded = bool(target.unload(model_name))
        if unloaded:
            with self._lock:
                if self._active_model == model_name:
                    self._active_model = None
                    self._active_provider_name = None
        return unloaded

    def unload_if_idle(self) -> bool:
        return self.inference_manager.unload_if_idle(self._unload_active_under_lease)
