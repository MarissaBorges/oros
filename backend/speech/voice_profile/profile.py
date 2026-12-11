"""Voice Profile: identidade vocal do OROS.

Representa a voz selecionada pelo usuário na aba Config. É a fonte de verdade
para qualquer síntese de fala; nenhum provedor TTS pode substituí-la
silenciosamente.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class VoiceProfile:
    voice_id: str                      # identificador da voz selecionada (fonte de verdade)
    provider: str                      # provedor TTS que oferece essa voz
    provider_voice_id: str             # ID da voz no provedor
    language: str = "pt-BR"            # idioma
    regional_variant: str = "br"       # variante regional
    speed: float = 1.0                 # velocidade (1.0 = normal)
    pitch: float = 1.0                 # pitch
    volume: float = 1.0                # volume
    processing: dict = field(default_factory=dict)  # normalização, sample rate, etc.
    pronunciation_preferences: dict = field(default_factory=dict)  # preferências de pronúncia

    def is_compatible_with(self, provider_voice_id: str, provider: str) -> bool:
        """True se o provedor oferece exatamente essa voz (não apenas similar)."""
        return (
            self.provider == provider
            and self.provider_voice_id == provider_voice_id
        )
