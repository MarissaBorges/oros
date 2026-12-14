"""Credential Manager: cadastro e proteção de credenciais de provedores de inteligência.

A chave mestra nunca é persistida no banco nem fixa neste código. Uma chave
local é criada na primeira gravação; ``OROS_MASTER_KEY`` pode substituí-la.
"""

from .crypto import (
    MASTER_KEY_ENV,
    MasterKeyError,
    decrypt_secret,
    encrypt_secret,
    load_master_key,
    mask_secret,
)
from .manager import CredentialManager
from .repository import (
    CredentialRecord,
    CredentialSummary,
    ProviderRecord,
    SQLiteCredentialsRepository,
)

__all__ = [
    "MASTER_KEY_ENV",
    "MasterKeyError",
    "decrypt_secret",
    "encrypt_secret",
    "load_master_key",
    "mask_secret",
    "CredentialManager",
    "CredentialRecord",
    "CredentialSummary",
    "ProviderRecord",
    "SQLiteCredentialsRepository",
]
