"""Evidence-oriented Opportunity Engine with inviolable deterministic safety rules."""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Any, Literal

from pydantic import Field

from backend.contracts.common import BaseContract, utc_now

from .schemas import FieldAttribute, FieldStatus

if TYPE_CHECKING:
    from backend.spector.digital.deep_scan import DeepScanReport
    from backend.spector.digital.quick_scan import QuickScanReport

_CLOSED_REGISTRATION_MARKERS = ("BAIXADA", "INAPTA", "SUSPENSA", "NULA", "EXTINTA")


class OpportunityType(str, Enum):
    CREATE_WEBSITE = "CREATE_WEBSITE"
    REDESIGN_WEBSITE = "REDESIGN_WEBSITE"
    OPTIMIZE_WEBSITE = "OPTIMIZE_WEBSITE"
    SEO_SERVICES = "SEO_SERVICES"
    DIGITAL_PRESENCE = "DIGITAL_PRESENCE"
    AUTOMATION_SERVICES = "AUTOMATION_SERVICES"
    ACCESSIBILITY_SERVICES = "ACCESSIBILITY_SERVICES"
    MANUAL_REVIEW = "MANUAL_REVIEW"
    NO_OPPORTUNITY = "NO_OPPORTUNITY"


class CommercialOpportunity(BaseContract):
    opportunity_type: OpportunityType
    title: str
    rationale: str
    severity: Literal["low", "medium", "high"] = "medium"
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    recommended_service_tags: list[str] = Field(default_factory=list)


class OpportunityAssessment(BaseContract):
    entity_id: str
    opportunities: list[CommercialOpportunity] = Field(default_factory=list)
    primary_opportunity: OpportunityType
    blocked_opportunities: list[dict[str, str]] = Field(default_factory=list)
    requires_additional_verification: bool = False
    recalculated_at: str = Field(default_factory=lambda: utc_now().isoformat())


def _parse_attr(raw: FieldAttribute | dict[str, Any] | None, field: str) -> FieldAttribute:
    if isinstance(raw, FieldAttribute):
        return raw
    if isinstance(raw, dict):
        return FieldAttribute.model_validate({"field": field, **raw})
    return FieldAttribute(field=field, status=FieldStatus.NOT_SEARCHED)


