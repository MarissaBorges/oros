"""Orchestrator: camada de decisão subordinada ao Model Router.

Não cria um roteador paralelo. Os módulos abaixo auxiliam o
`backend.core.model_router.DefaultModelRouter` com disponibilidade, quota,
health e circuit breaker. A decisão final de qual modelo usar continua no
model_router.py.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional


class ProviderState(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    RATE_LIMITED = "rate_limited"
    COOLDOWN = "cooldown"
    AUTH_ERROR = "auth_error"
    UNAVAILABLE = "unavailable"
    DISABLED = "disabled"

    def blocks_new_requests(self) -> bool:
        return self in (
            ProviderState.RATE_LIMITED,
            ProviderState.COOLDOWN,
            ProviderState.AUTH_ERROR,
            ProviderState.UNAVAILABLE,
            ProviderState.DISABLED,
        )
