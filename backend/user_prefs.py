"""Persistent user preferences stored on disk in data/user.json."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
USER_PREFS_FILE = ROOT / "data" / "user.json"

DEFAULT_USER_PREFS: dict[str, Any] = {
    "theme": "artemis-void",
    "font": "space-jetbrains",
    "radius": "spatial",
    "intensity": 78,
    "bgMode": "orbital-blueprint",
    "bgSpeed": 100,
    "bootMode": "synaptic",
    "bootOnLoad": False,
    "eventLoaderVersion": "core",
    "eventLoaderIndicator": "stream",
    "eventFullscreen": True,
    "eventSuspendSecondary": False,
    "eventDisplayMonitor": "auto",
    "accent": "#00f0ff",
    "accent2": "#3b82f6",
    "customAccent": False,
    "customAccent2": False,
    "glassBlur": 18,
    "glassOpacity": 68,
    "glowIntensity": 85,
    "cornerTicks": True,
    "spotlightCards": True,
    "scanlines": False,
    "syncCoreToTheme": True,
    "uiScale": 100,
    "motion": "fluid-spring",
    "soundEnabled": False,
    "notificationStyle": "aerospace-alert",
    "notificationPosition": "top-right",
    "background": "",
    "sidebarCollapsed": False,
    "voice": "en-AU-WilliamMultilingualNeural",
    "rate": "+2%",
    "sttModel": "small",
    "asrEngine": "nemotron",
    "voiceContinuous": True,
    "autoSpeak": True,
    "doNotDisturb": False,
    "weatherLatitude": "",
    "weatherLongitude": "",
    "weatherCity": "",
    "weatherCountry": "",
    "weatherTimezone": "auto",
    "weatherUnits": "metric",
    "googleAccount": "",
    "theNewsSender": "",
    "techDropsSender": "",
    "aiDropsSender": "",
    "technologyPublicSource": "off",
    "newsPublicSource": "agencia_brasil",
    "newsWeightPreferences": 30,
    "newsWeightContext": 25,
    "newsWeightFreshness": 20,
    "newsWeightSource": 15,
    "newsWeightNovelty": 10,
    "operatorName": "",
    "newsletterRules": [],
    "excludePresentedNewslettersFromRelay": False,
}

_PREFS_LOCK = threading.Lock()
_MAX_BACKGROUND_LEN = 8 * 1024 * 1024
_LARGE_BOOT_BACKGROUND_THRESHOLD = 512_000


def _sanitize_updates(raw: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in raw.items():
        if key not in DEFAULT_USER_PREFS:
            continue
        if key == "background":
            text = str(value or "")
            if len(text) <= _MAX_BACKGROUND_LEN:
                clean[key] = text
            continue
        if key == "voice":
            voice_val = str(value or "").strip() or DEFAULT_USER_PREFS["voice"]
            clean[key] = voice_val
            continue
        if key == "rate":
            rate_val = str(value or "").strip() or DEFAULT_USER_PREFS["rate"]
            clean[key] = rate_val
            continue
        if key == "asrEngine":
            eng = str(value or "").strip().lower()
            clean[key] = eng if eng in {"faster-whisper", "nemotron"} else "nemotron"
            continue
        if key == "sttModel":
            model_val = str(value or "").strip().lower()
            clean[key] = model_val if model_val in {"small", "base", "tiny", "medium"} else "small"
            continue
        if key == "eventLoaderVersion":
            if value in {"core", "horizontal"}:
                clean[key] = value
            continue
        if key == "eventDisplayMonitor":
            if isinstance(value, str) and (value == "auto" or (len(value) <= 32 and value.replace("-", "").replace("_", "").isalnum())):
                clean[key] = value
            continue
        if key == "eventLoaderIndicator":
            if value in {"stream", "lattice", "flux", "harmonic"}:
                clean[key] = value
            continue
        if key == "operatorName":
            clean[key] = str(value or "").strip()[:80]
            continue
        if key == "newsletterRules":
            if isinstance(value, list):
                rules = []
                allowed = {"senders", "labels", "categories", "destinations", "exclude_from_relay"}
                for rule in value[:100]:
                    if not isinstance(rule, dict) or set(rule) - allowed:
                        continue
                    normalized = {}
                    valid = True
                    for field in ("senders", "labels", "categories", "destinations"):
                        values = rule.get(field, [])
                        if not isinstance(values, list) or any(not isinstance(item, str) or not item.strip() or len(item) > 160 for item in values[:30]):
                            valid = False
                            break
                        normalized[field] = [item.strip()[:160] for item in values[:30]]
                    if not valid:
                        continue
                    if any(item.casefold() not in {"news", "technology", "email"} for item in normalized["destinations"]):
                        continue
                    excluded = rule.get("exclude_from_relay", False)
                    if type(excluded) is not bool:
                        continue
                    normalized["exclude_from_relay"] = excluded
                    rules.append(normalized)
                clean[key] = rules
            continue
        if key == "excludePresentedNewslettersFromRelay":
            if type(value) is bool:
                clean[key] = value
            continue
        default_val = DEFAULT_USER_PREFS[key]
        if key in {"weatherLatitude", "weatherLongitude"}:
            if value == "":
                clean[key] = ""
                continue
            try:
                coordinate = float(value)
                bound = 90 if key == "weatherLatitude" else 180
                if -bound <= coordinate <= bound:
                    clean[key] = str(coordinate)
            except (TypeError, ValueError):
                pass
            continue
        if key == "weatherUnits":
            if value in {"metric", "imperial"}:
                clean[key] = value
            continue
        if key == "weatherTimezone":
            if isinstance(value, str) and len(value) <= 80:
                clean[key] = value or "auto"
            continue
        if key in {"weatherCity", "weatherCountry"}:
            if isinstance(value, str) and len(value) <= (100 if key == "weatherCity" else 80):
                clean[key] = value.strip()
            continue
        if isinstance(default_val, bool):
            clean[key] = bool(value)
        elif isinstance(default_val, int):
            try:
                clean[key] = int(round(float(value)))
            except (TypeError, ValueError):
                continue
        else:
            clean[key] = str(value) if value is not None else default_val
    return clean


def _read_voice_settings_fallback() -> dict[str, Any]:
    try:
        from . import voice as voice_mod

        vs_file = voice_mod.VOICE_SETTINGS_FILE
        if vs_file.is_file():
            data = json.loads(vs_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                out: dict[str, Any] = {}
                if data.get("voice"):
                    v = str(data["voice"]).strip()
                    out["voice"] = v
                if data.get("rate"):
                    out["rate"] = str(data["rate"]).strip()
                if data.get("asr_engine") in {"faster-whisper", "nemotron"}:
                    out["asrEngine"] = data["asr_engine"]
                if data.get("stt_model"):
                    m = str(data["stt_model"]).strip().lower()
                    if m in {"small", "base", "tiny", "medium"}:
                        out["sttModel"] = m
                return out
    except (OSError, ValueError, ImportError, json.JSONDecodeError):
        pass
    return {}


def load_user_preferences() -> dict[str, Any]:
    """Load persisted user preferences from data/user.json, seeded with defaults."""
    prefs = dict(DEFAULT_USER_PREFS)
    prefs.update(_read_voice_settings_fallback())
    with _PREFS_LOCK:
        if USER_PREFS_FILE.is_file():
            try:
                data = json.loads(USER_PREFS_FILE.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    prefs.update(_sanitize_updates(data))
            except (OSError, json.JSONDecodeError):
                pass
    from .voice_manager import get_voice_configuration_manager

    active = get_voice_configuration_manager().get()
    prefs["voice"] = active.voice_id
    prefs["rate"] = active.rate_percent
    return prefs


def save_user_preferences(
    updates: dict[str, Any] | None = None,
    *,
    replace: bool = False,
    sync_voice: bool = True,
) -> dict[str, Any]:
    """Persist user preferences atomically to data/user.json and keep voice settings aligned."""
    raw_updates = updates if isinstance(updates, dict) else {}
    sanitized = _sanitize_updates(raw_updates)

    with _PREFS_LOCK:
        if replace:
            merged = dict(DEFAULT_USER_PREFS)
        else:
            merged = dict(DEFAULT_USER_PREFS)
            merged.update(_read_voice_settings_fallback())
            if USER_PREFS_FILE.is_file():
                try:
                    existing = json.loads(USER_PREFS_FILE.read_text(encoding="utf-8"))
                    if isinstance(existing, dict):
                        merged.update(_sanitize_updates(existing))
                except (OSError, json.JSONDecodeError):
                    pass
        merged.update(sanitized)

        from .voice_manager import get_voice_configuration_manager

        active_manager = get_voice_configuration_manager()
        if sync_voice and ("voice" in sanitized or "rate" in sanitized or replace):
            active = active_manager.update_selection(
                voice_id=str(merged["voice"]) if "voice" in sanitized or replace else None,
                rate=str(merged["rate"]) if "rate" in sanitized or replace else None,
                validate_capabilities=True,
            )
        else:
            active = active_manager.get()
        merged["voice"] = active.voice_id
        merged["rate"] = active.rate_percent

        USER_PREFS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = USER_PREFS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, USER_PREFS_FILE)

    if sync_voice and ("voice" in sanitized or "rate" in sanitized or "sttModel" in sanitized or "asrEngine" in sanitized or replace):
        try:
            from .voice import save_voice_config

            save_voice_config(
                voice=str(merged["voice"]),
                rate=str(merged["rate"]),
                stt_model=str(merged["sttModel"]),
                asr_engine=str(merged["asrEngine"]),
                _sync_user=False,
            )
        except Exception:
            pass

    return merged


def render_boot_prefs_payload() -> dict[str, Any]:
    """Build lightweight preference payload for initial HTML injection."""
    prefs = load_user_preferences()
    bg = prefs.get("background", "")
    if isinstance(bg, str) and len(bg) > _LARGE_BOOT_BACKGROUND_THRESHOLD:
        prefs["background"] = ""
        prefs["__hasLargeBackground"] = True
    return prefs
