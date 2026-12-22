"""Autonomous SPECTOR prospecting, human-approved WhatsApp draft queue, and deterministic delegation.

Safety invariant:
- Autonomous runs NEVER issue SendApproval tokens or send WhatsApp messages.
- They ONLY create OutreachDraft rows with approval_status="pending_approval".
- 100% deterministic (0 LLM tokens).
"""

from __future__ import annotations

import json
import re
from typing import Any

from backend.contracts.common import make_id, utc_now
from backend.runtime.conversation.notification_manager import RuntimeNotification

from .business.discovery import parse_search_intent
from .business.normalization import normalize_text
from .models import Campaign, Company, Contact, OutreachDraft
from .repository import SpectorRepository
from .runtime import sanitize_dossier_for_client

_AUTONOMOUS_CAMPAIGN_NAME = "Prospecção Autônoma (Eventos Spector)"


def _ensure_autonomous_campaign(repo: SpectorRepository, *, campaign_id: str | None = None) -> str:
    if campaign_id:
        return campaign_id
    with repo.db.connect() as conn:
        row = conn.execute(
            "SELECT id, status FROM spector_campaign WHERE name = ? ORDER BY created_at DESC LIMIT 1",
            (_AUTONOMOUS_CAMPAIGN_NAME,),
        ).fetchone()
    if row is not None:
        cid = str(row["id"])
        if row["status"] in ("draft", "paused"):
            now_iso = utc_now().isoformat()
            with repo.db.transaction() as conn:
                conn.execute(
                    "UPDATE spector_campaign SET status='active', updated_at=? WHERE id=?",
                    (now_iso, cid),
                )
        return cid
    created = Campaign(
        name=_AUTONOMOUS_CAMPAIGN_NAME,
        description="Campanha alimentada por eventos autônomos do Spector. Envio somente após aprovação humana.",
        objective="Preparar rascunhos de 1ª abordagem no WhatsApp com base em evidências verificadas.",
        target_market="Empresas qualificadas via eventos",
        status="active",
    )
    repo.save(created)
    return created.id


def ensure_company_and_contact(
    repo: SpectorRepository,
    *,
    campaign_id: str,
    company_id: str | None,
    company_name: str,
    recipient: str | None,
    channel: str = "whatsapp",
    document_number: str | None = None,
    city: str | None = None,
    state: str | None = None,
    website: str | None = None,
) -> tuple[str, str | None]:
    """Ensure Company + campaign link + optional Contact exist (supports BI ent_* IDs)."""
    clean_cid = (company_id or "").strip() or None
    clean_doc = (document_number or "").strip() or None
    clean_name = (company_name or "").strip() or "Empresa"
    clean_recipient = (recipient or "").strip() or None
    clean_channel = (channel or "whatsapp").strip().lower()

    existing_company: Company | None = None
    if clean_cid is not None:
        existing_company = repo.get(Company, clean_cid)
    if existing_company is None and clean_doc is not None:
        with repo.db.connect() as conn:
            row = conn.execute(
                "SELECT id FROM spector_company WHERE document_number = ? ORDER BY updated_at DESC LIMIT 1",
                (clean_doc,),
            ).fetchone()
        if row is not None:
            existing_company = repo.get(Company, str(row["id"]))

    if existing_company is None:
        new_company = Company(
            id=clean_cid or make_id("spc"),
            legal_name=clean_name,
            document_number=clean_doc,
            phone=clean_recipient if (clean_recipient and "@" not in clean_recipient) else None,
            email=clean_recipient if (clean_recipient and "@" in clean_recipient) else None,
            website=website or None,
            city=city or None,
            state=state or None,
            source_status="observed",
        )
        repo.save(new_company)
        resolved_company_id = new_company.id
    else:
        resolved_company_id = existing_company.id

    now_iso = utc_now().isoformat()
    with repo.db.transaction() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO spector_campaign_company (campaign_id, company_id, discovered_at) VALUES (?,?,?)",
            (campaign_id, resolved_company_id, now_iso),
        )

    contact_id: str | None = None
    if clean_recipient:
        with repo.db.connect() as conn:
            contact_row = conn.execute(
                "SELECT id FROM spector_contact WHERE company_id = ? AND (phone = ? OR email = ?) LIMIT 1",
                (resolved_company_id, clean_recipient, clean_recipient),
            ).fetchone()
        if contact_row is not None:
            contact_id = str(contact_row["id"])
        else:
            contact = Contact(
                company_id=resolved_company_id,
                name=clean_name,
                phone=clean_recipient if "@" not in clean_recipient else None,
                email=clean_recipient if "@" in clean_recipient else None,
                channel=clean_channel,
                verification_status="observed",
            )
            repo.save(contact)
            contact_id = contact.id
    return resolved_company_id, contact_id


