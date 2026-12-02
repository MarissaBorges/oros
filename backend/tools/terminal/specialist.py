"""TerminalSpecialist orchestrating classification, ExecutionGateway dispatch, and diagnostics."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Sequence

from backend.cognition.tool_use import ToolRegistry
from backend.config.config_manager import ConfigManager
from backend.contracts.common import make_id
from backend.contracts.tasks import Task
from backend.contracts.tools import ToolCallRequest
from backend.core.protocols import EvidenceStoreProtocol
from backend.security.execution_gateway import ExecutionGateway

from .command_executor import (
    CommandClassification,
    CommandExecutor,
    CommandRequest,
    CommandValidationError,
)

if TYPE_CHECKING:
    from backend.runtime.background.task_scheduler import BackgroundExecutionRuntime


@dataclass(frozen=True)
class TerminalSpecialistReport:
    """Structured terminal execution report with diagnosis and real output."""

    ok: bool
    status: str
    allowed: bool
    requires_approval: bool
    approval_id: str | None
    tool_name: str | None
    permission: str | None
    domain: str | None
    action_ref: str | None
    evidence_id: str | None
    command: str
    args: tuple[str, ...]
    working_dir: str | None
    exit_code: int | None
    stdout: str
    stderr: str
    stdout_truncated: bool
    stderr_truncated: bool
    duration_ms: float
    diagnosis: str
    recommendations: tuple[str, ...]
    error: str | None = None


class TerminalSpecialist:
    """Translate terminal requests into ExecutionGateway tool calls and analyze real outcomes."""

    def __init__(
        self,
        config_manager: ConfigManager,
        executor: CommandExecutor,
        *,
        tool_registry: ToolRegistry | None = None,
        execution_gateway: ExecutionGateway | None = None,
        evidences: EvidenceStoreProtocol | None = None,
        background_runtime: "BackgroundExecutionRuntime | None" = None,
    ) -> None:
        self._config = config_manager
        self.executor = executor
        self._tool_registry = tool_registry
        self._gateway = execution_gateway
        self._evidences = evidences
        self._background_runtime = background_runtime

    def attach_background_runtime(self, runtime: "BackgroundExecutionRuntime") -> None:
        """Attach BackgroundExecutionRuntime for async terminal command tasks."""
        self._background_runtime = runtime

    def _require_gateway(self) -> ExecutionGateway | None:
        if self._tool_registry is not None:
            gw = getattr(self._tool_registry, "_gateway", None)
            if gw is None:
                raise RuntimeError(
                    "TerminalSpecialist requires an ExecutionGateway-backed ToolRegistry"
                )
            return gw
        if self._gateway is not None:
            return self._gateway
        raise RuntimeError("TerminalSpecialist requires an ExecutionGateway")

    def classify(
        self,
        command: str,
        args: Sequence[str] = (),
        *,
        working_dir: str | None = None,
    ) -> CommandClassification:
        """Validate and classify a command without executing it."""
        req = CommandRequest(command=command, args=list(args), working_dir=working_dir)
        return self.executor.classify_and_validate(req)

    def _extract_observed_payload(
        self,
        raw_result: Any,
        evidence_id: str | None,
    ) -> dict[str, Any] | None:
        if isinstance(raw_result, dict):
            return raw_result
        if isinstance(raw_result, str) and raw_result.strip():
            try:
                decoded = json.loads(raw_result)
                if isinstance(decoded, dict):
                    return decoded
            except json.JSONDecodeError:
                pass
        if evidence_id and self._evidences is not None:
            ev = self._evidences.get(evidence_id)
            if ev is not None and ev.observed_result:
                try:
                    decoded = json.loads(ev.observed_result)
                    if isinstance(decoded, dict):
                        return decoded
                except json.JSONDecodeError:
                    pass
        return None

    @staticmethod
    def _build_diagnosis(
        *,
        status: str,
        command: str,
        exit_code: int | None,
        error: str | None,
        stderr: str,
        approval_id: str | None,
        stdout_truncated: bool,
        stderr_truncated: bool,
    ) -> tuple[str, tuple[str, ...]]:
        recs: list[str] = []
        if status == "awaiting_approval":
            diag = (
                f"Comando '{command}' requer aprovação explícita do operador "
                f"(approval_id={approval_id})."
            )
            recs.append("Solicitar aprovação do operador e reenviar com o approval_id aprovado.")
            return diag, tuple(recs)
        if status == "blocked":
            diag = f"Comando '{command}' bloqueado pela política de terminal: {error or 'não autorizado'}."
            recs.append("Utilizar apenas comandos da allowlist dentro de allowed_shell_dirs.")
            return diag, tuple(recs)
        if status == "timed_out":
            diag = f"Comando '{command}' excedeu o limite de tempo e o grupo de processos foi encerrado."
            recs.append("Reduzir o escopo do comando ou ajustar timeout_seconds dentro do limite.")
            return diag, tuple(recs)
        if status == "cancelled":
            diag = f"Execução do comando '{command}' foi cancelada e limpa pelo sistema."
            recs.append("Retomar a tarefa apenas se a operação ainda for necessária.")
            return diag, tuple(recs)
        if status == "completed":
            diag = f"Comando '{command}' concluído com sucesso (exit_code={exit_code})."
        else:
            detail = (stderr.strip().splitlines()[-1][:200] if stderr.strip() else error or "")
            diag = f"Comando '{command}' falhou com exit_code={exit_code}" + (
                f": {detail}" if detail else "."
            )
            recs.append("Inspecionar stderr, argumentos e estado dos arquivos antes de tentar novamente.")
        if stdout_truncated or stderr_truncated:
            recs.append("Saída truncada pelo limite max_output_bytes; filtrar a consulta ou inspecionar o log.")
        return diag, tuple(recs)

    def run(
        self,
        command: str,
        args: Sequence[str] = (),
        *,
        working_dir: str | None = None,
        timeout_seconds: float = 30.0,
        max_output_bytes: int = 65536,
        task_id: str | None = None,
        approval_id: str | None = None,
        tool_override: str | None = None,
    ) -> TerminalSpecialistReport:
        """Validate, route through ExecutionGateway, and return analyzed real execution evidence."""
        gateway = self._require_gateway()
        resolved_task = (task_id or "").strip() or make_id("termtask")
        args_list = [str(a) for a in args]

        try:
            cmd_req = CommandRequest(
                command=command,
                args=args_list,
                working_dir=working_dir,
                timeout_seconds=timeout_seconds,
                max_output_bytes=max_output_bytes,
            )
            classification = self.executor.classify_and_validate(cmd_req)
        except (ValueError, CommandValidationError) as exc:
            assert gateway is not None
            rejected = gateway.record_rejected_call(
                call_id=make_id("call"),
                tool_name=tool_override or "terminal_read",
                task_id=resolved_task,
                reason=str(exc),
                specialist="terminal",
            )
            diag, recs = self._build_diagnosis(
                status="blocked",
                command=str(command),
                exit_code=None,
                error=str(exc),
                stderr="",
                approval_id=None,
                stdout_truncated=False,
                stderr_truncated=False,
            )
            return TerminalSpecialistReport(
                ok=False,
                status="blocked",
                allowed=False,
                requires_approval=False,
                approval_id=None,
                tool_name=None,
                permission=None,
                domain=None,
                action_ref=rejected.action_ref,
                evidence_id=None,
                command=str(command),
                args=tuple(args_list),
                working_dir=working_dir,
                exit_code=None,
                stdout="",
                stderr="",
                stdout_truncated=False,
                stderr_truncated=False,
                duration_ms=0.0,
                diagnosis=diag,
                recommendations=recs,
                error=str(exc),
            )

        selected_tool = tool_override or classification.tool_name
        tool_args: dict[str, Any] = {
            "command": cmd_req.command,
            "args": list(cmd_req.args),
            "working_dir": str(classification.resolved_working_dir),
            "timeout_seconds": float(cmd_req.timeout_seconds),
            "max_output_bytes": int(cmd_req.max_output_bytes),
        }
        req = ToolCallRequest(
            call_id=make_id("call"),
            tool_name=selected_tool,
            arguments=tool_args,
            specialist="terminal",
            task_id=resolved_task,
            approval_id=approval_id,
        )

        if self._tool_registry is not None:
            obs = self._tool_registry.execute(
                req,
                allowed_names={selected_tool},
                task_id=resolved_task,
                approval_id=approval_id,
                specialist="terminal",
            )
            gw_status = obs.status
            allowed = obs.allowed
            raw_result = obs.result
            error = obs.error
            action_ref = obs.action_ref
            out_approval_id = obs.approval_id
            evidence_id = obs.evidence_id
        else:
            assert self._gateway is not None
            gw_out = self._gateway.execute_tool_request(req)
            gw_status = gw_out.status.value
            allowed = gw_out.allowed
            raw_result = gw_out.result
            error = gw_out.error
            action_ref = gw_out.action_ref
            out_approval_id = gw_out.approval_id
            evidence_id = gw_out.evidence_id

        payload = self._extract_observed_payload(raw_result, evidence_id)
        if payload is not None:
            final_status = str(payload.get("status") or gw_status)
            ok = bool(payload.get("ok", gw_status == "completed"))
            exit_code = payload.get("exit_code")
            stdout = str(payload.get("stdout") or "")
            stderr = str(payload.get("stderr") or "")
            stdout_trunc = bool(payload.get("stdout_truncated", False))
            stderr_trunc = bool(payload.get("stderr_truncated", False))
            duration_ms = float(payload.get("duration_ms") or 0.0)
            resolved_error = payload.get("error") or error
            resolved_cwd = str(payload.get("working_dir") or classification.resolved_working_dir)
        else:
            final_status = gw_status
            ok = False
            exit_code = None
            stdout = ""
            stderr = ""
            stdout_trunc = False
            stderr_trunc = False
            duration_ms = 0.0
            resolved_error = error
            resolved_cwd = str(classification.resolved_working_dir)

        diag, recs = self._build_diagnosis(
            status=final_status,
            command=cmd_req.command,
            exit_code=exit_code,
            error=resolved_error,
            stderr=stderr,
            approval_id=out_approval_id,
            stdout_truncated=stdout_trunc,
            stderr_truncated=stderr_trunc,
        )
        return TerminalSpecialistReport(
            ok=ok,
            status=final_status,
            allowed=allowed,
            requires_approval=(final_status == "awaiting_approval"),
            approval_id=out_approval_id,
            tool_name=selected_tool,
            permission=classification.permission.value,
            domain=classification.domain,
            action_ref=action_ref,
            evidence_id=evidence_id,
            command=cmd_req.command,
            args=tuple(cmd_req.args),
            working_dir=resolved_cwd,
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            stdout_truncated=stdout_trunc,
            stderr_truncated=stderr_trunc,
            duration_ms=duration_ms,
            diagnosis=diag,
            recommendations=recs,
            error=resolved_error,
        )

    def submit_background_command(
        self,
        command: str,
        args: Sequence[str] = (),
        *,
        working_dir: str | None = None,
        timeout_seconds: float = 30.0,
        max_output_bytes: int = 65536,
        approval_id: str | None = None,
        conversation_session_id: str | None = None,
        priority: int = 3,
    ) -> Task:
        """Schedule a controlled terminal command in BackgroundExecutionRuntime."""
        if self._background_runtime is None:
            raise RuntimeError("BackgroundExecutionRuntime is not attached to TerminalSpecialist")
        clean_args = [str(a) for a in args]
        task = Task(
            description=f"Terminal: {command} {' '.join(clean_args)}".strip(),
            origin="tools.terminal_specialist",
            priority=priority,
            session_id=conversation_session_id,
        )
        queued, _ = self._background_runtime.submit_task(
            task,
            handler_name="terminal_command",
            handler_args={
                "command": command,
                "args": clean_args,
                "working_dir": working_dir,
                "timeout_seconds": float(timeout_seconds),
                "max_output_bytes": int(max_output_bytes),
                "approval_id": approval_id,
            },
            recoverable=True,
            idempotent=True,
            pausable=True,
        )
        return queued
