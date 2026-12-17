"""Background worker executing cooperative task handlers with guaranteed resource cleanup."""

from __future__ import annotations

import json
from contextlib import nullcontext
from dataclasses import dataclass
from typing import Any, Callable

from backend.contracts.evidence import Evidence, EvidenceType
from backend.core.application_context import ApplicationContext
from backend.observability.tracing import get_active_tracer, restore_trace_context

from .cancellation_manager import CancellationToken, TaskCancelledError
from .job_queue import QueuedJob
from .task_supervisor import TaskSupervisor


@dataclass
class TaskExecutionContext:
    """Execution context exposed to background task handlers."""

    task: Any
    token: CancellationToken
    checkpoint: dict[str, Any]
    app_context: ApplicationContext
    _supervisor: TaskSupervisor

    def report_progress(
        self,
        message: str,
        *,
        percent: float | None = None,
        checkpoint: dict[str, Any] | None = None,
        kind: str = "progress",
    ) -> None:
        if checkpoint is not None:
            self.checkpoint = dict(checkpoint)
            self._supervisor.record_checkpoint(
                self.task.id,
                self.checkpoint,
                message=message,
                percent=percent,
            )
            return
        self._supervisor.progress_reporter.report(
            self.task.id,
            kind,
            message,
            session_id=self.task.session_id,
            correlation_id=self.task.correlation_id,
            percent=percent,
        )

    def report_discovery(
        self,
        message: str,
        *,
        evidence: Evidence | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        if evidence is not None:
            self.add_evidence(evidence)
        self._supervisor.progress_reporter.report(
            self.task.id,
            "discovery",
            message,
            session_id=self.task.session_id,
            correlation_id=self.task.correlation_id,
            payload=payload,
        )

    def add_evidence(self, evidence: Evidence) -> Evidence:
        if evidence.task_id is None:
            evidence = evidence.model_copy(update={"task_id": self.task.id})
        return self._supervisor.orchestrator.record_evidence(evidence)

    def check_cancelled(self) -> None:
        self.token.check_cancelled()

    def wait_if_paused(self, poll_interval: float = 0.02) -> bool:
        return self.token.wait_if_paused(poll_interval=poll_interval)


TaskHandler = Callable[[TaskExecutionContext], dict[str, Any]]


class BackgroundWorker:
    """Runs a single scheduled task inside a worker thread."""

    def __init__(self, supervisor: TaskSupervisor) -> None:
        self.supervisor = supervisor

    def execute(
        self,
        job: QueuedJob,
        handler: TaskHandler,
        token: CancellationToken,
        *,
        on_cleanup: Callable[[], None],
    ) -> None:
        try:
            running_task = self.supervisor.mark_running(job.task_id)
            checkpoint = dict(running_task.metadata.get("checkpoint", {}))
            exec_ctx = TaskExecutionContext(
                task=running_task,
                token=token,
                checkpoint=checkpoint,
                app_context=self.supervisor.context,
                _supervisor=self.supervisor,
            )
            trace_carrier = dict(running_task.metadata.get("_trace") or {})
            tracer = get_active_tracer()
            own_bg_trace_id: str | None = None
            if tracer is not None and not trace_carrier.get("trace_id"):
                own_bg_trace_id = tracer.start_trace(
                    channel="background",
                    origin=running_task.origin or "background",
                    title=running_task.description[:140],
                    input_summary=running_task.description,
                    task_id=job.task_id,
                    session_id=running_task.session_id,
                    metadata={"handler_name": job.handler_name},
                )
                trace_carrier["trace_id"] = own_bg_trace_id
                if running_task.session_id:
                    trace_carrier["session_id"] = running_task.session_id
                trace_carrier["task_id"] = job.task_id
            with restore_trace_context(trace_carrier):
                span_cm = (
                    tracer.span(
                        f"background.{job.handler_name}",
                        component="runtime.background_worker",
                        task_id=job.task_id,
                        attributes={"handler_name": job.handler_name, "handler_args": running_task.metadata.get("handler_args")},
                    )
                    if tracer is not None
                    else nullcontext(None)
                )
                with span_cm as bg_span:
                    raw_result = handler(exec_ctx)
                    token.check_cancelled()
                    result_dict = (
                        raw_result if isinstance(raw_result, dict) else {"output": raw_result}
                    )
                    if isinstance(bg_span, dict):
                        bg_span["attributes"]["result"] = result_dict
            default_evidence = Evidence(
                task_id=job.task_id,
                evidence_type=EvidenceType.TOOL_OUTPUT,
                source=f"background_worker:{job.handler_name}",
                observed_result=json.dumps(
                    result_dict, ensure_ascii=False, default=str
                )[:1000],
            )
            self.supervisor.complete_task(
                job.task_id,
                result=result_dict,
                default_evidence=default_evidence,
            )
            if tracer is not None and own_bg_trace_id:
                tracer.finish_trace(
                    own_bg_trace_id,
                    status="completed",
                    verification_status="not_applicable",
                    output_summary=json.dumps(result_dict, ensure_ascii=False, default=str)[:400],
                )
        except TaskCancelledError as exc:
            self.supervisor.cancel_task(
                job.task_id,
                reason=str(exc) or "Cancelled during execution",
            )
            if tracer is not None and own_bg_trace_id:
                tracer.finish_trace(own_bg_trace_id, status="cancelled", output_summary=str(exc))
        except Exception as exc:
            self.supervisor.fail_task(
                job.task_id,
                str(exc) or type(exc).__name__,
                details={
                    "exception_type": type(exc).__name__,
                    "handler": job.handler_name,
                },
            )
            if tracer is not None and own_bg_trace_id:
                tracer.finish_trace(own_bg_trace_id, status="failed", error=str(exc))
        finally:
            on_cleanup()
