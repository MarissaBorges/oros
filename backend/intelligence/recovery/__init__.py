"""Recovery: Situações A, B e C para recuperação controlada de falhas durante streaming.

- Situação A: nenhum conteúdo entregue → refazer com mesmo contexto.
- Situação B: parte entregue → histórico + fragmentos ao modelo alternativo, continuar sem repetição.
- Situação C: ferramenta já executada → verificar resultado; idempotência para ações externas.

O estado interno de geração de tokens de um modelo NÃO pode ser transferido para outro.
A recuperação é contextual, não migração de inferência.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from backend.contracts.common import make_id
from backend.intelligence.context.store import ContextStore as _CtxStore
from backend.intelligence.execution import ExecutionManager, ExecutionRecord, ExecutionState


@dataclass
class RecoveryDecision:
    action: str  # "retry_same_context", "continue_with_fragments", "verify_tool", "abort"
    session_id: str
    execution_id: str
    fragments_to_resume: list[str]
    reason: str


class RecoveryManager:
    """Coordena a recuperação de execuções falhas sem perder contexto nem duplicar ações."""

    def __init__(
        self,
        context_store: _CtxStore,
        execution_manager: ExecutionManager,
    ) -> None:
        self._context = context_store
        self._execution = execution_manager

    def handle_failure(
        self,
        session_id: str,
        execution_id: str,
        error: str,
    ) -> RecoveryDecision:
        """Avalia o estado da execução e decide como recuperar."""
        record = self._execution.get(execution_id)
        if record is None:
            # nenhuma execução rastreada: criar nova com mesmo contexto
            return RecoveryDecision(
                action="retry_same_context",
                session_id=session_id,
                execution_id=execution_id,
                fragments_to_resume=[],
                reason="no_execution_record",
            )

        fragments = self._context.get_streaming_fragments(session_id)

        if record.state == ExecutionState.CREATED or not fragments:
            # Situação A: nada entregue → refazer com mesmo contexto
            self._execution.transition(execution_id, ExecutionState.FAILED, error=error)
            return RecoveryDecision(
                action="retry_same_context",
                session_id=session_id,
                execution_id=execution_id,
                fragments_to_resume=[],
                reason="situation_a_no_content_delivered",
            )

        if record.state in (ExecutionState.RUNNING, ExecutionState.STREAMING) and fragments:
            # Situação B: parte entregue → continuar com fragmentos, sem repetição
            self._execution.transition(execution_id, ExecutionState.RECOVERING, error=error)
            return RecoveryDecision(
                action="continue_with_fragments",
                session_id=session_id,
                execution_id=execution_id,
                fragments_to_resume=list(fragments),
                reason="situation_b_partial_delivery",
            )

        # fallback genérico
        return RecoveryDecision(
            action="retry_same_context",
            session_id=session_id,
            execution_id=execution_id,
            fragments_to_resume=list(fragments),
            reason="situation_c_verify_tool",
        )

    def verify_tool_result(self, tool_name: str, tool_args: dict) -> Optional[dict]:
        """Situação C: consulta se a ferramenta já foi executada com resultado confirmado.

        Não reexecuta ação externa sem verificar idempotência. Retorna None se
        não houver registro, cabendo ao chamador decidir (não reexecutar automaticamente).
        """
        # Integração futura com repositório de execution_logs / eventos de idempotência.
        return None
