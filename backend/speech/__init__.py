"""Modular voice and ASR pipeline package for O.R.O.S. (OROS-F27)."""

from .asr.correction import (
    ConservativePostCorrector,
    SpeechVocabulary,
    load_vocabulary,
    normalize_spoken_tech_text,
    reassemble_spelled_sequences,
)
from .asr.vad import VoiceActivityDetector
from .asr.whisper import FasterWhisperEngine, SpeechVramCoordinator
from .contracts import (
    ConfidenceGateDecision,
    CorrectionEdit,
    PostCorrectionResult,
    SpeechSegment,
    SpeechVramPlan,
    TranscriptionResult,
    VadResult,
    VadSegment,
)
from .metrics import (
    compute_cer,
    compute_incorrect_correction_rate,
    compute_key_term_recall,
    compute_wer,
    normalize_for_asr_eval,
)
from .pipeline import ConfidenceGate, SpeechPipeline

__all__ = [
    "ConfidenceGate",
    "ConfidenceGateDecision",
    "ConservativePostCorrector",
    "CorrectionEdit",
    "FasterWhisperEngine",
    "PostCorrectionResult",
    "SpeechPipeline",
    "SpeechSegment",
    "SpeechVocabulary",
    "SpeechVramCoordinator",
    "SpeechVramPlan",
    "TranscriptionResult",
    "VadResult",
    "VadSegment",
    "VoiceActivityDetector",
    "compute_cer",
    "compute_incorrect_correction_rate",
    "compute_key_term_recall",
    "compute_wer",
    "load_vocabulary",
    "normalize_for_asr_eval",
    "normalize_spoken_tech_text",
    "reassemble_spelled_sequences",
]
