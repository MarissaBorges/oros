"""Immediate non-blocking Conversational Runtime coordinating background execution (AUT-01, AUT-02)."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, Callable
from zoneinfo import ZoneInfo

from backend.contracts.events import Event, StandardEventType
from backend.contracts.tasks import Task, TaskState
from backend.core.application_context import ApplicationContext
from backend.focus import FocusGuardian
from backend.focus.commitment_parser import parse_commitment
from backend.personality.affective_expression import InteractionContext, classify_context

from .notification_manager import NotificationManager
from .response_handler import ResponseHandler

if TYPE_CHECKING:
    from backend.runtime.background.task_scheduler import BackgroundExecutionRuntime

_ACTIVE_STATES = frozenset(
    {
        TaskState.CREATED,
        TaskState.QUEUED,
        TaskState.PLANNING,
        TaskState.AWAITING_APPROVAL,
        TaskState.RUNNING,
        TaskState.PAUSED,
        TaskState.BLOCKED,
    }
)

_CANCEL_RE = re.compile(r"\bcancelar\s+(?:a\s+)?tarefa\s+([a-zA-Z0-9_-]+)", re.I)
_PAUSE_RE = re.compile(r"\bpausar\s+(?:a\s+)?tarefa\s+([a-zA-Z0-9_-]+)", re.I)
_RESUME_RE = re.compile(r"\bretomar\s+(?:a\s+)?tarefa\s+([a-zA-Z0-9_-]+)", re.I)
_ACTIVITY_RE = re.compile(r"^\s*(?:vou|comecei|estou\s+(?:fazendo|trabalhando)|quero\s+(?:desenvolver|criar|fazer))\b", re.I)
_EVENT_TRIGGER_HANDLER = "__event_trigger__"


@dataclass(frozen=True)
class _BackgroundTrigger:
    keywords: tuple[str, ...]
    handler_name: str
    default_priority: int
    required_resources: dict[str, Any]


@dataclass(frozen=True)
class ConversationTurnResult:
    """Immediate conversational turn outcome returned without waiting for background jobs."""

    session_id: str
    reply: str
    intent: str
    task_id: str | None
    ack_latency_ms: float
    notifications: list[dict[str, Any]]
    active_tasks_count: int
    response_mode: str = "deterministic"


DirectResponder = Callable[[str, list[dict[str, Any]], list[Task]], str]


class ConversationManager:
    """Handles immediate user interaction independently of background execution."""

    def __init__(
        self,
        context: ApplicationContext,
        background_runtime: BackgroundExecutionRuntime,
        notification_manager: NotificationManager,
        response_handler: ResponseHandler | None = None,
        direct_responder: DirectResponder | None = None,
        focus_guardian: FocusGuardian | None = None,
        metrics_collector: Any | None = None,
        event_trigger_service: Any | None = None,
    ) -> None:
        self.context = context
        self.background_runtime = background_runtime
        self.notification_manager = notification_manager
        self.response_handler = response_handler or ResponseHandler()
        self.direct_responder = direct_responder
        self.focus_guardian = focus_guardian
        self.metrics_collector = metrics_collector
        self.event_trigger_service = event_trigger_service
        self._triggers: list[_BackgroundTrigger] = []
        self.register_background_trigger(
            (
                "saúde do sistema",
                "saude do sistema",
                "saúde do meu sistema",
                "saude do meu sistema",
                "verifica meu computador",
                "verifique meu computador",
                "verificar meu computador",
                "diagnóstico",
                "diagnostico",
            ),
            handler_name="system_diagnostics",
            default_priority=2,
        )

    def register_background_trigger(
        self,
        keywords: tuple[str, ...],
        handler_name: str,
        *,
        default_priority: int = 3,
        required_resources: dict[str, Any] | None = None,
    ) -> None:
        clean_keywords = tuple(k.strip().casefold() for k in keywords if k.strip())
        if not clean_keywords:
            raise ValueError("Background trigger requires at least one keyword")
        self._triggers.append(
            _BackgroundTrigger(
                keywords=clean_keywords,
                handler_name=handler_name,
                default_priority=default_priority,
                required_resources=dict(required_resources or {}),
            )
        )

    def _ensure_session(self, session_id: str | None) -> str:
        if session_id:
            existing = self.context.conversations.get_session(session_id)
            if existing is not None:
                return existing["id"]
            created = self.context.conversations.create_session(
                "Conversa O.R.O.S.", session_id=session_id
            )
            return created["id"]
        created = self.context.conversations.create_session("Conversa O.R.O.S.")
        return created["id"]

    def _match_trigger(self, message: str, *, source: str | None = None) -> _BackgroundTrigger | None:
        folded = message.casefold()
        for trigger in self._triggers:
            if any(kw in folded for kw in trigger.keywords):
                if self.background_runtime.has_handler(trigger.handler_name):
                    return trigger
        if self.event_trigger_service is not None and self.event_trigger_service.match_phrase(message, source=source) is not None:
            return _BackgroundTrigger((), _EVENT_TRIGGER_HANDLER, 1, {})
        return None

    def handle_message(
        self,
        message: str,
        *,
        session_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ConversationTurnResult:
        clean_msg = (message or "").strip()
        if not clean_msg:
            raise ValueError("Message cannot be empty")

        t_start = time.monotonic()
        meta = dict(metadata or {})
        sid = self._ensure_session(session_id)
        commitment = parse_commitment(
            clean_msg,
            now=datetime.now(ZoneInfo(self.context.config_manager.get().system.timezone)),
        ) if self.focus_guardian is not None else None
        stored_message = "[objetivo sensível omitido sem consentimento]" if commitment is not None and commitment.sensitive else clean_msg

        self.context.conversations.add_message(sid, "user", stored_message, metadata=meta)
        self.context.event_bus.publish(
            Event(
                event_type=StandardEventType.CONVERSATION_MESSAGE_RECEIVED,
                source="runtime.conversation_manager",
                session_id=sid,
                payload={"length": len(clean_msg)},
            )
        )

        history = self.context.conversations.get_messages(sid, limit=20)
        all_tasks = self.background_runtime.list_tasks()
        active_tasks = [t for t in all_tasks if t.state in _ACTIVE_STATES]

        explicit_handler = meta.get("handler_name")
        trigger_source = str(meta.get("trigger_source") or "text")
        trigger = None if explicit_handler or commitment is not None else self._match_trigger(clean_msg, source=trigger_source)

        intent = "direct"
        task_id: str | None = None
        reply = ""

        if meta.get("source") == "focus_timer":
            intent = "focus_sync"
            reply = f"Foco sincronizado: {clean_msg}"
        elif trigger is not None and trigger.handler_name == _EVENT_TRIGGER_HANDLER:
            outcome = self.event_trigger_service.activate_phrase(
                clean_msg,
                source=trigger_source,
                context={"session_id": sid},
            )
            if outcome and outcome.get("accepted"):
                intent = "event_trigger"
                reply = f"Ativação do evento enviada (ID {outcome['activation']['activation_id']}); a execução ainda não foi iniciada."
            else:
                intent = "event_trigger_suppressed"
                reason = (outcome or {}).get("reason", "trigger_unavailable")
                reply = f"O gatilho não foi ativado: {reason}."
        elif explicit_handler or trigger is not None:
            handler_name = str(explicit_handler or trigger.handler_name)  # type: ignore[union-attr]
            priority = int(
                meta.get(
                    "priority",
                    trigger.default_priority if trigger is not None else 3,
                )
            )
            req_res = dict(
                meta.get(
                    "required_resources",
                    trigger.required_resources if trigger is not None else {},
                )
            )
            task = self.context.planning_engine.build_task(
                clean_msg,
                origin="user",
                priority=priority,
                session_id=sid,
                metadata=dict(meta.get("task_metadata", {})),
            )
            task = task.model_copy(update={"required_resources": req_res})
            submitted, _ = self.background_runtime.submit_task(
                task,
                handler_name=handler_name,
                handler_args=meta.get("handler_args"),
                dedup_key=meta.get("dedup_key"),
                recoverable=bool(meta.get("recoverable", True)),
                idempotent=bool(meta.get("idempotent", True)),
                pausable=bool(meta.get("pausable", True)),
            )
            intent = "background_task"
            task_id = submitted.id
            reply = self.response_handler.build_acknowledgement(submitted)
        else:
            control_outcome = self._handle_task_control(clean_msg, all_tasks)
            if control_outcome is not None:
                intent = "task_control"
                reply, task_id = control_outcome
            elif self.focus_guardian is not None and commitment is not None:
                intent = "focus_objective"
                if commitment.sensitive:
                    reply = "Esse objetivo pode conter informação pessoal sensível. Só vou registrá-lo com seu consentimento explícito."
                else:
                    existing = next((goal for goal in self.focus_guardian.objectives.active()
                                     if goal.description.casefold() == commitment.description.casefold()
                                     and goal.deadline == commitment.deadline), None)
                    objective = existing or self.focus_guardian.objectives.create(
                        commitment.description, deadline=commitment.deadline,
                    )
                    reply = (
                        f"{'Já acompanho' if existing else 'Registrei'} o objetivo '{objective.description}' até "
                        f"{objective.deadline.strftime('%d/%m/%Y')}. "
                        "Quais etapas e próxima ação você quer definir?"
                    )
            elif self.direct_responder is not None:
                reply = self.direct_responder(clean_msg, history, active_tasks)
            else:
                reply = self.response_handler.build_direct_reply(
                    clean_msg,
                    history=history,
                    active_tasks=active_tasks,
                )
            if self.focus_guardian is not None and intent == "direct" and _ACTIVITY_RE.search(clean_msg):
                if classify_context(clean_msg) not in {InteractionContext.SENSITIVE, InteractionContext.SECURITY, InteractionContext.CRITICAL}:
                    advice = self.focus_guardian.review_activity(clean_msg)
                    if advice is not None:
                        reply += " " + advice.message

        response_mode = (
            "llm_direct" if intent == "direct" and self.direct_responder is not None else "deterministic"
        )
        self.context.conversations.add_message(
            sid,
            "assistant",
            reply,
            metadata={"intent": intent, "task_id": task_id, "response_mode": response_mode},
        )
        notifications = self.consume_notifications(session_id=sid)
        ack_latency_ms = round((time.monotonic() - t_start) * 1000.0, 2)
        if (
            self.metrics_collector is not None
            and response_mode == "deterministic"
            and hasattr(self.metrics_collector, "record_initial_ack")
        ):
            self.metrics_collector.record_initial_ack(ack_latency_ms, session_id=sid)
        updated_active = [
            t for t in self.background_runtime.list_tasks() if t.state in _ACTIVE_STATES
        ]
        return ConversationTurnResult(
            session_id=sid,
            reply=reply,
            intent=intent,
            task_id=task_id,
            ack_latency_ms=ack_latency_ms,
            notifications=notifications,
            active_tasks_count=len(updated_active),
            response_mode=response_mode,
        )

    def _handle_task_control(
        self, message: str, tasks: list[Task]
    ) -> tuple[str, str | None] | None:
        folded = message.casefold()
        if any(
            phrase in folded
            for phrase in ("listar tarefas", "status das tarefas", "quais tarefas")
        ):
            return self.response_handler.build_task_list_response(tasks), None

        for regex, action, fn in (
            (_CANCEL_RE, "cancel", self.background_runtime.cancel_task),
            (_PAUSE_RE, "pause", self.background_runtime.pause_task),
            (_RESUME_RE, "resume", self.background_runtime.resume_task),
        ):
            match = regex.search(message)
            if match:
                tid = match.group(1).strip()
                try:
                    updated = fn(tid)
                    return (
                        self.response_handler.build_task_action_response(
                            action, updated
                        ),
                        updated.id,
                    )
                except (KeyError, ValueError) as exc:
                    return f"Não foi possível executar ação em {tid}: {exc}", tid
        return None

    def consume_notifications(
        self, session_id: str | None = None
    ) -> list[dict[str, Any]]:
        return self.notification_manager.consume(session_id=session_id)


ConversationalRuntime = ConversationManager
