"""Grounded conversation management, intent classification, and human takeover controls."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta
from typing import Any

from backend.config.config_manager import ConfigManager
from backend.contracts.common import make_id, utc_now

from .campaigns import CampaignManager
from .channels import OutreachDispatcher
from .models import Conversation, ConversationMessage, OutreachDraft, Service
from .qualification import _meaningful_tokens
from .repository import SpectorRepository
from .strategy import validate_message_grounding


ATTENDANCE_MODES = frozenset({"auto_authorized", "approve_each", "human_only"})
_NON_HUMAN_ACTORS = frozenset({"model", "llm", "assistant", "agent", "spector", "system"})

_OPT_OUT_PHRASES = (
    "nao quero receber",
    "não quero receber",
    "pare de me chamar",
    "parar de mandar",
    "pare de mandar",
    "remova meu numero",
    "remover meu numero",
    "tirar meu numero",
    "nao me mande mais",
    "nao me chame mais",
    "nao entre mais em contato",
    "descadastrar",
    "unsubscribe",
    "stop",
)
_OPT_OUT_AMBIGUOUS_PHRASES = (
    "agora nao",
    "talvez depois",
    "nao sei se quero",
    "nao faz sentido agora",
    "talvez nao",
)
_HUMAN_REQUEST_PHRASES = (
    "falar com uma pessoa",
    "falar com um humano",
    "quero um atendente",
    "atendimento humano",
    "falar com alguem",
    "pessoa real",
)
_SENSITIVE_PHRASES = (
    "desconto",
    "negociar",
    "negociacao",
    "abaixar o preco",
    "contrato",
    "clausula",
    "reclamacao",
    "procon",
    "juridico",
    "excecao",
    "parcelar",
)
_INTEREST_PHRASES = (
    "orcamento",
    "proposta",
    "quanto custa",
    "qual o valor",
    "valores",
    "investimento",
    "contratar",
    "agendar uma reuniao",
    "marcar reuniao",
    "agendar reuniao",
    "tenho interesse",
    "queremos fechar",
)


def _norm(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().casefold()
    return " ".join(re.sub(r"[^\w\s?]", " ", ascii_text).split())


def classify_intent(text: str, service: Service | None = None) -> tuple[str, dict[str, Any]]:
    """Deterministically classify inbound contact message against safe commercial rules."""
    normed = _norm(text)
    if any(_norm(phrase) in normed for phrase in _OPT_OUT_PHRASES):
        return "opt_out", {"matched": "explicit_opt_out"}
    if any(_norm(phrase) in normed for phrase in _OPT_OUT_AMBIGUOUS_PHRASES):
        return "opt_out_ambiguous", {"matched": "ambiguous_refusal"}
    if any(_norm(phrase) in normed for phrase in _HUMAN_REQUEST_PHRASES):
        return "human_request", {"matched": "human_requested"}
    if any(_norm(phrase) in normed for phrase in _SENSITIVE_PHRASES):
        return "sensitive_or_negotiation", {"matched": "sensitive_or_negotiation"}
    if any(_norm(phrase) in normed for phrase in _INTEREST_PHRASES):
        return "commercial_interest", {"matched": "commercial_interest"}

    msg_tokens = _meaningful_tokens(text)
    if service is not None:
        for idx, objection in enumerate(service.objections):
            obj_norm = _norm(objection)
            obj_tokens = _meaningful_tokens(objection)
            if (obj_norm and obj_norm in normed) or (
                obj_tokens and len(msg_tokens & obj_tokens) >= min(2, len(obj_tokens))
            ):
                response = (
                    service.responses_to_objections[idx]
                    if idx < len(service.responses_to_objections)
                    else ""
                )
                if response.strip():
                    return "known_objection", {"objection": objection, "response": response}

        service_corpus = " ".join(
            [
                service.short_description,
                service.full_description,
                *service.deliverables,
                *service.benefits,
                *service.requirements,
                *service.limitations,
            ]
        )
        svc_tokens = _meaningful_tokens(service_corpus)
        if msg_tokens & svc_tokens and (
            "?" in text
            or any(k in normed for k in ("como funciona", "o que", "quais", "entrega", "beneficio", "requisito"))
        ):
            return "service_question", {"matched_tokens": sorted(msg_tokens & svc_tokens)}

    if "?" in text or any(k in normed for k in ("voces fazem", "tem integracao", "possui", "funciona com")):
        return "out_of_scope_question", {"matched": "unregistered_question"}
    return "ambiguous", {"matched": "low_confidence"}


class ConversationManager:
    """Drives grounded replies, attendance modes, opt-out handling, and handoff triggers."""

    def __init__(
        self,
        repository: SpectorRepository,
        channels: OutreachDispatcher,
        *,
        config: ConfigManager | None = None,
        campaigns: CampaignManager | None = None,
        handoff_service: Any | None = None,
        policy_guard: Any | None = None,
    ) -> None:
        self.repository = repository
        self.channels = channels
        self.config = config
        self.campaigns = campaigns
        self.handoff_service = handoff_service
        self.policy_guard = policy_guard

    def _require_enabled(self) -> None:
        if self.config is not None and not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")

    def _ensure_control(self, conversation_id: str) -> dict[str, Any]:
        now_iso = utc_now().isoformat()
        with self.repository.db.transaction() as conn:
            conv = self.repository._get_in_conn(conn, Conversation, conversation_id)
            if conv is None:
                raise ValueError("Conversation not found")
            row = conn.execute(
                "SELECT * FROM spector_conversation_control WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
            if row is None:
                conn.execute(
                    """INSERT INTO spector_conversation_control
                       (conversation_id, attendance_mode, automation_paused, pause_reason, auto_replies_sent, updated_at)
                       VALUES (?,?,?,?,?,?)""",
                    (conversation_id, "approve_each", 0, "", 0, now_iso),
                )
                row = conn.execute(
                    "SELECT * FROM spector_conversation_control WHERE conversation_id = ?",
                    (conversation_id,),
                ).fetchone()
        return dict(row)

    def get_control(self, conversation_id: str) -> dict[str, Any]:
        self._require_enabled()
        return self._ensure_control(conversation_id)

    def set_attendance_mode(self, conversation_id: str, mode: str) -> dict[str, Any]:
        self._require_enabled()
        if mode not in ATTENDANCE_MODES:
            raise ValueError(f"Invalid attendance mode: {mode}")
        self._ensure_control(conversation_id)
        now_iso = utc_now().isoformat()
        with self.repository.db.transaction() as conn:
            conn.execute(
                """UPDATE spector_conversation_control
                   SET attendance_mode = ?, updated_at = ?
                   WHERE conversation_id = ?""",
                (mode, now_iso, conversation_id),
            )
        return self.get_control(conversation_id)

    def takeover_human(self, conversation_id: str, *, assigned_to: str) -> dict[str, Any]:
        self._require_enabled()
        owner = assigned_to.strip()
        if not owner:
            raise ValueError("assigned_to is required for human takeover")
        self._ensure_control(conversation_id)
        conv = self.repository.get(Conversation, conversation_id)
        assert isinstance(conv, Conversation)
        self.channels.cancel_queued(conversation_id=conversation_id, reason="human_takeover")
        self.repository.save(conv.model_copy(update={"status": "human", "assigned_to": owner}))
        now_iso = utc_now().isoformat()
        with self.repository.db.transaction() as conn:
            conn.execute(
                """UPDATE spector_conversation_control
                   SET attendance_mode = 'human_only', automation_paused = 1,
                       pause_reason = 'human_takeover', updated_at = ?
                   WHERE conversation_id = ?""",
                (now_iso, conversation_id),
            )
            CampaignManager.set_opportunity_state(
                conn, conv.campaign_id, conv.company_id, state="human_handling"
            )
        if self.campaigns is not None:
            self.campaigns.record_event(
                conv.campaign_id,
                "human_takeover",
                {"conversation_id": conversation_id, "assigned_to": owner},
                company_id=conv.company_id,
            )
        return self.get_control(conversation_id)

    def send_human_message(
        self,
        conversation_id: str,
        *,
        content: str,
        sender: str,
        idempotency_key: str,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        self._require_enabled()
        at = as_of or utc_now()
        conv = self.repository.get(Conversation, conversation_id)
        if not isinstance(conv, Conversation):
            raise ValueError("Conversation not found")
        recipient = conv.external_conversation_id or ""
        if not recipient:
            raise ValueError("Conversation has no external recipient identifier")
        self.channels.queue_reply(
            conversation_id=conversation_id,
            recipient=recipient,
            channel=conv.channel,
            content=content,
            message_kind="human_reply",
            idempotency_key=idempotency_key,
            scheduled_for=at,
            metadata={"sender": sender},
        )
        dispatched = self.channels.dispatch_due(as_of=at, limit=10)
        return next((item for item in dispatched if item["idempotency_key"] == idempotency_key), {})

    def resume_automation(
        self,
        conversation_id: str,
        *,
        approved_by: str,
        mode: str = "auto_authorized",
    ) -> dict[str, Any]:
        self._require_enabled()
        actor = approved_by.strip()
        if not actor or actor.casefold() in _NON_HUMAN_ACTORS:
            raise ValueError("Resuming automation requires a human actor")
        if mode not in ("auto_authorized", "approve_each"):
            raise ValueError("Cannot resume into human_only mode")
        self._ensure_control(conversation_id)
        conv = self.repository.get(Conversation, conversation_id)
        assert isinstance(conv, Conversation)
        if conv.status == "closed":
            raise ValueError("Closed conversation cannot resume automation")
        recipient = conv.external_conversation_id or ""
        if self.policy_guard is not None and recipient and self.policy_guard.is_suppressed(recipient):
            raise ValueError("Suppressed recipient cannot resume automation")

        self.repository.save(conv.model_copy(update={"status": "open"}))
        now_iso = utc_now().isoformat()
        with self.repository.db.transaction() as conn:
            conn.execute(
                """UPDATE spector_conversation_control
                   SET attendance_mode = ?, automation_paused = 0, pause_reason = '', updated_at = ?
                   WHERE conversation_id = ?""",
                (mode, now_iso, conversation_id),
            )
            CampaignManager.set_opportunity_state(
                conn, conv.campaign_id, conv.company_id, state="in_conversation"
            )
        return self.get_control(conversation_id)

    def _linked_service(self, conv: Conversation) -> Service | None:
        with self.repository.db.connect() as conn:
            row = conn.execute(
                """SELECT service_id FROM spector_outreach_draft
                   WHERE campaign_id = ? AND company_id = ? AND service_id IS NOT NULL
                   ORDER BY created_at DESC LIMIT 1""",
                (conv.campaign_id, conv.company_id),
            ).fetchone()
            if row is None:
                return None
            svc = self.repository._get_in_conn(conn, Service, row["service_id"])
            return svc if isinstance(svc, Service) else None

    @staticmethod
    def _build_grounded_reply(intent: str, meta: dict[str, Any], service: Service) -> str:
        if intent == "known_objection":
            reply = f"{meta['response'].strip()} Caso faça sentido, podemos detalhar na conversa."
        else:
            benefits = "; ".join(service.benefits[:2]) if service.benefits else service.short_description
            deliverables = "; ".join(service.deliverables[:2])
            parts = [f"Sobre {service.name}: {service.short_description}"]
            if benefits:
                parts.append(f"Benefícios cadastrados: {benefits}.")
            if deliverables:
                parts.append(f"Entregáveis: {deliverables}.")
            if service.limitations:
                parts.append(f"Observação importante: {service.limitations[0]}.")
            reply = " ".join(parts)
        validate_message_grounding(reply, service)
        return reply

    def approve_pending_reply(
        self,
        conversation_id: str,
        *,
        approved_by: str,
        idempotency_key: str,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        self._require_enabled()
        if not approved_by.strip() or approved_by.strip().casefold() in _NON_HUMAN_ACTORS:
            raise ValueError("Explicit human actor required to approve pending reply")
        at = as_of or utc_now()
        conv = self.repository.get(Conversation, conversation_id)
        if not isinstance(conv, Conversation):
            raise ValueError("Conversation not found")
        pending = (conv.current_agent_state or {}).get("pending_reply")
        if not pending:
            raise ValueError("No pending reply awaiting approval")
        recipient = conv.external_conversation_id or ""
        delay = (
            self.policy_guard.next_reply_delay()
            if self.policy_guard is not None
            else timedelta(minutes=5)
        )
        outbox = self.channels.queue_reply(
            conversation_id=conversation_id,
            recipient=recipient,
            channel=conv.channel,
            content=pending,
            message_kind="conversation_reply",
            idempotency_key=idempotency_key,
            scheduled_for=at + delay,
            metadata={"approved_by": approved_by},
        )
        new_state = {**(conv.current_agent_state or {})}
        new_state.pop("pending_reply", None)
        self.repository.save(conv.model_copy(update={"current_agent_state": new_state}))
        return outbox

    def process_inbound(
        self, conversation_id: str, *, as_of: datetime | None = None
    ) -> dict[str, Any]:
        """Process latest inbound message under attendance mode, catalog grounding, and handoff rules."""
        self._require_enabled()
        at = as_of or utc_now()
        control = self._ensure_control(conversation_id)
        conv = self.repository.get(Conversation, conversation_id)
        assert isinstance(conv, Conversation)

        if (
            control["attendance_mode"] == "human_only"
            or control["automation_paused"]
            or conv.status in ("human", "paused", "closed")
        ):
            return {"action": "blocked_human_control", "conversation_id": conversation_id}

        messages = self.repository.list(
            ConversationMessage, parent_field="conversation_id", parent_id=conversation_id, limit=50
        )
        inbound = next((m for m in messages if isinstance(m, ConversationMessage) and m.direction == "inbound"), None)
        if inbound is None:
            return {"action": "no_inbound_message", "conversation_id": conversation_id}

        service = self._linked_service(conv)
        intent, meta = classify_intent(inbound.content, service)
        now_iso = at.isoformat()
        with self.repository.db.transaction() as conn:
            conn.execute(
                "UPDATE spector_conversation_control SET last_intent = ?, updated_at = ? WHERE conversation_id = ?",
                (intent, now_iso, conversation_id),
            )

        if intent == "opt_out":
            self.channels.cancel_queued(conversation_id=conversation_id, reason="opt_out")
            self.repository.save(conv.model_copy(update={"status": "closed"}))
            with self.repository.db.transaction() as conn:
                conn.execute(
                    """UPDATE spector_conversation_control
                       SET automation_paused = 1, pause_reason = 'opt_out', updated_at = ?
                       WHERE conversation_id = ?""",
                    (now_iso, conversation_id),
                )
                CampaignManager.set_opportunity_state(
                    conn, conv.campaign_id, conv.company_id, state="closed"
                )
            if self.policy_guard is not None and conv.external_conversation_id:
                self.policy_guard.register_refusal(
                    conv.external_conversation_id,
                    channel=conv.channel,
                    reason="inbound_opt_out",
                    campaign_id=conv.campaign_id,
                    conversation_id=conversation_id,
                    excerpt=inbound.content[:240],
                    as_of=at,
                )
            return {"action": "suppressed_opt_out", "intent": intent, "conversation_id": conversation_id}

        handoff_intents = {
            "commercial_interest",
            "human_request",
            "sensitive_or_negotiation",
            "out_of_scope_question",
            "opt_out_ambiguous",
            "ambiguous",
        }
        if intent in handoff_intents or service is None:
            reason = intent if service is not None else "missing_service_context"
            if self.handoff_service is not None:
                handoff = self.handoff_service.trigger_handoff(
                    conversation_id, reason=reason, last_client_message=inbound.content, as_of=at
                )
                return {
                    "action": "handoff_triggered",
                    "intent": intent,
                    "handoff_id": handoff["id"],
                    "conversation_id": conversation_id,
                }
            self.channels.cancel_queued(conversation_id=conversation_id, reason=reason)
            self.repository.save(conv.model_copy(update={"status": "paused"}))
            with self.repository.db.transaction() as conn:
                conn.execute(
                    """UPDATE spector_conversation_control
                       SET automation_paused = 1, pause_reason = ?, updated_at = ?
                       WHERE conversation_id = ?""",
                    (reason, now_iso, conversation_id),
                )
                CampaignManager.set_opportunity_state(
                    conn, conv.campaign_id, conv.company_id, state="requires_human"
                )
            return {"action": "requires_human", "intent": intent, "conversation_id": conversation_id}

        reply_text = self._build_grounded_reply(intent, meta, service)
        if control["attendance_mode"] == "approve_each":
            self.repository.save(
                conv.model_copy(
                    update={
                        "current_agent_state": {
                            **(conv.current_agent_state or {}),
                            "pending_reply": reply_text,
                            "last_intent": intent,
                        }
                    }
                )
            )
            return {
                "action": "awaiting_reply_approval",
                "intent": intent,
                "pending_reply": reply_text,
                "conversation_id": conversation_id,
            }

        delay = (
            self.policy_guard.next_reply_delay()
            if self.policy_guard is not None
            else timedelta(minutes=5)
        )
        recipient = conv.external_conversation_id or ""
        outbox = self.channels.queue_reply(
            conversation_id=conversation_id,
            recipient=recipient,
            channel=conv.channel,
            content=reply_text,
            message_kind="conversation_reply",
            idempotency_key=make_id("auto"),
            scheduled_for=at + delay,
            metadata={"intent": intent},
        )
        with self.repository.db.transaction() as conn:
            conn.execute(
                """UPDATE spector_conversation_control
                   SET auto_replies_sent = auto_replies_sent + 1, updated_at = ?
                   WHERE conversation_id = ?""",
                (now_iso, conversation_id),
            )
        return {
            "action": "queued_auto_reply",
            "intent": intent,
            "outbox_id": outbox["id"],
            "scheduled_for": outbox["scheduled_for"],
            "conversation_id": conversation_id,
        }
