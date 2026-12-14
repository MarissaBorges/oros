"""Central outreach protection layer: variable delays, global suppression, cadence, and auto-pause."""

from __future__ import annotations

import json
import random
import re
import sqlite3
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import Field, model_validator

from backend.config.config_manager import ConfigManager
from backend.contracts.common import BaseContract, make_id, utc_now

from .repository import SpectorRepository


PROTECTION_STATES = frozenset({"NORMAL", "CAUTION", "PAUSED", "MANUAL_REVIEW", "STOPPED"})
_NON_HUMAN_ACTORS = frozenset({"model", "llm", "assistant", "agent", "spector", "system"})


def normalize_recipient(recipient: str) -> str:
    """Normalize phone/WhatsApp identifiers to digits-only when >= 8 digits, else lowercase text."""
    cleaned = recipient.strip()
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) >= 8:
        return digits
    return cleaned.casefold()


def _br_recipient_variants(key: str) -> list[str]:
    """Return normalized Brazilian phone variants (with/without DDI 55 and 9th digit)."""
    if not key:
        return []
    variants: list[str] = [key]
    if key.isdigit() and len(key) >= 10:
        if key.startswith("55") and len(key) == 12:
            ddd, local8 = key[2:4], key[4:]
            variants.extend([f"55{ddd}9{local8}", f"{ddd}{local8}", f"{ddd}9{local8}"])
        elif key.startswith("55") and len(key) == 13 and key[4] == "9":
            ddd, local8 = key[2:4], key[5:]
            variants.extend([f"55{ddd}{local8}", f"{ddd}9{local8}", f"{ddd}{local8}"])
        elif not key.startswith("55") and len(key) in (10, 11):
            with_ddi = f"55{key}"
            variants.append(with_ddi)
            if len(with_ddi) == 12:
                ddd, local8 = with_ddi[2:4], with_ddi[4:]
                variants.extend([f"55{ddd}9{local8}", f"{ddd}9{local8}"])
            elif len(with_ddi) == 13 and with_ddi[4] == "9":
                ddd, local8 = with_ddi[2:4], with_ddi[5:]
                variants.extend([f"55{ddd}{local8}", f"{ddd}{local8}"])
    seen: set[str] = set()
    return [v for v in variants if not (v in seen or seen.add(v))]


class OutreachPolicyConfig(BaseContract):
    """Configurable operational protection limits (§9.6 & F17)."""

    min_reply_delay_minutes: int = Field(default=1, ge=0, le=120)
    max_reply_delay_minutes: int = Field(default=30, ge=1, le=240)
    min_inter_recipient_minutes: int = Field(default=5, ge=0, le=120)
    max_messages_per_recipient_24h: int = Field(default=3, ge=1, le=50)
    max_followups_without_reply: int = Field(default=2, ge=0, le=10)
    min_followup_interval_hours: int = Field(default=48, ge=1, le=720)
    max_campaign_sends_per_day: int = Field(default=30, ge=1, le=500)
    allowed_start_hour: int = Field(default=8, ge=0, le=23)
    allowed_end_hour: int = Field(default=20, ge=1, le=24)
    refusal_window_hours: int = Field(default=24, ge=1, le=168)
    max_refusals_count: int = Field(default=5, ge=1, le=100)
    max_refusal_rate: float = Field(default=0.15, ge=0.01, le=1.0)
    caution_refusal_rate: float = Field(default=0.08, ge=0.01, le=1.0)
    min_sends_for_rate: int = Field(default=5, ge=1, le=100)
    pause_duration_hours: int = Field(default=24, ge=24, le=720)

    @model_validator(mode="after")
    def _validate_ranges(self) -> "OutreachPolicyConfig":
        if self.min_reply_delay_minutes > self.max_reply_delay_minutes:
            raise ValueError("min_reply_delay_minutes cannot exceed max_reply_delay_minutes")
        if self.allowed_start_hour >= self.allowed_end_hour:
            raise ValueError("allowed_start_hour must be less than allowed_end_hour")
        if self.caution_refusal_rate > self.max_refusal_rate:
            raise ValueError("caution_refusal_rate cannot exceed max_refusal_rate")
        return self


