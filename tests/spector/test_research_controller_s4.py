"""S4 tests for ResearchController (4 dimensions), OpportunitySufficiencyGate, and SpectorBIRuntime integration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.business.discovery import (
    CallableDiscoveryProvider,
    MultiSourceDiscoveryOrchestrator,
)
from backend.spector.business.enrichment_engine import WebEnrichmentEngine
from backend.spector.business.entity_resolution import EntityCandidate, ResolvedEntity
from backend.spector.business.research_controller import ResearchController
from backend.spector.business.schemas import FieldAttribute, FieldStatus
from backend.spector.collectors.schemas import (
    CollectedSourceResult,
    CollectionBudget,
)
from backend.spector.digital.quick_scan import QuickScanner
from backend.spector.providers.cnpj_local import CNPJIntelligenceService, LocalCNPJIndex
from backend.spector.repository import SpectorRepository
from backend.spector.runtime import SpectorBIRuntime


class _FakeCollector:
    """Deterministic stub replacing HybridMultiSourceCollector without HTTP or Chromium."""

    def __init__(self, responses: dict[str, CollectedSourceResult]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, str]] = []

    def collect_url(
        self,
        url: str,
        *,
        source: str = "official_website",
        budget: CollectionBudget | None = None,
    ) -> CollectedSourceResult:
        self.calls.append((source, url))
        return self.responses[url]


def _make_entity(
    entity_id: str,
    name: str,
    *,
    website: str | None = None,
    category: str = "dentistry",
    city: str = "Catalão",
    state: str = "GO",
    cnpj: str | None = None,
    extra: dict[str, Any] | None = None,
) -> ResolvedEntity:
    attrs: dict[str, FieldAttribute] = {
        "legal_name": FieldAttribute(field="legal_name", value=name, status=FieldStatus.VERIFIED, confidence=0.9),
        "category": FieldAttribute(field="category", value=category, status=FieldStatus.VERIFIED, confidence=0.9),
        "city": FieldAttribute(field="city", value=city, status=FieldStatus.VERIFIED, confidence=0.9),
        "state": FieldAttribute(field="state", value=state, status=FieldStatus.VERIFIED, confidence=0.9),
    }
    if website:
        attrs["website"] = FieldAttribute(field="website", value=website, status=FieldStatus.VERIFIED, confidence=0.95)
    if cnpj:
        attrs["cnpj"] = FieldAttribute(field="cnpj", value=cnpj, status=FieldStatus.VERIFIED, confidence=0.95)
    cand = EntityCandidate(
        id=f"cand_{entity_id}",
        source="google_places",
        name=name,
        website=website,
        category=category,
        city=city,
        state=state,
        cnpj=cnpj,
        extra=extra or {},
    )
    return ResolvedEntity(
        entity_id=entity_id,
        canonical_name=name,
        members=[cand],
        sources=["google_places"],
        field_attributes=attrs,
    )


def _mock_http_client(html: str, *, status_code: int = 200) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(status_code, text=html, headers={"content-type": "text/html"})
        )
    )


def test_four_dimensions_epistemic_rules_and_zero_llm_tokens(tmp_path: Path) -> None:
    index = LocalCNPJIndex(db_path=tmp_path / "cnpj.sqlite3", dataset_version="2026-12", uf_scope="GO")
    index.build_from_records(
        [
            {
                "cnpj": "11.222.333/0001-81",
                "razao_social": "CLINICA SORRISO LTDA",
                "nome_fantasia": "Clínica Sorriso",
                "situacao_cadastral": "ATIVA",
                "porte_cadastral": "ME",
                "capital_social": 50000.0,
                "city": "Catalão",
                "state": "GO",
            }
        ]
    )

    target_url = "https://clinicasorriso.com.br"
    peer_url = "https://odontovida.com.br"
    comp_url = "https://www.reclameaqui.com.br/clinica-sorriso/"

    target = _make_entity(
        "ent_target",
        "Clínica Sorriso",
        website=target_url,
        cnpj="11.222.333/0001-81",
        extra={
            "rating": 3.4,
            "user_rating_count": 48,
            "reviews": [
                {
                    "author_name": "Carlos Souza",
                    "rating": 2,
                    "published_at": "2026-12-01",
                    "text": "Demora muito para responder no WhatsApp e não consigo marcar consulta.",
                },
                {
                    "author_name": "Ana Paula",
                    "rating": 1,
                    "published_at": "2026-11-15",
                    "text": "Falta de retorno constante no atendimento e fila de espera longa.",
                },
                {
                    "author_name": "Pedro Lima",
                    "rating": 2,
                    "published_at": "2026-10-20",
                    "text": "Não tem agendamento online, só por telefone e ninguém responde.",
                },
            ],
            "complementary_urls": {"reclame_aqui": comp_url},
        },
    )
    peer = _make_entity("ent_peer", "Odonto Vida", website=peer_url, extra={"rating": 4.8, "user_rating_count": 120})

    collector = _FakeCollector(
        {
            target_url: CollectedSourceResult(
                source="official_website",
                url=target_url,
                engine_used="httpx_bs4",
                status="ok",
                feature_signals={
                    "professional_site": "verified",
                    "online_booking": "unknown",
                    "automated_support": "unknown",
                    "client_portal": "unknown",
                    "auto_reminders": "unknown",
                    "business_whatsapp": "verified",
                },
            ),
            peer_url: CollectedSourceResult(
                source="official_website",
                url=peer_url,
                engine_used="httpx_bs4",
                status="ok",
                feature_signals={
                    "professional_site": "verified",
                    "online_booking": "verified",
                    "automated_support": "verified",
                    "client_portal": "unknown",
                    "auto_reminders": "verified",
                    "business_whatsapp": "verified",
                },
            ),
            comp_url: CollectedSourceResult(
                source="reclame_aqui",
                url=comp_url,
                engine_used="httpx_bs4",
                status="ok",
                reports=[],
            ),
        }
    )

    http_client = _mock_http_client(
        "<html><head><title>Clínica Sorriso</title></head><body><h1>Clínica Sorriso</h1></body></html>"
    )
    controller = ResearchController(
        web_enricher=WebEnrichmentEngine(http_client=http_client),
        cnpj_service=CNPJIntelligenceService(local_index=index),
        quick_scanner=QuickScanner(http_client=http_client, probe_robots_sitemap=False),
        collector=collector,
    )

    result = controller.investigate(target, peer_entities=[peer], session_id="spb_s4")
    assert result.llm_tokens_used == 0
    assert result.segment_profile == "healthcare_dental"

    # Digital: clean HTML parse NEVER proves absence -> undetected features become "not_detected"
    assert result.digital.feature_signals["professional_site"] == "verified"
    assert result.digital.feature_signals["business_whatsapp"] == "verified"
    assert result.digital.feature_signals["online_booking"] == "not_detected"
    assert result.digital.feature_signals["automated_support"] == "not_detected"
    assert result.digital.feature_signals["auto_reminders"] == "not_detected"
    assert result.digital.not_detected_features_count == 4
    assert result.digital.absent_features_count == 0

    # Economic: annual revenue is always "Não confirmado" until verified (never from capital_social)
    assert result.economic.cnpj == "11.222.333/0001-81"
    assert result.economic.share_capital_brl == 50000.0
    assert result.economic.annual_revenue_status == "unknown"
    assert result.economic.annual_revenue_label == "Não confirmado"
    assert result.economic.financial_capacity_known is True
    assert result.economic.economic_certainty >= 0.6

    # Competitive: separates verified_gaps (absent), probable_gaps (not_detected), and unverified_comparisons (unknown)
    assert result.competitive.competitors_analyzed == 1
    assert result.competitive.verified_gaps == []
    assert "online_booking" in result.competitive.probable_gaps
    assert "automated_support" in result.competitive.probable_gaps
    assert "auto_reminders" in result.competitive.probable_gaps

    # Sufficiency Gate triggered early-stop -> complementary URL skipped!
    assert result.sufficiency.sufficient is True
    assert result.sufficiency.commercial_sufficient is True
    assert result.sufficiency.economic_sufficient is True
    assert len(result.sufficiency.skipped_steps) == 1
    assert all(url != comp_url for _, url in collector.calls)


def test_blocked_site_keeps_features_unknown_and_missing_cnpj_keeps_uncertainty() -> None:
    target_url = "https://bloqueado.com.br"
    peer_url = "https://concorrente.com.br"
    comp_url = "https://www.reclameaqui.com.br/bloqueado/"

    target = _make_entity(
        "ent_blk",
        "Empresa Bloqueada",
        website=target_url,
        extra={"complementary_urls": {"reclame_aqui": comp_url}},
    )
    peer = _make_entity("ent_p2", "Concorrente Forte", website=peer_url)

    collector = _FakeCollector(
        {
            target_url: CollectedSourceResult(
                source="official_website",
                url=target_url,
                engine_used="httpx_bs4",
                status="blocked",
                http_status=403,
            ),
            peer_url: CollectedSourceResult(
                source="official_website",
                url=peer_url,
                engine_used="httpx_bs4",
                status="ok",
                feature_signals={
                    "professional_site": "verified",
                    "online_booking": "verified",
                    "automated_support": "unknown",
                    "client_portal": "unknown",
                    "auto_reminders": "unknown",
                    "business_whatsapp": "unknown",
                },
            ),
            comp_url: CollectedSourceResult(
                source="reclame_aqui",
                url=comp_url,
                engine_used="httpx_bs4",
                status="blocked",
                http_status=403,
            ),
        }
    )

    http_client = _mock_http_client("<html><body>Forbidden</body></html>", status_code=403)
    controller = ResearchController(
        web_enricher=WebEnrichmentEngine(http_client=http_client),
        cnpj_service=CNPJIntelligenceService(),
        quick_scanner=QuickScanner(http_client=http_client, probe_robots_sitemap=False),
        collector=collector,
    )

    res = controller.investigate(target, peer_entities=[peer], session_id="spb_blk")
    # Never classify blocked site features as "absent"
    assert all(state == "unknown" for state in res.digital.feature_signals.values())
    assert "online_booking" not in res.competitive.verified_gaps
    assert "online_booking" in res.competitive.unverified_comparisons

    # Economic uncertainty explicit
    assert res.economic.annual_revenue_label == "Não confirmado"
    assert res.economic.financial_capacity_known is False
    assert res.economic.economic_certainty == 0.0

    # Sufficiency was false -> complementary URL attempted once, blocked fail-closed recorded
    assert ("reclame_aqui", comp_url) in collector.calls
    assert "official_website" in res.customer.sources_blocked
    assert "reclame_aqui" in res.customer.sources_blocked


def test_runtime_emits_intelligence_updated_and_persists_v030(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "oros_s4_rt.sqlite3")
    MigrationRunner(db, list(ALL_MIGRATIONS)).apply_pending()
    repo = SpectorRepository(db)

    html = "<html><head><title>Clínica Alfa</title></head><body><h1>Clínica Alfa</h1></body></html>"
    http_client = _mock_http_client(html)

    def disc_fn(intent, limit, page):
        return [
            EntityCandidate(
                id="c1",
                source="openstreetmap",
                name="Clínica Alfa",
                website="https://clinicaalfa.com.br",
                city="Catalão",
                state="GO",
                category="dentistry",
                extra={
                    "reviews": [
                        {
                            "source": "reclame_aqui",
                            "rating": 1.0,
                            "published_at": "2026-12-01",
                            "text": "Demora para responder no WhatsApp e falta de retorno total.",
                        }
                    ]
                },
            ),
            EntityCandidate(
                id="c2",
                source="openstreetmap",
                name="Clínica Beta",
                website="https://clinicabeta.com.br",
                city="Catalão",
                state="GO",
                category="dentistry",
            ),
        ]

    rt = SpectorBIRuntime(
        discovery_orchestrator=MultiSourceDiscoveryOrchestrator([CallableDiscoveryProvider("openstreetmap", disc_fn)]),
        web_enricher=WebEnrichmentEngine(http_client=http_client),
        quick_scanner=QuickScanner(http_client=http_client, probe_robots_sitemap=False),
        repository=repo,
    )

    session = rt.start_search("dentistas em Catalão", default_city="Catalão", default_state="GO", run_async=False)
    assert session.status == "completed"
    events = [ev["event"] for ev in session.events]
    assert "intelligence.updated" in events

    dossier = next(d for d in session.snapshot()["dossiers"] if d["company_name"] == "Clínica Alfa")
    assert "intelligence" in dossier
    assert "digital_maturity_score" in dossier
    assert "pain_intelligence" in dossier
    assert "competitive_benchmark" in dossier
    assert "economic_profile" in dossier
    assert dossier["economic_profile"]["annual_revenue_label"] == "Não confirmado"

    with db.connect() as conn:
        sess_row = conn.execute(
            "SELECT status, query FROM spector_investigation_session WHERE session_id=?",
            (session.session_id,),
        ).fetchone()
    assert sess_row is not None
    assert sess_row["status"] == "completed"

    benchmarks = repo.list_competitor_benchmarks(dossier["entity_id"], session_id=session.session_id)
    assert len(benchmarks) == 2  # target + 1 peer
    assert sum(1 for b in benchmarks if b["is_target"]) == 1

    clusters = repo.list_pain_clusters(dossier["entity_id"], session_id=session.session_id)
    assert len(clusters) == 1
    assert clusters[0]["pain_key"] == "slow_response_support"


def test_revenue_states_reject_capital_only_and_commercial_sufficiency_independent() -> None:
    http_client = _mock_http_client(
        "<html><head><title>Empresa Teste</title></head><body><h1>Empresa Teste</h1></body></html>"
    )
    controller = ResearchController(
        web_enricher=WebEnrichmentEngine(http_client=http_client),
        cnpj_service=CNPJIntelligenceService(),
        quick_scanner=QuickScanner(http_client=http_client, probe_robots_sitemap=False),
        collector=None,
    )

    # 1. capital_social-only methodology must be rejected -> unknown
    cap_only = _make_entity(
        "ent_cap",
        "Cap Only Co",
        website="https://caponly.com.br",
        extra={
            "annual_revenue": {
                "status": "estimated",
                "methodology": "capital_social * 5",
                "point_estimate_brl": 500000,
                "source": "heuristic",
            },
            "reviews": [
                {
                    "source": "reclame_aqui",
                    "author_name": "Autor A",
                    "rating": 1,
                    "published_at": "2026-12-01",
                    "text": "Demora muito para responder no WhatsApp e ninguém retorna.",
                },
                {
                    "source": "google_places",
                    "author_name": "Autor B",
                    "rating": 2,
                    "published_at": "2026-12-05",
                    "text": "Falta de retorno no atendimento telefônico e fila de espera.",
                },
                {
                    "source": "consumidor_gov",
                    "author_name": "Autor C",
                    "rating": 1,
                    "published_at": "2026-12-09",
                    "text": "Ninguém responde minhas solicitações de orçamento.",
                },
            ],
        },
    )
    r_cap = controller.investigate(cap_only, session_id="spb_cap")
    assert r_cap.economic.annual_revenue_status == "unknown"
    assert r_cap.economic.annual_revenue.point_estimate_brl is None
    assert "capital social" in (r_cap.economic.annual_revenue.notes or "").casefold()
    # Commercial sufficiency works even though economic profile is unknown!
    assert r_cap.sufficiency.economic_sufficient is False
    assert r_cap.sufficiency.commercial_sufficient is True

    # 2. Conflicting revenue sources -> conflicting
    conflict = _make_entity(
        "ent_conf",
        "Conflict Co",
        website="https://conflict.com.br",
        extra={
            "annual_revenue": [
                {
                    "status": "verified",
                    "source": "balanco_publico",
                    "period": "2025",
                    "methodology": "DRE auditada",
                    "point_estimate_brl": 1000000,
                },
                {
                    "status": "estimated",
                    "source": "pesquisa_setor",
                    "period": "2025",
                    "methodology": "faixa CNAE e funcionarios",
                    "point_estimate_brl": 3000000,
                },
            ]
        },
    )
    r_conf = controller.investigate(conflict, session_id="spb_conf")
    assert r_conf.economic.annual_revenue_status == "conflicting"
    assert r_conf.economic.annual_revenue_label == "Conflitante"
