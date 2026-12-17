"""Full-duplex RealtimeVoiceSession orchestrator with generation fencing and barge-in."""

from __future__ import annotations

import threading
import time
from typing import Any

from backend.config.config_manager import ConfigManager
from backend.contracts.common import make_id, utc_now
from backend.contracts.events import StandardEventType
from backend.contracts.voice import (
    AsrEvent,
    AsrEventType,
    AudioFrame,
    VoiceSessionMetricsSnapshot,
    VoiceSessionState,
    VoiceSessionStatus,
)
from backend.voice import set_ui_voice_active
from backend.voice_manager import get_voice_configuration_manager

from .aec import ResidualTextEchoGuard, SoftwareEchoCanceller, probe_system_aec
from .barge_in import BargeInController
from .bus import VoiceEventDispatcher
from .capture import SimulatedAudioCapture
from .profile_manager import VoiceProfileManager
from .protocols import (
    AudioCaptureProtocol,
    AudioPlaybackProtocol,
    StreamingAsrProtocol,
    VoiceCancellationToken,
)
from .streaming_vad import StreamingVad
from .tts_pipeline import IncrementalTtsPipeline
from .turn_manager import VoiceTurnManager
from .turn_timeline import VoiceTurnTimeline


class RealtimeVoiceSession:
    """Full-duplex continuous voice session tying capture, AEC, VAD, ASR, LLM, and TTS."""

    def __init__(
        self,
        config_manager: ConfigManager,
        *,
        capture: AudioCaptureProtocol,
        asr: StreamingAsrProtocol,
        turn_manager: VoiceTurnManager,
        tts_pipeline: IncrementalTtsPipeline,
        playback: AudioPlaybackProtocol,
        profile_manager: VoiceProfileManager,
        dispatcher: VoiceEventDispatcher | None = None,
        metrics_collector: Any | None = None,
        aec: SoftwareEchoCanceller | None = None,
        barge_in: BargeInController | None = None,
        vad: StreamingVad | None = None,
        echo_guard: ResidualTextEchoGuard | None = None,
        session_id: str | None = None,
        turn_timeline: VoiceTurnTimeline | None = None,
    ) -> None:
        self._config = config_manager
        self.session_id = session_id or make_id("vsess")
        self._capture = capture
        self._asr = asr
        self._turn_manager = turn_manager
        self._tts_pipeline = tts_pipeline
        self._playback = playback
        self._profile_manager = profile_manager
        self._dispatcher = dispatcher
        self._metrics_collector = metrics_collector
        self._turn_timeline = turn_timeline
        cfg_audio = config_manager.get().voice.audio
        self._aec = aec or SoftwareEchoCanceller(
            filter_length=cfg_audio.aec_filter_length,
            step_size=cfg_audio.aec_step_size,
            enabled=cfg_audio.aec_enabled,
        )
        self._barge_in = barge_in or BargeInController(config_manager, frame_ms=cfg_audio.frame_ms)
        self._vad = vad or StreamingVad(config_manager, frame_ms=cfg_audio.frame_ms)
        self._echo_guard = echo_guard or ResidualTextEchoGuard()
        self._aec_probe = probe_system_aec()

        self._lock = threading.RLock()
        self._state = VoiceSessionState.IDLE
        self._active = False
        self._paused = False
        self._turn_id = 0
        self._generation_id = 0
        self._language = config_manager.get().voice.asr.language
        self._detected_language: str | None = None
        self._partial_transcript = ""
        self._final_transcript = ""
        self._assistant_reply = ""
        self._last_error: str | None = None
        self._active_token: VoiceCancellationToken | None = None
        self._stop_event = threading.Event()
        self._loop_thread: threading.Thread | None = None
        self._response_thread: threading.Thread | None = None
        self._turn_done_event = threading.Event()
        self._turn_done_event.set()
        self._metrics = VoiceSessionMetricsSnapshot()
        self._last_audio_level_emit_at = 0.0
        self._last_ui_lock_at = 0.0

    def _sync_ui_voice_lock(self, active: bool, *, force: bool = False) -> None:
        if isinstance(self._capture, SimulatedAudioCapture):
            return
        now = time.monotonic()
        if active and not force and (now - self._last_ui_lock_at) < 6.0:
            return
        try:
            set_ui_voice_active(active, ttl_seconds=18.0, source="realtime")
        except Exception:
            pass
        self._last_ui_lock_at = now if active else 0.0

    def _set_state(self, new_state: VoiceSessionState, *, reason: str = "") -> None:
        with self._lock:
            prev = self._state
            if prev == new_state:
                return
            self._state = new_state
        if self._dispatcher is not None:
            self._dispatcher.publish(
                StandardEventType.VOICE_STATE_CHANGED,
                session_id=self.session_id,
                payload={
                    "previous": prev.value,
                    "state": new_state.value,
                    "reason": reason,
                    "turn_id": self._turn_id,
                    "generation_id": self._generation_id,
                },
            )

    def start(
        self,
        *,
        input_device: str | None = None,
        output_device: str | None = None,
        language: str | None = None,
    ) -> VoiceSessionStatus:
        with self._lock:
            if self._active:
                return self.status()
            self._profile_manager.validate_startup(session_id=self.session_id)
            if language:
                self._language = language.strip().lower()
            self._stop_event.clear()
            self._paused = False
            self._last_error = None
            self._vad.reset()
            self._aec.reset()
            self._barge_in.reset()
            self._tts_pipeline.start()
            self._capture.start(device_id=input_device or self._config.get().voice.audio.input_device)
            if hasattr(self._playback, "start"):
                self._playback.start(device_id=output_device or self._config.get().voice.audio.output_device)
            self._active = True
            self._sync_ui_voice_lock(True, force=True)
            self._set_state(VoiceSessionState.LISTENING, reason="session_started")
            self._loop_thread = threading.Thread(
                target=self._capture_loop,
                name=f"oros-voice-session-{self.session_id[-6:]}",
                daemon=True,
            )
            self._loop_thread.start()

        if self._dispatcher is not None:
            self._dispatcher.publish(
                StandardEventType.VOICE_SESSION_STARTED,
                session_id=self.session_id,
                payload={
                    "profile": self._profile_manager.status().active_profile.value,
                    "language": self._language,
                },
            )
        return self.status()

    def pause(self) -> VoiceSessionStatus:
        with self._lock:
            self._paused = True
        self._sync_ui_voice_lock(False, force=True)
        self.interrupt(reason="session_paused", resume_listening=False)
        self._set_state(VoiceSessionState.IDLE, reason="paused")
        return self.status()

    def resume(self) -> VoiceSessionStatus:
        with self._lock:
            if not self._active:
                return self.start()
            self._paused = False
            self._vad.reset()
            self._barge_in.reset()
        self._sync_ui_voice_lock(True, force=True)
        self._set_state(VoiceSessionState.LISTENING, reason="resumed")
        return self.status()

    def stop(self) -> VoiceSessionStatus:
        with self._lock:
            if not self._active and self._state == VoiceSessionState.STOPPED:
                return self.status()
            self._stop_event.set()
            self._active = False
            self._generation_id += 1
            if self._turn_timeline is not None and self._turn_id:
                self._turn_timeline.finish(self.session_id, self._turn_id, self._generation_id, "cancelled")
            if self._active_token is not None:
                self._active_token.cancel("session_stopped")
                self._metrics = self._metrics.model_copy(
                    update={"cancellations": self._metrics.cancellations + 1}
                )
            self._asr.cancel("session_stopped")
            self._tts_pipeline.cancel(new_generation_id=self._generation_id)
            loop_t = self._loop_thread
            resp_t = self._response_thread
            self._loop_thread = None
            self._response_thread = None

        self._capture.stop()
        if loop_t is not None and loop_t.is_alive():
            loop_t.join(timeout=1.5)
        if resp_t is not None and resp_t.is_alive():
            resp_t.join(timeout=1.5)
        self._tts_pipeline.stop()
        self._sync_ui_voice_lock(False, force=True)
        self._set_state(VoiceSessionState.STOPPED, reason="session_stopped")
        if self._dispatcher is not None:
            self._dispatcher.publish(
                StandardEventType.VOICE_SESSION_STOPPED,
                session_id=self.session_id,
                payload={"turn_id": self._turn_id},
            )
        return self.status()

    def interrupt(
        self,
        *,
        reason: str = "barge_in",
        resume_listening: bool = True,
    ) -> float:
        """Immediately halt active playback, TTS, and LLM generation while preserving context."""
        started = time.perf_counter()
        with self._lock:
            self._generation_id += 1
            new_gen = self._generation_id
            if self._turn_timeline is not None and self._turn_id:
                self._turn_timeline.finish(self.session_id, self._turn_id, new_gen, "cancelled")
            prev_tok = self._active_token
            self._active_token = None
            self._metrics = self._metrics.model_copy(
                update={
                    "barge_in_count": self._metrics.barge_in_count + 1,
                    "cancellations": self._metrics.cancellations + 1,
                }
            )
        if prev_tok is not None:
            prev_tok.cancel(reason)
        self._tts_pipeline.cancel(new_generation_id=new_gen)
        latency_ms = round((time.perf_counter() - started) * 1000.0, 3)

        with self._lock:
            self._metrics = self._metrics.model_copy(update={"last_barge_in_latency_ms": latency_ms})
        if self._metrics_collector is not None and hasattr(self._metrics_collector, "record_voice_event_metric"):
            self._metrics_collector.record_voice_event_metric("barge_in_ms", latency_ms)
            self._metrics_collector.record_voice_event_metric("cancellations", 1.0)

        self._set_state(VoiceSessionState.INTERRUPTED, reason=reason)
        if self._dispatcher is not None:
            self._dispatcher.publish(
                StandardEventType.VOICE_BARGE_IN,
                session_id=self.session_id,
                payload={"reason": reason, "generation_id": new_gen, "latency_ms": latency_ms},
            )
        if resume_listening and not self._paused and self._active:
            self._set_state(VoiceSessionState.LISTENING, reason="post_interrupt")
        return latency_ms

    def _capture_loop(self) -> None:
        while not self._stop_event.is_set():
            if self._active and not self._paused:
                self._sync_ui_voice_lock(True)
            t_cap = time.perf_counter()
            frame = self._capture.read_frame(timeout=0.05)
            if frame is None:
                continue
            if self._metrics_collector is not None and hasattr(self._metrics_collector, "record_voice_event_metric"):
                self._metrics_collector.record_voice_event_metric(
                    "capture_ms", (time.perf_counter() - t_cap) * 1000.0
                )
            self.process_frame(frame)

    def process_frame(self, frame: AudioFrame) -> list[AsrEvent]:
        """Process one captured microphone frame through AEC -> Barge-In / VAD -> Streaming ASR."""
        with self._lock:
            if not self._active or self._paused:
                return []
            self._metrics = self._metrics.model_copy(
                update={
                    "capture_frames": self._metrics.capture_frames + 1,
                    "dropped_capture_frames": self._capture.dropped_frames,
                }
            )
            current_state = self._state

        # 1. Acoustic Echo Cancellation using aligned speaker reference
        num_samples = max(1, len(frame.pcm_s16le) // 2)
        ref_pcm = self._playback.get_reference_frame(num_samples, sample_rate=frame.sample_rate)
        cleaned_frame, aec_tel = self._aec.process_frame(frame, ref_pcm)
        self._publish_audio_level(aec_tel.cleaned_rms)

        # 2. During THINKING or SPEAKING, monitor for user barge-in while keeping mic active
        if current_state in (VoiceSessionState.THINKING, VoiceSessionState.SPEAKING):
            decision = self._barge_in.evaluate_frame(
                cleaned_frame,
                aec_tel,
                noise_floor=self._vad.noise_floor,
                state=current_state,
            )
            if decision.triggered:
                self.interrupt(reason="user_speech_barge_in", resume_listening=True)
                self._vad.reset()
                emitted: list[AsrEvent] = []
                for pre_f in decision.pre_roll_frames:
                    emitted.extend(self._handle_listening_frame(pre_f))
                return emitted
            return []

        return self._handle_listening_frame(cleaned_frame)

    def _handle_listening_frame(self, frame: AudioFrame) -> list[AsrEvent]:
        t_vad = time.perf_counter()
        vad_out = self._vad.process_frame(frame)
        if self._metrics_collector is not None and hasattr(self._metrics_collector, "record_voice_event_metric"):
            self._metrics_collector.record_voice_event_metric(
                "vad_ms", (time.perf_counter() - t_vad) * 1000.0
            )

        events: list[AsrEvent] = []
        self._publish_audio_level(vad_out.rms_energy)
        if vad_out.event == "speech_started":
            with self._lock:
                self._turn_id += 1
                self._generation_id += 1
                turn_id = self._turn_id
                gen_id = self._generation_id
                self._partial_transcript = ""
                tok = VoiceCancellationToken(turn_id=turn_id, generation_id=gen_id)
                self._active_token = tok
                self._metrics = self._metrics.model_copy(
                    update={"vad_speech_segments": self._metrics.vad_speech_segments + 1}
                )
            if self._turn_timeline is not None:
                self._turn_timeline.mark(self.session_id, turn_id, gen_id, "speech_started",
                                         timestamp_ns=frame.captured_at_ns)
                self._turn_timeline.mark(self.session_id, turn_id, gen_id, "speech_last_frame",
                                         timestamp_ns=frame.captured_at_ns)
            self._set_state(VoiceSessionState.RECOGNIZING, reason="speech_started")
            self._asr.start_turn(
                session_id=self.session_id,
                turn_id=turn_id,
                language=self._language,
                cancel_token=tok,
            )
            if self._dispatcher is not None:
                self._dispatcher.publish(
                    StandardEventType.VOICE_SPEECH_STARTED,
                    session_id=self.session_id,
                    payload={"turn_id": turn_id},
                )
            for pf in vad_out.pre_roll_frames:
                events.extend(self._asr.push_frame(pf))
            self._dispatch_asr_events(events)
            return events

        if vad_out.event == "speech_frame":
            if vad_out.silence_ms == 0 and self._turn_timeline is not None:
                self._turn_timeline.replace_mark(self.session_id, self._turn_id, self._generation_id,
                                                 "speech_last_frame", timestamp_ns=frame.captured_at_ns)
            events.extend(self._asr.push_frame(frame))
            self._dispatch_asr_events(events)
            return events

        if vad_out.event == "speech_ended":
            if self._turn_timeline is not None:
                self._turn_timeline.mark(self.session_id, self._turn_id, self._generation_id, "vad_endpoint")
            events.extend(self._asr.end_turn(reason="speech_ended"))
            self._dispatch_asr_events(events)
            final_ev = next((e for e in events if e.event_type == AsrEventType.FINAL), None)
            if final_ev is not None and final_ev.text.strip():
                if self._echo_guard.is_residual_echo(final_ev.text):
                    self._set_state(VoiceSessionState.LISTENING, reason="residual_echo_ignored")
                else:
                    self._launch_turn_response(final_ev)
            else:
                max_turn_ms = self._vad._settings()[4]
                if vad_out.speech_ms >= max_turn_ms:
                    self._vad.adapt_noise_floor()
                if self._turn_timeline is not None:
                    self._turn_timeline.finish(self.session_id, self._turn_id, self._generation_id, "empty")
                self._set_state(VoiceSessionState.LISTENING, reason="empty_utterance")
            return events

        return events

    def _publish_audio_level(self, rms_energy: float) -> None:
        if self._dispatcher is None:
            return
        now = time.monotonic()
        if now - self._last_audio_level_emit_at < 0.06:
            return
        self._last_audio_level_emit_at = now
        level = min(1.0, max(0.0, float(rms_energy) * 12.0))
        self._dispatcher.publish(
            StandardEventType.VOICE_AUDIO_LEVEL,
            session_id=self.session_id,
            payload={"level": round(level, 4), "rms": round(float(rms_energy), 6)},
            persistent=False,
        )

    def _dispatch_asr_events(self, events: list[AsrEvent]) -> None:
        for ev in events:
            if ev.event_type == AsrEventType.PARTIAL:
                with self._lock:
                    self._partial_transcript = ev.text
                    self._detected_language = ev.language
                    self._metrics = self._metrics.model_copy(
                        update={
                            "asr_partials": self._metrics.asr_partials + 1,
                            "last_partial_latency_ms": ev.latency_ms,
                        }
                    )
                self._turn_manager.handle_asr_event(ev)
                if self._dispatcher is not None:
                    self._dispatcher.publish(
                        StandardEventType.VOICE_ASR_PARTIAL,
                        session_id=self.session_id,
                        payload={"turn_id": ev.turn_id, "text": ev.text, "language": ev.language},
                    )
            elif ev.event_type == AsrEventType.FINAL:
                if self._turn_timeline is not None:
                    self._turn_timeline.mark(self.session_id, ev.turn_id, self._generation_id, "asr_final")
                with self._lock:
                    self._final_transcript = ev.text
                    self._partial_transcript = ev.text
                    self._detected_language = ev.language
                    self._metrics = self._metrics.model_copy(
                        update={
                            "asr_finals": self._metrics.asr_finals + 1,
                            "last_final_latency_ms": ev.latency_ms,
                        }
                    )
                if self._dispatcher is not None:
                    self._dispatcher.publish(
                        StandardEventType.VOICE_ASR_FINAL,
                        session_id=self.session_id,
                        payload={
                            "turn_id": ev.turn_id,
                            "text": ev.text,
                            "raw_text": getattr(ev, "raw_text", None),
                            "language": ev.language,
                            "confidence": ev.confidence,
                        },
                    )
            elif ev.event_type == AsrEventType.SPEECH_ENDED and self._dispatcher is not None:
                self._dispatcher.publish(
                    StandardEventType.VOICE_SPEECH_ENDED,
                    session_id=self.session_id,
                    payload={"turn_id": ev.turn_id, "text": ev.text},
                )
            elif ev.event_type == AsrEventType.RECOGNITION_ERROR:
                with self._lock:
                    self._last_error = ev.error
                if self._dispatcher is not None:
                    self._dispatcher.publish(
                        StandardEventType.VOICE_ERROR,
                        session_id=self.session_id,
                        payload={"component": "asr", "error": ev.error},
                    )

    def _launch_turn_response(self, final_ev: AsrEvent) -> None:
        with self._lock:
            self._generation_id += 1
            gen_id = self._generation_id
            tok = VoiceCancellationToken(turn_id=final_ev.turn_id, generation_id=gen_id)
            self._active_token = tok
            self._turn_done_event.clear()
            self._assistant_reply = ""
            self._metrics = self._metrics.model_copy(update={"llm_turns": self._metrics.llm_turns + 1})
        self._barge_in.reset()
        self._set_state(VoiceSessionState.THINKING, reason="asr_final_confirmed")
        voice_snapshot = get_voice_configuration_manager().snapshot(f"{self.session_id}:{final_ev.turn_id}:{gen_id}")
        from contextlib import nullcontext
        from backend.observability.tracing import get_active_tracer, trace_scope

        tracer = get_active_tracer()
        trace_id: str | None = None
        if tracer is not None:
            trace_id = tracer.start_trace(
                channel="immersion_voice",
                origin="realtime_voice",
                title=(final_ev.text or "")[:140],
                input_summary=final_ev.text,
                session_id=self.session_id,
                metadata={
                    "turn_id": final_ev.turn_id,
                    "generation_id": gen_id,
                    "voice_id": voice_snapshot.config.voice_id,
                    "language": final_ev.language,
                },
            )
            with trace_scope(trace_id=trace_id, channel="immersion_voice", origin="realtime_voice", session_id=self.session_id):
                with tracer.span(
                    "voice.stt",
                    component="speech.realtime.asr",
                    session_id=self.session_id,
                    attributes={
                        "turn_id": final_ev.turn_id,
                        "raw_text": getattr(final_ev, "raw_text", None),
                        "normalized_text": final_ev.text,
                        "confidence": final_ev.confidence,
                        "language": final_ev.language,
                        "requires_confirmation": final_ev.requires_confirmation,
                        "latency_ms": final_ev.latency_ms,
                        "segments": [
                            s.model_dump(mode="json") if hasattr(s, "model_dump") else str(s)
                            for s in (getattr(final_ev, "segments", None) or [])
                        ],
                    },
                ):
                    pass

        def _worker() -> None:
            active_voice = voice_snapshot.config
            had_error = False
            received_text = False
            scope_cm = (
                trace_scope(
                    trace_id=trace_id,
                    channel="immersion_voice",
                    origin="realtime_voice",
                    session_id=self.session_id,
                )
                if tracer is not None and trace_id
                else nullcontext()
            )
            with scope_cm:
                turn_span_cm = (
                    tracer.span(
                        "voice.turn",
                        component="speech.realtime.session",
                        session_id=self.session_id,
                        attributes={"turn_id": final_ev.turn_id, "generation_id": gen_id},
                    )
                    if tracer is not None and trace_id
                    else nullcontext(None)
                )
                try:
                    with turn_span_cm as turn_sp:
                        def _llm_gen():
                            nonlocal received_text
                            first_tok = True
                            if self._turn_timeline is not None:
                                self._turn_timeline.mark(self.session_id, final_ev.turn_id, gen_id, "llm_stream_start")
                            for chunk in self._turn_manager.stream_turn_response(final_ev, cancel_token=tok):
                                with self._lock:
                                    if gen_id != self._generation_id or tok.is_cancelled:
                                        break
                                if chunk.delta:
                                    received_text = True
                                if first_tok and chunk.delta:
                                    first_tok = False
                                    if self._turn_timeline is not None:
                                        self._turn_timeline.mark(self.session_id, final_ev.turn_id, gen_id, "llm_first_text")
                                    self._set_state(VoiceSessionState.SPEAKING, reason="tts_streaming")
                                    with self._lock:
                                        self._metrics = self._metrics.model_copy(
                                            update={"last_ttft_ms": chunk.ttft_ms}
                                        )
                                if chunk.accumulated_text:
                                    with self._lock:
                                        self._assistant_reply = chunk.accumulated_text
                                yield chunk

                        tts_span_cm = (
                            tracer.span(
                                "voice.tts",
                                component="speech.realtime.tts",
                                session_id=self.session_id,
                                attributes={"voice_id": active_voice.voice_id, "language": active_voice.language},
                            )
                            if tracer is not None and trace_id
                            else nullcontext(None)
                        )
                        with tts_span_cm as tts_sp:
                            submitted = self._tts_pipeline.speak_llm_stream(
                                _llm_gen(),
                                session_id=self.session_id,
                                turn_id=final_ev.turn_id,
                                generation_id=gen_id,
                                voice=active_voice.voice_id,
                                language=active_voice.language,
                                rate=active_voice.rate_percent,
                                voice_config_json=voice_snapshot._config_json,
                                cancel_token=tok,
                            )
                            with self._lock:
                                self._metrics = self._metrics.model_copy(
                                    update={"tts_segments": self._metrics.tts_segments + len(submitted)}
                                )
                            if not tok.is_cancelled:
                                if not received_text:
                                    had_error = True
                                    err_msg = "O modelo não retornou texto para esta fala."
                                    with self._lock:
                                        self._last_error = err_msg
                                    self._set_state(VoiceSessionState.ERROR, reason=err_msg)
                                    if self._dispatcher is not None:
                                        self._dispatcher.publish(
                                            StandardEventType.VOICE_ERROR,
                                            session_id=self.session_id,
                                            payload={"component": "turn_response", "error": err_msg},
                                        )
                                else:
                                    self._tts_pipeline.wait_idle(timeout=15.0)
                                    # Record spoken reply for residual echo guard
                                    with self._lock:
                                        reply_txt = self._assistant_reply
                                    if reply_txt:
                                        self._echo_guard.record_assistant_utterance(reply_txt)
                            if isinstance(tts_sp, dict):
                                tts_sp["status"] = "cancelled" if tok.is_cancelled else ("error" if had_error else "ok")
                                tts_sp["attributes"].update({
                                    "segments_submitted": len(submitted),
                                    "cancelled": tok.is_cancelled,
                                    "last_ttfa_ms": self._metrics.last_ttfa_ms,
                                    "last_ttft_ms": self._metrics.last_ttft_ms,
                                })
                        if isinstance(turn_sp, dict):
                            turn_sp["status"] = "cancelled" if tok.is_cancelled else ("error" if had_error else "ok")
                            turn_sp["attributes"]["reply"] = self._assistant_reply
                except Exception as exc:
                    had_error = True
                    with self._lock:
                        self._last_error = str(exc)
                        self._metrics = self._metrics.model_copy(
                            update={"provider_failures": self._metrics.provider_failures + 1}
                        )
                    self._set_state(VoiceSessionState.ERROR, reason=str(exc))
                    if self._dispatcher is not None:
                        self._dispatcher.publish(
                            StandardEventType.VOICE_ERROR,
                            session_id=self.session_id,
                            payload={"component": "turn_response", "error": str(exc)},
                        )
                finally:
                    if self._turn_timeline is not None:
                        self._turn_timeline.finish(
                            self.session_id,
                            final_ev.turn_id,
                            gen_id,
                            "cancelled" if tok.is_cancelled else "error" if had_error or self._state == VoiceSessionState.ERROR else "completed",
                        )
                    if tracer is not None and trace_id:
                        current_tr = tracer.get_trace(trace_id)
                        if tok.is_cancelled:
                            tracer.finish_trace(
                                trace_id,
                                status="cancelled",
                                output_summary=self._assistant_reply or "Interrompido por barge-in",
                            )
                        elif had_error or self._state == VoiceSessionState.ERROR:
                            tracer.finish_trace(
                                trace_id,
                                status="failed",
                                output_summary=self._assistant_reply,
                                error=self._last_error,
                            )
                        elif current_tr and current_tr.get("status") == "awaiting_approval":
                            tracer.update_trace(trace_id, output_summary=self._assistant_reply)
                        else:
                            tracer.finish_trace(
                                trace_id,
                                status="completed",
                                output_summary=self._assistant_reply,
                            )
                    with self._lock:
                        still_same_gen = (gen_id == self._generation_id)
                        if still_same_gen and self._active and not self._paused and not tok.is_cancelled:
                            self._set_state(
                                VoiceSessionState.LISTENING,
                                reason="recovered_from_error" if had_error else "turn_completed",
                            )
                        self._turn_done_event.set()

        t = threading.Thread(target=_worker, name=f"oros-voice-turn-{final_ev.turn_id}", daemon=True)
        with self._lock:
            self._response_thread = t
        t.start()

    def wait_turn_complete(self, timeout: float = 10.0) -> bool:
        return self._turn_done_event.wait(timeout=timeout)

    def status(self) -> VoiceSessionStatus:
        with self._lock:
            prof = self._profile_manager.status()
            m = self._metrics.model_copy(
                update={
                    "profile_switches": self._profile_manager.profile_switches,
                    "dropped_capture_frames": self._capture.dropped_frames,
                }
            )
            return VoiceSessionStatus(
                session_id=self.session_id,
                active=self._active,
                paused=self._paused,
                state=self._state,
                profile=prof,
                turn_id=self._turn_id,
                generation_id=self._generation_id,
                language=self._language,
                detected_language=self._detected_language,
                mic_active=self._capture.is_running,
                aec_backend=str(self._aec_probe.get("backend") or "software_nlms"),
                partial_transcript=self._partial_transcript,
                final_transcript=self._final_transcript,
                assistant_reply=self._assistant_reply,
                last_error=self._last_error,
                metrics=m,
                updated_at=utc_now(),
            )