class PolicyCheckResult(BaseContract):
    allowed: bool
    reason: str
    protection_state: str
    next_allowed_at: str | None = None


class OutreachPolicyGuard:
    """Mandatory central gate enforced before every automated outreach or reply dispatch."""

    def __init__(
        self,
        repository: SpectorRepository,
        *,
        config: ConfigManager | None = None,
        policy: OutreachPolicyConfig | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.repository = repository
        self.config = config
        self.policy = policy or OutreachPolicyConfig()
        self._rng = rng or random.Random()

    def _require_enabled(self) -> None:
        if self.config is not None and not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")

    @staticmethod
    def _audit(
        conn: sqlite3.Connection,
        event_type: str,
        from_state: str | None,
        to_state: str | None,
        actor: str,
        reason: str,
        metadata: dict[str, Any] | None = None,
        at: datetime | None = None,
    ) -> None:
        conn.execute(
            """INSERT INTO spector_protection_audit
               (event_type, from_state, to_state, actor, reason, metadata_json, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (
                event_type,
                from_state,
                to_state,
                actor,
                reason,
                json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True),
                (at or utc_now()).isoformat(),
            ),
        )

    def _ensure_state_in_conn(self, conn: sqlite3.Connection, at: datetime) -> sqlite3.Row:
        row = conn.execute("SELECT * FROM spector_protection_state WHERE id = 1").fetchone()
        if row is None:
            conn.execute(
                """INSERT INTO spector_protection_state (id, state, reason, paused_until, updated_at, updated_by)
                   VALUES (1, 'NORMAL', 'initial_state', NULL, ?, 'system')""",
                (at.isoformat(),),
            )
            row = conn.execute("SELECT * FROM spector_protection_state WHERE id = 1").fetchone()
        return row

    def get_protection_state(self) -> dict[str, Any]:
        self._require_enabled()
        with self.repository.db.transaction() as conn:
            return dict(self._ensure_state_in_conn(conn, utc_now()))

    def next_reply_delay(
        self, *, min_minutes: int | None = None, max_minutes: int | None = None
    ) -> timedelta:
        lo = self.policy.min_reply_delay_minutes if min_minutes is None else min_minutes
        hi = self.policy.max_reply_delay_minutes if max_minutes is None else max_minutes
        if lo < 0 or lo > hi:
            raise ValueError("Invalid reply delay bounds")
        seconds = self._rng.randint(lo * 60, hi * 60)
        return timedelta(seconds=seconds)

    def is_suppressed(self, recipient: str) -> bool:
        key = normalize_recipient(recipient)
        if not key:
            return False
        variants = _br_recipient_variants(key)
        placeholders = ", ".join("?" for _ in variants)
        with self.repository.db.connect() as conn:
            row = conn.execute(
                f"SELECT 1 FROM spector_suppression_list WHERE recipient_key IN ({placeholders})",
                tuple(variants),
            ).fetchone()
            return row is not None

    def register_refusal(
        self,
        recipient: str,
        *,
        channel: str,
        reason: str,
        campaign_id: str | None = None,
        conversation_id: str | None = None,
        excerpt: str = "",
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        """Add recipient to global suppression list, cancel queued outbox sends, and re-evaluate safety."""
        self._require_enabled()
        at = as_of or utc_now()
        key = normalize_recipient(recipient)
        if not key:
            raise ValueError("Recipient cannot be empty")
        supp_id = make_id("sup")
        with self.repository.db.transaction() as conn:
            conn.execute(
                """INSERT OR IGNORE INTO spector_suppression_list
                   (id, recipient_key, channel, reason, source_conversation_id, evidence_excerpt, created_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (supp_id, key, channel.strip().lower(), reason, conversation_id, excerpt[:240], at.isoformat()),
            )
            queued = conn.execute(
                "SELECT id, recipient FROM spector_outbox_message WHERE status = 'queued'"
            ).fetchall()
            cancel_ids = [r["id"] for r in queued if normalize_recipient(r["recipient"]) == key]
            for oid in cancel_ids:
                conn.execute(
                    """UPDATE spector_outbox_message
                       SET status = 'cancelled', last_error = 'suppressed_refusal', updated_at = ?
                       WHERE id = ?""",
                    (at.isoformat(), oid),
                )
            conn.execute(
                """INSERT INTO spector_delivery_telemetry
                   (campaign_id, recipient_key, channel, event_type, created_at)
                   VALUES (?,?,?,?,?)""",
                (campaign_id, key, channel.strip().lower(), "refusal", at.isoformat()),
            )
            self._audit(
                conn,
                "suppression_added",
                None,
                None,
                "policy_guard",
                reason,
                {"recipient_key": key, "cancelled_outbox": len(cancel_ids)},
                at=at,
            )
            row = conn.execute(
                "SELECT * FROM spector_suppression_list WHERE recipient_key = ?", (key,)
            ).fetchone()
        protection = self.evaluate_protection_indicators(as_of=at)
        return {**dict(row), "cancelled_outbox": len(cancel_ids), "protection_state": protection["state"]}

    def record_delivery_event(
        self,
        event_type: str,
        *,
        campaign_id: str | None = None,
        recipient: str,
        channel: str,
        as_of: datetime | None = None,
    ) -> None:
        at = as_of or utc_now()
        key = normalize_recipient(recipient)
        with self.repository.db.transaction() as conn:
            conn.execute(
                """INSERT INTO spector_delivery_telemetry
                   (campaign_id, recipient_key, channel, event_type, created_at)
                   VALUES (?,?,?,?,?)""",
                (campaign_id, key, channel.strip().lower(), event_type, at.isoformat()),
            )

    def evaluate_protection_indicators(self, *, as_of: datetime | None = None) -> dict[str, Any]:
        """Evaluate refusal count/rate over window and auto-pause >= 24h on risk thresholds."""
        self._require_enabled()
        at = as_of or utc_now()
        cutoff = (at - timedelta(hours=self.policy.refusal_window_hours)).isoformat()
        with self.repository.db.transaction() as conn:
            cur_row = self._ensure_state_in_conn(conn, at)
            cur_state = str(cur_row["state"])
            counts = {
                r["event_type"]: int(r["cnt"])
                for r in conn.execute(
                    """SELECT event_type, COUNT(*) AS cnt
                       FROM spector_delivery_telemetry
                       WHERE created_at >= ?
                       GROUP BY event_type""",
                    (cutoff,),
                ).fetchall()
            }
            sends = counts.get("sent", 0)
            refusals = counts.get("refusal", 0)
            refusal_rate = (refusals / sends) if sends > 0 else (1.0 if refusals > 0 else 0.0)

            if cur_state in ("MANUAL_REVIEW", "STOPPED"):
                return {**dict(cur_row), "sends_window": sends, "refusals_window": refusals, "refusal_rate": round(refusal_rate, 4)}

            breach_high = (
                refusals >= self.policy.max_refusals_count
                or (sends >= self.policy.min_sends_for_rate and refusal_rate >= self.policy.max_refusal_rate)
            )
            breach_caution = sends >= self.policy.min_sends_for_rate and refusal_rate >= self.policy.caution_refusal_rate

            if breach_high:
                paused_until = (at + timedelta(hours=self.policy.pause_duration_hours)).isoformat()
                next_state = "PAUSED"
                reason = f"refusal_threshold_exceeded (refusals={refusals}, sends={sends}, rate={refusal_rate:.2f})"
                conn.execute(
                    """UPDATE spector_protection_state
                       SET state = ?, reason = ?, paused_until = ?, updated_at = ?, updated_by = 'policy_guard'
                       WHERE id = 1""",
                    (next_state, reason, paused_until, at.isoformat()),
                )
                conn.execute(
                    """UPDATE spector_outbox_message
                       SET status = 'cancelled', last_error = 'global_protection_pause', updated_at = ?
                       WHERE status = 'queued' AND message_kind != 'human_reply'""",
                    (at.isoformat(),),
                )
                self._audit(
                    conn,
                    "auto_paused",
                    cur_state,
                    next_state,
                    "policy_guard",
                    reason,
                    {"paused_until": paused_until, "sends": sends, "refusals": refusals},
                    at=at,
                )
            elif breach_caution and cur_state == "NORMAL":
                reason = f"elevated_refusal_rate (refusals={refusals}, sends={sends}, rate={refusal_rate:.2f})"
                conn.execute(
                    """UPDATE spector_protection_state
                       SET state = 'CAUTION', reason = ?, updated_at = ?, updated_by = 'policy_guard'
                       WHERE id = 1""",
                    (reason, at.isoformat()),
                )
                self._audit(conn, "auto_caution", cur_state, "CAUTION", "policy_guard", reason, at=at)

            updated = dict(self._ensure_state_in_conn(conn, at))
            updated.update({"sends_window": sends, "refusals_window": refusals, "refusal_rate": round(refusal_rate, 4)})
            return updated

    def set_protection_state(
        self,
        state: str,
        *,
        actor: str,
        reason: str,
        paused_until: datetime | None = None,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        self._require_enabled()
        if state not in PROTECTION_STATES:
            raise ValueError(f"Invalid protection state: {state}")
        at = as_of or utc_now()
        with self.repository.db.transaction() as conn:
            cur = self._ensure_state_in_conn(conn, at)
            from_state = str(cur["state"])
            conn.execute(
                """UPDATE spector_protection_state
                   SET state = ?, reason = ?, paused_until = ?, updated_at = ?, updated_by = ?
                   WHERE id = 1""",
                (state, reason, paused_until.isoformat() if paused_until else None, at.isoformat(), actor),
            )
            self._audit(conn, "manual_state_change", from_state, state, actor, reason, at=at)
            return dict(self._ensure_state_in_conn(conn, at))

    def resume_sending(
        self,
        *,
        approved_by: str,
        reason: str = "metrics_reviewed",
        force: bool = False,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        self._require_enabled()
        actor = approved_by.strip()
        if not actor or actor.casefold() in _NON_HUMAN_ACTORS:
            raise ValueError("Resuming sending requires an explicit human actor")
        at = as_of or utc_now()
        with self.repository.db.transaction() as conn:
            cur = self._ensure_state_in_conn(conn, at)
            from_state = str(cur["state"])
            if cur["paused_until"] and not force:
                until = datetime.fromisoformat(cur["paused_until"].replace("Z", "+00:00"))
                if until > at:
                    raise ValueError(f"Protection pause active until {cur['paused_until']}")
            conn.execute(
                """UPDATE spector_protection_state
                   SET state = 'NORMAL', reason = ?, paused_until = NULL, updated_at = ?, updated_by = ?
                   WHERE id = 1""",
                (reason, at.isoformat(), actor),
            )
            self._audit(
                conn,
                "resumed",
                from_state,
                "NORMAL",
                actor,
                reason,
                {"forced": force},
                at=at,
            )
            return dict(self._ensure_state_in_conn(conn, at))

    def check_send_allowed(
        self,
        campaign_id: str,
        recipient: str,
        channel: str,
        *,
        message_kind: str = "initial_outreach",
        as_of: datetime | None = None,
    ) -> PolicyCheckResult:
        """Central gate checking global protection state, suppression, contact hours, cadence, and caps."""
        self._require_enabled()
        at = as_of or utc_now()
        if at.tzinfo is None:
            raise ValueError("Timezone-aware policy check time required")
        key = normalize_recipient(recipient)
        variants = _br_recipient_variants(key)
        is_direct_reply = message_kind == "conversation_reply"

        with self.repository.db.transaction() as conn:
            st_row = self._ensure_state_in_conn(conn, at)
            prot_state = str(st_row["state"])

            if prot_state in ("PAUSED", "MANUAL_REVIEW", "STOPPED"):
                return PolicyCheckResult(
                    allowed=False,
                    reason=f"sending_suspended_{prot_state.lower()}",
                    protection_state=prot_state,
                    next_allowed_at=st_row["paused_until"],
                )

            sup_placeholders = ", ".join("?" for _ in variants)
            sup = conn.execute(
                f"SELECT 1 FROM spector_suppression_list WHERE recipient_key IN ({sup_placeholders})",
                tuple(variants),
            ).fetchone()
            if sup is not None:
                return PolicyCheckResult(
                    allowed=False,
                    reason="recipient_suppressed",
                    protection_state=prot_state,
                )

            if not is_direct_reply:
                tz_name = self.config.get().system.timezone if self.config is not None else "America/Sao_Paulo"
                local_at = at.astimezone(ZoneInfo(tz_name))
                if not (self.policy.allowed_start_hour <= local_at.hour < self.policy.allowed_end_hour):
                    return PolicyCheckResult(
                        allowed=False,
                        reason="outside_contact_hours",
                        protection_state=prot_state,
                    )

                if self.policy.min_inter_recipient_minutes > 0:
                    cadence_cutoff = (
                        at - timedelta(minutes=self.policy.min_inter_recipient_minutes)
                    ).isoformat()
                    recent_other = conn.execute(
                        """SELECT created_at FROM spector_delivery_telemetry
                           WHERE event_type = 'sent' AND recipient_key != ? AND created_at > ?
                           ORDER BY created_at DESC LIMIT 1""",
                        (key, cadence_cutoff),
                    ).fetchone()
                    if recent_other is not None:
                        return PolicyCheckResult(
                            allowed=False,
                            reason="inter_recipient_cadence_window",
                            protection_state=prot_state,
                        )

            cutoff_24h = (at - timedelta(hours=24)).isoformat()
            rec_count = int(
                conn.execute(
                    """SELECT COUNT(*) FROM spector_delivery_telemetry
                       WHERE event_type = 'sent' AND recipient_key = ? AND created_at >= ?""",
                    (key, cutoff_24h),
                ).fetchone()[0]
            )
            rec_cap = (
                max(20, self.policy.max_messages_per_recipient_24h * 5)
                if is_direct_reply
                else self.policy.max_messages_per_recipient_24h
            )
            if rec_count >= rec_cap:
                return PolicyCheckResult(
                    allowed=False,
                    reason="recipient_24h_cap_reached",
                    protection_state=prot_state,
                )

            if not is_direct_reply:
                camp_cap = self.policy.max_campaign_sends_per_day
                if prot_state == "CAUTION":
                    camp_cap = max(1, camp_cap // 2)
                camp_count = int(
                    conn.execute(
                        """SELECT COUNT(*) FROM spector_delivery_telemetry
                           WHERE event_type = 'sent' AND campaign_id = ? AND created_at >= ?""",
                        (campaign_id, cutoff_24h),
                    ).fetchone()[0]
                )
                if camp_count >= camp_cap:
                    return PolicyCheckResult(
                        allowed=False,
                        reason="campaign_daily_cap_reached",
                        protection_state=prot_state,
                    )

            if message_kind != "human_reply":
                conv_rows = conn.execute(
                    """SELECT id FROM spector_conversation
                       WHERE campaign_id = ? AND channel = ? AND external_conversation_id = ?""",
                    (campaign_id, channel.strip().lower(), recipient.strip()),
                ).fetchall()
                if conv_rows:
                    conv_ids = [r["id"] for r in conv_rows]
                    placeholders = ",".join("?" for _ in conv_ids)
                    msgs = conn.execute(
                        f"""SELECT direction, created_at FROM spector_conversation_message
                            WHERE conversation_id IN ({placeholders})
                            ORDER BY created_at DESC""",
                        tuple(conv_ids),
                    ).fetchall()
                    outbound_unreplied = 0
                    for m in msgs:
                        if m["direction"] == "inbound":
                            break
                        outbound_unreplied += 1
                    if outbound_unreplied >= self.policy.max_followups_without_reply + 1:
                        return PolicyCheckResult(
                            allowed=False,
                            reason="max_followups_without_reply_reached",
                            protection_state=prot_state,
                        )

        return PolicyCheckResult(allowed=True, reason="allowed", protection_state=prot_state)
