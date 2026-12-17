"""Lazy lifecycle manager integrating RealtimeVoiceSession with OrosApplication."""

from __future__ import annotations

import threading
from typing import Any

from backend.config.config_manager import ConfigManager
from backend.contracts.voice import AudioDeviceInfo, AudioFrame, VoiceProfile, VoiceSessionStatus
from backend.contracts.events import StandardEventType
from backend.core.event_bus import EventBus
from backend.infrastructure.models.inference_runtime import InferenceRuntime
from backend.intelligence.routing import has_any_cloud_api_key, resolve_cloud_candidates
from backend.runtime.conversation.conversation_manager import ConversationalRuntime
from backend.speech.asr.whisper import FasterWhisperEngine

from .bus import VoiceEventDispatcher
from .capture import ContinuousAudioCapture, SimulatedAudioCapture, list_audio_devices
from .playback import ContinuousAudioPlayback, SimulatedAudioPlayback
from .profile_manager import VoiceProfileManager
from .protocols import AudioCaptureProtocol, AudioPlaybackProtocol, IncrementalTtsProtocol, StreamingAsrProtocol
from .session import RealtimeVoiceSession
from .streaming_asr import WindowedStreamingAsrEngine
from .tts_engine import PiperIncrementalTtsEngine, RoutingIncrementalTtsEngine, SimulatedIncrementalTtsEngine
from .tts_pipeline import IncrementalTtsPipeline
from .turn_manager import VoiceTurnManager
from .turn_timeline import VoiceTurnTimeline


