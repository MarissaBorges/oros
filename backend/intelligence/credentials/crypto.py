"""Criptografia simétrica de credenciais com chave mestra protegida.

A chave mestra NUNCA é persistida no banco de dados, NUNCA é fixa no código e
NUNCA é gerada aleatoriamente a cada inicialização (isso tornaria as credenciais
existentes irrecuperáveis). Deve ser fornecida via variável de ambiente
protegida ``OROS_MASTER_KEY`` (base64url, 32+ bytes). Em desktop, a chave pode
ser carregada de DPAPI (Windows), Keychain (macOS) ou Secret Service (Linux)
e injetada na variável antes de iniciar o backend.
"""

from __future__ import annotations

import base64
import hashlib
import os
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

MASTER_KEY_ENV = "OROS_MASTER_KEY"
_MIN_MASTER_KEY_BYTES = 32


class MasterKeyError(RuntimeError):
    """A chave mestra está ausente, inválida ou indisponível."""


def load_master_key() -> bytes:
    """Carrega a chave mestra do ambiente. Nunca gera, nunca fixa no código."""
    raw = os.environ.get(MASTER_KEY_ENV)
    if not raw:
        raise MasterKeyError(
            f"Variável de ambiente {MASTER_KEY_ENV} não definida. "
            "Defina uma chave mestra de 32+ bytes (base64url) antes de usar o Credential Manager."
        )
    padded = raw + "=" * (-len(raw) % 4)
    try:
        key = base64.urlsafe_b64decode(padded)
    except ValueError as exc:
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
