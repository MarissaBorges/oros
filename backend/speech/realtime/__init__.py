"""Realtime full-duplex voice runtime components for O.R.O.S."""

from __future__ import annotations

from .aec import AecTelemetry, ResidualTextEchoGuard, SoftwareEchoCanceller, probe_system_aec
from .barge_in import BargeInController, BargeInDecision
from .bus import VoiceEventDispatcher
from .capture import (
    ContinuousAudioCapture,
    SimulatedAudioCapture,
    build_capture_command,
    list_audio_devices,
)
from .interactive_session import InteractiveVoiceRunner
from .manager import VoiceRuntimeManager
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
from .session import RealtimeVoiceSession
from .streaming_asr import IncrementalTextMerger, WindowedStreamingAsrEngine
from .streaming_vad import StreamingVad, StreamingVadOutcome
from .text_chunker import IncrementalTextChunker
from .tts_engine import PiperIncrementalTtsEngine, SimulatedIncrementalTtsEngine
from .tts_pipeline import IncrementalTtsPipeline
from .turn_manager import PreparedVoiceContext, VoiceTurnManager

__all__ = [
    "AecTelemetry",
    "AudioCaptureProtocol",
    "AudioPlaybackProtocol",
    "BargeInController",
    "BargeInDecision",
    "BoundedEventQueue",
    "ContinuousAudioCapture",
    "ContinuousAudioPlayback",
    "IncrementalTextChunker",
    "IncrementalTextMerger",
    "IncrementalTtsPipeline",
    "IncrementalTtsProtocol",
    "InteractiveVoiceRunner",
    "PiperIncrementalTtsEngine",
    "PreparedVoiceContext",
    "RealtimeVoiceSession",
    "ResidualTextEchoGuard",
    "SimulatedAudioCapture",
    "SimulatedAudioPlayback",
    "SimulatedIncrementalTtsEngine",
    "SoftwareEchoCanceller",
    "StreamingAsrProtocol",
    "StreamingVad",
    "StreamingVadOutcome",
    "VoiceCancellationToken",
    "VoiceEventDispatcher",
    "VoiceProfileError",
    "VoiceProfileManager",
    "VoiceRuntimeManager",
    "VoiceTurnManager",
    "WindowedStreamingAsrEngine",
    "build_capture_command",
    "build_playback_command",
    "list_audio_devices",
    "probe_system_aec",
]
