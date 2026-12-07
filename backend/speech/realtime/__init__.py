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

__all__ = [
    "AudioCaptureProtocol",
    "AudioPlaybackProtocol",
    "BoundedEventQueue",
    "ContinuousAudioCapture",
    "IncrementalTextMerger",
    "IncrementalTtsProtocol",
    "SimulatedAudioCapture",
    "StreamingAsrProtocol",
    "StreamingVad",
    "StreamingVadOutcome",
    "VoiceCancellationToken",
    "VoiceEventDispatcher",
    "VoiceProfileError",
    "VoiceProfileManager",
    "WindowedStreamingAsrEngine",
    "build_capture_command",
    "list_audio_devices",
]
