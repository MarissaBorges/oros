"""Multi-engine neural voice pipeline for OROS:
- Local STT: OpenJarvis Faster-Whisper (CPU int8)
- Online HD TTS: Microsoft Edge Multilingual Neural HD (verified live voices)
- Offline Local TTS: Piper ONNX Neural models downloaded in data/voices/
- Premium Cloud TTS: OpenJarvis ElevenLabsTTSBackend (eleven_multilingual_v2)
"""

from __future__ import annotations

import asyncio
import ctypes
import hashlib
import io
import json
import os
import posixpath
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import wave
from collections import OrderedDict
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from .speech.asr.correction import (
    ConservativePostCorrector,
    load_vocabulary,
    normalize_spoken_tech_text as _modular_normalize_spoken_tech_text,
    reassemble_spelled_sequences as _modular_reassemble_spelled_sequences,
)
from .speech.asr.whisper.engine import _segment_confidence
from .speech.pipeline import SpeechPipeline
from .config.config_manager import ConfigManager

ROOT = Path(__file__).resolve().parent.parent
VOICES_DIR = ROOT / "data" / "voices"
VOICE_SETTINGS_FILE = ROOT / "data" / "voice-settings.json"
UI_VOICE_LOCK_FILE = ROOT / "data" / "ui-voice-active.json"
ELEVENLABS_KEY_FILE = Path.home() / ".openjarvis" / "elevenlabs.key"


ALLOWED_WHISPER_MODELS = ("small", "base", "tiny", "medium")


def _normalize_whisper_model(name: str | None) -> str:
    val = (name or "").strip().lower()
    return val if val in ALLOWED_WHISPER_MODELS else "base"


