"""Read-only executive briefing for OROS Events Cinematic Phase G5.1 (spector_prospecting).

Reads exclusively from persisted Spector SQLite tables. Never triggers discovery,
Google Places, enrichment, LLM calls, draft generation, approval, or outreach sending.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

DEFAULT_HIGH_SCORE_THRESHOLD = 50.0
_COMPLETED_STATUSES = frozenset({"completed", "ok", "done", "partial"})
_CATEGORY_LABELS = {
    "web_development": "Desenvolvimento web",
    "website": "Desenvolvimento web",
    "seo_performance": "SEO e performance",
    "responsiveness": "Responsividade mobile",
    "lead_capture": "Captação de leads",
    "https": "Segurança HTTPS",
    "process_automation": "Automação de processos",
    "automation": "Automação de processos",
    "automated_support": "Atendimento automatizado",
    "system_integration": "Integração de sistemas",
    "integration": "Integração de sistemas",
    "whatsapp": "Automação WhatsApp",
    "crm": "CRM e pipeline",
    "analytics": "Analytics e dados",
}


def _safe_json(raw: Any, default: Any) -> Any:
    if isinstance(raw, (dict, list)):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        return default
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return default


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (name,),
    ).fetchone()
    return row is not None


def _format_local_datetime(raw_iso: str | None, tz_name: str) -> str:
    if not raw_iso:
        return "não informada"
    try:
        dt = datetime.fromisoformat(raw_iso.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        local_dt = dt.astimezone(ZoneInfo(tz_name))
        return local_dt.strftime("%d/%m/%Y às %Hh%M")
    except Exception:
        return str(raw_iso)[:16]


def _category_label(opp: dict[str, Any]) -> tuple[str, str]:
    raw_key = str(
        opp.get("service_id")
        or opp.get("domain")
        or opp.get("category")
        or opp.get("id")
        or ""
    ).strip().casefold()
    if raw_key in _CATEGORY_LABELS:
        return raw_key, _CATEGORY_LABELS[raw_key]
    for prefix, label in _CATEGORY_LABELS.items():
        if raw_key.startswith(prefix):
            return prefix, label
    title = str(opp.get("title") or opp.get("name") or raw_key.replace("_", " ")).strip()
    return (raw_key or title.casefold() or "other"), (title or "Outra oportunidade")


def build_spector_narration(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Deterministic 4-stage narration (zero LLM) synced with Radar Genesis stages."""
    name = str(payload.get("operator_name") or "").strip()
    prefix = f"{name}, " if name else ""
    region = payload.get("region")
    collected = payload.get("collected")
    last_search = payload.get("lastSearch")
    tz_name = str(payload.get("timezone") or "America/Sao_Paulo")
    attempt_failed = bool(payload.get("latest_attempt") and payload["latest_attempt"].get("status") in {"failed", "error", "interrupted"})
    cats = payload.get("categories") if isinstance(payload.get("categories"), list) else []
    pending = payload.get("pendingHighScore")

    # Stage 1: Geographic Scan
    if region:
        s1 = f"{prefix}o Spector abrangeu a região de {region} na última prospecção concluída."
    elif payload.get("availability") == "empty":
        s1 = f"{prefix}nenhuma prospecção foi concluída pelo Spector até o momento."
    else:
        s1 = f"{prefix}a região da última prospecção do Spector não está registrada."

    # Stage 2: Data Acquisition
    if last_search and isinstance(collected, int):
        when = _format_local_datetime(last_search, tz_name)
        unit = "empresa coletada" if collected == 1 else "empresas coletadas"
        s2 = f"Última busca concluída em {when}, com {collected} {unit}."
        if attempt_failed:
            s2 += " A tentativa mais recente falhou; os dados exibidos pertencem à última busca válida."
    elif attempt_failed:
        s2 = "A tentativa mais recente falhou e ainda não há uma busca concluída com resultados."
    else:
        s2 = "Não há registro de empresas coletadas para exibição."

    # Stage 3: Opportunity Classification
    if cats:
        top_count = cats[0].get("count")
        ties = [c for c in cats if c.get("count") == top_count]
        parts = [f"{c['name']} ({c['count']})" for c in cats[:3]]
        if len(ties) == 1 and isinstance(top_count, int) and top_count > 0:
            s3 = f"Entre as oportunidades identificadas, {cats[0]['name']} concentra {top_count} registro(s). Resumo: {', '.join(parts)}."
        else:
            s3 = f"Oportunidades comerciais identificadas (categorias podem se sobrepor): {', '.join(parts)}."
    else:
        s3 = "Classificação comercial indisponível para a última busca."

    # Stage 4: Decision Required
    if pending is None:
        s4 = "A fila de aprovação de abordagens está indisponível no momento."
    elif pending == 0:
        s4 = "Não há abordagens comerciais de alto score aguardando sua aprovação."
    elif pending == 1:
        s4 = "Atualmente, existe 1 abordagem comercial de alto score aguardando sua aprovação para o primeiro contato."
    else:
        s4 = f"Atualmente, existem {pending} abordagens comerciais de alto score aguardando sua aprovação para o primeiro contato."

    return [
        {"id": "spector_01", "stage": "geographic_scan", "text": s1},
        {"id": "spector_02", "stage": "data_acquisition", "text": s2},
        {"id": "spector_03", "stage": "opportunity_classification", "text": s3},
        {"id": "spector_04", "stage": "decision_required", "text": s4},
    ]


