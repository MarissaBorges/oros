"""Voice profile validation, explicit switching, and non-silent hybrid->local fallback."""

from __future__ import annotations

import os
import threading
from typing import Any, Callable

from backend.config.config_manager import ConfigManager
from backend.contracts.events import StandardEventType
from backend.contracts.voice import VoiceProfile, VoiceProfileStatus
from backend.voice_manager import get_voice_configuration_manager

from .bus import VoiceEventDispatcher


class VoiceProfileError(RuntimeError):
    """Raised when a voice profile configuration or transition is invalid."""


class VoiceProfileManager:
    """Manage Local vs Hybrid voice profiles without silent switching or secret exposure."""

    def __init__(
        self,
        config_manager: ConfigManager,
        *,
        dispatcher: VoiceEventDispatcher | None = None,
        logger: Any | None = None,
        has_api_client: bool = False,
        api_key_check: Callable[[], bool] | None = None,
    ) -> None:
        self._config = config_manager
        self._dispatcher = dispatcher
        self._logger = logger
        self._has_api_client = has_api_client
        self._api_key_check = api_key_check
        self._lock = threading.RLock()
        cfg = self._config.get().voice
        self._configured_profile = VoiceProfile(cfg.profile)
        self._active_profile = VoiceProfile(cfg.profile)
        self._fallback_active = False
        self._fallback_reason: str | None = None
        self._profile_switches = 0

    def _api_key_available(self) -> bool:
        if self._api_key_check is not None:
            return self._api_key_check()
        if self._has_api_client:
            return True
        env_name = self._config.get().voice.llm.api_key_env
        return bool(os.getenv(env_name, "").strip())

    def validate_startup(self, *, session_id: str = "voice_startup") -> VoiceProfileStatus:
        """Validate voice profile on startup; fail or explicitly degrade when hybrid lacks key."""
        cfg = self._config.get()
        vcfg = cfg.voice
        configured = VoiceProfile(vcfg.profile)
        api_ready = self._api_key_available()

        with self._lock:
            self._configured_profile = configured
            self._active_profile = configured
            self._fallback_active = False
            self._fallback_reason = None

            if configured == VoiceProfile.HYBRID:
                if cfg.system.offline_mode == "strict":
                    if vcfg.llm.fallback == "none":
                        raise VoiceProfileError(
                            "Hybrid voice profile cannot start in system.offline_mode=strict without fallback"
                        )
                    self._fallback_locked(
                        reason="system.offline_mode=strict; switched explicitly to local LLM",
                        session_id=session_id,
                    )
                elif not api_ready:
                    if vcfg.llm.fallback == "none":
                        raise VoiceProfileError(
                            f"Hybrid voice profile requires {vcfg.llm.api_key_env} when llm.fallback=none"
                        )
                    self._fallback_locked(
                        reason=f"Missing {vcfg.llm.api_key_env}; switched explicitly to local LLM",
                        session_id=session_id,
                    )

            status = self._snapshot_locked()

        if self._logger is not None:
            self._logger.info(
                "voice.profile_initialized",
                f"Voice profile active: {status.active_profile.value}",
                data={
                    "configured_profile": status.configured_profile.value,
                    "active_profile": status.active_profile.value,
                    "llm_provider": status.llm_provider,
                    "fallback_active": status.fallback_active,
                },
            )
        return status

    def _fallback_locked(self, *, reason: str, session_id: str) -> None:
        prev = self._active_profile
        self._active_profile = VoiceProfile.LOCAL
        self._fallback_active = True
        self._fallback_reason = reason
        self._profile_switches += 1
        if self._dispatcher is not None:
            self._dispatcher.publish(
                StandardEventType.VOICE_PROVIDER_FALLBACK,
                session_id=session_id,
                payload={
                    "from_profile": prev.value,
                    "to_profile": VoiceProfile.LOCAL.value,
                    "reason": reason,
                    "context_preserved": True,
                },
            )
            if prev != VoiceProfile.LOCAL:
                self._dispatcher.publish(
                    StandardEventType.VOICE_PROFILE_CHANGED,
                    session_id=session_id,
                    payload={
                        "previous": prev.value,
                        "current": VoiceProfile.LOCAL.value,
                        "reason": reason,
                        "explicit": True,
                    },
                )

    def trigger_fallback(
        self,
        *,
        reason: str,
        session_id: str,
        preserve_context: bool = True,
    ) -> VoiceProfileStatus:
        """Explicitly fall back from hybrid to local LLM while preserving context."""
        vcfg = self._config.get().voice
        if vcfg.llm.fallback == "none":
            raise VoiceProfileError(f"Fallback disabled (llm.fallback=none): {reason}")
        with self._lock:
            self._fallback_locked(reason=reason, session_id=session_id)
            snap = self._snapshot_locked()
        if self._logger is not None:
            self._logger.warning(
                "voice.provider_fallback",
                f"Explicit voice fallback to local: {reason}",
                session_id=session_id,
                data={"preserve_context": preserve_context, "reason": reason},
            )
        return snap

    def switch_profile(
        self,
        target: VoiceProfile | str,
        *,
        session_id: str = "voice_control",
        reason: str = "manual_switch",
    ) -> VoiceProfileStatus:
        """Explicitly switch between local and hybrid profiles and persist in-memory config."""
        desired = target if isinstance(target, VoiceProfile) else VoiceProfile(str(target).strip().lower())
        if desired == VoiceProfile.HYBRID:
            if self._config.get().system.offline_mode == "strict":
                raise VoiceProfileError("Cannot enable hybrid profile while system.offline_mode=strict")
            if not self._api_key_available():
                env_name = self._config.get().voice.llm.api_key_env
                raise VoiceProfileError(f"Cannot switch to hybrid profile without {env_name}")
            llm_provider = "api"
        else:
            llm_provider = (
                self._config.get().voice.llm.fallback
                if self._config.get().voice.llm.fallback in ("local", "llama_cpp")
                else "local"
            )

        self._config.update(
            {
                "voice": {
                    "profile": desired.value,
                    "llm": {"provider": llm_provider},
                }
            }
        )
        with self._lock:
            previous = self._active_profile
            self._configured_profile = desired
            self._active_profile = desired
            self._fallback_active = False
            self._fallback_reason = None
            if previous != desired:
                self._profile_switches += 1
            snap = self._snapshot_locked()

        if self._dispatcher is not None and previous != desired:
            self._dispatcher.publish(
                StandardEventType.VOICE_PROFILE_CHANGED,
                session_id=session_id,
                payload={
                    "previous": previous.value,
                    "current": desired.value,
                    "reason": reason,
                    "explicit": True,
                },
            )
        if self._logger is not None:
            self._logger.info(
                "voice.profile_changed",
                f"Voice profile switched from {previous.value} to {desired.value}",
                session_id=session_id,
                data={"previous": previous.value, "current": desired.value, "reason": reason},
            )
        return snap

    def _snapshot_locked(self) -> VoiceProfileStatus:
        cfg = self._config.get()
        vcfg = cfg.voice
        active_tts = get_voice_configuration_manager().get()
        active_llm = (
            "api"
            if self._active_profile == VoiceProfile.HYBRID
            else (vcfg.llm.fallback if vcfg.llm.fallback != "none" else "local")
        )
        asr_model = cfg.speech.default_model if vcfg.asr.model == "auto" else vcfg.asr.model
        return VoiceProfileStatus(
            configured_profile=self._configured_profile,
            active_profile=self._active_profile,
            asr_provider=vcfg.asr.provider,
            asr_model=asr_model,
            tts_provider=active_tts.provider_id,
            tts_model=active_tts.voice_id,
            llm_provider=active_llm,
            llm_fallback=vcfg.llm.fallback,
            api_key_configured=self._api_key_available(),
            fallback_active=self._fallback_active,
            fallback_reason=self._fallback_reason,
        )

    def status(self) -> VoiceProfileStatus:
        with self._lock:
            return self._snapshot_locked()

    @property
    def profile_switches(self) -> int:
        with self._lock:
            return self._profile_switches