def apply_semantic_safety_rules(
    opportunities: list[CommercialOpportunity],
    website_attr: FieldAttribute,
    *,
    registration_status: str | None = None,
) -> tuple[list[CommercialOpportunity], list[dict[str, str]], bool]:
    """Enforce deterministic rules that an LLM or heuristic suggestion cannot override."""
    blocked: list[dict[str, str]] = []
    requires_extra_verification = False
    filtered = [opp for opp in opportunities if opp.evidence]

    reg_upper = (registration_status or "").strip().upper()
    if reg_upper and any(marker in reg_upper for marker in _CLOSED_REGISTRATION_MARKERS):
        for opp in filtered:
            if opp.opportunity_type not in (OpportunityType.MANUAL_REVIEW, OpportunityType.NO_OPPORTUNITY):
                blocked.append(
                    {
                        "opportunity_type": opp.opportunity_type.value,
                        "reason": f"Empresa com situação cadastral '{registration_status}'",
                    }
                )
        review = CommercialOpportunity(
            opportunity_type=OpportunityType.MANUAL_REVIEW,
            title="Revisão cadastral obrigatória",
            rationale=f"Situação cadastral '{registration_status}' impede abordagem comercial automática.",
            severity="high",
            confidence=0.95,
            evidence=[{"type": "registration_status", "value": registration_status}],
        )
        return [review], blocked, True

    ws = website_attr.status

    def _strip_create(reason: str) -> None:
        nonlocal filtered
        kept: list[CommercialOpportunity] = []
        for opp in filtered:
            if opp.opportunity_type == OpportunityType.CREATE_WEBSITE:
                blocked.append({"opportunity_type": opp.opportunity_type.value, "reason": reason})
            else:
                kept.append(opp)
        filtered = kept

    if ws == FieldStatus.VERIFIED:
        _strip_create("Site oficial verificado (website.status == VERIFIED)")
    elif ws == FieldStatus.NOT_FOUND:
        _strip_create("Website NOT_FOUND exige verificação adicional antes de ofertar criação")
        requires_extra_verification = True
    elif ws == FieldStatus.UNAVAILABLE:
        _strip_create("Fonte ou website indisponível (UNAVAILABLE)")
        requires_extra_verification = True
        if not any(o.opportunity_type == OpportunityType.MANUAL_REVIEW for o in filtered):
            filtered.append(
                CommercialOpportunity(
                    opportunity_type=OpportunityType.MANUAL_REVIEW,
                    title="Verificação manual pendente (site/fonte indisponível)",
                    rationale="Não foi possível concluir a presença de site porque a fonte ou o domínio ficou indisponível.",
                    severity="medium",
                    confidence=0.85,
                    evidence=[{"type": "website_status", "status": ws.value}],
                )
            )
    elif ws == FieldStatus.CONFLICTING:
        _strip_create("Evidências conflitantes de website (CONFLICTING)")
        requires_extra_verification = True
        if not any(o.opportunity_type == OpportunityType.MANUAL_REVIEW for o in filtered):
            filtered.append(
                CommercialOpportunity(
                    opportunity_type=OpportunityType.MANUAL_REVIEW,
                    title="Resolução manual de conflito de domínio",
                    rationale="Fontes divergentes indicam sites distintos; necessária validação humana.",
                    severity="high",
                    confidence=0.90,
                    evidence=[{"type": "website_status", "status": ws.value}],
                )
            )
    elif ws == FieldStatus.NOT_SEARCHED:
        _strip_create("Website ainda não pesquisado (NOT_SEARCHED)")
        requires_extra_verification = True
    elif ws == FieldStatus.ABSENCE_CONFIRMED:
        unique_checked = {s.strip().casefold() for s in website_attr.checked_sources if s and s.strip()}
        if len(unique_checked) < 2:
            _strip_create("ABSENCE_CONFIRMED exige ao menos 2 fontes independentes verificadas")
            requires_extra_verification = True

    # If website is NOT_FOUND and no other concrete opportunity exists, surface MANUAL_REVIEW
    if ws in (FieldStatus.NOT_FOUND, FieldStatus.NOT_SEARCHED) and not filtered:
        filtered.append(
            CommercialOpportunity(
                opportunity_type=OpportunityType.MANUAL_REVIEW,
                title="Investigação adicional de presença digital",
                rationale=f"Status de site '{ws.value}' sem evidência suficiente para oferta comercial.",
                severity="low",
                confidence=0.65,
                evidence=[{"type": "website_status", "status": ws.value, "checked_sources": website_attr.checked_sources}],
            )
        )

    return filtered, blocked, requires_extra_verification


