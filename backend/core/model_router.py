"""Benchmark-driven, resource-aware model router (Section 4.4 & Etapa 2.2)."""

from __future__ import annotations

from typing import Any, Callable, Protocol

from backend.config.config_manager import ConfigManager
from backend.contracts.models import (
    ModelCatalogEntry,
    ModelProfile,
    ModelRequest,
    RoutingDecision,
)

# Módulos auxiliares do Orchestrator (subordinados a este router).
# Importados sob TYPE_CHECKING para evitar acoplamento em tempo de execução
# quando o orchestrator ainda não está inicializado.
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - apenas para type hints
    from backend.intelligence.orchestrator.circuit_breaker import CircuitBreaker
    from backend.intelligence.orchestrator.health import HealthMonitor
    from backend.intelligence.orchestrator.quotas import QuotaManager

_SPECIALIST_KINDS = frozenset(
    {"terminal", "shell", "antigravity", "tool", "tools", "code", "specialist"}
)
_KNOWLEDGE_KINDS = frozenset({"knowledge", "research", "docs", "vault"})


class ModelRouter(Protocol):
    def select_profile(self, request: ModelRequest) -> ModelProfile: ...

    def resolve_model_name(self, profile: ModelProfile) -> str: ...

    def route(self, request: ModelRequest) -> RoutingDecision: ...