class VoiceRuntimeManager:
    """Manage lazy instantiation, lifecycle, profile switching, and metrics for realtime voice."""

    def __init__(
        self,
        config_manager: ConfigManager,
        conversational_runtime: ConversationalRuntime,
        inference_runtime: InferenceRuntime,
        *,
        event_bus: EventBus | None = None,
        metrics_collector: Any | None = None,
        logger: Any | None = None,
        whisper_engine: FasterWhisperEngine | None = None,
        asr_factory: Any | None = None,
        tts_factory: Any | None = None,
        capture_factory: Any | None = None,
        playback_factory: Any | None = None,
    ) -> None:
        self._config = config_manager
        self._conversation = conversational_runtime
        self._inference_runtime = inference_runtime
        self._event_bus = event_bus
        self._metrics = metrics_collector
        self._logger = logger
        self._whisper_engine = whisper_engine
        self._asr_factory = asr_factory
        self._tts_factory = tts_factory
        self._capture_factory = capture_factory
        self._playback_factory = playback_factory

        self.dispatcher = VoiceEventDispatcher(event_bus=event_bus)
        openai_provider = inference_runtime.providers.get("openai")

        def _resolve_default_cloud_target() -> tuple[str, str] | None:
            cfg = config_manager.get()
            has_key_fn = getattr(openai_provider, "has_api_key", None)
            if callable(has_key_fn) and has_key_fn(cfg.voice.llm.api_provider):
                return None
            cands = resolve_cloud_candidates(
                cfg, openai_provider, groups=("oros-fast", "oros-primary", "oros-backup")
            )
            return cands[0] if cands else None

        self.profile_manager = VoiceProfileManager(
            config_manager,
            dispatcher=self.dispatcher,
            logger=logger,
            api_key_check=lambda: has_any_cloud_api_key(config_manager.get(), openai_provider),
            resolve_default_cloud_target=_resolve_default_cloud_target,
        )
        self._lock = threading.RLock()
        self._session: RealtimeVoiceSession | None = None
        self._asr: StreamingAsrProtocol | None = None
        self._tts: IncrementalTtsProtocol | None = None
        self._capture: AudioCaptureProtocol | None = None
        self._playback: AudioPlaybackProtocol | None = None
        self._tts_pipeline: IncrementalTtsPipeline | None = None
        self._turn_manager: VoiceTurnManager | None = None
        self._turn_timeline = VoiceTurnTimeline()

    def is_session_active(self) -> bool:
        with self._lock:
            return self._session is not None and self._session.status().active

    def _ensure_components(self, *, simulate: bool = False) -> RealtimeVoiceSession:
        with self._lock:
            if self._session is not None:
                return self._session
            cfg = self._config.get()
            try:
                from backend.voice import load_voice_config

                _engine = str(load_voice_config().get("asr_engine") or cfg.voice.asr.engine)
            except Exception:
                _engine = cfg.voice.asr.engine
            if self._asr is not None and self._asr_factory is None:
                _is_nemo = type(self._asr).__name__ == "NemotronWindowedAsrEngine"
                if _is_nemo != (_engine == "nemotron"):
                    try:
                        self._asr.unload()
                    except Exception:
                        pass
                    self._asr = None
            if self._asr is None:
                if self._asr_factory is not None:
                    self._asr = self._asr_factory()
                else:
                    _asr_cls = WindowedStreamingAsrEngine
                    if _engine == "nemotron" and not simulate:
                        from .nemotron_asr import NemotronWindowedAsrEngine as _asr_cls
                    self._asr = _asr_cls(
                        self._config,
                        engine=self._whisper_engine,
                        inference_manager=self._inference_runtime.inference_manager,
                        metrics_collector=self._metrics,
                    )
            if self._tts is None:
                if self._tts_factory is not None:
                    self._tts = self._tts_factory()
                elif simulate:
                    self._tts = SimulatedIncrementalTtsEngine()
                else:
                    self._tts = RoutingIncrementalTtsEngine(self._config)
            if self._capture is None:
                if self._capture_factory is not None:
                    self._capture = self._capture_factory()
                elif simulate:
                    self._capture = SimulatedAudioCapture(
                        sample_rate=cfg.voice.audio.sample_rate,
                        frame_ms=cfg.voice.audio.frame_ms,
                        queue_maxsize=cfg.voice.audio.capture_queue_max_frames,
                    )
                else:
                    self._capture = ContinuousAudioCapture(
                        sample_rate=cfg.voice.audio.sample_rate,
                        frame_ms=cfg.voice.audio.frame_ms,
                        queue_maxsize=cfg.voice.audio.capture_queue_max_frames,
                    )
            if self._playback is None:
                if self._playback_factory is not None:
                    self._playback = self._playback_factory()
                elif simulate:
                    self._playback = SimulatedAudioPlayback(queue_maxsize=cfg.voice.audio.playback_queue_max_chunks)
                else:
                    self._playback = ContinuousAudioPlayback(queue_maxsize=cfg.voice.audio.playback_queue_max_chunks)

            self._tts_pipeline = IncrementalTtsPipeline(
                self._tts,
                self._playback,
                dispatcher=self.dispatcher,
                metrics_collector=self._metrics,
                min_chunk_chars=cfg.voice.tts.min_chunk_chars,
                max_chunk_chars=cfg.voice.tts.max_chunk_chars,
            )
            self._turn_manager = VoiceTurnManager(
                self._conversation,
                self._inference_runtime,
                self.profile_manager,
                dispatcher=self.dispatcher,
                metrics_collector=self._metrics,
            )
            self._session = RealtimeVoiceSession(
                self._config,
                capture=self._capture,
                asr=self._asr,
                turn_manager=self._turn_manager,
                tts_pipeline=self._tts_pipeline,
                playback=self._playback,
                profile_manager=self.profile_manager,
                dispatcher=self.dispatcher,
                metrics_collector=self._metrics,
                turn_timeline=self._turn_timeline,
            )
            def _timeline_mark(turn_id: int, generation_id: int, stage: str) -> None:
                if self._session is not None:
                    self._turn_timeline.mark(self._session.session_id, turn_id, generation_id, stage)

            self._tts_pipeline.timeline_callback = _timeline_mark
            if hasattr(self._playback, "timeline_callback"):
                self._playback.timeline_callback = _timeline_mark
            if hasattr(self._playback, "level_callback"):
                session_id = self._session.session_id
                self._playback.level_callback = lambda level, pitch_hz: self.dispatcher.publish(
                    StandardEventType.VOICE_AUDIO_LEVEL,
                    session_id=session_id,
                    payload={"source": "output", "level": round(level, 4), "pitch_hz": round(pitch_hz, 1)},
                    persistent=False,
                )
            return self._session

    def start_session(
        self,
        *,
        input_device: str | None = None,
        output_device: str | None = None,
        language: str | None = None,
        simulate: bool = False,
    ) -> VoiceSessionStatus:
        with self._lock:
            if self._session is not None and not self._session.status().active:
                self._session = None
                self._capture = None
                self._playback = None
            sess = self._ensure_components(simulate=simulate)
            return sess.start(input_device=input_device, output_device=output_device, language=language)

    def pause_session(self) -> VoiceSessionStatus:
        with self._lock:
            if self._session is None:
                return self.status()
            return self._session.pause()

    def resume_session(self) -> VoiceSessionStatus:
        with self._lock:
            if self._session is None:
                return self.start_session()
            return self._session.resume()

    def stop_session(self) -> VoiceSessionStatus:
        with self._lock:
            sess = self._session
        if sess is None:
            return self.status()
        st = sess.stop()
        if self._metrics is not None and hasattr(self._metrics, "record_voice_queue_depths"):
            self._metrics.record_voice_queue_depths(
                self.queue_depths(), dropped_frames=st.metrics.dropped_capture_frames
            )
        return st

    def interrupt_session(self, *, reason: str = "manual_interrupt") -> VoiceSessionStatus:
        with self._lock:
            sess = self._session
        if sess is not None:
            sess.interrupt(reason=reason, resume_listening=True)
        return self.status()

    def switch_profile(
        self,
        target: VoiceProfile | str,
        *,
        reason: str = "api_request",
    ) -> VoiceSessionStatus:
        sid = self._session.session_id if self._session is not None else "voice_control"
        self.profile_manager.switch_profile(target, session_id=sid, reason=reason)
        return self.status()

    def feed_frame(self, frame: AudioFrame) -> list[dict[str, Any]]:
        with self._lock:
            sess = self._session
        if sess is None:
            return []
        events = sess.process_frame(frame)
        return [ev.model_dump(mode="json") for ev in events]

    def list_devices(self) -> list[AudioDeviceInfo]:
        return list_audio_devices()

    def queue_depths(self) -> dict[str, int]:
        depths: dict[str, int] = {}
        if self._capture is not None and hasattr(self._capture, "queue_stats"):
            depths["capture"] = int(self._capture.queue_stats()["size"])
        if self._tts_pipeline is not None:
            depths["tts_segments"] = int(self._tts_pipeline.queue_stats()["size"])
        if self._playback is not None and hasattr(self._playback, "queue_stats"):
            depths["playback"] = int(self._playback.queue_stats()["size"])
        return depths

    def metrics_snapshot(self) -> dict[str, Any]:
        if self._metrics is not None and hasattr(self._metrics, "record_voice_queue_depths"):
            dropped = self._capture.dropped_frames if self._capture is not None else 0
            self._metrics.record_voice_queue_depths(self.queue_depths(), dropped_frames=dropped)
            metrics = self._metrics.voice_metrics_snapshot()
        else:
            metrics = {}
        return {**metrics, "turn_timeline": self._turn_timeline.snapshot()}

    def unload_if_idle(self, idle_seconds: float) -> bool:
        if self.is_session_active():
            return False
        unloaded = False
        if self._tts is not None and hasattr(self._tts, "unload_if_idle"):
            unloaded = bool(self._tts.unload_if_idle(idle_seconds)) or unloaded
        if self._asr is not None:
            # Underlying FasterWhisperEngine unload is already tracked by SpeechPipeline if shared
            pass
        return unloaded

    def status(self) -> VoiceSessionStatus:
        with self._lock:
            if self._session is not None:
                return self._session.status()
            return VoiceSessionStatus(
                session_id="idle",
                active=False,
                paused=False,
                profile=self.profile_manager.status(),
                language=self._config.get().voice.asr.language,
            )
