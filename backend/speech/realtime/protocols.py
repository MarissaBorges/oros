"""Model-agnostic protocols, cancellation tokens, and bounded queues for realtime voice."""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from typing import Generic, Protocol, TypeVar, runtime_checkable

from backend.contracts.voice import (
    AsrEvent,
    AudioDeviceInfo,
    AudioFrame,
    QueueDropPolicy,
    TtsAudioChunk,
    TtsSegmentRequest,
    VoiceProviderCapabilities,
)

T = TypeVar("T")


class VoiceCancellationToken:
    """Thread-safe hierarchical cancellation token bound to a turn/generation."""

    def __init__(
        self,
        *,
        turn_id: int = 0,
        generation_id: int = 0,
        parent: "VoiceCancellationToken | None" = None,
    ) -> None:
        self.turn_id = turn_id
        self.generation_id = generation_id
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._reason: str | None = None
        self._callbacks: list[Callable[[], None]] = []
        self._children: list["VoiceCancellationToken"] = []
        if parent is not None:
            parent._attach_child(self)

    def _attach_child(self, child: "VoiceCancellationToken") -> None:
        cancel_now = False
        reason: str | None = None
        with self._lock:
            if self._event.is_set():
                cancel_now = True
                reason = self._reason
            else:
                self._children.append(child)
        if cancel_now:
            child.cancel(reason or "parent_cancelled")

    @property
    def is_cancelled(self) -> bool:
        return self._event.is_set()

    @property
    def reason(self) -> str | None:
        with self._lock:
            return self._reason

    def cancel(self, reason: str = "cancelled") -> bool:
        """Cancel this token, invoke callbacks, and cascade to child tokens."""
        with self._lock:
            if self._event.is_set():
                return False
            self._reason = reason
            self._event.set()
            callbacks = list(self._callbacks)
            children = list(self._children)
            self._callbacks.clear()
        for child in children:
            child.cancel(reason)
        for cb in callbacks:
            try:
                cb()
            except Exception:
                pass
        return True

    def register_callback(self, callback: Callable[[], None]) -> None:
        """Register a callback invoked immediately if already cancelled."""
        invoke_now = False
        with self._lock:
            if self._event.is_set():
                invoke_now = True
            else:
                self._callbacks.append(callback)
        if invoke_now:
            callback()

    def wait(self, timeout: float | None = None) -> bool:
        return self._event.wait(timeout=timeout)

    def child(
        self,
        *,
        turn_id: int | None = None,
        generation_id: int | None = None,
    ) -> "VoiceCancellationToken":
        return VoiceCancellationToken(
            turn_id=self.turn_id if turn_id is None else turn_id,
            generation_id=self.generation_id if generation_id is None else generation_id,
            parent=self,
        )


