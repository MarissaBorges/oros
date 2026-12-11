"""End-to-end voice recognition pipeline: VAD -> Whisper -> Normalization -> Correction -> Confidence Gate."""

from __future__ import annotations

import contextlib
import re
import threading
from typing import Any

from backend.config.config_manager import ConfigManager
from backend.infrastructure.models.inference_manager import InferenceManager
from backend.infrastructure.models.inference_runtime import InferenceRuntime
from backend.speech.asr.correction import (
    ConservativePostCorrector,
    SpeechVocabulary,
    load_vocabulary,
)
from backend.speech.asr.vad import VoiceActivityDetector
from backend.speech.asr.whisper import FasterWhisperEngine, SpeechVramCoordinator
from backend.speech.contracts import (
    ConfidenceGateDecision,
    SpeechSegment,
    TranscriptionResult,
)

_SENSITIVE_ACTION_RE = re.compile(
    r"\b(?:apag\w*|delet\w*|remov\w*|format\w*|reinici\w*|deslig\w*|execut\w*|instal\w*)\b",
    re.IGNORECASE,
)


class ConfidenceGate:
    """Evaluate transcription reliability and trigger confirmation when uncertain."""

    def __init__(self, config_manager: ConfigManager) -> None:
        self._config = config_manager

    def evaluate(
        self,
        text: str,
        segments: list[SpeechSegment],
    ) -> ConfidenceGateDecision:
        cfg = self._config.get().speech
        clean = (text or "").strip()
        if not clean:
            return ConfidenceGateDecision(
                accepted=True,
                requires_confirmation=False,
                confidence_score=0.0,
                reasons=["Transcrição vazia após filtragem de silêncio/alucinação."],
            )

        if not segments:
            return ConfidenceGateDecision(
                accepted=True,
                requires_confirmation=False,
                confidence_score=1.0,
                reasons=[],
            )

        avg_conf = sum(s.confidence for s in segments) / len(segments)
        min_seg_conf = min(s.confidence for s in segments)
        worst_logprob = min(s.avg_logprob for s in segments)
        highest_no_speech = max(s.no_speech_prob for s in segments)

        # Combine average confidence with weakest segment slightly weighted
        combined = round(0.75 * avg_conf + 0.25 * min_seg_conf, 4)
        threshold = float(cfg.confidence_min_score)
        sensitive = bool(_SENSITIVE_ACTION_RE.search(clean))
        if sensitive:
            threshold = min(0.85, threshold + 0.10)

        reasons: list[str] = []
        if combined < threshold:
            reasons.append(f"confiança {combined:.2f} abaixo do limiar {threshold:.2f}")
        if worst_logprob < float(cfg.confidence_min_avg_logprob):
            reasons.append(f"avg_logprob baixo ({worst_logprob:.2f})")
        if highest_no_speech > float(cfg.confidence_max_no_speech_prob):
            reasons.append(f"no_speech_prob elevado ({highest_no_speech:.2f})")

        requires_confirmation = bool(reasons)
        prompt: str | None = None
        if requires_confirmation:
            prompt = f"Você disse: \"{clean}\"? Confirme antes de prosseguir."

        return ConfidenceGateDecision(
            accepted=not requires_confirmation,
            requires_confirmation=requires_confirmation,
            confidence_score=combined,
            reasons=reasons,
            confirmation_prompt=prompt,
        )


