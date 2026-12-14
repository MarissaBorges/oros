"""Provider-independent checks for the Voice Manager core."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from backend.voice_manager.adapters import VoiceUnavailableError
from backend.voice_manager.config import VoiceConfigurationManager
from backend.voice_manager.controller import LanguagePronunciationController
from backend.voice_manager.monitor import VoiceConsistencyMonitor
from backend.voice_manager.orchestrator import VoiceManager
from backend.voice_manager.registry import VoiceRegistry
from backend.contracts.voice import TtsSegmentRequest
from backend.speech.realtime.tts_engine import RoutingIncrementalTtsEngine


def _simulated_manager(tmp_path):
    config = VoiceConfigurationManager(tmp_path / "voice.json", legacy_path=None)
    config.update({"provider_id": "simulated", "voice_id": "simulated:first",
                   "language": "pt", "locale": "pt-BR"})
    return VoiceManager(config=config, monitor=VoiceConsistencyMonitor())


def test_turn_snapshot_survives_selection_change(tmp_path):
    manager = _simulated_manager(tmp_path)
    stream = manager.stream("Primeira resposta.", execution_id="turn-1")
    manager.config.update({"voice_id": "simulated:second"})
    assert b"".join(stream).startswith(b"RIFF")
    assert manager.monitor.records()[0].voice_id == "simulated:first"

    result = manager.synthesize("Segunda resposta.", execution_id="turn-2")
    assert result.voice_id == "simulated:second"
    assert result.snapshot.config.voice_id == "simulated:second"
    assert manager.monitor.report()["succeeded"] == 2


def test_missing_voice_fails_without_substitution(tmp_path):
    manager = _simulated_manager(tmp_path)
    manager.config.update({"provider_id": "piper", "voice_id": "piper:pt_BR-missing-medium"})
    with pytest.raises(VoiceUnavailableError, match="Voice unavailable"):
        manager.synthesize("Teste de erro.", execution_id="failure")
    record = manager.monitor.records()[0]
    assert record.voice_id == "piper:pt_BR-missing-medium"
    assert record.status == "error"
    assert record.audio_hash is None


def test_catalog_and_controller_keep_selected_locale():
    registry = VoiceRegistry()
    edge = registry.get("pt-BR-AntonioNeural")
    assert edge is not None
    assert edge.locales == ("pt-BR",)
    assert not edge.capabilities.ssml
    assert edge.capabilities.streaming
    controller = LanguagePronunciationController()
    assert controller.detect_language("Você está com uma dúvida?") == "pt"


def test_pronunciation_rules_do_not_change_voice(tmp_path):
    manager = _simulated_manager(tmp_path)
    manager.config.update({"provider_parameters": {
        "pronounce:OROS": "Óros", "spell_acronyms": True, "number_mode": "digits",
    }})
    config = manager.config.get()
    voice = manager.registry.validate(config)
    prepared = manager.controller.prepare("OROS usa API 42", config, voice)
    assert prepared.text == "Óros usa A P I quatro dois"
    assert prepared.voice_id == config.voice_id
    assert prepared.locale == "pt-BR"


def test_monitor_can_preserve_original_audio(tmp_path):
    manager = _simulated_manager(tmp_path)
    manager.monitor = VoiceConsistencyMonitor(preserve_audio=True)
    result = manager.synthesize("Áudio de diagnóstico.")
    record = manager.monitor.records()[0]
    assert record.audio == result.audio
    assert record.audio_hash
    assert manager.monitor.divergences(manager.config.get()) == ()


def test_prolonged_session_has_bounded_monitor_and_stable_voice(tmp_path):
    manager = _simulated_manager(tmp_path)
    manager.monitor = VoiceConsistencyMonitor(max_records=12)
    for index in range(40):
        result = manager.synthesize(f"Interação número {index}.", execution_id=f"turn-{index}")
        assert result.voice_id == "simulated:first"
    records = manager.monitor.records()
    assert len(records) == 12
    assert records[0].execution_id == "turn-28"
    assert manager.monitor.divergences(manager.config.get()) == ()


def test_concurrent_synthesis_keeps_execution_ids_and_voice(tmp_path):
    manager = _simulated_manager(tmp_path)
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(
            lambda index: manager.synthesize("Resposta concorrente.", execution_id=f"parallel-{index}"),
            range(24),
        ))
    assert {result.voice_id for result in results} == {"simulated:first"}
    assert {record.execution_id for record in manager.monitor.records()} == {
        f"parallel-{index}" for index in range(24)
    }


def test_realtime_pcm_segments_use_turn_snapshot(tmp_path, monkeypatch):
    from backend import voice_manager as voice_manager_module

    manager = _simulated_manager(tmp_path)
    monkeypatch.setattr(voice_manager_module, "get_voice_manager", lambda: manager)
    snapshot = manager.config.snapshot("turn-1")
    manager.config.update({"voice_id": "simulated:second"})
    request = TtsSegmentRequest(
        segment_id="first", turn_id=1, generation_id=1, sequence=0,
        text="Primeiro trecho.", voice=snapshot.config.voice_id,
        rate=snapshot.config.rate_percent, language=snapshot.config.language,
        voice_config_json=snapshot._config_json,
    )
    chunks = list(RoutingIncrementalTtsEngine(None).synthesize_segment(request))
    assert chunks and chunks[0].pcm_s16le
    assert chunks[-1].is_last_chunk
    assert manager.monitor.records()[-1].voice_id == "simulated:first"