class BoundedEventQueue(Generic[T]):
    """Bounded thread-safe queue with explicit backpressure & drop telemetry."""

    def __init__(
        self,
        maxsize: int = 128,
        *,
        drop_policy: QueueDropPolicy = QueueDropPolicy.DROP_OLDEST,
        name: str = "voice_queue",
    ) -> None:
        if maxsize <= 0:
            raise ValueError("maxsize must be positive")
        self.maxsize = int(maxsize)
        self.drop_policy = drop_policy
        self.name = name
        self._cond = threading.Condition()
        self._items: deque[T] = deque()
        self._closed = False
        self._dropped_count = 0
        self._enqueued_count = 0
        self._high_watermark = 0

    def put(self, item: T, *, timeout: float = 0.05) -> bool:
        """Enqueue an item honoring the configured QueueDropPolicy."""
        with self._cond:
            if self._closed:
                return False
            if len(self._items) >= self.maxsize:
                if self.drop_policy == QueueDropPolicy.DROP_OLDEST:
                    self._items.popleft()
                    self._dropped_count += 1
                elif self.drop_policy == QueueDropPolicy.DROP_NEWEST:
                    self._dropped_count += 1
                    return False
                else:
                    deadline = time.monotonic() + max(0.0, float(timeout))
                    while len(self._items) >= self.maxsize and not self._closed:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            self._dropped_count += 1
                            return False
                        self._cond.wait(timeout=remaining)
                    if self._closed:
                        return False
            self._items.append(item)
            self._enqueued_count += 1
            if len(self._items) > self._high_watermark:
                self._high_watermark = len(self._items)
            self._cond.notify_all()
            return True

    def get(self, *, timeout: float | None = 0.1) -> T | None:
        """Pop the oldest item, returning None on timeout or when closed and empty."""
        with self._cond:
            if not self._items:
                if self._closed:
                    return None
                deadline = None if timeout is None else time.monotonic() + max(0.0, float(timeout))
                while not self._items and not self._closed:
                    if deadline is not None:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            return None
                        self._cond.wait(timeout=remaining)
                    else:
                        self._cond.wait()
            if not self._items:
                return None
            item = self._items.popleft()
            self._cond.notify_all()
            return item

    def clear(self) -> int:
        """Discard all queued items immediately (used on barge-in / flush)."""
        with self._cond:
            count = len(self._items)
            self._items.clear()
            self._cond.notify_all()
            return count

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    def reopen(self) -> None:
        with self._cond:
            self._closed = False
            self._cond.notify_all()

    def qsize(self) -> int:
        with self._cond:
            return len(self._items)

    def stats(self) -> dict[str, int | str | bool]:
        with self._cond:
            return {
                "name": self.name,
                "size": len(self._items),
                "maxsize": self.maxsize,
                "policy": self.drop_policy.value,
                "enqueued": self._enqueued_count,
                "dropped": self._dropped_count,
                "high_watermark": self._high_watermark,
                "closed": self._closed,
            }


@runtime_checkable
class AudioCaptureProtocol(Protocol):
    """Continuous non-blocking microphone capture contract."""

    def start(self, *, device_id: str | None = None) -> None: ...

    def stop(self) -> None: ...

    def read_frame(self, *, timeout: float = 0.1) -> AudioFrame | None: ...

    def list_devices(self) -> list[AudioDeviceInfo]: ...

    @property
    def is_running(self) -> bool: ...

    @property
    def dropped_frames(self) -> int: ...


@runtime_checkable
class AudioPlaybackProtocol(Protocol):
    """Continuous low-latency speaker playback with immediate flush and AEC reference."""

    def start(self, *, device_id: str | None = None, sample_rate: int = 22050) -> None: ...

    def stop(self) -> None: ...

    def enqueue_chunk(self, chunk: TtsAudioChunk) -> bool: ...

    def cancel_and_flush(self, new_generation_id: int) -> int: ...

    def get_reference_frame(self, num_samples: int, sample_rate: int = 16000) -> bytes: ...

    def list_devices(self) -> list[AudioDeviceInfo]: ...

    @property
    def is_playing(self) -> bool: ...


@runtime_checkable
class StreamingAsrProtocol(Protocol):
    """Model-agnostic streaming / windowed speech recognition contract."""

    def capabilities(self) -> VoiceProviderCapabilities: ...

    def start_turn(
        self,
        *,
        session_id: str,
        turn_id: int,
        language: str = "auto",
        cancel_token: VoiceCancellationToken | None = None,
    ) -> None: ...

    def push_frame(self, frame: AudioFrame) -> list[AsrEvent]: ...

    def end_turn(self, *, reason: str = "speech_ended") -> list[AsrEvent]: ...

    def cancel(self, reason: str = "cancelled") -> None: ...

    def unload(self) -> bool: ...


@runtime_checkable
class IncrementalTtsProtocol(Protocol):
    """Model-agnostic incremental text-to-speech synthesis contract."""

    def capabilities(self) -> VoiceProviderCapabilities: ...

    def synthesize_segment(
        self,
        request: TtsSegmentRequest,
        *,
        cancel_token: VoiceCancellationToken | None = None,
    ) -> Iterator[TtsAudioChunk]: ...

    def unload(self) -> bool: ...
