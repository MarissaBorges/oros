"""Regressions observed with the BX28 global listener on 2026-12-10."""

import json
import threading
from types import SimpleNamespace

from django.test import RequestFactory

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


def test_followup_utterance_reaches_model_after_first_reply(monkeypatch) -> None:
    monkeypatch.delenv("OROS_WAKE_FOLLOWUP_S", raising=False)
    monkeypatch.setattr(wake_daemon, "generate_chime_wav", lambda *_a: b"")
    monkeypatch.setattr(wake_daemon, "_create_voice_conversation", lambda: None)
    monkeypatch.setattr(wake_daemon, "is_ui_voice_active", lambda: False)
    monkeypatch.setattr(wake_daemon, "notify_desktop", lambda *_a, **_kw: None)
    monkeypatch.setattr(wake_daemon, "play_audio_bytes", lambda *_a, **_kw: True)
    monkeypatch.setattr(wake_daemon, "write_wake_status", lambda *_a, **_kw: None)
    monkeypatch.setattr(wake_daemon, "_load_recent_voice_history", lambda *_a: [])
    monkeypatch.setattr(wake_daemon, "_save_voice_turn", lambda *_a, **_kw: None)
    commands = []
    monkeypatch.setattr(wake_daemon, "run_orchestrator", lambda cmd, **_kw: commands.append(cmd) or {"answer": "Entendido."})
    transcripts = iter(("OROS, que horas são?", "E amanhã?"))
    monkeypatch.setattr(wake_daemon, "transcribe_audio", lambda *_a, **_kw: {
        "ok": True, "empty": False, "text": next(transcripts), "requires_confirmation": False,
    })
    daemon = wake_daemon.WakeDaemon()
    daemon._speak = lambda *_a, **_kw: None
    pcm = b"\x01\x02" * 16000
    daemon._process_utterance(pcm)
    daemon._process_utterance(pcm)
    assert commands == ["que horas são?", "E amanhã?"]


def test_edge_reply_starts_playback_from_stream(monkeypatch) -> None:
    statuses = []
    chunks = []
    drained = []
    manager = SimpleNamespace(
        config=SimpleNamespace(get=lambda: SimpleNamespace(provider_id="edge")),
        stream=lambda _text: iter((b"first", b"second")),
        synthesize=lambda _text: (_ for _ in ()).throw(AssertionError("full synthesis used")),
    )
    monkeypatch.setattr(wake_daemon, "get_voice_manager", lambda: manager)
    monkeypatch.setattr(wake_daemon.shutil, "which", lambda name: "/usr/bin/mpv" if name == "mpv" else None)
    monkeypatch.setattr(wake_daemon, "is_ui_voice_active", lambda: False)
    monkeypatch.setattr(wake_daemon, "write_wake_status", lambda state, **_kw: statuses.append(state))

    def play(stream, on_start):
        for chunk in stream:
            if not chunks:
                on_start()
            chunks.append(chunk)
        return True

    monkeypatch.setattr(wake_daemon, "play_mp3_stream", play)
    daemon = wake_daemon.WakeDaemon.__new__(wake_daemon.WakeDaemon)
    daemon._speak_lock = threading.Lock()
    daemon._last_heard = "OROS"
    daemon._stop_recorder = lambda: None
    daemon._drain_recorder_buffer = lambda: drained.append(True)
    daemon._speak("Resposta.")
    assert chunks == [b"first", b"second"]
    assert statuses[:2] == ["synthesizing", "speaking"]
    assert drained == [True]


def test_mp3_player_receives_first_chunk_before_stream_finishes(monkeypatch) -> None:
    written = bytearray()
    started = []

    class FakeInput:
        def write(self, chunk):
            written.extend(chunk)

        def flush(self):
            pass

        def close(self):
            pass

    class FakePlayer:
        stdin = FakeInput()

        def wait(self, timeout=None):
            return 0

        def poll(self):
            return 0

    monkeypatch.setattr(wake_daemon.shutil, "which", lambda name: "/usr/bin/mpv" if name == "mpv" else None)
    monkeypatch.setattr(wake_daemon.subprocess, "Popen", lambda *_a, **_kw: FakePlayer())

    def stream():
        yield b"first"
        assert written == b"first"
        yield b"second"

    assert wake_daemon.play_mp3_stream(stream(), on_start=lambda: started.append(True))
    assert written == b"firstsecond"
    assert started == [True]


