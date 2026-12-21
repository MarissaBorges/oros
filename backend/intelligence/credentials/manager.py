"""Credential Manager: cadastro, validação e proteção de credenciais de provedores."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Optional
from urllib.parse import urlsplit
from uuid import uuid4

from backend.infrastructure.persistence.database import SQLiteDatabase
from backend.intelligence.providers.definitions import PROVIDER_CATALOG, PROVIDER_DEFAULTS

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
            self._master_key_bytes = load_master_key(self._db.db_path.with_suffix(".master-key"))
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
        litellm_provider: str | None = None,
    ) -> ProviderRecord:
        provider = self._repo.upsert_provider(
            provider_id=provider_id,
            name=name,
            type=type,
            endpoint=endpoint,
            status=status,
            priority=priority,
            litellm_provider=litellm_provider or provider_id,
        )
        self._repo.mark_provider_added(provider_id)
        return provider

    def get_provider(self, provider_id: str) -> Optional[ProviderRecord]:
        return self._repo.get_provider(provider_id)

    def list_providers(self) -> list[ProviderRecord]:
        return self._repo.list_providers()

    def catalog(self) -> list[dict]:
        counts = {}
        for provider in self.list_providers():
            counts[provider.litellm_provider] = counts.get(provider.litellm_provider, 0) + 1
        return [{**item, "added": bool(counts.get(item["provider_id"])),
                 "added_count": counts.get(item["provider_id"], 0)} for item in PROVIDER_CATALOG]

    def _new_instance_id(self, prefix: str) -> tuple[str, int]:
        if self._repo.get_provider(prefix) is None:
            return prefix, 1
        number = 2
        while self._repo.get_provider(f"{prefix}-{number}") is not None:
            number += 1
        return f"{prefix}-{number}", number

    def add_catalog_provider(self, provider_id: str) -> ProviderRecord:
        defaults = PROVIDER_DEFAULTS.get(provider_id)
        if defaults is None:
            raise ValueError("Provedor fora do catálogo.")
        existing = self._repo.get_provider(provider_id)
        if existing is not None and not self._repo.is_provider_added(provider_id):
            self._repo.mark_provider_added(provider_id)
            return existing
        instance_id, number = self._new_instance_id(provider_id)
        return self.register_provider(provider_id=instance_id,
                                      name=defaults["name"] if number == 1 else f"{defaults['name']} {number}",
                                      type=defaults["type"], endpoint=defaults["endpoint"],
                                      priority=defaults["priority"], litellm_provider=provider_id)

    def add_custom_provider(self, provider_id: str, name: str, endpoint: str | None = None) -> ProviderRecord:
        if not re.fullmatch(r"[a-z][a-z0-9_-]{1,63}", provider_id):
            raise ValueError("Use um prefixo LiteLLM válido como ID do provedor.")
        if provider_id in PROVIDER_DEFAULTS:
            return self.add_catalog_provider(provider_id)
        name = name.strip()
        if not name or len(name) > 100:
            raise ValueError("Nome do provedor inválido.")
        if endpoint:
            parsed = urlsplit(endpoint)
            if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError("Endpoint deve ser uma URL HTTP(S) sem credenciais.")
        instance_id, number = self._new_instance_id(provider_id)
        return self.register_provider(provider_id=instance_id,
                                      name=name if number == 1 else f"{name} {number}", type="cloud",
                                      endpoint=endpoint, status="available", priority=100,
                                      litellm_provider=provider_id)

    def is_provider_added(self, provider_id: str) -> bool:
        return self._repo.is_provider_added(provider_id)

    def update_provider(self, provider_id: str, *, name: str, type: str,
                        endpoint: str | None, status: str, priority: int) -> ProviderRecord:
        if not self._repo.is_provider_added(provider_id):
            raise KeyError(provider_id)
        name = name.strip()
        if not name or len(name) > 100:
            raise ValueError("Nome do provedor inválido.")
        if type not in ("cloud", "local") or status not in ("available", "unavailable", "disabled"):
            raise ValueError("Tipo ou status inválido.")
        if not -100 <= priority <= 1000:
            raise ValueError("Prioridade fora do intervalo permitido.")
        endpoint = endpoint.strip() if endpoint else None
        if endpoint:
            parsed = urlsplit(endpoint)
            if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError("Endpoint deve ser uma URL HTTP(S) sem credenciais.")
        existing = self._repo.get_provider(provider_id)
        return self._repo.upsert_provider(provider_id=provider_id, name=name, type=type,
                                          endpoint=endpoint, status=status, priority=priority,
                                          litellm_provider=existing.litellm_provider)

    def set_provider_status(self, provider_id: str, status: str) -> None:
        self._repo.set_provider_status(provider_id, status)

    def set_provider_priority(self, provider_id: str, priority: int) -> None:
        self._repo.set_provider_priority(provider_id, priority)

    # --- credenciais ---

    def add_credential(
        self, *, provider_id: str, key: str, label: Optional[str] = None
    ) -> str:
        """Cadastra uma chave cifrada para um provedor. Retorna o credential_id."""
        if not self._repo.is_provider_added(provider_id):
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

    def add_named_credential(self, *, provider_id: str, credential_id: str, key: str) -> None:
        """Persist an encrypted credential under a stable internal identifier."""
        if not self._repo.is_provider_added(provider_id):
            raise ValueError("Provider is not registered")
        self._repo.add_credential(
            credential_id=credential_id,
            provider_id=provider_id,
            encrypted_key=encrypt_secret(key, master_key=self._master_key()),
            masked_key=mask_secret(key),
        )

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

    def active_keys_for_provider(self, provider_id: str) -> list[str]:
        """Resolve all active, non-invalid decrypted keys for a provider in order."""
        keys: list[str] = []
        seen: set[str] = set()
        for record in self._repo.get_credential_by_provider(provider_id):
            # OAuth bundles must never be forwarded as API keys to inference providers.
            if record.credential_id.startswith("google-oauth-"):
                continue
            if record.is_active and record.auth_state != "invalid":
                decrypted = self.get_decrypted_key(record.credential_id).strip()
                if decrypted and decrypted not in seen:
                    seen.add(decrypted)
                    keys.append(decrypted)
        return keys

    def active_key_for_provider(self, provider_id: str) -> str | None:
        """Resolve an active key only inside the server execution boundary."""
        keys = self.active_keys_for_provider(provider_id)
        return keys[0] if keys else None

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
