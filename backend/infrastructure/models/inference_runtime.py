"""Provider-independent entry point for routed inference."""

from __future__ import annotations

from dataclasses import dataclass

from backend.contracts.models import ModelRequest, ModelResponse, RoutingDecision
from backend.core.model_router import ModelRouter
from .provider import ModelProvider


@dataclass
class InferenceRuntime:
    provider: ModelProvider
    router: ModelRouter

    def infer(self, request: ModelRequest) -> tuple[ModelResponse, RoutingDecision]:
        decision = self.router.route(request)
        # Copy all turns unchanged so switching models never drops conversation context.
        routed = request.model_copy(deep=True, update={
            "profile": decision.selected_profile,
            "model_name": decision.model_name,
        })
        return self.provider.infer(routed), decision