def test_global_voice_turns_are_visible_in_chat_history(tmp_path, monkeypatch) -> None:
    import os
    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
    django.setup()
    from backend import views

    db = tmp_path / "chat-history.sqlite3"
    monkeypatch.setattr(wake_daemon, "CHAT_DB", db)
    monkeypatch.setattr(views, "CHAT_DB", db)
    conversation_id = wake_daemon._create_voice_conversation()
    assert conversation_id is not None

    wake_daemon._save_voice_turn(conversation_id, "Primeira pergunta", {"answer": "Primeira resposta"})
    wake_daemon._save_voice_turn(conversation_id, "Segunda pergunta", {"answer": "Segunda resposta"})
    assert wake_daemon._load_recent_voice_history(conversation_id) == [
        {"role": "user", "content": "Primeira pergunta"},
        {"role": "assistant", "content": "Primeira resposta"},
        {"role": "user", "content": "Segunda pergunta"},
        {"role": "assistant", "content": "Segunda resposta"},
    ]

    request = RequestFactory().get("/api/chat/history")
    listing = json.loads(views.chat_history(request).content)
    assert listing["conversations"][0]["title"].startswith("OROS · Voz Global · ")
    detail = json.loads(views.conversation_detail(request, conversation_id).content)
    assert [(message["role"], message["content"]) for message in detail["messages"]] == [
        ("user", "Primeira pergunta"), ("assistant", "Primeira resposta"),
        ("user", "Segunda pergunta"), ("assistant", "Segunda resposta"),
    ]


def test_each_wake_word_opens_a_new_chat_thread(tmp_path, monkeypatch) -> None:
    import sqlite3

    monkeypatch.setattr(wake_daemon, "CHAT_DB", tmp_path / "chat-history.sqlite3")
    monkeypatch.setattr(wake_daemon, "is_ui_voice_active", lambda: False)
    monkeypatch.setattr(wake_daemon, "write_wake_status", lambda *_a, **_kw: None)
    monkeypatch.setattr(wake_daemon, "notify_desktop", lambda *_a, **_kw: None)
    monkeypatch.setattr(wake_daemon, "play_audio_bytes", lambda *_a, **_kw: True)
    seen_history = []
    monkeypatch.setattr(wake_daemon, "run_orchestrator", lambda command, **kw: (
        seen_history.append((command, kw["history"])) or {"answer": "Resposta."}
    ))
    transcripts = iter(("OROS, primeiro comando", "E depois?", "OROS, outro assunto"))
    monkeypatch.setattr(wake_daemon, "transcribe_audio", lambda *_a, **_kw: {
        "ok": True, "empty": False, "text": next(transcripts), "requires_confirmation": False,
    })
    daemon = wake_daemon.WakeDaemon.__new__(wake_daemon.WakeDaemon)
    daemon._conversation_id = None
    daemon._active_until = 0.0
    daemon._followup_seconds = 30.0
    daemon._last_heard = ""
    daemon._last_reply = ""
    daemon._last_reply_at = 0.0
    daemon._wake_chime = b""
    daemon._ack_chime = b""
    daemon._speak = lambda *_a, **_kw: None
    pcm = b"\x01\x02" * 16000
    for _ in range(3):
        daemon._process_utterance(pcm)

    with sqlite3.connect(wake_daemon.CHAT_DB) as conn:
        threads = conn.execute("SELECT id FROM conversations ORDER BY id").fetchall()
        counts = [conn.execute("SELECT COUNT(*) FROM messages WHERE conversation_id=?", row).fetchone()[0]
                  for row in threads]
    assert len(threads) == 2
    assert counts == [4, 2]
    assert seen_history[0][1] == []
    assert len(seen_history[1][1]) == 2
    assert seen_history[2][1] == []


def test_winget_in_vocabulary_and_phonetic_correction() -> None:
    from backend.speech.asr.correction import load_vocabulary

    vocab = load_vocabulary()
    assert "winget" in vocab.all_key_terms()
    assert "winget" in vocab.build_hotwords().split()

    corrector = ConservativePostCorrector(vocab)
    assert corrector.process("Eu quero instalar via o inguete.").corrected_text == "Eu quero instalar via o winget."
    assert corrector.process("Instala via uingete.").corrected_text == "Instala via winget."
    assert corrector.process("Instala via win get.").corrected_text == "Instala via winget."
