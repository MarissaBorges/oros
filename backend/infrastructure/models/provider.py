"""Provider boundary for model inference."""

from __future__ import annotations

from typing import Protocol

from backend.contracts.models import ModelCapabilities, ModelRequest, ModelResponse, ProviderMetrics


class ModelProviderError(RuntimeError):
    """Inference failed or a requested capability is unavailable."""


class ModelProvider(Protocol):
    def infer(self, request: ModelRequest) -> ModelResponse: ...

    def capabilities(self, model_name: str) -> ModelCapabilities: ...

    def metrics(self) -> ProviderMetrics: ...
