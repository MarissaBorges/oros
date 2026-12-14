"""SPECTOR-BI-13 50-company Catalão/GO benchmark (explicit offline simulated transport)."""

from __future__ import annotations

from pathlib import Path

import httpx

from backend.spector.business.benchmark import BenchmarkCase, evaluate_benchmark
from backend.spector.business.discovery import (
    CallableDiscoveryProvider,
    MultiSourceDiscoveryOrchestrator,
)
from backend.spector.business.enrichment_engine import WebEnrichmentEngine
from backend.spector.business.entity_resolution import EntityCandidate
from backend.spector.providers.cnpj_local import CNPJIntelligenceService, LocalCNPJIndex
from backend.spector.runtime import SpectorBIRuntime

SEGMENTS: list[tuple[str, str, str, str]] = [
    ("architecture_design", "Arquitetura", "7111100", "arquitetos"),
    ("dentistry", "Odontologia", "8630504", "clinica odontologica"),
    ("food_service", "Restaurante", "5611201", "restaurante"),
    ("fitness", "Academia", "9313100", "academia"),
    ("engineering", "Engenharia", "7112000", "engenharia"),
    ("retail", "Comércio", "4781400", "comercio local"),
]


def _make_cnpj(base8: int) -> str:
    body12 = f"{base8:08d}0001"
    w1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    s1 = sum(int(d) * w for d, w in zip(body12, w1)) % 11
    d1 = 0 if s1 < 2 else 11 - s1
    body13 = f"{body12}{d1}"
    w2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    s2 = sum(int(d) * w for d, w in zip(body13, w2)) % 11
    d2 = 0 if s2 < 2 else 11 - s2
    return f"{body13}{d2}"


def _build_50_catalao_dataset(tmp_path: Path):
    cases: list[BenchmarkCase] = []
    osm_candidates: list[EntityCandidate] = []
    cnpj_records: list[dict] = []
    site_by_slug: dict[str, tuple[str, str, str]] = {}

    for idx in range(50):
        seg_key, seg_label, cnae, _ = SEGMENTS[idx % len(SEGMENTS)]
        if idx == 0:
            name = "Letícia Rufino Arquitetura Design"
            slug = "leticiarufino"
            url = "https://leticiarufino.com.br"
            osm_site = None  # Regression anchor: missing on OSM
        else:
            name = f"{seg_label} Catalao Modelo {idx:02d}"
            slug = f"{seg_key.split('_')[0]}{idx:02d}catalao"
            has_site = idx % 5 != 0  # 40 companies have official sites, 10 do not
            url = f"https://{slug}.com.br" if has_site else None
            osm_site = url if (has_site and idx % 2 == 0) else None

        cnpj = _make_cnpj(45000000 + idx)
        phone = f"(64) 3441-{1000 + idx:04d}"
        address = f"Rua Rosemar Paranhos, {24 + idx}"

        cases.append(
            BenchmarkCase(
                case_id=f"cat_{idx:02d}",
                segment=seg_key,
                canonical_name=name,
                city="Catalão",
                state="GO",
                expected_website=url,
                expected_website_reachable=bool(url),
                expected_cnpj=cnpj,
                expected_has_public_contact=True,
                expected_allow_create_website=False,  # Even sites without URL need manual confirmation first
            )
        )
        osm_candidates.append(
            EntityCandidate(
                id=f"osm_{idx:02d}",
                source="openstreetmap",
                name="Letícia Rufino Interior Design" if idx == 0 else name,
                address=address,
                city="Catalão",
                state="GO",
                phone=phone,
                category=seg_label,
                website=osm_site,
            )
        )
        cnpj_records.append(
            {
                "cnpj": cnpj,
                "razao_social": f"{name} Ltda",
                "nome_fantasia": name,
                "cnae_principal": cnae,
                "city": "Catalão",
                "state": "GO",
                "address": address,
                "phone": phone,
                "situacao_cadastral": "ATIVA",
            }
        )
        if url:
            site_by_slug[url] = (name, address, phone)

    local_idx = LocalCNPJIndex(db_path=tmp_path / "catalao50.sqlite", dataset_version="bench-v1", uf_scope="GO")
    local_idx.build_from_records(cnpj_records)
    return cases, osm_candidates, local_idx, site_by_slug


