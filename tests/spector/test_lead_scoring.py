"""Tests for SPECTOR-BI-10 Lead Scoring Engine."""

from __future__ import annotations

from backend.spector.business.opportunity import CommercialOpportunity, OpportunityAssessment, OpportunityType
from backend.spector.business.schemas import FieldAttribute, FieldEvidence, FieldStatus
from backend.spector.business.scoring import LeadScoringEngine, LeadScoringWeights


def _fa(field: str, value, status: FieldStatus, confidence: float = 0.9) -> FieldAttribute:
    return FieldAttribute(
        field=field,
        value=value,
        status=status,
        confidence=confidence,
        evidence=[FieldEvidence(source="brasilapi", method="cnpj_registry", observed_value=value)] if value else [],
        checked_sources=["brasilapi"],
    )


def test_lead_scoring_reproducible_separates_coverage_and_does_not_zero_unknowns() -> None:
    engine = LeadScoringEngine()

    # Partial company: commercial need + phone + active website, while CNPJ/registration_status are NOT_SEARCHED
    attrs_partial = {
        "legal_name": _fa("legal_name", "Clínica Sorriso", FieldStatus.VERIFIED, 0.92),
        "website": _fa("website", "https://sorriso.example.com.br", FieldStatus.VERIFIED, 0.95),
        "phone": _fa("phone", "(64) 3441-1000", FieldStatus.VERIFIED, 0.90),
        "city": _fa("city", "Catalão", FieldStatus.UNVERIFIED, 0.78),
        "cnpj": FieldAttribute(field="cnpj", status=FieldStatus.NOT_SEARCHED),
        "registration_status": FieldAttribute(field="registration_status", status=FieldStatus.NOT_SEARCHED),
    }
    assessment = OpportunityAssessment(
        entity_id="e1",
        opportunities=[
            CommercialOpportunity(
                opportunity_type=OpportunityType.OPTIMIZE_WEBSITE,
                title="Otimizar performance",
                rationale="LCP alto",
                severity="high",
                confidence=0.92,
                evidence=[{"type": "lighthouse", "score": 42}],
                recommended_service_tags=["performance", "otimizacao"],
            )
        ],
        primary_opportunity=OpportunityType.OPTIMIZE_WEBSITE,
    )

    s1 = engine.score("e1", attrs_partial, assessment, offered_service_tags=["performance", "seo"])
    s2 = engine.score("e1", attrs_partial, assessment, offered_service_tags=["performance", "seo"])
    assert s1 == s2  # reproducible
    assert s1.definitive is True
    assert s1.priority == "high"
    assert s1.information_coverage == 40.0  # 4/10 core fields known, separate from commercial_score
    assert s1.commercial_score > 75.0
    assert len(s1.top_reasons) >= 2

    # Insufficient evidence blocks definitive priority
    low_ev_attrs = {
        "legal_name": _fa("legal_name", "Empresa Sem Evidência", FieldStatus.UNVERIFIED, 0.30),
        "website": FieldAttribute(field="website", status=FieldStatus.NOT_FOUND, confidence=0.15),
    }
    manual_assess = OpportunityAssessment(
        entity_id="e2",
        opportunities=[
            CommercialOpportunity(
                opportunity_type=OpportunityType.MANUAL_REVIEW,
                title="Revisar",
                rationale="Falta evidência",
                severity="low",
                confidence=0.40,
                evidence=[{"type": "website_status"}],
            )
        ],
        primary_opportunity=OpportunityType.MANUAL_REVIEW,
        requires_additional_verification=True,
    )
    s_low = engine.score("e2", low_ev_attrs, manual_assess)
    assert s_low.definitive is False
    assert s_low.priority == "insufficient_evidence"

    # Custom weights + progressive ranking
    custom_engine = LeadScoringEngine(
        weights=LeadScoringWeights(
            commercial_need=0.40,
            evidence_confidence=0.20,
            service_fit=0.15,
            contact_availability=0.15,
            confirmed_activity=0.10,
        )
    )
    s_custom = custom_engine.score("e1", attrs_partial, assessment)
    ranked = custom_engine.rank([s_low, s_custom])
    assert [r.entity_id for r in ranked] == ["e1", "e2"]
