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

from .openjarvis_bridge import ensure_openjarvis_path

ROOT = Path(__file__).resolve().parent.parent
VOICES_DIR = ROOT / "data" / "voices"
VOICE_SETTINGS_FILE = ROOT / "data" / "voice-settings.json"
UI_VOICE_LOCK_FILE = ROOT / "data" / "ui-voice-active.json"
ELEVENLABS_KEY_FILE = Path.home() / ".openjarvis" / "elevenlabs.key"


ALLOWED_WHISPER_MODELS = ("small", "base", "tiny", "medium")


def _normalize_whisper_model(name: str | None) -> str:
    val = (name or "").strip().lower()
    return val if val in ALLOWED_WHISPER_MODELS else "small"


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
    return "small"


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

WHISPER_PT_INITIAL_PROMPT = (
    "OROS, Senhor. Comandos em Português do Brasil para Linux, Arch Linux e programação. "
    "Pastas e dotfiles: .cache, .config, .local, .venv, .env, .git, .ssh, /tmp, /home/borges/dev, "
    "user.json, app.js, style.css, teste.py, README.md. "
    "Ferramentas: pacman, yay, paccache, systemd, Hyprland, kitty, pytest, Python, Django, Git, "
    "Ollama, Whisper, Obsidian Vault, Sentinel, Guardian, Antigravity CLI, agy. "
    "Ações: apagar pasta, criar arquivo, limpar cache, abrir terminal, rodar testes, soletrando letras."
)

# Careful: keep '.cache', 'agy', and 'py' out of hotwords (they remain in INITIAL_PROMPT)
# so Faster-Whisper does not hijack 'Crie' -> 'Cache' or 'agora' -> 'agy'.
WHISPER_PT_HOTWORDS = (
    "OROS .config .local .venv .env .git .ssh pacman Hyprland pytest "
    "Antigravity Obsidian Sentinel Guardian Ollama Whisper"
)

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
    """Reassemble spoken Portuguese letter-by-letter spelling without touching normal prose."""

    def _decode_tokens(seq: str, token_map: dict[str, str]) -> tuple[list[str], int, bool]:
        raw_parts = re.split(r"[ \t]*[, \-]+[ \t]*|[ \t]+", seq.strip())
        letters: list[str] = []
        for part in raw_parts:
            ch = token_map.get(part.casefold())
            if ch is None:
                return [], 0, False
            letters.append(ch)
        consonants = sum(1 for ch in letters if ch in _CONSONANT_LETTERS)
        has_explicit_sep = bool(re.search(r"[,\-]", seq))
        return letters, consonants, has_explicit_sep

    def _dot_repl(match: re.Match[str]) -> str:
        letters, consonants, _ = _decode_tokens(match.group("seq"), _CUED_LETTER_MAP)
        if len(letters) < 2 or consonants < 1:
            return match.group(0)
        return "." + "".join(letters)

    out = _CUED_DOT_SPELL_RE.sub(_dot_repl, text)

    def _cue_repl(match: re.Match[str]) -> str:
        letters, _, _ = _decode_tokens(match.group("seq"), _CUED_LETTER_MAP)
        if len(letters) < 2:
            return match.group(0)
        return match.group("cue") + _format_joined_letters("".join(letters))

    out = _EXPLICIT_SPELL_CUE_RE.sub(_cue_repl, out)

    def _standalone_repl(match: re.Match[str]) -> str:
        seq = match.group("seq")
        letters, consonants, has_explicit_sep = _decode_tokens(seq, _STANDALONE_LETTER_MAP)
        if len(letters) < 3:
            return match.group(0)
        if consonants < 2 and not (has_explicit_sep and consonants >= 1):
            return match.group(0)
        return _format_joined_letters("".join(letters))

    return _STANDALONE_SPELL_RE.sub(_standalone_repl, out)