def _resolve_default_whisper_model() -> str:
    env_val = os.getenv("OROS_WHISPER_MODEL", "").strip().lower()
    if env_val:
        return env_val
    if VOICE_SETTINGS_FILE.is_file():
        try:
            data = json.loads(VOICE_SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                saved = str(data.get("stt_model") or "").strip().lower()
                if saved in ALLOWED_WHISPER_MODELS:
                    return saved
        except (OSError, json.JSONDecodeError):
            pass
    return "base"


def _optimal_cpu_threads() -> int:
    env_threads = os.getenv("OROS_WHISPER_THREADS", "").strip()
    if env_threads:
        try:
            return max(1, int(env_threads))
        except ValueError:
            pass
    logical = os.cpu_count() or 4
    siblings_path = Path("/sys/devices/system/cpu/cpu0/topology/thread_siblings_list")
    threads_per_core = 1
    try:
        raw = siblings_path.read_text(encoding="utf-8").strip()
        if "," in raw:
            threads_per_core = len([p for p in raw.split(",") if p.strip()])
        elif "-" in raw:
            start_s, end_s = raw.split("-", 1)
            threads_per_core = max(1, int(end_s) - int(start_s) + 1)
    except (OSError, ValueError):
        threads_per_core = 2 if logical >= 8 else 1
    physical = max(2, logical // max(1, threads_per_core))
    return min(4, physical)


DEFAULT_WHISPER_MODEL = _resolve_default_whisper_model()
DEFAULT_TTS_VOICE = os.getenv("OROS_TTS_VOICE", "en-AU-WilliamMultilingualNeural")

_DEFAULT_SPEECH_VOCABULARY = load_vocabulary()
_DEFAULT_POST_CORRECTOR = ConservativePostCorrector(_DEFAULT_SPEECH_VOCABULARY)

WHISPER_PT_INITIAL_PROMPT = _DEFAULT_SPEECH_VOCABULARY.build_initial_prompt()
WHISPER_PT_HOTWORDS = _DEFAULT_SPEECH_VOCABULARY.build_hotwords()

# Every Edge voice below was verified live against `edge-tts --list-voices`.
EDGE_VOICES = [
    {"id": "en-AU-WilliamMultilingualNeural", "label": "William HD (Masculina · Tom Britânico / JARVIS · Padrão)", "engine": "edge", "local": False},
    {"id": "pt-BR-AntonioNeural", "label": "Antônio HD (Masculina · PT-BR Nativa & Natural)", "engine": "edge", "local": False},
    {"id": "pt-BR-ThalitaMultilingualNeural", "label": "Thalita HD (Feminina · PT-BR Multilíngue)", "engine": "edge", "local": False},
    {"id": "en-US-AndrewMultilingualNeural", "label": "Andrew HD (Masculina · Natural & Confiante)", "engine": "edge", "local": False},
    {"id": "en-US-BrianMultilingualNeural", "label": "Brian HD (Masculina · Calma & Conversacional)", "engine": "edge", "local": False},
    {"id": "fr-FR-RemyMultilingualNeural", "label": "Remy HD (Masculina · Suave & Culto)", "engine": "edge", "local": False},
    {"id": "en-US-AvaMultilingualNeural", "label": "Ava HD (Feminina · Expressiva & Natural)", "engine": "edge", "local": False},
    {"id": "en-US-EmmaMultilingualNeural", "label": "Emma HD (Feminina · Clara & Amigável)", "engine": "edge", "local": False},
    {"id": "pt-BR-FranciscaNeural", "label": "Francisca (Feminina · PT-BR Clássica)", "engine": "edge", "local": False},
]

PIPER_VOICE_LABELS = {
    "pt_BR-cadu-medium": "Cadu ⚡ Instantâneo (~150ms · 100% Local Offline PT-BR)",
    "pt_BR-faber-medium": "Faber ⚡ Instantâneo (~150ms · 100% Local Offline PT-BR)",
    "pt_BR-jeff-medium": "Jeff ⚡ Instantâneo (~150ms · Grave Local Offline PT-BR)",
}

ELEVENLABS_PRESETS = [
    {"id": "elevenlabs:JBFqnCBsd6RMkjVDRZzb", "label": "ElevenLabs · George (Britânico JARVIS · API)", "engine": "elevenlabs", "local": False},
    {"id": "elevenlabs:pNInz6obpgDQGcFmaJgB", "label": "ElevenLabs · Adam (Profunda & Natural · API)", "engine": "elevenlabs", "local": False},
    {"id": "elevenlabs:EXAVITQu4vr4xnSDxMaL", "label": "ElevenLabs · Sarah (Natural & Suave · API)", "engine": "elevenlabs", "local": False},
]

_HALLUCINATIONS = {
    "legendas pela comunidade amara.org",
    "obrigado por assistir",
    "obrigado por assistir!",
    "obrigada por assistir",
    "obrigada por assistir!",
    "inscreva-se no canal",
    "subtitles by the amara.org community",
    "tchau",
    "e aí?",
    "e aí!",
    "o que é isso?",
    "o que é?",
    "vamos!",
    "um, um, um...",
    "...",
    ".",
}

_PHONETIC_FIXES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bol[aá][\s\-]+los\b", re.IGNORECASE), "Olá, OROS"),
    (re.compile(r"\b(?:hor[oó]is|horos|h[oó]ros|[oó]ros|or[oó]s|joros|horus|h[oó]rus|oros)\b", re.IGNORECASE), "OROS"),
    (re.compile(r"\bque\s+oras\b", re.IGNORECASE), "que horas"),
    (re.compile(r"\bquais\s+oras\b", re.IGNORECASE), "quais horas"),
    (re.compile(r"\bque\s+ora\s+[eé]\b", re.IGNORECASE), "que horas são"),
    (re.compile(r"\bcintinel\b", re.IGNORECASE), "Sentinel"),
    (re.compile(r"\bantigravidade\b", re.IGNORECASE), "Antigravity"),
]


_SINGLE_LETTER_MAP: dict[str, str] = {
    **{chr(c): chr(c) for c in range(ord("a"), ord("z") + 1)},
    "á": "a",
    "à": "a",
    "é": "e",
    "ê": "e",
    "í": "i",
    "ó": "o",
    "ô": "o",
    "ú": "u",
}

_UNAMBIGUOUS_LETTER_NAMES: dict[str, str] = {
    "bê": "b",
    "cê": "c",
    "dê": "d",
    "efe": "f",
    "éfe": "f",
    "gê": "g",
    "agá": "h",
    "jota": "j",
    "ká": "k",
    "eme": "m",
    "ene": "n",
    "pê": "p",
    "quê": "q",
    "erre": "r",
    "tê": "t",
    "vê": "v",
    "dáblio": "w",
    "dábliu": "w",
    "xis": "x",
    "ípsilon": "y",
    "ipsilon": "y",
    "zê": "z",
}

_STANDALONE_LETTER_MAP: dict[str, str] = {**_SINGLE_LETTER_MAP, **_UNAMBIGUOUS_LETTER_NAMES}
_CUED_LETTER_MAP: dict[str, str] = {
    **_STANDALONE_LETTER_MAP,
    "ele": "l",
    "éle": "l",
    "esse": "s",
    "cá": "k",
    "ka": "k",
    "aga": "h",
}

_UPPER_TECH_ACRONYMS = {
    "cli", "ssh", "api", "url", "sql", "cpu", "gpu", "tts",
    "stt", "vad", "ram", "ssd", "usb", "pdf", "html", "css", "json", "yaml",
}
_CONSONANT_LETTERS = set("bcdfghjklmnpqrstvwxyz")
_UNIX_PATH_ROOTS = {
    "home", "dev", "tmp", "etc", "var", "usr", "opt", "root",
    "mnt", "srv", "borges", "oros", "cache", "config", "local",
}

_STANDALONE_TOK_PATTERN = "|".join(
    sorted((re.escape(k) for k in _STANDALONE_LETTER_MAP), key=len, reverse=True)
)
_CUED_TOK_PATTERN = "|".join(
    sorted((re.escape(k) for k in _CUED_LETTER_MAP), key=len, reverse=True)
)

_CUED_DOT_SPELL_RE = re.compile(
    rf"(?P<prefix>(?:^|(?<=\s)|(?<=[a-z0-9À-ÿ]))(?:ponto\b|\.)[ \t]*)"
    rf"(?P<seq>(?:{_CUED_TOK_PATTERN})(?:(?:[ \t]*[, \-]+[ \t]*|[ \t]+)(?:{_CUED_TOK_PATTERN}))+)"
    rf"(?![A-Za-z0-9À-ÿ])",
    re.IGNORECASE,
)
_EXPLICIT_SPELL_CUE_RE = re.compile(
    rf"(?P<cue>\b(?:soletrando|se\s+escreve|com\s+as\s+letras)[ \t:]+)"
    rf"(?P<seq>(?:{_CUED_TOK_PATTERN})(?:(?:[ \t]*[, \-]+[ \t]*|[ \t]+)(?:{_CUED_TOK_PATTERN}))+)"
    rf"(?![A-Za-z0-9À-ÿ])",
    re.IGNORECASE,
)
_STANDALONE_SPELL_RE = re.compile(
    rf"(?<![A-Za-z0-9À-ÿ./-])"
    rf"(?P<seq>(?:{_STANDALONE_TOK_PATTERN})(?:(?:[ \t]*[, \-]+[ \t]*|[ \t]+)(?:{_STANDALONE_TOK_PATTERN})){{2,}})"
    rf"(?![A-Za-z0-9À-ÿ])",
    re.IGNORECASE,
)
_SPOKEN_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9/_-])barra\s+([A-Za-z0-9._-]+(?:\s+barra\s+[A-Za-z0-9._-]+)*)",
    re.IGNORECASE,
)


def _format_joined_letters(letters: str, *, upper_acronyms: bool = True) -> str:
    if upper_acronyms and letters in _UPPER_TECH_ACRONYMS:
        return letters.upper()
    return letters


