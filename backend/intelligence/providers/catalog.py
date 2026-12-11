"""Modelos cloud suportados pelo registro inicial (sem presumir uniformidade)."""

from backend.intelligence.providers import ModelCapability

GEMINI_MODELS = [
    ModelCapability(
        model_name="gemini-1.5-flash",
        provider_id="gemini",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=True,
        max_context_tokens=1_000_000,
        modalities=["text", "image"],
    ),
    ModelCapability(
        model_name="gemini-1.5-pro",
        provider_id="gemini",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=True,
        max_context_tokens=2_000_000,
        modalities=["text", "image"],
    ),
]

GROQ_MODELS = [
    ModelCapability(
        model_name="llama-3.1-8b-instant",
        provider_id="groq",
        streaming=True,
        tool_calling=True,
        structured_output=False,
        vision=False,
        max_context_tokens=131_072,
        modalities=["text"],
        known_limitations=["sem visão"],
    ),
    ModelCapability(
        model_name="llama-3.3-70b-versatile",
        provider_id="groq",
        streaming=True,
        tool_calling=True,
        structured_output=False,
        vision=False,
        max_context_tokens=131_072,
        modalities=["text"],
    ),
]

OPENROUTER_MODELS = [
    ModelCapability(
        model_name="openrouter/auto",
        provider_id="openrouter",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=False,
        max_context_tokens=131_072,
        modalities=["text"],
    ),
]
