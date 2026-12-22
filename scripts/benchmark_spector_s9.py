#!/usr/bin/env python3
"""SPECTOR S9 Benchmark & Financial Preflight runner (offline_simulated | live).

- `--mode live`: strictly validates Zero-Cost financial preflight on data/database/oros.sqlite3.
  Exits with code 2 (zero external calls) if any guardrail blocks real requests.
- `--mode offline_simulated`: runs an exploratory 15-company Catalão-GO benchmark across 5 segments
  through the full deterministic pipeline (Research -> Pain -> Opportunity -> Pricing -> v030 SQLite).
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import tempfile
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from backend.config.schema import GooglePlacesConfig  # noqa: E402
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase  # noqa: E402
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS  # noqa: E402
from backend.intelligence.credentials.manager import CredentialManager  # noqa: E402
from backend.spector.billing.google_places.policies import CatalogExpiredError, SKUCatalog  # noqa: E402
from backend.spector.business.discovery import CallableDiscoveryProvider, MultiSourceDiscoveryOrchestrator  # noqa: E402
from backend.spector.business.enrichment_engine import WebEnrichmentEngine  # noqa: E402
from backend.spector.business.entity_resolution import EntityCandidate  # noqa: E402
from backend.spector.business.pricing_engine import CommercialPricingConfig  # noqa: E402
from backend.spector.business.research_controller import ResearchController  # noqa: E402
from backend.spector.collectors.schemas import CollectedSourceResult, CollectionBudget  # noqa: E402
from backend.spector.digital.quick_scan import QuickScanner  # noqa: E402
from backend.spector.providers.cnpj_local import CNPJIntelligenceService, LocalCNPJIndex  # noqa: E402
from backend.spector.repository import SpectorRepository  # noqa: E402
from backend.spector.runtime import SpectorBIRuntime, sanitize_dossier_for_client  # noqa: E402


def _make_cnpj(base8: str, branch4: str = "0001") -> str:
    body12 = f"{base8:0>8}{branch4:0>4}"
    w1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    s1 = sum(int(d) * w for d, w in zip(body12, w1)) % 11
    d1 = 0 if s1 < 2 else 11 - s1
    body13 = f"{body12}{d1}"
    w2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    s2 = sum(int(d) * w for d, w in zip(body13, w2)) % 11
    d2 = 0 if s2 < 2 else 11 - s2
    raw = f"{body13}{d2}"
    return f"{raw[:2]}.{raw[2:5]}.{raw[5:8]}/{raw[8:12]}-{raw[12:]}"


def run_financial_preflight(db_path: Path) -> dict[str, Any]:
    """Read-only Zero-Cost preflight checking real credentials, overrides, and SKU catalog."""
    reasons: list[str] = []
    checks: dict[str, Any] = {
        "db_exists": db_path.exists(),
        "credential_active": False,
        "gp_enabled": False,
        "licensing_authorized": False,
        "billing_mode": "unknown",
        "allow_paid_overage": None,
        "billing_account_ref": "unknown",
        "catalog_valid": False,
    }
    if not db_path.exists():
        reasons.append("database_missing")
        return {"approved": False, "checks": checks, "block_reasons": reasons}

    db = SQLiteDatabase(db_path)
    try:
        creds = CredentialManager(db)
        # Check presence only; NEVER log or return the key value!
        has_key = bool(creds.active_key_for_provider("google_places"))
        checks["credential_active"] = has_key
        if not has_key:
            reasons.append("google_places_credential_missing_or_inactive")
    except Exception as exc:
        reasons.append(f"credential_check_error:{type(exc).__name__}")

    overrides: dict[str, Any] = {}
    with sqlite3.connect(str(db_path)) as conn:
        for k, v in conn.execute("SELECT key, value_json FROM config_overrides WHERE key LIKE 'spector.google_places%'"):
            try:
                overrides[k] = json.loads(v)
            except Exception:
                overrides[k] = v

    defaults = GooglePlacesConfig()
    checks["gp_enabled"] = bool(overrides.get("spector.google_places.enabled", defaults.enabled))
    checks["licensing_authorized"] = bool(
        overrides.get("spector.google_places.licensing_authorized", defaults.licensing_authorized)
    )
    checks["billing_mode"] = str(overrides.get("spector.google_places.billing.mode", defaults.billing.mode))
    checks["allow_paid_overage"] = bool(
        overrides.get("spector.google_places.billing.allow_paid_overage", defaults.billing.allow_paid_overage)
    )
    checks["billing_account_ref"] = str(
        overrides.get("spector.google_places.billing_account_ref", defaults.billing_account_ref)
    )

    if not checks["gp_enabled"]:
        reasons.append("google_places_disabled")
    if not checks["licensing_authorized"]:
        reasons.append("google_places_licensing_not_authorized")
    if checks["billing_mode"] != "zero_cost":
        reasons.append(f"billing_mode_not_zero_cost:{checks['billing_mode']}")
    if checks["allow_paid_overage"]:
        reasons.append("paid_overage_forbidden")
    if checks["billing_account_ref"] == "default-zero-cost":
        reasons.append("shared_gcp_billing_account_usage_unverified")

    try:
        SKUCatalog.load().validate_freshness_and_limits()
        checks["catalog_valid"] = True
    except CatalogExpiredError as exc:
        reasons.append(f"catalog_invalid:{exc}")

    return {"approved": len(reasons) == 0, "checks": checks, "block_reasons": reasons}


def _catalao_dataset() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """15 exploratory simulated Catalão-GO cases across 5 segments (3 per segment)."""
    companies = [
        # 1. Clínicas e saúde (3)
        {"id": "c01", "seg": "Clínicas e saúde", "cat": "dentistry", "name": "Clínica Sorriso Catalão", "site": "https://sorrisocatalao.example", "site_mode": "weak", "cnpj": _make_cnpj("10000001"), "size": "ME", "capital": 80000.0, "revenue": {"status": "estimated", "source": "pesquisa_setor", "period": "2025", "methodology": "CNAE e equipe", "point_estimate_brl": 900000}, "reviews": [
            {"source": "google_places", "author_name": "A1", "rating": 2.0, "published_at": "2026-12-01", "text": "Demora muito para responder no WhatsApp e falta de retorno."},
            {"source": "reclame_aqui", "author_name": "A2", "rating": 1.0, "published_at": "2026-11-18", "text": "Não tem agendamento online, só por telefone e ninguém responde."},
            {"source": "consumidor_gov", "author_name": "A3", "rating": 2.0, "published_at": "2026-10-14", "text": "Demora absurda no atendimento e fila de espera longa."},
        ]},
        {"id": "c02", "seg": "Clínicas e saúde", "cat": "healthcare", "name": "Centro Médico Goiano", "site": "https://centromedico.example", "site_mode": "strong", "cnpj": _make_cnpj("10000002"), "size": "EPP", "capital": 300000.0, "revenue": {"status": "verified", "source": "balanco_publico", "period": "2025", "methodology": "DRE", "point_estimate_brl": 3200000}, "reviews": []},
        {"id": "c03", "seg": "Clínicas e saúde", "cat": "beauty", "name": "Estética Bela Vida", "site": "https://belavida.example", "site_mode": "blocked", "cnpj": None, "size": None, "capital": None, "revenue": None, "reviews": [
            {"source": "reclame_aqui", "author_name": "B1", "rating": 1.0, "published_at": "2026-12-05", "text": "Atendente muito mal educado e preço abusivo, caro demais."},
        ]},
        # 2. Comércio varejista (3)
        {"id": "c04", "seg": "Comércio varejista", "cat": "retail", "name": "Varejo Central GO", "site": "https://varejocentral.example", "site_mode": "spa", "cnpj": _make_cnpj("10000004"), "size": "EPP", "capital": 250000.0, "revenue": {"status": "estimated", "source": "capital_heuristic", "methodology": "capital_social * 4", "point_estimate_brl": 1000000}, "reviews": [
            {"source": "reclame_aqui", "author_name": "C1", "rating": 1.0, "published_at": "2026-12-02", "text": "Atraso na entrega e falta de rastreamento do pedido."},
            {"source": "google_places", "author_name": "C2", "rating": 2.0, "published_at": "2026-11-20", "text": "Não recebo status do pedido e ninguém responde no WhatsApp."},
            {"source": "consumidor_gov", "author_name": "C3", "rating": 1.0, "published_at": "2026-10-12", "text": "Erro no pagamento e cobrança duplicada no boleto."},
        ]},
        {"id": "c05", "seg": "Comércio varejista", "cat": "retail", "name": "Casa Moderna Catalão", "site": "https://casamoderna.example", "site_mode": "strong", "cnpj": _make_cnpj("10000005"), "size": "EPP", "capital": 400000.0, "revenue": None, "reviews": []},
        {"id": "c06", "seg": "Comércio varejista", "cat": "retail", "name": "Loja Popular Sudeste", "site": "https://lojapopular.example", "site_mode": "weak", "cnpj": None, "size": None, "capital": None, "revenue": None, "reviews": [
            {"source": "google_places", "author_name": "C4", "rating": 2.0, "published_at": "2026-12-09", "text": "Estacionamento apertado demais e espaço sujo."},
        ]},
        # 3. Alimentação (3)
        {"id": "c07", "seg": "Alimentação", "cat": "food_service", "name": "Restaurante Sabor do Cerrado", "site": "https://sabordocerrado.example", "site_mode": "weak", "cnpj": _make_cnpj("10000007"), "size": "ME", "capital": 60000.0, "revenue": None, "reviews": [
            {"source": "google_places", "author_name": "D1", "rating": 2.0, "published_at": "2026-12-04", "text": "Comida fria na mesa e atraso na entrega do pedido."},
            {"source": "reclame_aqui", "author_name": "D2", "rating": 1.0, "published_at": "2026-11-28", "text": "Demora muito para responder no WhatsApp sobre pedidos."},
            {"source": "google_places", "author_name": "D3", "rating": 2.0, "published_at": "2026-10-30", "text": "Falta de rastreamento e não consigo acompanhar pedido."},
        ]},
        {"id": "c08", "seg": "Alimentação", "cat": "food_service", "name": "Bistrô Avenida", "site": "https://bistroavenida.example", "site_mode": "strong", "cnpj": _make_cnpj("10000008"), "size": "EPP", "capital": 150000.0, "revenue": [{"status": "verified", "source": "dre", "period": "2025", "methodology": "DRE", "point_estimate_brl": 1200000}, {"status": "estimated", "source": "setor", "period": "2025", "methodology": "CNAE", "point_estimate_brl": 3200000}], "reviews": []},
        {"id": "c09", "seg": "Alimentação", "cat": "food_service", "name": "Padaria Estação", "site": "https://padariaestacao.example", "site_mode": "spa", "cnpj": None, "size": None, "capital": None, "revenue": None, "reviews": [
            {"source": "google_places", "author_name": "D4", "rating": 2.0, "published_at": "2026-12-08", "text": "Esqueceram meu pedido e não avisaram sobre o atraso."},
            {"source": "reclame_aqui", "author_name": "D5", "rating": 2.0, "published_at": "2026-12-09", "text": "Falta de confirmação e atendimento desorganizado."},
            {"source": "consumidor_gov", "author_name": "D6", "rating": 1.0, "published_at": "2026-12-10", "text": "Sem retorno no WhatsApp sobre encomenda."},
        ]},
        # 4. Serviços profissionais (3)
        {"id": "c10", "seg": "Serviços profissionais", "cat": "accounting", "name": "Contabilidade Triângulo", "site": "https://conttriangulo.example", "site_mode": "strong", "cnpj": _make_cnpj("10000010"), "size": "EPP", "capital": 120000.0, "revenue": None, "reviews": []},
        {"id": "c11", "seg": "Serviços profissionais", "cat": "legal", "name": "Advocacia Rocha & Dias", "site": "https://rochadias.example", "site_mode": "weak", "cnpj": _make_cnpj("10000011"), "size": "ME", "capital": 50000.0, "revenue": None, "reviews": [
            {"source": "google_places", "author_name": "E1", "rating": 2.0, "published_at": "2026-12-01", "text": "Falta de retorno constante e demora para responder no WhatsApp."},
            {"source": "reclame_aqui", "author_name": "E2", "rating": 2.0, "published_at": "2026-11-12", "text": "Dificuldade para marcar horário e remarcar consulta."},
            {"source": "consumidor_gov", "author_name": "E3", "rating": 1.0, "published_at": "2026-10-15", "text": "Ninguém responde sobre o andamento do serviço."},
        ]},
        {"id": "c12", "seg": "Serviços profissionais", "cat": "architecture_design", "name": "Atelier Rosa Arquitetura", "site": "https://atelierrosa.example", "site_mode": "strong", "cnpj": _make_cnpj("10000012"), "size": "ME", "capital": 40000.0, "revenue": None, "reviews": []},
        # 5. Prestadores de serviços locais (3)
        {"id": "c13", "seg": "Prestadores de serviços locais", "cat": "engineering", "name": "ClimaFrio Manutenção", "site": "https://climafrio.example", "site_mode": "weak", "cnpj": None, "size": None, "capital": None, "revenue": None, "reviews": [
            {"source": "google_places", "author_name": "F1", "rating": 1.0, "published_at": "2026-12-06", "text": "Demora no orçamento e cobrança errada no PIX."},
            {"source": "reclame_aqui", "author_name": "F2", "rating": 1.0, "published_at": "2026-11-29", "text": "Esqueceram de confirmar o agendamento e sem lembrete."},
            {"source": "google_places", "author_name": "F3", "rating": 2.0, "published_at": "2026-10-22", "text": "Falta de retorno no WhatsApp após solicitar visita."},
        ]},
        {"id": "c14", "seg": "Prestadores de serviços locais", "cat": "fitness", "name": "Studio Movimento Fit", "site": "https://movimentofit.example", "site_mode": "spa", "cnpj": _make_cnpj("10000014"), "size": "ME", "capital": 70000.0, "revenue": None, "reviews": [
            {"source": "google_places", "author_name": "F4", "rating": 2.0, "published_at": "2026-12-03", "text": "Não consigo agendar horário online, só por telefone."},
        ]},
        {"id": "c15", "seg": "Prestadores de serviços locais", "cat": "retail", "name": "AutoTech Catalão", "site": "https://autotech.example", "site_mode": "blocked", "cnpj": _make_cnpj("10000015"), "size": "ME", "capital": 90000.0, "revenue": None, "reviews": []},
    ]
    cnpj_records = [
        {
            "cnpj": c["cnpj"],
            "razao_social": f"{c['name'].upper()} LTDA",
            "nome_fantasia": c["name"],
            "situacao_cadastral": "ATIVA",
            "porte_cadastral": c["size"] or "ME",
            "capital_social": c["capital"],
            "city": "Catalão",
            "state": "GO",
        }
        for c in companies
        if c["cnpj"]
    ]
    return companies, cnpj_records


class _SimCollector:
    def __init__(self, site_modes: dict[str, str]) -> None:
        self.site_modes = site_modes
        self.browser_use_calls = 0
        self.httpx_calls = 0

    def collect_url(self, url: str, *, source: str = "official_website", budget: CollectionBudget | None = None) -> CollectedSourceResult:
        mode = self.site_modes.get(url, "weak")
        if mode == "blocked":
            self.httpx_calls += 1
            return CollectedSourceResult(source=source, url=url, engine_used="httpx_bs4", status="blocked", http_status=403)
        if mode == "spa":
            self.browser_use_calls += 1
            return CollectedSourceResult(
                source=source,
                url=url,
                engine_used="browser_use_deterministic",
                status="ok",
                feature_signals={"professional_site": "verified", "business_whatsapp": "verified"},
            )
        self.httpx_calls += 1
        if mode == "strong":
            return CollectedSourceResult(
                source=source,
                url=url,
                engine_used="httpx_bs4",
                status="ok",
                feature_signals={
                    "professional_site": "verified",
                    "online_booking": "verified",
                    "automated_support": "verified",
                    "client_portal": "verified",
                    "auto_reminders": "verified",
                    "business_whatsapp": "verified",
                },
            )
        return CollectedSourceResult(
            source=source,
            url=url,
            engine_used="httpx_bs4",
            status="ok",
            feature_signals={"professional_site": "verified"},
        )


def run_offline_benchmark(output_path: Path, preflight: dict[str, Any]) -> dict[str, Any]:
    companies, cnpj_records = _catalao_dataset()
    site_modes = {c["site"]: c["site_mode"] for c in companies}
    by_url = {c["site"]: c for c in companies}
    collector = _SimCollector(site_modes)

    def http_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        rec = by_url.get(url)
        if rec and rec["site_mode"] == "blocked":
            return httpx.Response(403, text="<html><body>Forbidden</body></html>")
        if rec and rec["site_mode"] == "strong":
            return httpx.Response(
                200,
                text=(
                    f"<html><head><title>{rec['name']}</title>"
                    "<meta name='description' content='Descrição completa do serviço em Catalão'>"
                    "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                    "<link rel='canonical' href='" + url + "'>"
                    "</head><body><h1>" + rec["name"] + "</h1>"
                    "<form><input name='email'></form><a href='https://wa.me/556499999999'>WhatsApp</a>"
                    "<a href='https://instagram.com/empresa'>Instagram</a></body></html>"
                ),
                headers={"content-type": "text/html"},
            )
        name = rec["name"] if rec else "Empresa"
        return httpx.Response(200, text=f"<html><head><title>{name}</title></head><body><h1>{name}</h1></body></html>")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        db = SQLiteDatabase(tmp / "s9_bench.sqlite3")
        MigrationRunner(db, list(ALL_MIGRATIONS)).apply_pending()
        repo = SpectorRepository(db)
        cnpj_idx = LocalCNPJIndex(db_path=tmp / "cnpj.sqlite3", dataset_version="s9-sim", uf_scope="GO")
        cnpj_idx.build_from_records(cnpj_records)

        client = httpx.Client(transport=httpx.MockTransport(http_handler))
        web_enricher = WebEnrichmentEngine(http_client=client)
        cnpj_svc = CNPJIntelligenceService(local_index=cnpj_idx)
        quick = QuickScanner(http_client=client, probe_robots_sitemap=False)
        controller = ResearchController(
            web_enricher=web_enricher,
            cnpj_service=cnpj_svc,
            quick_scanner=quick,
            collector=collector,
        )

        def disc_fn(intent, limit, page):
            return [
                EntityCandidate(
                    id=c["id"],
                    source="google_places",
                    name=c["name"],
                    website=c["site"],
                    city="Catalão",
                    state="GO",
                    category=c["cat"],
                    cnpj=c["cnpj"],
                    extra={
                        "rating": 3.5 if c["reviews"] else 4.8,
                        "user_rating_count": len(c["reviews"]) * 12 + 5,
                        "reviews": c["reviews"],
                        **({"annual_revenue": c["revenue"]} if c["revenue"] is not None else {}),
                    },
                )
                for c in companies
            ]

        rt = SpectorBIRuntime(
            discovery_orchestrator=MultiSourceDiscoveryOrchestrator([CallableDiscoveryProvider("google_places", disc_fn)]),
            web_enricher=web_enricher,
            cnpj_service=cnpj_svc,
            quick_scanner=quick,
            research_controller=controller,
            pricing_config=CommercialPricingConfig(
                hourly_cost_brl=Decimal("120.00"),
                target_margin_rate=Decimal("0.30"),
                proportional_tax_rate=Decimal("0.10"),
            ),
            repository=repo,
        )

        t0 = time.monotonic()
        session = rt.start_search(
            "benchmark catalao 5 segmentos",
            default_city="Catalão",
            default_state="GO",
            max_candidates=15,
            run_async=False,
        )
        total_ms = round((time.monotonic() - t0) * 1000.0, 2)
        dossiers = [sanitize_dossier_for_client(d) for d in session.snapshot()["dossiers"]]

        # Compute Section 5.1 metrics
        total = len(dossiers)
        with_cnpj = sum(1 for d in dossiers if d.get("document_number"))
        create_website_fp = sum(
            1
            for d in dossiers
            if any(o.get("service_id") == "web_development" and any("Ausência confirmada" in p for p in o.get("related_problems", [])) for o in d.get("qualified_opportunities", []))
        )
        total_pains = sum(d.get("pain_intelligence", {}).get("pains_identified_count", 0) for d in dossiers)
        corroborated_pains = sum(
            1
            for d in dossiers
            for c in d.get("pain_intelligence", {}).get("clusters", [])
            if c.get("corroboration_score", 0) >= 75.0
        )
        out_of_portfolio_ignored = sum(
            len(d.get("opportunity_intelligence", {}).get("out_of_portfolio_ignored", [])) for d in dossiers
        )
        blocked_count = sum(
            1 for d in dossiers if d.get("intelligence", {}).get("customer", {}).get("sources_blocked")
        )
        early_stops = sum(
            1 for d in dossiers if d.get("intelligence", {}).get("sufficiency", {}).get("sufficient")
        )
        sources_consulted = sum(
            sum(1 for t in d.get("intelligence", {}).get("investigation_trace", []) if t.get("status") == "consulted")
            for d in dossiers
        )
        sources_skipped = sum(
            sum(1 for t in d.get("intelligence", {}).get("investigation_trace", []) if t.get("status") == "skipped")
            for d in dossiers
        )
        fallbacks_executed = sum(
            sum(1 for t in d.get("intelligence", {}).get("investigation_trace", []) if t.get("source") in ("quick_scanner", "cnpj_remote_api") and t.get("status") == "consulted")
            for d in dossiers
        )
        ambiguous_cnpj = sum(
            sum(1 for t in d.get("intelligence", {}).get("investigation_trace", []) if t.get("reason") == "ambiguous_cnpj_candidates")
            for d in dossiers
        )
        rev_states: dict[str, int] = {}
        for d in dossiers:
            st = d.get("economic_profile", {}).get("annual_revenue_status", "unknown")
            rev_states[st] = rev_states.get(st, 0) + 1
        dup_opps = sum(
            len(d.get("qualified_opportunities", [])) - len({o.get("service_id") for o in d.get("qualified_opportunities", [])})
            for d in dossiers
        )
        raw_gp_leaked = sum(
            1
            for d in dossiers
            for r in d.get("pain_intelligence", {}).get("reports", [])
            if r.get("source") == "google_places"
        )

        metrics = {
            "mode": "offline_simulated",
            "companies": total,
            "segments": 5,
            "duration_ms": total_ms,
            "avg_ms_per_company": round(total_ms / max(1, total), 2),
            "cnpj_coverage": f"{with_cnpj}/{total}",
            "create_website_false_positives": create_website_fp,
            "total_pains": total_pains,
            "corroborated_pains": corroborated_pains,
            "out_of_portfolio_ignored": out_of_portfolio_ignored,
            "duplicate_opportunities": dup_opps,
            "revenue_states": rev_states,
            "blocked_or_inconclusive": blocked_count,
            "early_stop_count": early_stops,
            "sources_consulted": sources_consulted,
            "sources_skipped": sources_skipped,
            "fallbacks_executed": fallbacks_executed,
            "ambiguous_cnpj_count": ambiguous_cnpj,
            "browser_use_calls_simulated": collector.browser_use_calls,
            "httpx_calls_simulated": collector.httpx_calls,
            "llm_tokens": 0,
            "google_places_live_calls": 0,
            "raw_google_places_reviews_exposed": raw_gp_leaked,
        }

        lines = [
            "# SPECTOR S9 — Relatório de Benchmark Exploratório (Catalão–GO)",
            "",
            "> **Aviso:** Este relatório é um **benchmark exploratório offline simulado** (`offline_simulated`). **Não** constitui homologação ao vivo do Google Places nem do Browser Use em produção.",
            "",
            "## 1. Preflight Financeiro Real (`data/database/oros.sqlite3`)",
            f"- **Aprovado para chamadas reais:** `{preflight['approved']}`",
            f"- **Bloqueios ativos (fail-closed):** `{', '.join(preflight['block_reasons']) or 'nenhum'}`",
            f"- **Credencial `google_places` ativa:** `{preflight['checks']['credential_active']}` *(valor nunca exibido)*",
            f"- **Modo de cobrança:** `{preflight['checks']['billing_mode']}` (`allow_paid_overage={preflight['checks']['allow_paid_overage']}`)",
            f"- **Catálogo SKU válido:** `{preflight['checks']['catalog_valid']}`",
            "",
            "## 2. Métricas Consolidadas (15 empresas × 5 segmentos — Catalão–GO simulado)",
            "| Métrica | Resultado |",
            "| --- | --- |",
            f"| Empresas analisadas / segmentos | {total} / 5 |",
            f"| Duração total / média por empresa | {total_ms} ms / {metrics['avg_ms_per_company']} ms |",
            f"| Cobertura CNPJ | {with_cnpj}/{total} |",
            f"| Falsos positivos `CREATE_WEBSITE` | {create_website_fp} |",
            f"| Problemas identificados / corroborados (≥75) | {total_pains} / {corroborated_pains} |",
            f"| Problemas fora do portfólio isolados | {out_of_portfolio_ignored} |",
            f"| Oportunidades duplicadas | {dup_opps} |",
            f"| Estados de faturamento (`annual_revenue`) | `{json.dumps(rev_states, ensure_ascii=False)}` |",
            f"| Investigações bloqueadas (fail-closed) | {blocked_count} |",
            f"| Early stops (`SufficiencyGate`) | {early_stops}/{total} |",
            f"| Fontes consultadas / evitadas (`investigation_trace`) | {sources_consulted} / {sources_skipped} |",
            f"| Fallbacks acionados (`quick_scanner` / `cnpj_remote_api`) | {fallbacks_executed} |",
            f"| Identificações CNPJ ambíguas rejeitadas | {ambiguous_cnpj} |",
            f"| Chamadas `browser_use` (simulado) / `httpx` | {collector.browser_use_calls} / {collector.httpx_calls} |",
            f"| Consumo real de tokens LLM | 0 |",
            f"| Chamadas reais Google Places | 0 (bloqueado pelo preflight) |",
            f"| Reviews brutos `google_places` expostos ao cliente | {raw_gp_leaked} |",
            "",
            "## 2.1 Comparação Offline: S9 Anterior vs S9 Residual (Gap-Driven)",
            "> **Nota:** métricas abaixo são de fixtures offline; **não** representam ganho medido de latência de rede real.",
            "| Indicador | S9 Anterior (fixo) | S9 Residual (gap-driven) |",
            "| --- | ---: | ---: |",
            f"| Cobertura CNPJ | 11/15 | {with_cnpj}/{total} |",
            f"| Falsos positivos `CREATE_WEBSITE` | 0 | {create_website_fp} |",
            f"| Oportunidades duplicadas | 0 | {dup_opps} |",
            f"| Early stops | 8/15 | {early_stops}/{total} |",
            f"| Fontes consultadas / evitadas | n/d (sem trace) | {sources_consulted} / {sources_skipped} |",
            f"| Latência offline total | 170.23 ms | {total_ms} ms |",
            "| Consumo LLM | 0 tokens | 0 tokens |",
            "",
            "## 3. Amostra por Empresa",
            "| Segmento | Empresa | Site | CNPJ | Faturamento | Score | Prontidão | Pricing |",
            "| --- | --- | --- | --- | --- | ---: | --- | --- |",
        ]
        by_name = {c["name"]: c for c in companies}
        for d in dossiers:
            rec = by_name.get(d["company_name"], {})
            econ = d.get("economic_profile", {})
            p_est = (d.get("pricing") or {}).get("primary_estimate") or {}
            price_str = f"R$ {p_est['contract_12m_potential_brl']}" if p_est.get("contract_12m_potential_brl") is not None else "pending"
            lines.append(
                f"| {rec.get('seg', '')} | {d['company_name']} | {rec.get('site_mode', '')} | {'sim' if d.get('document_number') else 'não'} | {econ.get('annual_revenue_status', 'unknown')} | {d.get('opportunity_score', 0)} | {d.get('commercial_readiness', '')} | {price_str} |"
            )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return metrics


def main() -> int:
    parser = argparse.ArgumentParser(description="SPECTOR S9 Preflight & Benchmark")
    parser.add_argument("--mode", choices=("offline_simulated", "live"), default="offline_simulated")
    parser.add_argument("--db", default="data/database/oros.sqlite3")
    parser.add_argument("--output", default="docs/spector/S9_BENCHMARK_REPORT.md")
    args = parser.parse_args()

    preflight = run_financial_preflight(ROOT / args.db)
    if args.mode == "live":
        print(json.dumps(preflight, indent=2, ensure_ascii=False))
        if not preflight["approved"]:
            print("LIVE BLOCKED (fail-closed): zero external calls executed.", file=sys.stderr)
            return 2
        print("Live preflight approved. Execute controlled Google Places run via /api/spector/bi/search.", file=sys.stdout)
        return 0

    metrics = run_offline_benchmark(ROOT / args.output, preflight)
    print(json.dumps({"preflight_approved": preflight["approved"], "metrics": metrics}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
