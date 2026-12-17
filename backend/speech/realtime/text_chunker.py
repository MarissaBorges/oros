"""Linguistic incremental text chunker converting streaming LLM deltas into TTS segments."""

from __future__ import annotations

import re

from backend.voice import clean_for_speech

_SENTENCE_END_RE = re.compile(r"[.!?\n]+(?:\s+|$)")
_CLAUSE_END_RE = re.compile(r"[;:,]+(?:\s+|$)")


class IncrementalTextChunker:
    """Group streaming LLM tokens at punctuation/phrase boundaries without token-by-token TTS."""

    def __init__(
        self,
        *,
        min_chunk_chars: int = 28,
        max_chunk_chars: int = 180,
        for_piper: bool = True,
        first_chunk_min_chars: int | None = None,
    ) -> None:
        self.min_chunk_chars = max(8, int(min_chunk_chars))
        self.max_chunk_chars = max(self.min_chunk_chars + 12, int(max_chunk_chars))
        self.for_piper = bool(for_piper)
        self._first_chunk_min_chars = (
            max(8, min(self.min_chunk_chars, int(first_chunk_min_chars)))
            if first_chunk_min_chars is not None
            else None
        )
        self._emitted_count = 0
        self._buffer = ""

    def reset(self) -> None:
        self._emitted_count = 0
        self._buffer = ""

    def _clean(self, text: str) -> str:
        return clean_for_speech(text, for_piper=self.for_piper).strip()

    def _active_min_chars(self) -> int:
        if self._emitted_count == 0 and self._first_chunk_min_chars is not None:
            return self._first_chunk_min_chars
        return self.min_chunk_chars

    def push(self, delta: str) -> list[str]:
        """Append a streaming token delta and return any speech-ready segments."""
        if not delta:
            return []
        self._buffer += delta
        emitted: list[str] = []

        while len(self._buffer) >= self._active_min_chars():
            cut_idx = self._find_split_index()
            if cut_idx is None:
                break
            head = self._buffer[:cut_idx]
            self._buffer = self._buffer[cut_idx:].lstrip()
            cleaned = self._clean(head)
            if cleaned:
                emitted.append(cleaned)
                self._emitted_count += 1

        return emitted

    def _find_split_index(self) -> int | None:
        buf = self._buffer
        eff_min = self._active_min_chars()
        # 1. Prefer sentence boundary once minimum size is met
        for match in _SENTENCE_END_RE.finditer(buf):
            if match.end() >= eff_min:
                return match.end()

        # 2. Clause punctuation if buffer is growing moderately
        if self._emitted_count == 0 and self._first_chunk_min_chars is not None:
            clause_floor = max(eff_min, min(28, self.max_chunk_chars // 3))
        else:
            clause_floor = max(eff_min, min(60, self.max_chunk_chars // 2))
        if len(buf) >= clause_floor:
            for match in _CLAUSE_END_RE.finditer(buf):
                if match.end() >= clause_floor:
                    return match.end()

        # 3. Word boundary when max_chunk_chars is reached
        if len(buf) >= self.max_chunk_chars:
            space_idx = buf.rfind(" ", eff_min, self.max_chunk_chars + 1)
            if space_idx > 0:
                return space_idx + 1
            return self.max_chunk_chars

        return None

    def flush(self) -> str | None:
        """Emit any remaining buffered text when the LLM stream finishes."""
        tail = self._buffer
        self._buffer = ""
        cleaned = self._clean(tail)
        return cleaned or None
