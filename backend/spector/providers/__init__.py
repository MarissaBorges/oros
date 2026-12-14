"""Providers for SPECTOR multi-source discovery and corporate intelligence."""

from .brasilapi import BrasilAPICNPJProvider, CNPJRecord
from .cnpj_local import CNPJDiscoveryResult, CNPJIntelligenceService, LocalCNPJIndex

__all__ = [
    "BrasilAPICNPJProvider",
    "CNPJDiscoveryResult",
    "CNPJIntelligenceService",
    "CNPJRecord",
    "LocalCNPJIndex",
]
