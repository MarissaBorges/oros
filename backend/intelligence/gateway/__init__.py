"""Gateway LiteLLM: cliente abstrato OROS <-> LiteLLM (substituível futuramente)."""

from .litellm_client import LiteLLMAdapter, LiteLLMError

__all__ = ["LiteLLMAdapter", "LiteLLMError"]