def _reassemble_spelled_sequences(text: str) -> str:
    """Delegate spelled PT-BR letter reassembly to modular backend.speech."""
    return _modular_reassemble_spelled_sequences(text)


def normalize_spoken_tech_text(text: str) -> str:
    """Delegate PT-BR spoken tech normalization to modular backend.speech."""
    return _modular_normalize_spoken_tech_text(text)


def clean_transcript(raw_text: str) -> str:
    """Delegate conservative post-correction & hallucination filtering to backend.speech."""
    return _DEFAULT_POST_CORRECTOR.process(raw_text).corrected_text

_STT_LOCK = threading.Lock()
_STT_BACKEND: Any = None
_SPEECH_PIPELINE: SpeechPipeline | None = None


def _get_speech_pipeline() -> SpeechPipeline:
    global _SPEECH_PIPELINE
    if _SPEECH_PIPELINE is None:
        with _STT_LOCK:
            if _SPEECH_PIPELINE is None:
                config = ConfigManager(legacy_json_path=None)
                config.load()
                _SPEECH_PIPELINE = SpeechPipeline(config)
    return _SPEECH_PIPELINE
_STT_LOADING = False
_STT_ERROR = ""
_STT_ACTIVE_MODEL = DEFAULT_WHISPER_MODEL
_STT_ACTIVE_DEVICE = os.getenv("OROS_WHISPER_DEVICE", "cpu").strip().lower() or "cpu"
_STT_ACTIVE_COMPUTE = os.getenv("OROS_WHISPER_COMPUTE", "int8").strip().lower() or "int8"

_PIPER_LOCK = threading.Lock()
_PIPER_MODELS: dict[str, Any] = {}

_TTS_CACHE_LOCK = threading.Lock()
_TTS_CACHE: OrderedDict[str, tuple[bytes, str, str, str]] = OrderedDict()
_TTS_CACHE_MAX = 48


def _installed_piper_voices() -> list[dict[str, Any]]:
    voices: list[dict[str, Any]] = []
    if not VOICES_DIR.is_dir():
        return voices
    for onnx in sorted(VOICES_DIR.glob("*.onnx")):
        stem = onnx.stem
        voices.append({
            "id": f"piper:{stem}",
            "label": PIPER_VOICE_LABELS.get(stem, f"{stem} (100% Local Offline)"),
            "engine": "piper",
            "local": True,
            "path": str(onnx),
            "size_mb": round(onnx.stat().st_size / (1024 * 1024), 1),
        })
    return voices


def get_elevenlabs_api_key() -> str:
    env_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    if env_key:
        return env_key
    try:
        if ELEVENLABS_KEY_FILE.is_file():
            return ELEVENLABS_KEY_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        pass
    return ""


def save_elevenlabs_api_key(api_key: str) -> None:
    clean = (api_key or "").strip()
    ELEVENLABS_KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not clean:
        ELEVENLABS_KEY_FILE.unlink(missing_ok=True)
        return
    ELEVENLABS_KEY_FILE.write_text(clean, encoding="utf-8")
    try:
        os.chmod(ELEVENLABS_KEY_FILE, 0o600)
    except OSError:
        pass


def load_voice_config() -> dict[str, Any]:
    default = {
        "voice": DEFAULT_TTS_VOICE,
        "rate": "+2%",
        "elevenlabs_voice_id": "JBFqnCBsd6RMkjVDRZzb",
        "stt_model": "base",
        "asr_engine": "nemotron",
    }
    if VOICE_SETTINGS_FILE.is_file():
        try:
            data = json.loads(VOICE_SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                default.update(data)
        except (OSError, json.JSONDecodeError):
            pass
    default["stt_model"] = _normalize_whisper_model(str(default.get("stt_model") or "base"))
    default["elevenlabs_configured"] = bool(get_elevenlabs_api_key())
    return default


def save_voice_config(
    *,
    voice: str | None = None,
    rate: str | None = None,
    elevenlabs_api_key: str | None = None,
    elevenlabs_voice_id: str | None = None,
    stt_model: str | None = None,
    asr_engine: str | None = None,
    _sync_user: bool = True,
) -> dict[str, Any]:
    global _STT_BACKEND, _STT_ACTIVE_MODEL, DEFAULT_WHISPER_MODEL
    cfg = load_voice_config()
    cfg.pop("elevenlabs_configured", None)
    voice_or_rate_changed = False
    stt_changed = False
    asr_engine_changed = False
    if voice is not None and voice.strip():
        new_voice = voice.strip()
        cfg["voice"] = new_voice
        voice_or_rate_changed = True
    if rate is not None and rate.strip():
        cfg["rate"] = rate.strip()
        voice_or_rate_changed = True
    if elevenlabs_voice_id is not None and elevenlabs_voice_id.strip():
        cfg["elevenlabs_voice_id"] = elevenlabs_voice_id.strip()
    if elevenlabs_api_key is not None:
        save_elevenlabs_api_key(elevenlabs_api_key)
    if stt_model is not None and stt_model.strip():
        normalized_stt = _normalize_whisper_model(stt_model)
        if cfg.get("stt_model") != normalized_stt:
            stt_changed = True
        cfg["stt_model"] = normalized_stt

    if asr_engine is not None and asr_engine.strip().lower() in {"faster-whisper", "nemotron"}:
        normalized_engine = asr_engine.strip().lower()
        if cfg.get("asr_engine") != normalized_engine:
            asr_engine_changed = True
        cfg["asr_engine"] = normalized_engine

    if voice_or_rate_changed:
        from .voice_manager.config import get_voice_configuration_manager

        get_voice_configuration_manager().update_selection(
            voice_id=cfg["voice"] if voice is not None else None,
            rate=cfg["rate"] if rate is not None else None,
            validate_capabilities=True,
        )

    VOICE_SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = VOICE_SETTINGS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, VOICE_SETTINGS_FILE)

    if stt_changed:
        active_model = _resolve_default_whisper_model()
        with _STT_LOCK:
            _STT_BACKEND = None
            DEFAULT_WHISPER_MODEL = active_model
            _STT_ACTIVE_MODEL = active_model
        if _SPEECH_PIPELINE is not None:
            _SPEECH_PIPELINE.unload()

    if voice_or_rate_changed:
        with _EDGE_COOLDOWN_LOCK:
            _EDGE_COOLDOWN_UNTIL.clear()
            _EDGE_CONSECUTIVE_FAILS.clear()
        with _TTS_CACHE_LOCK:
            _TTS_CACHE.clear()

    if _sync_user and (voice_or_rate_changed or stt_changed or asr_engine_changed or asr_engine is not None):
        try:
            from .user_prefs import save_user_preferences

            save_user_preferences(
                {
                    "voice": cfg["voice"],
                    "rate": cfg["rate"],
                    "sttModel": cfg["stt_model"],
                    "asrEngine": cfg["asr_engine"],
                },
                sync_voice=False,
            )
        except Exception:
            pass

    if stt_changed or asr_engine_changed:
        warmup_stt_async()

    return load_voice_config()


