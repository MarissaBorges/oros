"""Testes da Fase 5 — Recuperação de execução (situações A, B, C)."""

from __future__ import annotations

from backend.intelligence.context.store import ContextStore, ExecutionContext
from backend.intelligence.execution import ExecutionManager, ExecutionState
from backend.intelligence.recovery import RecoveryManager


def _fixture(tmp_path):
    from backend.infrastructure.persistence.database import SQLiteDatabase
    db = SQLiteDatabase(tmp_path / "test.sqlite3")
    with db.transaction() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
                role TEXT NOT NULL, content TEXT NOT NULL,
                metadata_json TEXT, created_at TEXT NOT NULL)"""
        )
    cs = ContextStore(db)
    em = ExecutionManager()
    return cs, em, RecoveryManager(cs, em)


def test_situation_a_no_content_delivered(tmp_path):
    cs, em, rm = _fixture(tmp_path)
    sid = cs.create_session("sessao")
    exec_rec = em.create(session_id=sid)  # CREATED, sem fragmentos
    dec = rm.handle_failure(sid, exec_rec.execution_id, "provedor falhou")
    assert dec.action == "retry_same_context"
    assert dec.fragments_to_resume == []


def test_situation_b_partial_delivery_keeps_fragments(tmp_path):
    cs, em, rm = _fixture(tmp_path)
    sid = cs.create_session("sessao")
    cs.save_execution_context(ExecutionContext(session_id=sid, state="streaming"))
    cs.append_streaming_fragment(sid, "fragmento um")
    cs.append_streaming_fragment(sid, "fragmento dois")
    exec_rec = em.create(session_id=sid)
    em.transition(exec_rec.execution_id, ExecutionState.STREAMING)
    em.increment_fragments(exec_rec.execution_id)
    dec = rm.handle_failure(sid, exec_rec.execution_id, "caiu no meio")
    assert dec.action == "continue_with_fragments"
    assert dec.fragments_to_resume == ["fragmento um", "fragmento dois"]


def test_tool_idempotency_no_duplicate(tmp_path):
    cs, em, rm = _fixture(tmp_path)
    # Sem registro de execução da ferramenta -> None (não reexecuta automaticamente)
    assert rm.verify_tool_result("get_current_time", {}) is None
