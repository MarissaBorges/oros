"""S6 + S7 comprehensive tests: Service Catalog, QualifiedOpportunity, Score caps, Decimal Pricing, v030 & SSE."""

from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path

import django
import httpx
import pytest

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()

from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.business.discovery import (
    CallableDiscoveryProvider,
    MultiSourceDiscoveryOrchestrator,
)
from backend.spector.business.enrichment_engine import WebEnrichmentEngine
from backend.spector.business.entity_resolution import EntityCandidate
from backend.spector.business.opportunity_intelligence import (
    OpportunityScoreWeights,
    QualifiedOpportunityEngine,
)
from backend.spector.business.pain_intelligence import (
    PainCluster,
    PainIntelligenceReport,
)
from backend.spector.business.pricing_engine import (
    CommercialPricingConfig,
    PricingEngine,
    ServicePricingOverride,
    compute_sustainable_minimum,
)
from backend.spector.business.research_controller import (
    CompetitiveIntelligence,
    CustomerIntelligence,
    DigitalIntelligence,
    EconomicIntelligence,
    FourDimensionResearchResult,
    RevenueEstimate,
    SufficiencyDecision,
)
from backend.spector.business.schemas import FieldAttribute, FieldStatus
from backend.spector.business.service_catalog import ServiceCatalogRegistry
from backend.spector.digital.quick_scan import QuickScanReport, QuickScanner
from backend.spector.repository import SpectorRepository
from backend.spector.runtime import SpectorBIRuntime


def _make_research(
    *,
    entity_id: str = "ent_s6",
    clusters: list[PainCluster] | None = None,
    economic: EconomicIntelligence | None = None,
    digital: DigitalIntelligence | None = None,
    quick_scan: QuickScanReport | None = None,
    competitive: CompetitiveIntelligence | None = None,
    field_attributes: dict[str, FieldAttribute] | None = None,
    economic_sufficient: bool = False,
) -> FourDimensionResearchResult:
    pain_report = PainIntelligenceReport(
        company_id=entity_id,
        session_id="spb_s6",
        total_reports_analyzed=sum(c.report_count for c in (clusters or [])),
        unique_reports_count=sum(c.report_count for c in (clusters or [])),
        negative_reports_count=sum(c.negative_count for c in (clusters or [])),
        pains_identified_count=len(clusters or []),
        portfolio_pains_count=sum(1 for c in (clusters or []) if c.solvable_by_portfolio),
        out_of_portfolio_pains_count=sum(1 for c in (clusters or []) if not c.solvable_by_portfolio),
        clusters=clusters or [],
    )
    econ = economic or EconomicIntelligence(
        cnpj_status=FieldStatus.NOT_FOUND,
        annual_revenue=RevenueEstimate(status="unknown"),
        annual_revenue_status="unknown",
        annual_revenue_label="Não confirmado",
        economic_certainty=0.0,
    )
    return FourDimensionResearchResult(
        entity_id=entity_id,
        session_id="spb_s6",
        segment_profile="healthcare_dental",
        digital=digital or DigitalIntelligence(website_status=FieldStatus.VERIFIED, digital_maturity_score=40.0),
        customer=CustomerIntelligence(
            sources_checked=["google_places", "reclame_aqui"],
            raw_reports_count=pain_report.unique_reports_count,
            pain_report=pain_report,
        ),
        economic=econ,
        competitive=competitive or CompetitiveIntelligence(segment="healthcare_dental"),
        sufficiency=SufficiencyDecision(
            sufficient=True,
            commercial_sufficient=True,
            economic_sufficient=economic_sufficient,
            reason="ok",
            completed_dimensions=["digital", "customer", "competitive"],
            coverage_score=75.0,
        ),
        field_attributes=field_attributes or {},
        quick_scan=quick_scan,
        llm_tokens_used=0,
    )


def test_declarative_service_catalog_covers_all_12_domains() -> None:
    catalog = ServiceCatalogRegistry()
    ids = {s.service_id for s in catalog.list_all()}
    expected = {
        "web_development",
        "ux_ui_design",
        "ai_agents",
        "process_automation",
        "crm_implementation",
        "custom_systems",
        "api_integrations",
        "online_scheduling",
        "ecommerce_platform",
        "seo_performance",
        "mobile_apps",
        "business_intelligence",
    }
    assert expected.issubset(ids)
    assert len(ids) == 12


