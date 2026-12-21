"""TaskScheduler and BackgroundExecutionRuntime coordinating async background jobs (AUT-01..04, AUT-07..09)."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from backend.contracts.events import Event, StandardEventType
from backend.contracts.tasks import Task, TaskState
from backend.core.application_context import ApplicationContext

from .background_worker import BackgroundWorker, TaskHandler
from .cancellation_manager import CancellationManager
from .job_queue import JobQueue, QueuedJob
from .progress_reporter import ProgressReporter
from .resource_manager import ResourceManager
from .task_supervisor import TaskSupervisor

_TERMINAL_STATES = frozenset(
    {TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELLED}
)


class BackgroundExecutionRuntime:
    """Asynchronous background execution engine decoupled from the conversational loop."""

    def __init__(
        self,
        context: ApplicationContext,
        *,
        job_queue: JobQueue,
        resource_manager: ResourceManager,
        cancellation_manager: CancellationManager,
        progress_reporter: ProgressReporter,
        supervisor: TaskSupervisor,
    ) -> None:
        self.context = context
        self.job_queue = job_queue
        self.resource_manager = resource_manager
        self.cancellation_manager = cancellation_manager
        self.progress_reporter = progress_reporter
        self.supervisor = supervisor
        self._worker = BackgroundWorker(supervisor)
        self._lock = threading.RLock()
        self._handlers: dict[str, TaskHandler] = {}
        self._tick_handlers: list[Any] = []
        self._running = False
        self._stop_event = threading.Event()
        self._executor: ThreadPoolExecutor | None = None
        self._dispatcher_thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._running

    def register_handler(self, name: str, handler: TaskHandler) -> None:
        clean = name.strip()
        if not clean or not callable(handler):
            raise ValueError("Handler requires a non-empty name and callable")
        with self._lock:
            self._handlers[clean] = handler

    def has_handler(self, name: str) -> bool:
        with self._lock:
            return name in self._handlers

    def register_tick_handler(self, handler: Any) -> None:
        if not callable(handler):
            raise ValueError("Tick handler must be callable")
        with self._lock:
            if handler not in self._tick_handlers:
                self._tick_handlers.append(handler)

    def start(self, *, recover: bool | None = None) -> "BackgroundExecutionRuntime":
        with self._lock:
            if self._running:
                return self
            cfg = self.context.config_manager.get()
            pool_workers = max(4, cfg.execution.max_concurrent_tasks)
            self._stop_event.clear()
            self._executor = ThreadPoolExecutor(
                max_workers=pool_workers,
                thread_name_prefix="oros-bg-worker",
            )
            self._running = True
            self._dispatcher_thread = threading.Thread(
                target=self._dispatch_loop,
                name="oros-task-scheduler",
                daemon=True,
            )
            self._dispatcher_thread.start()

        should_recover = cfg.execution.persistent_jobs if recover is None else recover
        if should_recover:
            self.recover_persisted_tasks()
        return self

    def stop(self, timeout: float = 5.0) -> None:
        with self._lock:
            if not self._running:
                return
            self._running = False
            self._stop_event.set()
            dispatcher = self._dispatcher_thread
            executor = self._executor
            self._dispatcher_thread = None
            self._executor = None

        self.job_queue.notify_all()
        if dispatcher is not None and dispatcher.is_alive():
            dispatcher.join(timeout=timeout)
        if executor is not None:
            executor.shutdown(wait=True, cancel_futures=False)

    def submit_task(
        self,
        task: Task,
        *,
        handler_name: str,
        handler_args: dict[str, Any] | None = None,
        dedup_key: str | None = None,
        recoverable: bool = True,
        idempotent: bool = True,
        pausable: bool = True,
    ) -> tuple[Task, bool]:
        if not self.has_handler(handler_name):
            raise KeyError(f"Unknown background task handler: '{handler_name}'")

        clean_dedup = dedup_key.strip() if dedup_key else None
        if clean_dedup and self.job_queue.is_known(task.id, dedup_key=clean_dedup):
            return task, False

        meta = dict(task.metadata)
        meta["handler_name"] = handler_name
        meta["recoverable"] = recoverable
        meta["idempotent"] = idempotent
        meta["pausable"] = pausable
        if handler_args is not None:
            meta["handler_args"] = dict(handler_args)
        if clean_dedup is not None:
            meta["dedup_key"] = clean_dedup
        if "_trace" not in meta:
            from backend.observability.tracing import get_trace_carrier

            carrier = get_trace_carrier()
            if carrier:
                meta["_trace"] = carrier

        enriched = task.model_copy(update={"metadata": meta})
        created = self.supervisor.orchestrator.create_task(enriched)
        queued = self.supervisor.mark_queued(created.id, reason="scheduled")
        enqueued = self.job_queue.enqueue(
            queued.id,
            priority=queued.priority,
            handler_name=handler_name,
            dedup_key=clean_dedup,
        )
        return queued, enqueued

    def create_awaiting_approval_task(
        self,
        task: Task,
        *,
        handler_name: str,
        handler_args: dict[str, Any] | None = None,
        dedup_key: str | None = None,
        recoverable: bool = True,
        idempotent: bool = False,
        pausable: bool = True,
    ) -> tuple[Task, bool]:
        """Persist a Task in AWAITING_APPROVAL before human decision, deduplicated by dedup_key."""
        if not self.has_handler(handler_name):
            raise KeyError(f"Unknown background task handler: '{handler_name}'")
        clean_dedup = dedup_key.strip() if dedup_key else None
        if clean_dedup:
            now_ts = time.time()
            for existing in self.list_tasks(state=TaskState.AWAITING_APPROVAL):
                if existing.metadata.get("dedup_key") != clean_dedup:
                    continue
                exp = existing.metadata.get("expires_at")
                if exp is None or float(exp) > now_ts:
                    return existing, False

        meta = dict(task.metadata)
        meta["handler_name"] = handler_name
        meta["recoverable"] = recoverable
        meta["idempotent"] = idempotent
        meta["pausable"] = pausable
        if handler_args is not None:
            meta["handler_args"] = dict(handler_args)
        if clean_dedup is not None:
            meta["dedup_key"] = clean_dedup

        enriched = task.model_copy(
            update={"state": TaskState.AWAITING_APPROVAL, "metadata": meta}
        )
        created = self.supervisor.orchestrator.create_task(enriched)
        self.progress_reporter.report(
            created.id,
            "approval_required",
            f"Aguardando aprovação: {created.description}",
            session_id=created.session_id,
            correlation_id=created.correlation_id,
            payload={"guardian_id": meta.get("guardian_id"), "origin": created.origin},
        )
        return created, True

    def enqueue_approved_task(
        self,
        task_id: str,
        *,
        handler_args: dict[str, Any] | None = None,
        metadata_patch: dict[str, Any] | None = None,
        reason: str = "approved",
    ) -> tuple[Task, bool]:
        """Atomically move an AWAITING_APPROVAL task to QUEUED and submit to JobQueue."""
        with self.supervisor._lock_for(task_id):
            task = self.context.tasks.get(task_id)
            if task is None:
                raise KeyError(f"Task '{task_id}' not found")
            handler_name = str(task.metadata.get("handler_name") or "").strip()
            if not handler_name or not self.has_handler(handler_name):
                raise KeyError(f"Unknown background task handler: '{handler_name}'")
            patch: dict[str, Any] = dict(metadata_patch or {})
            if handler_args is not None:
                patch["handler_args"] = dict(handler_args)
            if patch:
                task = self.context.tasks.update_metadata(task_id, patch)
            queued = self.supervisor.mark_queued(
                task_id,
                reason=reason,
                expected_from_state=TaskState.AWAITING_APPROVAL,
            )
            dedup_key = queued.metadata.get("dedup_key")
            enqueued = self.job_queue.enqueue(
                queued.id,
                priority=queued.priority,
                handler_name=handler_name,
                dedup_key=str(dedup_key) if dedup_key else None,
            )
            return queued, enqueued

    def revert_to_awaiting_approval(self, task_id: str, *, reason: str = "enqueue_failed") -> Task:
        """Compensate when enqueue fails before any worker started."""
        with self.supervisor._lock_for(task_id):
            self.job_queue.remove(task_id)
            return self.supervisor.orchestrator.transition_task(
                task_id,
                TaskState.AWAITING_APPROVAL,
                reason=reason,
                expected_from_state=TaskState.QUEUED,
            )

    def reconcile_pending_approvals(self, guardian: Any | None = None) -> list[str]:
        """Cancel AWAITING_APPROVAL tasks whose Guardian approval expired, rejected, or revoked."""
        if guardian is None:
            from backend.guardian import Guardian

            guardian = Guardian()
        all_tasks = self.list_tasks()
        existing_ids = {t.id for t in all_tasks}
        terminal_ids = {t.id for t in all_tasks if t.state in _TERMINAL_STATES}
        if hasattr(guardian, "reconcile"):
            guardian.reconcile(existing_task_ids=existing_ids, terminal_task_ids=terminal_ids)
        elif hasattr(guardian, "expire_stale"):
            guardian.expire_stale()
        db_obj = getattr(self.context.tasks, "db", None)
        if db_obj is not None:
            try:
                from backend.autonomy.permissions.approval_manager import ApprovalManager

                ApprovalManager(db_obj).reconcile_stale()
            except Exception:
                pass
        cancelled_ids: list[str] = []
        now = time.time()
        for task in self.list_tasks(state=TaskState.AWAITING_APPROVAL):
            gid = str(task.metadata.get("guardian_id") or "").strip()
            if not gid:
                continue
            row = guardian.get(gid)
            reason = ""
            if row is None:
                reason = "approval_missing"
            elif row["status"] in {"expired", "rejected", "revoked", "blocked"}:
                reason = f"approval_{row['status']}"
            elif row["status"] == "consumed":
                # If Guardian was consumed but task never reached RUNNING, fail closed (do not auto-retry).
                history = self.context.tasks.state_history(task.id)
                entered_running = any(h.get("to_state") == TaskState.RUNNING.value for h in history)
                if not entered_running:
                    reason = "approval_consumed_before_enqueue"
            elif row["status"] == "pending" and (row.get("expires_at") is None or float(row["expires_at"]) <= now):
                reason = "approval_expired"
            if not reason:
                continue
            try:
                self.supervisor.cancel_task(task.id, reason=reason)
                cancelled_ids.append(task.id)
            except (KeyError, ValueError):
                continue
        return cancelled_ids

    def cancel_task(
        self, task_id: str, *, reason: str = "Cancelled by user"
    ) -> Task:
        self.job_queue.remove(task_id)
        return self.supervisor.cancel_task(task_id, reason=reason)

    def pause_task(self, task_id: str, *, reason: str = "Paused by user") -> Task:
        self.job_queue.remove(task_id)
        return self.supervisor.pause_task(task_id, reason=reason)

    def resume_task(self, task_id: str) -> Task:
        task = self.context.tasks.get(task_id)
        if task is None:
            raise KeyError(f"Task '{task_id}' not found")
        if task.state in _TERMINAL_STATES:
            raise ValueError(
                f"Cannot resume task '{task_id}' in terminal state '{task.state.value}'"
            )

        token = self.cancellation_manager.get_token(task_id)
        if token is not None and token.is_paused:
            token.resume()
            updated = self.supervisor.orchestrator.transition_task(
                task_id, TaskState.RUNNING, reason="Resumed by user"
            )
            self.context.event_bus.publish(
                Event(
                    event_type=StandardEventType.TASK_RESUMED,
                    source="runtime.scheduler",
                    task_id=updated.id,
                    session_id=updated.session_id,
                    correlation_id=updated.correlation_id or updated.id,
                    payload={"mode": "live_unpause"},
                )
            )
            return updated

        handler_name = str(task.metadata.get("handler_name", "default"))
        if not self.has_handler(handler_name):
            raise KeyError(
                f"Cannot resume task '{task_id}': handler '{handler_name}' is not registered"
            )
        dedup_key = task.metadata.get("dedup_key")
        queued = (
            task
            if task.state == TaskState.QUEUED
            else self.supervisor.mark_queued(task_id, reason="Resumed by user")
        )
        self.job_queue.enqueue(
            queued.id,
            priority=queued.priority,
            handler_name=handler_name,
            dedup_key=str(dedup_key) if dedup_key else None,
        )
        self.context.event_bus.publish(
            Event(
                event_type=StandardEventType.TASK_RESUMED,
                source="runtime.scheduler",
                task_id=queued.id,
                session_id=queued.session_id,
                correlation_id=queued.correlation_id or queued.id,
                payload={"mode": "requeued"},
            )
        )
        return queued

    def recover_persisted_tasks(self) -> dict[str, list[str]]:
        requeued: list[str] = []
        requires_approval: list[str] = []
        manual_resume: list[str] = []

        try:
            self.reconcile_pending_approvals()
        except Exception:
            pass

        for task, action in self.supervisor.inspect_recoverable_tasks():
            if action == "requires_approval":
                requires_approval.append(task.id)
                continue
            if action == "manual_resume":
                manual_resume.append(task.id)
                continue

            handler_name = str(task.metadata.get("handler_name", ""))
            if not handler_name or not self.has_handler(handler_name):
                continue
            dedup_key = task.metadata.get("dedup_key")
            dedup_str = str(dedup_key) if dedup_key else None
            if self.job_queue.is_known(task.id, dedup_key=dedup_str):
                continue
            queued = (
                task
                if task.state == TaskState.QUEUED
                else self.supervisor.mark_queued(task.id, reason="Recovered after restart")
            )
            if self.job_queue.enqueue(
                queued.id,
                priority=queued.priority,
                handler_name=handler_name,
                dedup_key=dedup_str,
            ):
                requeued.append(queued.id)

        return {
            "requeued": requeued,
            "requires_approval": requires_approval,
            "manual_resume": manual_resume,
        }

    def list_tasks(self, state: TaskState | None = None) -> list[Task]:
        if state is not None:
            return self.context.tasks.list_by_state(state)
        return self.context.tasks.list_all()

    def get_task_details(self, task_id: str) -> dict[str, Any] | None:
        return self.supervisor.get_task_details(task_id)

    def wait_for_task(self, task_id: str, timeout: float = 5.0) -> Task | None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            task = self.context.tasks.get(task_id)
            if task is None:
                return None
            if task.state in _TERMINAL_STATES and (
                task.state == TaskState.CANCELLED
                or not self.job_queue.is_known(task_id)
            ):
                return task
            time.sleep(0.01)
        return self.context.tasks.get(task_id)

    def status(self) -> dict[str, Any]:
        with self._lock:
            handlers = sorted(self._handlers.keys())
            running = self._running
        return {
            "running": running,
            "queued_jobs": self.job_queue.size(),
            "registered_handlers": handlers,
            "resources": self.resource_manager.status(),
        }

    def _dependencies_ready(self, task: Task) -> tuple[bool, str | None]:
        for dep_id in task.dependencies:
            dep = self.context.tasks.get(dep_id)
            if dep is None:
                return False, f"Missing dependency '{dep_id}'"
            if dep.state in (TaskState.FAILED, TaskState.CANCELLED):
                return False, f"Dependency '{dep_id}' ended in state '{dep.state.value}'"
            if dep.state != TaskState.COMPLETED:
                return False, None
        return True, None

    def _dispatch_once(self) -> bool:
        jobs = self.job_queue.snapshot()
        dispatched_any = False

        for job in jobs:
            if self._stop_event.is_set():
                break
            task = self.context.tasks.get(job.task_id)
            if task is None or task.state == TaskState.CANCELLED:
                self.job_queue.remove(job.task_id)
                continue

            deps_ok, block_reason = self._dependencies_ready(task)
            if not deps_ok:
                if block_reason is not None:
                    self.job_queue.remove(job.task_id)
                    self.supervisor.mark_blocked(task.id, reason=block_reason)
                continue

            with self._lock:
                handler = self._handlers.get(job.handler_name)
                executor = self._executor
            if handler is None or executor is None:
                continue

            req = self.resource_manager.parse_request(task.required_resources)
            acquired, _ = self.resource_manager.try_acquire(task.id, req)
            if not acquired:
                continue

            if not self.job_queue.remove(job.task_id):
                self.resource_manager.release(job.task_id)
                continue

            self.job_queue.mark_active(job.task_id, job.dedup_key)
            token = self.cancellation_manager.create_token(job.task_id)

            def _make_cleanup(tid: str, dkey: str | None) -> Any:
                def _cleanup() -> None:
                    self.resource_manager.release(tid)
                    self.job_queue.mark_finished(tid, dkey)
                    self.cancellation_manager.clear(tid)

                return _cleanup

            try:
                executor.submit(
                    self._worker.execute,
                    job,
                    handler,
                    token,
                    on_cleanup=_make_cleanup(job.task_id, job.dedup_key),
                )
                dispatched_any = True
            except Exception:
                _make_cleanup(job.task_id, job.dedup_key)()

        return dispatched_any

    def _dispatch_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                with self._lock:
                    tick_handlers = tuple(self._tick_handlers)
                for handler in tick_handlers:
                    try:
                        handler()
                    except Exception as exc:
                        self.context.logger.error("runtime.tick_handler_error", str(exc))
                dispatched = self._dispatch_once()
                if not dispatched:
                    self.job_queue.wait_for_work(timeout=0.03)
            except Exception as exc:
                self.context.logger.error(
                    "runtime.scheduler_error",
                    f"Scheduler loop error: {exc}",
                )
                time.sleep(0.05)


TaskScheduler = BackgroundExecutionRuntime
