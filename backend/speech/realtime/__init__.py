"""Realtime full-duplex voice runtime components for O.R.O.S."""

from __future__ import annotations

from .bus import VoiceEventDispatcher
from .capture import (
    ContinuousAudioCapture,
    SimulatedAudioCapture,
    build_capture_command,
    list_audio_devices,
)
from .profile_manager import VoiceProfileError, VoiceProfileManager
from .protocols import (
    AudioCaptureProtocol,
    AudioPlaybackProtocol,
    BoundedEventQueue,
    IncrementalTtsProtocol,
    StreamingAsrProtocol,
    VoiceCancellationToken,
)
from .streaming_asr import IncrementalTextMerger, WindowedStreamingAsrEngine
from .streaming_vad import StreamingVad, StreamingVadOutcome
from .turn_manager import PreparedVoiceContext, VoiceTurnManager

__all__ = [
    "AudioCaptureProtocol",
    "AudioPlaybackProtocol",
    "BoundedEventQueue",
    "ContinuousAudioCapture",
    "IncrementalTextMerger",
    "IncrementalTtsProtocol",
    "PreparedVoiceContext",
    "SimulatedAudioCapture",
    "StreamingAsrProtocol",
    "StreamingVad",
    "StreamingVadOutcome",
    "VoiceCancellationToken",
    "VoiceEventDispatcher",
    "VoiceProfileError",
    "VoiceProfileManager",
    "VoiceTurnManager",
    "WindowedStreamingAsrEngine",
    "build_capture_command",
    "list_audio_devices",
]
