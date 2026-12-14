"""Wake notifications use the active selection and report provider failures."""

import threading

from backend import wake_daemon
from backend.voice_manager.config import VoiceConfigurationManager
from backend.voice_manager.orchestrator import VoiceManager


def test_wake_notification_tracks_voice_and_reports_unavailable_provider(tmp_path, monkeypatch):
    config = VoiceConfigurationManager(tmp_path / "voice.json", legacy_path=None)
    config.update({"provider_id": "simulated", "voice_id": "simulated:first",
                   "language": "pt", "locale": "pt-BR"})
    manager = VoiceManager(config=config)
    played = []
    statuses = []
    monkeypatch.setattr(wake_daemon, "get_voice_manager", lambda: manager)
    monkeypatch.setattr(wake_daemon, "is_ui_voice_active", lambda: False)
    monkeypatch.setattr(wake_daemon, "play_audio_bytes", lambda audio, *, fmt: played.append((audio, fmt)))
    monkeypatch.setattr(wake_daemon, "speech_playback_features", lambda audio: [])
    monkeypatch.setattr(wake_daemon, "write_wake_status", lambda state, **kw: statuses.append((state, kw)))

    daemon = wake_daemon.WakeDaemon.__new__(wake_daemon.WakeDaemon)
    daemon._speak_lock = threading.RLock()
    daemon._last_heard = "aviso"
    daemon._stop_recorder = lambda: None
    daemon._drain_recorder_buffer = lambda: None

    daemon._speak("Primeiro aviso.", drain=False)
    config.update({"voice_id": "simulated:second"})
    daemon._speak("Segundo aviso.", drain=False)
    assert len(played) == 2
    assert all(audio.startswith(b"RIFF") and fmt == "wav" for audio, fmt in played)
    assert [record.voice_id for record in manager.monitor.records()] == [
        "simulated:first", "simulated:second",
    ]

    config.update({"provider_id": "piper", "voice_id": "piper:pt_BR-missing-medium"})
    daemon._speak("Falha do provedor.", drain=False)
    assert len(played) == 2
    assert statuses[-1][0] == "error"
