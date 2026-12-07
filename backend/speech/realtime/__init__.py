"""Realtime full-duplex voice runtime components for O.R.O.S."""

from __future__ import annotations

from .bus import VoiceEventDispatcher
from .profile_manager import VoiceProfileError, VoiceProfileManager
from .protocols import (
    AudioCaptureProtocol,
    AudioPlaybackProtocol,
    BoundedEventQueue,
    IncrementalTtsProtocol,
    StreamingAsrProtocol,
    VoiceCancellationToken,
)

__all__ = [
    "AudioCaptureProtocol",
    "AudioPlaybackProtocol",
    "BoundedEventQueue",
    "IncrementalTtsProtocol",
    "StreamingAsrProtocol",
    "VoiceCancellationToken",
    "VoiceEventDispatcher",
    "VoiceProfileError",
    "VoiceProfileManager",
]