class OpportunityEngine:
    """Identify multi-label commercial opportunities grounded strictly in technical & registry evidence."""

    def evaluate(
        self,
        entity_id: str,
        field_attributes: dict[str, FieldAttribute | dict[str, Any]],
        *,
        quick_scan: QuickScanReport | None = None,
        deep_scan: DeepScanReport | None = None,
        process_signals: list[dict[str, Any]] | None = None,
        llm_suggestions: list[dict[str, Any]] | None = None,
    ) -> OpportunityAssessment:
        website_attr = _parse_attr(field_attributes.get("website"), "website")
        reg_attr = _parse_attr(field_attributes.get("registration_status"), "registration_status")
        social_attr = _parse_attr(field_attributes.get("social_profiles"), "social_profiles")

        proposals: list[CommercialOpportunity] = []

        # 1. Website creation ONLY when ABSENCE_CONFIRMED across >= 2 independent sources
        if website_attr.status == FieldStatus.ABSENCE_CONFIRMED and len(set(website_attr.checked_sources)) >= 2:
            proposals.append(
                CommercialOpportunity(
                    opportunity_type=OpportunityType.CREATE_WEBSITE,
                    title="Criação de site institucional próprio",
                    rationale="Ausência de site oficial confirmada em múltiplas fontes independentes.",
                    severity="high",
                    confidence=max(0.75, website_attr.confidence),
                    evidence=[
                        {
                            "type": "absence_confirmed",
                            "checked_sources": website_attr.checked_sources,
                            "confidence": website_attr.confidence,
                        }
                    ],
                    recommended_service_tags=["website", "criacao-site", "presenca-digital"],
                )
            )

        # Effective scan view (DeepScan includes QuickScan)
        eff_quick = deep_scan.quick_scan if deep_scan is not None else quick_scan
        if eff_quick is not None and eff_quick.status == "unavailable":
            proposals.append(
                CommercialOpportunity(
                    opportunity_type=OpportunityType.MANUAL_REVIEW,
                    title="Site existente temporariamente indisponível",
                    rationale=f"Site {eff_quick.url} falhou na checagem ({eff_quick.http_status or 'rede/timeout'}); não ofertar criação de primeiro site.",
                    severity="medium",
                    confidence=0.85,
                    evidence=[{"type": "quick_scan_unavailable", "url": eff_quick.url, "http_status": eff_quick.http_status}],
                )
            )

        if eff_quick is not None and eff_quick.status == "ok":
            # Performance optimization
            perf_ev: list[dict[str, Any]] = []
            if deep_scan is not None and deep_scan.performance_score is not None and deep_scan.performance_score < 65.0:
                perf_ev.append({"type": "lighthouse_performance", "score": deep_scan.performance_score, "metrics": deep_scan.lighthouse.metrics})
            elif eff_quick.response_time_ms is not None and eff_quick.response_time_ms >= 2500.0:
                perf_ev.append({"type": "slow_response", "response_time_ms": eff_quick.response_time_ms})
            if perf_ev:
                proposals.append(
                    CommercialOpportunity(
                        opportunity_type=OpportunityType.OPTIMIZE_WEBSITE,
                        title="Otimização de performance e velocidade",
                        rationale="Métricas técnicas indicam carregamento lento ou gargalos de performance.",
                        severity="high" if (deep_scan and (deep_scan.performance_score or 100) < 45) else "medium",
                        confidence=0.90,
                        evidence=perf_ev,
                        recommended_service_tags=["performance", "otimizacao", "core-web-vitals"],
                    )
                )

            # SEO services
            seo_issues = [i.model_dump(mode="json") for i in eff_quick.issues if i.dimension == "seo"]
            eff_seo = deep_scan.seo_score if deep_scan is not None else eff_quick.seo_score
            if eff_seo < 65.0 or len(seo_issues) >= 2:
                proposals.append(
                    CommercialOpportunity(
                        opportunity_type=OpportunityType.SEO_SERVICES,
                        title="Estruturação e melhoria de SEO",
                        rationale=f"Auditoria técnica apontou score SEO de {eff_seo}/100 e lacunas estruturais.",
                        severity="medium",
                        confidence=0.88,
                        evidence=seo_issues or [{"type": "seo_score", "score": eff_seo}],
                        recommended_service_tags=["seo", "indexacao", "sitemap"],
                    )
                )

            # Redesign (ONLY with documented responsiveness/usability or audited visual score < 60)
            redesign_ev: list[dict[str, Any]] = [
                i.model_dump(mode="json") for i in eff_quick.issues if i.dimension == "responsiveness"
            ]
            if deep_scan is not None and deep_scan.visual_audited and (deep_scan.visual_score or 100.0) < 60.0:
                redesign_ev.append({"type": "visual_audit", "visual_score": deep_scan.visual_score, "notes": deep_scan.visual_notes})
            if redesign_ev:
                proposals.append(
                    CommercialOpportunity(
                        opportunity_type=OpportunityType.REDESIGN_WEBSITE,
                        title="Modernização e responsividade do site",
                        rationale="Problemas documentados de responsividade móvel ou usabilidade visual.",
                        severity="medium",
                        confidence=0.84,
                        evidence=redesign_ev,
                        recommended_service_tags=["redesign", "responsivo", "ux"],
                    )
                )

            # Accessibility services
            if deep_scan is not None and (deep_scan.accessibility_score < 75.0 or deep_scan.accessibility.violations):
                proposals.append(
                    CommercialOpportunity(
                        opportunity_type=OpportunityType.ACCESSIBILITY_SERVICES,
                        title="Adequação de acessibilidade web (WCAG)",
                        rationale=f"Score de acessibilidade em {deep_scan.accessibility_score}/100 com violações registradas.",
                        severity="high" if any(v.impact in ("serious", "critical") for v in deep_scan.accessibility.violations) else "medium",
                        confidence=0.90,
                        evidence=[v.model_dump(mode="json") for v in deep_scan.accessibility.violations]
                        or [{"type": "accessibility_score", "score": deep_scan.accessibility_score}],
                        recommended_service_tags=["acessibilidade", "wcag"],
                    )
                )

            # Digital presence (missing HTTPS or missing structured/social presence)
            dp_ev: list[dict[str, Any]] = []
            if not eff_quick.uses_https:
                dp_ev.append({"type": "missing_https", "url": eff_quick.final_url or eff_quick.url})
            if not eff_quick.social_profiles and not social_attr.value:
                dp_ev.append({"type": "no_social_profiles_linked", "url": eff_quick.final_url or eff_quick.url})
            if dp_ev:
                proposals.append(
                    CommercialOpportunity(
                        opportunity_type=OpportunityType.DIGITAL_PRESENCE,
                        title="Fortalecimento de presença digital e segurança HTTPS",
                        rationale="Lacunas verificadas de segurança HTTPS ou integração com canais digitais.",
                        severity="high" if not eff_quick.uses_https else "low",
                        confidence=0.82,
                        evidence=dp_ev,
                        recommended_service_tags=["presenca-digital", "https", "redes-sociais"],
                    )
                )

            # Automation services (only if process signals or explicit lack of digital capture/CTA)
            auto_ev: list[dict[str, Any]] = [
                sig for sig in (process_signals or []) if isinstance(sig, dict) and sig.get("evidence")
            ]
            if not eff_quick.has_contact_form and not eff_quick.whatsapp_links:
                auto_ev.append(
                    {
                        "type": "missing_digital_lead_capture",
                        "has_contact_form": False,
                        "whatsapp_links": [],
                        "url": eff_quick.final_url or eff_quick.url,
                    }
                )
            if auto_ev:
                proposals.append(
                    CommercialOpportunity(
                        opportunity_type=OpportunityType.AUTOMATION_SERVICES,
                        title="Automação de atendimento e captação digital",
                        rationale="Sinais observados de ausência de captação digital automatizada ou fluxo manual.",
                        severity="medium",
                        confidence=0.78,
                        evidence=auto_ev,
                        recommended_service_tags=["automacao", "captacao", "whatsapp"],
                    )
                )

        elif process_signals:
            valid_sigs = [s for s in process_signals if isinstance(s, dict) and s.get("evidence")]
            if valid_sigs:
                proposals.append(
                    CommercialOpportunity(
                        opportunity_type=OpportunityType.AUTOMATION_SERVICES,
                        title="Automação de processos operacionais",
                        rationale="Sinais públicos documentados indicam gargalo operacional automatizável.",
                        severity="medium",
                        confidence=0.75,
                        evidence=valid_sigs,
                        recommended_service_tags=["automacao"],
                    )
                )

        # Incorporate LLM semantic suggestions ONLY if backed by concrete evidence; safety rules still apply after.
        existing_types = {p.opportunity_type for p in proposals}
        for sug in llm_suggestions or []:
            if not isinstance(sug, dict):
                continue
            raw_type = sug.get("opportunity_type")
            ev = sug.get("evidence")
            if not raw_type or not isinstance(ev, list) or not ev:
                continue
            try:
                opp_type = OpportunityType(str(raw_type))
            except ValueError:
                continue
            if opp_type in existing_types:
                continue
            proposals.append(
                CommercialOpportunity(
                    opportunity_type=opp_type,
                    title=str(sug.get("title") or opp_type.value),
                    rationale=str(sug.get("rationale") or "Sugestão semântica sustentada por evidências."),
                    severity=sug.get("severity") if sug.get("severity") in ("low", "medium", "high") else "medium",
                    confidence=min(0.85, float(sug.get("confidence", 0.7))),
                    evidence=ev,
                )
            )
            existing_types.add(opp_type)

        safe_opps, blocked, needs_verif = apply_semantic_safety_rules(
            proposals,
            website_attr,
            registration_status=str(reg_attr.value) if reg_attr.value else None,
        )

        if not safe_opps:
            safe_opps = [
                CommercialOpportunity(
                    opportunity_type=OpportunityType.NO_OPPORTUNITY,
                    title="Nenhuma oportunidade comercial identificada",
                    rationale="Site verificado e análise técnica sem deficiências relevantes.",
                    severity="low",
                    confidence=0.85,
                    evidence=[{"type": "website_verified_clean", "url": website_attr.value}],
                )
            ]

        priority_order = (
            OpportunityType.MANUAL_REVIEW,
            OpportunityType.CREATE_WEBSITE,
            OpportunityType.OPTIMIZE_WEBSITE,
            OpportunityType.REDESIGN_WEBSITE,
            OpportunityType.SEO_SERVICES,
            OpportunityType.ACCESSIBILITY_SERVICES,
            OpportunityType.AUTOMATION_SERVICES,
            OpportunityType.DIGITAL_PRESENCE,
            OpportunityType.NO_OPPORTUNITY,
        )
        present_types = {o.opportunity_type for o in safe_opps}
        primary = next((t for t in priority_order if t in present_types), safe_opps[0].opportunity_type)

        return OpportunityAssessment(
            entity_id=entity_id,
            opportunities=safe_opps,
            primary_opportunity=primary,
            blocked_opportunities=blocked,
            requires_additional_verification=needs_verif,
        )
