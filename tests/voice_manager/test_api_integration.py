"""HTTP synthesis honors the same selection as realtime and wake synthesis."""

import json
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")

import django

django.setup()

from django.test import RequestFactory

from backend import views
from backend.voice_manager.config import VoiceConfigurationManager
from backend.voice_manager.orchestrator import VoiceManager


def _request(factory, path, payload):
    return factory.post(path, data=json.dumps(payload), content_type="application/json")


def test_http_speech_uses_active_selection_and_rejects_stale_override(tmp_path, monkeypatch):
    config = VoiceConfigurationManager(tmp_path / "active.json", legacy_path=None)
    config.update({"provider_id": "simulated", "voice_id": "simulated:first",
                   "language": "pt", "locale": "pt-BR"})
    voice_manager = VoiceManager(config=config)
    monkeypatch.setattr(views, "get_voice_configuration_manager", lambda: config)
    monkeypatch.setattr(views, "get_voice_manager", lambda: voice_manager)
    monkeypatch.setattr(views, "set_ui_voice_active", lambda *args, **kwargs: None)
    factory = RequestFactory()

    first = views.voice_speak(_request(factory, "/api/voice/speak", {"text": "Aviso do sistema."}))
    assert first.status_code == 200
    assert first["X-OROS-Voice-Used"] == "simulated:first"
    assert first.content.startswith(b"RIFF")

    config.update({"voice_id": "simulated:second"})
    stale = views.voice_speak(_request(factory, "/api/voice/speak", {
        "text": "Aviso do sistema.", "voice": "simulated:first",
    }))
    assert stale.status_code == 409
    second = views.voice_speak(_request(factory, "/api/voice/speak", {"text": "Aviso do sistema."}))
    assert second["X-OROS-Voice-Used"] == "simulated:second"

    streamed = views.voice_speak_stream(_request(factory, "/api/voice/speak/stream", {
        "text": "Outro aviso.",
    }))
    assert streamed.status_code == 200
    assert b"".join(streamed.streaming_content).startswith(b"RIFF")
    assert {record.voice_id for record in voice_manager.monitor.records()} == {
        "simulated:first", "simulated:second",
    }


def test_public_voice_wrapper_uses_active_selection(tmp_path, monkeypatch):
    from backend import voice, voice_manager as voice_package

    config = VoiceConfigurationManager(tmp_path / "active.json", legacy_path=None)
    config.update({"provider_id": "simulated", "voice_id": "simulated:notice",
                   "language": "pt", "locale": "pt-BR"})
    manager = VoiceManager(config=config)
    monkeypatch.setattr(voice_package, "get_voice_configuration_manager", lambda: config)
    monkeypatch.setattr(voice_package, "get_voice_manager", lambda: manager)

    audio, mime, error, meta = voice.synthesize_speech_detailed("Aviso público.")
    assert error is None and audio.startswith(b"RIFF") and mime == "audio/wav"
    assert meta["used_voice"] == "simulated:notice"
    _audio, _mime, error, meta = voice.synthesize_speech_detailed(
        "Aviso público.", voice="pt-BR-AntonioNeural",
    )
    assert error and not meta["fallback"]
