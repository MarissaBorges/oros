"""Streaming Nemotron ASR backend using a persistent cache-aware worker subprocess."""

from __future__ import annotations

import base64
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
import json
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from backend.contracts.voice import (
    AsrEvent,
    AsrEventType,
    AudioFrame,
    StreamingMode,
    VoiceProviderCapabilities,
)

from .protocols import VoiceCancellationToken
from .streaming_asr import WindowedStreamingAsrEngine

ROOT = Path(__file__).resolve().parent.parent.parent.parent
WORKER = Path(__file__).with_name("nemotron_worker.py")

_WORKERS_LOCK = threading.Lock()
_WORKERS: dict[str, "NemotronWorkerClient"] = {}


def _resolve_python_path(configured_path: str) -> Path:
    py = Path(configured_path)
    if not py.is_absolute():
        py = ROOT / py
    return py


class NemotronWorkerClient:
    """Thread-safe persistent client for the isolated Nemotron ASR worker."""

    def __init__(self, python_path: Path) -> None:
        self._python_path = python_path
        self._proc: subprocess.Popen | None = None
        self._io_lock = threading.RLock()
        self._state_lock = threading.Lock()
        self._req_id = 0
        self._loading = False
        self._ready = False
        self._last_error = ""
        self._cooldown_until = 0.0

    @property
    def is_ready(self) -> bool:
        with self._state_lock:
            return self._ready and self._proc is not None and self._proc.poll() is None

    @property
    def is_loading(self) -> bool:
        with self._state_lock:
            return self._loading

    @property
    def last_error(self) -> str:
        with self._state_lock:
            return self._last_error

    def ensure_started(self) -> subprocess.Popen:
        with self._io_lock:
            if self._proc is not None and self._proc.poll() is None:
                return self._proc
            if time.monotonic() < self._cooldown_until:
                raise RuntimeError(self._last_error or "Nemotron worker em cooldown")
            if not self._python_path.exists():
                err = f"Nemotron venv não encontrado: {self._python_path}"
                with self._state_lock:
                    self._ready = False
                    self._last_error = err
                raise FileNotFoundError(err)
            with self._state_lock:
                self._loading = True
                self._ready = False
                self._last_error = ""
            try:
                proc = subprocess.Popen(
                    [str(self._python_path), str(WORKER)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                    cwd=str(ROOT),
                )
                stderr_tail: deque[str] = deque(maxlen=20)

                def _drain_stderr() -> None:
                    if proc.stderr is None:
                        return
                    try:
                        for err_line in proc.stderr:
                            clean = err_line.rstrip()
                            if clean:
                                stderr_tail.append(clean)
                    except Exception:
                        pass

                threading.Thread(target=_drain_stderr, name="oros-nemotron-stderr", daemon=True).start()
                ready = False
                if proc.stdout is not None:
                    for _ in range(200):
                        line = proc.stdout.readline()
                        if not line:
                            break
                        try:
                            parsed = json.loads(line)
                            if isinstance(parsed, dict) and parsed.get("ready"):
                                ready = True
                                break
                        except json.JSONDecodeError:
                            continue
                if not ready:
                    proc.terminate()
                    tail_msg = stderr_tail[-1] if stderr_tail else ""
                    raise RuntimeError(
                        f"Nemotron worker falhou ao iniciar ({tail_msg})" if tail_msg else "Nemotron worker falhou ao iniciar"
                    )
                self._proc = proc
                with self._state_lock:
                    self._ready = True
                    self._last_error = ""
                return proc
            except Exception as exc:
                err_msg = str(exc)
                with self._state_lock:
                    self._ready = False
                    self._last_error = err_msg
                    self._cooldown_until = time.monotonic() + 3600.0
                raise
            finally:
                with self._state_lock:
                    self._loading = False

    def warmup_async(self) -> bool:
        if self.is_ready or self.is_loading:
            return True

        def _warm() -> None:
            try:
                self.ensure_started()
            except Exception:
                pass

        threading.Thread(target=_warm, name="oros-nemotron-warmup", daemon=True).start()
        return True

    def _request(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._io_lock:
            if self._proc is None or self._proc.poll() is not None:
                self.ensure_started()
            assert self._proc is not None and self._proc.stdin is not None and self._proc.stdout is not None
            self._req_id += 1
            msg = {**payload, "id": self._req_id}
            self._proc.stdin.write(json.dumps(msg) + "\n")
            self._proc.stdin.flush()
            raw_reply = self._proc.stdout.readline() or "{}"
        reply = json.loads(raw_reply)
        if reply.get("error"):
            raise RuntimeError(reply["error"])
        return reply

    def start_turn(self, lang: str) -> dict[str, Any]:
        return self._request({"cmd": "start", "lang": lang})

    def push_chunk(self, pcm_bytes: bytes, *, is_final: bool = False) -> dict[str, Any]:
        b64 = base64.b64encode(pcm_bytes).decode("ascii") if pcm_bytes else ""
        return self._request({"cmd": "chunk", "pcm_b64": b64, "is_final": is_final})

    def transcribe_pcm(self, pcm_bytes: bytes, *, lang: str = "pt-BR") -> dict[str, Any]:
        b64 = base64.b64encode(pcm_bytes).decode("ascii") if pcm_bytes else ""
        return self._request({"cmd": "transcribe_pcm", "pcm_b64": b64, "lang": lang})

    def unload(self) -> bool:
        with self._io_lock:
            with self._state_lock:
                self._ready = False
            if self._proc is not None and self._proc.poll() is None:
                self._proc.terminate()
                self._proc = None
                return True
            self._proc = None
        return False


def get_nemotron_worker_client(python_path: str | Path = ".venv-nemotron/bin/python") -> NemotronWorkerClient:
    resolved = _resolve_python_path(str(python_path))
    key = str(resolved)
    with _WORKERS_LOCK:
        client = _WORKERS.get(key)
        if client is None:
            client = NemotronWorkerClient(resolved)
            _WORKERS[key] = client
        return client


class NemotronWindowedAsrEngine(WindowedStreamingAsrEngine):
    """Non-blocking cache-aware streaming ASR using the persistent Nemotron worker."""

    def __init__(self, config_manager, *, client: NemotronWorkerClient | None = None, **kwargs: Any) -> None:
        super().__init__(config_manager, **kwargs)
        self._client = client
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="oros-nemotron-turn")
        self._pending_pcm = bytearray()
        self._in_flight: Future[dict[str, Any]] | None = None
        self._ready_events: list[AsrEvent] = []
        self._turn_started_future: Future[Any] | None = None

    def _get_client(self) -> NemotronWorkerClient:
        if self._client is not None:
            return self._client
        return get_nemotron_worker_client(self._config.get().voice.asr.nemotron_python)

    def _lang_code(self) -> str:
        return "pt-BR" if self._language in ("auto", "pt") else "en-US"

    def _short_lang(self) -> str:
        return "pt" if self._language in ("auto", "pt") else "en"

    def capabilities(self) -> VoiceProviderCapabilities:
        return VoiceProviderCapabilities(
            component="asr",
            engine_name="nemotron-3.5-asr-streaming-0.6b",
            streaming_mode=StreamingMode.NATIVE_STREAMING,
            is_local=True,
            supports_cancellation=True,
            languages=["pt", "en"],
            requires_gpu=False,
            estimated_vram_mb=0,
            estimated_ram_mb=3000,
        )

    def start_turn(
        self,
        *,
        session_id: str,
        turn_id: int,
        language: str = "auto",
        cancel_token: VoiceCancellationToken | None = None,
    ) -> None:
        super().start_turn(session_id=session_id, turn_id=turn_id, language=language, cancel_token=cancel_token)
        with self._lock:
            self._pending_pcm = bytearray()
            self._ready_events.clear()
            self._in_flight = None
            lang = self._lang_code()
            client = self._get_client()
            self._turn_started_future = self._executor.submit(client.start_turn, lang)

    def _collect_completed_partial(self, timestamp_ms: float) -> None:
        fut = self._in_flight
        if fut is None or not fut.done():
            return
        self._in_flight = None
        if not self._active or self._is_cancelled():
            return
        try:
            reply = fut.result()
        except Exception as exc:
            self._ready_events.append(
                AsrEvent(
                    event_type=AsrEventType.RECOGNITION_ERROR,
                    turn_id=self._turn_id,
                    session_id=self._session_id,
                    is_final=False,
                    error=str(exc),
                    timestamp_ms=timestamp_ms,
                )
            )
            return
        text = str(reply.get("text") or "").strip()
        if text and text != self._last_partial_text:
            if self._corrector.process(text).hallucination_filtered:
                return
            self._last_partial_text = text
            latency_ms = float(reply.get("ms") or 0.0)
            if self._metrics is not None and hasattr(self._metrics, "record_voice_event_metric"):
                self._metrics.record_voice_event_metric("asr_partial_ms", latency_ms)
            self._ready_events.append(
                AsrEvent(
                    event_type=AsrEventType.PARTIAL,
                    turn_id=self._turn_id,
                    session_id=self._session_id,
                    text=text,
                    raw_text=text,
                    is_final=False,
                    language=self._short_lang(),
                    latency_ms=latency_ms,
                    timestamp_ms=timestamp_ms,
                )
            )

    def push_frame(self, frame: AudioFrame) -> list[AsrEvent]:
        with self._lock:
            if not self._active or self._is_cancelled():
                return []
            self._sample_rate = frame.sample_rate
            self._pending_pcm.extend(frame.pcm_s16le)
            self._collect_completed_partial(frame.timestamp_ms)

            trigger_bytes = max(3200, int(self._sample_rate * 2 * 0.24))
            if self._in_flight is None and len(self._pending_pcm) >= trigger_bytes:
                chunk = bytes(self._pending_pcm)
                self._pending_pcm.clear()
                client = self._get_client()
                start_fut = self._turn_started_future

                def _run_chunk() -> dict[str, Any]:
                    if start_fut is not None:
                        start_fut.result()
                    return client.push_chunk(chunk, is_final=False)

                self._in_flight = self._executor.submit(_run_chunk)

            out = list(self._ready_events)
            self._ready_events.clear()
            return out

    def end_turn(self, *, reason: str = "speech_ended") -> list[AsrEvent]:
        with self._lock:
            if not self._active:
                return []
            self._active = False
            session_id = self._session_id
            turn_id = self._turn_id
            tail_pcm = bytes(self._pending_pcm)
            self._pending_pcm.clear()
            self._ready_events.clear()
            in_flight = self._in_flight
            self._in_flight = None
            start_fut = self._turn_started_future
            self._turn_started_future = None
            short_lang = self._short_lang()
            client = self._get_client()

        if self._is_cancelled():
            return []

        started = time.perf_counter()
        try:
            if start_fut is not None:
                start_fut.result()
            if in_flight is not None:
                in_flight.result()
            reply = client.push_chunk(tail_pcm, is_final=True)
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

        raw_text = str(reply.get("text") or "").strip()
        correction = self._corrector.process(raw_text)
        final_text = correction.corrected_text
        gate = self._evaluate_gate(final_text, [])
        latency_ms = float(reply.get("ms") or round((time.perf_counter() - started) * 1000.0, 2))
        if self._metrics is not None:
            if hasattr(self._metrics, "record_voice_event_metric"):
                self._metrics.record_voice_event_metric("asr_final_ms", latency_ms)
            if hasattr(self._metrics, "record_whisper"):
                self._metrics.record_whisper(
                    latency_ms,
                    model_name="nemotron-0.6b",
                    confidence=gate.confidence_score,
                    requires_confirmation=gate.requires_confirmation,
                )

        if not final_text:
            return [
                AsrEvent(
                    event_type=AsrEventType.SPEECH_ENDED,
                    turn_id=turn_id,
                    session_id=session_id,
                    is_final=True,
                    text="",
                    language=short_lang,
                    metadata={"reason": reason},
                )
            ]

        return [
            AsrEvent(
                event_type=AsrEventType.FINAL,
                turn_id=turn_id,
                session_id=session_id,
                text=final_text,
                raw_text=raw_text,
                is_final=True,
                language=short_lang,
                confidence=gate.confidence_score,
                requires_confirmation=gate.requires_confirmation,
                confirmation_prompt=gate.confirmation_prompt,
                segments=[],
                latency_ms=latency_ms,
                metadata={"edits": len(correction.edits), "reason": reason, "mode": reply.get("mode", "stream")},
            ),
            AsrEvent(
                event_type=AsrEventType.SPEECH_ENDED,
                turn_id=turn_id,
                session_id=session_id,
                text=final_text,
                is_final=True,
                language=short_lang,
                metadata={"reason": reason},
            ),
        ]

    def cancel(self, reason: str = "cancelled") -> None:
        with self._lock:
            self._active = False
            if self._cancel_token is not None:
                self._cancel_token.cancel(reason)
            self._pending_pcm.clear()
            self._ready_events.clear()
            self._in_flight = None
            self._turn_started_future = None
            self._merger.reset()

    def unload(self) -> bool:
        if self._client is not None:
            return self._client.unload()
        return self._get_client().unload()
