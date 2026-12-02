"""Layered YAML/JSON/DB/Env configuration manager with atomic reload."""

from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path
from typing import Any, Protocol

import yaml
from pydantic import ValidationError

from backend.contracts.events import Event, StandardEventType

from .schema import OrosConfig

_DEFAULT_YAML_PATH = Path(__file__).resolve().parent / "defaults" / "default.yaml"
_ENV_PREFIX = "OROS_CFG__"


class ConfigStoreProtocol(Protocol):
    def set_override(
        self, key: str, value: Any, *, updated_by: str = "system"
    ) -> None: ...

    def list_overrides(self) -> dict[str, Any]: ...


class ConfigEventPublisherProtocol(Protocol):
    def publish(self, event: Event) -> Any: ...


class ConfigError(RuntimeError):
    """Raised when configuration loading or validation fails."""


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _set_nested(target: dict[str, Any], dotted_key: str, value: Any) -> None:
    parts = [part for part in dotted_key.split(".") if part]
    if not parts:
        return
    cursor = target
    for part in parts[:-1]:
        node = cursor.get(part)
        if not isinstance(node, dict):
            node = {}
            cursor[part] = node
        cursor = node
    cursor[parts[-1]] = value


def _flatten_patch(patch: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    items: dict[str, Any] = {}
    for key, value in patch.items():
        full_key = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, dict):
            items.update(_flatten_patch(value, full_key))
        else:
            items[full_key] = value
    return items


