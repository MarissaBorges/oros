"""Tests for SPECTOR-BI-09 evidence-backed Opportunity Engine and safety rules."""

from __future__ import annotations

from backend.spector.business.opportunity import (
    OpportunityEngine,
    OpportunityType,
)
from backend.spector.business.schemas import FieldAttribute, FieldEvidence, FieldStatus
from backend.spector.digital.accessibility import AccessibilityReport, AccessibilityViolation
from backend.spector.digital.deep_scan import DeepScanReport
from backend.spector.digital.lighthouse import LighthouseReport
from backend.spector.digital.quick_scan import QuickScanReport, TechnicalIssue


def _attr(field: str, value, status: FieldStatus, *, checked: list[str] | None = None) -> FieldAttribute:
    return FieldAttribute(
        field=field,
        value=value,
        status=status,
        confidence=0.95 if status == FieldStatus.VERIFIED else 0.75,
        evidence=[FieldEvidence(source="official_website", method="identity_match", observed_value=value)] if value else [],
        checked_sources=checked or ["official_website"],
    )


def test_verified_website_never_offers_create_website_even_if_llm_suggests_it() -> None:
    engine = OpportunityEngine()
    attrs = {
        "website": _attr("website", "https://leticiarufino.com.br", FieldStatus.VERIFIED),
        "registration_status": _attr("registration_status", "ATIVA", FieldStatus.VERIFIED),
        "social_profiles": _attr("social_profiles", {"instagram": "https://instagram.com/leticiarufino"}, FieldStatus.VERIFIED),
    }

    # Clean audit -> NO_OPPORTUNITY, and LLM suggestion for CREATE_WEBSITE must be blocked!
    clean_quick = QuickScanReport(
        url="https://leticiarufino.com.br",
        final_url="https://leticiarufino.com.br",
        status="ok",
        http_status=200,
        response_time_ms=250.0,
        uses_https=True,
        title="Letícia Rufino",
        meta_description="Arquitetura",
        has_h1=True,
        h1_count=1,
        has_viewport_meta=True,
        has_canonical=True,
        has_sitemap_xml=True,
        has_contact_form=True,
        has_cta=True,
        social_profiles={"instagram": "https://instagram.com/leticiarufino"},
        seo_score=95.0,
        conversion_score=90.0,
    )
    res_clean = engine.evaluate(
        "ent_leticia",
        attrs,
        quick_scan=clean_quick,
        llm_suggestions=[
            {
                "opportunity_type": "CREATE_WEBSITE",
                "evidence": [{"source": "llm", "note": "invented"}],
            }
        ],
    )
    assert res_clean.primary_opportunity == OpportunityType.NO_OPPORTUNITY
    assert any(b["opportunity_type"] == "CREATE_WEBSITE" for b in res_clean.blocked_opportunities)

    # Recalculation with Deep Scan showing performance/SEO/accessibility/visual deficiencies -> multi-opportunity
    poor_quick = QuickScanReport(
        url="https://leticiarufino.com.br",
        final_url="http://leticiarufino.com.br",
        status="ok",
        http_status=200,
        response_time_ms=3200.0,
        uses_https=False,
        has_viewport_meta=False,
        has_contact_form=False,
        seo_score=35.0,
        issues=[
            TechnicalIssue(code="missing_title", dimension="seo", severity="medium", summary="Sem title"),
            TechnicalIssue(code="missing_h1", dimension="seo", severity="medium", summary="Sem h1"),
            TechnicalIssue(code="missing_viewport_meta", dimension="responsiveness", severity="medium", summary="Sem viewport"),
        ],
    )
    poor_deep = DeepScanReport(
        url="https://leticiarufino.com.br",
        quick_scan=poor_quick,
        lighthouse=LighthouseReport(available=True, url="https://leticiarufino.com.br", performance_score=40.0),
        accessibility=AccessibilityReport(
            url="https://leticiarufino.com.br",
            score=50.0,
            violations=[AccessibilityViolation(rule_id="image-alt", impact="critical", description="Sem alt")],
        ),
        responsiveness_score=40.0,
        visual_audited=True,
        visual_score=45.0,
        performance_score=40.0,
        seo_score=35.0,
        accessibility_score=50.0,
    )
    res_multi = engine.evaluate("ent_leticia", attrs, deep_scan=poor_deep)
    found_types = {o.opportunity_type for o in res_multi.opportunities}
    assert OpportunityType.CREATE_WEBSITE not in found_types
    assert OpportunityType.OPTIMIZE_WEBSITE in found_types
    assert OpportunityType.SEO_SERVICES in found_types
    assert OpportunityType.REDESIGN_WEBSITE in found_types
    assert OpportunityType.ACCESSIBILITY_SERVICES in found_types
    assert OpportunityType.DIGITAL_PRESENCE in found_types
    assert OpportunityType.AUTOMATION_SERVICES in found_types


def test_semantic_safety_rules_for_not_found_unavailable_conflicting_absence_and_closed() -> None:
    engine = OpportunityEngine()

    # NOT_FOUND requires extra verification -> MANUAL_REVIEW, never CREATE_WEBSITE
    r_nf = engine.evaluate(
        "e_nf",
        {"website": _attr("website", None, FieldStatus.NOT_FOUND, checked=["searxng"])},
    )
    assert r_nf.requires_additional_verification is True
    assert r_nf.primary_opportunity == OpportunityType.MANUAL_REVIEW

    # UNAVAILABLE -> MANUAL_REVIEW
    r_un = engine.evaluate(
        "e_un",
        {"website": _attr("website", None, FieldStatus.UNAVAILABLE, checked=["searxng"])},
    )
    assert r_un.primary_opportunity == OpportunityType.MANUAL_REVIEW

    # CONFLICTING -> MANUAL_REVIEW
    r_cf = engine.evaluate(
        "e_cf",
        {"website": _attr("website", "https://a.com", FieldStatus.CONFLICTING, checked=["osm", "searxng"])},
    )
    assert r_cf.primary_opportunity == OpportunityType.MANUAL_REVIEW

    # ABSENCE_CONFIRMED across >= 2 independent sources -> allows CREATE_WEBSITE
    r_abs = engine.evaluate(
        "e_abs",
        {
            "website": _attr(
                "website",
                None,
                FieldStatus.ABSENCE_CONFIRMED,
                checked=["searxng", "cnpj_local", "openstreetmap"],
            )
        },
    )
    assert r_abs.primary_opportunity == OpportunityType.CREATE_WEBSITE

    # Closed company (BAIXADA) -> forces MANUAL_REVIEW even with ABSENCE_CONFIRMED
    r_closed = engine.evaluate(
        "e_closed",
        {
            "website": _attr("website", None, FieldStatus.ABSENCE_CONFIRMED, checked=["searxng", "cnpj_local"]),
            "registration_status": _attr("registration_status", "BAIXADA", FieldStatus.VERIFIED),
        },
    )
    assert r_closed.primary_opportunity == OpportunityType.MANUAL_REVIEW
    assert any(b["opportunity_type"] == "CREATE_WEBSITE" for b in r_closed.blocked_opportunities)
