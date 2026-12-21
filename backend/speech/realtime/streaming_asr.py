"""Windowed incremental streaming ASR engine wrapping FasterWhisperEngine."""

from __future__ import annotations

import contextlib
import io
import re
import threading
import time
import wave
from typing import Any

from backend.config.config_manager import ConfigManager
from backend.contracts.voice import (
    AsrEvent,
    AsrEventType,
    AsrSegment,
    AudioFrame,
    StreamingMode,
    VoiceProviderCapabilities,
)
from backend.speech.asr.correction import ConservativePostCorrector, load_vocabulary
from backend.speech.asr.whisper import FasterWhisperEngine
from backend.speech.pipeline import ConfidenceGate

from .protocols import VoiceCancellationToken


def _pcm_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def _norm_token(word: str) -> str:
    return re.sub(r"[^\wÀ-ÿ]", "", word.casefold())


class IncrementalTextMerger:
    """Deduplicate overlapping words across sliding ASR decoding windows."""

    def __init__(self, *, max_overlap_words: int = 8) -> None:
        self._max_overlap = max(2, int(max_overlap_words))
        self._committed_words: list[str] = []

    def reset(self) -> None:
        self._committed_words.clear()

    @property
    def committed_text(self) -> str:
        return " ".join(self._committed_words).strip()

    def merge_preview(self, window_text: str) -> str:
        """Return committed text + window text without repeating boundary overlap."""
        win_words = (window_text or "").split()
        if not win_words:
            return self.committed_text
        if not self._committed_words:
            return " ".join(win_words).strip()

        overlap = self._find_overlap(self._committed_words, win_words)
        merged = [*self._committed_words, *win_words[overlap:]]
        return " ".join(merged).strip()

    def commit_window(self, window_text: str, *, keep_tail_words: int = 0) -> str:
        """Commit a finalized window prefix while optionally leaving tail words for next overlap."""
        win_words = (window_text or "").split()
        if not win_words:
            return self.committed_text
        overlap = self._find_overlap(self._committed_words, win_words) if self._committed_words else 0
        tail = max(0, int(keep_tail_words))
        if tail and len(win_words) - overlap > tail:
            to_commit = win_words[overlap : len(win_words) - tail]
        else:
            to_commit = win_words[overlap:]
        self._committed_words.extend(to_commit)
        return self.committed_text

    def _find_overlap(self, prefix_words: list[str], next_words: list[str]) -> int:
        max_k = min(self._max_overlap, len(prefix_words), len(next_words))
        for k in range(max_k, 0, -1):
            tail_norm = [_norm_token(w) for w in prefix_words[-k:]]
            head_norm = [_norm_token(w) for w in next_words[:k]]
            if tail_norm == head_norm and any(tail_norm):
                return k
        return 0


