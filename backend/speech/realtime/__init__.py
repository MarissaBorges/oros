"""Realtime full-duplex voice runtime components for O.R.O.S."""

from __future__ import annotations

from .bus import VoiceEventDispatcher
from .capture import (
    ContinuousAudioCapture,
    SimulatedAudioCapture,
    build_capture_command,
    list_audio_devices,
)
from .playback import ContinuousAudioPlayback, SimulatedAudioPlayback, build_playback_command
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
from .text_chunker import IncrementalTextChunker
from .tts_engine import PiperIncrementalTtsEngine, SimulatedIncrementalTtsEngine
from .tts_pipeline import IncrementalTtsPipeline
from .turn_manager import PreparedVoiceContext, VoiceTurnManager

__all__ = [
    "AudioCaptureProtocol",
    "AudioPlaybackProtocol",
    "BoundedEventQueue",
    "ContinuousAudioCapture",
    "ContinuousAudioPlayback",
    "IncrementalTextChunker",
    "IncrementalTextMerger",
    "IncrementalTtsPipeline",
    "IncrementalTtsProtocol",
    "PiperIncrementalTtsEngine",
    "PreparedVoiceContext",
    "SimulatedAudioCapture",
    "SimulatedAudioPlayback",
    "SimulatedIncrementalTtsEngine",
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
    "build_playback_command",
    "list_audio_devices",
]
