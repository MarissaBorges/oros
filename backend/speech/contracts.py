"""Typed Pydantic v2 contracts for the modular O.R.O.S. voice pipeline (OROS-F27)."""

from __future__ import annotations

from pydantic import Field

from backend.contracts.common import BaseContract


class VadSegment(BaseContract):
    """Detected speech interval within an analyzed audio buffer."""

    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    rms_energy: float = Field(ge=0.0)
    peak_energy: float = Field(ge=0.0)
    zcr: float = Field(ge=0.0, le=1.0)


class VadResult(BaseContract):
    """Outcome of pre-ASR Voice Activity Detection."""

    has_speech: bool
    pcm_analyzed: bool = True
    sample_rate: int = 16000
    duration_ms: int = 0
    speech_duration_ms: int = 0
    speech_ratio: float = 0.0
    rms_energy: float = 0.0
    segments: list[VadSegment] = Field(default_factory=list)
    vad_parameters: dict[str, float | int] = Field(default_factory=dict)
    rejected_reason: str | None = None


class SpeechSegment(BaseContract):
    """Single ASR segment enriched with log-probability and confidence telemetry."""

    start_s: float = Field(ge=0.0)
    end_s: float = Field(ge=0.0)
    text: str = ""
    avg_logprob: float = 0.0
    no_speech_prob: float = 0.0
    compression_ratio: float = 1.0
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class CorrectionEdit(BaseContract):
    """Auditable phonetic or normalization substitution applied post-transcription."""

    original: str
    replacement: str
    rule: str


class PostCorrectionResult(BaseContract):
    """Result of conservative post-transcription normalization and alias replacement."""

    raw_text: str
    normalized_text: str
    corrected_text: str
    edits: list[CorrectionEdit] = Field(default_factory=list)
    hallucination_filtered: bool = False
    conservative_guard_triggered: bool = False


class ConfidenceGateDecision(BaseContract):
    """Decision on whether a transcript can auto-proceed or needs confirmation."""

    accepted: bool
    requires_confirmation: bool
    confidence_score: float = Field(ge=0.0, le=1.0)
    reasons: list[str] = Field(default_factory=list)
    confirmation_prompt: str | None = None


class SpeechVramPlan(BaseContract):
    """Resource coordination plan aligning Whisper execution with LLM VRAM reserve."""

    selected_device: str
    selected_compute_type: str
    estimated_vram_mb: int = Field(ge=0)
    free_vram_mb: int = Field(ge=0)
    llm_active_model: str | None = None
    llm_unloaded: bool = False
    reason: str = ""


class TranscriptionResult(BaseContract):
    """Full structured output produced by SpeechPipeline."""

    ok: bool
    text: str = ""
    raw_text: str = ""
    empty: bool = False
    language: str = "pt"
    model: str = "small"
    device: str = "cpu"
    compute_type: str = "int8"
    duration_s: float = 0.0
    processing_ms: int = 0
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    requires_confirmation: bool = False
    confirmation_prompt: str | None = None
    segments: list[SpeechSegment] = Field(default_factory=list)
    vad: VadResult | None = None
    correction: PostCorrectionResult | None = None
    gate: ConfidenceGateDecision | None = None
    vram_plan: SpeechVramPlan | None = None
    error: str | None = None
