"""Cloud-ready OpenAI stub and monthly budget tracker for Etapa 2."""

from __future__ import annotations

import threading
import time
from typing import Any

import httpx

from backend.config.config_manager import ConfigManager
from backend.contracts.models import (
    CloudBudgetStatus,
    ModelCapabilities,
    ModelRequest,
    ModelResponse,
    ModelUsage,
    ProviderHealth,
    ProviderMetrics,
)
from .provider import (
    CloudBudgetExceededError,
    ModelProviderError,
    compute_tokens_per_second,
    normalize_openai_tool_calls,
    parse_structured_content,
)


class OpenAIModelProvider:
    """Placeholder OpenAI provider disabled by default until Etapa 10 cloud integration."""

    def __init__(
        self,
        config_manager: ConfigManager,
        *,
        client: httpx.Client | None = None,
        endpoint: str = "https://api.openai.com",
    ) -> None:
        self._config = config_manager
        self._endpoint = endpoint.rstrip("/")
        self._client = client
        self._lock = threading.Lock()
        self._requests = self._successes = self._failures = 0
        self._prompt_tokens = self._completion_tokens = 0
        self._latency_ms = 0.0
        self._spent_usd = 0.0
        self._budget_requests = 0
        self._last_error: str | None = None

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

    def budget_status(self) -> CloudBudgetStatus:
        limit = self._config.get().models.cloud_monthly_budget_usd
        with self._lock:
            return CloudBudgetStatus(
                monthly_limit_usd=limit,
                spent_usd=round(self._spent_usd, 6),
                blocked=self._spent_usd >= limit,
                requests_recorded=self._budget_requests,
            )

    def record_cost(
        self, estimated_cost_usd: float, actual_cost_usd: float | None = None
    ) -> CloudBudgetStatus:
        charge = actual_cost_usd if actual_cost_usd is not None else estimated_cost_usd
        limit = self._config.get().models.cloud_monthly_budget_usd
        with self._lock:
            self._spent_usd += max(0.0, float(charge))
            self._budget_requests += 1
            return CloudBudgetStatus(
                monthly_limit_usd=limit,
                spent_usd=round(self._spent_usd, 6),
                blocked=self._spent_usd >= limit,
                requests_recorded=self._budget_requests,
            )

    def capabilities(self, model_name: str) -> ModelCapabilities:
        return ModelCapabilities(
            provider="openai",
            model_name=model_name,
            is_local=False,
            supports_tools=True,
            supports_structured_output=True,
            max_context_tokens=self._config.get().models.num_ctx,
        )

    def infer(self, request: ModelRequest) -> ModelResponse:
        status = self.budget_status()
        if status.blocked:
            with self._lock:
                self._requests += 1
                self._failures += 1
                self._last_error = "CloudBudgetExceededError"
            raise CloudBudgetExceededError(
                f"Monthly cloud budget reached ({status.spent_usd:.4f} >= {status.monthly_limit_usd:.2f} USD)"
            )
        if self._client is None:
            with self._lock:
                self._requests += 1
                self._failures += 1
                self._last_error = "DisabledInEtapa2"
            raise ModelProviderError(
                "OpenAI cloud provider is disabled in Etapa 2 (local-first mode)"
            )

        cfg = self._config.get()
        model_name = request.model_name or cfg.models.default_model
        payload: dict[str, Any] = {
            "model": model_name,
            "messages": [msg.model_dump(exclude_none=True) for msg in request.messages],
            "temperature": request.temperature,
        }
        if request.max_tokens is not None:
            payload["max_tokens"] = request.max_tokens
        if request.tools:
            payload["tools"] = request.tools
        if request.response_schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "oros_structured",
                    "strict": True,
                    "schema": request.response_schema,
                },
            }

        started = time.perf_counter()
        try:
            response = self._client.post("/v1/chat/completions", json=payload)
            response.raise_for_status()
            data = response.json()
            choices = data.get("choices")
            if not isinstance(choices, list) or not choices:
                raise ValueError("missing choices")
            first = choices[0]
            message = first["message"]
            raw_content = message.get("content")
            content = "" if raw_content is None else raw_content
            if not isinstance(content, str):
                raise ValueError("invalid content")
            structured = (
                parse_structured_content(content, request.response_schema)
                if request.response_schema is not None
                else None
            )
            tool_calls = normalize_openai_tool_calls(message.get("tool_calls"))
            usage = data.get("usage") or {}
            prompt_tokens = int(usage.get("prompt_tokens") or 0)
            completion_tokens = int(usage.get("completion_tokens") or 0)
            est_cost = float(usage.get("estimated_cost_usd") or 0.0)
            act_cost = (
                float(usage["actual_cost_usd"])
                if usage.get("actual_cost_usd") is not None
                else None
            )
            latency_ms = (time.perf_counter() - started) * 1000
            tps = compute_tokens_per_second(completion_tokens, latency_ms)
            result = ModelResponse(
                request_id=request.request_id,
                provider="openai",
                model_name=str(data.get("model") or model_name),
                profile=request.profile,
                content=content,
                structured_output=structured,
                tool_calls=tool_calls,
                finish_reason=str(first.get("finish_reason") or "stop"),
                usage=ModelUsage(
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=prompt_tokens + completion_tokens,
                    latency_ms=latency_ms,
                    estimated_cost_usd=est_cost,
                    actual_cost_usd=act_cost,
                    tokens_per_second=tps,
                ),
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            with self._lock:
                self._requests += 1
                self._failures += 1
                self._last_error = type(exc).__name__
            raise ModelProviderError(f"OpenAI inference failed for {model_name}") from exc

        self.record_cost(result.usage.estimated_cost_usd, result.usage.actual_cost_usd)
        with self._lock:
            self._requests += 1
            self._successes += 1
            self._prompt_tokens += result.usage.prompt_tokens
            self._completion_tokens += result.usage.completion_tokens
            self._latency_ms += result.usage.latency_ms
        return result

    def generate_structured(
        self, request: ModelRequest, schema: dict[str, Any]
    ) -> ModelResponse:
        return self.infer(request.model_copy(deep=True, update={"response_schema": schema}))

    def generate_with_tools(
        self, request: ModelRequest, tools: list[dict[str, Any]]
    ) -> ModelResponse:
        return self.infer(request.model_copy(deep=True, update={"tools": tools}))

    def health_check(self) -> ProviderHealth:
        if self._client is None:
            return ProviderHealth(
                provider="openai",
                healthy=False,
                endpoint=self._endpoint,
                loaded_models=[],
                latency_ms=0.0,
                detail="Cloud provider disabled in Etapa 2",
            )
        started = time.perf_counter()
        try:
            response = self._client.get("/v1/models")
            response.raise_for_status()
            return ProviderHealth(
                provider="openai",
                healthy=True,
                endpoint=self._endpoint,
                loaded_models=[],
                latency_ms=(time.perf_counter() - started) * 1000,
                detail="ok",
            )
        except httpx.HTTPError as exc:
            return ProviderHealth(
                provider="openai",
                healthy=False,
                endpoint=self._endpoint,
                loaded_models=[],
                latency_ms=(time.perf_counter() - started) * 1000,
                detail=str(exc),
            )

    def unload(self, model_name: str | None = None) -> bool:
        return True

    def metrics(self) -> ProviderMetrics:
        with self._lock:
            return ProviderMetrics(
                provider="openai",
                total_requests=self._requests,
                successful_requests=self._successes,
                failed_requests=self._failures,
                total_prompt_tokens=self._prompt_tokens,
                total_completion_tokens=self._completion_tokens,
                total_latency_ms=self._latency_ms,
                avg_latency_ms=self._latency_ms / self._successes if self._successes else 0,
                last_error=self._last_error,
            )
