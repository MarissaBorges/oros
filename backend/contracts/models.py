"""Model-agnostic request, response, profile, and usage contracts (Section 3.1 & 4)."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import Field

from .common import BaseContract, make_id, utc_now


class ModelProfile(str, Enum):
    """Inference routing profiles across Etapa 1 and Etapa 2."""

    KNOWLEDGE = "knowledge"
    GENERAL = "general"
    SPECIALIST = "specialist"
    DEEP_REASONING = "deep_reasoning"


class ModelMessage(BaseContract):
    """Single message turn inside a ModelRequest."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str
    name: str | None = None
    tool_call_id: str | None = None


class ModelRequest(BaseContract):
    """Standardized provider-independent model request."""

    request_id: str = Field(default_factory=lambda: make_id("req"), min_length=1)
    messages: list[ModelMessage] = Field(min_length=1)
    profile: ModelProfile = ModelProfile.GENERAL
    model_name: str | None = None
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1)
    tools: list[dict[str, Any]] = Field(default_factory=list)
    response_schema: dict[str, Any] | None = None
    correlation_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ModelUsage(BaseContract):
    """Token, latency, and cost metrics returned by a provider."""

    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    cached_input_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    latency_ms: float = Field(default=0.0, ge=0.0)
    ttft_ms: float | None = Field(default=None, ge=0.0)
    load_ms: float | None = Field(default=None, ge=0.0)
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    actual_cost_usd: float | None = Field(default=None, ge=0.0)
    tokens_per_second: float | None = Field(default=None, ge=0.0)


class ProviderHealth(BaseContract):
    """Health and loaded-model status reported by a ModelProvider."""

    provider: str = Field(min_length=1)
    healthy: bool
    endpoint: str = ""
    loaded_models: list[str] = Field(default_factory=list)
    latency_ms: float = Field(default=0.0, ge=0.0)
    detail: str = ""


class CloudBudgetStatus(BaseContract):
    """Monthly cloud expenditure tracking for budget-capped providers."""

    monthly_limit_usd: float = Field(default=10.0, ge=0.0)
    spent_usd: float = Field(default=0.0, ge=0.0)
    blocked: bool = False
    requests_recorded: int = Field(default=0, ge=0)


class ModelResponse(BaseContract):
    """Standardized provider-independent model response."""

    request_id: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    model_name: str = Field(min_length=1)
    profile: ModelProfile
    content: str
    structured_output: dict[str, Any] | None = None
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    finish_reason: str = "stop"
    usage: ModelUsage = Field(default_factory=ModelUsage)
    created_at: datetime = Field(default_factory=utc_now)


class ModelCapabilities(BaseContract):
    """Capabilities advertised by a provider/model pair (Section 4.2)."""

    provider: str = Field(min_length=1)
    model_name: str = Field(min_length=1)
    is_local: bool = True
    supports_tools: bool = False
    supports_structured_output: bool = False
    max_context_tokens: int = Field(default=4096, ge=256)
    supported_profiles: list[ModelProfile] = Field(
        default_factory=lambda: [ModelProfile.GENERAL]
    )
    estimated_vram_mb: int | None = Field(default=None, ge=0)


class ProviderMetrics(BaseContract):
    """Runtime execution metrics reported by a ModelProvider."""

    provider: str = Field(min_length=1)
    total_requests: int = Field(default=0, ge=0)
    successful_requests: int = Field(default=0, ge=0)
    failed_requests: int = Field(default=0, ge=0)
    total_prompt_tokens: int = Field(default=0, ge=0)
    total_completion_tokens: int = Field(default=0, ge=0)
    total_latency_ms: float = Field(default=0.0, ge=0.0)
    avg_latency_ms: float = Field(default=0.0, ge=0.0)
    last_error: str | None = None


class ModelCatalogEntry(BaseContract):
    """Benchmark-backed model metadata used by resource-aware ModelRouter."""

    model_name: str = Field(min_length=1)
    runtime: Literal["local", "ollama", "llama_cpp", "openai"] = "local"
    profiles: list[ModelProfile] = Field(default_factory=lambda: [ModelProfile.GENERAL])
    estimated_vram_mb: int = Field(default=2200, ge=0)
    avg_tokens_per_second: float = Field(default=30.0, ge=0.0)
    quality_score: float = Field(default=0.75, ge=0.0, le=1.0)
    supports_tools: bool = True
    supports_structured_output: bool = True
    on_demand: bool = False
    gpu_layers: int | None = Field(default=None, ge=0)
    kv_cache_type: str = "f16"
    num_ctx: int = Field(default=4096, ge=256)


class RoutingDecision(BaseContract):
    """Explainable adaptive routing outcome (Section 4.4 & Etapa 2.2)."""

    selected_profile: ModelProfile
    provider_name: str = Field(min_length=1)
    model_name: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    preserved_context: bool = True
    fallback_used: bool = False
    runtime_name: str | None = None
    unload_before_load: bool = False
    unload_after_use: bool = False
    preserve_vram_for: str | None = None
    recommended_gpu_layers: int | None = None
    criteria_evaluated: dict[str, Any] = Field(default_factory=dict)


class BenchmarkCaseResult(BaseContract):
    """Single evaluation case outcome within a local model benchmark."""

    case_id: str = Field(min_length=1)
    dimension: str = Field(min_length=1)
    passed: bool
    score: float = Field(ge=0.0, le=1.0)
    latency_ms: float = Field(ge=0.0)
    notes: str = ""


class ModelBenchmarkReport(BaseContract):
    """Hardware-aware quality & stability evaluation report (Section 4.3)."""

    provider: str = Field(min_length=1)
    model_name: str = Field(min_length=1)
    reasoning_score: float = Field(ge=0.0, le=1.0)
    tool_use_score: float = Field(ge=0.0, le=1.0)
    instruction_following_score: float = Field(ge=0.0, le=1.0)
    structured_output_score: float = Field(ge=0.0, le=1.0)
    decomposition_score: float = Field(ge=0.0, le=1.0)
    long_session_stability_score: float = Field(ge=0.0, le=1.0)
    avg_latency_ms: float = Field(ge=0.0)
    p95_latency_ms: float = Field(ge=0.0)
    peak_ram_percent: float = Field(ge=0.0)
    peak_vram_mb: float = Field(ge=0.0)
    hardware_compatible: bool
    overall_score: float = Field(ge=0.0, le=1.0)
    passed: bool
    cases: list[BenchmarkCaseResult] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
