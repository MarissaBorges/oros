"""Context Store: preserva o contexto da conversa sob responsabilidade do OROS Core.

Reaproveita o repositório de conversas existente (`sessions`/`messages`) e não
duplica histórico. O LiteLLM não é responsável pela memória.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from backend.contracts.common import utc_now
from backend.infrastructure.persistence.database import SQLiteDatabase
from backend.infrastructure.persistence.repositories.conversations import (
    SQLiteConversationRepository,
)


@dataclass
class ExecutionContext:
    session_id: str
    messages: list[dict[str, Any]] = field(default_factory=list)
    system_prompt: Optional[str] = None
    active_personality: Optional[str] = None
    streaming_fragments: list[str] = field(default_factory=list)
    tool_results: list[dict[str, Any]] = field(default_factory=list)
    state: str = "created"  # created | running | streaming | completed | failed | recovering | cancelled
    metadata: dict[str, Any] = field(default_factory=dict)


class ContextStore:
    """Armazena e recupera o contexto de uma sessão de conversa.

    Não cria novo histórico: reusa `sessions` e `messages` existentes.
    Fragmentos de streaming e estado de execução ficam no `metadata` da sessão.
    """

    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db
        self._conversations = SQLiteConversationRepository(db)

    def create_session(self, title: str = "Conversa O.R.O.S.", session_id: Optional[str] = None) -> str:
        session = self._conversations.create_session(title, session_id=session_id)
        return session["id"]

    def get_session(self, session_id: str) -> Optional[dict]:
        return self._conversations.get_session(session_id)

    def add_message(self, session_id: str, role: str, content: str, **metadata) -> None:
        self._conversations.add_message(session_id, role, content, metadata=metadata or None)

    def get_messages(self, session_id: str, limit: int = 100) -> list[dict[str, Any]]:
        return self._conversations.get_messages(session_id, limit=limit)

    def _session_metadata(self, session_id: str) -> dict[str, Any]:
        session = self._conversations.get_session(session_id)
        return dict(session.get("metadata") or {}) if session else {}

    def _save_metadata(self, session_id: str, data: dict[str, Any]) -> None:
        session = self._conversations.get_session(session_id)
        if session is None:
            return
        merged = dict(session.get("metadata") or {})
        merged.update(data)
        import json

        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE sessions SET metadata_json=?, updated_at=? WHERE id=?",
                (
                    json.dumps(merged, ensure_ascii=False),
                    utc_now().isoformat(),
                    session_id,
                ),
            )

    def save_execution_context(self, ctx: ExecutionContext) -> None:
        """Persiste estado de execução, fragmentos de streaming e resultados de ferramentas."""
        self._save_metadata(
            ctx.session_id,
            {
                "execution_state": ctx.state,
                "system_prompt": ctx.system_prompt,
                "active_personality": ctx.active_personality,
                "streaming_fragments": ctx.streaming_fragments,
                "tool_results": ctx.tool_results,
                "metadata": ctx.metadata,
            },
        )

    def load_execution_context(self, session_id: str) -> ExecutionContext:
        meta = self._session_metadata(session_id)
        return ExecutionContext(
            session_id=session_id,
            system_prompt=meta.get("system_prompt"),
            active_personality=meta.get("active_personality"),
            streaming_fragments=list(meta.get("streaming_fragments") or []),
            tool_results=list(meta.get("tool_results") or []),
            state=meta.get("execution_state", "created"),
            metadata=meta.get("metadata") or {},
        )

    def append_streaming_fragment(self, session_id: str, fragment: str) -> None:
        ctx = self.load_execution_context(session_id)
        ctx.streaming_fragments.append(fragment)
        self.save_execution_context(ctx)

    def get_streaming_fragments(self, session_id: str) -> list[str]:
        return list(self.load_execution_context(session_id).streaming_fragments)
