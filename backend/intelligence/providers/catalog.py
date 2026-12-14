"""Modelos cloud suportados e helpers de normalização e validação gratuita."""

from __future__ import annotations

from backend.intelligence.providers import ModelCapability

GEMINI_MODELS = [
    ModelCapability(
        model_name="gemini-3.5-flash-lite",
        provider_id="gemini",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=True,
        max_context_tokens=1_048_576,
        modalities=["text", "image"],
    ),
    ModelCapability(
        model_name="gemini-3.1-flash-lite",
        provider_id="gemini",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=True,
        max_context_tokens=1_048_576,
        modalities=["text", "image"],
    ),
    ModelCapability(
        model_name="gemini-3-flash-preview",
        provider_id="gemini",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=True,
        max_context_tokens=1_048_576,
        modalities=["text", "image"],
    ),
    ModelCapability(
        model_name="gemini-flash-lite-latest",
        provider_id="gemini",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=True,
        max_context_tokens=1_048_576,
        modalities=["text", "image"],
    ),
    ModelCapability(
        model_name="gemini-3.5-flash",
        provider_id="gemini",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=True,
        max_context_tokens=1_048_576,
        modalities=["text", "image"],
        known_limitations=["sujeito a picos temporários (503) no tier gratuito"],
    ),
    ModelCapability(
        model_name="gemma-4-31b-it",
        provider_id="gemini",
        streaming=True,
        tool_calling=False,
        structured_output=False,
        vision=True,
        max_context_tokens=262_144,
        modalities=["text", "image"],
        known_limitations=["sujeito a picos temporários (503) no tier gratuito"],
    ),
    ModelCapability(
        model_name="gemma-4-26b-a4b-it",
        provider_id="gemini",
        streaming=True,
        tool_calling=False,
        structured_output=False,
        vision=True,
        max_context_tokens=262_144,
        modalities=["text", "image"],
        known_limitations=["sujeito a picos temporários (503) no tier gratuito"],
    ),
]

GROQ_MODELS = [
    ModelCapability(
        model_name="openai/gpt-oss-20b",
        provider_id="groq",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=False,
        max_context_tokens=131_072,
        modalities=["text"],
        known_limitations=["sem visão"],
    ),
    ModelCapability(
        model_name="qwen/qwen3.8-27b",
        provider_id="groq",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=False,
        max_context_tokens=131_072,
        modalities=["text"],
        known_limitations=["sem visão"],
    ),
    ModelCapability(
        model_name="openai/gpt-oss-120b",
        provider_id="groq",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=False,
        max_context_tokens=131_072,
        modalities=["text"],
        known_limitations=["sem visão"],
    ),
    ModelCapability(
        model_name="allam-2-7b",
        provider_id="groq",
        streaming=True,
        tool_calling=False,
        structured_output=False,
        vision=False,
        max_context_tokens=4_096,
        modalities=["text"],
        known_limitations=["contexto 4k", "sem visão"],
    ),
]

OPENROUTER_MODELS = [
    ModelCapability(
        model_name="openrouter/free",
        provider_id="openrouter",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=True,
        max_context_tokens=200_000,
        modalities=["text", "image"],
    ),
    ModelCapability(
        model_name="nvidia/nemotron-3.5-super-vl:free",
        provider_id="openrouter",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=True,
        max_context_tokens=1_000_000,
        modalities=["text", "image"],
    ),
    ModelCapability(
        model_name="meta/muse-ember-1.1:free",
        provider_id="openrouter",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=True,
        max_context_tokens=1_000_000,
        modalities=["text", "image", "audio"],
    ),
    ModelCapability(
        model_name="nvidia/nemotron-3-ultra-550b-a55b:free",
        provider_id="openrouter",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=False,
        max_context_tokens=1_000_000,
        modalities=["text"],
        known_limitations=["sem visão"],
    ),
    ModelCapability(
        model_name="nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
        provider_id="openrouter",
        streaming=True,
        tool_calling=True,
        structured_output=False,
        vision=True,
        max_context_tokens=256_000,
        modalities=["text", "image", "audio"],
    ),
    ModelCapability(
        model_name="nvidia/nemotron-3.5-lightning:free",
        provider_id="openrouter",
        streaming=True,
        tool_calling=True,
        structured_output=False,
        vision=False,
        max_context_tokens=1_000_000,
        modalities=["text"],
        known_limitations=["modelo com bloco de raciocínio", "sem visão"],
    ),
    ModelCapability(
        model_name="recursive/flint-v1.1:free",
        provider_id="openrouter",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=False,
        max_context_tokens=262_144,
        modalities=["text"],
        known_limitations=["sem visão"],
    ),
    ModelCapability(
        model_name="liquid/lfm-3-1.7b:free",
        provider_id="openrouter",
        streaming=True,
        tool_calling=False,
        structured_output=False,
        vision=False,
        max_context_tokens=262_144,
        modalities=["text"],
        known_limitations=["modelo compacto com raciocínio", "sem visão"],
    ),
    ModelCapability(
        model_name="google/gemma-4-31b-it:free",
        provider_id="openrouter",
        streaming=True,
        tool_calling=False,
        structured_output=False,
        vision=True,
        max_context_tokens=262_144,
        modalities=["text", "image"],
        known_limitations=["sujeito a rate limit upstream"],
    ),
    ModelCapability(
        model_name="google/gemma-4-26b-a4b-it:free",
        provider_id="openrouter",
        streaming=True,
        tool_calling=False,
        structured_output=False,
        vision=True,
        max_context_tokens=262_144,
        modalities=["text", "image"],
        known_limitations=["sujeito a rate limit upstream"],
    ),
    ModelCapability(
        model_name="z-ai/glm-5.3:free",
        provider_id="openrouter",
        streaming=True,
        tool_calling=True,
        structured_output=True,
        vision=False,
        max_context_tokens=1_048_576,
        modalities=["text"],
        known_limitations=["sujeito a rate limit upstream", "sem visão"],
    ),
]

