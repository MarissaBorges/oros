"""Adaptador comum de execução de modelos de inteligência.

O Model Router seleciona o modelo; o adaptador correspondente executa a chamada.
O LiteLLM é um dos adaptadores cloud disponíveis, não o dono de toda a
infraestrutura. Modelos locais mantêm seus caminhos de execução existentes.
"""

from __future__ import annotations

from typing import Optional, Protocol, runtime_checkable

from backend.contracts.models import ModelRequest, ModelResponse


class ExecutionError(RuntimeError):
    """Falha na execução de um modelo via adaptador."""


@runtime_checkable
class ModelExecutionAdapter(Protocol):
    """Contrato comum para qualquer adaptador de execução (local ou cloud)."""

    provider_id: str

    def can_handle(self, provider_id: str, model_name: str) -> bool: ...

    def infer(self, request: ModelRequest) -> ModelResponse: ...


class ExecutionAdapter:
    """Despacha a chamada para o adaptador de execução apropriado.

    Não implementa diretamente protocolos de provedor; apenas roteia para o
    adaptador registrado correspondente ao (provider_id, model_name).
    """

    def __init__(self) -> None:
        self._adapters: dict[str, ModelExecutionAdapter] = {}

    def register(self, adapter: ModelExecutionAdapter) -> None:
        key = f"{adapter.provider_id}:default"
        self._adapters[key] = adapter

    def register_for_model(self, adapter: ModelExecutionAdapter, model_name: str) -> None:
        key = f"{adapter.provider_id}:{model_name}"
        self._adapters[key] = adapter

    def resolve(self, provider_id: str, model_name: str) -> Optional[ModelExecutionAdapter]:
        # Prioriza correspondência específica por modelo, depois cai para o default do provedor.
        return self._adapters.get(f"{provider_id}:{model_name}") or self._adapters.get(
            f"{provider_id}:default"
        )

    def infer(self, provider_id: str, model_name: str, request: ModelRequest) -> ModelResponse:
        adapter = self.resolve(provider_id, model_name)
        if adapter is None:
            raise ExecutionError(
                f"Nenhum adaptador de execução registrado para {provider_id}/{model_name}"
            )
        return adapter.infer(request)
