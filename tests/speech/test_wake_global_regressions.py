"""Regressions observed with the BX28 global listener on 2026-12-10."""

from backend import wake_daemon
from backend.speech.asr.correction.post_corrector import ConservativePostCorrector


def test_noise_transcripts_are_not_commands() -> None:
    corrector = ConservativePostCorrector()
    for raw in (
        "Ações, ações, ações, ações, ações, ações, ações.",
        "pera, cnm, alas, cmd, cnm, cnm, cnm, cnm",
        "Soletando letras, soletando letras, soletando letras, soletando letras",
    ):
        result = corrector.process(raw)
        assert result.hallucination_filtered is True
        assert result.corrected_text == ""
    assert corrector.process("OROS, abra o painel de projetos").corrected_text


def test_aorus_variant_wakes_without_accepting_mid_sentence_mentions() -> None:
    assert wake_daemon.extract_wake_command("Aorus, que horas são?") == (True, "que horas são?")
    assert wake_daemon.extract_wake_command("Eu vi um Aorus na loja") == (False, "Eu vi um Aorus na loja")


def test_bare_wake_keeps_followup_microphone_available(monkeypatch) -> None:
    daemon = wake_daemon.WakeDaemon.__new__(wake_daemon.WakeDaemon)
    daemon._active_until = 0.0
    daemon._last_reply = ""
    daemon._wake_chime = b"chime"
    heard_kwargs = []
    drains = []
    monkeypatch.setattr(wake_daemon, "is_ui_voice_active", lambda: False)
    monkeypatch.setattr(wake_daemon, "transcribe_audio", lambda *_a, **kw: heard_kwargs.append(kw) or {
        "ok": True, "empty": False, "text": "Oi, OROS", "requires_confirmation": True,
    })
    monkeypatch.setattr(wake_daemon, "play_audio_bytes", lambda *_a, **_kw: True)
    monkeypatch.setattr(wake_daemon, "notify_desktop", lambda *_a, **_kw: None)
    monkeypatch.setattr(wake_daemon, "write_wake_status", lambda *_a, **_kw: None)
    daemon._drain_recorder_buffer = lambda **kw: drains.append(kw)
    daemon._process_utterance(b"\x01\x02" * 16000)
    assert heard_kwargs[0]["wake_mode"] is True
    assert drains == [{"settle_s": 0.0, "cooldown_s": 0.15}]
    assert daemon._active_until > 0


def test_global_status_exposes_bounded_voice_level(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(wake_daemon, "STATUS_FILE", tmp_path / "wake-status.json")
    wake_daemon.write_wake_status("hearing", last_heard="OROS", audio_level=1.8)
    status = wake_daemon.read_wake_status()
    assert status["running"] is True
    assert status["state"] == "hearing"
    assert status["audio_level"] == 1.0
    assert status["last_heard"] == "OROS"
