"""Model routing abstraction across Knowledge, General, and Deep Reasoning profiles (Section 4.4)."""

from __future__ import annotations

from typing import Protocol

from backend.config.config_manager import ConfigManager
from backend.contracts.models import ModelProfile, ModelRequest, RoutingDecision


class ModelRouter(Protocol):
    def select_profile(self, request: ModelRequest) -> ModelProfile: ...

    def resolve_model_name(self, profile: ModelProfile) -> str: ...

    def route(self, request: ModelRequest) -> RoutingDecision: ...


class DefaultModelRouter:
    """Initial adaptive profile router honoring configuration defaults."""

    def __init__(self, config_manager: ConfigManager) -> None:
        self._config_manager = config_manager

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
        deep_needed = hint in ("high", "deep", "complex") or quality == "high" or len(request.tools) > 3
        if isinstance(context_tokens, int) and context_tokens > cfg.models.num_ctx // 2:
            deep_needed = True
        if deep_needed and resources is not False and latency != "low":
            return ModelProfile.DEEP_REASONING
        if task_kind in ("knowledge", "research", "docs", "vault"):
            return ModelProfile.KNOWLEDGE
        return request.profile or cfg.routing.default_profile

    def resolve_model_name(self, profile: ModelProfile) -> str:
        cfg = self._config_manager.get()
        return cfg.models.profiles.get(profile.value, cfg.models.default_model)

    def route(self, request: ModelRequest) -> RoutingDecision:
        profile = self.select_profile(request)
        return RoutingDecision(
            selected_profile=profile,
            provider_name=self._config_manager.get().models.default_provider,
            model_name=request.model_name or self.resolve_model_name(profile),
            reason="fixed configuration" if self._config_manager.get().routing.strategy == "fixed" else "adaptive request criteria",
            preserved_context=True,
            criteria_evaluated={
                "complexity": request.metadata.get("complexity"),
                "task_kind": request.metadata.get("task_kind"),
                "context_tokens": request.metadata.get("context_tokens"),
                "tool_count": len(request.tools),
                "latency": request.metadata.get("latency"),
                "quality": request.metadata.get("quality"),
                "resources_available": request.metadata.get("resources_available"),
            },
        )