def _primary_qualified_opp(dossier: dict[str, Any]) -> dict[str, Any] | None:
    opps = dossier.get("qualified_opportunities")
    if not isinstance(opps, list) or not opps:
        opp_intel = dossier.get("opportunity_intelligence")
        if isinstance(opp_intel, dict):
            opps = opp_intel.get("opportunities")
    if isinstance(opps, list) and opps and isinstance(opps[0], dict):
        return opps[0]
    return None


def _primary_pain_title(dossier: dict[str, Any]) -> str:
    pain_intel = dossier.get("pain_intelligence")
    if isinstance(pain_intel, dict):
        clusters = pain_intel.get("clusters")
        if isinstance(clusters, list):
            for cluster in clusters:
                if isinstance(cluster, dict) and cluster.get("solvable_by_portfolio") is not False:
                    title = str(cluster.get("title") or "").strip()
                    if title:
                        return title
            for cluster in clusters:
                if isinstance(cluster, dict):
                    title = str(cluster.get("title") or "").strip()
                    if title:
                        return title
    return ""


_NATURAL_SERVICE_TOPIC: dict[str, str] = {
    "web_development": "estruturar o site e a captação de clientes online",
    "ux_ui_design": "melhorar a experiência e conversão no site",
    "ai_agents": "automatizar a triagem e o atendimento no WhatsApp",
    "process_automation": "automatizar confirmações, lembretes e fluxos internos",
    "crm_implementation": "organizar o funil comercial e o acompanhamento de leads",
    "custom_systems": "criar um sistema ou portal sob medida para a operação",
    "api_integrations": "integrar sistemas, pagamentos e rotinas sem retrabalho manual",
    "online_scheduling": "facilitar o agendamento e a remarcação online",
    "ecommerce_platform": "estruturar ou evoluir as vendas online",
    "seo_performance": "melhorar o posicionamento no Google e a velocidade do site",
    "mobile_apps": "avaliar a necessidade de aplicativo próprio",
    "business_intelligence": "consolidar indicadores e painéis gerenciais",
}


def _primary_managing_partner(dossier: dict[str, Any]) -> str:
    econ = dossier.get("economic_profile") or (dossier.get("intelligence") or {}).get("economic") or {}
    partners = econ.get("partners") if isinstance(econ, dict) else None
    if not isinstance(partners, list) or not partners:
        return ""
    priority_roles = ("administrador", "diretor", "presidente", "ceo", "titular")
    chosen = ""
    for p in partners:
        if not isinstance(p, dict):
            continue
        name = str(p.get("name") or "").strip()
        role = str(p.get("role") or "").strip().lower()
        if name and any(k in role for k in priority_roles):
            chosen = name
            break
    if not chosen:
        for p in partners:
            if isinstance(p, dict) and str(p.get("name") or "").strip():
                chosen = str(p["name"]).strip()
                break
    return chosen.title() if chosen else ""


