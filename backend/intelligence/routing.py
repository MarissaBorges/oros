"""Shared cloud candidate resolution from intelligence.routing_groups and credentials."""

from __future__ import annotations

from typing import Any, Sequence

from backend.config.schema import OrosConfig
from backend.intelligence.providers.catalog import canonical_model_name

_LOCAL_RUNTIMES = frozenset({"local", "llama_cpp"})


def parse_routed_model(entry: str) -> tuple[str, str] | None:
    """Parse ``'provider_id:model_name'`` into ``(provider_id, model_name)``."""
    raw = str(entry or "").strip()
    if ":" not in raw:
        return None
    provider_id, model_name = raw.split(":", 1)
    pid = provider_id.strip().lower()
    model = model_name.strip()
    if not pid or not model:
        return None
    return pid, model


def resolve_cloud_candidates(
    config: OrosConfig,
    litellm_adapter: Any | None,
    *,
    groups: Sequence[str] = ("oros-fast", "oros-primary", "oros-backup"),
    explicit_provider: str | None = None,
    explicit_model: str | None = None,
) -> list[tuple[str, str]]:
    """Return ordered ``(provider_id, model_name)`` candidates with active keys.

    When ``litellm_adapter`` does not implement ``has_api_key`` (e.g. legacy
    ``OpenAIModelProvider`` test doubles), returns ``[(explicit_provider,
    explicit_model)]`` if both are provided and non-empty.
    """
    if config.system.offline_mode == "strict":
        return []
    if litellm_adapter is None:
        return []

    has_key_fn = getattr(litellm_adapter, "has_api_key", None)
    if not callable(has_key_fn):
        exp_p = (explicit_provider or "").strip().lower()
        exp_m = (explicit_model or "").strip()
        if exp_p and exp_m and exp_p not in _LOCAL_RUNTIMES:
            return [(exp_p, exp_m)]
        return []

    candidates: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def _add(provider_id: str, model_name: str) -> None:
        pid = provider_id.strip().lower()
        if not pid or pid in _LOCAL_RUNTIMES:
            return
        canonical = canonical_model_name(pid, model_name)
        if not canonical:
            return
        key = (pid, canonical)
        if key in seen:
            return
        try:
            if not has_key_fn(pid):
                return
        except Exception:
            return
        seen.add(key)
        candidates.append(key)

    if explicit_provider and explicit_model:
        _add(explicit_provider, explicit_model)

    routing_groups = getattr(config.intelligence, "routing_groups", None) or {}
    for group_id in groups:
        for raw_entry in routing_groups.get(group_id, ()) or ():
            parsed = parse_routed_model(raw_entry)
            if parsed is not None:
                _add(parsed[0], parsed[1])

    return candidates


def resolve_cloud_candidates_from_config(
    config: OrosConfig,
    litellm_adapter: Any | None,
    *,
    groups: Sequence[str] = ("oros-fast", "oros-primary", "oros-backup"),
    explicit_provider: str | None = None,
    explicit_model: str | None = None,
    fallback_explicit: bool = False,
) -> list[tuple[str, str]]:
    """Resolve cloud candidates respecting ``cloud_strategy == 'fixed'`` and optional explicit fallback."""
    is_fixed = getattr(config.intelligence, "cloud_strategy", "") == "fixed"
    exp_p = (explicit_provider or "").strip()
    exp_m = (explicit_model or "").strip()
    if is_fixed and exp_p and exp_m:
        candidates = resolve_cloud_candidates(
            config,
            litellm_adapter,
            groups=groups,
            explicit_provider=exp_p,
            explicit_model=exp_m,
        )
    else:
        candidates = resolve_cloud_candidates(config, litellm_adapter, groups=groups)
    if not candidates and fallback_explicit and exp_p and exp_m:
        return [(exp_p, exp_m)]
    return candidates


def has_any_cloud_api_key(config: OrosConfig, litellm_adapter: Any | None) -> bool:
    """Return True when the configured voice API provider or any routed group provider has a key."""
    if litellm_adapter is None:
        return False
    has_key_fn = getattr(litellm_adapter, "has_api_key", None)
    if not callable(has_key_fn):
        return getattr(litellm_adapter, "_client", None) is not None
    try:
        if has_key_fn(config.voice.llm.api_provider):
            return True
    except Exception:
        pass
    return bool(resolve_cloud_candidates(config, litellm_adapter))
