"""Modular Faster-Whisper ASR engine with VRAM coordination and strict offline support (OROS-F27)."""

from __future__ import annotations

import io
import math
import os
import shutil
import subprocess
import threading
import time
from typing import Any, Callable

from backend.config.config_manager import ConfigManager
from backend.infrastructure.models.inference_runtime import InferenceRuntime
from backend.openjarvis_bridge import ensure_openjarvis_path
from backend.speech.contracts import SpeechSegment, SpeechVramPlan

ModelFactory = Callable[[str, str, str, int, bool], Any]
VramFreeProbe = Callable[[], int]
CudaProbe = Callable[[], bool]


def default_free_vram_mib() -> int:
    """Query free GPU VRAM in MiB via nvidia-smi."""
    smi = shutil.which("nvidia-smi")
    if not smi:
        return 0
    try:
        proc = subprocess.run(
            [smi, "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return int(proc.stdout.strip().splitlines()[0].strip())
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0
    return 0


def default_cuda_ready() -> bool:
    """Detect whether CTranslate2 CUDA execution is available."""
    try:
        import ctypes
        import ctranslate2

        if ctranslate2.get_cuda_device_count() <= 0:
            return False
        ctypes.CDLL("libcublas.so.12")
        return True
    except Exception:
        return False


class SpeechVramCoordinator:
    """Coordinate Whisper device selection with ModelRouter/InferenceRuntime VRAM limits."""

    def __init__(
        self,
        config_manager: ConfigManager,
        *,
        inference_runtime: InferenceRuntime | None = None,
        vram_probe: VramFreeProbe | None = None,
        cuda_probe: CudaProbe | None = None,
    ) -> None:
        self._config = config_manager
        self._inference_runtime = inference_runtime
        self._vram_probe = vram_probe or default_free_vram_mib
        self._cuda_probe = cuda_probe or default_cuda_ready

    def plan(
        self,
        *,
        requested_device: str | None = None,
        requested_compute_type: str | None = None,
        allow_llm_unload: bool = False,
    ) -> SpeechVramPlan:
        cfg = self._config.get()
        req_dev = (requested_device or cfg.speech.device or "cpu").strip().lower()
        req_compute = (requested_compute_type or cfg.speech.compute_type or "int8").strip().lower()
        active_model: str | None = None
        if self._inference_runtime is not None and hasattr(self._inference_runtime, "active_state"):
            active_model, _ = self._inference_runtime.active_state()

        free_mb = int(self._vram_probe())

        if req_dev == "cpu" or not cfg.speech.coordinate_vram_with_router:
            return SpeechVramPlan(
                selected_device="cpu",
                selected_compute_type="int8" if req_dev == "cpu" and req_compute == "int8" else req_compute,
                estimated_vram_mb=0,
                free_vram_mb=free_mb,
                llm_active_model=active_model,
                llm_unloaded=False,
                reason="Execução em CPU int8 preserva integralmente a VRAM do modelo principal.",
            )

        if not self._cuda_probe():
            return SpeechVramPlan(
                selected_device="cpu",
                selected_compute_type="int8",
                estimated_vram_mb=0,
                free_vram_mb=free_mb,
                llm_active_model=active_model,
                llm_unloaded=False,
                reason="CUDA indisponível; fallback automático para CPU int8.",
            )

        required_mb = max(cfg.resources.whisper_vram_reserve_mb, cfg.speech.vram_estimate_mb_gpu)
        llm_unloaded = False

        if (
            active_model is not None
            and (cfg.resources.gpu_inference_exclusive or free_mb < required_mb)
        ):
            if allow_llm_unload and self._inference_runtime is not None:
                llm_unloaded = self._inference_runtime.unload_active()
                if llm_unloaded:
                    active_model = None
                    free_mb = int(self._vram_probe())
            if active_model is not None or free_mb < required_mb:
                return SpeechVramPlan(
                    selected_device="cpu",
                    selected_compute_type="int8",
                    estimated_vram_mb=0,
                    free_vram_mb=free_mb,
                    llm_active_model=active_model,
                    llm_unloaded=llm_unloaded,
                    reason=(
                        "Modelo LLM ativo ou VRAM livre insuficiente para Whisper em GPU; "
                        "usando CPU int8 para preservar a disponibilidade do modelo principal."
                    ),
                )

        if free_mb < required_mb:
            return SpeechVramPlan(
                selected_device="cpu",
                selected_compute_type="int8",
                estimated_vram_mb=0,
                free_vram_mb=free_mb,
                llm_active_model=active_model,
                llm_unloaded=llm_unloaded,
                reason=f"VRAM livre ({free_mb} MiB) abaixo da reserva ({required_mb} MiB); fallback CPU int8.",
            )

        gpu_compute = "int8_float16" if req_compute in {"", "int8"} else req_compute
        return SpeechVramPlan(
            selected_device="cuda",
            selected_compute_type=gpu_compute,
            estimated_vram_mb=cfg.speech.vram_estimate_mb_gpu,
            free_vram_mb=free_mb,
            llm_active_model=active_model,
            llm_unloaded=llm_unloaded,
            reason="Margem de VRAM suficiente para Whisper CUDA.",
        )


def _segment_confidence(avg_logprob: float, no_speech_prob: float, compression_ratio: float) -> float:
    """Map Whisper decoding telemetry into a normalized [0.0, 1.0] confidence score."""
    # avg_logprob is <= 0; -0.2 => ~0.90, -0.7 => ~0.68, -1.5 => ~0.32
    lp_score = max(0.0, min(1.0, math.exp(avg_logprob * 0.55)))
    speech_score = max(0.0, min(1.0, 1.0 - max(0.0, no_speech_prob)))
    comp_penalty = 0.0 if compression_ratio <= 2.2 else min(0.35, (compression_ratio - 2.2) * 0.25)
    raw = (0.65 * lp_score + 0.35 * speech_score) - comp_penalty
    return round(max(0.0, min(1.0, raw)), 4)


class FasterWhisperEngine:
    """Thread-safe lazy Faster-Whisper wrapper supporting local/strict offline loading."""

    def __init__(
        self,
        config_manager: ConfigManager,
        *,
        vram_coordinator: SpeechVramCoordinator | None = None,
        model_factory: ModelFactory | None = None,
        cpu_threads: int | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._config = config_manager
        self._vram_coordinator = vram_coordinator or SpeechVramCoordinator(config_manager)
        self._model_factory = model_factory
        self._cpu_threads = cpu_threads or min(4, max(2, (os.cpu_count() or 4) // 2))
        self._clock = clock
        self._lock = threading.RLock()
        self._model: Any = None
        self._loaded_key: tuple[str, str, str] | None = None
        self._last_plan: SpeechVramPlan | None = None
        self._last_used: float | None = None

    @property
    def active_model_info(self) -> dict[str, Any]:
        with self._lock:
            return {
                "loaded": self._model is not None,
                "model_size": self._loaded_key[0] if self._loaded_key else self._config.get().speech.default_model,
                "device": self._loaded_key[1] if self._loaded_key else self._config.get().speech.device,
                "compute_type": self._loaded_key[2] if self._loaded_key else self._config.get().speech.compute_type,
                "last_vram_plan": self._last_plan.model_dump(mode="json") if self._last_plan else None,
            }

    def unload(self) -> bool:
        with self._lock:
            if self._model is None:
                return False
            self._model = None
            self._loaded_key = None
            self._last_used = None
            return True

    def unload_if_idle(self, idle_seconds: float) -> bool:
        """Unload the Whisper model when loaded and idle for at least ``idle_seconds``."""
        with self._lock:
            if self._model is None or self._last_used is None:
                return False
            if self._clock() - self._last_used < idle_seconds:
                return False
            self._model = None
            self._loaded_key = None
            self._last_used = None
            return True

    def _build_default_model(
        self,
        model_size: str,
        device: str,
        compute_type: str,
        cpu_threads: int,
        strict_offline: bool,
    ) -> Any:
        ensure_openjarvis_path()
        from faster_whisper import WhisperModel

        kwargs: dict[str, Any] = {
            "device": device,
            "compute_type": compute_type,
            "num_workers": 1,
        }
        if device == "cpu":
            kwargs["cpu_threads"] = cpu_threads
        if strict_offline:
            return WhisperModel(model_size, local_files_only=True, **kwargs)
        try:
            return WhisperModel(model_size, local_files_only=True, **kwargs)
        except Exception:
            return WhisperModel(model_size, local_files_only=False, **kwargs)

    def ensure_loaded(
        self,
        *,
        model_size: str | None = None,
        requested_device: str | None = None,
        allow_llm_unload: bool = False,
    ) -> tuple[Any, SpeechVramPlan, str]:
        cfg = self._config.get()
        target_model = (model_size or cfg.speech.default_model or "small").strip().lower()
        plan = self._vram_coordinator.plan(
            requested_device=requested_device,
            allow_llm_unload=allow_llm_unload,
        )
        target_key = (target_model, plan.selected_device, plan.selected_compute_type)
        strict_offline = cfg.system.offline_mode == "strict"

        with self._lock:
            self._last_plan = plan
            if self._model is not None and self._loaded_key == target_key:
                self._last_used = self._clock()
                return self._model, plan, target_model

            builder = self._model_factory or self._build_default_model
            self._model = builder(
                target_model,
                plan.selected_device,
                plan.selected_compute_type,
                self._cpu_threads,
                strict_offline,
            )
            self._loaded_key = target_key
            self._last_used = self._clock()
            return self._model, plan, target_model

    def transcribe_buffer(
        self,
        audio_bytes: bytes,
        *,
        model_size: str | None = None,
        language: str | None = None,
        initial_prompt: str = "",
        hotwords: str = "",
        vad_parameters: dict[str, Any] | None = None,
        vad_filter: bool = True,
        requested_device: str | None = None,
        allow_llm_unload: bool = False,
    ) -> dict[str, Any]:
        """Run Faster-Whisper decoding and return raw text + segments + VRAM plan."""
        cfg = self._config.get()
        lang = (language or cfg.speech.language or "pt").strip()
        model, plan, active_model = self.ensure_loaded(
            model_size=model_size,
            requested_device=requested_device,
            allow_llm_unload=allow_llm_unload,
        )

        decode_kwargs: dict[str, Any] = {
            "language": lang,
            "beam_size": int(cfg.speech.beam_size),
            "best_of": int(cfg.speech.beam_size),
            "without_timestamps": False,
            "temperature": 0.0,
            "vad_filter": vad_filter,
            "condition_on_previous_text": False,
            "no_speech_threshold": float(cfg.speech.confidence_max_no_speech_prob),
            "compression_ratio_threshold": 2.3,
            "log_prob_threshold": -1.25,
        }
        if vad_parameters:
            decode_kwargs["vad_parameters"] = dict(vad_parameters)
        if initial_prompt:
            decode_kwargs["initial_prompt"] = initial_prompt
        if hotwords:
            decode_kwargs["hotwords"] = hotwords

        started = time.perf_counter()
        segments_iter, info = model.transcribe(io.BytesIO(audio_bytes), **decode_kwargs)

        collected: list[SpeechSegment] = []
        raw_parts: list[str] = []
        for seg in segments_iter:
            no_speech = float(getattr(seg, "no_speech_prob", 0.0) or 0.0)
            avg_lp = float(getattr(seg, "avg_logprob", 0.0) or 0.0)
            comp_ratio = float(getattr(seg, "compression_ratio", 1.0) or 1.0)
            if no_speech > 0.78 or avg_lp < -1.35:
                continue
            chunk = str(getattr(seg, "text", "") or "").strip()
            if not chunk:
                continue
            conf = _segment_confidence(avg_lp, no_speech, comp_ratio)
            collected.append(
                SpeechSegment(
                    start_s=max(0.0, float(getattr(seg, "start", 0.0) or 0.0)),
                    end_s=max(0.0, float(getattr(seg, "end", 0.0) or 0.0)),
                    text=chunk,
                    avg_logprob=round(avg_lp, 4),
                    no_speech_prob=round(no_speech, 4),
                    compression_ratio=round(comp_ratio, 4),
                    confidence=conf,
                )
            )
            raw_parts.append(chunk)

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        with self._lock:
            self._last_used = self._clock()
        return {
            "raw_text": " ".join(raw_parts).strip(),
            "segments": collected,
            "language": getattr(info, "language", None) or lang,
            "duration_s": round(float(getattr(info, "duration", 0.0) or 0.0), 2),
            "processing_ms": elapsed_ms,
            "model": active_model,
            "vram_plan": plan,
        }