def build_first_outreach_message(dossier: dict[str, Any]) -> str:
    """Deterministic Portuguese first-approach message using observed facts only (0 LLM tokens)."""
    display_name = str(
        dossier.get("trade_name")
        or dossier.get("company_name")
        or dossier.get("legal_name")
        or "sua empresa"
    ).strip()
    city = str(dossier.get("city") or "").strip()
    city_part = f" em {city}" if city else ""
    partner_name = _primary_managing_partner(dossier)
    partner_cta = (
        f"Você consegue direcionar para {partner_name} ou para o responsável?"
        if partner_name
        else "Vocês já estão cuidando disso internamente ou posso te enviar uma ideia rápida?"
    )
    opp = _primary_qualified_opp(dossier) or {}
    service_id = str(opp.get("service_id") or "").strip()
    service_name = str(opp.get("service_name") or "").strip()
    topic = _NATURAL_SERVICE_TOPIC.get(service_id) or (service_name.lower() if service_name else "")
    pain_title = _primary_pain_title(dossier)

    if topic and pain_title:
        return (
            f"Olá! Tudo bem? Aqui é da Synnet. Vi o perfil da {display_name}{city_part} "
            f"e notei um ponto ligado a {pain_title.lower()}, onde costumamos ajudar a {topic}. "
            f"{partner_cta}"
        )
    if topic:
        cta = (
            f"Você consegue direcionar para {partner_name} ou para o responsável?"
            if partner_name
            else "Faz sentido eu te mostrar em 2 minutos como costumamos resolver isso?"
        )
        return (
            f"Olá! Tudo bem? Aqui é da Synnet. Vi a presença digital da {display_name}{city_part} "
            f"e identifiquei uma oportunidade prática para {topic}. {cta}"
        )
    if partner_name:
        return (
            f"Olá! Tudo bem? Aqui é da Synnet. Vi o perfil da {display_name}{city_part} "
            f"e gostaria de falar com {partner_name} ou com o responsável sobre automação de atendimento "
            f"e captação digital."
        )
    return (
        f"Olá! Tudo bem? Aqui é da Synnet. Vi o perfil da {display_name}{city_part} "
        f"e queria saber: vocês já estruturaram automação de atendimento e captação digital "
        f"ou faz sentido trocarmos uma ideia rápida?"
    )


def queue_first_outreach_drafts(
    repo: SpectorRepository,
    dossiers: list[dict[str, Any]],
    *,
    campaign_id: str,
    event_id: str | None = None,
    trigger_id: str | None = None,
    session_id: str | None = None,
    min_opportunity_score: float = 50.0,
) -> dict[str, Any]:
    """Queue pending WhatsApp drafts; NEVER issues approval tokens or sends messages."""
    queued_ids: list[str] = []
    skipped_duplicates = 0
    skipped_below_threshold = 0
    skipped_blocked = 0

    for dossier in dossiers:
        readiness = str(dossier.get("commercial_readiness") or "")
        if readiness == "blocked_registration":
            skipped_blocked += 1
            continue
        opp = _primary_qualified_opp(dossier)
        score = float(dossier.get("opportunity_score") or 0.0)
        if opp is None or score < float(min_opportunity_score):
            skipped_below_threshold += 1
            continue

        entity_id = str(dossier.get("company_id") or dossier.get("entity_id") or "").strip() or None
        display_name = str(
            dossier.get("trade_name")
            or dossier.get("company_name")
            or dossier.get("legal_name")
            or "Empresa"
        ).strip()
        recipient = str(dossier.get("phone") or dossier.get("company_phone") or "").strip() or None
        city = str(dossier.get("city") or "").strip() or None
        state = str(dossier.get("state") or "").strip() or None
        doc = str(dossier.get("document_number") or "").strip() or None
        website = str(dossier.get("website") or "").strip() or None

        company_id, contact_id = ensure_company_and_contact(
            repo,
            campaign_id=campaign_id,
            company_id=entity_id,
            company_name=display_name,
            recipient=recipient,
            channel="whatsapp",
            document_number=doc,
            city=city,
            state=state,
            website=website,
        )

        with repo.db.connect() as conn:
            dup = conn.execute(
                """SELECT id FROM spector_outreach_draft
                   WHERE company_id = ? AND channel = 'whatsapp'
                     AND (approval_status = 'pending' OR sent_at IS NOT NULL)
                   LIMIT 1""",
                (company_id,),
            ).fetchone()
        if dup is not None:
            skipped_duplicates += 1
            continue

        raw_service_id = opp.get("service_id")
        valid_service_id = None
        if raw_service_id:
            with repo.db.connect() as conn:
                if conn.execute("SELECT 1 FROM spector_service WHERE id = ? LIMIT 1", (str(raw_service_id),)).fetchone():
                    valid_service_id = str(raw_service_id)

        pain_title = _primary_pain_title(dossier)
        draft = OutreachDraft(
            company_id=company_id,
            contact_id=contact_id,
            campaign_id=campaign_id,
            service_id=valid_service_id,
            message=build_first_outreach_message(dossier),
            channel="whatsapp",
            approval_status="pending",
            personalization_context={
                "source": "spector_autonomous_event",
                "first_outreach_only": True,
                "event_id": event_id,
                "trigger_id": trigger_id,
                "session_id": session_id,
                "entity_id": entity_id or company_id,
                "company_name": display_name,
                "recipient": recipient,
                "opportunity_score": score,
                "service_id": raw_service_id,
                "service_name": opp.get("service_name"),
                "pain_title": pain_title,
                "commercial_readiness": readiness,
            },
        )
        repo.save(draft)
        queued_ids.append(draft.id)

    return {
        "queued_count": len(queued_ids),
        "queued_draft_ids": queued_ids,
        "skipped_duplicates": skipped_duplicates,
        "skipped_below_threshold": skipped_below_threshold,
        "skipped_blocked": skipped_blocked,
    }


