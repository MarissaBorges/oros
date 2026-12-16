"""Turn-based browser voice sessions with one Chat thread per activation."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from datetime import datetime

from django.http import HttpRequest, HttpResponse, JsonResponse

from .voice import transcribe_audio
from .voice_manager import get_voice_manager


MAX_AUDIO_BYTES = 10 * 1024 * 1024
SESSION_MAX_AGE_SECONDS = 24 * 60 * 60
_LOCKS_GUARD = threading.Lock()
_TURN_LOCKS: dict[str, threading.Lock] = {}


def _body(request: HttpRequest) -> dict:
    try:
        value = json.loads(request.body or b"{}")
        return value if isinstance(value, dict) else {}
    except (ValueError, TypeError):
        return {}


def _db():
    from .views import _chat_db

    conn = _chat_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS remote_voice_sessions (
            id TEXT PRIMARY KEY,
            conversation_id INTEGER NOT NULL,
            owner_id TEXT NOT NULL,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY(conversation_id) REFERENCES conversations(id)
        )
    """)
    conn.commit()
    return conn


def _owned_session(conn, session_id: str, owner_id: str):
    return conn.execute(
        "SELECT conversation_id,created_at,active FROM remote_voice_sessions WHERE id=? AND owner_id=?",
        (session_id, owner_id),
    ).fetchone()


def session(request: HttpRequest) -> JsonResponse:
    if request.method not in {"POST", "DELETE"}:
        return JsonResponse({"ok": False, "error": "Use POST ou DELETE."}, status=405)
    owner_id = getattr(request, "remote_auth_id", None)
    if not owner_id:
        return JsonResponse({"ok": False, "error": "Autenticação necessária."}, status=401)
    conn = _db()
    try:
        if request.method == "DELETE":
            session_id = str(_body(request).get("session_id", ""))
            current = _owned_session(conn, session_id, owner_id)
            if not current:
                return JsonResponse({"ok": False, "error": "Sessão não encontrada."}, status=404)
            conn.execute("UPDATE remote_voice_sessions SET active=0,updated_at=? WHERE id=?", (time.time(), session_id))
            conn.commit()
            with _LOCKS_GUARD:
                _TURN_LOCKS.pop(session_id, None)
            return JsonResponse({"ok": True})

        now = time.time()
        title = f"OROS · Voz Remota · {datetime.fromtimestamp(now).strftime('%d/%m %H:%M')}"
        cursor = conn.execute(
            "INSERT INTO conversations(title,created_at,updated_at) VALUES(?,?,?)",
            (title, now, now),
        )
        conversation_id = int(cursor.lastrowid)
        session_id = uuid.uuid4().hex
        conn.execute(
            "INSERT INTO remote_voice_sessions(id,conversation_id,owner_id,created_at,updated_at,active) "
            "VALUES(?,?,?,?,?,1)",
            (session_id, conversation_id, owner_id, now, now),
        )
        conn.commit()
        return JsonResponse({"ok": True, "session_id": session_id, "conversation_id": conversation_id})
    finally:
        conn.close()


def turn(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    owner_id = getattr(request, "remote_auth_id", None)
    session_id = str(request.POST.get("session_id", ""))
    upload = request.FILES.get("audio")
    if not owner_id or not session_id:
        return JsonResponse({"ok": False, "error": "Sessão necessária."}, status=401)
    if upload is None or upload.size < 256 or upload.size > MAX_AUDIO_BYTES:
        return JsonResponse({"ok": False, "error": "Áudio vazio ou maior que 10 MB."}, status=400)
    if request.content_type and "multipart/form-data" not in request.content_type:
        return JsonResponse({"ok": False, "error": "Envie áudio multipart."}, status=415)

    with _LOCKS_GUARD:
        lock = _TURN_LOCKS.setdefault(session_id, threading.Lock())
    if not lock.acquire(blocking=False):
        return JsonResponse({"ok": False, "error": "Esta sessão já está processando uma fala."}, status=409)
    try:
        conn = _db()
        try:
            row = _owned_session(conn, session_id, owner_id)
            if not row or not row[2] or time.time() - row[1] > SESSION_MAX_AGE_SECONDS:
                return JsonResponse({"ok": False, "error": "Sessão encerrada ou expirada."}, status=404)
            conversation_id = int(row[0])
        finally:
            conn.close()

        audio_bytes = upload.read(MAX_AUDIO_BYTES + 1)
        if len(audio_bytes) > MAX_AUDIO_BYTES:
            return JsonResponse({"ok": False, "error": "Áudio maior que 10 MB."}, status=400)
        transcription = transcribe_audio(audio_bytes, mime_type=upload.content_type or "audio/webm", language="pt")
        if not transcription.get("ok"):
            return JsonResponse({"ok": False, "error": transcription.get("error") or "Falha na transcrição."}, status=502)
        question = str(transcription.get("text") or "").strip()
        if not question:
            return JsonResponse({"ok": False, "error": "Não ouvi uma fala clara. Tente novamente."}, status=422)
        if transcription.get("requires_confirmation"):
            return JsonResponse({"ok": False, "error": transcription.get("confirmation_prompt") or "Repita sua fala.",
                                 "transcript": question}, status=422)

        from .views import _load_db_history, _persist_chat_turn, _run_chat_turn

        history = _load_db_history(conversation_id)
        result = _run_chat_turn(question, conversation_id, history, True, "", origin="remote_voice")
        if _persist_chat_turn(conversation_id, question, result) is None:
            return JsonResponse({"ok": False, "error": "Não consegui salvar a conversa."}, status=500)
        conn = _db()
        try:
            conn.execute("UPDATE remote_voice_sessions SET updated_at=? WHERE id=?", (time.time(), session_id))
            conn.commit()
        finally:
            conn.close()
        return JsonResponse({
            "ok": True, "session_id": session_id, "conversation_id": conversation_id,
            "transcript": question, "answer": result.get("answer", ""),
            "tools_used": result.get("tools_used", []),
            "pending_approvals": result.get("pending_approvals", []),
        })
    finally:
        lock.release()


def speak(request: HttpRequest) -> HttpResponse:
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    text = str(_body(request).get("text") or "").strip()
    if not text or len(text) > 2500:
        return JsonResponse({"ok": False, "error": "Texto deve ter de 1 a 2500 caracteres."}, status=400)
    try:
        result = get_voice_manager().synthesize(text)
    except Exception:
        return JsonResponse({"ok": False, "error": "Não consegui gerar o áudio da resposta."}, status=503)
    response = HttpResponse(result.audio, content_type=result.mime_type)
    response["Cache-Control"] = "no-store"
    return response
