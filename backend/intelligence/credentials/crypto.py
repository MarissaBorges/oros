"""Criptografia de credenciais com chave mestra persistente por instalação."""

from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path
import tempfile
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

MASTER_KEY_ENV = "OROS_MASTER_KEY"
_MIN_MASTER_KEY_BYTES = 32


class MasterKeyError(RuntimeError):
    """A chave mestra está ausente, inválida ou indisponível."""


def load_master_key(key_path: Path | None = None) -> bytes:
    """Usa a chave do ambiente ou cria uma chave local privada uma única vez."""
    raw = os.environ.get(MASTER_KEY_ENV)
    if not raw:
        if key_path is None:
            raise MasterKeyError(f"{MASTER_KEY_ENV} não definida e caminho da chave local indisponível.")
        path = Path(key_path)
        try:
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not path.exists():
                fd, temporary = tempfile.mkstemp(prefix=".master-key-", dir=path.parent)
                try:
                    with os.fdopen(fd, "wb") as handle:
                        handle.write(base64.urlsafe_b64encode(os.urandom(32)))
                    try:
                        os.link(temporary, path)
                    except FileExistsError:
                        pass
                finally:
                    os.unlink(temporary)
            raw = path.read_text(encoding="ascii").strip()
        except (OSError, UnicodeError) as exc:
            raise MasterKeyError("Não foi possível acessar a chave mestra local.") from exc
    padded = raw + "=" * (-len(raw) % 4)
    try:
        key = base64.urlsafe_b64decode(padded)
    except (ValueError, base64.binascii.Error) as exc:
        raise MasterKeyError(f"{MASTER_KEY_ENV} deve conter base64url válido.") from exc
    if len(key) < _MIN_MASTER_KEY_BYTES:
        raise MasterKeyError(
            f"{MASTER_KEY_ENV} deve ter pelo menos {_MIN_MASTER_KEY_BYTES} bytes "
            f"(atual: {len(key)})."
        )
    return key


def _fernet(master_key: bytes) -> Fernet:
    """Deriva a chave Fernet (32 bytes) determinísticamente a partir da mestra."""
    derived = hashlib.sha256(master_key).digest()
    return Fernet(base64.urlsafe_b64encode(derived))


def encrypt_secret(plaintext: str, *, master_key: Optional[bytes] = None) -> str:
    """Cifra um segredo e retorna token base64url (nonce + ciphertext + HMAC)."""
    key = master_key if master_key is not None else load_master_key()
    return _fernet(key).encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(token: str, *, master_key: Optional[bytes] = None) -> str:
    """Decifra um token.

    Lança :class:`MasterKeyError` se o token for inválido ou a chave mestra
    estiver incorreta. A chave completa nunca deve cruzar para a camada da
    interface nem ser gravada em logs.
    """
    key = master_key if master_key is not None else load_master_key()
    try:
        return _fernet(key).decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise MasterKeyError("Token inválido ou chave mestra incorreta.") from exc


def mask_secret(secret: str) -> str:
    """Máscara para exibição: mostra apenas os últimos 4 caracteres."""
    if not secret:
        return ""
    visible = secret[-4:]
    return "•" * max(0, len(secret) - 4) + visible
