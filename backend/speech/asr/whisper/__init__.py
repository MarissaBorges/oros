"""Faster-Whisper ASR engine and VRAM coordination."""

from .engine import (
    FasterWhisperEngine,
    SpeechVramCoordinator,
    default_cuda_ready,
    default_free_vram_mib,
)

__all__ = [
    "FasterWhisperEngine",
    "SpeechVramCoordinator",
    "default_cuda_ready",
    "default_free_vram_mib",
]