class DefaultModelRouter:
    """Adaptive router using measured model catalog, capabilities, complexity, and VRAM."""

    def __init__(
        self,
        config_manager: ConfigManager,
        *,
        vram_probe: Callable[[], dict[str, Any]] | None = None,
        health_monitor: "HealthMonitor" | None = None,
        circuit_breaker: "CircuitBreaker" | None = None,
        quota_manager: "QuotaManager" | None = None,
    ) -> None:
        self._config_manager = config_manager
        self._vram_probe = vram_probe
        self._health_monitor = health_monitor
        self._circuit_breaker = circuit_breaker
        self._quota_manager = quota_manager

    def is_provider_available(self, provider_id: str) -> bool:
        """Verifica disponibilidade de um provedor via orchestrator (opcional).

        Se nenhum módulo do orchestrator estiver configurado, considera
        disponível (não altera o comportamento atual do router).
        """
        half_open = False
        if self._circuit_breaker is not None:
            if not self._circuit_breaker.allow_request(provider_id):
                return False
            half_open = bool(self._circuit_breaker.entry(provider_id).half_open_trial)
        if self._health_monitor is not None and not half_open:
            snap = self._health_monitor.snapshot(provider_id)
            if snap.state.blocks_new_requests():
                return False
        if self._quota_manager is not None:
            q = self._quota_manager.status(provider_id)
            if q.rate_limited:
                return False
        return True

    def select_profile(self, request: ModelRequest) -> ModelProfile:
        cfg = self._config_manager.get()
        if cfg.routing.strategy == "fixed":
            return cfg.routing.default_profile

        hint = str(request.metadata.get("complexity", "")).strip().lower()
        task_kind = str(request.metadata.get("task_kind", "")).strip().lower()
        quality = str(request.metadata.get("quality", "")).strip().lower()
        resources = request.metadata.get("resources_available", True)
        latency = str(request.metadata.get("latency", "")).strip().lower()
        context_tokens = request.metadata.get("context_tokens", 0)

        deep_needed = (
            hint in ("high", "deep", "complex")
            or quality == "high"
            or len(request.tools) > 3
        )
        if isinstance(context_tokens, int) and context_tokens > cfg.models.num_ctx // 2:
            deep_needed = True
        if deep_needed and resources is not False and latency != "low":
            return ModelProfile.DEEP_REASONING
        if task_kind in _SPECIALIST_KINDS:
            return ModelProfile.SPECIALIST
        if task_kind in _KNOWLEDGE_KINDS:
            return ModelProfile.KNOWLEDGE
        return request.profile or cfg.routing.default_profile

    def resolve_model_name(self, profile: ModelProfile) -> str:
        cfg = self._config_manager.get()
        return cfg.models.profiles.get(profile.value, cfg.models.default_model)

    def _lookup_catalog_vram(
        self, catalog: list[ModelCatalogEntry], model_name: str
    ) -> int | None:
        matches = [entry.estimated_vram_mb for entry in catalog if entry.model_name == model_name]
        return min(matches) if matches else None

    def _select_from_catalog(
        self,
        request: ModelRequest,
        profile: ModelProfile,
        *,
        effective_vram_budget: int,
        default_provider: str,
        available_runtimes: set[str] | None,
    ) -> tuple[ModelCatalogEntry | None, bool, str]:
        cfg = self._config_manager.get()
        catalog = [e for e in cfg.models.catalog if e.runtime != "openai"]
        excluded = {str(name) for name in request.metadata.get("exclude_models", [])}
        catalog = [e for e in catalog if e.model_name not in excluded]
        if available_runtimes is not None:
            catalog = [e for e in catalog if e.runtime in available_runtimes]
        if not catalog:
            if request.metadata.get("strict_capabilities"):
                raise ValueError("No configured local model for requested runtime")
            return None, False, "empty_catalog"

        requires_tools = bool(request.tools) or bool(request.metadata.get("requires_tools"))
        requires_structured = request.response_schema is not None or bool(
            request.metadata.get("requires_structured")
        )

        capable = [
            e
            for e in catalog
            if (not requires_tools or e.supports_tools)
            and (not requires_structured or e.supports_structured_output)
        ]
        fallback_used = False
        if not capable:
            if request.metadata.get("strict_capabilities"):
                raise ValueError("No local model supports requested capabilities")
            capable = catalog
            fallback_used = True

        profile_pool = [e for e in capable if profile in e.profiles]
        if not profile_pool:
            profile_pool = capable
            fallback_used = True

        fitting = [e for e in profile_pool if e.estimated_vram_mb <= effective_vram_budget]
        if not fitting and profile_pool is not capable:
            fitting = [e for e in capable if e.estimated_vram_mb <= effective_vram_budget]
            if fitting:
                fallback_used = True

        if not fitting:
            chosen = min(
                capable,
                key=lambda e: (e.estimated_vram_mb, -e.avg_tokens_per_second, -e.quality_score),
            )
            return chosen, True, "vram_budget_fallback"

        latency = str(request.metadata.get("latency", "")).strip().lower()
        priority = str(request.metadata.get("priority", "normal")).strip().lower()
        complexity = str(request.metadata.get("complexity", "")).strip().lower()
        quality = str(request.metadata.get("quality", "")).strip().lower()

        fast_mode = latency == "low" or (
            priority == "high"
            and profile == ModelProfile.GENERAL
            and complexity not in ("high", "deep", "complex")
            and quality != "high"
        )
        deep_mode = (
            profile in (ModelProfile.DEEP_REASONING, ModelProfile.SPECIALIST)
            or complexity in ("high", "deep", "complex")
            or quality == "high"
        )

        preferred_runtime = str(
            request.metadata.get("preferred_runtime")
            or ("" if available_runtimes is not None else default_provider)
        ).strip().lower()

        if fast_mode:
            chosen = max(
                fitting,
                key=lambda e: (
                    not e.on_demand,
                    e.runtime == preferred_runtime if preferred_runtime else True,
                    e.avg_tokens_per_second,
                    e.quality_score,
                ),
            )
            reason = "fast_responsive_catalog"
        elif deep_mode:
            chosen = max(
                fitting,
                key=lambda e: (
                    e.quality_score,
                    e.runtime == preferred_runtime if preferred_runtime else True,
                    e.avg_tokens_per_second,
                    not e.on_demand,
                ),
            )
            reason = "quality_specialist_catalog"
        else:
            chosen = max(
                fitting,
                key=lambda e: (
                    not e.on_demand,
                    e.runtime == preferred_runtime if preferred_runtime else True,
                    round(e.quality_score * 0.5 + min(1.0, e.avg_tokens_per_second / 65.0) * 0.5, 4),
                ),
            )
            reason = "balanced_catalog"
        return chosen, fallback_used, reason

    def route(self, request: ModelRequest) -> RoutingDecision:
        cfg = self._config_manager.get()
        profile = self.select_profile(request)
        preferred = str(request.metadata.get("preferred_runtime") or "").strip().lower()
        cloud_runtimes = ("openai", "groq", "gemini", "openrouter")
        if preferred in cloud_runtimes or (
            cfg.models.default_provider == "openai" and not preferred
        ):
            api_provider = str(request.metadata.get("api_provider") or preferred or "openai").strip().lower()
            if self.is_provider_available(api_provider):
                return RoutingDecision(
                    selected_profile=profile,
                    provider_name=api_provider,
                    runtime_name="openai",
                    model_name=request.model_name or cfg.spector.openai_model,
                    reason="explicit OpenAI provider selection" if api_provider == "openai" else f"explicit cloud provider selection ({api_provider})",
                    preserved_context=True,
                )
        probe_data = self._vram_probe() if self._vram_probe is not None else {}

        whisper_active = bool(request.metadata.get("whisper_active", False))
        whisper_uses_gpu = bool(request.metadata.get("whisper_uses_gpu", False))
        preserve_vram_for = (
            str(
                request.metadata.get("preserve_vram_for")
                or ("whisper" if whisper_active else "")
            ).strip()
            or None
        )
        raw_reserve = request.metadata.get("reserve_vram_mb")
        if raw_reserve is not None:
            reserve_vram_mb = max(0, int(raw_reserve))
        elif whisper_uses_gpu or preserve_vram_for == "whisper":
            reserve_vram_mb = cfg.resources.whisper_vram_reserve_mb
        else:
            reserve_vram_mb = 0

        available_vram_mb = int(
            request.metadata.get(
                "available_vram_mb",
                probe_data.get("available_vram_mb", cfg.resources.max_vram_mb),
            )
        )
        effective_vram_budget = max(0, available_vram_mb - reserve_vram_mb)

        raw_runtimes = request.metadata.get("available_runtimes") or probe_data.get(
            "available_runtimes"
        )
        available_runtimes = (
            {str(r).strip().lower() for r in raw_runtimes} if raw_runtimes is not None else None
        )

        chosen_entry: ModelCatalogEntry | None = None
        fallback_used = False
        reason = "fixed configuration"
        if request.model_name is None and cfg.routing.strategy != "fixed":
            chosen_entry, fallback_used, reason = self._select_from_catalog(
                request,
                profile,
                effective_vram_budget=effective_vram_budget,
                default_provider=cfg.models.default_provider,
                available_runtimes=available_runtimes,
            )

        selected_model = request.model_name or (
            chosen_entry.model_name
            if chosen_entry is not None
            else self.resolve_model_name(profile)
        )
        runtime_name = (
            chosen_entry.runtime if chosen_entry is not None else cfg.models.default_provider
        )
        chosen_vram = (
            chosen_entry.estimated_vram_mb
            if chosen_entry is not None
            else (self._lookup_catalog_vram(cfg.models.catalog, selected_model) or 2200)
        )

        active_model = request.metadata.get("active_model") or probe_data.get("active_model")
        active_vram_raw = request.metadata.get("active_vram_mb") or probe_data.get(
            "active_vram_mb"
        )
        unload_before_load = False
        if active_model and str(active_model) != selected_model:
            active_vram = (
                int(active_vram_raw)
                if active_vram_raw is not None
                else (self._lookup_catalog_vram(cfg.models.catalog, str(active_model)) or 2200)
            )
            if active_vram + chosen_vram > max(0, cfg.resources.max_vram_mb - reserve_vram_mb):
                unload_before_load = True

        unload_after_use = bool(chosen_entry.on_demand) if chosen_entry is not None else False
        if reserve_vram_mb > 0 and chosen_vram > effective_vram_budget:
            unload_after_use = True

        return RoutingDecision(
            selected_profile=profile,
            provider_name=runtime_name,
            model_name=selected_model,
            reason=reason,
            preserved_context=True,
            fallback_used=fallback_used,
            runtime_name=runtime_name,
            unload_before_load=unload_before_load,
            unload_after_use=unload_after_use,
            preserve_vram_for=preserve_vram_for,
            recommended_gpu_layers=chosen_entry.gpu_layers if chosen_entry is not None else None,
            criteria_evaluated={
                "complexity": request.metadata.get("complexity"),
                "task_kind": request.metadata.get("task_kind"),
                "priority": request.metadata.get("priority"),
                "context_tokens": request.metadata.get("context_tokens"),
                "tool_count": len(request.tools),
                "requires_structured": request.response_schema is not None,
                "latency": request.metadata.get("latency"),
                "quality": request.metadata.get("quality"),
                "resources_available": request.metadata.get("resources_available"),
                "available_vram_mb": available_vram_mb,
                "reserve_vram_mb": reserve_vram_mb,
                "effective_vram_budget_mb": effective_vram_budget,
                "active_model": active_model,
                "estimated_vram_mb": chosen_vram,
            },
        )
