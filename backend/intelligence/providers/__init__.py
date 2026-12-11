"""Provider Registry: registro central de provedores e modelos de inteligência.

Reaproveita a infraestrutura de persistência existente (SQLite) e não cria um
roteador paralelo. O Model Router continua sendo o único responsável pela
seleção; este módulo apenas registra provedores, modelos, capacidades e
mapeia runtime ↔ provedor ↔ adaptador ↔ modelo ↔ grupo lógico.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from backend.contracts.models import ModelCapabilities, ModelProfile


@dataclass(frozen=True)
class ModelCapability:
    """Capacidades individuais de um modelo (não presumir uniformidade por provedor)."""

    model_name: str
    provider_id: str
    streaming: bool = False
    tool_calling: bool = False
    structured_output: bool = False
    vision: bool = False
    max_context_tokens: int = 4096
    modalities: list[str] = field(default_factory=lambda: ["text"])
    known_limitations: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ProviderInfo:
    provider_id: str
    name: str
    type: str  # "cloud" | "local"
    endpoint: Optional[str]
    models: list[str] = field(default_factory=list)
    capabilities: list[ModelCapability] = field(default_factory=list)
    status: str = "available"
    priority: int = 0


@dataclass(frozen=True)
class RoutingGroup:
    """Grupo lógico de roteamento (categoria, não nome de provedor fixo)."""

    group_id: str  # oros-primary | oros-fast | oros-reasoning | oros-backup | oros-local
    label: str
    model_ids: list[str] = field(default_factory=list)


DEFAULT_ROUTING_GROUPS: dict[str, RoutingGroup] = {
    "oros-primary": RoutingGroup("oros-primary", "Conversação padrão"),
    "oros-fast": RoutingGroup("oros-fast", "Respostas rápidas"),
    "oros-reasoning": RoutingGroup("oros-reasoning", "Raciocínio elaborado"),
    "oros-backup": RoutingGroup("oros-backup", "Modelos alternativos"),
    "oros-local": RoutingGroup("oros-local", "Execução local"),
}
