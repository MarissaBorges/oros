"""Tests for Nemotron streaming ASR engine, config sync, and voice_status."""

from __future__ import annotations

import array
import json
import math
import time
from pathlib import Path

from backend import user_prefs, voice as voice_mod
from backend.config.config_manager import ConfigManager
from backend.contracts.voice import AsrEventType, AudioFrame, StreamingMode
from backend.speech.realtime.nemotron_asr import NemotronWindowedAsrEngine


def _tone_pcm(ms: int, *, rate: int = 16000, amp: int = 6000, freq: float = 220.0) -> bytes:
    n = int(rate * ms / 1000)
    return array.array("h", [int(amp * math.sin(2.0 * math.pi * freq * i / rate)) for i in range(n)]).tobytes()


class _FakeNemotronClient:
    def __init__(self, python_path: Path) -> None:
        self._python_path = python_path
        self.is_ready = True
        self.is_loading = False
        self.last_error = ""
        self.started_langs: list[str] = []
        self.chunks: list[tuple[bytes, bool]] = []

    def start_turn(self, lang: str) -> dict:
        self.started_langs.append(lang)
        return {"ok": True, "text": ""}

    def push_chunk(self, pcm_bytes: bytes, *, is_final: bool = False) -> dict:
        self.chunks.append((pcm_bytes, is_final))
        if not is_final:
            return {"text": "olá sistema", "mode": "stream", "ms": 12}
        return {"text": "olá sistema operacional", "mode": "stream", "ms": 18}

    def transcribe_pcm(self, pcm_bytes: bytes, *, lang: str = "pt-BR") -> dict:
        del pcm_bytes, lang
        return {"text": "olá oros", "mode": "in_memory", "ms": 15}

    def warmup_async(self) -> bool:
        return True

    def unload(self) -> bool:
        return True


def test_voice_settings_and_user_prefs_sync_asr_engine(tmp_path, monkeypatch) -> None:
    vs_file = tmp_path / "voice-settings.json"
    user_file = tmp_path / "user.json"
    monkeypatch.setattr(voice_mod, "VOICE_SETTINGS_FILE", vs_file)
    monkeypatch.setattr(user_prefs, "USER_PREFS_FILE", user_file)
    monkeypatch.setattr(voice_mod, "warmup_stt_async", lambda: True)

    fake_py = tmp_path / "python"
    fake_py.write_text("", encoding="utf-8")
    fake_client = _FakeNemotronClient(fake_py)
    monkeypatch.setattr("backend.speech.realtime.nemotron_asr.get_nemotron_worker_client", lambda *_a, **_kw: fake_client)

    voice_mod.save_voice_config(asr_engine="nemotron")
    assert json.loads(vs_file.read_text(encoding="utf-8"))["asr_engine"] == "nemotron"
    assert json.loads(user_file.read_text(encoding="utf-8"))["asrEngine"] == "nemotron"

    status = voice_mod.voice_status()
    assert status["stt"]["engine"] == "nemotron"
    assert status["stt"]["model"] == "nemotron-0.6b"
    assert status["stt"]["loaded"] is True

    user_prefs.save_user_preferences({"asrEngine": "faster-whisper"})
    assert json.loads(vs_file.read_text(encoding="utf-8"))["asr_engine"] == "faster-whisper"
    assert voice_mod.voice_status()["stt"]["engine"] == "faster-whisper"


def test_nemotron_streaming_asr_non_blocking_pcm_flow(tmp_path) -> None:
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    fake_client = _FakeNemotronClient(tmp_path / "python")
    asr = NemotronWindowedAsrEngine(cfg, client=fake_client)
    assert asr.capabilities().streaming_mode == StreamingMode.NATIVE_STREAMING

    asr.start_turn(session_id="s_nemo", turn_id=1, language="pt")
    partials = []
    for seq in range(15):  # 300ms -> triggers 240ms chunk submission without blocking
        partials.extend(
            asr.push_frame(
                AudioFrame(
                    sequence=seq,
                    pcm_s16le=_tone_pcm(20),
                    sample_rate=16000,
                    timestamp_ms=seq * 20.0,
                    duration_ms=20.0,
                )
            )
        )
    # Give background turn executor a moment and pump one frame to collect partial
    time.sleep(0.05)
    partials.extend(
        asr.push_frame(
            AudioFrame(
                sequence=15,
                pcm_s16le=_tone_pcm(20),
                sample_rate=16000,
                timestamp_ms=300.0,
                duration_ms=20.0,
            )
        )
    )
    finals = asr.end_turn()
    assert fake_client.started_langs == ["pt-BR"]
    assert any(ev.event_type == AsrEventType.PARTIAL and ev.text == "olá sistema" for ev in partials)
    final_ev = next(ev for ev in finals if ev.event_type == AsrEventType.FINAL)
    assert final_ev.is_final is True
    assert final_ev.text == "olá sistema operacional"
    assert any(is_final for _, is_final in fake_client.chunks)


def test_nemotron_is_default_local_stt(tmp_path, monkeypatch) -> None:
    from backend.config.schema import VoiceAsrConfig

    assert VoiceAsrConfig().engine == "nemotron"
    cfg = ConfigManager(legacy_json_path=None)
    assert cfg.load().voice.asr.engine == "nemotron"

    vs_file = tmp_path / "missing-voice-settings.json"
    user_file = tmp_path / "missing-user.json"
    monkeypatch.setattr(voice_mod, "VOICE_SETTINGS_FILE", vs_file)
    monkeypatch.setattr(user_prefs, "USER_PREFS_FILE", user_file)
    assert voice_mod.load_voice_config()["asr_engine"] == "nemotron"
    assert user_prefs.load_user_preferences()["asrEngine"] == "nemotron"
