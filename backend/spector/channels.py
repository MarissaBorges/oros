"""Provider-independent channel adapters, WhatsApp Web bot client, and persistent outbox dispatcher."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Literal, Protocol
from urllib.parse import urlsplit

import httpx
from pydantic import Field

from backend.config.config_manager import ConfigManager
from backend.contracts.common import BaseContract, make_id, utc_now

from .approvals import OutreachApprovalService
from .campaigns import CampaignManager
from .models import Conversation, ConversationMessage, OutreachDraft
from .policies import _br_recipient_variants
from .repository import SpectorRepository


def whatsapp_conversation_candidates(values: list[str | None]) -> list[str]:
    """Expand WhatsApp phone identifiers into normalized Brazilian variants, preserving @lid."""
    candidates: list[str] = []
    for raw_val in values:
        if not raw_val:
            continue
        cleaned = str(raw_val).strip()
        if not cleaned:
            continue
        if cleaned.endswith("@lid"):
            candidates.append(cleaned)
            continue
        user_part = cleaned.split("@")[0].split(":")[0]
        digits = "".join(ch for ch in user_part if ch.isdigit())
        if len(digits) >= 8:
            for variant in _br_recipient_variants(digits):
                candidates.append(variant)
                candidates.append(f"+{variant}")
                candidates.append(f"{variant}@s.whatsapp.net")
        candidates.append(cleaned)
    seen: set[str] = set()
    return [c for c in candidates if not (c in seen or seen.add(c))]


class ChannelDeliveryError(RuntimeError):
    pass


class DeliveryReceipt(BaseContract):
    external_message_id: str = Field(min_length=1)
    status: Literal["sent", "queued", "delivered", "failed"] = "sent"
    provider: str = Field(min_length=1)
    raw: dict[str, Any] = Field(default_factory=dict)


class InboundEnvelope(BaseContract):
    channel: str = Field(min_length=1)
    external_message_id: str = Field(min_length=1)
    external_conversation_id: str | None = None
    sender: str = Field(min_length=1)
    content: str = Field(min_length=1)
    received_at: datetime = Field(default_factory=utc_now)
    raw: dict[str, Any] = Field(default_factory=dict)


class DeliveryStatus(BaseContract):
    external_message_id: str = Field(min_length=1)
    status: Literal["unknown", "queued", "sent", "delivered", "read", "failed"] = "unknown"
    detail: str = ""


class ChannelAdapter(Protocol):
    @property
    def channel_name(self) -> str: ...

    def send_message(
        self, recipient: str, content: str, metadata: dict[str, Any] | None = None
    ) -> DeliveryReceipt: ...

    def receive_message(self, payload: dict[str, Any]) -> InboundEnvelope: ...

    def get_delivery_status(self, message_id: str) -> DeliveryStatus: ...


class SimulatedChannelAdapter:
    """In-memory deterministic channel adapter for tests and local offline simulation."""

    def __init__(self, channel_name: str = "whatsapp") -> None:
        self._channel_name = channel_name.strip().lower()
        self.sent: list[dict[str, Any]] = []
        self.statuses: dict[str, str] = {}
        self.fail_next_send: str | None = None
        self._paired = False
        self._phone_number: str | None = None
        self._qr_payload: str | None = None
        self._qr_expires_at: str | None = None

    @property
    def channel_name(self) -> str:
        return self._channel_name

    def send_message(
        self, recipient: str, content: str, metadata: dict[str, Any] | None = None
    ) -> DeliveryReceipt:
        if self.fail_next_send is not None:
            msg = self.fail_next_send
            self.fail_next_send = None
            raise ChannelDeliveryError(msg)
        ext_id = make_id("simmsg")
        self.sent.append({"external_message_id": ext_id, "recipient": recipient, "content": content, "metadata": metadata or {}})
        self.statuses[ext_id] = "sent"
        return DeliveryReceipt(external_message_id=ext_id, status="sent", provider="simulated")

    def receive_message(self, payload: dict[str, Any]) -> InboundEnvelope:
        ext_id = str(payload.get("external_message_id") or "").strip()
        sender = str(payload.get("sender") or payload.get("from") or "").strip()
        content = str(payload.get("content") or payload.get("body") or "").strip()
        if not ext_id or not sender or not content:
            raise ValueError("Inbound payload requires external_message_id, sender, and content")
        return InboundEnvelope(
            channel=self._channel_name,
            external_message_id=ext_id,
            external_conversation_id=payload.get("external_conversation_id") or sender,
            sender=sender,
            content=content,
            raw=dict(payload),
        )

    def get_delivery_status(self, message_id: str) -> DeliveryStatus:
        status = self.statuses.get(message_id, "unknown")
        return DeliveryStatus(external_message_id=message_id, status=status)

    def get_session_status(self) -> dict[str, Any]:
        status = "connected" if self._paired else ("qr_ready" if self._qr_payload else "disconnected")
        return {
            "connected": self._paired,
            "status": status,
            "phone_number": self._phone_number,
            "qr_code": self._qr_payload,
            "qr_expires_at": self._qr_expires_at,
            "bot_url_configured": False,
            "provider": "simulated",
            "detail": (
                "Modo simulação local (defina SPECTOR_WHATSAPP_BOT_URL para parear um bot WhatsApp Web real)."
            ),
        }

    def request_qr_code(self) -> dict[str, Any]:
        self._paired = False
        self._qr_payload = f"spector-sim://whatsapp/pair/{make_id('qr')}"
        self._qr_expires_at = (utc_now() + timedelta(minutes=2)).isoformat()
        return {
            "connected": False,
            "status": "qr_ready",
            "phone_number": None,
            "qr_code": self._qr_payload,
            "qr_expires_at": self._qr_expires_at,
            "bot_url_configured": False,
            "provider": "simulated",
            "detail": (
                "QR Code de simulação gerado. Para pareamento real com celular, configure SPECTOR_WHATSAPP_BOT_URL."
            ),
        }

    def disconnect_session(self) -> dict[str, Any]:
        self._paired = False
        self._phone_number = None
        self._qr_payload = None
        self._qr_expires_at = None
        return self.get_session_status()


class WhatsAppWebBotAdapter:
    """HTTP adapter isolating any WhatsApp Web bot service behind ChannelAdapter."""

    def __init__(
        self,
        base_url: str,
        *,
        api_token_env: str = "SPECTOR_WHATSAPP_BOT_TOKEN",
        webhook_secret_env: str = "SPECTOR_WHATSAPP_WEBHOOK_SECRET",
        client: httpx.Client | None = None,
        timeout_seconds: float = 15.0,
    ) -> None:
        parsed = urlsplit(base_url.strip())
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("WhatsApp bot base_url must be a valid http/https URL")
        self._base_url = base_url.rstrip("/")
        self._api_token_env = api_token_env
        self._webhook_secret_env = webhook_secret_env
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=timeout_seconds)

    @property
    def channel_name(self) -> str:
        return "whatsapp"

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        token = os.getenv(self._api_token_env, "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def verify_webhook_signature(self, raw_body: bytes, signature_header: str) -> bool:
        secret = os.getenv(self._webhook_secret_env, "").strip()
        if not secret:
            return False
        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        provided = signature_header.removeprefix("sha256=").strip()
        return hmac.compare_digest(expected, provided)

    def send_message(
        self, recipient: str, content: str, metadata: dict[str, Any] | None = None
    ) -> DeliveryReceipt:
        try:
            resp = self._client.post(
                f"{self._base_url}/messages",
                json={"recipient": recipient, "content": content, "metadata": metadata or {}},
                headers=self._headers(),
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as exc:
            raise ChannelDeliveryError(f"WhatsApp bot send failed: {exc}") from exc
        ext_id = str(data.get("message_id") or data.get("id") or "").strip()
        if not ext_id:
            raise ChannelDeliveryError("WhatsApp bot returned empty message_id")
        return DeliveryReceipt(external_message_id=ext_id, status="sent", provider="whatsapp_web_bot", raw=data)

    def receive_message(self, payload: dict[str, Any]) -> InboundEnvelope:
        ext_id = str(payload.get("message_id") or payload.get("external_message_id") or "").strip()
        sender = str(payload.get("from") or payload.get("sender") or "").strip()
        content = str(payload.get("body") or payload.get("content") or "").strip()
        if not ext_id or not sender or not content:
            raise ValueError("WhatsApp webhook payload requires message_id, from/sender, and body/content")
        return InboundEnvelope(
            channel="whatsapp",
            external_message_id=ext_id,
            external_conversation_id=str(payload.get("chat_id") or payload.get("external_conversation_id") or sender),
            sender=sender,
            content=content,
            raw=dict(payload),
        )

    def get_delivery_status(self, message_id: str) -> DeliveryStatus:
        try:
            resp = self._client.get(
                f"{self._base_url}/messages/{message_id}",
                headers=self._headers(),
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as exc:
            return DeliveryStatus(external_message_id=message_id, status="unknown", detail=str(exc))
        raw_status = str(data.get("status") or "unknown").lower()
        allowed = {"unknown", "queued", "sent", "delivered", "read", "failed"}
        return DeliveryStatus(
            external_message_id=message_id,
            status=raw_status if raw_status in allowed else "unknown",
            detail=str(data.get("detail") or ""),
        )

    def _normalize_session_payload(self, data: dict[str, Any], *, default_status: str = "disconnected") -> dict[str, Any]:
        raw_status = str(data.get("status") or default_status).strip().lower()
        connected = bool(
            data.get("connected")
            or raw_status in ("connected", "ready", "authenticated", "online")
        )
        me = data.get("me") if isinstance(data.get("me"), dict) else {}
        phone = data.get("phone_number") or data.get("phone") or me.get("id") or me.get("phone")
        qr_code = data.get("qr_code") or data.get("qr")
        qr_svg = data.get("qr_svg")
        qr_data_url = data.get("qr_data_url") or data.get("qr_image")
        if qr_code and not connected and raw_status in ("disconnected", "pending", ""):
            raw_status = "qr_ready"
        return {
            "connected": connected,
            "status": "connected" if connected else raw_status,
            "phone_number": str(phone) if phone else None,
            "qr_code": str(qr_code) if qr_code else None,
            "qr_svg": str(qr_svg) if qr_svg else None,
            "qr_data_url": str(qr_data_url) if qr_data_url else None,
            "qr_expires_at": data.get("qr_expires_at") or data.get("expires_at"),
            "bot_url_configured": True,
            "provider": "whatsapp_web_bot",
            "detail": str(data.get("detail") or ""),
        }

    def get_session_status(self) -> dict[str, Any]:
        try:
            resp = self._client.get(f"{self._base_url}/session", headers=self._headers())
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, dict):
                data = {}
            return self._normalize_session_payload(data)
        except httpx.HTTPError as exc:
            return {
                "connected": False,
                "status": "disconnected",
                "phone_number": None,
                "qr_code": None,
                "qr_svg": None,
                "qr_data_url": None,
                "qr_expires_at": None,
                "bot_url_configured": True,
                "provider": "whatsapp_web_bot",
                "detail": f"Bot WhatsApp Web indisponível em {self._base_url}: {exc}",
            }

    def request_qr_code(self) -> dict[str, Any]:
        try:
            resp = self._client.post(f"{self._base_url}/session/qr", headers=self._headers())
            if resp.status_code in (404, 405):
                resp = self._client.get(f"{self._base_url}/qr", headers=self._headers())
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, dict):
                data = {}
            return self._normalize_session_payload(data, default_status="qr_ready")
        except httpx.HTTPError as exc:
            return {
                "connected": False,
                "status": "error",
                "phone_number": None,
                "qr_code": None,
                "qr_svg": None,
                "qr_data_url": None,
                "qr_expires_at": None,
                "bot_url_configured": True,
                "provider": "whatsapp_web_bot",
                "detail": f"Falha ao solicitar QR Code em {self._base_url}: {exc}",
            }

    def disconnect_session(self) -> dict[str, Any]:
        try:
            resp = self._client.post(f"{self._base_url}/session/disconnect", headers=self._headers())
            if resp.status_code in (404, 405):
                resp = self._client.delete(f"{self._base_url}/session", headers=self._headers())
            resp.raise_for_status()
            data = resp.json() if resp.content else {}
            if not isinstance(data, dict):
                data = {}
            normalized = self._normalize_session_payload(data, default_status="disconnected")
            normalized["connected"] = False
            if normalized["status"] == "connected":
                normalized["status"] = "disconnected"
            return normalized
        except httpx.HTTPError as exc:
            return {
                "connected": False,
                "status": "error",
                "phone_number": None,
                "qr_code": None,
                "qr_svg": None,
                "qr_data_url": None,
                "qr_expires_at": None,
                "bot_url_configured": True,
                "provider": "whatsapp_web_bot",
                "detail": f"Falha ao desconectar sessão WhatsApp: {exc}",
            }

    def close(self) -> None:
        if self._owns_client:
            self._client.close()


class OutreachDispatcher:
    """Persists outbox, verifies single-use approvals before first outreach, and ingests webhooks idempotently."""

    def __init__(
        self,
        repository: SpectorRepository,
        approvals: OutreachApprovalService,
        *,
        config: ConfigManager | None = None,
        campaigns: CampaignManager | None = None,
        policy_guard: Any | None = None,
        adapters: list[ChannelAdapter] | None = None,
        conversation_manager: Any | None = None,
    ) -> None:
        self.repository = repository
        self.approvals = approvals
        self.config = config
        self.campaigns = campaigns
        self.policy_guard = policy_guard
        self.conversation_manager = conversation_manager
        self._adapters: dict[str, ChannelAdapter] = {}
        for adapter in adapters or []:
            self.register_adapter(adapter)

    def _require_enabled(self) -> None:
        if self.config is not None and not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")

    def register_adapter(self, adapter: ChannelAdapter) -> None:
        self._adapters[adapter.channel_name.strip().lower()] = adapter

    def adapter_for(self, channel: str) -> ChannelAdapter:
        key = channel.strip().lower()
        if key not in self._adapters:
            raise ValueError(f"No channel adapter registered for '{channel}'")
        return self._adapters[key]

    @staticmethod
    def _row_to_outbox(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["metadata"] = json.loads(data.pop("metadata_json"))
        return data

    def _get_or_create_conversation(
        self,
        *,
        campaign_id: str,
        company_id: str,
        contact_id: str | None,
        channel: str,
        external_conversation_id: str,
    ) -> Conversation:
        with self.repository.db.connect() as conn:
            row = conn.execute(
                """SELECT id FROM spector_conversation
                   WHERE channel = ? AND external_conversation_id = ?""",
                (channel, external_conversation_id),
            ).fetchone()
            if row is not None:
                conv = self.repository._get_in_conn(conn, Conversation, row["id"])
                if conv is not None:
                    return conv
            row2 = conn.execute(
                """SELECT id FROM spector_conversation
                   WHERE campaign_id = ? AND company_id = ? AND channel = ?
                   ORDER BY created_at DESC LIMIT 1""",
                (campaign_id, company_id, channel),
            ).fetchone()
            if row2 is not None:
                conv = self.repository._get_in_conn(conn, Conversation, row2["id"])
                if conv is not None:
                    return conv
        conv = Conversation(
            company_id=company_id,
            contact_id=contact_id,
            campaign_id=campaign_id,
            channel=channel,
            external_conversation_id=external_conversation_id,
            status="open",
        )
        saved = self.repository.save(conv)
        assert isinstance(saved, Conversation)
        return saved

    def send_initial_outreach(
        self,
        *,
        campaign_id: str,
        company_id: str,
        draft_id: str,
        approval_id: str,
        approval_token: str,
        recipient: str,
        channel: str,
        idempotency_key: str,
        contact_id: str | None = None,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        """Execute approved first outreach once, consuming approval before touching external channel."""
        self._require_enabled()
        at = as_of or utc_now()
        if at.tzinfo is None:
            raise ValueError("Timezone-aware send time required")
        clean_channel = channel.strip().lower()
        clean_recipient = recipient.strip()
        if not idempotency_key.strip():
            raise ValueError("idempotency_key is required")

        with self.repository.db.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM spector_outbox_message WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                return self._row_to_outbox(existing)
            draft = self.repository._get_in_conn(conn, OutreachDraft, draft_id)
        if draft is None or draft.campaign_id != campaign_id or draft.company_id != company_id:
            raise ValueError("Outreach draft not found for opportunity")

        adapter = self.adapter_for(clean_channel)

        if self.policy_guard is not None:
            decision = self.policy_guard.check_send_allowed(
                campaign_id, clean_recipient, clean_channel, message_kind="initial_outreach", as_of=at
            )
            if not decision.allowed:
                raise ChannelDeliveryError(f"Send blocked by outreach policy: {decision.reason}")

        consumed = self.approvals.verify_and_consume(
            approval_id,
            token=approval_token,
            recipient=clean_recipient,
            channel=clean_channel,
            message=draft.message,
            idempotency_key=idempotency_key,
            as_of=at,
        )

        conv = self._get_or_create_conversation(
            campaign_id=campaign_id,
            company_id=company_id,
            contact_id=contact_id or consumed.get("contact_id"),
            channel=clean_channel,
            external_conversation_id=clean_recipient,
        )
        outbox_id = make_id("sob")
        now_iso = at.isoformat()
        with self.repository.db.transaction() as conn:
            conn.execute(
                """INSERT INTO spector_outbox_message (
                    id, campaign_id, company_id, conversation_id, draft_id, approval_id,
                    channel, recipient, content, message_kind, status, idempotency_key,
                    scheduled_for, attempt_count, metadata_json, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    outbox_id,
                    campaign_id,
                    company_id,
                    conv.id,
                    draft_id,
                    approval_id,
                    clean_channel,
                    clean_recipient,
                    draft.message,
                    "initial_outreach",
                    "sending",
                    idempotency_key,
                    now_iso,
                    1,
                    json.dumps({"approval_id": approval_id}, sort_keys=True),
                    now_iso,
                    now_iso,
                ),
            )

        try:
            receipt = adapter.send_message(
                clean_recipient,
                draft.message,
                metadata={"campaign_id": campaign_id, "outbox_id": outbox_id, "draft_id": draft_id},
            )
        except Exception as exc:
            with self.repository.db.transaction() as conn:
                conn.execute(
                    """UPDATE spector_outbox_message
                       SET status = 'failed', last_error = ?, updated_at = ?
                       WHERE id = ?""",
                    (str(exc), utc_now().isoformat(), outbox_id),
                )
            if self.policy_guard is not None:
                self.policy_guard.record_delivery_event(
                    "failed", campaign_id=campaign_id, recipient=clean_recipient, channel=clean_channel, as_of=at
                )
            raise ChannelDeliveryError(str(exc)) from exc

        msg = ConversationMessage(
            conversation_id=conv.id,
            direction="outbound",
            content=draft.message,
            external_message_id=receipt.external_message_id,
            delivery_status="sent",
            sender_type="agent",
            sent_at=at,
            metadata={"outbox_id": outbox_id, "draft_id": draft_id, "provider": receipt.provider},
        )
        self.repository.save(msg)
        self.repository.save(conv.model_copy(update={"last_interaction_at": at}))
        with self.repository.db.transaction() as conn:
            conn.execute(
                """UPDATE spector_outbox_message
                   SET status = 'sent', external_message_id = ?, sent_at = ?, updated_at = ?
                   WHERE id = ?""",
                (receipt.external_message_id, now_iso, now_iso, outbox_id),
            )
            conn.execute(
                "UPDATE spector_outreach_draft SET sent_at = ?, updated_at = ? WHERE id = ?",
                (now_iso, now_iso, draft_id),
            )
            CampaignManager.set_opportunity_state(
                conn, campaign_id, company_id, state="awaiting_reply"
            )
            row = conn.execute("SELECT * FROM spector_outbox_message WHERE id = ?", (outbox_id,)).fetchone()

        if self.policy_guard is not None:
            self.policy_guard.record_delivery_event(
                "sent", campaign_id=campaign_id, recipient=clean_recipient, channel=clean_channel, as_of=at
            )
        if self.campaigns is not None:
            self.campaigns.record_event(
                campaign_id,
                "outreach_sent",
                {"outbox_id": outbox_id, "channel": clean_channel, "external_message_id": receipt.external_message_id},
                company_id=company_id,
            )
        return self._row_to_outbox(row)

    def queue_reply(
        self,
        *,
        conversation_id: str,
        recipient: str,
        channel: str,
        content: str,
        message_kind: Literal["conversation_reply", "human_reply"] = "conversation_reply",
        idempotency_key: str,
        scheduled_for: datetime,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Enqueue a conversation/human reply into the persistent outbox idempotently."""
        self._require_enabled()
        if scheduled_for.tzinfo is None:
            raise ValueError("Timezone-aware scheduled_for required")
        with self.repository.db.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM spector_outbox_message WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                return self._row_to_outbox(existing)
            conv = self.repository._get_in_conn(conn, Conversation, conversation_id)
        if conv is None:
            raise ValueError("Conversation not found")

        outbox_id = make_id("sob")
        now_iso = utc_now().isoformat()
        with self.repository.db.transaction() as conn:
            conn.execute(
                """INSERT INTO spector_outbox_message (
                    id, campaign_id, company_id, conversation_id, channel, recipient,
                    content, message_kind, status, idempotency_key, scheduled_for,
                    attempt_count, metadata_json, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    outbox_id,
                    conv.campaign_id,
                    conv.company_id,
                    conv.id,
                    channel.strip().lower(),
                    recipient.strip(),
                    content.strip(),
                    message_kind,
                    "queued",
                    idempotency_key,
                    scheduled_for.isoformat(),
                    0,
                    json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True),
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM spector_outbox_message WHERE id = ?", (outbox_id,)).fetchone()
        return self._row_to_outbox(row)

    def dispatch_due(
        self,
        *,
        as_of: datetime | None = None,
        limit: int = 20,
        conversation_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Dispatch due queued replies whose scheduled_for <= as_of."""
        self._require_enabled()
        at = as_of or utc_now()
        if at.tzinfo is None:
            raise ValueError("Timezone-aware dispatch time required")
        clauses = ["status = 'queued'", "scheduled_for <= ?"]
        params: list[Any] = [at.isoformat()]
        if conversation_id is not None:
            clauses.append("conversation_id = ?")
            params.append(conversation_id)
        params.append(limit)
        with self.repository.db.connect() as conn:
            rows = conn.execute(
                f"""SELECT * FROM spector_outbox_message
                    WHERE {' AND '.join(clauses)}
                    ORDER BY scheduled_for ASC, id ASC LIMIT ?""",
                tuple(params),
            ).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            outbox_id = row["id"]
            if self.policy_guard is not None and row["message_kind"] != "human_reply":
                decision = self.policy_guard.check_send_allowed(
                    row["campaign_id"], row["recipient"], row["channel"], message_kind=row["message_kind"], as_of=at
                )
                if not decision.allowed:
                    with self.repository.db.transaction() as conn:
                        conn.execute(
                            "UPDATE spector_outbox_message SET last_error = ?, updated_at = ? WHERE id = ?",
                            (f"deferred_by_policy:{decision.reason}", at.isoformat(), outbox_id),
                        )
                    continue
            adapter = self.adapter_for(row["channel"])
            try:
                receipt = adapter.send_message(
                    row["recipient"], row["content"], metadata=json.loads(row["metadata_json"])
                )
            except Exception as exc:
                with self.repository.db.transaction() as conn:
                    conn.execute(
                        """UPDATE spector_outbox_message
                           SET status = 'failed', attempt_count = attempt_count + 1, last_error = ?, updated_at = ?
                           WHERE id = ?""",
                        (str(exc), at.isoformat(), outbox_id),
                    )
                    updated = conn.execute("SELECT * FROM spector_outbox_message WHERE id = ?", (outbox_id,)).fetchone()
                results.append(self._row_to_outbox(updated))
                continue

            sender_type = "human" if row["message_kind"] == "human_reply" else "agent"
            self.repository.save(
                ConversationMessage(
                    conversation_id=row["conversation_id"],
                    direction="outbound",
                    content=row["content"],
                    external_message_id=receipt.external_message_id,
                    delivery_status="sent",
                    sender_type=sender_type,
                    sent_at=at,
                    metadata={"outbox_id": outbox_id, "provider": receipt.provider},
                )
            )
            conv = self.repository.get(Conversation, row["conversation_id"])
            if isinstance(conv, Conversation):
                self.repository.save(conv.model_copy(update={"last_interaction_at": at}))
            with self.repository.db.transaction() as conn:
                conn.execute(
                    """UPDATE spector_outbox_message
                       SET status = 'sent', external_message_id = ?, sent_at = ?,
                           attempt_count = attempt_count + 1, updated_at = ?
                       WHERE id = ?""",
                    (receipt.external_message_id, at.isoformat(), at.isoformat(), outbox_id),
                )
                updated = conn.execute("SELECT * FROM spector_outbox_message WHERE id = ?", (outbox_id,)).fetchone()
            if self.policy_guard is not None:
                self.policy_guard.record_delivery_event(
                    "sent", campaign_id=row["campaign_id"], recipient=row["recipient"], channel=row["channel"], as_of=at
                )
            results.append(self._row_to_outbox(updated))
        return results

    def cancel_queued(
        self,
        *,
        conversation_id: str | None = None,
        recipient: str | None = None,
        reason: str = "cancelled",
    ) -> int:
        clauses = ["status = 'queued'"]
        params: list[Any] = []
        if conversation_id is not None:
            clauses.append("conversation_id = ?")
            params.append(conversation_id)
        if recipient is not None:
            clauses.append("recipient = ?")
            params.append(recipient.strip())
        if len(clauses) == 1:
            raise ValueError("Specify conversation_id or recipient to cancel queued messages")
        now_iso = utc_now().isoformat()
        with self.repository.db.transaction() as conn:
            cur = conn.execute(
                f"""UPDATE spector_outbox_message
                    SET status = 'cancelled', last_error = ?, updated_at = ?
                    WHERE {' AND '.join(clauses)}""",
                (reason, now_iso, *params),
            )
            return int(cur.rowcount)

    def sync_delivery_status(self, outbox_id: str) -> dict[str, Any]:
        self._require_enabled()
        with self.repository.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM spector_outbox_message WHERE id = ?", (outbox_id,)
            ).fetchone()
        if row is None:
            raise ValueError("Outbox message not found")
        if not row["external_message_id"]:
            return self._row_to_outbox(row)
        status = self.adapter_for(row["channel"]).get_delivery_status(row["external_message_id"])
        if status.status in ("delivered", "failed"):
            with self.repository.db.transaction() as conn:
                conn.execute(
                    "UPDATE spector_outbox_message SET status = ?, updated_at = ? WHERE id = ?",
                    (status.status, utc_now().isoformat(), outbox_id),
                )
                row = conn.execute("SELECT * FROM spector_outbox_message WHERE id = ?", (outbox_id,)).fetchone()
            if self.policy_guard is not None:
                self.policy_guard.record_delivery_event(
                    status.status,
                    campaign_id=row["campaign_id"],
                    recipient=row["recipient"],
                    channel=row["channel"],
                )
        return self._row_to_outbox(row)

    def receive_inbound(
        self,
        channel: str,
        payload: dict[str, Any],
        *,
        as_of: datetime | None = None,
        auto_reply: bool = False,
    ) -> dict[str, Any]:
        """Parse and deduplicate an inbound webhook message into an existing or spontaneous Conversation."""
        self._require_enabled()
        at = as_of or utc_now()
        clean_channel = channel.strip().lower()
        adapter = self.adapter_for(clean_channel)
        envelope = adapter.receive_message(payload)
        payload_hash = hashlib.sha256(
            json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode()
        ).hexdigest()

        conv: Conversation | None = None
        is_spontaneous = False
        with self.repository.db.transaction() as conn:
            dup = conn.execute(
                "SELECT id FROM spector_webhook_event WHERE channel = ? AND external_message_id = ?",
                (clean_channel, envelope.external_message_id),
            ).fetchone()
            if dup is not None:
                existing_msg = conn.execute(
                    "SELECT id, conversation_id FROM spector_conversation_message WHERE external_message_id = ?",
                    (envelope.external_message_id,),
                ).fetchone()
                return {
                    "duplicate": True,
                    "webhook_event_id": dup["id"],
                    "conversation_id": existing_msg["conversation_id"] if existing_msg else None,
                    "message_id": existing_msg["id"] if existing_msg else None,
                }

            raw_candidates = [envelope.external_conversation_id, envelope.sender]
            if clean_channel == "whatsapp":
                conversation_id_candidates = whatsapp_conversation_candidates(raw_candidates)
            else:
                seen_ids: set[str] = set()
                conversation_id_candidates = [
                    c for c in raw_candidates if c and not (c in seen_ids or seen_ids.add(c))
                ]

            placeholders = ", ".join("?" for _ in conversation_id_candidates)
            conv_row = conn.execute(
                f"""SELECT id FROM spector_conversation
                   WHERE channel = ? AND external_conversation_id IN ({placeholders})
                   ORDER BY COALESCE(last_interaction_at, created_at) DESC, created_at DESC LIMIT 1""",
                (clean_channel, *conversation_id_candidates),
            ).fetchone()
            if conv_row is None:
                if self.conversation_manager is None:
                    raise ValueError("No matching conversation found for inbound message")
                is_spontaneous = True
            else:
                conv = self.repository._get_in_conn(conn, Conversation, conv_row["id"])
                assert conv is not None
                conv_state = conv.current_agent_state or {}
                if conv_state.get("flow") == "spontaneous_attendance" and self.conversation_manager is not None:
                    is_spontaneous = True

            webhook_id = make_id("swh")
            conn.execute(
                """INSERT INTO spector_webhook_event
                   (id, channel, external_message_id, payload_sha256, received_at, processed_at)
                   VALUES (?,?,?,?,?,?)""",
                (webhook_id, clean_channel, envelope.external_message_id, payload_hash, at.isoformat(), at.isoformat()),
            )

        if is_spontaneous and self.conversation_manager is not None:
            spontaneous_res = self.conversation_manager.handle_spontaneous_inbound(
                channel=clean_channel,
                sender=envelope.sender,
                content=envelope.content,
                external_message_id=envelope.external_message_id,
                as_of=at,
                auto_reply=auto_reply,
                conversation=conv,
            )
            return {
                "duplicate": False,
                "webhook_event_id": webhook_id,
                **spontaneous_res,
            }

        assert conv is not None
        msg = ConversationMessage(
            conversation_id=conv.id,
            direction="inbound",
            content=envelope.content,
            external_message_id=envelope.external_message_id,
            delivery_status="delivered",
            sender_type="contact",
            received_at=at,
            metadata={"webhook_event_id": webhook_id, "sender": envelope.sender},
        )
        saved_msg = self.repository.save(msg)
        self.repository.save(conv.model_copy(update={"last_interaction_at": at}))
        with self.repository.db.transaction() as conn:
            CampaignManager.set_opportunity_state(
                conn, conv.campaign_id, conv.company_id, state="in_conversation"
            )
        if self.campaigns is not None:
            self.campaigns.record_event(
                conv.campaign_id,
                "inbound_message_received",
                {"conversation_id": conv.id, "message_id": saved_msg.id, "channel": clean_channel},
                company_id=conv.company_id,
            )
        result: dict[str, Any] = {
            "duplicate": False,
            "webhook_event_id": webhook_id,
            "conversation_id": conv.id,
            "message_id": saved_msg.id,
        }
        if auto_reply and self.conversation_manager is not None:
            result["auto_reply"] = self.conversation_manager.respond_to_inbound_webhook(
                conv.id,
                recipient=envelope.sender,
                as_of=at,
            )
        return result