class WindowedStreamingAsrEngine:
    """StreamingAsrProtocol adapter providing windowed incremental PT-BR/EN recognition."""

    def __init__(
        self,
        config_manager: ConfigManager,
        *,
        engine: FasterWhisperEngine | None = None,
        inference_manager: Any | None = None,
        metrics_collector: Any | None = None,
    ) -> None:
        self._config = config_manager
        self._engine = engine or FasterWhisperEngine(config_manager)
        self._inference_manager = inference_manager
        self._metrics = metrics_collector
        self._vocab = load_vocabulary(config_manager)
        self._corrector = ConservativePostCorrector(
            self._vocab,
            conservative=config_manager.get().speech.conservative_correction,
        )
        self._gate = ConfidenceGate(config_manager)
        self._lock = threading.RLock()

        self._session_id = "default"
        self._turn_id = 0
        self._active = False
        self._language = "auto"
        self._cancel_token: VoiceCancellationToken | None = None
        self._sample_rate = 16000
        self._window_pcm = bytearray()
        self._bytes_since_partial = 0
        self._last_partial_decode_ms = 0.0
        self._last_partial_text = ""
        self._last_detected_lang = "pt"
        self._last_lang_prob: float | None = None
        self._merger = IncrementalTextMerger()

    def capabilities(self) -> VoiceProviderCapabilities:
        cfg = self._config.get()
        return VoiceProviderCapabilities(
            component="asr",
            engine_name=f"faster-whisper-{cfg.speech.default_model}",
            streaming_mode=StreamingMode.WINDOWED_INCREMENTAL,
            is_local=True,
            supports_cancellation=True,
            languages=["pt", "en"],
            requires_gpu=(cfg.speech.device == "cuda"),
            estimated_vram_mb=cfg.speech.vram_estimate_mb_gpu if cfg.speech.device == "cuda" else 0,
            estimated_ram_mb=1185 if cfg.speech.default_model == "small" else 525,
        )

    def start_turn(
        self,
        *,
        session_id: str,
        turn_id: int,
        language: str = "auto",
        cancel_token: VoiceCancellationToken | None = None,
    ) -> None:
        with self._lock:
            self._session_id = session_id
            self._turn_id = turn_id
            self._active = True
            self._language = (language or self._config.get().voice.asr.language or "auto").strip().lower()
            self._cancel_token = cancel_token
            self._window_pcm = bytearray()
            self._bytes_since_partial = 0
            self._last_partial_decode_ms = 0.0
            self._last_partial_text = ""
            self._last_detected_lang = "pt" if self._language == "auto" else self._language
            self._last_lang_prob = None
            self._merger.reset()

    def _evaluate_gate(self, text: str, segments: list[Any]):
        gate = self._gate.evaluate(text, segments)
        if gate.requires_confirmation and not self._config.get().voice.realtime.require_confirmation:
            gate = gate.model_copy(
                update={"requires_confirmation": False, "accepted": True, "confirmation_prompt": None}
            )
        return gate

    def _is_cancelled(self) -> bool:
        return self._cancel_token is not None and self._cancel_token.is_cancelled

    def _decode_window(self, pcm_bytes: bytes, *, is_final: bool) -> dict[str, Any]:
        cfg = self._config.get()
        model_name = cfg.speech.default_model
        if cfg.voice.asr.model not in ("auto", ""):
            model_name = cfg.voice.asr.model
        wav_bytes = _pcm_to_wav_bytes(pcm_bytes, sample_rate=self._sample_rate)
        lang_arg: str | None = None if self._language == "auto" else self._language

        cancel_ev = threading.Event()
        if self._cancel_token is not None:
            if self._cancel_token.is_cancelled:
                cancel_ev.set()
            else:
                self._cancel_token.register_callback(cancel_ev.set)

        needs_gpu_lease = self._inference_manager is not None and cfg.speech.device in ("cuda", "auto")
        lease_ctx = (
            self._inference_manager.lease("voice_asr", cancel_event=cancel_ev)
            if needs_gpu_lease
            else contextlib.nullcontext()
        )

        with lease_ctx:
            if is_final:
                decoded = self._engine.transcribe_buffer(
                    wav_bytes,
                    model_size=model_name,
                    language=lang_arg,
                    initial_prompt="Conversa em português do Brasil.",
                    hotwords=self._vocab.build_hotwords(),
                    vad_filter=False,
                )
                return decoded

            # Fast partial pass using beam_size=1 without modifying config
            model, plan, active_model = self._engine.ensure_loaded(model_size=model_name)
            import io as _io

            started = time.perf_counter()
            segs_iter, info = model.transcribe(
                _io.BytesIO(wav_bytes),
                language=lang_arg,
                beam_size=1,
                best_of=1,
                without_timestamps=False,
                temperature=0.0,
                vad_filter=False,
                condition_on_previous_text=False,
                initial_prompt="Conversa em português do Brasil.",
            )
            raw_parts = []
            segments = []
            for seg in segs_iter:
                no_speech = float(getattr(seg, "no_speech_prob", 0.0) or 0.0)
                avg_lp = float(getattr(seg, "avg_logprob", 0.0) or 0.0)
                if no_speech > 0.78 or avg_lp < -1.35:
                    continue
                txt = str(getattr(seg, "text", "") or "").strip()
                if txt:
                    raw_parts.append(txt)
                    segments.append(
                        AsrSegment(
                            start_s=max(0.0, float(getattr(seg, "start", 0.0) or 0.0)),
                            end_s=max(0.0, float(getattr(seg, "end", 0.0) or 0.0)),
                            text=txt,
                            is_final=False,
                            avg_logprob=avg_lp,
                            no_speech_prob=no_speech,
                        )
                    )
            partial_text = " ".join(raw_parts).strip()
            if self._corrector.process(partial_text).hallucination_filtered:
                partial_text = ""
            return {
                "raw_text": partial_text,
                "segments": segments,
                "language": getattr(info, "language", None) or (lang_arg or "pt"),
                "language_probability": getattr(info, "language_probability", None),
                "processing_ms": int((time.perf_counter() - started) * 1000),
                "model": active_model,
                "vram_plan": plan,
            }

    def push_frame(self, frame: AudioFrame) -> list[AsrEvent]:
        """Append an audio frame and emit a bounded-window partial event when interval elapses."""
        with self._lock:
            if not self._active or self._is_cancelled():
                return []
            self._sample_rate = frame.sample_rate
            self._window_pcm.extend(frame.pcm_s16le)
            self._bytes_since_partial += len(frame.pcm_s16le)

            cfg = self._config.get().voice.asr
            bytes_per_sec = self._sample_rate * 2
            # Adapt partial cadence to hardware decode time so CPU Whisper never thrashes back-to-back.
            effective_interval_ms = max(
                float(cfg.partial_interval_ms),
                min(2500.0, self._last_partial_decode_ms * 1.5),
            )
            partial_trigger_bytes = max(3200, int(bytes_per_sec * effective_interval_ms / 1000.0))
            max_window_bytes = int(bytes_per_sec * cfg.max_window_seconds)
            overlap_bytes = int(bytes_per_sec * cfg.window_overlap_ms / 1000.0)

            should_decode = self._bytes_since_partial >= partial_trigger_bytes and len(self._window_pcm) >= int(bytes_per_sec * 0.24)
            if not should_decode:
                return []

            pcm_snapshot = bytes(self._window_pcm)
            self._bytes_since_partial = 0
            session_id = self._session_id
            turn_id = self._turn_id
            slide_window = len(self._window_pcm) >= max_window_bytes

        if self._is_cancelled():
            return []

        try:
            decoded = self._decode_window(pcm_snapshot, is_final=False)
        except Exception as exc:
            return [
                AsrEvent(
                    event_type=AsrEventType.RECOGNITION_ERROR,
                    turn_id=turn_id,
                    session_id=session_id,
                    is_final=False,
                    error=str(exc),
                    timestamp_ms=frame.timestamp_ms,
                )
            ]

        if self._is_cancelled():
            return []

        raw_window = str(decoded.get("raw_text") or "").strip()
        detected_lang = str(decoded.get("language") or self._last_detected_lang)
        lang_prob = decoded.get("language_probability")

        latency_ms = float(decoded.get("processing_ms") or 0.0)
        with self._lock:
            self._last_partial_decode_ms = latency_ms
            if slide_window and raw_window:
                # Commit stabilized prefix and retain acoustic overlap tail to avoid phoneme clipping
                self._merger.commit_window(raw_window, keep_tail_words=2)
                keep_bytes = min(len(self._window_pcm), max(overlap_bytes, 6400))
                self._window_pcm = bytearray(self._window_pcm[-keep_bytes:])
            merged_text = self._merger.merge_preview(raw_window)
            self._last_detected_lang = detected_lang
            if lang_prob is not None:
                self._last_lang_prob = float(lang_prob)
            if not merged_text or merged_text == self._last_partial_text:
                return []
            self._last_partial_text = merged_text

        if self._metrics is not None and hasattr(self._metrics, "record_voice_event_metric"):
            self._metrics.record_voice_event_metric("asr_partial_ms", latency_ms)

        return [
            AsrEvent(
                event_type=AsrEventType.PARTIAL,
                turn_id=turn_id,
                session_id=session_id,
                text=merged_text,
                raw_text=raw_window,
                is_final=False,
                language=detected_lang,
                language_probability=round(float(lang_prob), 4) if lang_prob is not None else None,
                segments=list(decoded.get("segments") or []),
                latency_ms=latency_ms,
                timestamp_ms=frame.timestamp_ms,
            )
        ]

    def end_turn(self, *, reason: str = "speech_ended") -> list[AsrEvent]:
        """Finalize active speech turn, apply correction + confidence gate, and emit FINAL."""
        with self._lock:
            if not self._active:
                return []
            self._active = False
            session_id = self._session_id
            turn_id = self._turn_id
            pcm_tail = bytes(self._window_pcm)
            self._window_pcm.clear()
            self._bytes_since_partial = 0

        if self._is_cancelled():
            return []

        if len(pcm_tail) < int(self._sample_rate * 2 * 0.12):
            committed = self._merger.committed_text
            if not committed:
                return [
                    AsrEvent(
                        event_type=AsrEventType.SPEECH_ENDED,
                        turn_id=turn_id,
                        session_id=session_id,
                        is_final=True,
                        text="",
                        language=self._last_detected_lang,
                        metadata={"reason": reason},
                    )
                ]
            corrected = self._corrector.process(committed).corrected_text
            return [
                AsrEvent(
                    event_type=AsrEventType.FINAL,
                    turn_id=turn_id,
                    session_id=session_id,
                    text=corrected,
                    raw_text=committed,
                    is_final=True,
                    language=self._last_detected_lang,
                    language_probability=self._last_lang_prob,
                    confidence=0.85,
                ),
                AsrEvent(
                    event_type=AsrEventType.SPEECH_ENDED,
                    turn_id=turn_id,
                    session_id=session_id,
                    text=corrected,
                    is_final=True,
                    language=self._last_detected_lang,
                    metadata={"reason": reason},
                ),
            ]

        try:
            decoded = self._decode_window(pcm_tail, is_final=True)
        except Exception as exc:
            return [
                AsrEvent(
                    event_type=AsrEventType.RECOGNITION_ERROR,
                    turn_id=turn_id,
                    session_id=session_id,
                    is_final=False,
                    error=str(exc),
                )
            ]

        if self._is_cancelled():
            return []

        raw_tail = str(decoded.get("raw_text") or "").strip()
        merged_raw = self._merger.commit_window(raw_tail, keep_tail_words=0)
        correction = self._corrector.process(merged_raw)
        final_text = correction.corrected_text
        raw_segs = list(decoded.get("segments") or [])
        gate = self._evaluate_gate(final_text, raw_segs)
        asr_segments = [
            AsrSegment(
                start_s=s.start_s,
                end_s=s.end_s,
                text=s.text,
                is_final=True,
                confidence=s.confidence,
                avg_logprob=s.avg_logprob,
                no_speech_prob=s.no_speech_prob,
            )
            for s in raw_segs
        ]
        detected_lang = str(decoded.get("language") or self._last_detected_lang)
        latency_ms = float(decoded.get("processing_ms") or 0.0)
        if self._metrics is not None:
            if hasattr(self._metrics, "record_voice_event_metric"):
                self._metrics.record_voice_event_metric("asr_final_ms", latency_ms)
            if hasattr(self._metrics, "record_whisper"):
                self._metrics.record_whisper(
                    latency_ms,
                    model_name=str(decoded.get("model") or "base"),
                    confidence=gate.confidence_score,
                    requires_confirmation=gate.requires_confirmation,
                )

        return [
            AsrEvent(
                event_type=AsrEventType.FINAL,
                turn_id=turn_id,
                session_id=session_id,
                text=final_text,
                raw_text=merged_raw,
                is_final=True,
                language=detected_lang,
                language_probability=self._last_lang_prob,
                confidence=gate.confidence_score,
                requires_confirmation=gate.requires_confirmation,
                confirmation_prompt=gate.confirmation_prompt,
                segments=asr_segments,
                latency_ms=latency_ms,
                metadata={"edits": len(correction.edits), "reason": reason},
            ),
            AsrEvent(
                event_type=AsrEventType.SPEECH_ENDED,
                turn_id=turn_id,
                session_id=session_id,
                text=final_text,
                is_final=True,
                language=detected_lang,
                metadata={"reason": reason},
            ),
        ]

    def cancel(self, reason: str = "cancelled") -> None:
        with self._lock:
            self._active = False
            if self._cancel_token is not None:
                self._cancel_token.cancel(reason)
            self._window_pcm.clear()
            self._bytes_since_partial = 0
            self._merger.reset()

    def unload(self) -> bool:
        return self._engine.unload()