def _load_yaml_file(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ConfigError(f"YAML configuration at {path} must define a mapping")
    return raw


def _map_legacy_json(raw: dict[str, Any]) -> dict[str, Any]:
    mapped: dict[str, Any] = {}
    if "vault" in raw:
        mapped.setdefault("knowledge", {})["vault_path"] = raw["vault"]
    for perm_key in ("allowed_project_dirs", "allowed_shell_dirs", "blocked_shell_patterns"):
        if perm_key in raw:
            mapped.setdefault("permissions", {})[perm_key] = raw[perm_key]
    for comm_key in ("browser_mode", "browser_preferred", "capture_dir"):
        if comm_key in raw:
            mapped.setdefault("communication", {})[comm_key] = raw[comm_key]
    if "autonomy" in raw and isinstance(raw["autonomy"], str):
        val = raw["autonomy"].strip().lower()
        if val in ("observer", "collaborator", "autonomous"):
            mapped.setdefault("autonomy", {})["default_level"] = val
        elif val == "automacao_ampla_com_aprovacao_para_riscos":
            mapped.setdefault("autonomy", {})["default_level"] = "collaborator"
    return mapped


def _parse_env_overrides(environ: dict[str, str] | None = None) -> dict[str, Any]:
    source = os.environ if environ is None else environ
    overrides: dict[str, Any] = {}
    for env_key, raw_value in source.items():
        if not env_key.startswith(_ENV_PREFIX):
            continue
        remainder = env_key[len(_ENV_PREFIX) :]
        parts = [p.lower() for p in remainder.split("__") if p]
        if not parts:
            continue
        try:
            parsed = yaml.safe_load(raw_value)
        except yaml.YAMLError:
            parsed = raw_value
        _set_nested(overrides, ".".join(parts), parsed)
    return overrides


class ConfigManager:
    """Centralized, thread-safe, layered configuration manager."""

    def __init__(
        self,
        *,
        defaults_path: Path | None = None,
        override_yaml_path: Path | None = None,
        legacy_json_path: Path | None = None,
        config_repository: ConfigStoreProtocol | None = None,
        event_bus: ConfigEventPublisherProtocol | None = None,
    ) -> None:
        self._defaults_path = defaults_path or _DEFAULT_YAML_PATH
        self._override_yaml_path = override_yaml_path
        self._legacy_json_path = legacy_json_path
        self._repository = config_repository
        self._event_bus = event_bus
        self._lock = threading.RLock()
        self._config: OrosConfig | None = None

    def attach_repository(self, repository: ConfigStoreProtocol) -> None:
        with self._lock:
            self._repository = repository

    def attach_event_bus(self, event_bus: ConfigEventPublisherProtocol) -> None:
        with self._lock:
            self._event_bus = event_bus

    def _build_config(self) -> OrosConfig:
        if not self._defaults_path.is_file():
            raise ConfigError(f"Default YAML config missing: {self._defaults_path}")

        try:
            merged = _load_yaml_file(self._defaults_path)

            if self._legacy_json_path and self._legacy_json_path.is_file():
                raw_json = json.loads(self._legacy_json_path.read_text(encoding="utf-8"))
                if not isinstance(raw_json, dict):
                    raise ConfigError(
                        f"Legacy JSON config at {self._legacy_json_path} must be an object"
                    )
                merged = _deep_merge(merged, _map_legacy_json(raw_json))

            if self._override_yaml_path and self._override_yaml_path.is_file():
                merged = _deep_merge(merged, _load_yaml_file(self._override_yaml_path))

            if self._repository is not None:
                db_overrides = self._repository.list_overrides()
                db_tree: dict[str, Any] = {}
                for dotted_key, value in db_overrides.items():
                    _set_nested(db_tree, dotted_key, value)
                merged = _deep_merge(merged, db_tree)

            env_overrides = _parse_env_overrides()
            if env_overrides:
                merged = _deep_merge(merged, env_overrides)

            return OrosConfig.model_validate(merged)
        except (ValidationError, yaml.YAMLError, json.JSONDecodeError, OSError) as exc:
            raise ConfigError(f"Failed to load valid O.R.O.S. configuration: {exc}") from exc

    def load(self) -> OrosConfig:
        with self._lock:
            cfg = self._build_config()
            self._config = cfg
            return cfg

    def get(self) -> OrosConfig:
        with self._lock:
            if self._config is None:
                return self.load()
            return self._config

    def reload(self) -> OrosConfig:
        """Atomically rebuild and validate config; keeps previous valid config on failure."""
        with self._lock:
            new_cfg = self._build_config()
            self._config = new_cfg
            bus = self._event_bus
        if bus is not None:
            bus.publish(
                Event(
                    event_type=StandardEventType.CONFIG_RELOADED,
                    source="config_manager",
                    payload={"mode": new_cfg.system.operation_mode},
                )
            )
        return new_cfg

    def update(
        self,
        patch: dict[str, Any],
        *,
        persist: bool = False,
        updated_by: str = "system",
    ) -> OrosConfig:
        """Validate and apply a configuration patch atomically."""
        if not isinstance(patch, dict) or not patch:
            raise ConfigError("Configuration patch must be a non-empty dictionary")
        with self._lock:
            current = self.get().model_dump(mode="python")
            candidate_raw = _deep_merge(current, patch)
            try:
                validated = OrosConfig.model_validate(candidate_raw)
            except ValidationError as exc:
                raise ConfigError(f"Invalid configuration update: {exc}") from exc

            if persist:
                if self._repository is None:
                    raise ConfigError("Cannot persist config update without a repository")
                for key, value in _flatten_patch(patch).items():
                    self._repository.set_override(key, value, updated_by=updated_by)

            self._config = validated
            bus = self._event_bus

        if bus is not None:
            bus.publish(
                Event(
                    event_type=StandardEventType.CONFIG_RELOADED,
                    source="config_manager",
                    payload={"updated_keys": sorted(_flatten_patch(patch).keys()), "persisted": persist},
                )
            )
        return validated

    def export_legacy_dict(self) -> dict[str, Any]:
        """Project validated config back into legacy config/oros.json shape."""
        cfg = self.get()
        return {
            "vault": cfg.knowledge.vault_path,
            "allowed_project_dirs": list(cfg.permissions.allowed_project_dirs),
            "allowed_shell_dirs": list(cfg.permissions.allowed_shell_dirs),
            "autonomy": cfg.autonomy.default_level.value,
            "browser_mode": cfg.communication.browser_mode,
            "browser_preferred": cfg.communication.browser_preferred,
            "capture_dir": cfg.communication.capture_dir,
            "blocked_shell_patterns": list(cfg.permissions.blocked_shell_patterns),
        }
