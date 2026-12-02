"""Provider-independent entry point for routed inference."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.contracts.models import ModelRequest, ModelResponse, ProviderHealth, RoutingDecision
from backend.core.model_router import ModelRouter
from .provider import ModelProvider


@dataclass
class InferenceRuntime:
    provider: ModelProvider
    router: ModelRouter

    def _route_request(self, request: ModelRequest) -> tuple[ModelRequest, RoutingDecision]:
        decision = self.router.route(request)
        # Copy all turns unchanged so switching models never drops conversation context.
        routed = request.model_copy(
            deep=True,
            update={
                "profile": decision.selected_profile,
                "model_name": decision.model_name,
            },
        )
        return routed, decision

    def infer(self, request: ModelRequest) -> tuple[ModelResponse, RoutingDecision]:
        routed, decision = self._route_request(request)
        return self.provider.infer(routed), decision

    def generate_structured(
        self, request: ModelRequest, schema: dict[str, Any]
    ) -> tuple[ModelResponse, RoutingDecision]:
        routed, decision = self._route_request(request)
        return self.provider.generate_structured(routed, schema), decision

    def generate_with_tools(
        self, request: ModelRequest, tools: list[dict[str, Any]]
    ) -> tuple[ModelResponse, RoutingDecision]:
        routed, decision = self._route_request(request)
        return self.provider.generate_with_tools(routed, tools), decision

    def health_check(self) -> ProviderHealth:
        return self.provider.health_check()
