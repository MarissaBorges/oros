"""Incremental TTS pipeline synthesizing segments concurrently with continuous playback."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from backend.contracts.events import StandardEventType
from backend.contracts.voice import (
    LlmStreamChunk,
    QueueDropPolicy,
    TtsAudioChunk,
    TtsEventType,
    TtsSegmentRequest,
)

from .bus import VoiceEventDispatcher
from .protocols import (
    AudioPlaybackProtocol,
    BoundedEventQueue,
    IncrementalTtsProtocol,
    VoiceCancellationToken,
)
from .text_chunker import IncrementalTextChunker


@dataclass(frozen=True)
class _QueuedTtsTask:
    request: TtsSegmentRequest
    cancel_token: VoiceCancellationToken | None
    submitted_at: float


class IncrementalTtsPipeline:
    """Overlap LLM streaming, incremental segment synthesis, and continuous audio playback."""

    def __init__(
        self,
        tts_engine: IncrementalTtsProtocol,
        playback: AudioPlaybackProtocol,
        *,
        dispatcher: VoiceEventDispatcher | None = None,
        metrics_collector: Any | None = None,
        queue_maxsize: int = 32,
        min_chunk_chars: int = 28,
        max_chunk_chars: int = 180,
    ) -> None:
        self._tts = tts_engine
        self._playback = playback
        self._dispatcher = dispatcher
        self._metrics = metrics_collector
        self._min_chunk_chars = min_chunk_chars
        self._max_chunk_chars = max_chunk_chars
        self._queue = BoundedEventQueue[_QueuedTtsTask](
            maxsize=queue_maxsize,
            drop_policy=QueueDropPolicy.BLOCK_TIMEOUT,
            name="tts_segments",
        )
        self._lock = threading.RLock()
        self._running = False
        self._stop_event = threading.Event()
        self._generation_id = 0
        self._worker: threading.Thread | None = None
        self._idle_event = threading.Event()
        self._idle_event.set()
        self._errors: list[str] = []
        self.timeline_callback: Any | None = None

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            self._stop_event.clear()
            self._queue.reopen()
            self._queue.clear()
            self._running = True
            self._playback.start()
            self._worker = threading.Thread(
                target=self._worker_loop,
                name="oros-tts-pipeline",
                daemon=True,
            )
            self._worker.start()

    def stop(self) -> None:
        with self._lock:
            self._stop_event.set()
            self._running = False
            self._generation_id += 1
            self._queue.clear()
            self._queue.close()
            self._playback.cancel_and_flush(self._generation_id)
            worker = self._worker
            self._worker = None
        if worker is not None and worker.is_alive():
            worker.join(timeout=1.5)
        self._playback.stop()
        self._idle_event.set()

    def cancel(self, *, new_generation_id: int | None = None) -> int:
        """Immediately cancel pending TTS synthesis and flush playback buffers."""
        with self._lock:
            self._generation_id = (
                int(new_generation_id) if new_generation_id is not None else (self._generation_id + 1)
            )
            gen = self._generation_id
            dropped = self._queue.clear()
        self._playback.cancel_and_flush(gen)
        self._idle_event.set()
        return dropped

    def submit_segment(
        self,
        request: TtsSegmentRequest,
        *,
        cancel_token: VoiceCancellationToken | None = None,
    ) -> bool:
        with self._lock:
            if not self._running:
                return False
            if request.generation_id != self._generation_id:
                return False
            if cancel_token is not None and cancel_token.is_cancelled:
                return False
            self._idle_event.clear()
        ok = self._queue.put(
            _QueuedTtsTask(request=request, cancel_token=cancel_token, submitted_at=time.perf_counter()),
            timeout=0.5,
        )
        if not ok:
            self._idle_event.set()
        elif request.sequence == 0 and self.timeline_callback is not None:
            self.timeline_callback(request.turn_id, request.generation_id, "tts_first_segment_submitted")
        return ok

    def speak_llm_stream(
        self,
        chunks: Iterator[LlmStreamChunk],
        *,
        session_id: str,
        turn_id: int,
        generation_id: int,
        voice: str = "",
        language: str = "pt",
        rate: str = "+2%",
        voice_config_json: str = "",
        cancel_token: VoiceCancellationToken | None = None,
    ) -> list[TtsSegmentRequest]:
        """Consume streaming LLM deltas, segment linguistically, and enqueue TTS incrementally."""
        with self._lock:
            self._generation_id = generation_id
        self._playback.cancel_and_flush(generation_id)

        chunker = IncrementalTextChunker(
            min_chunk_chars=self._min_chunk_chars,
            max_chunk_chars=self._max_chunk_chars,
            for_piper=voice.startswith("piper:"),
            first_chunk_min_chars=min(16, self._min_chunk_chars),
        )
        submitted: list[TtsSegmentRequest] = []
        seq = 0
        stream_started = time.perf_counter()

        for llm_chunk in chunks:
            if cancel_token is not None and cancel_token.is_cancelled:
                break
            for seg_text in chunker.push(llm_chunk.delta):
                if cancel_token is not None and cancel_token.is_cancelled:
                    break
                req = TtsSegmentRequest(
                    turn_id=turn_id,
                    generation_id=generation_id,
                    sequence=seq,
                    text=seg_text,
                    voice=voice,
                    language=language,
                    rate=rate,
                    voice_config_json=voice_config_json,
                    is_final_segment=False,
                )
                if self.submit_segment(req, cancel_token=cancel_token):
                    submitted.append(req)
                    seq += 1

        if cancel_token is None or not cancel_token.is_cancelled:
            tail = chunker.flush()
            if tail:
                req = TtsSegmentRequest(
                    turn_id=turn_id,
                    generation_id=generation_id,
                    sequence=seq,
                    text=tail,
                    voice=voice,
                    language=language,
                    rate=rate,
                    voice_config_json=voice_config_json,
                    is_final_segment=True,
                )
                if self.submit_segment(req, cancel_token=cancel_token):
                    submitted.append(req)

        # Record stream-to-submit baseline if needed; real TTFA is recorded on first audio chunk
        del stream_started, session_id
        return submitted

    def wait_idle(self, timeout: float = 5.0) -> bool:
        return self._idle_event.wait(timeout=timeout)

    def queue_stats(self) -> dict[str, Any]:
        return self._queue.stats()

    @property
    def errors(self) -> list[str]:
        with self._lock:
            return list(self._errors)

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            task = self._queue.get(timeout=0.05)
            if task is None:
                if self._queue.qsize() == 0:
                    self._idle_event.set()
                continue

            req = task.request
            tok = task.cancel_token
            with self._lock:
                active_gen = self._generation_id
            if req.generation_id != active_gen or (tok is not None and tok.is_cancelled):
                if self._queue.qsize() == 0:
                    self._idle_event.set()
                continue

            first_audio_recorded = False
            try:
                for audio_chunk in self._tts.synthesize_segment(req, cancel_token=tok):
                    with self._lock:
                        if req.generation_id != self._generation_id:
                            break
                    if tok is not None and tok.is_cancelled:
                        break
                    if not first_audio_recorded:
                        first_audio_recorded = True
                        if req.sequence == 0 and self.timeline_callback is not None:
                            self.timeline_callback(req.turn_id, req.generation_id, "tts_first_pcm_ready")
                        if self._metrics is not None and hasattr(self._metrics, "record_voice_event_metric"):
                            if req.sequence == 0:
                                ttfa = (time.perf_counter() - task.submitted_at) * 1000.0
                                self._metrics.record_voice_event_metric("tts_first_audio_ms", ttfa)
                            if audio_chunk.synthesis_ms > 0:
                                self._metrics.record_voice_event_metric("tts_segment_ms", audio_chunk.synthesis_ms)
                    enqueued = self._playback.enqueue_chunk(audio_chunk)
                    if not enqueued:
                        break
                    if self._dispatcher is not None:
                        self._dispatcher.publish(
                            StandardEventType.VOICE_TTS_CHUNK,
                            session_id=f"turn_{req.turn_id}",
                            payload={
                                "turn_id": req.turn_id,
                                "generation_id": req.generation_id,
                                "sequence": req.sequence,
                                "chunk_index": audio_chunk.chunk_index,
                                "duration_ms": audio_chunk.duration_ms,
                            },
                        )
            except Exception as exc:
                err_msg = str(exc)
                with self._lock:
                    self._errors.append(err_msg)
                if self._dispatcher is not None:
                    self._dispatcher.publish(
                        StandardEventType.VOICE_ERROR,
                        session_id=f"turn_{req.turn_id}",
                        payload={
                            "component": "tts",
                            "event_type": TtsEventType.SYNTHESIS_ERROR.value,
                            "segment_id": req.segment_id,
                            "error": err_msg,
                        },
                    )
            finally:
                if self._queue.qsize() == 0:
                    self._idle_event.set()