def build_spector_briefing(
    db: Any,
    *,
    operator_name: str = "",
    timezone_name: str = "America/Sao_Paulo",
    min_opportunity_score: float | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Build read-only Radar Genesis briefing payload from persisted Spector SQLite tables."""
    ref_now = now or datetime.now(timezone.utc)
    threshold = float(min_opportunity_score) if min_opportunity_score is not None else DEFAULT_HIGH_SCORE_THRESHOLD
    threshold_source = "module_config" if min_opportunity_score is not None else "spector_default"
    partial_failures: list[str] = []

    latest_attempt: dict[str, Any] | None = None
    latest_completed: dict[str, Any] | None = None
    categories: list[dict[str, Any]] = []
    collected: int | None = None
    evaluated_companies: int | None = None
    pending_high_score: int | None = None
    pending_total: int | None = None
    coordinates: dict[str, float] | None = None
    radius_km: float | None = None

    with db.connect() as conn:
        # 1. Investigation sessions (latest attempt vs latest completed)
        if _table_exists(conn, "spector_investigation_session"):
            try:
                rows = conn.execute(
                    """SELECT s.*,
                              (SELECT COUNT(DISTINCT d.company_id)
                                 FROM spector_opportunity_dossier d
                                WHERE d.session_id = s.session_id) AS unique_dossiers
                         FROM spector_investigation_session s
                        ORDER BY s.updated_at DESC
                        LIMIT 30"""
                ).fetchall()
                for row in rows:
                    metrics = _safe_json(row["metrics_json"], {})
                    entry = {
                        "session_id": row["session_id"],
                        "query": row["query"],
                        "city": row["city"],
                        "state": row["state"],
                        "status": str(row["status"] or "unknown").casefold(),
                        "metrics": metrics,
                        "unique_dossiers": int(row["unique_dossiers"] or 0),
                        "created_at": row["created_at"],
                        "updated_at": row["updated_at"],
                    }
                    if latest_attempt is None:
                        latest_attempt = entry
                    if latest_completed is None and entry["status"] in _COMPLETED_STATUSES:
                        latest_completed = entry
                    if latest_attempt is not None and latest_completed is not None:
                        break
            except Exception as exc:
                partial_failures.append(f"sessions:{type(exc).__name__}")
        else:
            partial_failures.append("sessions:table_missing")

        # 2. Collected companies & overlapping commercial categories for latest completed session
        if latest_completed is not None:
            metrics = latest_completed["metrics"] if isinstance(latest_completed.get("metrics"), dict) else {}
            if isinstance(metrics.get("discovered_count"), (int, float)):
                collected = int(metrics["discovered_count"])
            elif isinstance(metrics.get("candidates_count"), (int, float)):
                collected = int(metrics["candidates_count"])
            else:
                collected = latest_completed["unique_dossiers"]

            if isinstance(metrics.get("lat"), (int, float)) and isinstance(metrics.get("lng"), (int, float)):
                coordinates = {"lat": float(metrics["lat"]), "lng": float(metrics["lng"])}
            if isinstance(metrics.get("radius_km"), (int, float)):
                radius_km = float(metrics["radius_km"])

            if _table_exists(conn, "spector_opportunity_dossier"):
                try:
                    d_rows = conn.execute(
                        """SELECT company_id, commercial_strategy_json
                             FROM spector_opportunity_dossier
                            WHERE session_id = ?""",
                        (latest_completed["session_id"],),
                    ).fetchall()
                    company_ids = {r["company_id"] for r in d_rows if r["company_id"]}
                    evaluated_companies = len(company_ids)
                    # Deduplicate company_id per category; one company may appear in multiple categories.
                    by_cat: dict[str, tuple[str, set[str]]] = {}
                    for r in d_rows:
                        cid = str(r["company_id"] or "")
                        strategy = _safe_json(r["commercial_strategy_json"], {})
                        opps = strategy.get("qualified_opportunities")
                        if not isinstance(opps, list):
                            snap = strategy.get("dossier_snapshot")
                            if isinstance(snap, dict):
                                opps = snap.get("qualified_opportunities")
                        if not isinstance(opps, list):
                            continue
                        for opp in opps:
                            if not isinstance(opp, dict):
                                continue
                            ckey, clabel = _category_label(opp)
                            existing = by_cat.get(ckey)
                            if existing is None:
                                by_cat[ckey] = (clabel, {cid} if cid else set())
                            elif cid:
                                existing[1].add(cid)
                    categories = sorted(
                        (
                            {
                                "key": k,
                                "name": label,
                                "count": len(cids),
                                "unit": "unique_companies",
                            }
                            for k, (label, cids) in by_cat.items()
                            if cids
                        ),
                        key=lambda item: (-item["count"], item["name"].casefold()),
                    )
                except Exception as exc:
                    partial_failures.append(f"dossiers:{type(exc).__name__}")

        # 3. Accumulated high-score pending first-contact drafts awaiting human approval
        if _table_exists(conn, "spector_outreach_draft"):
            try:
                has_dossier = _table_exists(conn, "spector_opportunity_dossier")
                has_approval = _table_exists(conn, "spector_send_approval")
                draft_rows = conn.execute(
                    """SELECT id, company_id, approval_status, sent_at, personalization_context_json
                         FROM spector_outreach_draft
                        WHERE sent_at IS NULL
                          AND approval_status IN ('draft', 'pending')"""
                ).fetchall()
                blocked_draft_ids: set[str] = set()
                if has_approval and draft_rows:
                    app_rows = conn.execute(
                        """SELECT draft_id, status FROM spector_send_approval
                            WHERE status IN ('consumed', 'revoked')"""
                    ).fetchall()
                    blocked_draft_ids = {str(r["draft_id"]) for r in app_rows if r["draft_id"]}

                max_scores: dict[str, float] = {}
                if has_dossier and draft_rows:
                    s_rows = conn.execute(
                        """SELECT company_id, MAX(opportunity_score) AS best_score
                             FROM spector_opportunity_dossier
                            GROUP BY company_id"""
                    ).fetchall()
                    max_scores = {
                        str(r["company_id"]): float(r["best_score"])
                        for r in s_rows
                        if r["company_id"] and r["best_score"] is not None
                    }

                seen_draft_ids: set[str] = set()
                total_eligible = 0
                high_score_count = 0
                for d in draft_rows:
                    did = str(d["id"] or "")
                    if not did or did in seen_draft_ids or did in blocked_draft_ids:
                        continue
                    seen_draft_ids.add(did)
                    total_eligible += 1
                    ctx = _safe_json(d["personalization_context_json"], {})
                    score = max_scores.get(str(d["company_id"] or ""))
                    if score is None and isinstance(ctx.get("opportunity_score"), (int, float)):
                        score = float(ctx["opportunity_score"])
                    if score is not None and score >= threshold:
                        high_score_count += 1
                pending_total = total_eligible
                pending_high_score = high_score_count
            except Exception as exc:
                partial_failures.append(f"approvals:{type(exc).__name__}")
        else:
            partial_failures.append("approvals:table_missing")

    # Region & coverage
    source_session = latest_completed or latest_attempt
    city = str(source_session.get("city") or "").strip() if source_session else ""
    state = str(source_session.get("state") or "").strip() if source_session else ""
    region = f"{city} — {state}" if city and state else (city or state or None)
    coverage = (
        "Região informada na última busca válida"
        if latest_completed and region
        else ("Região da última tentativa (sem conclusão válida)" if latest_attempt and region else "Cobertura não informada")
    )

    if latest_completed is not None:
        availability = "partial" if partial_failures else "available"
    elif latest_attempt is not None:
        availability = "failed" if latest_attempt["status"] in {"failed", "error", "interrupted"} else "processing"
    elif pending_high_score is not None:
        availability = "empty"
    else:
        availability = "unavailable"

    payload: dict[str, Any] = {
        "demo": False,
        "read_only": True,
        "availability": availability,
        "completeness": "partial" if partial_failures else "complete",
        "partial_failures": partial_failures,
        "operator_name": operator_name,
        "timezone": timezone_name,
        "region": region,
        "coverage": coverage,
        "collected": collected,
        "evaluated_companies": evaluated_companies,
        "lastSearch": latest_completed["updated_at"] if latest_completed else None,
        "latest_attempt": (
            {
                "session_id": latest_attempt["session_id"],
                "status": latest_attempt["status"],
                "updated_at": latest_attempt["updated_at"],
                "city": latest_attempt["city"],
                "state": latest_attempt["state"],
            }
            if latest_attempt
            else None
        ),
        "latest_completed": (
            {
                "session_id": latest_completed["session_id"],
                "status": latest_completed["status"],
                "updated_at": latest_completed["updated_at"],
                "query": latest_completed["query"],
                "city": latest_completed["city"],
                "state": latest_completed["state"],
                "collected": collected,
            }
            if latest_completed
            else None
        ),
        "geography": {
            "city": city or None,
            "state": state or None,
            "region": region,
            "coordinates": coordinates,
            "radius_km": radius_km,
            "has_geometry": coordinates is not None,
            "map_note": "Coordenadas registradas" if coordinates is not None else "Mapa esquemático · sem coordenadas reais",
        },
        "categories": categories,
        "categories_meta": {
            "unit": "unique_companies_per_category",
            "overlapping": True,
            "evaluated_companies": evaluated_companies,
        },
        "pendingHighScore": pending_high_score,
        "pending_total": pending_total,
        "score_threshold": threshold,
        "score_threshold_source": threshold_source,
        "updated_at": ref_now.isoformat(),
    }
    payload["narration"] = build_spector_narration(payload)
    return payload
