"""Provider-independent entry point for routed inference."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from dataclasses import dataclass, field
from typing import Any

from backend.contracts.models import (
    ModelRequest,
    ModelResponse,
    ModelUsage,
    ProviderHealth,
    RoutingDecision,
)
from backend.contracts.voice import LlmStreamChunk
from backend.core.model_router import ModelRouter
from backend.observability.tracing import get_active_tracer
from .consumption import ConsumptionManager
from .provider import CloudBudgetExceededError, ModelProvider, ModelProviderError, stream_from_provider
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

    def _record_provider_outcome(
        self,
        provider_id: str,
        *,
        ok: bool,
        error: str = "",
        latency_ms: float = 0.0,
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> None:
        hm = getattr(self.router, "_health_monitor", None)
        cb = getattr(self.router, "_circuit_breaker", None)
        qm = getattr(self.router, "_quota_manager", None)
        is_rl = ("429" in error) or ("rate limit" in error.lower())
        if ok:
            if hm is not None:
                hm.record_success(provider_id, latency_ms=latency_ms)
            if cb is not None:
                cb.record_success(provider_id)
            if qm is not None:
                qm.record_usage(provider_id, input_tokens=input_tokens, output_tokens=output_tokens, requests=1)
        else:
            if hm is not None:
                hm.record_failure(provider_id, error, latency_ms=latency_ms)
            if cb is not None:
                if is_rl:
                    from backend.intelligence.orchestrator.health import ProviderState

                    cb.record_failure(provider_id, state=ProviderState.RATE_LIMITED, cooldown_seconds=30.0)
                else:
                    cb.record_failure(provider_id)
            if qm is not None:
                qm.record_usage(provider_id, requests=1, rate_limited=is_rl, cooldown_seconds=30.0 if is_rl else None)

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
            self.consumption_manager.reserve(routed, decision.provider_name, decision.model_name)
        manage_lifecycle = bool(self.providers) or bool(decision.preserve_vram_for)
        if manage_lifecycle and decision.unload_before_load and prev_model and prev_provider is not None:
            prev_provider.unload(prev_model)
            with self._lock:
                if self._active_model == prev_model:
                    self._active_model = None
                    self._active_provider_name = None

        started = time.perf_counter()
        tracer = get_active_tracer()
        req_payload = {
            "model_name": routed.model_name,
            "messages": [m.model_dump(exclude_none=True) for m in routed.messages],
            "tools": [
                (t.get("function") or {}).get("name") if isinstance(t, dict) else str(t)
                for t in (routed.tools or [])
            ],
            "temperature": routed.temperature,
            "max_tokens": routed.max_tokens,
        }
        span_cm = (
            tracer.span(
                "model.infer",
                component="infrastructure.inference_runtime",
                model_request_id=routed.request_id,
                attributes={
                    "routing_decision": decision.model_dump(mode="json"),
                    "request_payload": req_payload,
                },
            )
            if tracer is not None
            else nullcontext(None)
        )
        with span_cm as span_ctx:
            try:
                try:
                    response = call(target_provider, routed)
                except ModelProviderError as initial_error:
                    err_str = str(initial_error)
                    self._record_provider_outcome(decision.provider_name, ok=False, error=err_str, latency_ms=(time.perf_counter() - started) * 1000.0)
                    if decision.runtime_name == "openai" or request.model_name or not request.metadata.get("strict_capabilities"):
                        if self.consumption_manager is not None:
                            if "timeout" in err_str.lower() or "timed out" in err_str.lower():
                                self.consumption_manager.mark_uncertain(routed.request_id)
                            else:
                                self.consumption_manager.release(routed.request_id)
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
                        if self.consumption_manager is not None:
                            self.consumption_manager.release(routed.request_id)
                        if self.metrics_collector is not None and hasattr(self.metrics_collector, "record_inference"):
                            self.metrics_collector.record_inference(
                                (time.perf_counter() - started) * 1000.0,
                                model_name=decision.model_name,
                                task_kind=str(request.metadata.get("task_kind") or "conversation"),
                                success=False,
                            )
                        raise initial_error
                    if retry_decision.model_name == decision.model_name:
                        if self.consumption_manager is not None:
                            self.consumption_manager.release(routed.request_id)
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
                    if isinstance(span_ctx, dict):
                        span_ctx["attributes"]["fallback_decision"] = decision.model_dump(mode="json")
                self._record_provider_outcome(
                    decision.provider_name,
                    ok=True,
                    latency_ms=response.usage.latency_ms or ((time.perf_counter() - started) * 1000.0),
                    input_tokens=response.usage.prompt_tokens,
                    output_tokens=response.usage.completion_tokens,
                )
                if self.consumption_manager is not None and decision.runtime_name == "openai":
                    costs = self.consumption_manager.settle(response)
                    if costs is not None:
                        response = response.model_copy(update={"usage": response.usage.model_copy(update={
                            "estimated_cost_usd": costs[0], "actual_cost_usd": costs[1],
                        })})
                if isinstance(span_ctx, dict):
                    span_ctx["attributes"]["routing_decision"] = decision.model_dump(mode="json")
                    span_ctx["attributes"]["response_payload"] = {
                        "provider": response.provider,
                        "model_name": response.model_name,
                        "content": response.content,
                        "tool_calls": response.tool_calls,
                        "usage": response.usage.model_dump(mode="json"),
                    }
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

    def _stream_with_provider(
        self,
        routed: ModelRequest,
        decision: RoutingDecision,
        target_provider: ModelProvider,
        prev_model: str | None,
        prev_provider: ModelProvider | None,
        *,
        cancel_event: threading.Event | None,
        force_fallback_flag: bool = False,
    ) -> Iterator[LlmStreamChunk]:
        is_remote = decision.runtime_name == "openai"
        if is_remote and routed.max_tokens is None:
            routed = routed.model_copy(update={"max_tokens": 512})
        if is_remote and self.consumption_manager is None:
            raise ModelProviderError("Cloud budget manager is required")

        reserved = False
        if self.consumption_manager is not None and is_remote:
            self.consumption_manager.reserve(
                routed, decision.provider_name, decision.model_name
            )
            reserved = True

        manage_lifecycle = (not is_remote) and (bool(self.providers) or bool(decision.preserve_vram_for))
        if manage_lifecycle and decision.unload_before_load and prev_model and prev_provider is not None:
            prev_provider.unload(prev_model)
            with self._lock:
                if self._active_model == prev_model:
                    self._active_model = None
                    self._active_provider_name = None

        started = time.perf_counter()
        last_chunk: LlmStreamChunk | None = None
        acc_text: list[str] = []
        succeeded = False
        tracer = get_active_tracer()
        req_payload = {
            "model_name": routed.model_name,
            "messages": [m.model_dump(exclude_none=True) for m in routed.messages],
            "temperature": routed.temperature,
            "max_tokens": routed.max_tokens,
        }
        span_cm = (
            tracer.span(
                "model.stream_infer",
                component="infrastructure.inference_runtime",
                model_request_id=routed.request_id,
                attributes={
                    "routing_decision": decision.model_dump(mode="json"),
                    "request_payload": req_payload,
                },
            )
            if tracer is not None
            else nullcontext(None)
        )
        with span_cm as span_ctx:
            try:
                for chunk in stream_from_provider(target_provider, routed, cancel_event=cancel_event):
                    if chunk.delta:
                        acc_text.append(chunk.delta)
                    if force_fallback_flag and not chunk.fallback_used:
                        chunk = chunk.model_copy(update={"fallback_used": True})
                    last_chunk = chunk
                    yield chunk
                succeeded = True
                if isinstance(span_ctx, dict):
                    span_ctx["attributes"]["response_payload"] = {
                        "provider": decision.provider_name,
                        "model_name": (last_chunk.model_name if last_chunk and last_chunk.model_name else decision.model_name),
                        "content": "".join(acc_text),
                        "usage": {
                            "prompt_tokens": last_chunk.prompt_tokens if last_chunk else 0,
                            "completion_tokens": last_chunk.completion_tokens if last_chunk else 0,
                            "cached_input_tokens": last_chunk.cached_input_tokens if last_chunk else 0,
                            "latency_ms": last_chunk.latency_ms if last_chunk else None,
                            "ttft_ms": last_chunk.ttft_ms if last_chunk else None,
                        },
                    }
                if self.metrics_collector is not None and hasattr(self.metrics_collector, "record_inference"):
                    total_ms = (
                        last_chunk.latency_ms
                        if last_chunk is not None and last_chunk.latency_ms is not None
                        else (time.perf_counter() - started) * 1000.0
                    )
                    self.metrics_collector.record_inference(
                        total_ms,
                        ttft_ms=last_chunk.ttft_ms if last_chunk is not None else None,
                        tokens_per_second=last_chunk.tokens_per_second if last_chunk is not None else None,
                        model_name=last_chunk.model_name if last_chunk is not None else decision.model_name,
                        task_kind=str(routed.metadata.get("task_kind") or "conversation"),
                        success=True,
                    )
            except Exception:
                if self.metrics_collector is not None and hasattr(self.metrics_collector, "record_inference"):
                    self.metrics_collector.record_inference(
                        (time.perf_counter() - started) * 1000.0,
                        model_name=decision.model_name,
                        task_kind=str(routed.metadata.get("task_kind") or "conversation"),
                        success=False,
                    )
                raise
            finally:
                if reserved and self.consumption_manager is not None:
                    model_used = decision.model_name
                    if last_chunk is not None and last_chunk.model_name:
                        model_used = last_chunk.model_name
                    usage = ModelUsage(
                        prompt_tokens=last_chunk.prompt_tokens if last_chunk else 0,
                        completion_tokens=last_chunk.completion_tokens if last_chunk else 0,
                        cached_input_tokens=last_chunk.cached_input_tokens if last_chunk else 0,
                        total_tokens=(
                            (last_chunk.prompt_tokens + last_chunk.completion_tokens) if last_chunk else 0
                        ),
                        latency_ms=(
                            last_chunk.latency_ms
                            if last_chunk and last_chunk.latency_ms is not None
                            else (time.perf_counter() - started) * 1000.0
                        ),
                        ttft_ms=last_chunk.ttft_ms if last_chunk else None,
                        estimated_cost_usd=last_chunk.estimated_cost_usd if last_chunk else 0.0,
                        actual_cost_usd=last_chunk.actual_cost_usd if last_chunk else None,
                    )
                    try:
                        self.consumption_manager.settle(
                            ModelResponse(
                                request_id=routed.request_id,
                                provider=decision.provider_name,
                                model_name=decision.model_name,
                                profile=decision.selected_profile,
                                content="".join(acc_text),
                                usage=usage,
                            )
                        )
                    except Exception:
                        pass

                if not is_remote and succeeded:
                    if manage_lifecycle and decision.unload_after_use:
                        target_provider.unload(decision.model_name)
                        with self._lock:
                            self._active_model = None
                            self._active_provider_name = None
                    else:
                        with self._lock:
                            self._active_model = decision.model_name
                            self._active_provider_name = decision.runtime_name or decision.provider_name

    def stream_infer(
        self,
        request: ModelRequest,
        *,
        cancel_event: threading.Event | None = None,
        allow_local_fallback: bool = False,
        on_fallback: Callable[[str], None] | None = None,
    ) -> Iterator[LlmStreamChunk]:
        """Stream LLM tokens; remote API calls bypass local GPU InferenceManager leases."""
        routed, decision, target_provider, prev_model, prev_provider = self._prepare_and_route(request)
        kind = str(request.metadata.get("task_kind") or "conversation")

        if decision.runtime_name == "openai":
            emitted_any = False
            try:
                for chunk in self._stream_with_provider(
                    routed,
                    decision,
                    target_provider,
                    prev_model,
                    prev_provider,
                    cancel_event=cancel_event,
                ):
                    emitted_any = True
                    yield chunk
                return
            except (ModelProviderError, CloudBudgetExceededError) as exc:
                if not allow_local_fallback or emitted_any or (cancel_event is not None and cancel_event.is_set()):
                    raise
                if on_fallback is not None:
                    on_fallback(str(exc))
                local_meta = dict(request.metadata)
                local_meta["preferred_runtime"] = str(request.metadata.get("fallback_runtime") or "local")
                local_req = request.model_copy(deep=True, update={"model_name": None, "metadata": local_meta})
                l_routed, l_decision, l_provider, l_prev_model, l_prev_provider = self._prepare_and_route(local_req)
                with self.inference_manager.lease(kind, cancel_event=cancel_event):
                    yield from self._stream_with_provider(
                        l_routed,
                        l_decision,
                        l_provider,
                        l_prev_model,
                        l_prev_provider,
                        cancel_event=cancel_event,
                        force_fallback_flag=True,
                    )
                return

        with self.inference_manager.lease(kind, cancel_event=cancel_event):
            yield from self._stream_with_provider(
                routed,
                decision,
                target_provider,
                prev_model,
                prev_provider,
                cancel_event=cancel_event,
            )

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
