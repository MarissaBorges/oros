"""Campaign analytics, provider token/cost rollups, and trace_id execution correlation."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Any

from backend.config.config_manager import ConfigManager
from backend.contracts.common import make_id, utc_now

from .campaigns import CampaignNotFound
from .models import Campaign
from .repository import SpectorRepository


class SpectorAnalytics:
    """Aggregates persisted commercial funnel metrics, token costs, and trace timelines."""

    def __init__(
        self,
        repository: SpectorRepository,
        *,
        config: ConfigManager | None = None,
    ) -> None:
        self.repository = repository
        self.config = config

    def _require_enabled(self) -> None:
        if self.config is not None and not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")

    def record_span(
        self,
        *,
        trace_id: str,
        stage: str,
        status: str,
        campaign_id: str | None = None,
        task_id: str | None = None,
        company_id: str | None = None,
        agent_role: str | None = None,
        provider: str | None = None,
        model_name: str | None = None,
        tool_name: str | None = None,
        source_ref: str | None = None,
        duration_ms: float = 0.0,
        metadata: dict[str, Any] | None = None,
        as_of: datetime | None = None,
    ) -> str:
        """Persist an immutable execution span tying Campaign -> Task -> Agent -> Model -> Tool -> Source."""
        self._require_enabled()
        if not trace_id.strip():
            raise ValueError("trace_id is required")
        span_id = make_id("sts")
        at = as_of or utc_now()
        with self.repository.db.transaction() as conn:
            conn.execute(
                """INSERT INTO spector_trace_span (
                    id, trace_id, campaign_id, task_id, company_id, stage, agent_role,
                    provider, model_name, tool_name, source_ref, status, duration_ms,
                    metadata_json, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    span_id,
                    trace_id.strip(),
                    campaign_id,
                    task_id,
                    company_id,
                    stage,
                    agent_role,
                    provider,
                    model_name,
                    tool_name,
                    source_ref,
                    status,
                    duration_ms,
                    json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True),
                    at.isoformat(),
                ),
            )
        return span_id

    def trace_timeline(self, trace_id: str) -> list[dict[str, Any]]:
        self._require_enabled()
        with self.repository.db.connect() as conn:
            rows = conn.execute(
                """SELECT id, trace_id, campaign_id, task_id, company_id, stage, agent_role,
                          provider, model_name, tool_name, source_ref, status, duration_ms,
                          metadata_json, created_at
                   FROM spector_trace_span
                   WHERE trace_id = ?
                   ORDER BY created_at ASC, rowid ASC""",
                (trace_id.strip(),),
            ).fetchall()
        return [
            {**{k: row[k] for k in row.keys() if k != "metadata_json"}, "metadata": json.loads(row["metadata_json"])}
            for row in rows
        ]

    @staticmethod
    def _usage_by_provider(
        conn: sqlite3.Connection, *, campaign_id: str | None = None
    ) -> dict[str, Any]:
        where = "WHERE campaign_id = ?" if campaign_id else "WHERE module = 'spector'"
        params = (campaign_id,) if campaign_id else ()
        rows = conn.execute(
            f"""SELECT provider,
                       COUNT(*) AS requests,
                       COALESCE(SUM(input_tokens), 0) AS input_tokens,
                       COALESCE(SUM(output_tokens), 0) AS output_tokens,
                       COALESCE(SUM(cached_input_tokens), 0) AS cached_input_tokens,
                       COALESCE(SUM(COALESCE(calculated_usd, reserved_usd, 0)), 0) AS cost_usd
                FROM model_usage
                {where}
                GROUP BY provider
                ORDER BY provider""",
            params,
        ).fetchall()
        by_provider = []
        total_input = 0
        total_output = 0
        total_cost = 0.0
        for r in rows:
            inp = int(r["input_tokens"])
            out = int(r["output_tokens"])
            cost = round(float(r["cost_usd"]), 6)
            total_input += inp
            total_output += out
            total_cost += cost
            by_provider.append(
                {
                    "provider": r["provider"],
                    "requests": int(r["requests"]),
                    "input_tokens": inp,
                    "output_tokens": out,
                    "cached_input_tokens": int(r["cached_input_tokens"]),
                    "total_tokens": inp + out,
                    "cost_usd": cost,
                }
            )
        return {
            "total_input_tokens": total_input,
            "total_output_tokens": total_output,
            "total_tokens": total_input + total_output,
            "total_cost_usd": round(total_cost, 6),
            "by_provider": by_provider,
        }

    def campaign_metrics(self, campaign_id: str) -> dict[str, Any]:
        """Compute exact campaign funnel, messaging, handoff, token, and timing metrics from SQLite."""
        self._require_enabled()
        with self.repository.db.connect() as conn:
            campaign = self.repository._get_in_conn(conn, Campaign, campaign_id)
            if campaign is None:
                raise CampaignNotFound("Campaign not found")

            companies_discovered = int(
                conn.execute(
                    "SELECT COUNT(*) FROM spector_campaign_company WHERE campaign_id = ?",
                    (campaign_id,),
                ).fetchone()[0]
            )
            companies_qualified = int(
                conn.execute(
                    """SELECT COUNT(DISTINCT lq.company_id)
                       FROM spector_qualification_assessment qa
                       JOIN spector_lead_qualification lq ON lq.id = qa.qualification_id
                       WHERE qa.campaign_id = ? AND lq.qualification_status = 'qualified'
                         AND qa.id IN (
                           SELECT id FROM spector_qualification_assessment qa2
                           WHERE qa2.campaign_id = qa.campaign_id AND qa2.company_id = qa.company_id
                           ORDER BY qa2.created_at DESC, qa2.rowid DESC LIMIT 1
                         )""",
                    (campaign_id,),
                ).fetchone()[0]
            )
            opportunities_discarded = int(
                conn.execute(
                    "SELECT COUNT(*) FROM spector_opportunity_state WHERE campaign_id = ? AND state = 'discarded'",
                    (campaign_id,),
                ).fetchone()[0]
            )
            opportunities_converted = int(
                conn.execute(
                    "SELECT COUNT(*) FROM spector_opportunity_state WHERE campaign_id = ? AND state = 'converted'",
                    (campaign_id,),
                ).fetchone()[0]
            )

            outbox_counts = {
                r["status"]: int(r["cnt"])
                for r in conn.execute(
                    """SELECT status, COUNT(*) AS cnt FROM spector_outbox_message
                       WHERE campaign_id = ? GROUP BY status""",
                    (campaign_id,),
                ).fetchall()
            }
            messages_sent = outbox_counts.get("sent", 0) + outbox_counts.get("delivered", 0)
            messages_failed = outbox_counts.get("failed", 0)

            replies_received = int(
                conn.execute(
                    """SELECT COUNT(*)
                       FROM spector_conversation_message m
                       JOIN spector_conversation c ON c.id = m.conversation_id
                       WHERE c.campaign_id = ? AND m.direction = 'inbound'""",
                    (campaign_id,),
                ).fetchone()[0]
            )
            interests_identified = int(
                conn.execute(
                    """SELECT COUNT(DISTINCT h.id)
                       FROM spector_handoff h
                       JOIN spector_conversation c ON c.id = h.conversation_id
                       WHERE c.campaign_id = ? AND h.reason = 'commercial_interest'""",
                    (campaign_id,),
                ).fetchone()[0]
            )
            human_handoffs = int(
                conn.execute(
                    """SELECT COUNT(*)
                       FROM spector_handoff h
                       JOIN spector_conversation c ON c.id = h.conversation_id
                       WHERE c.campaign_id = ?""",
                    (campaign_id,),
                ).fetchone()[0]
            )
            opt_outs_suppressed = int(
                conn.execute(
                    """SELECT COUNT(*) FROM spector_delivery_telemetry
                       WHERE campaign_id = ? AND event_type = 'refusal'""",
                    (campaign_id,),
                ).fetchone()[0]
            )
            span_row = conn.execute(
                """SELECT COUNT(*) AS cnt,
                          COALESCE(SUM(duration_ms), 0) AS total_ms,
                          COALESCE(AVG(duration_ms), 0) AS avg_ms,
                          COALESCE(SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END), 0) AS failed_cnt
                   FROM spector_trace_span WHERE campaign_id = ?""",
                (campaign_id,),
            ).fetchone()
            usage = self._usage_by_provider(conn, campaign_id=campaign_id)

        return {
            "campaign_id": campaign.id,
            "campaign_name": campaign.name,
            "campaign_status": campaign.status,
            "companies_discovered": companies_discovered,
            "companies_qualified": companies_qualified,
            "opportunities_discarded": opportunities_discarded,
            "opportunities_converted": opportunities_converted,
            "messages_sent": messages_sent,
            "messages_failed": messages_failed,
            "replies_received": replies_received,
            "interests_identified": interests_identified,
            "human_handoffs": human_handoffs,
            "opt_outs_suppressed": opt_outs_suppressed,
            "tokens_and_costs": usage,
            "execution": {
                "span_count": int(span_row["cnt"]),
                "failed_spans": int(span_row["failed_cnt"]),
                "total_duration_ms": round(float(span_row["total_ms"]), 2),
                "avg_duration_ms": round(float(span_row["avg_ms"]), 2),
            },
        }

    def global_summary(self) -> dict[str, Any]:
        self._require_enabled()
        with self.repository.db.connect() as conn:
            campaigns = [
                self.campaign_metrics(row["id"])
                for row in conn.execute("SELECT id FROM spector_campaign ORDER BY created_at DESC").fetchall()
            ]
            usage = self._usage_by_provider(conn, campaign_id=None)
            prot = conn.execute("SELECT state, reason, paused_until FROM spector_protection_state WHERE id = 1").fetchone()
        return {
            "campaigns_count": len(campaigns),
            "campaigns": campaigns,
            "tokens_and_costs": usage,
            "protection_state": dict(prot) if prot else {"state": "NORMAL", "reason": "initial_state", "paused_until": None},
        }
