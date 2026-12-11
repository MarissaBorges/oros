"""TTS Router: roteamento de síntese de fala respeitando o Voice Profile.

O roteador escolhe um provedor compatível com o Voice Profile ativo. Se nenhum
provedor for compatível, informa indisponibilidade SEM substituir silenciosamente
a voz do usuário.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol

from backend.speech.voice_profile.profile import VoiceProfile


@dataclass
class TTSResult:
    audio: bytes
    provider: str
    voice_id: str
    sample_rate: int = 16000


class TTSProvider(Protocol):  # type: ignore[misc]
    """Contrato simples para um provedor de TTS."""

    provider_id: str

    def synthesize(
        self,
        text: str,
        *,
        voice_id: str,
        language: str,
        speed: float,
        pitch: float,
        volume: float,
    ) -> TTSResult: ...


class TTSRouter:
    """Escolhe um provedor TTS compatível com o Voice Profile ativo.

    Regra obrigatória: nunca substituir silenciosamente a voz selecionada.
    """

    def __init__(self) -> None:
        self._providers: dict[str, TTSProvider] = {}
        self._unavailable: set[str] = set()
        self._profile: Optional[VoiceProfile] = None

    def register(self, provider: TTSProvider) -> None:
        self._providers[provider.provider_id] = provider

    def set_profile(self, profile: VoiceProfile) -> None:
        self._profile = profile

    def set_unavailable(self, provider_id: str) -> None:
        self._unavailable.add(provider_id)

    def set_available(self, provider_id: str) -> None:
        self._unavailable.discard(provider_id)

    def synthesize(
        self,
        text: str,
        *,
        prefer_provider: Optional[str] = None,
    ) -> TTSResult:
        if self._profile is None:
            raise RuntimeError("Nenhum Voice Profile configurado. Selecione a voz em Config.")

        # Candidatos: provedor preferido primeiro, depois os que são compatíveis com o profile.
        candidates: list[str] = []
        if prefer_provider and prefer_provider in self._providers:
            candidates.append(prefer_provider)
        for pid in self._providers:
            if pid not in candidates and self._compatible(pid):
                candidates.append(pid)

        last_error: Optional[str] = None
        for provider_id in candidates:
            if provider_id in self._unavailable:
                continue
            provider = self._providers[provider_id]
            try:
                return provider.synthesize(
                    text,
                    voice_id=self._profile.provider_voice_id,
                    language=self._profile.language,
                    speed=self._profile.speed,
                    pitch=self._profile.pitch,
                    volume=self._profile.volume,
                )
            except Exception as exc:  # provedor falhou → tenta o próximo compatível
                last_error = str(exc)
                self.set_unavailable(provider_id)

        # Nenhum provedor compatível disponível: informa indisponibilidade,
        # NÃO substitui silenciosamente a voz.
        raise RuntimeError(
            f"Nenhum provedor TTS compatível com a voz '{self._profile.voice_id}' "
            f"({self._profile.provider_voice_id}) está disponível. "
            f"Último erro: {last_error or 'sem provedores compatíveis'}"
        )

    def _compatible(self, provider_id: str) -> bool:
        if self._profile is None:
            return False
        provider = self._providers.get(provider_id)
        if provider is None:
            return False
        return self._profile.is_compatible_with(
            self._profile.provider_voice_id, provider_id
        )