def test_evidence_grounded_opportunities_out_of_portfolio_and_low_confidence_cap() -> None:
    engine = QualifiedOpportunityEngine()
    clusters = [
        PainCluster(
            company_id="ent_s6",
            pain_key="slow_response_support",
            title="Demora no atendimento",
            category="customer_support",
            report_count=4,
            negative_count=4,
            frequency_score=88.0,
            recency_score=95.0,
            severity_score=85.0,
            temporal_recurrence_score=90.0,
            corroboration_score=95.0,
            tech_feasibility_score=90.0,
            confidence_score=86.0,
            solvable_by_portfolio=True,
            sources={"google_places": 2, "reclame_aqui": 2},
            evidence_ids=["spr_1", "spr_2", "spr_3", "spr_4"],
        ),
        # Out-of-portfolio pain MUST NEVER generate a recommendation
        PainCluster(
            company_id="ent_s6",
            pain_key="pricing_complaint",
            title="Reclamação de preço",
            category="out_of_portfolio_pricing",
            report_count=5,
            negative_count=5,
            frequency_score=95.0,
            severity_score=90.0,
            tech_feasibility_score=10.0,
            confidence_score=80.0,
            solvable_by_portfolio=False,
            out_of_portfolio_reason="Política de preço fora do escopo tecnológico",
            evidence_ids=["spr_p1"],
        ),
        # High frequency/severity/fit BUT very low confidence -> cap must prevent high priority!
        PainCluster(
            company_id="ent_s6",
            pain_key="no_online_booking",
            title="Sem agendamento online",
            category="scheduling",
            report_count=1,
            negative_count=1,
            frequency_score=95.0,
            recency_score=95.0,
            severity_score=95.0,
            tech_feasibility_score=95.0,
            confidence_score=30.0,
            solvable_by_portfolio=True,
            sources={"reclame_aqui": 1},
            evidence_ids=["spr_low"],
        ),
    ]

    report = engine.evaluate(_make_research(clusters=clusters, economic_sufficient=False))
    assert report.llm_tokens_used == 0
    assert report.commercial_readiness == "partial_economic_unknown"
    assert len(report.out_of_portfolio_ignored) == 1
    assert report.out_of_portfolio_ignored[0]["pain_key"] == "pricing_complaint"

    by_service = {o.service_id: o for o in report.opportunities}
    assert "ai_agents" in by_service
    assert by_service["ai_agents"].priority == "high"
    assert by_service["ai_agents"].observed_facts
    assert by_service["ai_agents"].commercial_hypotheses
    assert all(h.requires_confirmation for h in by_service["ai_agents"].commercial_hypotheses)
    assert "não representa probabilidade" in by_service["ai_agents"].score_breakdown.calibration_note

    # Low confidence cannot be masked by high frequency/severity/fit
    low_opp = by_service["online_scheduling"]
    assert low_opp.score_breakdown.confidence_cap_applied is True
    assert low_opp.opportunity_score <= 40.0
    assert low_opp.priority == "insufficient_evidence"

    # Unknown economic profile produces identical opportunity_score to verified economic profile
    econ_verified = EconomicIntelligence(
        cnpj="11.222.333/0001-81",
        cnpj_status=FieldStatus.VERIFIED,
        company_size="EPP",
        annual_revenue=RevenueEstimate(
            status="verified",
            source="balanco_auditado",
            period="2025",
            methodology="DRE",
            point_estimate_brl=2_000_000.0,
            confidence=0.95,
        ),
        annual_revenue_status="verified",
        annual_revenue_label="Confirmado",
        economic_certainty=0.9,
    )
    report_with_econ = engine.evaluate(
        _make_research(clusters=clusters, economic=econ_verified, economic_sufficient=True)
    )
    assert report_with_econ.commercial_readiness == "ready"
    assert report_with_econ.primary_opportunity_score == report.primary_opportunity_score


def test_overlapping_companion_opportunities_consolidate_cleanly() -> None:
    engine = QualifiedOpportunityEngine()
    shared_ids = ["spr_1", "spr_2", "spr_3"]
    clusters = [
        PainCluster(
            company_id="ent_c",
            pain_key="slow_response_support",
            title="Demora no atendimento",
            category="customer_support",
            report_count=3,
            negative_count=3,
            frequency_score=70.0,
            recency_score=80.0,
            severity_score=75.0,
            tech_feasibility_score=90.0,
            confidence_score=75.0,
            solvable_by_portfolio=True,
            sources={"google_places": 2, "reclame_aqui": 1},
            evidence_ids=shared_ids,
        ),
    ]
    # Also trigger missing_digital_capture -> maps to process_automation with distinct single ID
    # When automated_support is verified_gap -> maps to ai_agents (consolidates_with process_automation).
    # Create exact overlap via quick_scan + cluster sharing same service pair:
    comp = CompetitiveIntelligence(
        segment="healthcare_dental",
        competitors_analyzed=1,
        verified_gaps=["automated_support"],
    )
    research = _make_research(clusters=clusters, competitive=comp)
    # Inject a second cluster mapped to process_automation sharing identical evidence IDs
    research.customer.pain_report.clusters.append(
        PainCluster(
            company_id="ent_c",
            pain_key="poor_communication_followup",
            title="Falhas de comunicação",
            category="communication",
            report_count=3,
            negative_count=3,
            frequency_score=68.0,
            recency_score=80.0,
            severity_score=70.0,
            tech_feasibility_score=85.0,
            confidence_score=72.0,
            solvable_by_portfolio=True,
            sources={"google_places": 2, "reclame_aqui": 1},
            evidence_ids=shared_ids,
        )
    )
    rep = engine.evaluate(research)
    assert len(rep.opportunities) == 1
    assert rep.opportunities[0].service_id == "ai_agents"
    assert "process_automation" in rep.opportunities[0].consolidated_from_services


