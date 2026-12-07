"""Model inference adapters and provider factory."""

from __future__ import annotations

from backend.config.config_manager import ConfigManager
from .inference_runtime import InferenceRuntime
from .inference_manager import InferenceManager
from .model_lifecycle import ModelLifecycle
from .llama_cpp_provider import LlamaCppModelProvider
from .local_provider import LocalModelProvider
from .openai_provider import OpenAIModelProvider
from .provider import (
    CloudBudgetExceededError,
    ModelProvider,
    ModelProviderError,
    validate_json_schema,
    validate_structured_output,
)


def create_model_provider(config_manager: ConfigManager) -> ModelProvider:
    """Instantiate the configured ModelProvider without coupling callers to an engine."""
    provider_name = config_manager.get().models.default_provider.strip().lower()
    if provider_name in ("local", "ollama"):
        return LocalModelProvider(config_manager)
    if provider_name == "llama_cpp":
        return LlamaCppModelProvider(config_manager)
    if provider_name == "openai":
        return OpenAIModelProvider(config_manager)
    raise ModelProviderError(f"Unsupported model provider: {provider_name}")


__all__ = [
    "CloudBudgetExceededError",
    "InferenceRuntime",
    "InferenceManager",
    "ModelLifecycle",
    "LlamaCppModelProvider",
    "LocalModelProvider",
    "ModelProvider",
    "ModelProviderError",
    "OpenAIModelProvider",
    "create_model_provider",
    "validate_json_schema",
    "validate_structured_output",
]