def normalize_spoken_tech_text(text: str) -> str:
    """Normalize Whisper PT-BR phonetic corruptions for dotfiles, paths, spelling, and CLI terms."""
    if not text:
        return ""

    out = _reassemble_spelled_sequences(text)

    # Spoken dotfiles & Whisper phonetic corruptions for hidden directories/files
    out = re.sub(
        r"\b(?:ponto|quando|dot)\s+(?:cache|queix|queche|qu[ée]chi|caxe|caixe|kash|cash)\b",
        ".cache",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\b(?:ponto|dot)\s+(confidu|config|local|venv|env|git|ssh|bashrc|zshrc|profile|"
        r"gitignore|envrc|npmrc|dockerignore|vscode|gemini|openjarvis)\b",
        lambda m: "." + ("config" if m.group(1).casefold() == "confidu" else m.group(1).casefold()),
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\b(arquivo|abrir|abra|editar|edite|ler|leia|ver|apagar|remover|pasta)\s+ponto\s+em(?:\s+v)?\b",
        r"\1 .env",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\bponto\s+vem\b(?=\s+(?:usando|com|no|na|do|da|em|para|pytest|python|teste))",
        ".venv",
        out,
        flags=re.IGNORECASE,
    )

    # Fix spacing around glued/comma dotfiles and filenames (e.g. 'pasta.cache' -> 'pasta .cache')
    out = re.sub(
        r"\b(pasta|diret[óo]rio|arquivo)\s*,?\s*\.([A-Za-z0-9_-]+)\b",
        lambda m: f"{m.group(1)} .{m.group(2).lower()}",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\barquivo([a-z0-9_-]+\.[a-z0-9]+)\b",
        r"arquivo \1",
        out,
        flags=re.IGNORECASE,
    )

    # Spoken file extensions ('teste ponto py' -> 'teste.py', 'user ponto json' -> 'user.json')
    out = re.sub(
        r"\b([A-Za-z0-9_-]+)\s+ponto\s+(py|js|ts|tsx|jsx|json|css|html|md|sh|txt|yml|yaml|"
        r"toml|log|sql|sqlite3|conf|cfg|ini|service|env)\b",
        lambda m: f"{m.group(1)}.{m.group(2).lower()}",
        out,
        flags=re.IGNORECASE,
    )

    # Spoken Unix slash paths ('barra home barra borges barra dev' -> '/home/borges/dev')
    def _path_repl(match: re.Match[str]) -> str:
        segments = [seg.strip() for seg in re.split(r"\s+barra\s+", match.group(1), flags=re.IGNORECASE)]
        if not segments:
            return match.group(0)
        first = segments[0].casefold()
        if first not in _UNIX_PATH_ROOTS and not first.startswith("."):
            return match.group(0)
        return "/" + "/".join(segments)

    out = _SPOKEN_PATH_RE.sub(_path_repl, out)

    # Scoped technical phonetic fixes (never alter unrelated ordinary PT phrases like 'pagar a conta')
    out = re.sub(
        r"\bpassa(\s+(?:\.[a-z0-9_-]+|ponto\s+\w+|home|tmp|dev|cache)\b)",
        r"pasta\1",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\bpagar(\s+(?:a|as|o|os|essa|esta|esse|este|minha|meu)?\s*(?:pasta|diret[óo]rio|arquivo|cache|\.[a-z0-9_-]+))",
        r"apagar\1",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(r"\bpac[\s\-]?m[ae]n\b", "pacman", out, flags=re.IGNORECASE)
    out = re.sub(
        r"\b(?:apelende|applende|app\s+lente|hiperland|haiperland|hyperland|iperl[âa]ndia)\b",
        "Hyprland",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(r"\b(?:p[\s\-]?teste?|pai\s*teste?)\b", "pytest", out, flags=re.IGNORECASE)
    if re.search(r"\b(?:pasta|diret[óo]rio|limp\w*|apag\w*|remov\w*|pacman|disco|mem[óo]ria|sistema)\b", out, re.IGNORECASE):
        out = re.sub(r"\b(?:caixe|queix|queche|qu[ée]chi|caxe)\b", "cache", out, flags=re.IGNORECASE)

    return out


def clean_transcript(raw_text: str) -> str:
    """Remove Whisper repetition loops, ambient hallucinations, and PT-BR phonetic typos."""
    text = re.sub(r"\s+", " ", (raw_text or "")).strip()
    if not text:
        return ""

    # Detect and collapse Whisper loop hallucinations like "E aí? E aí? E aí?"
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    if len(parts) >= 3:
        folded_parts = [re.sub(r"[^\wÀ-ÿ ]+", "", p.casefold()).strip() for p in parts]
        unique_nonempty = {p for p in folded_parts if p}
        if len(unique_nonempty) == 1:
            # Pure repeated loop from noise: drop if short filler, otherwise keep single copy
            single = parts[0]
            if len(single.split()) <= 4:
                return ""
            text = single

    # Also collapse immediate word/phrase n-gram repetition (3+ times in a row)
    text = re.sub(r"\b((?:[\wÀ-ÿ]+\s+){1,5})\1{2,}", r"\1", text, flags=re.IGNORECASE).strip()

    for pattern, replacement in _PHONETIC_FIXES:
        text = pattern.sub(replacement, text)

    text = normalize_spoken_tech_text(text)

    folded = text.casefold().strip()
    if folded in _HALLUCINATIONS:
        return ""
    # Reject single filler grunts ("hum", "ãh", "um...")
    if re.fullmatch(r"(?:um|uh|ah|ãh|hm+|eh+)[.,!? ]*", folded):
        return ""
    return text

_STT_LOCK = threading.Lock()
_STT_BACKEND: Any = None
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
        "stt_model": "small",
    }
    if VOICE_SETTINGS_FILE.is_file():
        try:
            data = json.loads(VOICE_SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                default.update(data)
        except (OSError, json.JSONDecodeError):
            pass
    # Migrate broken legacy voice ID if still saved
    if default.get("voice") == "pt-BR-FabioNeural":
        default["voice"] = DEFAULT_TTS_VOICE
    default["stt_model"] = _normalize_whisper_model(str(default.get("stt_model") or "small"))
    default["elevenlabs_configured"] = bool(get_elevenlabs_api_key())
    return default


def save_voice_config(
    *,
    voice: str | None = None,
    rate: str | None = None,
    elevenlabs_api_key: str | None = None,
    elevenlabs_voice_id: str | None = None,
    stt_model: str | None = None,
    _sync_user: bool = True,
) -> dict[str, Any]:
    global _STT_BACKEND, _STT_ACTIVE_MODEL, DEFAULT_WHISPER_MODEL
    cfg = load_voice_config()
    cfg.pop("elevenlabs_configured", None)
    voice_or_rate_changed = False
    stt_changed = False
    if voice is not None and voice.strip():
        new_voice = voice.strip()
        if new_voice == "pt-BR-FabioNeural":
            new_voice = DEFAULT_TTS_VOICE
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

    if voice_or_rate_changed:
        with _EDGE_COOLDOWN_LOCK:
            _EDGE_COOLDOWN_UNTIL.clear()
            _EDGE_CONSECUTIVE_FAILS.clear()
        with _TTS_CACHE_LOCK:
            _TTS_CACHE.clear()

    if _sync_user and (voice_or_rate_changed or stt_changed):
        try:
            from .user_prefs import save_user_preferences

            save_user_preferences(
                {
                    "voice": cfg["voice"],
                    "rate": cfg["rate"],
                    "sttModel": cfg["stt_model"],
                },
                sync_voice=False,
            )
        except Exception:
            pass

    if stt_changed:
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
            ensure_openjarvis_path()
            from faster_whisper import WhisperModel
            from openjarvis.speech.faster_whisper import FasterWhisperBackend

            device, compute_type = _resolve_whisper_runtime()
            cpu_threads = _optimal_cpu_threads()
            os.environ.setdefault("OMP_NUM_THREADS", str(cpu_threads))
            os.environ.setdefault("OPENBLAS_NUM_THREADS", str(cpu_threads))

            def _build_model(dev: str, comp: str) -> WhisperModel:
                kwargs: dict[str, Any] = {
                    "device": dev,
                    "compute_type": comp,
                    "num_workers": 1,
                }
                if dev == "cpu":
                    kwargs["cpu_threads"] = cpu_threads
                try:
                    return WhisperModel(active_model, local_files_only=True, **kwargs)
                except Exception:
                    return WhisperModel(active_model, local_files_only=False, **kwargs)

            try:
                model = _build_model(device, compute_type)
            except Exception:
                if device == "cuda":
                    device, compute_type = "cpu", "int8"
                    model = _build_model(device, compute_type)
                else:
                    raise

            backend = FasterWhisperBackend(
                model_size=active_model,
                device=device,
                compute_type=compute_type,
            )
            backend._model = model
            _STT_BACKEND = backend
            DEFAULT_WHISPER_MODEL = active_model
            _STT_ACTIVE_MODEL = active_model
            _STT_ACTIVE_DEVICE = device
            _STT_ACTIVE_COMPUTE = compute_type
            _STT_ERROR = ""
            return backend
        except Exception as exc:
            _STT_ERROR = str(exc)
            raise
        finally:
            _STT_LOADING = False


def warmup_stt_async() -> bool:
    warmup_tts_async()
    if _STT_BACKEND is not None and getattr(_STT_BACKEND, "_model", None) is not None:
        return True
    if _STT_LOADING:
        return False

    def _load() -> None:
        try:
            backend = _get_stt_backend()
            backend._ensure_model()
        except Exception:
            pass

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
    """Pre-warm local Piper ONNX model in RAM (~95ms synthesis) and IPv4 Edge TTS loop."""
    def _warm() -> None:
        try:
            _get_tts_loop()
            cfg = load_voice_config()
            active = str(cfg.get("voice") or "")
            if active.startswith("piper:"):
                _synthesize_piper_local("Pronto.", active.split(":", 1)[1].strip())
            else:
                local_piper = _installed_piper_voices()
                if local_piper:
                    stem = Path(local_piper[0]["path"]).stem
                    _synthesize_piper_local("Pronto.", stem)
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
    local_piper = _installed_piper_voices()
    model_loaded = bool(_STT_BACKEND is not None and getattr(_STT_BACKEND, "_model", None) is not None)
    active_stt_model = _resolve_default_whisper_model()
    return {
        "ok": True,
        "stt": {
            "available": stt_installed,
            "engine": "openjarvis-faster-whisper",
            "model": _STT_ACTIVE_MODEL if model_loaded else active_stt_model,
            "stt_model": cfg.get("stt_model", active_stt_model),
            "available_models": ["small", "base"],
            "device": _STT_ACTIVE_DEVICE,
            "compute_type": _STT_ACTIVE_COMPUTE,
            "loaded": model_loaded,
            "loading": _STT_LOADING,
            "error": _STT_ERROR,
        },
        "tts": {
            "available": edge_installed or (piper_installed and bool(local_piper)),
            "engines": {
                "edge": edge_installed,
                "piper_local": piper_installed and bool(local_piper),
                "elevenlabs": bool(get_elevenlabs_api_key()),
            },
            "active_voice": cfg["voice"],
            "default_voice": DEFAULT_TTS_VOICE,
            "local_models_count": len(local_piper),
            "voices": list_all_voices(),
            "config": cfg,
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


def _collect_valid_segments(segments_iter: Any) -> list[str]:
    valid_chunks: list[str] = []
    for seg in segments_iter:
        no_speech = float(getattr(seg, "no_speech_prob", 0.0) or 0.0)
        avg_lp = float(getattr(seg, "avg_logprob", 0.0) or 0.0)
        if no_speech > 0.78 or avg_lp < -1.35:
            continue
        chunk = (seg.text or "").strip()
        if chunk:
            valid_chunks.append(chunk)
    return valid_chunks


def transcribe_audio(
    audio_bytes: bytes,
    *,
    mime_type: str = "audio/webm",
    language: str = "pt",
) -> dict[str, Any]:
    if not audio_bytes or len(audio_bytes) < 256:
        return {"ok": True, "text": "", "empty": True, "duration_ms": 0}

    ext = "webm"
    folded_mime = (mime_type or "").lower()
    if "ogg" in folded_mime:
        ext = "ogg"
    elif "wav" in folded_mime:
        ext = "wav"
    elif "mp4" in folded_mime or "m4a" in folded_mime:
        ext = "mp4"
    elif "mpeg" in folded_mime or "mp3" in folded_mime:
        ext = "mp3"

    started = time.perf_counter()
    try:
        backend = _get_stt_backend()
        model = backend._ensure_model()

        decode_kwargs: dict[str, Any] = {
            "language": language or "pt",
            "beam_size": 2,
            "best_of": 2,
            "without_timestamps": True,
            "temperature": 0.0,
            "vad_filter": True,
            "vad_parameters": {
                "min_silence_duration_ms": 550,
                "speech_pad_ms": 320,
                "threshold": 0.25,
            },
            "condition_on_previous_text": False,
            "no_speech_threshold": 0.68,
            "compression_ratio_threshold": 2.3,
            "log_prob_threshold": -1.25,
            "initial_prompt": WHISPER_PT_INITIAL_PROMPT,
            "hotwords": WHISPER_PT_HOTWORDS,
        }
        try:
            segments_iter, info = model.transcribe(io.BytesIO(audio_bytes), **decode_kwargs)
            valid_chunks = _collect_valid_segments(segments_iter)
        except Exception:
            if ext == "wav":
                raise
            wav_bytes = _convert_to_wav_16k(audio_bytes, ext)
            segments_iter, info = model.transcribe(io.BytesIO(wav_bytes), **decode_kwargs)
            valid_chunks = _collect_valid_segments(segments_iter)

        raw_text = " ".join(valid_chunks).strip()
        text = clean_transcript(raw_text)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return {
            "ok": True,
            "text": text,
            "empty": not bool(text),
            "language": getattr(info, "language", None) or language,
            "duration_s": round(float(getattr(info, "duration", 0.0) or 0.0), 2),
            "processing_ms": elapsed_ms,
            "engine": "faster-whisper",
            "model": getattr(backend, "_model_size", DEFAULT_WHISPER_MODEL),
            "device": _STT_ACTIVE_DEVICE,
            "compute_type": _STT_ACTIVE_COMPUTE,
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
    """Stream synthesized audio chunks immediately as they arrive (low-latency TTFA)."""
    spoken = clean_for_speech(text)
    if not spoken:
        return iter(()), "audio/mpeg"

    cfg = load_voice_config()
    chosen_voice = (voice or "").strip() or cfg.get("voice") or DEFAULT_TTS_VOICE
    if chosen_voice == "pt-BR-FabioNeural":
        chosen_voice = DEFAULT_TTS_VOICE
    chosen_rate = (rate or "").strip() or cfg.get("rate") or "+2%"

    cache_key = hashlib.sha256(f"{chosen_voice}|{chosen_rate}|{spoken}".encode("utf-8")).hexdigest()
    with _TTS_CACHE_LOCK:
        cached = _TTS_CACHE.get(cache_key)
        if cached is not None:
            _TTS_CACHE.move_to_end(cache_key)
            return iter((cached[0],)), cached[1]

    if chosen_voice.startswith("piper:") or chosen_voice.startswith("elevenlabs:"):
        audio, mime, _err = synthesize_speech_with_mime(text, voice=chosen_voice, rate=chosen_rate)
        return (iter((audio,)) if audio else iter(())), mime

    # True chunked streaming over persistent IPv4 Edge TTS WebSocket
    q: queue.Queue[bytes | None] = queue.Queue()
    collected: list[bytes] = []
    spoken_piper = clean_for_speech(text, for_piper=True)

    async def _pump() -> None:
        import aiohttp
        import edge_tts

        try:
            async with _get_edge_semaphore():
                for attempt in range(2):
                    connector = aiohttp.TCPConnector(family=socket.AF_INET, ttl_dns_cache=600)
                    try:
                        comm = edge_tts.Communicate(
                            text=spoken,
                            voice=chosen_voice,
                            rate=chosen_rate,
                            connector=connector,
                            connect_timeout=8,
                            receive_timeout=15,
                        )
                        async for ch in comm.stream():
                            if ch.get("type") == "audio":
                                data = ch["data"]
                                collected.append(data)
                                q.put(data)
                        if collected:
                            _mark_edge_succeeded(chosen_voice)
                            break
                    except Exception:
                        if collected:
                            break
                    finally:
                        if not connector.closed:
                            await connector.close()
                    if attempt == 0 and not collected:
                        await asyncio.sleep(0.35)

            if not collected:
                _mark_edge_failed(chosen_voice)
                local_piper = _installed_piper_voices()
                if local_piper:
                    try:
                        fb = _synthesize_piper_local(spoken_piper, Path(local_piper[0]["path"]).stem, rate=chosen_rate)
                        q.put(fb)
                    except Exception:
                        pass
        finally:
            if collected:
                full = b"".join(collected)
                with _TTS_CACHE_LOCK:
                    _TTS_CACHE[cache_key] = (full, "audio/mpeg", chosen_voice, "edge")
                    while len(_TTS_CACHE) > _TTS_CACHE_MAX:
                        _TTS_CACHE.popitem(last=False)
            q.put(None)

    asyncio.run_coroutine_threadsafe(_pump(), _get_tts_loop())

    def _gen() -> Iterator[bytes]:
        while True:
            try:
                item = q.get(timeout=15.0)
            except queue.Empty:
                break
            if item is None:
                break
            yield item

    return _gen(), "audio/mpeg"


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
    ensure_openjarvis_path()
    from openjarvis.speech.elevenlabs_tts import _elevenlabs_synthesize

    return _elevenlabs_synthesize(
        api_key=api_key,
        text=text,
        voice_id=voice_id,
        model="eleven_multilingual_v2",
        output_format="mp3",
    )


def synthesize_speech_detailed(
    text: str,
    *,
    voice: str = "",
    rate: str = "",
) -> tuple[bytes | None, str, str | None, dict[str, Any]]:
    """Synthesize speech via Edge Multilingual HD, Local Piper ONNX, or ElevenLabs API.

    Returns ``(audio_bytes, mime_type, error_message, metadata)``.
    Never caches fallback Piper audio under an Edge voice cache key.
    """
    spoken = clean_for_speech(text)
    if not spoken:
        return None, "audio/mpeg", "Texto vazio para síntese de voz.", {
            "requested_voice": (voice or "").strip(),
            "used_voice": "",
            "engine": "",
            "fallback": False,
            "cached": False,
        }

    cfg = load_voice_config()
    chosen_voice = (voice or "").strip() or cfg.get("voice") or DEFAULT_TTS_VOICE
    if chosen_voice == "pt-BR-FabioNeural":
        chosen_voice = DEFAULT_TTS_VOICE
    chosen_rate = (rate or "").strip() or cfg.get("rate") or "+2%"
    spoken_piper = clean_for_speech(text, for_piper=True)

    cache_key = hashlib.sha256(f"{chosen_voice}|{chosen_rate}|{spoken}".encode("utf-8")).hexdigest()
    with _TTS_CACHE_LOCK:
        cached = _TTS_CACHE.get(cache_key)
        if cached is not None:
            _TTS_CACHE.move_to_end(cache_key)
            c_audio, c_mime, c_used_voice, c_engine = cached
            return c_audio, c_mime, None, {
                "requested_voice": chosen_voice,
                "used_voice": c_used_voice,
                "engine": c_engine,
                "fallback": False,
                "cached": True,
            }

    audio: bytes | None = None
    mime = "audio/mpeg"
    error: str | None = None
    used_voice = chosen_voice
    engine = "edge"
    used_fallback = False

    try:
        if chosen_voice.startswith("piper:"):
            stem = chosen_voice.split(":", 1)[1].strip()
            audio = _synthesize_piper_local(spoken_piper, stem, rate=chosen_rate)
            mime = "audio/wav"
            engine = "piper"
            used_voice = chosen_voice
        elif chosen_voice.startswith("elevenlabs:"):
            vid = chosen_voice.split(":", 1)[1].strip() or cfg.get("elevenlabs_voice_id", "JBFqnCBsd6RMkjVDRZzb")
            audio = _synthesize_elevenlabs(spoken, vid)
            mime = "audio/mpeg"
            engine = "elevenlabs"
            used_voice = f"elevenlabs:{vid}"
        else:
            local_piper = _installed_piper_voices()
            if local_piper and _edge_in_cooldown(chosen_voice):
                fallback_stem = Path(local_piper[0]["path"]).stem
                audio = _synthesize_piper_local(spoken_piper, fallback_stem, rate=chosen_rate)
                mime = "audio/wav"
                engine = "piper"
                used_voice = f"piper:{fallback_stem}"
                used_fallback = True
            else:
                audio = _run_edge_tts_sync(spoken, chosen_voice, chosen_rate, timeout=22.0)
                _mark_edge_succeeded(chosen_voice)
                mime = "audio/mpeg"
                engine = "edge"
                used_voice = chosen_voice
    except Exception as exc:
        error = str(exc)
        if not chosen_voice.startswith(("piper:", "elevenlabs:")):
            _mark_edge_failed(chosen_voice)
        local_piper = _installed_piper_voices()
        if local_piper and not chosen_voice.startswith("piper:"):
            try:
                fallback_stem = Path(local_piper[0]["path"]).stem
                audio = _synthesize_piper_local(spoken_piper, fallback_stem, rate=chosen_rate)
                mime = "audio/wav"
                engine = "piper"
                used_voice = f"piper:{fallback_stem}"
                used_fallback = True
                error = None
            except Exception as piper_exc:
                error = f"{error} | Fallback Piper falhou: {piper_exc}"

    meta = {
        "requested_voice": chosen_voice,
        "used_voice": used_voice,
        "engine": engine,
        "fallback": used_fallback,
        "cached": False,
    }
    if not audio:
        return None, mime, error or "O sintetizador retornou áudio vazio.", meta

    if not used_fallback:
        with _TTS_CACHE_LOCK:
            _TTS_CACHE[cache_key] = (audio, mime, used_voice, engine)
            while len(_TTS_CACHE) > _TTS_CACHE_MAX:
                _TTS_CACHE.popitem(last=False)
    return audio, mime, None, meta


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
