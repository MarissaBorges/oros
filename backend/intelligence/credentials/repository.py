"""Repositório SQLite de provedores e credenciais de inteligência (sem criptografia)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from backend.infrastructure.persistence.database import SQLiteDatabase


@dataclass(frozen=True)
class ProviderRecord:
    provider_id: str
    name: str
    type: str  # "cloud" | "local"
    endpoint: Optional[str]
    status: str
    priority: int
    created_at: str
    updated_at: str
    litellm_provider: str


@dataclass(frozen=True)
class CredentialSummary:
    """Visão de uma credencial exposta à interface (chave sempre mascarada)."""

    credential_id: str
    provider_id: str
    masked_key: str
    is_active: bool
    auth_state: str
    created_at: str
    last_validated_at: Optional[str]


@dataclass(frozen=True)
class CredentialRecord:
    """Visão interna que inclui a chave cifrada (não expor ao frontend)."""

    credential_id: str
    provider_id: str
    encrypted_key: str
    masked_key: str
    is_active: bool
    auth_state: str
    created_at: str
    last_validated_at: Optional[str]


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


class SQLiteCredentialsRepository:
    """Acesso de baixo nível a provedores e credenciais (não cifra/decifra)."""

    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    # --- provedores ---

    def upsert_provider(
        self,
        *,
        provider_id: str,
        name: str,
        type: str,
        endpoint: Optional[str],
        status: str,
        priority: int,
        litellm_provider: str,
    ) -> ProviderRecord:
        now = _utc()
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO intelligence_providers
                    (provider_id, name, type, endpoint, status, priority, created_at, updated_at, litellm_provider)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(provider_id) DO UPDATE SET
                    name=excluded.name, type=excluded.type, endpoint=excluded.endpoint,
                    status=excluded.status, priority=excluded.priority, updated_at=excluded.updated_at,
                    litellm_provider=excluded.litellm_provider
                """,
                (provider_id, name, type, endpoint, status, priority, now, now, litellm_provider),
            )
        return self.get_provider(provider_id)

    def get_provider(self, provider_id: str) -> Optional[ProviderRecord]:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT provider_id, name, type, endpoint, status, priority, created_at, updated_at, litellm_provider "
                "FROM intelligence_providers WHERE provider_id=?",
                (provider_id,),
            ).fetchone()
        if row is None:
            return None
        return ProviderRecord(**dict(row))

    def list_providers(self) -> list[ProviderRecord]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT provider_id, name, type, endpoint, status, priority, created_at, updated_at, litellm_provider "
                "FROM intelligence_providers WHERE provider_id IN "
                "(SELECT provider_id FROM intelligence_added_providers) ORDER BY priority, name"
            ).fetchall()
        return [ProviderRecord(**dict(r)) for r in rows]

    def is_provider_added(self, provider_id: str) -> bool:
        with self._db.connect() as conn:
            return conn.execute(
                "SELECT 1 FROM intelligence_added_providers WHERE provider_id=?", (provider_id,)
            ).fetchone() is not None

    def mark_provider_added(self, provider_id: str) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO intelligence_added_providers(provider_id, added_at) VALUES (?, ?)",
                (provider_id, _utc()),
            )

    def set_provider_status(self, provider_id: str, status: str) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE intelligence_providers SET status=?, updated_at=? WHERE provider_id=?",
                (status, _utc(), provider_id),
            )

    def set_provider_priority(self, provider_id: str, priority: int) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE intelligence_providers SET priority=?, updated_at=? WHERE provider_id=?",
                (priority, _utc(), provider_id),
            )

    # --- credenciais ---

    def add_credential(
        self,
        *,
        credential_id: str,
        provider_id: str,
        encrypted_key: str,
        masked_key: str,
    ) -> CredentialRecord:
        now = _utc()
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO intelligence_credentials
                    (credential_id, provider_id, encrypted_key, masked_key, is_active, auth_state, created_at, last_validated_at)
                VALUES (?, ?, ?, ?, 1, 'pending', ?, NULL)
                """,
                (credential_id, provider_id, encrypted_key, masked_key, now),
            )
        return self.get_credential(credential_id)

    def get_credential(self, credential_id: str) -> Optional[CredentialRecord]:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT credential_id, provider_id, encrypted_key, masked_key, is_active, auth_state, created_at, last_validated_at "
                "FROM intelligence_credentials WHERE credential_id=?",
                (credential_id,),
            ).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["is_active"] = bool(data["is_active"])
        return CredentialRecord(**data)

    def get_credential_by_provider(self, provider_id: str) -> list[CredentialRecord]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT credential_id, provider_id, encrypted_key, masked_key, is_active, auth_state, created_at, last_validated_at "
                "FROM intelligence_credentials WHERE provider_id=? ORDER BY created_at",
                (provider_id,),
            ).fetchall()
        return [CredentialRecord(**dict(r)) for r in rows]

    def list_credentials(self, provider_id: str) -> list[CredentialSummary]:
        """Lista apenas campos seguros para exibição (nunca a chave completa)."""
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT credential_id, provider_id, masked_key, is_active, auth_state, created_at, last_validated_at "
                "FROM intelligence_credentials WHERE provider_id=? ORDER BY created_at",
                (provider_id,),
            ).fetchall()
        return [CredentialSummary(**{**dict(r), "is_active": bool(dict(r)["is_active"])}) for r in rows]

    def set_credential_active(self, credential_id: str, active: bool) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE intelligence_credentials SET is_active=? WHERE credential_id=?",
                (1 if active else 0, credential_id),
            )

    def set_credential_auth_state(
        self, credential_id: str, auth_state: str, validated_at: Optional[str] = None
    ) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE intelligence_credentials SET auth_state=?, last_validated_at=? WHERE credential_id=?",
                (auth_state, validated_at, credential_id),
            )

    def remove_credential(self, credential_id: str) -> bool:
        with self._db.transaction() as conn:
            cur = conn.execute(
                "DELETE FROM intelligence_credentials WHERE credential_id=?", (credential_id,)
            )
        return cur.rowcount > 0