def list_all_voices() -> list[dict[str, Any]]:
    voices: list[dict[str, Any]] = []
    voices.extend(EDGE_VOICES)
    voices.extend(_installed_piper_voices())
    has_el = bool(get_elevenlabs_api_key())
    for preset in ELEVENLABS_PRESETS:
        voices.append({**preset, "configured": has_el})
    return voices


def _preload_venv_cuda_libs() -> None:
    """Best-effort preload of pip-installed NVIDIA cuBLAS 12 / cuDNN libs from the active venv."""
    py_ver = f"python{sys.version_info.major}.{sys.version_info.minor}"
    candidates = [
        Path(sys.prefix) / "lib" / py_ver / "site-packages" / "nvidia" / "cublas" / "lib" / "libcublasLt.so.12",
        Path(sys.prefix) / "lib" / py_ver / "site-packages" / "nvidia" / "cublas" / "lib" / "libcublas.so.12",
        Path(sys.prefix) / "lib" / py_ver / "site-packages" / "nvidia" / "cudnn" / "lib" / "libcudnn.so.9",
        Path("/opt/cuda/lib64/libcublasLt.so.12"),
        Path("/opt/cuda/lib64/libcublas.so.12"),
    ]
    for lib_path in candidates:
        if lib_path.is_file():
            try:
                ctypes.CDLL(str(lib_path), mode=ctypes.RTLD_GLOBAL)
            except OSError:
                pass


def _cuda_cublas12_available() -> bool:
    _preload_venv_cuda_libs()
    try:
        ctypes.CDLL("libcublas.so.12")
        return True
    except OSError:
        return False


def _free_gpu_vram_mib() -> int:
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


def _resolve_whisper_runtime() -> tuple[str, str]:
    """Select Faster-Whisper device/compute type with safe CPU int8 fallback."""
    req_device = (os.getenv("OROS_WHISPER_DEVICE", "cpu") or "cpu").strip().lower()
    req_compute = (os.getenv("OROS_WHISPER_COMPUTE", "") or "").strip().lower()

    if req_device in {"cuda", "auto"}:
        try:
            import ctranslate2

            has_gpu = ctranslate2.get_cuda_device_count() > 0
        except Exception:
            has_gpu = False
        if has_gpu and _cuda_cublas12_available():
            if req_device == "cuda" or _free_gpu_vram_mib() >= 1400:
                return "cuda", req_compute or "int8_float16"
        return "cpu", "int8"

    return "cpu", req_compute or "int8"


def _get_stt_backend() -> Any:
    global _STT_BACKEND, _STT_LOADING, _STT_ERROR, _STT_ACTIVE_MODEL, _STT_ACTIVE_DEVICE, _STT_ACTIVE_COMPUTE, DEFAULT_WHISPER_MODEL
    active_model = _resolve_default_whisper_model()
    if _STT_BACKEND is not None and getattr(_STT_BACKEND, "_model_size", "") == active_model:
        return _STT_BACKEND
    with _STT_LOCK:
        active_model = _resolve_default_whisper_model()
        if _STT_BACKEND is not None and getattr(_STT_BACKEND, "_model_size", "") == active_model:
            return _STT_BACKEND
        _STT_LOADING = True
        try:
            from backend.speech.asr.whisper.engine import FasterWhisperEngine

            device, compute_type = _resolve_whisper_runtime()
            cpu_threads = _optimal_cpu_threads()
            os.environ.setdefault("OMP_NUM_THREADS", str(cpu_threads))
            os.environ.setdefault("OPENBLAS_NUM_THREADS", str(cpu_threads))

            pipeline = _get_speech_pipeline()
            model, plan, active_model_name = pipeline.engine.ensure_loaded(
                model_size=active_model,
                requested_device=device,
            )

            _STT_BACKEND = pipeline.engine
            DEFAULT_WHISPER_MODEL = active_model
            _STT_ACTIVE_MODEL = active_model
            _STT_ACTIVE_DEVICE = device
            _STT_ACTIVE_COMPUTE = compute_type
            _STT_ERROR = ""
            return _STT_BACKEND
        except Exception as exc:
            _STT_ERROR = str(exc)
            raise
        finally:
            _STT_LOADING = False


def warmup_stt_async() -> bool:
    warmup_tts_async()
    if str(load_voice_config().get("asr_engine") or "nemotron") == "nemotron":
        try:
            from .speech.realtime.nemotron_asr import get_nemotron_worker_client

            return get_nemotron_worker_client().warmup_async()
        except Exception:
            return False
    if _SPEECH_PIPELINE is not None and _SPEECH_PIPELINE.status()["loaded"]:
        return True
    if _STT_LOADING:
        return False

    def _load() -> None:
        global _STT_LOADING, _STT_ERROR
        _STT_LOADING = True
        try:
            _get_speech_pipeline().engine.ensure_loaded(model_size=_resolve_default_whisper_model())
            _STT_ERROR = ""
        except Exception as exc:
            _STT_ERROR = str(exc)
        finally:
            _STT_LOADING = False

    threading.Thread(target=_load, name="oros-stt-warmup", daemon=True).start()
    return True


