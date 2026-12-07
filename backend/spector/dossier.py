"""Interactive 6-section opportunity dossier and human review workflow actions."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from backend.config.config_manager import ConfigManager
from backend.contracts.common import utc_now

from .campaigns import CampaignManager
from .models import Campaign, Company, Contact, Evidence, OutreachDraft
from .problem_detection import ProblemDetectionEngine
from .qualification import QualificationEngine
from .repository import SpectorRepository
from .strategy import SalesStrategyEngine


class OpportunityNotFound(ValueError):
    pass


EDITABLE_COMPANY_FIELDS = frozenset({
    "trade_name",
    "industry",
    "description",
    "address",
    "city",
    "state",
    "country",
    "phone",
    "email",
    "website",
    "social_profiles",
})


class OpportunityDossierService:
    """Assembles read-only 6-section dossiers and executes non-sending review actions."""

    def __init__(
        self,
        repository: SpectorRepository,
        campaigns: CampaignManager,
        problem_detection: ProblemDetectionEngine,
        qualification: QualificationEngine,
        strategy: SalesStrategyEngine,
        *,
        config: ConfigManager | None = None,
        approvals: Any | None = None,
    ) -> None:
        self.repository = repository
        self.campaigns = campaigns
        self.problem_detection = problem_detection
        self.qualification = qualification
        self.strategy = strategy
        self.config = config
        self.approvals = approvals

    def _require_enabled(self) -> None:
        if self.config is not None and not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")

    def _verify_link(self, campaign_id: str, company_id: str) -> tuple[Campaign, Company]:
        with self.repository.db.connect() as conn:
            linked = conn.execute(
                "SELECT 1 FROM spector_campaign_company WHERE campaign_id = ? AND company_id = ?",
                (campaign_id, company_id),
            ).fetchone()
            if not linked:
                raise OpportunityNotFound("Opportunity not found in this campaign")
            campaign = self.repository._get_in_conn(conn, Campaign, campaign_id)
            company = self.repository._get_in_conn(conn, Company, company_id)
        if campaign is None or company is None:
            raise OpportunityNotFound("Campaign or company not found")
        return campaign, company

    def get_dossier(
        self,
        campaign_id: str,
        company_id: str,
        *,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        """Return complete 6-section dossier without mutating state or sending anything."""
        self._require_enabled()
        at = as_of or utc_now()
        if at.tzinfo is None:
            raise ValueError("Timezone-aware dossier time required")
        campaign, company = self._verify_link(campaign_id, company_id)

        with self.repository.db.connect() as conn:
            contacts = [
                c.model_dump(mode="json")
                for c in self.repository.list(
                    Contact, parent_field="company_id", parent_id=company_id, limit=100
                )
            ]
            hit_rows = conn.execute(
                """SELECT h.source_name, h.source_url, h.company_name, h.quality, h.decision, h.discovered_at
                   FROM spector_discovery_hit h
                   JOIN spector_discovery_run r ON r.id = h.run_id
                   WHERE r.campaign_id = ? AND h.company_id = ?
                   ORDER BY h.discovered_at DESC LIMIT 50""",
                (campaign_id, company_id),
            ).fetchall()
            sources = [dict(row) for row in hit_rows]

            ev_rows = conn.execute(
                """SELECT id, source_url, source_type, title, relevant_excerpt,
                          confidence, observed_at, expires_at, verification_status
                   FROM spector_evidence
                   WHERE campaign_id = ? AND company_id = ?
                   ORDER BY observed_at DESC, id""",
                (campaign_id, company_id),
            ).fetchall()
            evidence_items = []
            conflicting_items = []
            for row in ev_rows:
                item = dict(row)
                item["trust"] = "untrusted"
                if item["expires_at"]:
                    expiry = datetime.fromisoformat(item["expires_at"].replace("Z", "+00:00"))
                    item["effective_status"] = "outdated" if expiry <= at else item["verification_status"]
                else:
                    item["effective_status"] = item["verification_status"]
                evidence_items.append(item)
                if item["effective_status"] == "conflicting":
                    conflicting_items.append(item)

            claim_rows = conn.execute(
                """SELECT claim_type, claim_value, kind, source_url
                   FROM spector_research_claim
                   WHERE campaign_id = ? AND company_id = ?
                   ORDER BY id""",
                (campaign_id, company_id),
            ).fetchall()
            claims = [dict(row) for row in claim_rows]

            prob_row = conn.execute(
                """SELECT id FROM spector_problem_assessment
                   WHERE campaign_id = ? AND company_id = ?
                   ORDER BY created_at DESC, rowid DESC LIMIT 1""",
                (campaign_id, company_id),
            ).fetchone()
            qual_row = conn.execute(
                """SELECT id FROM spector_qualification_assessment
                   WHERE campaign_id = ? AND company_id = ?
                   ORDER BY created_at DESC, rowid DESC LIMIT 1""",
                (campaign_id, company_id),
            ).fetchone()
            strat_row = conn.execute(
                """SELECT id FROM spector_sales_strategy
                   WHERE campaign_id = ? AND company_id = ?
                   ORDER BY created_at DESC, rowid DESC LIMIT 1""",
                (campaign_id, company_id),
            ).fetchone()
            draft_row = conn.execute(
                """SELECT id FROM spector_outreach_draft
                   WHERE campaign_id = ? AND company_id = ?
                   ORDER BY created_at DESC, rowid DESC LIMIT 1""",
                (campaign_id, company_id),
            ).fetchone()
            opp_state, paused, notes = CampaignManager.derive_opportunity_state(
                conn, campaign_id, company_id
            )
            recent_events = [
                {
                    "id": row["id"],
                    "event_type": row["event_type"],
                    "payload": json.loads(row["payload_json"]),
                    "created_at": row["created_at"],
                }
                for row in conn.execute(
                    """SELECT id, event_type, payload_json, created_at
                       FROM spector_opportunity_event
                       WHERE campaign_id = ? AND (company_id = ? OR company_id IS NULL)
                       ORDER BY id DESC LIMIT 20""",
                    (campaign_id, company_id),
                ).fetchall()
            ]
            latest_draft = (
                self.repository._get_in_conn(conn, OutreachDraft, draft_row["id"])
                if draft_row
                else None
            )

        prob_exp = (
            self.problem_detection.explain(prob_row["id"], as_of=at) if prob_row else None
        )
        qual_exp = (
            self.qualification.explain(qual_row["id"], as_of=at) if qual_row else None
        )
        strat_exp = (
            self.strategy.explain(strat_row["id"], as_of=at) if strat_row else None
        )

        # Optional F13 metadata hook when approval service is attached
        approval_meta: dict[str, Any] | None = None
        if latest_draft is not None and self.approvals is not None and hasattr(self.approvals, "describe_draft"):
            default_recipient = (
                (company.phone or "") if latest_draft.channel == "whatsapp" else (company.email or company.phone or "")
            )
            approval_meta = self.approvals.describe_draft(
                latest_draft.id, recipient=default_recipient, as_of=at
            )

        activity_facts = [
            c["claim_value"] for c in claims if c["claim_type"] in ("company_activity", "segment") and c["kind"] != "source_observation"
        ]
        summary_parts = [
            company.description or "",
            company.industry or "",
            *activity_facts[:3],
        ]
        company_summary = " — ".join(part.strip() for part in summary_parts if part and part.strip()) or "Resumo ainda não consolidado."

        gaps = list(
            dict.fromkeys(
                [
                    *(prob_exp["missing_information"] if prob_exp else ["Diagnóstico F08 pendente"]),
                    *(qual_exp["missing_information"] if qual_exp else ["Qualificação F09 pendente"]),
                ]
            )
        )

        return {
            "campaign_id": campaign_id,
            "campaign_name": campaign.name,
            "company_id": company_id,
            "identification": {
                "company": company.model_dump(mode="json"),
                "contacts": contacts,
                "sources": sources,
            },
            "research": {
                "summary": company_summary,
                "claims": claims,
                "evidence": evidence_items,
                "conflicting_evidence": conflicting_items,
                "gaps": gaps,
            },
            "diagnosis": {
                "assessment_id": prob_exp["id"] if prob_exp else None,
                "status": prob_exp["status"] if prob_exp else "pending",
                "reason": prob_exp["reason"] if prob_exp else "Pesquisa diagnóstica ainda não executada.",
                "hypotheses": prob_exp["hypotheses"] if prob_exp else [],
                "missing_information": prob_exp["missing_information"] if prob_exp else [],
            },
            "solutions": {
                "matching_status": qual_exp["matching_status"] if qual_exp else "pending",
                "compatible_services": qual_exp["compatible_services"] if qual_exp else [],
                "service_matches": qual_exp["service_matches"] if qual_exp else [],
            },
            "qualification": {
                "assessment_id": qual_exp["id"] if qual_exp else None,
                "current_validity": qual_exp["current_validity"] if qual_exp else None,
                "priority": qual_exp["priority"] if qual_exp else None,
                "scores": qual_exp["qualification"] if qual_exp else None,
                "weights": qual_exp["weights"] if qual_exp else None,
                "explanation": qual_exp["explanation"] if qual_exp else None,
                "missing_information": qual_exp["missing_information"] if qual_exp else [],
            },
            "approach": {
                "strategy_id": strat_exp["id"] if strat_exp else None,
                "suggested_channel": strat_exp["suggested_channel"] if strat_exp else None,
                "approach_objective": strat_exp["approach_objective"] if strat_exp else None,
                "sales_argument": strat_exp["sales_argument"] if strat_exp else None,
                "discovery_questions": strat_exp["discovery_questions"] if strat_exp else [],
                "commercial_restrictions": strat_exp["commercial_restrictions"] if strat_exp else [],
                "service_id": strat_exp["service_id"] if strat_exp else None,
                "service_name": strat_exp["service_name"] if strat_exp else None,
                "draft": latest_draft.model_dump(mode="json") if latest_draft else None,
                "approval": approval_meta,
            },
            "workflow": {
                "state": opp_state,
                "paused": paused,
                "notes": notes,
                "recent_events": recent_events,
                "available_actions": [
                    "approve_opportunity",
                    "discard_opportunity",
                    "request_more_research",
                    "update_company_info",
                    "edit_draft_message",
                    "regenerate_approach",
                    "resume_opportunity" if paused else "pause_opportunity",
                ],
            },
        }

    def _transition_state(
        self,
        campaign_id: str,
        company_id: str,
        *,
        event_type: str,
        state: str | None = None,
        paused: bool | None = None,
        notes: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._require_enabled()
        self._verify_link(campaign_id, company_id)
        with self.repository.db.transaction() as conn:
            next_state, next_paused, next_notes = CampaignManager.set_opportunity_state(
                conn, campaign_id, company_id, state=state, paused=paused, notes=notes
            )
        self.campaigns.record_event(
            campaign_id,
            event_type,
            {"state": next_state, "paused": next_paused, **(payload or {})},
            company_id=company_id,
        )
        return self.get_dossier(campaign_id, company_id)

    def approve_opportunity(self, campaign_id: str, company_id: str, *, notes: str = "") -> dict[str, Any]:
        """Mark opportunity reviewed and ready for send approval (does NOT authorize sending)."""
        return self._transition_state(
            campaign_id,
            company_id,
            event_type="opportunity_approved_for_review",
            state="awaiting_approval",
            notes=notes or None,
        )

    def discard_opportunity(self, campaign_id: str, company_id: str, *, reason: str = "") -> dict[str, Any]:
        return self._transition_state(
            campaign_id,
            company_id,
            event_type="opportunity_discarded",
            state="discarded",
            notes=reason or None,
            payload={"reason": reason},
        )

    def pause_opportunity(self, campaign_id: str, company_id: str, *, reason: str = "") -> dict[str, Any]:
        return self._transition_state(
            campaign_id,
            company_id,
            event_type="opportunity_paused",
            paused=True,
            notes=reason or None,
            payload={"reason": reason},
        )

    def resume_opportunity(self, campaign_id: str, company_id: str) -> dict[str, Any]:
        return self._transition_state(
            campaign_id,
            company_id,
            event_type="opportunity_resumed",
            paused=False,
        )

    def request_more_research(self, campaign_id: str, company_id: str, *, notes: str = "") -> dict[str, Any]:
        return self._transition_state(
            campaign_id,
            company_id,
            event_type="research_requested",
            state="researching",
            notes=notes or None,
            payload={"notes": notes},
        )

    def update_company_info(
        self, campaign_id: str, company_id: str, patch: dict[str, Any]
    ) -> dict[str, Any]:
        self._require_enabled()
        _, company = self._verify_link(campaign_id, company_id)
        unknown = set(patch) - EDITABLE_COMPANY_FIELDS
        if unknown:
            raise ValueError(f"Non-editable company fields: {', '.join(sorted(unknown))}")
        if not patch:
            raise ValueError("Empty company update")
        merged = company.model_dump(mode="json")
        merged.update(patch)
        updated = Company.model_validate(merged)
        self.repository.save(updated)
        self.campaigns.record_event(
            campaign_id,
            "company_corrected",
            {"fields": sorted(patch)},
            company_id=company_id,
        )
        return self.get_dossier(campaign_id, company_id)

    def edit_draft_message(
        self,
        campaign_id: str,
        company_id: str,
        *,
        draft_id: str,
        message: str,
        channel: str | None = None,
    ) -> dict[str, Any]:
        self._require_enabled()
        self._verify_link(campaign_id, company_id)
        draft = self.repository.get(OutreachDraft, draft_id)
        if not isinstance(draft, OutreachDraft) or draft.campaign_id != campaign_id or draft.company_id != company_id:
            raise OpportunityNotFound("Outreach draft not found for this opportunity")
        if self.approvals is not None and hasattr(self.approvals, "revoke_for_draft"):
            self.approvals.revoke_for_draft(draft.id, actor="operator", reason="draft_modified")
        saved = self.strategy.edit_draft(draft.id, message=message, channel=channel)
        with self.repository.db.transaction() as conn:
            CampaignManager.set_opportunity_state(conn, campaign_id, company_id, state="awaiting_review")
        self.campaigns.record_event(
            campaign_id,
            "draft_edited",
            {"draft_id": saved.id, "channel": saved.channel},
            company_id=company_id,
        )
        return self.get_dossier(campaign_id, company_id)

    def regenerate_approach(
        self,
        campaign_id: str,
        company_id: str,
        *,
        service_id: str | None = None,
        channel: str | None = None,
    ) -> dict[str, Any]:
        self._require_enabled()
        self._verify_link(campaign_id, company_id)
        if self.approvals is not None and hasattr(self.approvals, "revoke_for_campaign_company"):
            self.approvals.revoke_for_campaign_company(
                campaign_id, company_id, actor="operator", reason="approach_regenerated"
            )
        strat = self.strategy.generate(
            campaign_id, company_id, service_id=service_id, channel=channel
        )
        with self.repository.db.transaction() as conn:
            CampaignManager.set_opportunity_state(conn, campaign_id, company_id, state="awaiting_review")
        self.campaigns.record_event(
            campaign_id,
            "approach_regenerated",
            {"strategy_id": strat["id"], "service_id": strat["service_id"], "draft_id": strat["draft_id"]},
            company_id=company_id,
        )
        return self.get_dossier(campaign_id, company_id)
