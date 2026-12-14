"""Voice catalog and the capabilities implemented by OROS adapters."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import ActiveVoiceConfig, ROOT


@dataclass(frozen=True, slots=True)
class VoiceCapabilities:
    ssml: bool = False
    streaming: bool = False
    pitch: bool = False
    rate: bool = False
    volume: bool = False
    cancellation: bool = False


@dataclass(frozen=True, slots=True)
class VoiceEntry:
    voice_id: str
    provider_id: str
    label: str
    locales: tuple[str, ...]
    capabilities: VoiceCapabilities
    configured: bool = True

    @property
    def languages(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(locale.split("-", 1)[0] for locale in self.locales))


_EDGE_IDS = (
    "en-AU-WilliamMultilingualNeural", "pt-BR-AntonioNeural",
    "pt-BR-ThalitaMultilingualNeural", "en-US-AndrewMultilingualNeural",
    "en-US-BrianMultilingualNeural", "fr-FR-RemyMultilingualNeural",
    "en-US-AvaMultilingualNeural", "en-US-EmmaMultilingualNeural",
    "pt-BR-FranciscaNeural",
)
_ELEVEN_IDS = (
    "elevenlabs:JBFqnCBsd6RMkjVDRZzb",
    "elevenlabs:pNInz6obpgDQGcFmaJgB",
    "elevenlabs:EXAVITQu4vr4xnSDxMaL",
)


class VoiceRegistry:
    """A small catalog; Piper availability is discovered from installed ONNX files."""

    def __init__(self, *, voices_dir: Path = ROOT / "data" / "voices") -> None:
        self.voices_dir = Path(voices_dir)
        self._custom: dict[str, VoiceEntry] = {}

    def register(self, entry: VoiceEntry) -> None:
        self._custom[entry.voice_id] = entry

    def get(self, voice_id: str) -> VoiceEntry | None:
        if voice_id in self._custom:
            return self._custom[voice_id]
        if voice_id in _EDGE_IDS:
            locale = "-".join(voice_id.split("-", 2)[:2])
            return VoiceEntry(voice_id, "edge", voice_id, (locale,), VoiceCapabilities(streaming=True, rate=True, cancellation=True))
        if voice_id.startswith("piper:"):
            stem = voice_id.split(":", 1)[1]
            model = self.voices_dir / f"{stem}.onnx"
            if model.is_file() and model.resolve().parent == self.voices_dir.resolve():
                locale = stem[:5].replace("_", "-")
                return VoiceEntry(voice_id, "piper", stem, (locale,), VoiceCapabilities(rate=True))
        if voice_id in _ELEVEN_IDS:
            # Multilingual model support is not a guarantee of pronunciation
            # for each language; the selected locale is supplied by config.
            return VoiceEntry(voice_id, "elevenlabs", voice_id, (), VoiceCapabilities())
        if voice_id.startswith("simulated:"):
            return VoiceEntry(voice_id, "simulated", voice_id, ("pt-BR", "en-US"), VoiceCapabilities(streaming=True, rate=True, cancellation=True))
        return None

    def list_voices(self) -> list[VoiceEntry]:
        entries = [self.get(voice_id) for voice_id in _EDGE_IDS]
        entries += [self.get(f"piper:{p.stem}") for p in sorted(self.voices_dir.glob("*.onnx"))]
        entries += [self.get(voice_id) for voice_id in _ELEVEN_IDS]
        entries += list(self._custom.values())
        return [entry for entry in entries if entry is not None]

    def validate(self, config: ActiveVoiceConfig) -> VoiceEntry:
        entry = self.get(config.voice_id)
        if entry is None or entry.provider_id != config.provider_id:
            raise ValueError(f"Voice unavailable: {config.voice_id}")
        if entry.locales and config.locale not in entry.locales:
            raise ValueError(f"Locale {config.locale} is unavailable for {config.voice_id}")
        return entry
