"""Bounded, text-free timing records for realtime voice turns."""

from __future__ import annotations

import math
import statistics
import threading
import time
from collections import deque
from typing import Callable


_STAGES = (
    "speech_started", "speech_last_frame", "vad_endpoint", "asr_final",
    "llm_stream_start", "llm_first_text", "tts_first_segment_submitted",
    "tts_first_pcm_ready", "playback_first_write", "turn_end",
)
_INTERVALS = {
    "endpoint_ms": ("speech_last_frame", "vad_endpoint"),
    "asr_handoff_ms": ("vad_endpoint", "asr_final"),
    "llm_handoff_ms": ("asr_final", "llm_stream_start"),
    "llm_first_text_ms": ("llm_stream_start", "llm_first_text"),
    "text_to_tts_submit_ms": ("llm_first_text", "tts_first_segment_submitted"),
    "tts_first_pcm_ms": ("tts_first_segment_submitted", "tts_first_pcm_ready"),
    "playback_queue_ms": ("tts_first_pcm_ready", "playback_first_write"),
    "speech_to_playback_write_ms": ("speech_last_frame", "playback_first_write"),
}


class VoiceTurnTimeline:
    """Correlate monotonic stage marks without retaining speech or reply text."""

    def __init__(self, *, max_turns: int = 200, clock_ns: Callable[[], int] = time.perf_counter_ns) -> None:
        self._clock_ns = clock_ns
        self._lock = threading.RLock()
        self._rows: deque[dict] = deque(maxlen=max(1, max_turns))

    def mark(self, session_id: str, turn_id: int, generation_id: int, stage: str,
             *, timestamp_ns: int | None = None) -> None:
        if stage not in _STAGES:
            raise ValueError(f"Unknown voice timeline stage: {stage}")
        with self._lock:
            row = next((r for r in reversed(self._rows) if r["session_id"] == session_id and r["turn_id"] == turn_id), None)
            if row is None:
                row = {"session_id": session_id, "turn_id": turn_id, "generation_id": generation_id,
                       "outcome": "active", "marks_ns": {}}
                self._rows.append(row)
            if generation_id < row["generation_id"] or row["outcome"] in ("cancelled", "error", "empty"):
                return
            row["generation_id"] = generation_id
            row["marks_ns"].setdefault(stage, timestamp_ns if timestamp_ns is not None else self._clock_ns())

    def replace_mark(self, session_id: str, turn_id: int, generation_id: int, stage: str,
                     *, timestamp_ns: int | None = None) -> None:
        """Update a moving boundary, such as the last voiced frame."""
        if stage != "speech_last_frame":
            raise ValueError(f"Stage is not a moving boundary: {stage}")
        with self._lock:
            row = next((r for r in reversed(self._rows) if r["session_id"] == session_id and r["turn_id"] == turn_id), None)
            if row is not None and row["outcome"] == "active" and generation_id >= row["generation_id"]:
                row["marks_ns"][stage] = timestamp_ns if timestamp_ns is not None else self._clock_ns()

    def finish(self, session_id: str, turn_id: int, generation_id: int, outcome: str) -> None:
        if outcome not in ("completed", "cancelled", "error", "empty"):
            raise ValueError(f"Unknown voice turn outcome: {outcome}")
        with self._lock:
            row = next((r for r in reversed(self._rows) if r["session_id"] == session_id and r["turn_id"] == turn_id), None)
            if row is None or row["outcome"] != "active" or generation_id < row["generation_id"]:
                return
            row["generation_id"] = generation_id
            row["marks_ns"].setdefault("turn_end", self._clock_ns())
            row["outcome"] = outcome

    def snapshot(self) -> dict:
        with self._lock:
            rows = []
            for row in self._rows:
                marks = row["marks_ns"]
                origin = marks.get("speech_started", min(marks.values()) if marks else 0)
                offsets = {name: round((stamp - origin) / 1_000_000, 3) for name, stamp in marks.items()}
                intervals = {
                    name: round((marks[end] - marks[start]) / 1_000_000, 3)
                    for name, (start, end) in _INTERVALS.items()
                    if start in marks and end in marks and marks[end] >= marks[start]
                }
                rows.append({"session_id": row["session_id"], "turn_id": row["turn_id"],
                             "generation_id": row["generation_id"], "outcome": row["outcome"],
                             "stage_offsets_ms": offsets, "intervals_ms": intervals})
        completed = [r for r in rows if r["outcome"] == "completed"]
        stats = {}
        for name in _INTERVALS:
            values = sorted(r["intervals_ms"][name] for r in completed if name in r["intervals_ms"])
            stats[name] = {"count": len(values), "p50": round(statistics.median(values), 3) if values else None,
                           "p95": values[math.ceil(0.95 * len(values)) - 1] if values else None}
        return {"clock": "monotonic_process", "playback_marker": "pcm_write_not_audible",
                "turns": rows, "summary": stats}