def test_pricing_decimal_precision_validation_and_pending_config() -> None:
    # Exact formula check with Decimal
    cost, min_price = compute_sustainable_minimum(
        estimated_hours=Decimal("40"),
        hourly_cost=Decimal("125.50"),
        additional_costs=Decimal("380.00"),
        margin_rate=Decimal("0.30"),
        proportional_tax_rate=Decimal("0.10"),
    )
    # cost = 40 * 125.50 + 380 = 5400.00; min_price = 5400 / 0.60 = 9000.00
    assert cost == Decimal("5400.00")
    assert min_price == Decimal("9000.00")

    # Domain validation errors
    with pytest.raises(ValueError):
        compute_sustainable_minimum(0, 100, 0, Decimal("0.2"), Decimal("0.1"))
    with pytest.raises(ValueError):
        compute_sustainable_minimum(10, -50, 0, Decimal("0.2"), Decimal("0.1"))
    with pytest.raises(ValueError):
        compute_sustainable_minimum(10, 100, -1, Decimal("0.2"), Decimal("0.1"))
    with pytest.raises(ValueError):
        compute_sustainable_minimum(10, 100, 0, Decimal("0.6"), Decimal("0.4"))  # sum == 1
    with pytest.raises(ValueError):
        compute_sustainable_minimum(10, 100, 0, Decimal("0.7"), Decimal("0.4"))  # sum > 1
    with pytest.raises(ValueError):
        OpportunityScoreWeights(
            frequency=0.5, severity=0.5, recency=0.5, confidence=0.1, portfolio_fit=0.1, feasibility=0.1
        )

    # Build one qualified opportunity
    opp_engine = QualifiedOpportunityEngine()
    opp_rep = opp_engine.evaluate(
        _make_research(
            clusters=[
                PainCluster(
                    company_id="ent_p",
                    pain_key="no_online_booking",
                    title="Sem agendamento",
                    category="scheduling",
                    report_count=3,
                    negative_count=3,
                    frequency_score=70.0,
                    recency_score=80.0,
                    severity_score=75.0,
                    tech_feasibility_score=95.0,
                    confidence_score=75.0,
                    solvable_by_portfolio=True,
                    evidence_ids=["e1", "e2", "e3"],
                )
            ]
        )
    )
    opp = opp_rep.opportunities[0]
    pricing_engine = PricingEngine()

    # Missing config -> pending_configuration, NO invented default prices!
    pending = pricing_engine.price_report(opp_rep, config=None)
    assert pending.status == "pending_configuration"
    assert pending.pricing_confidence == 0.0
    assert pending.primary_estimate is not None
    assert pending.primary_estimate.implementation_brl is None
    assert "hourly_cost_brl" in pending.pending_information

    # Price below sustainable minimum must fail closed
    cfg_below = CommercialPricingConfig(
        hourly_cost_brl=Decimal("100.00"),
        target_margin_rate=Decimal("0.30"),
        proportional_tax_rate=Decimal("0.10"),
        service_overrides={
            opp.service_id: ServicePricingOverride(
                estimated_hours=Decimal("20"),
                override_implementation_brl=Decimal("1000.00"),  # below 2000/0.6 = 3333.33
            )
        },
    )
    with pytest.raises(ValueError, match="mínimo sustentável"):
        pricing_engine.price_opportunity(opp, config=cfg_below)

    # Calculated estimate with valid config + exact 12m potential
    cfg_ok = CommercialPricingConfig(
        hourly_cost_brl=Decimal("100.00"),
        target_margin_rate=Decimal("0.30"),
        proportional_tax_rate=Decimal("0.10"),
        monthly_infra_brl=Decimal("100.00"),
        service_overrides={
            opp.service_id: ServicePricingOverride(
                estimated_hours=Decimal("30"),
                monthly_maintenance_hours=Decimal("5"),
            )
        },
    )
    est = pricing_engine.price_opportunity(opp, config=cfg_ok)
    assert est.status == "calculated"
    assert est.estimated_cost_brl == Decimal("3000.00")
    assert est.minimum_sustainable_price_brl == Decimal("5000.00")
    # Monthly cost = 5*100 + 100 = 600 -> min monthly = 600 / 0.60 = 1000.00
    assert est.monthly_fee_brl == Decimal("1000.00")
    assert est.contract_12m_potential_brl == Decimal("17000.00")
    assert est.estimated_margin_rate == Decimal("0.3000")

    # Economic profile sizes scope without arbitrary wealth markup when hours are fixed
    econ_rich = EconomicIntelligence(
        company_size="GRANDE",
        partners_count=6,
        annual_revenue=RevenueEstimate(status="verified", point_estimate_brl=50_000_000.0),
        annual_revenue_status="verified",
        economic_certainty=0.95,
    )
    est_fixed_rich = pricing_engine.price_opportunity(opp, economic=econ_rich, config=cfg_ok)
    assert est_fixed_rich.minimum_sustainable_price_brl == est.minimum_sustainable_price_brl


