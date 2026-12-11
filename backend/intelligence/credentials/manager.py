"""Credential Manager: cadastro, validação e proteção de credenciais de provedores."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from backend.infrastructure.persistence.database import SQLiteDatabase

from .crypto import (
    MasterKeyError,
    decrypt_secret,
    encrypt_secret,
    load_master_key,
    mask_secret,
)
from .repository import (
    CredentialRecord,
    CredentialSummary,
    ProviderRecord,
    SQLiteCredentialsRepository,
)


class CredentialManager:
    """Gerencia provedores e credenciais criptografadas.

    A chave completa nunca é devolvida ao frontend, nunca armazenada em texto
    puro no banco e nunca gravada em logs.
    """

    def __init__(
        self,
        db: SQLiteDatabase,
        *,
        repository: Optional[SQLiteCredentialsRepository] = None,
        master_key: Optional[bytes] = None,
    ) -> None:
        self._db = db
        self._repo = repository or SQLiteCredentialsRepository(db)
        self._master_key_bytes: Optional[bytes] = master_key

    def _master_key(self) -> bytes:
        if self._master_key_bytes is None:
            self._master_key_bytes = load_master_key()
        return self._master_key_bytes

    # --- provedores ---

    def register_provider(
        self,
        *,
        provider_id: str,
        name: str,
        type: str,
        endpoint: Optional[str] = None,
        status: str = "available",
        priority: int = 0,
    ) -> ProviderRecord:
        return self._repo.upsert_provider(
            provider_id=provider_id,
            name=name,
            type=type,
            endpoint=endpoint,
            status=status,
            priority=priority,
        )

    def get_provider(self, provider_id: str) -> Optional[ProviderRecord]:
        return self._repo.get_provider(provider_id)

    def list_providers(self) -> list[ProviderRecord]:
        return self._repo.list_providers()

    def set_provider_status(self, provider_id: str, status: str) -> None:
        self._repo.set_provider_status(provider_id, status)

    def set_provider_priority(self, provider_id: str, priority: int) -> None:
        self._repo.set_provider_priority(provider_id, priority)

    # --- credenciais ---

    def add_credential(
        self, *, provider_id: str, key: str, label: Optional[str] = None
    ) -> str:
        """Cadastra uma chave cifrada para um provedor. Retorna o credential_id."""
        if self._repo.get_provider(provider_id) is None:
            raise ValueError(f"Provedor não registrado: {provider_id}")
        encrypted = encrypt_secret(key, master_key=self._master_key())
        masked = mask_secret(key)
        credential_id = f"cred-{uuid4()}"
        self._repo.add_credential(
            credential_id=credential_id,
            provider_id=provider_id,
            encrypted_key=encrypted,
            masked_key=masked,
        )
        return credential_id

    def get_credential(self, credential_id: str) -> Optional[CredentialRecord]:
        return self._repo.get_credential(credential_id)

    def list_credentials(self, provider_id: str) -> list[CredentialSummary]:
        """Lista credenciais com máscara — nunca a chave completa."""
        return self._repo.list_credentials(provider_id)

    def get_decrypted_key(self, credential_id: str) -> str:
        """Devolve a chave completa apenas para uso interno (adaptador de execução).

        Nunca exponha este resultado a camadas da interface nem a logs.
        """
        record = self._repo.get_credential(credential_id)
        if record is None:
            raise KeyError(f"Credencial não encontrada: {credential_id}")
        if not record.is_active:
            raise PermissionError(f"Credencial desativada: {credential_id}")
        return decrypt_secret(record.encrypted_key, master_key=self._master_key())

    def set_credential_active(self, credential_id: str, active: bool) -> None:
        self._repo.set_credential_active(credential_id, active)

    def replace_credential(self, *, credential_id: str, key: str) -> None:
        record = self._repo.get_credential(credential_id)
        if record is None:
            raise KeyError(f"Credencial não encontrada: {credential_id}")
        encrypted = encrypt_secret(key, master_key=self._master_key())
        masked = mask_secret(key)
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE intelligence_credentials SET encrypted_key=?, masked_key=? WHERE credential_id=?",
                (encrypted, masked, credential_id),
            )

    def remove_credential(self, credential_id: str) -> bool:
        return self._repo.remove_credential(credential_id)

    def validate_credential(self, credential_id: str, *, auth_state: str = "valid") -> str:
        """Marca o estado de autenticação da credencial (ex.: após teste de conexão)."""
        validated_at = datetime.now(timezone.utc).isoformat()
        self._repo.set_credential_auth_state(credential_id, auth_state, validated_at)
        return auth_state
