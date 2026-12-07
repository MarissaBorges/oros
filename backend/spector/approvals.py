"""Content-bound, recipient-bound, single-use human approvals for first outreach sending."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
from datetime import datetime, timedelta
from typing import Any

from backend.autonomy.permissions.approval_manager import ApprovalManager
from backend.config.config_manager import ConfigManager
from backend.contracts.common import make_id, utc_now
from backend.contracts.policies import PermissionLevel

from .campaigns import CampaignManager
from .models import Contact, OutreachDraft
from .repository import SpectorRepository


class ApprovalError(ValueError):
    pass


class ApprovalNotFound(ApprovalError):
    pass


_NON_HUMAN_ACTORS = frozenset({"model", "llm", "assistant", "agent", "spector", "system"})


def draft_content_hash(
    *,
    draft_id: str,
    campaign_id: str,
    company_id: str,
    contact_id: str | None,
    recipient: str,
    channel: str,
    draft_version: int,
    message: str,
) -> str:
    payload = {
        "draft_id": draft_id,
        "campaign_id": campaign_id,
        "company_id": company_id,
        "contact_id": contact_id,
        "recipient": recipient.strip(),
        "channel": channel.strip().lower(),
        "draft_version": draft_version,
        "message": message,
    }
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def current_draft_version(conn: sqlite3.Connection, draft_id: str) -> int:
    row = conn.execute(
        """SELECT COUNT(*) AS cnt FROM spector_record_history
           WHERE entity_type = 'OutreachDraft' AND entity_id = ?""",
        (draft_id,),
    ).fetchone()
    return max(1, int(row["cnt"])) if row else 1


class OutreachApprovalService:
    """Issues, verifies, consumes, and revokes single-use approvals bound to exact send payloads."""

    def __init__(
        self,
        repository: SpectorRepository,
        *,
        config: ConfigManager | None = None,
        approval_manager: ApprovalManager | None = None,
        campaigns: CampaignManager | None = None,
        default_ttl_seconds: int = 1800,
    ) -> None:
        self.repository = repository
        self.config = config
        self.approval_manager = approval_manager
        self.campaigns = campaigns
        self.default_ttl_seconds = default_ttl_seconds

    def _require_enabled(self) -> None:
        if self.config is not None and not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")

    @staticmethod
    def _validate_human_actor(actor: str) -> str:
        cleaned = actor.strip()
        if not cleaned or cleaned.casefold() in _NON_HUMAN_ACTORS:
            raise ApprovalError("Approval requires an explicit human actor")
        return cleaned

    @staticmethod
    def _audit(
        conn: sqlite3.Connection,
        approval_id: str,
        action: str,
        actor: str,
        reason: str = "",
        metadata: dict[str, Any] | None = None,
        at: datetime | None = None,
    ) -> None:
        conn.execute(
            """INSERT INTO spector_send_approval_audit
               (approval_id, action, actor, reason, metadata_json, created_at)
               VALUES (?,?,?,?,?,?)""",
            (
                approval_id,
                action,
                actor,
                reason,
                json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True),
                (at or utc_now()).isoformat(),
            ),
        )

    def approve_draft(
        self,
        *,
        campaign_id: str,
        company_id: str,
        draft_id: str,
        recipient: str,
        channel: str,
        approved_by: str,
        expected_content_sha256: str | None = None,
        contact_id: str | None = None,
        ttl_seconds: int | None = None,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        """Issue a single-use approval token bound to draft content, version, recipient, and channel."""
        self._require_enabled()
        human_actor = self._validate_human_actor(approved_by)
        clean_recipient = recipient.strip()
        clean_channel = channel.strip().lower()
        if not clean_recipient:
            raise ApprovalError("Recipient is required for send approval")
        if not clean_channel:
            raise ApprovalError("Channel is required for send approval")
        ttl = self.default_ttl_seconds if ttl_seconds is None else ttl_seconds
        if not 60 <= ttl <= 86400:
            raise ApprovalError("Approval TTL must be between 60 and 86400 seconds")

        at = as_of or utc_now()
        if at.tzinfo is None:
            raise ValueError("Timezone-aware approval time required")
        expires_at = at + timedelta(seconds=ttl)

        approval_id = make_id("ssa")
        with self.repository.db.connect() as conn:
            draft = self.repository._get_in_conn(conn, OutreachDraft, draft_id)
            if draft is None or draft.campaign_id != campaign_id or draft.company_id != company_id:
                raise ApprovalNotFound("Outreach draft not found for this opportunity")
            if draft.sent_at is not None:
                raise ApprovalError("Draft has already been sent")
            if draft.channel.strip().lower() != clean_channel:
                raise ApprovalError("Approval channel does not match draft channel")

            resolved_contact_id = contact_id if contact_id is not None else draft.contact_id
            if resolved_contact_id is not None:
                contact = self.repository._get_in_conn(conn, Contact, resolved_contact_id)
                if contact is None or contact.company_id != company_id:
                    raise ApprovalError("Contact does not belong to company")

            version = current_draft_version(conn, draft.id)
            content_hash = draft_content_hash(
                draft_id=draft.id,
                campaign_id=campaign_id,
                company_id=company_id,
                contact_id=resolved_contact_id,
                recipient=clean_recipient,
                channel=clean_channel,
                draft_version=version,
                message=draft.message,
            )
            if expected_content_sha256 is not None and not hmac.compare_digest(
                expected_content_sha256.strip(), content_hash
            ):
                raise ApprovalError("Draft content hash mismatch; review latest version before approving")

        gateway_approval_id: str | None = None
        if self.approval_manager is not None:
            gw_args = {
                "approval_id": approval_id,
                "draft_id": draft_id,
                "recipient": clean_recipient,
                "channel": clean_channel,
                "content_sha256": content_hash,
            }
            gateway_approval_id = self.approval_manager.request(
                "spector_send_outreach",
                "spector.outreach",
                PermissionLevel.P3,
                gw_args,
                campaign_id,
            )
            self.approval_manager.approve(gateway_approval_id, approved_by=human_actor)

        with self.repository.db.transaction() as conn:
            draft = self.repository._get_in_conn(conn, OutreachDraft, draft_id)
            if draft is None or draft.sent_at is not None:
                raise ApprovalError("Draft is unavailable for approval")
            if current_draft_version(conn, draft.id) != version:
                raise ApprovalError("Draft changed concurrently; please re-approve")

            prior_rows = conn.execute(
                "SELECT id FROM spector_send_approval WHERE draft_id = ? AND status = 'approved'",
                (draft.id,),
            ).fetchall()
            for prior in prior_rows:
                conn.execute(
                    """UPDATE spector_send_approval
                       SET status = 'revoked', revoked_at = ?, revocation_reason = 'superseded'
                       WHERE id = ? AND status = 'approved'""",
                    (at.isoformat(), prior["id"]),
                )
                self._audit(
                    conn, prior["id"], "revoked", human_actor, "superseded_by_new_approval", at=at
                )

            raw_token = secrets.token_urlsafe(32)
            token_hash = hashlib.sha256(raw_token.encode()).hexdigest()

            conn.execute(
                """INSERT INTO spector_send_approval (
                    id, draft_id, campaign_id, company_id, contact_id, recipient, channel,
                    draft_version, content_sha256, token_sha256, gateway_approval_id,
                    status, approved_by, approved_at, expires_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    approval_id,
                    draft.id,
                    campaign_id,
                    company_id,
                    resolved_contact_id,
                    clean_recipient,
                    clean_channel,
                    version,
                    content_hash,
                    token_hash,
                    gateway_approval_id,
                    "approved",
                    human_actor,
                    at.isoformat(),
                    expires_at.isoformat(),
                ),
            )
            conn.execute(
                """UPDATE spector_outreach_draft
                   SET approval_status = 'approved', approved_by = ?, approved_at = ?,
                       contact_id = ?, updated_at = ?
                   WHERE id = ?""",
                (human_actor, at.isoformat(), resolved_contact_id, at.isoformat(), draft.id),
            )
            CampaignManager.set_opportunity_state(
                conn, campaign_id, company_id, state="approved"
            )
            self._audit(
                conn,
                approval_id,
                "approved",
                human_actor,
                "explicit_human_approval",
                {"draft_id": draft.id, "draft_version": version, "channel": clean_channel},
                at=at,
            )

        if self.campaigns is not None:
            self.campaigns.record_event(
                campaign_id,
                "send_approved",
                {"approval_id": approval_id, "draft_id": draft_id, "channel": clean_channel},
                company_id=company_id,
            )

        return {
            "approval_id": approval_id,
            "token": raw_token,
            "draft_id": draft_id,
            "campaign_id": campaign_id,
            "company_id": company_id,
            "contact_id": resolved_contact_id,
            "recipient": clean_recipient,
            "channel": clean_channel,
            "draft_version": version,
            "content_sha256": content_hash,
            "gateway_approval_id": gateway_approval_id,
            "status": "approved",
            "approved_by": human_actor,
            "approved_at": at.isoformat(),
            "expires_at": expires_at.isoformat(),
        }

    def revoke_for_draft(
        self,
        draft_id: str,
        *,
        actor: str = "operator",
        reason: str = "draft_modified",
        as_of: datetime | None = None,
    ) -> int:
        self._require_enabled()
        at = as_of or utc_now()
        revoked_ids: list[tuple[str, str, str]] = []
        with self.repository.db.transaction() as conn:
            rows = conn.execute(
                "SELECT id, campaign_id, company_id FROM spector_send_approval WHERE draft_id = ? AND status = 'approved'",
                (draft_id,),
            ).fetchall()
            for row in rows:
                conn.execute(
                    """UPDATE spector_send_approval
                       SET status = 'revoked', revoked_at = ?, revocation_reason = ?
                       WHERE id = ? AND status = 'approved'""",
                    (at.isoformat(), reason, row["id"]),
                )
                self._audit(conn, row["id"], "revoked", actor, reason, at=at)
                revoked_ids.append((row["id"], row["campaign_id"], row["company_id"]))
            if rows:
                conn.execute(
                    """UPDATE spector_outreach_draft
                       SET approval_status = 'revoked', approved_by = NULL, approved_at = NULL, updated_at = ?
                       WHERE id = ? AND sent_at IS NULL""",
                    (at.isoformat(), draft_id),
                )
                for _, camp_id, comp_id in revoked_ids[:1]:
                    CampaignManager.set_opportunity_state(
                        conn, camp_id, comp_id, state="awaiting_review"
                    )
        if self.campaigns is not None:
            for app_id, camp_id, comp_id in revoked_ids:
                self.campaigns.record_event(
                    camp_id,
                    "send_approval_revoked",
                    {"approval_id": app_id, "draft_id": draft_id, "reason": reason},
                    company_id=comp_id,
                )
        return len(revoked_ids)

    def revoke_for_campaign_company(
        self,
        campaign_id: str,
        company_id: str,
        *,
        actor: str = "operator",
        reason: str = "approach_regenerated",
        as_of: datetime | None = None,
    ) -> int:
        with self.repository.db.connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT draft_id FROM spector_send_approval WHERE campaign_id = ? AND company_id = ? AND status = 'approved'",
                (campaign_id, company_id),
            ).fetchall()
        total = 0
        for row in rows:
            total += self.revoke_for_draft(row["draft_id"], actor=actor, reason=reason, as_of=as_of)
        return total

    def revoke(
        self,
        approval_id: str,
        *,
        actor: str = "operator",
        reason: str = "manual_revocation",
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        self._require_enabled()
        at = as_of or utc_now()
        with self.repository.db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM spector_send_approval WHERE id = ?", (approval_id,)
            ).fetchone()
            if row is None:
                raise ApprovalNotFound("Approval not found")
            if row["status"] != "approved":
                raise ApprovalError(f"Only active approvals can be revoked (status={row['status']})")
            conn.execute(
                """UPDATE spector_send_approval
                   SET status = 'revoked', revoked_at = ?, revocation_reason = ?
                   WHERE id = ? AND status = 'approved'""",
                (at.isoformat(), reason, approval_id),
            )
            conn.execute(
                """UPDATE spector_outreach_draft
                   SET approval_status = 'revoked', approved_by = NULL, approved_at = NULL, updated_at = ?
                   WHERE id = ? AND sent_at IS NULL""",
                (at.isoformat(), row["draft_id"]),
            )
            CampaignManager.set_opportunity_state(
                conn, row["campaign_id"], row["company_id"], state="awaiting_review"
            )
            self._audit(conn, approval_id, "revoked", actor, reason, at=at)
        if self.campaigns is not None:
            self.campaigns.record_event(
                row["campaign_id"],
                "send_approval_revoked",
                {"approval_id": approval_id, "draft_id": row["draft_id"], "reason": reason},
                company_id=row["company_id"],
            )
        return self.get(approval_id)

    def verify_and_consume(
        self,
        approval_id: str,
        *,
        token: str,
        recipient: str,
        channel: str,
        message: str,
        idempotency_key: str,
        actor: str = "spector.outreach",
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        """Atomically verify token, expiry, recipient, channel, and draft hash, then consume once."""
        self._require_enabled()
        at = as_of or utc_now()
        if at.tzinfo is None:
            raise ValueError("Timezone-aware consumption time required")
        if not idempotency_key.strip():
            raise ApprovalError("idempotency_key is required")

        error_to_raise: ApprovalError | None = None
        with self.repository.db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM spector_send_approval WHERE id = ?", (approval_id,)
            ).fetchone()
            if row is None:
                raise ApprovalNotFound("Approval not found")

            if row["status"] != "approved":
                self._audit(
                    conn, approval_id, "rejected_consume", actor, f"status_{row['status']}", at=at
                )
                error_to_raise = ApprovalError(f"Approval cannot be used (status={row['status']})")
            else:
                expires_at = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
                if expires_at <= at:
                    conn.execute(
                        "UPDATE spector_send_approval SET status = 'expired' WHERE id = ? AND status = 'approved'",
                        (approval_id,),
                    )
                    conn.execute(
                        """UPDATE spector_outreach_draft
                           SET approval_status = 'revoked', approved_by = NULL, approved_at = NULL, updated_at = ?
                           WHERE id = ? AND sent_at IS NULL""",
                        (at.isoformat(), row["draft_id"]),
                    )
                    self._audit(conn, approval_id, "expired", actor, "ttl_elapsed", at=at)
                    self._audit(conn, approval_id, "rejected_consume", actor, "expired", at=at)
                    error_to_raise = ApprovalError("Approval expired")
                else:
                    provided_hash = hashlib.sha256(token.encode()).hexdigest()
                    if not hmac.compare_digest(provided_hash, row["token_sha256"]):
                        self._audit(conn, approval_id, "rejected_consume", actor, "invalid_token", at=at)
                        error_to_raise = ApprovalError("Invalid approval token")
                    else:
                        draft = self.repository._get_in_conn(conn, OutreachDraft, row["draft_id"])
                        if draft is None or draft.sent_at is not None:
                            self._audit(conn, approval_id, "rejected_consume", actor, "draft_unavailable", at=at)
                            error_to_raise = ApprovalError("Draft missing or already sent")
                        else:
                            current_ver = current_draft_version(conn, draft.id)
                            actual_hash = draft_content_hash(
                                draft_id=draft.id,
                                campaign_id=row["campaign_id"],
                                company_id=row["company_id"],
                                contact_id=row["contact_id"],
                                recipient=recipient,
                                channel=channel,
                                draft_version=current_ver,
                                message=message,
                            )
                            if (
                                not hmac.compare_digest(actual_hash, row["content_sha256"])
                                or draft.message != message
                                or draft.channel.strip().lower() != channel.strip().lower()
                            ):
                                conn.execute(
                                    """UPDATE spector_send_approval
                                       SET status = 'revoked', revoked_at = ?, revocation_reason = 'payload_or_recipient_mismatch'
                                       WHERE id = ? AND status = 'approved'""",
                                    (at.isoformat(), approval_id),
                                )
                                conn.execute(
                                    """UPDATE spector_outreach_draft
                                       SET approval_status = 'revoked', approved_by = NULL, approved_at = NULL, updated_at = ?
                                       WHERE id = ? AND sent_at IS NULL""",
                                    (at.isoformat(), draft.id),
                                )
                                self._audit(
                                    conn, approval_id, "revoked", actor, "payload_or_recipient_mismatch", at=at
                                )
                                self._audit(
                                    conn, approval_id, "rejected_consume", actor, "payload_or_recipient_mismatch", at=at
                                )
                                error_to_raise = ApprovalError(
                                    "Approval invalidated: draft content, recipient, channel or version changed"
                                )
                            else:
                                cur = conn.execute(
                                    """UPDATE spector_send_approval
                                       SET status = 'consumed', consumed_at = ?, idempotency_key = ?
                                       WHERE id = ? AND status = 'approved'""",
                                    (at.isoformat(), idempotency_key, approval_id),
                                )
                                if cur.rowcount != 1:
                                    error_to_raise = ApprovalError("Approval already consumed concurrently")
                                else:
                                    self._audit(
                                        conn,
                                        approval_id,
                                        "consumed",
                                        actor,
                                        "single_use_consumed",
                                        {"idempotency_key": idempotency_key},
                                        at=at,
                                    )
        if error_to_raise is not None:
            raise error_to_raise

        if row["gateway_approval_id"] and self.approval_manager is not None:
            gw_args = {
                "approval_id": approval_id,
                "draft_id": row["draft_id"],
                "recipient": row["recipient"],
                "channel": row["channel"],
                "content_sha256": row["content_sha256"],
            }
            ok = self.approval_manager.consume(
                row["gateway_approval_id"],
                "spector_send_outreach",
                "spector.outreach",
                PermissionLevel.P3,
                gw_args,
                row["campaign_id"],
            )
            if not ok:
                with self.repository.db.transaction() as conn:
                    self._audit(
                        conn, approval_id, "rejected_consume", actor, "gateway_consume_failed", at=at
                    )
                raise ApprovalError("Gateway approval rejected consumption")

        return {
            "approval_id": approval_id,
            "draft_id": row["draft_id"],
            "campaign_id": row["campaign_id"],
            "company_id": row["company_id"],
            "contact_id": row["contact_id"],
            "recipient": row["recipient"],
            "channel": row["channel"],
            "draft_version": row["draft_version"],
            "content_sha256": row["content_sha256"],
            "status": "consumed",
            "consumed_at": at.isoformat(),
            "idempotency_key": idempotency_key,
        }

    def describe_draft(
        self, draft_id: str, *, recipient: str = "", as_of: datetime | None = None
    ) -> dict[str, Any]:
        """Return safe draft hash, version, and latest approval status (no secrets)."""
        at = as_of or utc_now()
        with self.repository.db.connect() as conn:
            draft = self.repository._get_in_conn(conn, OutreachDraft, draft_id)
            if draft is None:
                raise ApprovalNotFound("Outreach draft not found")
            ver = current_draft_version(conn, draft.id)
            latest = conn.execute(
                """SELECT id, recipient, channel, draft_version, content_sha256, status,
                          approved_by, approved_at, expires_at, consumed_at, revoked_at, revocation_reason
                   FROM spector_send_approval
                   WHERE draft_id = ?
                   ORDER BY approved_at DESC, rowid DESC LIMIT 1""",
                (draft.id,),
            ).fetchone()
        resolved_recipient = recipient.strip() or (latest["recipient"] if latest else "")
        preview_hash = (
            draft_content_hash(
                draft_id=draft.id,
                campaign_id=draft.campaign_id,
                company_id=draft.company_id,
                contact_id=draft.contact_id,
                recipient=resolved_recipient,
                channel=draft.channel,
                draft_version=ver,
                message=draft.message,
            )
            if resolved_recipient
            else None
        )
        latest_dict = dict(latest) if latest else None
        if latest_dict and latest_dict["status"] == "approved":
            exp = datetime.fromisoformat(latest_dict["expires_at"].replace("Z", "+00:00"))
            if exp <= at:
                latest_dict["status"] = "expired"
        return {
            "draft_id": draft.id,
            "draft_version": ver,
            "content_sha256": preview_hash,
            "latest_approval": latest_dict,
        }

    def get(self, approval_id: str) -> dict[str, Any]:
        """Return approval metadata and audit trail without exposing token hashes."""
        self._require_enabled()
        with self.repository.db.connect() as conn:
            row = conn.execute(
                """SELECT id, draft_id, campaign_id, company_id, contact_id, recipient, channel,
                          draft_version, content_sha256, gateway_approval_id, status,
                          approved_by, approved_at, expires_at, consumed_at, revoked_at,
                          revocation_reason, idempotency_key
                   FROM spector_send_approval WHERE id = ?""",
                (approval_id,),
            ).fetchone()
            if row is None:
                raise ApprovalNotFound("Approval not found")
            audit_rows = conn.execute(
                """SELECT id, action, actor, reason, metadata_json, created_at
                   FROM spector_send_approval_audit
                   WHERE approval_id = ? ORDER BY id ASC""",
                (approval_id,),
            ).fetchall()
        data = dict(row)
        data["audit"] = [
            {
                "id": a["id"],
                "action": a["action"],
                "actor": a["actor"],
                "reason": a["reason"],
                "metadata": json.loads(a["metadata_json"]),
                "created_at": a["created_at"],
            }
            for a in audit_rows
        ]
        return data
