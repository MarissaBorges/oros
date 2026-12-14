"""Focused checks for the persisted voice selection."""

import json

import pytest
from pydantic import ValidationError

from backend.voice_manager.config import ActiveVoiceConfig, VoiceConfigurationManager


def test_selection_persists_and_refreshes_between_managers(tmp_path):
    path = tmp_path / "voice.json"
    first = VoiceConfigurationManager(path, legacy_path=None)
    second = VoiceConfigurationManager(path, legacy_path=None)

    before = first.snapshot("first-turn")
    first.update({"voice_id": "pt-BR-FranciscaNeural", "language": "pt", "locale": "pt-BR"})

    assert before.config.voice_id == "en-AU-WilliamMultilingualNeural"
    assert second.get().voice_id == "pt-BR-FranciscaNeural"
    assert json.loads(path.read_text())["provider_id"] == "edge"
    assert set(json.loads(path.read_text())) == set(ActiveVoiceConfig.model_fields)


def test_snapshot_keeps_nested_parameters_and_invalid_update_does_not_persist(tmp_path):
    path = tmp_path / "voice.json"
    manager = VoiceConfigurationManager(path, legacy_path=None)
    manager.update({"provider_parameters": {"style": "neutral"}})
    snapshot = manager.snapshot("current-turn")
    snapshot.config.provider_parameters["style"] = "changed"
    assert snapshot.config.provider_parameters["style"] == "neutral"

    original = path.read_bytes()
    with pytest.raises(ValidationError):
        manager.update({"provider_id": "piper"})
    assert path.read_bytes() == original


def test_legacy_selection_imported_once(tmp_path):
    legacy = tmp_path / "voice-settings.json"
    legacy.write_text(json.dumps({"voice": "piper:pt_BR-cadu-medium", "rate": "+20%"}))
    manager = VoiceConfigurationManager(tmp_path / "active.json", legacy_path=legacy)
    assert manager.get().provider_id == "piper"
    assert manager.get().locale == "pt-BR"
    assert manager.get().speech_rate == 1.2
    legacy.write_text(json.dumps({"voice": "en-AU-WilliamMultilingualNeural"}))
    assert manager.get().voice_id == "piper:pt_BR-cadu-medium"
