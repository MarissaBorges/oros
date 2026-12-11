"""STT Router: roteamento independente de reconhecimento de fala.

Não depende da disponibilidade do LLM. Suporta provedores cloud (ex. Groq Whisper)
e STT local (reaproveitando faster-whisper / nemotron já existentes em
backend/speech/asr/). Preserva sessões, segmentação, timestamps, VAD, PT-BR.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol


@dataclass
class STTSegment:
    text: str
    start_ms: int
    end_ms: int
    language: str = "pt"
    confidence: float = 1.0
    is_partial: bool = False


@dataclass
class STTResult:
    segments: list[STTSegment]
    provider: str
    model: str
    language: str = "pt"


class STTProvider(Protocol):  # type: ignore[misc]
    """Contrato simples para um provedor de STT."""

    provider_id: str

    def transcribe(self, audio_pcm: bytes, *, language: str = "pt") -> STTResult: ...


class STTRouter:
    """Escolhe entre provedor cloud e local, com fallback local.

    Uma falha no STT cloud não encerra a sessão de voz: o router continua com o
    STT local.
    """

    def __init__(self, *, preferred: str = "local") -> None:
        self._providers: dict[str, STTProvider] = {}
        self._preferred = preferred
        self._unavailable: set[str] = set()

    def register(self, provider: STTProvider) -> None:
        self._providers[provider.provider_id] = provider

    def set_unavailable(self, provider_id: str) -> None:
        self._unavailable.add(provider_id)

    def set_available(self, provider_id: str) -> None:
        self._unavailable.discard(provider_id)

    def transcribe(
        self, audio_pcm: bytes, *, language: str = "pt", prefer: Optional[str] = None
    ) -> STTResult:
        prefer = prefer or self._preferred
        candidates = [prefer] + [p for p in self._providers if p != prefer]
        last_error: Optional[str] = None

        for provider_id in candidates:
            if provider_id in self._unavailable:
                continue
            provider = self._providers.get(provider_id)
            if provider is None:
                continue
            try:
                return provider.transcribe(audio_pcm, language=language)
            except Exception as exc:  # provedor caiu → tenta o próximo
                last_error = str(exc)
                self.set_unavailable(provider_id)

        # Nenhum provedor disponível: devolve resultado vazio sem encerrar a sessão.
        return STTResult(segments=[], provider="none", model="none", language=language)