def list_pending_outreach_drafts(repo: SpectorRepository, *, limit: int = 50) -> list[dict[str, Any]]:
    safe_limit = max(1, min(int(limit), 200))
    with repo.db.connect() as conn:
        rows = conn.execute(
            """SELECT d.id, d.campaign_id, d.company_id, d.contact_id, d.service_id,
                      d.message, d.channel, d.personalization_context_json,
                      d.approval_status, d.created_at, d.updated_at,
                      c.legal_name, c.trade_name, c.document_number, c.city, c.state, c.phone AS company_phone,
                      ct.phone AS contact_phone, ct.email AS contact_email
               FROM spector_outreach_draft d
               LEFT JOIN spector_company c ON c.id = d.company_id
               LEFT JOIN spector_contact ct ON ct.id = d.contact_id
               WHERE d.approval_status = 'pending' AND d.sent_at IS NULL
               ORDER BY d.created_at DESC
               LIMIT ?""",
            (safe_limit,),
        ).fetchall()
    items: list[dict[str, Any]] = []
    for row in rows:
        try:
            ctx = json.loads(row["personalization_context_json"] or "{}")
        except json.JSONDecodeError:
            ctx = {}
        recipient = row["contact_phone"] or row["contact_email"] or row["company_phone"] or ctx.get("recipient") or ""
        items.append(
            {
                "draft_id": row["id"],
                "campaign_id": row["campaign_id"],
                "company_id": row["company_id"],
                "company_name": ctx.get("company_name") or row["trade_name"] or row["legal_name"] or "Empresa",
                "document_number": row["document_number"],
                "city": row["city"],
                "state": row["state"],
                "contact_id": row["contact_id"],
                "service_id": row["service_id"],
                "recipient": str(recipient),
                "channel": row["channel"],
                "message": row["message"],
                "approval_status": row["approval_status"],
                "personalization_context": ctx,
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
        )
    return items


def reject_outreach_draft(
    repo: SpectorRepository,
    draft_id: str,
    *,
    actor: str,
    reason: str = "operator_rejected",
) -> dict[str, Any]:
    draft = repo.get(OutreachDraft, draft_id)
    if draft is None:
        raise LookupError("Rascunho não encontrado")
    if draft.sent_at is not None:
        raise ValueError("Rascunho já foi enviado e não pode ser descartado")
    now = utc_now()
    ctx = dict(draft.personalization_context or {})
    ctx["rejection_reason"] = reason
    ctx["rejected_by"] = actor
    ctx["rejected_at"] = now.isoformat()
    # Update directly without bypassing F13/F14 approval guards on repo.save(OutreachDraft).
    with repo.db.transaction() as conn:
        conn.execute(
            """UPDATE spector_outreach_draft
               SET approval_status = 'rejected',
                   personalization_context_json = ?,
                   updated_at = ?
               WHERE id = ? AND sent_at IS NULL""",
            (json.dumps(ctx, ensure_ascii=False, sort_keys=True), now.isoformat(), draft_id),
        )
    return {
        "draft_id": draft_id,
        "approval_status": "rejected",
        "rejected_by": actor,
        "reason": reason,
        "updated_at": now.isoformat(),
    }


def run_spector_event_prospecting(
    config: dict[str, Any],
    *,
    runtime: Any = None,
    repository: SpectorRepository | None = None,
    campaign_id: str | None = None,
    event_id: str | None = None,
    trigger_id: str | None = None,
    notification_manager: Any = None,
) -> dict[str, Any]:
    """Execute one autonomous SPECTOR search + enqueue pending_approval WhatsApp drafts."""
    query = str(config.get("query") or "").strip()
    city = str(config.get("city") or "").strip()
    state = str(config.get("state") or "").strip().upper()
    objective = str(config.get("objective") or "").strip()
    effective_query = query or objective or "empresas"
    max_candidates = max(1, min(20, int(config.get("max_candidates", 5))))
    min_score = float(config.get("min_opportunity_score", 50.0))
    prepare_drafts = bool(config.get("prepare_whatsapp_drafts", True))

    eff_runtime = runtime
    eff_repo = repository
    eff_notif = notification_manager
    if eff_runtime is None:
        from backend.app.bootstrap import get_application
        from .views import _bi_runtime, _enabled

        if not _enabled():
            raise RuntimeError("Spector está desativado")
        app = get_application()
        eff_runtime = _bi_runtime()
        if eff_repo is None:
            eff_repo = app.spector_repository
        if eff_notif is None:
            eff_notif = getattr(app, "notification_manager", None)

    session = eff_runtime.start_search(
        effective_query,
        default_city=city,
        default_state=state,
        objective=objective,
        max_candidates=max_candidates,
        auto_enrich=True,
        auto_quick_scan=True,
        run_async=False,
    )
    snap = session.snapshot()
    dossiers = [sanitize_dossier_for_client(d) for d in snap.get("dossiers", [])]
    qualified_count = sum(1 for d in dossiers if _primary_qualified_opp(d) is not None)

    queue_stats = {
        "queued_count": 0,
        "queued_draft_ids": [],
        "skipped_duplicates": 0,
        "skipped_below_threshold": 0,
        "skipped_blocked": 0,
    }
    if prepare_drafts and eff_repo is not None and dossiers:
        resolved_campaign = _ensure_autonomous_campaign(eff_repo, campaign_id=campaign_id)
        queue_stats = queue_first_outreach_drafts(
            eff_repo,
            dossiers,
            campaign_id=resolved_campaign,
            event_id=event_id,
            trigger_id=trigger_id,
            session_id=snap.get("session_id"),
            min_opportunity_score=min_score,
        )

    if queue_stats["queued_count"] > 0 and eff_notif is not None:
        try:
            eff_notif.publish(
                RuntimeNotification(
                    title="Spector: 1ª abordagem pronta para aprovação",
                    body=(
                        f"{queue_stats['queued_count']} rascunho(s) de WhatsApp aguardando sua aprovação "
                        f"(busca: {query}{' - ' + city if city else ''})."
                    ),
                    category="spector",
                    level="info",
                    metadata={
                        "event_id": event_id,
                        "session_id": snap.get("session_id"),
                        "queued_draft_ids": queue_stats["queued_draft_ids"],
                    },
                )
            )
        except Exception:
            pass

    return {
        "session_id": snap.get("session_id"),
        "status": snap.get("status"),
        "query": query,
        "city": city,
        "state": state,
        "discovered_count": int((snap.get("metrics") or {}).get("discovered_count", len(dossiers))),
        "dossiers_count": len(dossiers),
        "qualified_count": qualified_count,
        "queued_drafts_count": queue_stats["queued_count"],
        "queued_draft_ids": queue_stats["queued_draft_ids"],
        "skipped_duplicates": queue_stats["skipped_duplicates"],
        "skipped_below_threshold": queue_stats["skipped_below_threshold"],
        "skipped_blocked": queue_stats["skipped_blocked"],
        "provider_status": dict(snap.get("provider_status") or {}),
        "llm_tokens_used": 0,
    }


def _extract_limit(low_text: str, default_limit: int) -> int:
    match = re.search(r"\b(?:top|ate|até|buscar|busca|pesquisar|pesquise|encontrar|encontre|traga)?\s*(\d{1,2})\s+(?:empresa|empresas|clinica|clínica|clinicas|clínicas|loja|lojas|restaurante|restaurantes|escritorio|escritório|escritorios|escritórios|negocio|negócio|lead|leads)\b", low_text)
    if match:
        return max(1, min(20, int(match.group(1))))
    top_match = re.search(r"\btop\s*(\d{1,2})\b", low_text)
    if top_match:
        return max(1, min(20, int(top_match.group(1))))
    return max(1, min(20, int(default_limit)))


def _extract_time_hhmm(text: str) -> str | None:
    match = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", text)
    if match:
        return f"{int(match.group(1)):02d}:{match.group(2)}"
    match_h = re.search(r"\b(?:as|às)\s*(\d{1,2})h(?:(\d{2}))?\b", text.casefold())
    if match_h:
        hour = int(match_h.group(1))
        minute = int(match_h.group(2) or 0)
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return f"{hour:02d}:{minute:02d}"
    return None


def _clean_search_query(raw: str) -> str:
    cleaned = re.sub(
        r"\b(?:agendar|agende|criar\s+evento|crie\s+evento|evento\s+autonomo|evento\s+autônomo|todo\s+dia|todos\s+os\s+dias|diariamente|as\s+\d{1,2}h(?:\d{2})?|às\s+\d{1,2}h(?:\d{2})?|as\s+\d{1,2}:\d{2}|às\s+\d{1,2}:\d{2}|buscar|busque|busca|pesquisar|pesquise|encontrar|encontre|procurar|procure|traga|top\s*\d{1,2})\b",
        " ",
        raw,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"^\s*\d{1,2}\s+", "", cleaned.strip())
    return " ".join(cleaned.split()).strip(" .,-:;")


def parse_delegate_intent(
    prompt: str,
    *,
    default_city: str = "",
    default_state: str = "",
    default_max_candidates: int = 10,
) -> dict[str, Any]:
    """Deterministic Portuguese intent parser for Via O.R.O.S. (0 LLM tokens)."""
    raw = str(prompt or "").strip()
    if not raw:
        return {"action": "empty"}
    low = normalize_text(raw)

    if any(k in low for k in ("qr", "qrcode", "parear", "conectar whatsapp")):
        return {"action": "whatsapp_qr"}
    if "whatsapp" in low and any(k in low for k in ("status", "conectado", "sessao", "conexao")):
        return {"action": "whatsapp_status"}
    if any(k in low for k in ("pendente", "aprova", "fila de", "abordag")):
        return {"action": "pending_approvals"}
    if any(k in low for k in ("cota", "quota", "saude", "billing", "saldo")) or (
        "status" in low and not any(k in low for k in ("oportunidade", "dossie", "buscar", "busque"))
    ):
        return {"action": "status"}
    if any(k in low for k in ("evento", "eventos", "agenda", "agendamento")) and any(
        k in low for k in ("listar", "liste", "ver", "mostrar", "mostre", "quais")
    ) and not any(k in low for k in ("agendar", "agende", "criar", "crie", "novo")):
        return {"action": "list_events"}
    if any(k in low for k in ("oportunidade", "dossie", "listar", "melhores")) and not any(
        k in low for k in ("buscar", "busque", "pesquisar", "pesquise", "agendar", "evento")
    ):
        return {"action": "list_opportunities"}

    event_markers = ("agendar", "agende", "evento", "todo dia", "todos os dias", "diariamente", "autonomo")
    if any(m in low for m in event_markers):
        sched_time = _extract_time_hhmm(raw)
        clean_q = _clean_search_query(raw)
        parsed = parse_search_intent(clean_q, default_city=default_city, default_state=default_state)
        if not clean_q or len(clean_q) < 3:
            return {"action": "list_events"}
        return {
            "action": "create_event",
            "query": clean_q,
            "city": parsed.city or default_city,
            "state": parsed.state or default_state,
            "time": sched_time,
            "max_candidates": _extract_limit(low, min(5, default_max_candidates)),
        }

    limit = _extract_limit(low, default_max_candidates)
    clean_q = _clean_search_query(raw) or raw
    parsed = parse_search_intent(clean_q, default_city=default_city, default_state=default_state)
    return {
        "action": "search",
        "query": clean_q,
        "city": parsed.city or default_city,
        "state": parsed.state or default_state,
        "max_candidates": limit,
    }
