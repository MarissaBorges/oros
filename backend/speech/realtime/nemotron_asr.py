"""Experimental Nemotron ASR backend (subprocess worker in an isolated venv)."""

from __future__ import annotations

import json
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from backend.contracts.voice import StreamingMode, VoiceProviderCapabilities

from .streaming_asr import WindowedStreamingAsrEngine, _pcm_to_wav_bytes

ROOT = Path(__file__).resolve().parent.parent.parent.parent
WORKER = Path(__file__).with_name("nemotron_worker.py")


class NemotronWindowedAsrEngine(WindowedStreamingAsrEngine):
    """Same windowing/merging as the Whisper engine, decoding each window with Nemotron."""

    def __init__(self, config_manager, **kwargs: Any) -> None:
        super().__init__(config_manager, **kwargs)
        self._proc: subprocess.Popen | None = None
        self._proc_lock = threading.Lock()
        self._req_id = 0

    def capabilities(self) -> VoiceProviderCapabilities:
        return VoiceProviderCapabilities(
            component="asr",
            engine_name="nemotron-3.5-asr-streaming-0.6b",
            streaming_mode=StreamingMode.WINDOWED_INCREMENTAL,
            is_local=True,
            supports_cancellation=True,
            languages=["pt", "en"],
            requires_gpu=False,
            estimated_vram_mb=0,
            estimated_ram_mb=3000,
        )

    def _ensure_worker(self) -> subprocess.Popen:
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
        py = Path(self._config.get().voice.asr.nemotron_python)
        if not py.is_absolute():
            py = ROOT / py
        if not py.exists():
            raise FileNotFoundError(f"Nemotron venv não encontrado: {py}")
        self._proc = subprocess.Popen(
            [str(py), str(WORKER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, bufsize=1, cwd=str(ROOT),
        )
        first = self._proc.stdout.readline()  # blocks until model is loaded
        if not first or not json.loads(first).get("ready"):
            raise RuntimeError("Nemotron worker falhou ao iniciar")
        return self._proc

    def _decode_window(self, pcm_bytes: bytes, *, is_final: bool) -> dict[str, Any]:
        lang = "pt-BR" if self._language in ("auto", "pt") else "en-US"
        started = time.perf_counter()
        with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
            tmp.write(_pcm_to_wav_bytes(pcm_bytes, sample_rate=self._sample_rate))
            tmp.flush()
            with self._proc_lock:
                proc = self._ensure_worker()
                self._req_id += 1
                proc.stdin.write(json.dumps({"id": self._req_id, "wav": tmp.name, "lang": lang}) + "\n")
                proc.stdin.flush()
                reply = json.loads(proc.stdout.readline() or "{}")
        if reply.get("error"):
            raise RuntimeError(reply["error"])
        return {
            "raw_text": str(reply.get("text") or "").strip(),
            "segments": [],
            "language": "pt" if lang == "pt-BR" else "en",
            "language_probability": None,
            "processing_ms": int((time.perf_counter() - started) * 1000),
            "model": "nemotron-0.6b",
        }

    def unload(self) -> bool:
        with self._proc_lock:
            if self._proc is not None and self._proc.poll() is None:
                self._proc.terminate()
                self._proc = None
                return True
        return False
