"""Model-agnostic Pydantic v2 contracts for O.R.O.S. realtime voice runtime."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import ConfigDict, Field

from .common import BaseContract, make_id, utc_now


class VoiceProfile(str, Enum):
    """Supported operational profiles for the O.R.O.S. realtime voice pipeline."""

    LOCAL = "local"
    HYBRID = "hybrid"


class VoiceSessionState(str, Enum):
    """Lifecycle and conversational states of a realtime voice session."""

    IDLE = "idle"
    LISTENING = "listening"
    RECOGNIZING = "recognizing"
    THINKING = "thinking"
    SPEAKING = "speaking"
    INTERRUPTED = "interrupted"
    ERROR = "error"
    STOPPED = "stopped"


class AsrEventType(str, Enum):
    """Canonical streaming ASR event categories."""

    SPEECH_STARTED = "speech_started"
    PARTIAL = "partial"
    FINAL = "final"
    SPEECH_ENDED = "speech_ended"
    RECOGNITION_ERROR = "recognition_error"


class TtsEventType(str, Enum):
    """Canonical incremental TTS event categories."""

    SYNTHESIS_STARTED = "synthesis_started"
    AUDIO_CHUNK = "audio_chunk"
    SYNTHESIS_COMPLETED = "synthesis_completed"
    SYNTHESIS_CANCELLED = "synthesis_cancelled"
    SYNTHESIS_ERROR = "synthesis_error"


class StreamingMode(str, Enum):
    """Honest disclosure of how an ASR/TTS/LLM provider performs streaming."""

    NATIVE_STREAMING = "native_streaming"
    WINDOWED_INCREMENTAL = "windowed_incremental"
    BATCH_ONLY = "batch_only"


class QueueDropPolicy(str, Enum):
    """Backpressure strategy for bounded realtime queues."""

    DROP_OLDEST = "drop_oldest"
    DROP_NEWEST = "drop_newest"
    BLOCK_TIMEOUT = "block_timeout"


class AudioFrame(BaseContract):
    """Single PCM audio frame flowing through capture, AEC, VAD, ASR, and playback."""

    sequence: int = Field(ge=0)
    pcm_s16le: bytes
    sample_rate: int = Field(default=16000, ge=8000, le=96000)
    channels: int = Field(default=1, ge=1, le=2)
    timestamp_ms: float = Field(ge=0.0)
    captured_at_ns: int | None = Field(default=None, ge=0, exclude=True)
    duration_ms: float = Field(gt=0.0)
    device_id: str | None = None
    is_echo_cleaned: bool = False
    rms_energy: float | None = Field(default=None, ge=0.0)


class AudioDeviceInfo(BaseContract):
    """Input or output audio device metadata."""

    device_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    direction: Literal["input", "output"]
    backend: str = Field(default="pipewire", min_length=1)
    is_default: bool = False
    supports_aec: bool = False


class AsrSegment(BaseContract):
    """Normalized ASR segment emitted in partial or final hypotheses."""

    start_s: float = Field(ge=0.0)
    end_s: float = Field(ge=0.0)
    text: str = ""
    is_final: bool = False
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    avg_logprob: float = 0.0
    no_speech_prob: float = 0.0


class AsrEvent(BaseContract):
    """Event emitted by any StreamingAsrProtocol implementation."""

    event_id: str = Field(default_factory=lambda: make_id("asr"))
    event_type: AsrEventType
    turn_id: int = Field(ge=0)
    session_id: str = Field(min_length=1)
    text: str = ""
    raw_text: str = ""
    is_final: bool = False
    language: str = Field(default="pt")
    language_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    requires_confirmation: bool = False
    confirmation_prompt: str | None = None
    segments: list[AsrSegment] = Field(default_factory=list)
    latency_ms: float = Field(default=0.0, ge=0.0)
    timestamp_ms: float = Field(default=0.0, ge=0.0)
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TtsSegmentRequest(BaseContract):
    """Incremental text segment submitted for TTS synthesis."""

    segment_id: str = Field(default_factory=lambda: make_id("ttsseg"))
    turn_id: int = Field(ge=0)
    generation_id: int = Field(ge=0)
    sequence: int = Field(ge=0)
    text: str = Field(min_length=1)
    voice: str = Field(default="")
    language: str = Field(default="pt")
    rate: str = Field(default="+2%")
    voice_config_json: str = Field(default="", repr=False)
    is_final_segment: bool = False


class TtsAudioChunk(BaseContract):
    """Synthesized PCM audio chunk ready for continuous playback."""

    event_type: TtsEventType = TtsEventType.AUDIO_CHUNK
    segment_id: str = Field(min_length=1)
    turn_id: int = Field(ge=0)
    generation_id: int = Field(ge=0)
    sequence: int = Field(ge=0)
    chunk_index: int = Field(ge=0)
    pcm_s16le: bytes = b""
    sample_rate: int = Field(default=22050, ge=8000, le=96000)
    channels: int = Field(default=1, ge=1, le=2)
    duration_ms: float = Field(default=0.0, ge=0.0)
    synthesis_ms: float = Field(default=0.0, ge=0.0)
    is_last_chunk: bool = False
    is_final_segment: bool = False
    error: str | None = None


class LlmStreamChunk(BaseContract):
    """Incremental token/text delta emitted by streaming LLM providers."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        str_strip_whitespace=False,
    )

    request_id: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    model_name: str = Field(min_length=1)
    delta: str = ""
    accumulated_text: str = ""
    done: bool = False
    finish_reason: str | None = None
    ttft_ms: float | None = Field(default=None, ge=0.0)
    latency_ms: float | None = Field(default=None, ge=0.0)
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    cached_input_tokens: int = Field(default=0, ge=0)
    tokens_per_second: float | None = Field(default=None, ge=0.0)
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    actual_cost_usd: float | None = Field(default=None, ge=0.0)
    fallback_used: bool = False


