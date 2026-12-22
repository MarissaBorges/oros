"""S5 tests for deterministic PainIntelligenceEngine, EvidenceValidator, and ToS-safe v030 persistence."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.business.pain_intelligence import (
    PLATFORM_BIAS_WEIGHTS,
    EvidenceValidator,
    PainCluster,
    PainIntelligenceEngine,
    PainIntelligenceReport,
)
from backend.spector.collectors.schemas import CollectedReport
from backend.spector.repository import SpectorRepository

_REF_NOW = datetime(2026, 12, 21, 12, 0, 0, tzinfo=timezone.utc)


def test_exact_and_near_dedup_without_merging_distinct_complaints() -> None:
    engine = PainIntelligenceEngine()
    reports = [
        CollectedReport(
            source="google_places",
            rating=2.0,
            published_at="2026-12-10",
            text="Demora muito para responder no WhatsApp e nunca retornam meu contato.",
            is_negative=True,
        ),
        # Exact duplicate on Reclame Aqui
        CollectedReport(
            source="reclame_aqui",
            rating=1.0,
            published_at="2026-12-11",
            text="Demora muito para responder no WhatsApp e nunca retornam meu contato.",
            is_negative=True,
        ),
        # Near duplicate (same words reordered / minor tweak, >= 88% token_sort_ratio)
        CollectedReport(
            source="consumidor_gov",
            rating=2.0,
            published_at="2026-12-12",
            text="No WhatsApp demora muito para responder e nunca retornam meu contato!",
            is_negative=True,
        ),
        # Distinct complaint sharing "demora" / "whatsapp" but clearly different issue
        CollectedReport(
            source="google_places",
            rating=2.0,
            published_at="2026-12-15",
            text="Tentei remarcar minha consulta e não há agendamento online, só por telefone.",
            is_negative=True,
        ),
    ]

    result = engine.analyze("ent_1", reports, reference_now=_REF_NOW)
    assert result.total_reports_analyzed == 4
    assert result.unique_reports_count == 2
    assert result.duplicates_removed == 2
    assert result.negative_reports_count == 2

    # Canonical duplicate is kept from highest reliability source (google_places)
    dups = [r for r in result.reports if r.is_duplicate]
    assert len(dups) == 2
    assert all(d.duplicate_of_id is not None for d in dups)
    dup_groups = {r.dedup_group_id for r in result.reports}
    assert len(dup_groups) == 2


def test_author_name_pii_is_never_stored_or_exposed() -> None:
    engine = PainIntelligenceEngine()
    raw_name = "Maria Oliveira Silva"
    result = engine.analyze(
        "ent_pii",
        [
            {
                "source": "google_places",
                "author_name": raw_name,
                "rating": 1,
                "relative_publish_time": "há 2 semanas",
                "text": "Demora enorme no WhatsApp, ninguém responde o cliente.",
            }
        ],
        reference_now=_REF_NOW,
    )
    assert len(result.reports) == 1
    rep = result.reports[0]
    # PII minimization: neither raw author_name nor persistent pseudonymous author_hash is exposed
    assert rep.author_hash is None
    assert raw_name not in rep.model_dump_json()
    assert rep.published_at == "2026-12-07"


def test_independent_similar_reports_from_distinct_authors_not_merged() -> None:
    engine = PainIntelligenceEngine()
    result = engine.analyze(
        "ent_indep",
        [
            {
                "source": "google_places",
                "author_name": "Cliente Um",
                "rating": 1,
                "published_at": "2026-11-01",
                "text": "Demora muito para responder no WhatsApp e não recebo retorno do agendamento.",
            },
            {
                "source": "google_places",
                "author_name": "Cliente Dois",
                "rating": 1,
                "published_at": "2026-12-10",
                "text": "Demora muito para responder no WhatsApp e não recebo retorno do agendamento.",
            },
            {
                "source": "reclame_aqui",
                "author_name": "Cliente Três",
                "rating": 2,
                "published_at": "2026-12-12",
                "text": "Demora demais para responder no WhatsApp e fico sem retorno do agendamento.",
            },
        ],
        reference_now=_REF_NOW,
    )
    # Independent authors/dates must remain distinct reports, not collapsed as duplicates
    assert result.total_reports_analyzed == 3
    assert result.unique_reports_count == 3
    assert result.duplicates_removed == 0


def test_platform_bias_caps_and_single_report_cap() -> None:
    assert PLATFORM_BIAS_WEIGHTS["reclame_aqui"] < PLATFORM_BIAS_WEIGHTS["google_places"]
    assert PLATFORM_BIAS_WEIGHTS["consumidor_gov"] < PLATFORM_BIAS_WEIGHTS["google_places"]

    engine = PainIntelligenceEngine()
    # Single report on Reclame Aqui -> capped at 40.0 (single report rule)
    single_res = engine.analyze(
        "ent_single",
        [
            CollectedReport(
                source="reclame_aqui",
                rating=1.0,
                published_at="2026-12-18",
                text="Ninguém responde no WhatsApp, falta de retorno absurdo.",
                is_negative=True,
                resolved_by_company=False,
            )
        ],
        reference_now=_REF_NOW,
    )
    assert single_res.pains_identified_count == 1
    c_single = single_res.clusters[0]
    assert c_single.pain_key == "slow_response_support"
    assert c_single.confidence_score <= 40.0
    assert c_single.resolution_status == "unresolved"
    assert any("40.0" in w for w in single_res.validation_warnings)

    # Multiple reports ONLY on Reclame Aqui -> capped at 55.0 (uncorroborated biased platform)
    multi_biased = engine.analyze(
        "ent_biased",
        [
            CollectedReport(
                source="reclame_aqui",
                author_hash="a1",
                rating=1.0,
                published_at="2026-10-05",
                text="Demora absurda no atendimento, nunca responde no WhatsApp.",
                is_negative=True,
            ),
            CollectedReport(
                source="reclame_aqui",
                author_hash="a2",
                rating=1.0,
                published_at="2026-11-10",
                text="Tive problema sério pois falta de retorno no telefone principal.",
                is_negative=True,
            ),
            CollectedReport(
                source="reclame_aqui",
                author_hash="a3",
                rating=1.0,
                published_at="2026-12-12",
                text="Mais uma vez sem retorno algum na fila de espera da empresa.",
                is_negative=True,
            ),
        ],
        reference_now=_REF_NOW,
    )
    c_biased = next(c for c in multi_biased.clusters if c.pain_key == "slow_response_support")
    assert c_biased.confidence_score <= 55.0
    assert any("55.0" in w for w in multi_biased.validation_warnings)


def test_corroboration_lifts_confidence_across_multiple_sources() -> None:
    engine = PainIntelligenceEngine()
    res = engine.analyze(
        "ent_corrob",
        [
            CollectedReport(
                source="google_places",
                author_hash="u1",
                rating=2.0,
                published_at="2026-10-01",
                text="Demora muito para atender e ninguém responde no WhatsApp.",
                is_negative=True,
            ),
            CollectedReport(
                source="reclame_aqui",
                author_hash="u2",
                rating=1.0,
                published_at="2026-11-12",
                text="Falta de retorno constante e fila de espera interminável no canal.",
                is_negative=True,
            ),
            CollectedReport(
                source="consumidor_gov",
                author_hash="u3",
                rating=1.0,
                published_at="2026-12-19",
                text="Solicitei ajuda mas não atende nunca, sem retorno por dias.",
                is_negative=True,
            ),
        ],
        reference_now=_REF_NOW,
    )
    c = next(c for c in res.clusters if c.pain_key == "slow_response_support")
    assert c.corroboration_score == 95.0
    assert c.temporal_recurrence_score == 90.0
    assert c.recency_score == 95.0
    assert c.confidence_score > 70.0


def test_missing_dates_use_neutral_recency_and_resolved_discounts_confidence() -> None:
    engine = PainIntelligenceEngine()
    res = engine.analyze(
        "ent_res",
        [
            CollectedReport(
                source="google_places",
                author_hash="a1",
                rating=2.0,
                published_at=None,
                text="Demorou para responder sobre meu agendamento na semana passada.",
                is_negative=True,
                resolved_by_company=True,
            ),
            CollectedReport(
                source="reclame_aqui",
                author_hash="a2",
                rating=1.0,
                published_at=None,
                text="Não consegui marcar horário nem receber retorno no WhatsApp.",
                is_negative=True,
                resolved_by_company=True,
            ),
        ],
        reference_now=_REF_NOW,
    )
    c_resolved = next(c for c in res.clusters if c.pain_key == "slow_response_support")
    assert c_resolved.recency_score == 50.0
    assert c_resolved.resolution_status == "resolved"
    assert any("resolved" in w for w in res.validation_warnings)

    # Mixed resolution flags -> partially_resolved
    mixed = engine.analyze(
        "ent_mix",
        [
            CollectedReport(
                source="google_places",
                rating=2.0,
                text="Demorou para responder e fiquei sem retorno do atendimento.",
                is_negative=True,
                resolved_by_company=True,
            ),
            CollectedReport(
                source="reclame_aqui",
                rating=1.0,
                text="Continuo na fila de espera e ninguém responde minha mensagem.",
                is_negative=True,
                resolved_by_company=False,
            ),
        ],
        reference_now=_REF_NOW,
    )
    assert mixed.clusters[0].resolution_status == "partially_resolved"

    # Validator strips dangling evidence IDs and drops empty clusters
    validator = EvidenceValidator()
    tampered = PainIntelligenceReport(
        company_id="ent_t",
        reports=res.reports,
        clusters=[
            PainCluster(
                company_id="ent_t",
                pain_key="ghost_pain",
                title="Ghost",
                category="test",
                evidence_ids=["spr_does_not_exist"],
                confidence_score=99.0,
                tech_feasibility_score=10.0,
                solvable_by_portfolio=True,
            )
        ],
    )
    cleaned = validator.validate(tampered)
    assert cleaned.clusters == []
    assert cleaned.pains_identified_count == 0


def test_out_of_portfolio_classification_and_custom_portfolio_filter() -> None:
    engine = PainIntelligenceEngine()
    reports = [
        CollectedReport(
            source="google_places",
            rating=1.0,
            text="Atendente muito mal educado e comida fria na mesa.",
            is_negative=True,
        ),
        CollectedReport(
            source="google_places",
            rating=2.0,
            text="Achei tudo caro demais, preço abusivo pelo serviço.",
            is_negative=True,
        ),
        CollectedReport(
            source="google_places",
            rating=2.0,
            text="Estacionamento horrível e banheiro sujo demais.",
            is_negative=True,
        ),
        CollectedReport(
            source="google_places",
            rating=2.0,
            text="Não consigo fazer agendamento online, só por telefone.",
            is_negative=True,
        ),
    ]
    default_res = engine.analyze("ent_oop", reports, reference_now=_REF_NOW)
    by_key = {c.pain_key: c for c in default_res.clusters}
    assert by_key["no_online_booking"].solvable_by_portfolio is True
    for oop_key in ("service_quality_human", "pricing_complaint", "physical_infrastructure"):
        assert by_key[oop_key].solvable_by_portfolio is False
        assert by_key[oop_key].out_of_portfolio_reason

    # Custom portfolio restricts solvable keys explicitly
    custom_res = engine.analyze(
        "ent_oop",
        reports,
        portfolio_pain_keys={"slow_response_support"},
        reference_now=_REF_NOW,
    )
    custom_by_key = {c.pain_key: c for c in custom_res.clusters}
    assert custom_by_key["no_online_booking"].solvable_by_portfolio is False


def test_v030_persistence_is_tos_safe_for_google_places_reviews(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "spector_s5.sqlite3")
    MigrationRunner(db, list(ALL_MIGRATIONS)).apply_pending()
    repo = SpectorRepository(db)

    engine = PainIntelligenceEngine()
    report = engine.analyze(
        "comp_tos",
        [
            CollectedReport(
                source="google_places",
                rating=1.0,
                published_at="2026-12-10",
                text="GOOGLE_RAW_TEXT_MUST_NOT_PERSIST demora no WhatsApp e sem retorno.",
                is_negative=True,
            ),
            CollectedReport(
                source="reclame_aqui",
                rating=1.0,
                published_at="2026-12-11",
                text="RECLAME_AQUI_PERSISTABLE falta de retorno e ninguém responde.",
                is_negative=True,
            ),
        ],
        session_id="spb_tos",
        reference_now=_REF_NOW,
    )

    repo.save_pain_intelligence("comp_tos", "spb_tos", report)
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT source, raw_text_excerpt, author_hash FROM spector_pain_report WHERE company_id='comp_tos'"
        ).fetchall()
    persisted_sources = {r["source"] for r in rows}
    assert "google_places" not in persisted_sources
    assert "reclame_aqui" in persisted_sources
    assert all("GOOGLE_RAW_TEXT_MUST_NOT_PERSIST" not in r["raw_text_excerpt"] for r in rows)
    assert all(r["author_hash"] is None for r in rows)

    clusters = repo.list_pain_clusters("comp_tos", session_id="spb_tos")
    assert len(clusters) == 1
    assert clusters[0]["pain_key"] == "slow_response_support"
    assert clusters[0]["sources"] == {"google_places": 1, "reclame_aqui": 1}


def test_semantic_precision_regressions_and_real_reclame_aqui_excerpts() -> None:
    from backend.spector.business.pain_intelligence import classify_pain_text

    # 1. Cancelamento de entrega -> logistics, NEVER scheduling
    assert classify_pain_text("Houve cancelamento de entrega do meu pedido sem aviso.") == [
        "poor_communication_followup",
        "order_delivery_tracking",
    ]
    assert "no_online_booking" not in classify_pain_text("Cancelamento da entrega na data prometida.")

    # 2. Cancelamento de consulta -> scheduling, NEVER logistics
    assert classify_pain_text("Tive problema no cancelamento de consulta e não consigo remarcar horário.") == [
        "no_online_booking"
    ]

    # 3. Atraso de pedido vs atraso de atendimento
    assert classify_pain_text("Meu pedido atrasou 10 dias e a transportadora não entrega.") == [
        "order_delivery_tracking"
    ]
    assert classify_pain_text("Demora no atendimento pelo WhatsApp, esperei horas sem resposta.") == [
        "slow_response_support"
    ]

    # 4. Reembolso separated from payment/billing friction, not forced into portfolio
    assert classify_pain_text("Aguardando reembolso há 15 dias, retêm meu dinheiro indevidamente.") == [
        "refund_reimbursement_dispute"
    ]
    assert classify_pain_text("Paguei no Pix e o pedido atrasou 5 dias.") == ["order_delivery_tracking"]
    assert classify_pain_text("Cobrança duplicada no boleto e erro no pagamento.") == [
        "billing_payment_friction"
    ]

    # 5. Entrega agendada must NOT trigger no_online_booking
    assert "no_online_booking" not in classify_pain_text("A entrega agendada do produto não chegou no prazo.")
    assert "no_online_booking" in classify_pain_text(
        "Não consigo fazer agendamento online na clínica.",
        business_segment="healthcare_dental",
    )

    # 6. Multi-category grounded classification
    multi = classify_pain_text(
        "Meu pedido atrasou 10 dias, ninguém responde no suporte e retêm meu dinheiro sem reembolso."
    )
    assert set(multi) == {
        "slow_response_support",
        "order_delivery_tracking",
        "refund_reimbursement_dispute",
    }

    # 7. Insufficient context stays unclassified (unknown), never guessed
    engine = PainIntelligenceEngine()
    unclassified = engine.analyze(
        "ent_unknown",
        [
            CollectedReport(source="reclame_aqui", rating=1.0, text="Experiência horrível, péssima empresa, nunca mais volto.", is_negative=True),
            CollectedReport(source="google_places", rating=2.0, text="Deu tudo errado hoje, muito decepcionado.", is_negative=True),
        ],
        reference_now=_REF_NOW,
    )
    assert unclassified.clusters == []
    assert unclassified.unclassified_reports_count == 2
    assert len(unclassified.unclassified_evidence_ids) == 2

    # 8. Real Reclame Aqui excerpts from P1 (no new HTTP calls)
    real_reports = [
        CollectedReport(
            source="reclame_aqui",
            text="Mercado Livre não entrega minha tinta e retém meu dinheiro indevidamente — No dia 15/12, realizei uma compra de 25 itens pelo Mercado Livre",
        ),
        CollectedReport(
            source="reclame_aqui",
            text="Não recebi meu kit de bermudas e caixa de som na data prometida — Realizei uma compra de um kit de bermudas e uma caixa de som infantil",
        ),
        CollectedReport(
            source="reclame_aqui",
            text="Mercado Livre atrasa entrega de celular Samsung Galaxy A37 5G e quer que eu cancele — Comprei um Samsung Galaxy A37 5G",
        ),
        CollectedReport(
            source="reclame_aqui",
            text="Quero o código para devolver um perfume que minha esposa não gostou — Fiz a compra de um perfume, minha esposa nao gostou, pedi o codigo para devolver",
        ),
        CollectedReport(
            source="reclame_aqui",
            text="Entregador do Mercado Livre entregou meu produto para um vizinho e não tentou me contatar — Entregadores do Mercado Livre deixam produtos com vizinhos",
        ),
        CollectedReport(
            source="reclame_aqui",
            text="Não consigo devolver produto que não corresponde ao prometido e IA não resolve — Realizei a compra do produto referente ao pedido *****",
        ),
    ]
    real_res = engine.analyze("probe-ml-real", real_reports, reference_now=_REF_NOW)
    keys = {c.pain_key: c for c in real_res.clusters}
    assert "no_online_booking" not in keys, "Delivery/order/return complaints must NEVER trigger no_online_booking"
    assert "order_delivery_tracking" in keys
    assert "refund_reimbursement_dispute" in keys
    assert keys["refund_reimbursement_dispute"].solvable_by_portfolio is False
    assert "post_sales_returns_cancellation" in keys
    assert keys["post_sales_returns_cancellation"].solvable_by_portfolio is False
    assert "slow_response_support" in keys
    # Platform-bias cap still strictly enforced on Reclame Aqui-only clusters
    assert all(c.confidence_score <= 55.0 for c in real_res.clusters)
