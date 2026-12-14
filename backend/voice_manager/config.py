"""The persisted, process-shared source of truth for the selected TTS voice."""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


ROOT = Path(__file__).resolve().parents[2]
ACTIVE_VOICE_CONFIG_FILE = ROOT / "data" / "active_voice_config.json"
LEGACY_VOICE_SETTINGS_FILE = ROOT / "data" / "voice-settings.json"
DEFAULT_VOICE = "en-AU-WilliamMultilingualNeural"
_RATE_RE = re.compile(r"^([+-]?\d+)%$")


def _voice_provider(voice_id: str) -> str:
    if voice_id.startswith("piper:"):
        return "piper"
    if voice_id.startswith("elevenlabs:"):
        return "elevenlabs"
    if voice_id.startswith("simulated:"):
        return "simulated"
    return "edge"


def _voice_locale(voice_id: str) -> str:
    if voice_id.startswith("piper:"):
        match = re.match(r"^piper:([a-z]{2})_([A-Z]{2})-", voice_id)
        return f"{match.group(1)}-{match.group(2)}" if match else "pt-BR"
    match = re.match(r"^([a-z]{2})-([A-Z]{2})-", voice_id)
    return f"{match.group(1)}-{match.group(2)}" if match else "pt-BR"


class ActiveVoiceConfig(BaseModel):
    """A validated voice selection. Persisted JSON contains these ten fields only."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    provider_id: str = Field(min_length=1)
    voice_id: str = Field(min_length=1)
    language: str = Field(pattern=r"^[a-z]{2,3}$")
    locale: str = Field(pattern=r"^[a-z]{2,3}-[A-Z]{2}$")
    speech_rate: float = Field(ge=0.5, le=2.0)
    pitch: float = Field(ge=-100.0, le=100.0)
    volume: float = Field(ge=0.0, le=2.0)
    stability_enabled: bool
    audio_profile: str = Field(min_length=1)
    provider_parameters: dict[str, str | int | float | bool]

    @field_validator("provider_parameters")
    @classmethod
    def _reject_secrets(cls, value: dict[str, str | int | float | bool]) -> dict[str, str | int | float | bool]:
        if any(re.search(r"(secret|token|api.?key|password|credential)", key, re.I) for key in value):
            raise ValueError("provider_parameters cannot contain credentials")
        return value

    @model_validator(mode="after")
    def _validate_identity(self) -> "ActiveVoiceConfig":
        if self.provider_id != _voice_provider(self.voice_id):
            raise ValueError("provider_id must match voice_id")
        if self.locale.split("-", 1)[0] != self.language:
            raise ValueError("language must match locale")
        return self

    @property
    def rate_percent(self) -> str:
        """Rate accepted by the existing Edge and Piper engines."""
        delta = round((self.speech_rate - 1.0) * 100)
        return f"{delta:+d}%"


@dataclass(frozen=True, slots=True)
class VoiceConfigSnapshot:
    """An immutable serialized selection bound to one synthesis execution."""

    execution_id: str
    revision: int
    _config_json: str

    @property
    def config(self) -> ActiveVoiceConfig:
        # A fresh model prevents mutations of nested provider_parameters from
        # changing the stored snapshot.
        return ActiveVoiceConfig.model_validate_json(self._config_json)


def _default_config(**updates: Any) -> ActiveVoiceConfig:
    values = {
        "provider_id": "edge", "voice_id": DEFAULT_VOICE,
        "language": "en", "locale": "en-AU", "speech_rate": 1.02,
        "pitch": 0.0, "volume": 1.0, "stability_enabled": True,
        "audio_profile": "default", "provider_parameters": {},
    }
    return ActiveVoiceConfig.model_validate({**values, **updates})


class VoiceConfigurationManager:
    """Read, validate and atomically persist the active voice selection."""

    def __init__(
        self,
        path: Path = ACTIVE_VOICE_CONFIG_FILE,
        *,
        legacy_path: Path | None = LEGACY_VOICE_SETTINGS_FILE,
    ) -> None:
        self._path = Path(path)
        self._legacy_path = Path(legacy_path) if legacy_path is not None else None
        self._lock = threading.RLock()
        self._config: ActiveVoiceConfig | None = None
        self._fingerprint: tuple[int, int] | None = None
        self._revision = 0
        self._listeners: list[Callable[[ActiveVoiceConfig], None]] = []

    @property
    def revision(self) -> int:
        with self._lock:
            self._refresh()
            return self._revision

    def get(self) -> ActiveVoiceConfig:
        with self._lock:
            self._refresh()
            assert self._config is not None
            return ActiveVoiceConfig.model_validate_json(self._config.model_dump_json())

    def update(self, updates: dict[str, Any] | ActiveVoiceConfig) -> ActiveVoiceConfig:
        """Validate the entire next state before replacing the persisted file."""
        with self._lock:
            self._refresh()
            assert self._config is not None
            patch = updates.model_dump() if isinstance(updates, ActiveVoiceConfig) else dict(updates)
            current = self._config.model_dump()
            candidate = ActiveVoiceConfig.model_validate({**current, **patch})
            if candidate != self._config:
                self._write(candidate)
                self._config = candidate
                self._fingerprint = self._stat_fingerprint()
                self._revision += 1
                self._notify(candidate)
            return self.get()

    def update_selection(
        self, *, voice_id: str | None = None, rate: str | None = None,
        validate_capabilities: bool = False,
    ) -> ActiveVoiceConfig:
        """Translate the existing UI's voice/rate fields into the central config."""
        patch: dict[str, Any] = {}
        if voice_id is not None:
            voice = voice_id.strip()
            if not voice:
                raise ValueError("voice_id is empty")
            provider = _voice_provider(voice)
            locale = _voice_locale(voice) if provider in {"edge", "piper"} else self.get().locale
            patch.update(provider_id=provider, voice_id=voice, locale=locale,
                         language=locale.split("-", 1)[0])
            if provider != self.get().provider_id:
                patch.update(pitch=0.0, volume=1.0, provider_parameters={})
                if provider == "elevenlabs":
                    patch["speech_rate"] = 1.0
        if rate is not None:
            match = _RATE_RE.fullmatch(rate.strip())
            if not match:
                raise ValueError("rate must be a signed percentage, such as +2%")
            patch["speech_rate"] = 1.0 + int(match.group(1)) / 100.0
        if validate_capabilities:
            from .orchestrator import get_voice_manager

            candidate = ActiveVoiceConfig.model_validate({**self.get().model_dump(), **patch})
            manager = get_voice_manager()
            adapter = manager.adapters.get(candidate.provider_id)
            if adapter is None:
                raise ValueError(f"Provider unavailable: {candidate.provider_id}")
            adapter.validate_config(candidate, manager.registry)
        return self.update(patch)

    def snapshot(self, execution_id: str) -> VoiceConfigSnapshot:
        if not execution_id.strip():
            raise ValueError("execution_id is required")
        with self._lock:
            self._refresh()
            assert self._config is not None
            return VoiceConfigSnapshot(execution_id, self._revision, self._config.model_dump_json())

    def invalidate(self) -> None:
        """Force a disk refresh at the next read (for external writers)."""
        with self._lock:
            self._fingerprint = None

    def register_listener(self, listener: Callable[[ActiveVoiceConfig], None]) -> Callable[[], None]:
        """Notify in-process consumers so they can drop derived voice caches."""
        with self._lock:
            self._listeners.append(listener)

        def unregister() -> None:
            with self._lock:
                if listener in self._listeners:
                    self._listeners.remove(listener)

        return unregister

    def _stat_fingerprint(self) -> tuple[int, int] | None:
        try:
            stat = self._path.stat()
            return stat.st_mtime_ns, stat.st_size
        except FileNotFoundError:
            return None

    def _refresh(self) -> None:
        fingerprint = self._stat_fingerprint()
        if self._config is not None and fingerprint == self._fingerprint:
            return
        if fingerprint is None:
            config = self._initial_config()
            self._write(config)
            fingerprint = self._stat_fingerprint()
        else:
            config = ActiveVoiceConfig.model_validate_json(self._path.read_text(encoding="utf-8"))
        changed = config != self._config
        self._config = config
        self._fingerprint = fingerprint
        if changed:
            self._revision += 1
            self._notify(config)

    def _initial_config(self) -> ActiveVoiceConfig:
        if self._legacy_path is None or not self._legacy_path.is_file():
            return _default_config()
        try:
            legacy = json.loads(self._legacy_path.read_text(encoding="utf-8"))
            voice = str(legacy.get("voice") or DEFAULT_VOICE).strip()
            locale = _voice_locale(voice)
            rate_match = _RATE_RE.fullmatch(str(legacy.get("rate") or "+2%"))
            rate = 1.0 + int(rate_match.group(1)) / 100 if rate_match else 1.02
            return _default_config(
                provider_id=_voice_provider(voice), voice_id=voice,
                language=locale.split("-", 1)[0], locale=locale,
                speech_rate=rate,
            )
        except (OSError, ValueError, TypeError, AttributeError):
            return _default_config()

    def _write(self, config: ActiveVoiceConfig) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=f".{self._path.name}.", dir=self._path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(config.model_dump_json(indent=2) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self._path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def _notify(self, config: ActiveVoiceConfig) -> None:
        for listener in tuple(self._listeners):
            try:
                listener(ActiveVoiceConfig.model_validate_json(config.model_dump_json()))
            except Exception:
                # A cache observer cannot prevent an already validated update.
                pass


@lru_cache(maxsize=1)
def get_voice_configuration_manager() -> VoiceConfigurationManager:
    """Return the process-wide manager used by synthesis entry points."""
    return VoiceConfigurationManager()