class VoiceProviderCapabilities(BaseContract):
    """Model-agnostic capability declaration for ASR or TTS engines."""

    component: Literal["asr", "tts", "llm"]
    engine_name: str = Field(min_length=1)
    streaming_mode: StreamingMode
    is_local: bool = True
    supports_cancellation: bool = True
    languages: list[str] = Field(default_factory=lambda: ["pt", "en"])
    requires_gpu: bool = False
    estimated_vram_mb: int = Field(default=0, ge=0)
    estimated_ram_mb: int = Field(default=0, ge=0)


class VoiceProfileStatus(BaseContract):
    """Active operational voice profile and fallback state."""

    configured_profile: VoiceProfile
    active_profile: VoiceProfile
    asr_provider: str
    asr_model: str
    tts_provider: str
    tts_model: str
    llm_provider: str
    llm_fallback: str
    api_key_configured: bool = False
    fallback_active: bool = False
    fallback_reason: str | None = None
    last_transition_at: datetime = Field(default_factory=utc_now)


class VoiceSessionMetricsSnapshot(BaseContract):
    """Per-session realtime queue and latency counters."""

    capture_frames: int = Field(default=0, ge=0)
    dropped_capture_frames: int = Field(default=0, ge=0)
    vad_speech_segments: int = Field(default=0, ge=0)
    asr_partials: int = Field(default=0, ge=0)
    asr_finals: int = Field(default=0, ge=0)
    llm_turns: int = Field(default=0, ge=0)
    tts_segments: int = Field(default=0, ge=0)
    barge_in_count: int = Field(default=0, ge=0)
    cancellations: int = Field(default=0, ge=0)
    provider_failures: int = Field(default=0, ge=0)
    profile_switches: int = Field(default=0, ge=0)
    last_partial_latency_ms: float | None = None
    last_final_latency_ms: float | None = None
    last_ttft_ms: float | None = None
    last_ttfa_ms: float | None = None
    last_barge_in_latency_ms: float | None = None


class VoiceSessionStatus(BaseContract):
    """Complete snapshot exposed to API, UI, and interactive diagnostics."""

    session_id: str = Field(min_length=1)
    active: bool = False
    paused: bool = False
    state: VoiceSessionState = VoiceSessionState.IDLE
    profile: VoiceProfileStatus
    turn_id: int = Field(default=0, ge=0)
    generation_id: int = Field(default=0, ge=0)
    language: str = "auto"
    detected_language: str | None = None
    mic_active: bool = False
    aec_backend: str = "software_nlms"
    partial_transcript: str = ""
    final_transcript: str = ""
    assistant_reply: str = ""
    last_error: str | None = None
    metrics: VoiceSessionMetricsSnapshot = Field(default_factory=VoiceSessionMetricsSnapshot)
    updated_at: datetime = Field(default_factory=utc_now)