_TTS_LOOP_LOCK = threading.Lock()
_TTS_LOOP: asyncio.AbstractEventLoop | None = None
_EDGE_COOLDOWN_LOCK = threading.Lock()
_EDGE_COOLDOWN_UNTIL: dict[str, float] = {}
_EDGE_CONSECUTIVE_FAILS: dict[str, int] = {}
_EDGE_FAIL_THRESHOLD = 2
_EDGE_COOLDOWN_SECONDS = 12.0
_EDGE_SEM_LOCK = threading.Lock()
_EDGE_SEM_LOOP: asyncio.AbstractEventLoop | None = None
_EDGE_SEM: asyncio.Semaphore | None = None
_UI_LOCK_WRITE_LOCK = threading.Lock()


def set_ui_voice_active(
    active: bool,
    *,
    ttl_seconds: float = 18.0,
    source: str = "ui",
) -> dict[str, Any]:
    """Publish ephemeral UI voice activity state so the global wake daemon yields cleanly."""
    now = time.time()
    ttl = max(2.0, min(60.0, float(ttl_seconds)))
    payload = {
        "active": bool(active),
        "expires_at": (now + ttl) if active else 0.0,
        "updated_at": now,
        "source": str(source or "ui")[:32],
    }
    with _UI_LOCK_WRITE_LOCK:
        UI_VOICE_LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = UI_VOICE_LOCK_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, UI_VOICE_LOCK_FILE)
    return payload


