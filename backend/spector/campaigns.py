"""Campaign lifecycle management, opportunity filtering, and progress event stream."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from backend.config.config_manager import ConfigManager
from backend.contracts.common import utc_now
from backend.contracts.events import Event
from backend.core.event_bus import EventBus

from .models import Campaign, Service
from .qualification import PriorityThresholds, QualificationWeights
from .repository import SpectorRepository


class CampaignNotFound(ValueError):
    pass


OPPORTUNITY_STATES = frozenset({
    "researching",
    "research_completed",
    "awaiting_review",
    "awaiting_approval",
    "approved",
    "message_sent",
    "awaiting_reply",
    "in_conversation",
    "requires_human",
    "human_handling",
    "converted",
    "discarded",
    "closed",
})

CAMPAIGN_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"active", "cancelled"},
    "active": {"paused", "completed", "cancelled"},
    "paused": {"active", "completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}

EDITABLE_CAMPAIGN_FIELDS = frozenset({
    "name",
    "description",
    "objective",
    "target_market",
    "target_region",
    "target_business_types",
    "target_profile",
    "service_ids",
    "configuration",
})


class CampaignManager:
    """Manages commercial campaigns, progress aggregation, and persisted SSE events."""

    def __init__(
        self,
        repository: SpectorRepository,
        *,
        config: ConfigManager | None = None,
        events: EventBus | None = None,
    ) -> None:
        self.repository = repository
        self.config = config
        self.events = events

    def _require_enabled(self) -> None:
        if self.config is not None and not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")

    def _validate_campaign_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        unknown = set(payload) - EDITABLE_CAMPAIGN_FIELDS
        if unknown:
            raise ValueError(f"Unknown or non-editable campaign fields: {', '.join(sorted(unknown))}")
        data = dict(payload)
        cfg = data.get("configuration")
        if cfg is not None:
            if not isinstance(cfg, dict):
                raise ValueError("Campaign configuration must be a JSON object")
            if "qualification_weights" in cfg:
                QualificationWeights.model_validate(cfg["qualification_weights"])
            if "qualification_thresholds" in cfg:
                PriorityThresholds.model_validate(cfg["qualification_thresholds"])
        service_ids = data.get("service_ids")
        if service_ids is not None:
            if not isinstance(service_ids, list) or any(not isinstance(s, str) or not s.strip() for s in service_ids):
                raise ValueError("service_ids must be a list of service IDs")
            for sid in service_ids:
                if self.repository.get(Service, sid) is None:
                    raise ValueError(f"Service not found: {sid}")
        return data

    def record_event(
        self,
        campaign_id: str,
        event_type: str,
        payload: dict[str, Any],
        *,
        company_id: str | None = None,
    ) -> int:
        now_iso = utc_now().isoformat()
        with self.repository.db.transaction() as conn:
            cur = conn.execute(
                """INSERT INTO spector_opportunity_event
                   (campaign_id, company_id, event_type, payload_json, created_at)
                   VALUES (?,?,?,?,?)""",
                (campaign_id, company_id, event_type, json.dumps(payload, ensure_ascii=False, sort_keys=True), now_iso),
            )
            event_id = int(cur.lastrowid)
        if self.events is not None:
            self.events.publish(
                Event(
                    event_type=f"spector.{event_type}",
                    source="spector.campaigns",
                    payload={"event_id": event_id, "campaign_id": campaign_id, "company_id": company_id, **payload},
                )
            )
        return event_id

    def list_events(self, campaign_id: str, *, after_id: int = 0, limit: int = 100) -> list[dict[str, Any]]:
        self._require_enabled()
        if self.repository.get(Campaign, campaign_id) is None:
            raise CampaignNotFound("Campaign not found")
        if not 1 <= limit <= 500:
            raise ValueError("Invalid event limit")
        with self.repository.db.connect() as conn:
            rows = conn.execute(
                """SELECT id, campaign_id, company_id, event_type, payload_json, created_at
                   FROM spector_opportunity_event
                   WHERE campaign_id = ? AND id > ?
                   ORDER BY id ASC LIMIT ?""",
                (campaign_id, after_id, limit),
            ).fetchall()
        return [
            {
                "id": row["id"],
                "campaign_id": row["campaign_id"],
                "company_id": row["company_id"],
                "event_type": row["event_type"],
                "payload": json.loads(row["payload_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def create_campaign(self, payload: dict[str, Any]) -> Campaign:
        self._require_enabled()
        raw = dict(payload)
        initial_status = raw.pop("status", "draft")
        if initial_status not in ("draft", "active"):
            raise ValueError("New campaign status must be 'draft' or 'active'")
        validated = self._validate_campaign_payload(raw)
        campaign = Campaign.model_validate({**validated, "status": initial_status})
        saved = self.repository.save(campaign)
        assert isinstance(saved, Campaign)
        self.record_event(saved.id, "campaign_created", {"status": saved.status, "name": saved.name})
        return saved

    def update_campaign(self, campaign_id: str, payload: dict[str, Any]) -> Campaign:
        self._require_enabled()
        current = self.repository.get(Campaign, campaign_id)
        if not isinstance(current, Campaign):
            raise CampaignNotFound("Campaign not found")
        if current.status in ("completed", "cancelled"):
            raise ValueError(f"Cannot edit campaign in status '{current.status}'")
        validated = self._validate_campaign_payload(payload)
        merged = current.model_dump(mode="json")
        merged.update(validated)
        updated = Campaign.model_validate(merged)
        saved = self.repository.save(updated)
        assert isinstance(saved, Campaign)
        self.record_event(saved.id, "campaign_updated", {"fields": sorted(validated)})
        return saved

    def set_status(self, campaign_id: str, new_status: str) -> Campaign:
        self._require_enabled()
        current = self.repository.get(Campaign, campaign_id)
        if not isinstance(current, Campaign):
            raise CampaignNotFound("Campaign not found")
        if new_status not in CAMPAIGN_TRANSITIONS[current.status]:
            raise ValueError(f"Invalid campaign transition: {current.status} -> {new_status}")
        completed_at = utc_now() if new_status == "completed" else current.completed_at
        updated = current.model_copy(update={"status": new_status, "completed_at": completed_at})
        saved = self.repository.save(updated)
        assert isinstance(saved, Campaign)
        self.record_event(
            saved.id,
            "campaign_status_changed",
            {"from": current.status, "to": new_status},
        )
        return saved

    def activate(self, campaign_id: str) -> Campaign:
        return self.set_status(campaign_id, "active")

    def pause(self, campaign_id: str) -> Campaign:
        return self.set_status(campaign_id, "paused")

    def resume(self, campaign_id: str) -> Campaign:
        return self.set_status(campaign_id, "active")

    def cancel(self, campaign_id: str) -> Campaign:
        return self.set_status(campaign_id, "cancelled")

    @staticmethod
    def derive_opportunity_state(
        conn: sqlite3.Connection, campaign_id: str, company_id: str
    ) -> tuple[str, bool, str]:
        row = conn.execute(
            "SELECT state, paused, notes FROM spector_opportunity_state WHERE campaign_id = ? AND company_id = ?",
            (campaign_id, company_id),
        ).fetchone()
        if row is not None:
            return str(row["state"]), bool(row["paused"]), str(row["notes"])

        has_strategy_or_qual = conn.execute(
            """SELECT 1 FROM spector_qualification_assessment
               WHERE campaign_id = ? AND company_id = ? LIMIT 1""",
            (campaign_id, company_id),
        ).fetchone()
        if has_strategy_or_qual:
            return "awaiting_review", False, ""

        has_problem_or_research = conn.execute(
            """SELECT 1 FROM spector_problem_assessment
               WHERE campaign_id = ? AND company_id = ?
               UNION ALL
               SELECT 1 FROM spector_research_run
               WHERE campaign_id = ? AND company_id = ? AND status = 'completed'
               LIMIT 1""",
            (campaign_id, company_id, campaign_id, company_id),
        ).fetchone()
        if has_problem_or_research:
            return "research_completed", False, ""
        return "researching", False, ""

    @staticmethod
    def set_opportunity_state(
        conn: sqlite3.Connection,
        campaign_id: str,
        company_id: str,
        *,
        state: str | None = None,
        paused: bool | None = None,
        notes: str | None = None,
    ) -> tuple[str, bool, str]:
        cur_state, cur_paused, cur_notes = CampaignManager.derive_opportunity_state(
            conn, campaign_id, company_id
        )
        next_state = state if state is not None else cur_state
        if next_state not in OPPORTUNITY_STATES:
            raise ValueError(f"Invalid opportunity state: {next_state}")
        next_paused = paused if paused is not None else cur_paused
        next_notes = notes if notes is not None else cur_notes
        now_iso = utc_now().isoformat()
        conn.execute(
            """INSERT INTO spector_opportunity_state (campaign_id, company_id, state, paused, notes, updated_at)
               VALUES (?,?,?,?,?,?)
               ON CONFLICT(campaign_id, company_id) DO UPDATE SET
                 state=excluded.state, paused=excluded.paused, notes=excluded.notes, updated_at=excluded.updated_at""",
            (campaign_id, company_id, next_state, int(next_paused), next_notes, now_iso),
        )
        return next_state, next_paused, next_notes

    def _opportunities_in_conn(
        self, conn: sqlite3.Connection, campaign_id: str
    ) -> list[dict[str, Any]]:
        rows = conn.execute(
            """SELECT cc.company_id, cc.discovered_at,
                      c.legal_name, c.trade_name, c.industry, c.city, c.state AS state_region,
                      c.website, c.source_status
               FROM spector_campaign_company cc
               JOIN spector_company c ON c.id = cc.company_id
               WHERE cc.campaign_id = ?
               ORDER BY cc.discovered_at DESC, cc.company_id""",
            (campaign_id,),
        ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            cid = row["company_id"]
            opp_state, paused, notes = self.derive_opportunity_state(conn, campaign_id, cid)
            prob = conn.execute(
                """SELECT status FROM spector_problem_assessment
                   WHERE campaign_id = ? AND company_id = ?
                   ORDER BY created_at DESC, rowid DESC LIMIT 1""",
                (campaign_id, cid),
            ).fetchone()
            qual = conn.execute(
                """SELECT qa.matching_status, qa.priority, lq.overall_score, lq.qualification_status
                   FROM spector_qualification_assessment qa
                   JOIN spector_lead_qualification lq ON lq.id = qa.qualification_id
                   WHERE qa.campaign_id = ? AND qa.company_id = ?
                   ORDER BY qa.created_at DESC, qa.rowid DESC LIMIT 1""",
                (campaign_id, cid),
            ).fetchone()
            draft = conn.execute(
                """SELECT id, service_id, channel, approval_status
                   FROM spector_outreach_draft
                   WHERE campaign_id = ? AND company_id = ?
                   ORDER BY created_at DESC, rowid DESC LIMIT 1""",
                (campaign_id, cid),
            ).fetchone()
            items.append({
                "campaign_id": campaign_id,
                "company_id": cid,
                "legal_name": row["legal_name"],
                "trade_name": row["trade_name"],
                "industry": row["industry"],
                "city": row["city"],
                "state_region": row["state_region"],
                "website": row["website"],
                "source_status": row["source_status"],
                "discovered_at": row["discovered_at"],
                "state": opp_state,
                "paused": paused,
                "notes": notes,
                "problem_status": prob["status"] if prob else None,
                "matching_status": qual["matching_status"] if qual else None,
                "priority": qual["priority"] if qual else None,
                "overall_score": float(qual["overall_score"]) if qual else None,
                "qualification_status": qual["qualification_status"] if qual else None,
                "draft_id": draft["id"] if draft else None,
                "service_id": draft["service_id"] if draft else None,
                "channel": draft["channel"] if draft else None,
                "approval_status": draft["approval_status"] if draft else None,
            })
        items.sort(
            key=lambda item: (
                item["overall_score"] is None,
                -(item["overall_score"] or 0.0),
                item["company_id"],
            )
        )
        return items

    def list_opportunities(
        self,
        campaign_id: str,
        *,
        state: str | None = None,
        priority: str | None = None,
        min_score: float | None = None,
        query: str = "",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        self._require_enabled()
        if self.repository.get(Campaign, campaign_id) is None:
            raise CampaignNotFound("Campaign not found")
        if not 1 <= limit <= 1000:
            raise ValueError("Invalid opportunity limit")
        if state and state not in OPPORTUNITY_STATES:
            raise ValueError(f"Invalid opportunity state filter: {state}")

        with self.repository.db.connect() as conn:
            items = self._opportunities_in_conn(conn, campaign_id)

        needle = query.strip().casefold()
        filtered: list[dict[str, Any]] = []
        for item in items:
            if state and item["state"] != state:
                continue
            if priority and item["priority"] != priority:
                continue
            if min_score is not None and (item["overall_score"] is None or item["overall_score"] < min_score):
                continue
            if needle:
                haystack = " ".join(
                    str(item.get(k) or "")
                    for k in ("legal_name", "trade_name", "industry", "city", "website")
                ).casefold()
                if needle not in haystack:
                    continue
            filtered.append(item)
            if len(filtered) >= limit:
                break
        return filtered

    def _campaign_summary_in_conn(
        self, conn: sqlite3.Connection, campaign: Campaign
    ) -> dict[str, Any]:
        opps = self._opportunities_in_conn(conn, campaign.id)
        by_state: dict[str, int] = {}
        for item in opps:
            by_state[item["state"]] = by_state.get(item["state"], 0) + 1
        services = []
        for sid in campaign.service_ids:
            svc = self.repository._get_in_conn(conn, Service, sid)
            if svc is not None:
                services.append({"id": svc.id, "name": svc.name, "status": svc.status})
        return {
            **campaign.model_dump(mode="json"),
            "services": services,
            "progress": {
                "total_companies": len(opps),
                "by_state": by_state,
                "qualified_count": sum(1 for item in opps if item["qualification_status"] == "qualified"),
                "paused_count": sum(1 for item in opps if item["paused"]),
                "drafts_count": sum(1 for item in opps if item["draft_id"] is not None),
            },
        }

    def get_campaign(self, campaign_id: str) -> dict[str, Any]:
        self._require_enabled()
        with self.repository.db.connect() as conn:
            campaign = self.repository._get_in_conn(conn, Campaign, campaign_id)
            if campaign is None:
                raise CampaignNotFound("Campaign not found")
            return self._campaign_summary_in_conn(conn, campaign)

    def list_campaigns(
        self, *, status: str | None = None, query: str = "", limit: int = 100
    ) -> list[dict[str, Any]]:
        self._require_enabled()
        if not 1 <= limit <= 500:
            raise ValueError("Invalid campaign limit")
        campaigns = self.repository.list(Campaign, limit=limit)
        needle = query.strip().casefold()
        results: list[dict[str, Any]] = []
        with self.repository.db.connect() as conn:
            for camp in campaigns:
                assert isinstance(camp, Campaign)
                if status and camp.status != status:
                    continue
                if needle:
                    haystack = f"{camp.name} {camp.description} {camp.target_market} {camp.target_region}".casefold()
                    if needle not in haystack:
                        continue
                results.append(self._campaign_summary_in_conn(conn, camp))
        return results
