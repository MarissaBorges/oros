import json
import sqlite3
import os
from types import SimpleNamespace

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
import django
django.setup()

from django.test import Client, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile

from backend import remote_access, remote_voice, views


def _remote_client(token):
    client = Client(REMOTE_ADDR="100.99.1.2", HTTP_HOST="100.99.1.1:8000")
    response = client.post("/api/remote-auth/login", data=json.dumps({"token": token}), content_type="application/json")
    assert response.status_code == 200
    return client


@override_settings(ALLOWED_HOSTS=["100.99.1.1", "localhost", "testserver"])
def test_remote_auth_blocks_api_and_host_spoofing(monkeypatch):
    monkeypatch.setenv("OROS_REMOTE_TOKEN", "test-secret")
    remote = Client(REMOTE_ADDR="100.99.1.2", HTTP_HOST="100.99.1.1:8000")
    assert remote.get("/api/voice/remote/session").status_code == 401
    assert remote.get("/").status_code == 302
    spoof = Client(REMOTE_ADDR="100.99.1.2", HTTP_HOST="localhost:8000")
    assert spoof.get("/api/voice/remote/session").status_code == 401
    authenticated = _remote_client("test-secret")
    assert authenticated.post("/api/voice/remote/session", HTTP_ORIGIN="http://other.example").status_code == 403


@override_settings(ALLOWED_HOSTS=["100.99.1.1", "testserver"])
def test_remote_turn_is_saved_in_its_own_chat_and_new_activation_creates_new_chat(monkeypatch, tmp_path):
    monkeypatch.setenv("OROS_REMOTE_TOKEN", "test-secret")
    monkeypatch.setattr(views, "CHAT_DB", tmp_path / "chat.sqlite3")
    monkeypatch.setattr(remote_voice, "transcribe_audio", lambda *args, **kwargs: {"ok": True, "text": "Verifique o sistema"})
    monkeypatch.setattr(views, "_run_chat_turn", lambda *args, **kwargs: {"answer": "Tudo certo", "tools_used": []})
    client = _remote_client("test-secret")
    created = client.post("/api/voice/remote/session", data="{}", content_type="application/json").json()
    assert created["ok"]
    session_id = created["session_id"]
    audio = SimpleUploadedFile("fala.webm", b"x" * 500, content_type="audio/webm")
    response = client.post("/api/voice/remote/turn", {"session_id": session_id, "audio": audio})
    assert response.status_code == 200
    assert response.json()["answer"] == "Tudo certo"
    with sqlite3.connect(views.CHAT_DB) as conn:
        rows = conn.execute("SELECT role, content FROM messages WHERE conversation_id=? ORDER BY id", (created["conversation_id"],)).fetchall()
    assert rows == [("user", "Verifique o sistema"), ("assistant", "Tudo certo")]
    closed = client.delete("/api/voice/remote/session", data=json.dumps({"session_id": session_id}), content_type="application/json")
    assert closed.status_code == 200
    next_session = client.post("/api/voice/remote/session", data="{}", content_type="application/json").json()
    assert next_session["conversation_id"] != created["conversation_id"]
    blocked = client.post("/api/voice/remote/turn", {"session_id": session_id,
        "audio": SimpleUploadedFile("fala.webm", b"x" * 500, content_type="audio/webm")})
    assert blocked.status_code == 404


@override_settings(ALLOWED_HOSTS=["100.99.1.1", "testserver"])
def test_remote_speech_returns_audio_to_browser_without_host_playback(monkeypatch):
    monkeypatch.setenv("OROS_REMOTE_TOKEN", "test-secret")
    calls = []
    monkeypatch.setattr(remote_voice, "get_voice_manager", lambda: SimpleNamespace(
        synthesize=lambda text: calls.append(text) or SimpleNamespace(audio=b"audio-bytes", mime_type="audio/mpeg")
    ))
    client = _remote_client("test-secret")
    response = client.post("/api/voice/remote/speak", data=json.dumps({"text": "Resposta do OROS"}),
                           content_type="application/json")
    assert response.status_code == 200
    assert response.content == b"audio-bytes"
    assert response["Content-Type"] == "audio/mpeg"
    assert calls == ["Resposta do OROS"]
