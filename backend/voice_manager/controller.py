"""Conservative text preparation for the selected voice and locale."""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import escape

from .config import ActiveVoiceConfig
from .registry import VoiceEntry


_PT_MARKERS = re.compile(r"\b(você|não|está|para|com|uma|obrigado|senhor)\b|[ãõçáéíóúâêô]", re.I)
_EN_MARKERS = re.compile(r"\b(the|you|with|for|please|thank|this|that)\b", re.I)
_ACRONYM = re.compile(r"\b[A-Z]{2,6}\b")
_DIGIT_WORDS = {
    "pt": ("zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove"),
    "en": ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"),
}


@dataclass(frozen=True, slots=True)
class PreparedSpeech:
    text: str
    detected_language: str | None
    language: str
    locale: str
    voice_id: str
    uses_ssml: bool


class LanguagePronunciationController:
    def detect_language(self, text: str) -> str | None:
        pt = len(_PT_MARKERS.findall(text))
        en = len(_EN_MARKERS.findall(text))
        if pt == en:
            return None
        return "pt" if pt > en else "en"

    def prepare(self, text: str, config: ActiveVoiceConfig, voice: VoiceEntry) -> PreparedSpeech:
        if not text.strip():
            raise ValueError("Text is empty")
        detected = self.detect_language(text)
        # The voice and locale are always those selected by the operator.
        clean = re.sub(r"\s+", " ", text).strip()
        for key, replacement in config.provider_parameters.items():
            if key.startswith("pronounce:") and isinstance(replacement, str):
                term = key.removeprefix("pronounce:").strip()
                if term and replacement.strip():
                    clean = re.sub(rf"\b{re.escape(term)}\b", replacement.strip(), clean, flags=re.I)
        if config.provider_parameters.get("spell_acronyms"):
            clean = _ACRONYM.sub(lambda m: " ".join(m.group()), clean)
        if config.provider_parameters.get("number_mode") == "digits":
            words = _DIGIT_WORDS.get(config.language)
            if words is not None:
                clean = re.sub(r"\d+", lambda m: " ".join(words[int(d)] for d in m.group()), clean)
        # Otherwise numbers are passed to the provider's native normalizer.
        if voice.capabilities.ssml:
            spoken = f'<speak xml:lang="{escape(config.locale)}">{escape(clean)}</speak>'
        else:
            spoken = clean
        return PreparedSpeech(spoken, detected, config.language, config.locale, config.voice_id, voice.capabilities.ssml)