MULTI_SEGMENT_LITELLM_PROVIDERS = frozenset({"openrouter", "groq", "together_ai", "fireworks_ai"})

DEFAULT_VALIDATION_MODELS: dict[str, str] = {
    "openai": "gpt-4o-mini",
    "groq": "openai/gpt-oss-20b",
    "gemini": "gemini-3.5-flash-lite",
    "openrouter": "openrouter/free",
}

FREE_CLOUD_MODELS: dict[str, list[ModelCapability]] = {
    "groq": GROQ_MODELS,
    "gemini": GEMINI_MODELS,
    "openrouter": OPENROUTER_MODELS,
}

FREE_MODEL_NAMES: dict[str, frozenset[str]] = {
    pid: frozenset(cap.model_name for cap in caps)
    for pid, caps in FREE_CLOUD_MODELS.items()
}

SPECTOR_FREE_FALLBACK_CHAIN: tuple[str, ...] = (
    "groq:openai/gpt-oss-20b",
    "groq:qwen/qwen3.8-27b",
    "groq:openai/gpt-oss-120b",
    "gemini:gemini-3.5-flash-lite",
    "gemini:gemini-3.1-flash-lite",
    "gemini:gemini-3-flash-preview",
    "openrouter:openrouter/free",
    "openrouter:nvidia/nemotron-3.5-super-vl:free",
    "openrouter:meta/muse-ember-1.1:free",
    "openrouter:nvidia/nemotron-3-ultra-550b-a55b:free",
    "openrouter:recursive/flint-v1.1:free",
)


def normalize_litellm_model(prefix: str, model: str) -> str:
    """Normaliza o identificador de modelo para chamada via LiteLLM."""
    clean_prefix = prefix.strip().lower()
    clean_model = model.strip()
    if not clean_model:
        raise ValueError("Informe um modelo do provedor selecionado.")
    if clean_prefix == "openrouter":
        if clean_model in ("openrouter/free", "openrouter/auto"):
            return f"openrouter/{clean_model}"
        if clean_model.startswith("openrouter/") and clean_model.count("/") >= 2:
            return clean_model
        return f"openrouter/{clean_model}"
    if clean_prefix in MULTI_SEGMENT_LITELLM_PROVIDERS:
        return clean_model if clean_model.startswith(f"{clean_prefix}/") else f"{clean_prefix}/{clean_model}"
    if "/" in clean_model and not clean_model.startswith(f"{clean_prefix}/"):
        raise ValueError("O modelo não pertence ao provedor selecionado")
    return clean_model if clean_model.startswith(f"{clean_prefix}/") else f"{clean_prefix}/{clean_model}"


def canonical_model_name(provider_id: str, model_name: str) -> str:
    """Remove o prefixo externo de roteamento do LiteLLM, preservando namespaces internos."""
    pid = provider_id.strip().lower().split("-")[0]
    clean = model_name.strip()
    if not clean:
        return ""
    if pid == "openrouter":
        if clean.startswith("openrouter/openrouter/"):
            return clean[len("openrouter/") :]
        if clean.startswith("openrouter/") and clean.count("/") >= 2:
            return clean[len("openrouter/") :]
        return clean
    if clean.startswith(f"{pid}/"):
        return clean[len(pid) + 1 :]
    return clean


def is_free_cloud_model(provider_id: str, model_name: str) -> bool:
    """Verifica se (provider_id, model_name) corresponde a um modelo cloud gratuito verificado."""
    pid = provider_id.strip().lower().split("-")[0]
    canonical = canonical_model_name(pid, model_name)
    if not canonical:
        return False
    if pid == "openrouter":
        return canonical == "openrouter/free" or canonical.endswith(":free")
    if pid in ("groq", "gemini"):
        return canonical in FREE_MODEL_NAMES.get(pid, frozenset())
    return False
