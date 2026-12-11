"""Testes da Fase 1 — Credential Manager e chave mestra."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

os.environ["OROS_MASTER_KEY"] = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"

from backend.infrastructure.persistence.database import SQLiteDatabase, MigrationRunner
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.intelligence.credentials.manager import CredentialManager, MasterKeyError
from backend.intelligence.credentials.crypto import encrypt_secret, decrypt_secret, mask_secret, load_master_key


@pytest.fixture
def db():
    os.environ["OROS_MASTER_KEY"] = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    tmp = tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False)
    tmp.close()
    db = SQLiteDatabase(Path(tmp.name))
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    yield db
    Path(tmp.name).unlink(missing_ok=True)


def test_encrypt_decrypt_roundtrip():
    token = encrypt_secret("sk-teste123456")
    assert decrypt_secret(token) == "sk-teste123456"


def test_mask_secret_hides_key():
    masked = mask_secret("sk-SECRETO123456789")
    assert masked.endswith("6789")
    assert "sk-" not in masked


def test_master_key_missing_raises():
    os.environ.pop("OROS_MASTER_KEY", None)
    with pytest.raises(MasterKeyError):
        load_master_key()


def test_credential_crud(db):
    mgr = CredentialManager(db)
    p = mgr.register_provider(provider_id="gemini", name="Gemini API", type="cloud", priority=1)
    assert p.provider_id == "gemini"
    cid = mgr.add_credential(provider_id="gemini", key="sk-SECRETO123456789")
    creds = mgr.list_credentials("gemini")
    assert len(creds) == 1
    assert creds[0].masked_key.endswith("6789")
    assert creds[0].is_active is True
    # chave completa só via uso interno
    assert mgr.get_decrypted_key(cid) == "sk-SECRETO123456789"
    mgr.set_credential_active(cid, False)
    assert mgr.get_credential(cid).is_active is False
    mgr.validate_credential(cid, auth_state="valid")
    assert mgr.get_credential(cid).auth_state == "valid"
    assert mgr.remove_credential(cid) is True
    assert len(mgr.list_credentials("gemini")) == 0
