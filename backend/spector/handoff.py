"""Human handoff detection, structured pause notifications, and operator takeover/resolution."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from backend.config.config_manager import ConfigManager
from backend.contracts.common import utc_now
from backend.contracts.events import Event
from backend.core.event_bus import EventBus

from .campaigns import CampaignManager
from .channels import OutreachDispatcher
from .conversations import ConversationManager
from .models import Company, Conversation, ConversationMessage, Handoff
from .repository import SpectorRepository


class HandoffNotFound(ValueError):
    pass


_PRIORITY_BY_REASON: dict[str, str] = {
    "sensitive_or_negotiation": "urgent",
    "commercial_interest": "high",
    "human_request": "high",
    "out_of_scope_question": "normal",
    "opt_out_ambiguous": "normal",
    "ambiguous": "normal",
    "missing_service_context": "normal",
}


class HandoffService:
    """Pauses automation, formats intervention briefs, and manages human takeover/resolution."""

    def __init__(
        self,
        repository: SpectorRepository,
        conversations: ConversationManager,
        channels: OutreachDispatcher,
        *,
        config: ConfigManager | None = None,
        campaigns: CampaignManager | None = None,
        events: EventBus | None = None,
    ) -> None:
        self.repository = repository
        self.conversations = conversations
        self.channels = channels
        self.config = config
        self.campaigns = campaigns
        self.events = events

    def _require_enabled(self) -> None:
        if self.config is not None and not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")

    def trigger_handoff(
        self,
        conversation_id: str,
        *,
        reason: str,
        last_client_message: str = "",
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        """Pause automation, cancel queued agent replies, and emit a structured Handoff record."""
        self._require_enabled()
        at = as_of or utc_now()
        conv = self.repository.get(Conversation, conversation_id)
        if not isinstance(conv, Conversation):
            raise ValueError("Conversation not found")

        self.conversations.get_control(conversation_id)
        self.channels.cancel_queued(conversation_id=conversation_id, reason=reason)
        self.repository.save(conv.model_copy(update={"status": "paused"}))
        with self.repository.db.transaction() as conn:
            conn.execute(
                """UPDATE spector_conversation_control
                   SET automation_paused = 1, pause_reason = ?, updated_at = ?
                   WHERE conversation_id = ?""",
                (reason, at.isoformat(), conversation_id),
            )
            CampaignManager.set_opportunity_state(
                conn, conv.campaign_id, conv.company_id, state="requires_human"
            )

        company = self.repository.get(Company, conv.company_id)
        company_name = (company.trade_name or company.legal_name) if isinstance(company, Company) else conv.company_id
        messages = self.repository.list(
            ConversationMessage, parent_field="conversation_id", parent_id=conversation_id, limit=10
        )
        history_lines = [
            f"- [{m.direction}/{m.sender_type}] {m.content[:140]}"
            for m in reversed(messages[:5])
            if isinstance(m, ConversationMessage)
        ]
        summary_lines = [
            "SPECTOR — INTERVENÇÃO NECESSÁRIA",
            f"Empresa: {company_name}",
            f"Motivo: {reason}",
            f"Última mensagem do cliente: {last_client_message.strip()[:240] or '(não informada)'}",
            "Histórico recente:",
            *(history_lines or ["- (sem histórico adicional)"]),
            "Estado: AUTOMAÇÃO PAUSADA",
        ]
        suggested = (
            f"Olá! Agradeço o retorno da {company_name}. "
            "Vou assumir pessoalmente este atendimento para responder sua solicitação com precisão."
        )
        priority = _PRIORITY_BY_REASON.get(reason, "normal")
        handoff = Handoff(
            conversation_id=conversation_id,
            reason=reason,
            priority=priority,
            summary="\n".join(summary_lines),
            suggested_response=suggested,
            status="pending",
            created_at=at,
        )
        saved = self.repository.save(handoff)
        assert isinstance(saved, Handoff)

        if self.campaigns is not None:
            self.campaigns.record_event(
                conv.campaign_id,
                "human_handoff_required",
                {"handoff_id": saved.id, "conversation_id": conversation_id, "reason": reason, "priority": priority},
                company_id=conv.company_id,
            )
        elif self.events is not None:
            self.events.publish(
                Event(
                    event_type="spector.human_handoff_required",
                    source="spector.handoff",
                    payload={
                        "handoff_id": saved.id,
                        "conversation_id": conversation_id,
                        "campaign_id": conv.campaign_id,
                        "company_id": conv.company_id,
                        "reason": reason,
                        "priority": priority,
                    },
                )
            )
        return saved.model_dump(mode="json")

    def accept_handoff(self, handoff_id: str, *, assigned_to: str) -> dict[str, Any]:
        self._require_enabled()
        owner = assigned_to.strip()
        if not owner:
            raise ValueError("assigned_to is required")
        handoff = self.repository.get(Handoff, handoff_id)
        if not isinstance(handoff, Handoff):
            raise HandoffNotFound("Handoff not found")
        if handoff.status != "pending":
            raise ValueError(f"Handoff cannot be accepted (status={handoff.status})")
        saved = self.repository.save(handoff.model_copy(update={"status": "accepted"}))
        self.conversations.takeover_human(handoff.conversation_id, assigned_to=owner)
        return saved.model_dump(mode="json")

    def resolve_handoff(
        self,
        handoff_id: str,
        *,
        resolved_by: str,
        resume_mode: str | None = None,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        self._require_enabled()
        actor = resolved_by.strip()
        if not actor:
            raise ValueError("resolved_by is required")
        at = as_of or utc_now()
        handoff = self.repository.get(Handoff, handoff_id)
        if not isinstance(handoff, Handoff):
            raise HandoffNotFound("Handoff not found")
        if handoff.status not in ("pending", "accepted"):
            raise ValueError(f"Handoff cannot be resolved (status={handoff.status})")
        saved = self.repository.save(handoff.model_copy(update={"status": "resolved", "resolved_at": at}))
        if resume_mode is not None:
            self.conversations.resume_automation(
                handoff.conversation_id, approved_by=actor, mode=resume_mode
            )
        return saved.model_dump(mode="json")

    def list_handoffs(
        self, *, status: str | None = None, campaign_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        self._require_enabled()
        if not 1 <= limit <= 500:
            raise ValueError("Invalid handoff limit")
        items = self.repository.list(Handoff, limit=limit)
        results: list[dict[str, Any]] = []
        for h in items:
            if not isinstance(h, Handoff):
                continue
            if status and h.status != status:
                continue
            conv = self.repository.get(Conversation, h.conversation_id)
            if campaign_id and (not isinstance(conv, Conversation) or conv.campaign_id != campaign_id):
                continue
            data = h.model_dump(mode="json")
            if isinstance(conv, Conversation):
                data["campaign_id"] = conv.campaign_id
                data["company_id"] = conv.company_id
            results.append(data)
        return results