class SpeechPipeline:
    """Modular ASR orchestrator decoupled from conversational runtime blocking."""

    def __init__(
        self,
        config_manager: ConfigManager,
        *,
        inference_runtime: InferenceRuntime | None = None,
        inference_manager: InferenceManager | None = None,
        metrics_collector: Any | None = None,
        vad: VoiceActivityDetector | None = None,
        engine: FasterWhisperEngine | None = None,
        vocabulary: SpeechVocabulary | None = None,
        post_corrector: ConservativePostCorrector | None = None,
        confidence_gate: ConfidenceGate | None = None,
        vram_coordinator: SpeechVramCoordinator | None = None,
    ) -> None:
        self._config = config_manager
        self._lock = threading.RLock()
        self._inference_manager = (
            inference_manager
            if inference_manager is not None
            else getattr(inference_runtime, "inference_manager", None)
        )
        self.metrics_collector = metrics_collector
        self.vocabulary = vocabulary or load_vocabulary(config_manager)
        self.vad = vad or VoiceActivityDetector(config_manager)
        self.vram_coordinator = vram_coordinator or SpeechVramCoordinator(
            config_manager, inference_runtime=inference_runtime
        )
        self.engine = engine or FasterWhisperEngine(
            config_manager, vram_coordinator=self.vram_coordinator
        )
        self.post_corrector = post_corrector or ConservativePostCorrector(
            self.vocabulary, conservative=config_manager.get().speech.conservative_correction
        )
        self.confidence_gate = confidence_gate or ConfidenceGate(config_manager)

    def reload_vocabulary(self) -> SpeechVocabulary:
        with self._lock:
            self.vocabulary = load_vocabulary(self._config)
            self.post_corrector = ConservativePostCorrector(
                self.vocabulary,
                conservative=self._config.get().speech.conservative_correction,
            )
            return self.vocabulary

    def unload(self) -> bool:
        return self.engine.unload()

    def unload_if_idle(self, idle_seconds: float) -> bool:
        if self._inference_manager is not None:
            st = self._inference_manager.status()
            if st.get("busy") or st.get("waiting"):
                return False
        return self.engine.unload_if_idle(idle_seconds)

    def status(self) -> dict[str, Any]:
        cfg = self._config.get().speech
        info = self.engine.active_model_info
        return {
            "default_model": cfg.default_model,
            "loaded": info["loaded"],
            "active_model": info["model_size"],
            "device": info["device"],
            "compute_type": info["compute_type"],
            "vad_enabled": cfg.vad_enabled,
            "vocabulary_terms_count": len(self.vocabulary.all_key_terms()),
            "last_vram_plan": info["last_vram_plan"],
        }

    def transcribe(
        self,
        audio_bytes: bytes,
        *,
        model_size: str | None = None,
        language: str | None = None,
        requested_device: str | None = None,
        allow_llm_unload: bool = False,
        convert_fallback: Any = None,
        initial_prompt: str | None = None,
        hotwords: str | None = None,
    ) -> TranscriptionResult:
        """Run full VAD -> Faster-Whisper -> Normalization -> Post-correction -> Confidence Gate."""
        cfg = self._config.get()
        if not audio_bytes or len(audio_bytes) < 44:
            return TranscriptionResult(
                ok=True,
                text="",
                empty=True,
                model=model_size or cfg.speech.default_model,
                language=language or cfg.speech.language,
            )

        vad_result = self.vad.analyze_wav_bytes(audio_bytes)
        if cfg.speech.vad_enabled and vad_result.pcm_analyzed and not vad_result.has_speech:
            return TranscriptionResult(
                ok=True,
                text="",
                raw_text="",
                empty=True,
                language=language or cfg.speech.language,
                model=model_size or cfg.speech.default_model,
                device=cfg.speech.device,
                compute_type=cfg.speech.compute_type,
                duration_s=round(vad_result.duration_ms / 1000.0, 2),
                confidence=0.0,
                requires_confirmation=False,
                vad=vad_result,
            )

        try:
            prompt = self.vocabulary.build_initial_prompt() if initial_prompt is None else initial_prompt
            decode_hotwords = self.vocabulary.build_hotwords() if hotwords is None else hotwords
            lease_ctx = (
                self._inference_manager.lease("whisper")
                if self._inference_manager is not None
                else contextlib.nullcontext()
            )
            with lease_ctx:
                try:
                    decoded = self.engine.transcribe_buffer(
                        audio_bytes,
                        model_size=model_size,
                        language=language,
                        initial_prompt=prompt,
                        hotwords=decode_hotwords,
                        vad_parameters=vad_result.vad_parameters,
                        vad_filter=cfg.speech.vad_enabled,
                        requested_device=requested_device,
                        allow_llm_unload=allow_llm_unload,
                    )
                except Exception:
                    if convert_fallback is None:
                        raise
                    converted = convert_fallback(audio_bytes)
                    decoded = self.engine.transcribe_buffer(
                        converted,
                        model_size=model_size,
                        language=language,
                        initial_prompt=prompt,
                        hotwords=decode_hotwords,
                        vad_parameters=vad_result.vad_parameters,
                        vad_filter=cfg.speech.vad_enabled,
                        requested_device=requested_device,
                        allow_llm_unload=allow_llm_unload,
                    )
        except Exception as exc:
            return TranscriptionResult(
                ok=False,
                text="",
                empty=True,
                language=language or cfg.speech.language,
                model=model_size or cfg.speech.default_model,
                vad=vad_result,
                error=f"Falha na transcrição local: {exc}",
            )

        raw_text = str(decoded["raw_text"])
        segments: list[SpeechSegment] = list(decoded["segments"])
        vram_plan = decoded["vram_plan"]

        correction = self.post_corrector.process(raw_text)
        final_text = correction.corrected_text
        gate = self.confidence_gate.evaluate(final_text, segments)
        if self.metrics_collector is not None and hasattr(self.metrics_collector, "record_whisper"):
            self.metrics_collector.record_whisper(
                float(decoded["processing_ms"]),
                model_name=str(decoded["model"]),
                confidence=gate.confidence_score,
                requires_confirmation=gate.requires_confirmation,
            )

        return TranscriptionResult(
            ok=True,
            text=final_text,
            raw_text=raw_text,
            empty=not bool(final_text),
            language=str(decoded["language"]),
            model=str(decoded["model"]),
            device=vram_plan.selected_device,
            compute_type=vram_plan.selected_compute_type,
            duration_s=float(decoded["duration_s"]),
            processing_ms=int(decoded["processing_ms"]),
            confidence=gate.confidence_score,
            requires_confirmation=gate.requires_confirmation,
            confirmation_prompt=gate.confirmation_prompt,
            segments=segments,
            vad=vad_result,
            correction=correction,
            gate=gate,
            vram_plan=vram_plan,
        )