def test_runtime_s6_s7_sse_persistence_tos_export_and_whatsapp_preserved(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "oros_s6_s7.sqlite3")
    MigrationRunner(db, list(ALL_MIGRATIONS)).apply_pending()
    repo = SpectorRepository(db)

    http_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                text="<html><head><title>Odonto Teste</title></head><body><h1>Odonto Teste</h1></body></html>",
                headers={"content-type": "text/html"},
            )
        )
    )

    def disc_fn(intent, limit, page):
        return [
            EntityCandidate(
                id="c_s6",
                source="google_places",
                name="Odonto Teste",
                website="https://odontoteste.com.br",
                city="Catalão",
                state="GO",
                category="dentistry",
                extra={
                    "reviews": [
                        {
                            "source": "google_places",
                            "author_name": "RAW_AUTHOR_MUST_NOT_LEAK",
                            "rating": 1.0,
                            "published_at": "2026-12-10",
                            "text": "GOOGLE_REVIEW_EXPORT_BLOCK demora muito para responder no WhatsApp.",
                        },
                        {
                            "source": "reclame_aqui",
                            "rating": 1.0,
                            "published_at": "2026-12-12",
                            "text": "Falta de retorno total e ninguém responde no WhatsApp.",
                        },
                    ]
                },
            )
        ]

    rt = SpectorBIRuntime(
        discovery_orchestrator=MultiSourceDiscoveryOrchestrator([CallableDiscoveryProvider("google_places", disc_fn)]),
        web_enricher=WebEnrichmentEngine(http_client=http_client),
        quick_scanner=QuickScanner(http_client=http_client, probe_robots_sitemap=False),
        pricing_config=CommercialPricingConfig(
            hourly_cost_brl=Decimal("100.00"),
            target_margin_rate=Decimal("0.30"),
            proportional_tax_rate=Decimal("0.10"),
        ),
        repository=repo,
    )

    session = rt.start_search("dentistas em Catalão", default_city="Catalão", default_state="GO", run_async=False)
    assert session.status == "completed"
    events = [ev["event"] for ev in session.events]
    for required in ("intelligence.updated", "opportunity.updated", "pricing.updated", "search.completed"):
        assert required in events

    dossier = session.snapshot()["dossiers"][0]
    for key in ("opportunities", "qualified_opportunities", "opportunity_score", "pricing", "pricing_confidence", "commercial_readiness"):
        assert key in dossier
    assert dossier["pricing"]["status"] == "estimated"
    assert dossier["pricing"]["llm_tokens_used"] == 0

    # v030 persistence round-trip
    persisted = repo.get_opportunity_dossier(dossier["entity_id"], session_id=session.session_id)
    assert persisted is not None
    assert persisted["opportunity_score"] == dossier["opportunity_score"]
    assert persisted["pricing"]["status"] == "estimated"

    # ToS-safe export drops raw google_places review reports and author PII
    exported = rt.export_session_records(session.session_id)
    assert len(exported) == 1
    exp_reports = exported[0]["pain_intelligence"]["reports"]
    assert all(r["source"] != "google_places" for r in exp_reports)
    assert "RAW_AUTHOR_MUST_NOT_LEAK" not in str(exported)

    # WhatsApp stack remains intact and importable
    from backend.spector import channels, conversations, handoff, policies  # noqa: F401
    from backend.spector.urls import urlpatterns

    route_names = {p.name for p in urlpatterns if p.name}
    assert {"spector-whatsapp-status", "spector-whatsapp-qr", "spector-whatsapp-disconnect"}.issubset(route_names)
