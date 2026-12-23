"""Providers for SPECTOR multi-source discovery and corporate intelligence."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .brasilapi import BrasilAPICNPJProvider, CNPJRecord
    from .cnpj_local import CNPJDiscoveryResult, CNPJIntelligenceService, LocalCNPJIndex

__all__ = [
    "BrasilAPICNPJProvider",
    "CNPJDiscoveryResult",
    "CNPJIntelligenceService",
    "CNPJRecord",
    "LocalCNPJIndex",
]


def __getattr__(name: str) -> Any:
    if name in {"BrasilAPICNPJProvider", "CNPJRecord"}:
        from . import brasilapi

        return getattr(brasilapi, name)
    if name in {"CNPJDiscoveryResult", "CNPJIntelligenceService", "LocalCNPJIndex"}:
        from . import cnpj_local

        return getattr(cnpj_local, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