def test_catalao_50_companies_benchmark_offline(tmp_path: Path) -> None:
    cases, osm_candidates, local_idx, site_by_slug = _build_50_catalao_dataset(tmp_path)

    def _search_fn(query: str, limit: int):
        q_norm = query.casefold()
        hits = []
        for url, (name, _, _) in site_by_slug.items():
            tokens = name.casefold().split()
            if "letícia" in q_norm or "leticia" in q_norm:
                if "letícia" in tokens or "leticia" in tokens:
                    hits.append({"url": url, "title": f"{name} - Catalão GO", "snippet": f"{name} em Catalão"})
            elif name.casefold() in q_norm or (len(tokens) >= 4 and f"modelo {tokens[-1]}" in q_norm):
                hits.append({"url": url, "title": f"{name} - Catalão GO", "snippet": f"{name} em Catalão"})
        return hits[:limit]

    def _http_handler(request: httpx.Request) -> httpx.Response:
        url = f"{request.url.scheme}://{request.url.host}"
        info = site_by_slug.get(url)
        if info is None:
            return httpx.Response(404)
        name, address, phone = info
        html = (
            f"<html><head><title>{name}</title>"
            f"<meta name='description' content='{name} Catalão GO' /></head>"
            f"<body><h1>{name}</h1><p>{address}, Catalão, GO. Tel {phone}</p>"
            f"<script type='application/ld+json'>"
            f"{{\"@type\":\"LocalBusiness\",\"name\":\"{name}\"}}"
            f"</script></body></html>"
        )
        return httpx.Response(200, text=html, headers={"content-type": "text/html"})

    client = httpx.Client(transport=httpx.MockTransport(_http_handler))
    web_enricher = WebEnrichmentEngine(search_fn=_search_fn, http_client=client, resolve_dns=False)
    cnpj_service = CNPJIntelligenceService(local_index=local_idx)

    # Query 5 batches of 10 companies so all 50 run cleanly within default page_size=20
    all_dossiers: list[dict] = []
    unterminated = 0
    rt = SpectorBIRuntime(
        discovery_orchestrator=MultiSourceDiscoveryOrchestrator([]),
        web_enricher=web_enricher,
        cnpj_service=cnpj_service,
    )

    for offset in range(0, 50, 10):
        batch = osm_candidates[offset : offset + 10]
        rt.discovery_orchestrator = MultiSourceDiscoveryOrchestrator(
            [CallableDiscoveryProvider("openstreetmap", lambda intent, lim, page, b=batch: b)]
        )
        sess = rt.start_search(
            f"empresas Catalão lote {offset}",
            default_city="Catalão",
            default_state="GO",
            run_async=False,
        )
        snap = sess.snapshot()
        if snap["status"] not in ("completed", "failed", "cancelled"):
            unterminated += 1
        all_dossiers.extend(snap["dossiers"])

    metrics = evaluate_benchmark(
        cases,
        all_dossiers,
        unterminated_sessions=unterminated,
        over_quota_calls=0,
        telemetry_snapshot=rt.telemetry.snapshot(),
        mode="offline_fixture",
    )
    assert metrics.mode == "offline_fixture"
    assert metrics.total_cases == 50
    assert metrics.matched_entities == 50
    assert metrics.entity_identification_precision >= 0.98
    assert metrics.website_association_precision >= 0.95
    assert metrics.cnpj_association_precision >= 0.95
    assert metrics.website_coverage >= 0.90
    assert metrics.contact_coverage >= 0.85
    assert metrics.first_site_false_positives == 0
    assert metrics.unterminated_sessions == 0
    assert metrics.over_quota_calls == 0
    assert metrics.median_search_duration_ms > 0.0