def is_ui_voice_active() -> bool:
    """Return True if the browser UI recently captured or spoke audio within its TTL."""
    if not UI_VOICE_LOCK_FILE.is_file():
        return False
    try:
        data = json.loads(UI_VOICE_LOCK_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not data.get("active"):
            return False
        return time.time() < float(data.get("expires_at") or 0.0)
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return False


def _edge_in_cooldown(voice: str) -> bool:
    with _EDGE_COOLDOWN_LOCK:
        return time.monotonic() < _EDGE_COOLDOWN_UNTIL.get(voice, 0.0)


def _mark_edge_succeeded(voice: str) -> None:
    with _EDGE_COOLDOWN_LOCK:
        _EDGE_CONSECUTIVE_FAILS.pop(voice, None)
        _EDGE_COOLDOWN_UNTIL.pop(voice, None)


def _mark_edge_failed(voice: str) -> None:
    with _EDGE_COOLDOWN_LOCK:
        fails = _EDGE_CONSECUTIVE_FAILS.get(voice, 0) + 1
        _EDGE_CONSECUTIVE_FAILS[voice] = fails
        if fails >= _EDGE_FAIL_THRESHOLD:
            _EDGE_COOLDOWN_UNTIL[voice] = time.monotonic() + _EDGE_COOLDOWN_SECONDS


def _get_edge_semaphore() -> asyncio.Semaphore:
    """Serialize active Edge WebSockets per event loop so overlapping speech does not drop connections."""
    global _EDGE_SEM_LOOP, _EDGE_SEM
    loop = asyncio.get_running_loop()
    with _EDGE_SEM_LOCK:
        if _EDGE_SEM is None or _EDGE_SEM_LOOP is not loop:
            _EDGE_SEM = asyncio.Semaphore(1)
            _EDGE_SEM_LOOP = loop
        return _EDGE_SEM


def _get_tts_loop() -> asyncio.AbstractEventLoop:
    """Dedicated background asyncio loop keeping IPv4 DNS + TLS warm."""
    global _TTS_LOOP
    with _TTS_LOOP_LOCK:
        if _TTS_LOOP is not None and _TTS_LOOP.is_running():
            return _TTS_LOOP
        loop = asyncio.new_event_loop()

        def _runner() -> None:
            asyncio.set_event_loop(loop)
            loop.run_forever()

        threading.Thread(target=_runner, name="oros-tts-loop", daemon=True).start()
        _TTS_LOOP = loop
        return loop


def warmup_tts_async() -> bool:
    """Pre-warm only the selected Piper model and the Edge TTS loop."""
    def _warm() -> None:
        try:
            _get_tts_loop()
            from .voice_manager import get_voice_configuration_manager

            active = get_voice_configuration_manager().get().voice_id
            if active.startswith("piper:"):
                _synthesize_piper_local("Pronto.", active.split(":", 1)[1].strip())
            else:
                try:
                    socket.getaddrinfo("speech.platform.bing.com", 443, socket.AF_INET)
                except OSError:
                    pass
        except Exception:
            pass

    threading.Thread(target=_warm, name="oros-tts-warmup", daemon=True).start()
    return True


def voice_status() -> dict[str, Any]:
    stt_installed = False
    try:
        import faster_whisper  # noqa: F401
        stt_installed = True
    except ImportError:
        pass

    edge_installed = False
    try:
        import edge_tts  # noqa: F401
        edge_installed = True
    except ImportError:
        pass

    piper_installed = False
    try:
        import piper  # noqa: F401
        piper_installed = True
    except ImportError:
        pass

    cfg = load_voice_config()
    from .voice_manager import get_voice_configuration_manager

    active_voice = get_voice_configuration_manager().get()
    cfg["voice"] = active_voice.voice_id
    cfg["rate"] = active_voice.rate_percent
    local_piper = _installed_piper_voices()
    speech_info = _SPEECH_PIPELINE.status() if _SPEECH_PIPELINE is not None else None
    model_loaded = bool(speech_info and speech_info["loaded"])
    active_stt_model = _resolve_default_whisper_model()
    asr_engine = str(cfg.get("asr_engine") or "nemotron")
    if asr_engine == "nemotron":
        from .speech.realtime.nemotron_asr import get_nemotron_worker_client

        nemo_client = get_nemotron_worker_client()
        stt_info = {
            "available": nemo_client._python_path.exists(),
            "engine": "nemotron",
            "model": "nemotron-0.6b",
            "stt_model": cfg.get("stt_model", active_stt_model),
            "available_models": ["small", "base"],
            "device": "cpu",
            "compute_type": "fp32",
            "loaded": nemo_client.is_ready,
            "loading": nemo_client.is_loading,
            "error": nemo_client.last_error,
        }
    else:
        stt_info = {
            "available": stt_installed,
            "engine": "faster-whisper",
            "model": _STT_ACTIVE_MODEL if model_loaded else active_stt_model,
            "stt_model": cfg.get("stt_model", active_stt_model),
            "available_models": ["small", "base"],
            "device": speech_info["device"] if speech_info else _STT_ACTIVE_DEVICE,
            "compute_type": speech_info["compute_type"] if speech_info else _STT_ACTIVE_COMPUTE,
            "loaded": model_loaded,
            "loading": _STT_LOADING,
            "error": _STT_ERROR,
        }
    return {
        "ok": True,
        "stt": stt_info,
        "tts": {
            "available": edge_installed or (piper_installed and bool(local_piper)),
            "engines": {
                "edge": edge_installed,
                "piper_local": piper_installed and bool(local_piper),
                "elevenlabs": bool(get_elevenlabs_api_key()),
            },
            "active_voice": active_voice.voice_id,
            "default_voice": DEFAULT_TTS_VOICE,
            "local_models_count": len(local_piper),
            "voices": list_all_voices(),
            "config": cfg,
            "active_voice_config": active_voice.model_dump(),
        },
        "ffmpeg": bool(shutil.which("ffmpeg")),
    }


def _convert_to_wav_16k(audio_bytes: bytes, source_ext: str) -> bytes:
    """Fallback container converter to 16kHz mono WAV when direct PyAV decoding fails."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return audio_bytes
    suffix = f".{source_ext.lstrip('.')}" if source_ext else ".webm"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as src_file:
        src_file.write(audio_bytes)
        src_path = Path(src_file.name)
    dst_path = src_path.with_name(src_path.stem + "_clean.wav")
    try:
        proc = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-i",
                str(src_path),
                "-ar",
                "16000",
                "-ac",
                "1",
                "-f",
                "wav",
                str(dst_path),
            ],
            capture_output=True,
            timeout=15,
        )
        if proc.returncode == 0 and dst_path.is_file() and dst_path.stat().st_size > 44:
            return dst_path.read_bytes()
        return audio_bytes
    except (OSError, subprocess.TimeoutExpired):
        return audio_bytes
    finally:
        src_path.unlink(missing_ok=True)
        dst_path.unlink(missing_ok=True)


def _collect_valid_segments(
    segments_iter: Any,
    *,
    confidence_out: list[float] | None = None,
) -> list[str]:
    valid_chunks: list[str] = []
    for seg in segments_iter:
        no_speech = float(getattr(seg, "no_speech_prob", 0.0) or 0.0)
        avg_lp = float(getattr(seg, "avg_logprob", 0.0) or 0.0)
        comp_ratio = float(getattr(seg, "compression_ratio", 1.0) or 1.0)
        if no_speech > 0.78 or avg_lp < -1.35:
            continue
        chunk = (seg.text or "").strip()
        if chunk:
            valid_chunks.append(chunk)
            if confidence_out is not None:
                confidence_out.append(_segment_confidence(avg_lp, no_speech, comp_ratio))
    return valid_chunks


def transcribe_audio(
    audio_bytes: bytes,
    *,
    mime_type: str = "audio/webm",
    language: str = "pt",
    wake_mode: bool = False,
) -> dict[str, Any]:
    """Legacy API facade for the modular speech pipeline."""
    if not audio_bytes or len(audio_bytes) < 256:
        return {"ok": True, "text": "", "empty": True, "duration_ms": 0}

    folded_mime = (mime_type or "").lower()
    ext = "ogg" if "ogg" in folded_mime else "wav" if "wav" in folded_mime else (
        "mp4" if "mp4" in folded_mime or "m4a" in folded_mime else
        "mp3" if "mpeg" in folded_mime or "mp3" in folded_mime else "webm"
    )
    started = time.perf_counter()
    asr_engine = str(load_voice_config().get("asr_engine") or "nemotron")
    if asr_engine == "nemotron":
        try:
            from .speech.realtime.nemotron_asr import get_nemotron_worker_client

            wav_payload = audio_bytes if ext == "wav" else _convert_to_wav_16k(audio_bytes, ext)
            with wave.open(io.BytesIO(wav_payload), "rb") as wf:
                sr = wf.getframerate()
                ch = wf.getnchannels()
                sw = wf.getsampwidth()
                pcm_bytes = wf.readframes(wf.getnframes())
            if sr != 16000 or ch != 1 or sw != 2:
                wav_16k = _convert_to_wav_16k(wav_payload, "wav")
                with wave.open(io.BytesIO(wav_16k), "rb") as wf:
                    sr = wf.getframerate()
                    pcm_bytes = wf.readframes(wf.getnframes())
            duration_s = round(len(pcm_bytes) / max(1, sr * 2), 2)
            if not pcm_bytes or len(pcm_bytes) < 640:
                return {"ok": True, "text": "", "empty": True, "duration_s": 0.0, "engine": "nemotron"}
            lang_code = "pt-BR" if language in ("auto", "pt", "") else "en-US"
            reply = get_nemotron_worker_client().transcribe_pcm(pcm_bytes, lang=lang_code)
            raw_text = str(reply.get("text") or "").strip()
            correction = _DEFAULT_POST_CORRECTOR.process(raw_text)
            final_text = correction.corrected_text
            return {
                "ok": True,
                "text": final_text,
                "raw_text": raw_text,
                "empty": not bool(final_text),
                "language": "pt" if lang_code == "pt-BR" else "en",
                "duration_s": duration_s,
                "processing_ms": int((time.perf_counter() - started) * 1000),
                "confidence": 0.94 if final_text else 0.0,
                "requires_confirmation": False,
                "confirmation_prompt": None,
                "edits_count": len(correction.edits),
                "engine": "nemotron",
                "model": "nemotron-0.6b",
                "device": "cpu",
                "compute_type": "fp32",
            }
        except Exception as exc:
            print(f"[OROS Nemotron] erro, usando fallback: {exc}", flush=True)

    try:
        result = _get_speech_pipeline().transcribe(
            audio_bytes,
            model_size=_resolve_default_whisper_model(),
            language=language,
            initial_prompt="Conversa em português do Brasil.",
            **({"hotwords": "OROS"} if wake_mode else {}),
            convert_fallback=(
                None if ext == "wav" else lambda payload: _convert_to_wav_16k(payload, ext)
            ),
        )
        return {
            "ok": result.ok,
            "text": result.text,
            "raw_text": result.raw_text,
            "empty": result.empty,
            "language": result.language,
            "duration_s": result.duration_s,
            "processing_ms": int((time.perf_counter() - started) * 1000),
            "confidence": result.confidence,
            "requires_confirmation": result.requires_confirmation,
            "confirmation_prompt": result.confirmation_prompt,
            "edits_count": len(result.correction.edits) if result.correction else 0,
            "engine": "faster-whisper",
            "model": result.model,
            "device": result.device,
            "compute_type": result.compute_type,
            **({"error": result.error} if result.error else {}),
        }
    except Exception as exc:
        return {"ok": False, "text": "", "error": f"Falha na transcrição local: {exc}"}


_ROMAN_TECH_UPPER_MAP = {
    "UI": "U-I",
    "CI": "C-I",
    "CD": "C-D",
    "MD": "M-D",
    "ML": "M-L",
    "DL": "D-L",
    "CL": "C-L",
    "LX": "L-X",
    "CM": "C-M",
    "DM": "D-M",
    "MI": "M-I",
    "DI": "D-I",
    "CV": "C-V",
    "LI": "L-I",
}
_ROMAN_TECH_UPPER_RE = re.compile(r"\b(?:" + "|".join(_ROMAN_TECH_UPPER_MAP) + r")\b")
_PIPER_PHONETIC_MAP = {
    "arch linux": "Ártch Línucs",
    "hyprland": "Háiperlend",
    "pipewire": "Páipe Uáier",
    "openjarvis": "Ôupen Járvis",
    "whisper": "Uísper",
    "antigravity": "Antigráviti",
    "python": "Páiton",
    "markdown": "Márk daun",
    "tailwind": "Têil uínd",
    "obsidian": "Obsídian",
}
_PIPER_PHONETIC_RE = re.compile(
    r"\b(?:arch linux|hyprland|pipewire|openjarvis|whisper|antigravity|python|markdown|tailwind|obsidian)\b",
    re.IGNORECASE,
)
_ABS_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9:/])/(?:home|root|usr|etc|var|tmp|opt|mnt|media|srv)(?:/[^\s),;:\"']+)*"
)


def _humanize_abs_path(match: re.Match[str]) -> str:
    raw = match.group(0)
    stripped = raw.rstrip(".,;:!?")
    punct = raw[len(stripped):]
    clean_path = stripped.rstrip("/")
    base = posixpath.basename(clean_path) or clean_path.strip("/")
    return f"{base}{punct}"


def clean_for_speech(text: str, max_chars: int = 1200, *, for_piper: bool = False) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"```[\s\S]*?```", " Veja o código exibido na tela. ", text)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1", cleaned)
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    cleaned = re.sub(r"^#{1,6}\s+", "", cleaned, flags=re.MULTILINE)

    cleaned = re.sub(r"\bCI\s*/\s*CD\b", "C-I e C-D", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bUI\s*/\s*UX\b", "U-I e U-X", cleaned, flags=re.IGNORECASE)
    cleaned = _ABS_PATH_RE.sub(_humanize_abs_path, cleaned)

    cleaned = re.sub(r"->|=>|//|\|", ", ", cleaned)
    cleaned = re.sub(r"(?<=\w)_(?=\w)", " ", cleaned)
    cleaned = re.sub(r"[*_~>]+", " ", cleaned)

    cleaned = re.sub(r"\bcli\b", "C-L-I", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bagy\b", "A-G-Y", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\boros\b", "Óros", cleaned, flags=re.IGNORECASE)
    cleaned = _ROMAN_TECH_UPPER_RE.sub(lambda m: _ROMAN_TECH_UPPER_MAP[m.group(0)], cleaned)

    if for_piper:
        cleaned = _PIPER_PHONETIC_RE.sub(
            lambda m: _PIPER_PHONETIC_MAP[m.group(0).casefold()],
            cleaned,
        )

    cleaned = re.sub(r"[,;]\s+(senhor\b)", r" \1", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_chars:
        cutoff = cleaned.rfind(".", 0, max_chars)
        cleaned = cleaned[: cutoff + 1] if cutoff > max_chars // 2 else cleaned[:max_chars]
    return cleaned


async def _synthesize_edge_tts(text: str, voice: str, rate: str) -> bytes:
    import aiohttp
    import edge_tts

    retry_delays = (0.3, 0.8)
    last_exc: Exception | None = None
    async with _get_edge_semaphore():
        for attempt in range(3):
            # Fresh IPv4 connector per call (edge-tts closes the connector when its ClientSession exits)
            # Forces AF_INET to bypass broken IPv6 routes that caused 7-15s hangs.
            connector = aiohttp.TCPConnector(family=socket.AF_INET, ttl_dns_cache=600)
            try:
                communicate = edge_tts.Communicate(
                    text=text,
                    voice=voice,
                    rate=rate,
                    connector=connector,
                    connect_timeout=8,
                    receive_timeout=15,
                )
                chunks: list[bytes] = []
                async for chunk in communicate.stream():
                    if chunk.get("type") == "audio":
                        chunks.append(chunk["data"])
                audio = b"".join(chunks)
                if audio:
                    return audio
                last_exc = RuntimeError("Edge TTS retornou áudio vazio")
            except Exception as exc:
                last_exc = exc
            finally:
                if not connector.closed:
                    await connector.close()
            if attempt < len(retry_delays):
                await asyncio.sleep(retry_delays[attempt])

    assert last_exc is not None
    raise last_exc


def _run_edge_tts_sync(text: str, voice: str, rate: str, timeout: float = 22.0) -> bytes:
    loop = _get_tts_loop()
    fut = asyncio.run_coroutine_threadsafe(_synthesize_edge_tts(text, voice, rate), loop)
    return fut.result(timeout=timeout)


def stream_speech_chunks(
    text: str,
    *,
    voice: str = "",
    rate: str = "",
) -> tuple[Iterator[bytes], str]:
    """Stream the centrally selected voice without provider substitution."""
    from .voice_manager import get_voice_configuration_manager, get_voice_manager

    selected = get_voice_configuration_manager().get()
    if (voice and voice != selected.voice_id) or (rate and rate != selected.rate_percent):
        raise ValueError("Requested voice/rate differs from Config.")
    mime = "audio/wav" if selected.provider_id in {"piper", "simulated"} else "audio/mpeg"
    return get_voice_manager().stream(text), mime


def _rate_to_length_scale(rate: str) -> float:
    """Convert Edge-style rate string ('+6%', '-5%') into Piper length_scale (lower = faster)."""
    m = re.match(r"^\s*([+-]?\d+)\s*%\s*$", rate or "")
    if not m:
        return 0.96
    pct = max(-35, min(50, int(m.group(1))))
    return round(1.0 / (1.0 + pct / 100.0), 3)


def _synthesize_piper_local(text: str, model_stem: str, rate: str = "+2%") -> bytes:
    from piper import PiperVoice, SynthesisConfig

    onnx_path = VOICES_DIR / f"{model_stem}.onnx"
    if not onnx_path.is_file():
        available = _installed_piper_voices()
        if not available:
            raise FileNotFoundError(f"Modelo Piper local não encontrado: {model_stem}")
        onnx_path = Path(available[0]["path"])
        model_stem = onnx_path.stem

    with _PIPER_LOCK:
        voice = _PIPER_MODELS.get(model_stem)
        if voice is None:
            voice = PiperVoice.load(str(onnx_path))
            _PIPER_MODELS[model_stem] = voice

    syn_cfg = SynthesisConfig(
        length_scale=_rate_to_length_scale(rate),
        noise_scale=0.667,
        noise_w_scale=0.8,
    )
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        voice.synthesize_wav(text, wf, syn_config=syn_cfg)
    return buf.getvalue()


def _synthesize_elevenlabs(text: str, voice_id: str) -> bytes:
    api_key = get_elevenlabs_api_key()
    if not api_key:
        raise RuntimeError("Configure sua ELEVENLABS_API_KEY nas Configurações do OROS.")

    output_format_map = {
        "mp3": "mp3_44100_128",
    }
    output_format = output_format_map.get("mp3", "mp3_44100_128")

    try:
        response = httpx.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
            headers={"xi-api-key": api_key},
            params={"output_format": output_format},
            json={
                "text": text,
                "model_id": "eleven_multilingual_v2",
            },
            timeout=120.0,
        )
        response.raise_for_status()
        return response.content
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            f"ElevenLabs request failed (HTTP {exc.response.status_code})"
        ) from None
    except Exception as exc:
        raise RuntimeError(
            f"ElevenLabs request failed ({type(exc).__name__})"
        ) from None


def synthesize_speech_detailed(
    text: str,
    *,
    voice: str = "",
    rate: str = "",
) -> tuple[bytes | None, str, str | None, dict[str, Any]]:
    """Synthesize with the active voice and report any unavailable selection."""
    from .voice_manager import get_voice_configuration_manager, get_voice_manager

    selected = get_voice_configuration_manager().get()
    mime = "audio/wav" if selected.provider_id in {"piper", "simulated"} else "audio/mpeg"
    metadata = {
        "requested_voice": selected.voice_id,
        "used_voice": "",
        "engine": selected.provider_id,
        "fallback": False,
        "cached": False,
    }
    if (voice and voice != selected.voice_id) or (rate and rate != selected.rate_percent):
        return None, mime, "Requested voice/rate differs from Config.", metadata
    try:
        result = get_voice_manager().synthesize(text)
    except Exception as exc:
        return None, mime, str(exc), metadata
    metadata["used_voice"] = result.voice_id
    return result.audio, result.mime_type, None, metadata


def synthesize_speech_with_mime(
    text: str,
    *,
    voice: str = "",
    rate: str = "",
) -> tuple[bytes | None, str, str | None]:
    """Synthesize speech via Edge Multilingual HD, Local Piper ONNX, or ElevenLabs API.

    Returns ``(audio_bytes, mime_type, error_message)``.
    """
    audio, mime, error, _meta = synthesize_speech_detailed(text, voice=voice, rate=rate)
    return audio, mime, error


def synthesize_speech(
    text: str,
    *,
    voice: str = "",
    rate: str = "+2%",
) -> tuple[bytes | None, str | None]:
    """Backwards-compatible wrapper returning (audio_bytes, error)."""
    audio, _mime, error = synthesize_speech_with_mime(text, voice=voice, rate=rate)
    return audio, error
