"""S3 tests comparing httpx+bs4, deterministic browser-use==0.13.11, and hybrid collection."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Iterator

import pytest

from backend.config.schema import GooglePlacesConfig
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.billing.google_places.quota_manager import QuotaManager
from backend.spector.business.discovery import parse_search_intent
from backend.spector.business.entity_resolution import EntityCandidate
from backend.spector.collectors import (
    CollectionBudget,
    DeterministicBrowserUseCollector,
    HttpBs4Collector,
    HybridMultiSourceCollector,
    detect_chromium_path,
    parse_google_maps_feed_html,
)
from backend.spector.providers.google_places import (
    GooglePlacesDiscoveryProvider,
    GooglePlacesProvider,
)

SSR_HTML = """<!doctype html>
<html lang="pt-BR">
<head>
  <title>Clínica Horizonte Odontologia - Catalão GO</title>
  <meta name="description" content="Odontologia integrada com agendamento online em Catalão.">
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "Dentist",
    "name": "Clínica Horizonte",
    "telephone": "+55 64 3441-2776",
    "review": [
      {
        "@type": "Review",
        "author": {"name": "Carlos Silva"},
        "datePublished": "2026-12-01",
        "reviewRating": {"@type": "Rating", "ratingValue": 2},
        "reviewBody": "Demoram muito para responder no WhatsApp e não consigo marcar horário."
      }
    ]
  }
  </script>
</head>
<body>
  <h1>Clínica Horizonte Odontologia</h1>
  <p>Atendimento em Catalão, GO. CNPJ: 11.222.333/0001-81. E-mail: contato@clinicahorizonte.com.br</p>
  <p>Faça seu agendamento online e receba lembrete automático de consulta.</p>
  <a href="https://wa.me/5564999887766">Fale no WhatsApp</a>
  <a href="https://instagram.com/clinicahorizonte">Instagram</a>
</body>
</html>"""

SPA_HTML = """<!doctype html>
<html lang="pt-BR">
<head><title>App</title></head>
<body>
  <div id="root"></div>
  <noscript>You need to enable JavaScript to run this app.</noscript>
  <script>
    setTimeout(function() {
      document.title = "Clínica Odonto Digital - SPA";
      document.getElementById("root").innerHTML =
        '<h1>Clínica Odonto Digital</h1>' +
        '<p>Agendamento online com confirmação automática. CNPJ 11.222.333/0001-81</p>' +
        '<p>Contato: ola@odontodigital.com.br · Tel: (64) 3411-9000</p>' +
        '<a href="/portal">Portal do paciente</a> ' +
        '<a href="https://wa.me/5564988776655">WhatsApp Comercial</a>' +
        '<div class="review-card" data-review-id="r1">' +
        '  <span itemprop="author">Ana Paula</span>' +
        '  <span data-rating="1">1</span>' +
        '  <p class="review-text">Ninguém responde no WhatsApp para cancelar ou remarcar.</p>' +
        '</div>';
    }, 50);
  </script>
</body>
</html>"""

REVIEWS_HTML = """<!doctype html>
<html lang="pt-BR">
<head><title>Avaliações Públicas - Clínica Horizonte</title></head>
<body>
  <h1>Relatos de Clientes</h1>
  <div class="complaint-card" data-review-id="c1">
    <span class="review-author">João</span>
    <span data-rating="2">2</span>
    <time datetime="2026-12-05">05/12/2026</time>
    <p class="complaint-text">Demoram muito para responder meu orçamento pelo WhatsApp.</p>
    <span class="unresolved">Não resolvido</span>
  </div>
  <div class="complaint-card" data-review-id="c2">
    <span class="review-author">Maria</span>
    <span data-rating="1">1</span>
    <time datetime="2026-12-10">10/12/2026</time>
    <p class="complaint-text">Não consigo marcar horário e falta de retorno.</p>
    <span class="resolved">Resolvido</span>
  </div>
  <div class="complaint-card" data-review-id="c3">
    <span class="review-author">Pedro</span>
    <span data-rating="5">5</span>
    <time datetime="2026-12-12">12/12/2026</time>
    <p class="complaint-text">Excelente dentista e ambiente muito limpo.</p>
  </div>
</body>
</html>"""

CAPTCHA_HTML = """<!doctype html>
<html><head><title>Just a moment...</title></head>
<body><h1>Checking your browser</h1><div class="cf-turnstile">Cloudflare Verify you are human</div></body>
</html>"""

MAPS_FEED_HTML = """<!doctype html>
<html><body>
  <div role="article">
    <a class="hfpxzc" aria-label="Clínica Horizonte" href="https://www.google.com/maps/place/Clinica+Horizonte"></a>
    <span role="img" aria-label="4,6 estrelas"></span>
    <span>(112)</span>
    <span>Dentista · Catalão, GO</span>
  </div>
  <div role="article">
    <a class="hfpxzc" aria-label="Sorriso Real" href="https://www.google.com/maps/place/Sorriso+Real"></a>
    <span role="img" aria-label="4,2 estrelas"></span>
    <span>(48)</span>
    <span>Clínica odontológica</span>
  </div>
</body></html>"""


@pytest.fixture(scope="module")
def loopback_server() -> Iterator[str]:
    routes = {
        "/ssr": (200, SSR_HTML),
        "/spa": (200, SPA_HTML),
        "/reviews": (200, REVIEWS_HTML),
        "/captcha": (403, CAPTCHA_HTML),
    }

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            status, body = routes.get(self.path, (404, "<h1>Not Found</h1>"))
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


def test_httpx_bs4_extracts_ssr_and_reviews_detects_spa_and_blocks_captcha(loopback_server: str) -> None:
    collector = HttpBs4Collector(allow_private_urls=True)

    ssr = collector.collect_url(f"{loopback_server}/ssr", source="official_website")
    assert ssr.status == "ok"
    assert ssr.engine_used == "httpx_bs4"
    assert "Clínica Horizonte" in ssr.title
    assert "11222333000181" in ssr.cnpjs
    assert "contato@clinicahorizonte.com.br" in ssr.emails
    assert any("wa.me/5564999887766" in w for w in ssr.whatsapp_links)
    assert ssr.feature_signals["professional_site"] == "verified"
    assert ssr.feature_signals["online_booking"] == "verified"
    assert ssr.feature_signals["auto_reminders"] == "verified"
    assert ssr.feature_signals["business_whatsapp"] == "verified"
    assert ssr.feature_signals["client_portal"] == "unknown"
    assert len(ssr.reports) == 1
    assert ssr.reports[0].is_negative is True
    assert ssr.reports[0].author_hash is not None

    reviews = collector.collect_url(f"{loopback_server}/reviews", source="reclame_aqui")
    assert reviews.status == "ok"
    assert len(reviews.reports) == 3
    assert sum(1 for r in reviews.reports if r.is_negative) == 2
    assert reviews.reports[0].resolved_by_company is False
    assert reviews.reports[1].resolved_by_company is True

    spa = collector.collect_url(f"{loopback_server}/spa", source="official_website")
    assert spa.status == "js_required"

    captcha = collector.collect_url(f"{loopback_server}/captcha", source="reclame_aqui")
    assert captcha.status == "blocked"
    assert all(v == "unknown" for v in captcha.feature_signals.values())


def test_hybrid_escalates_only_on_js_required_never_on_blocked(loopback_server: str) -> None:
    browser_calls: list[str] = []

    def _fake_browser_fetch(url: str, budget: CollectionBudget) -> tuple[str, int | None]:
        browser_calls.append(url)
        return (
            "<html><head><title>SPA Rendered</title></head><body>"
            "<p>Clínica Digital com agendamento online e atendimento completo em Catalão GO para pacientes.</p>"
            "<a href='https://wa.me/5564988776655'>WhatsApp</a>"
            "</body></html>",
            200,
        )

    hybrid = HybridMultiSourceCollector(
        http_collector=HttpBs4Collector(allow_private_urls=True),
        browser_collector=DeterministicBrowserUseCollector(
            allow_private_urls=True,
            html_fetcher=_fake_browser_fetch,
        ),
        strategy="httpx_first",
    )

    ssr = hybrid.collect_url(f"{loopback_server}/ssr")
    assert ssr.engine_used == "httpx_bs4"
    assert ssr.status == "ok"
    assert browser_calls == []

    captcha = hybrid.collect_url(f"{loopback_server}/captcha")
    assert captcha.status == "blocked"
    assert captcha.engine_used == "httpx_bs4"
    assert browser_calls == []  # MUST NOT escalate or bypass CAPTCHA/403!

    spa = hybrid.collect_url(f"{loopback_server}/spa")
    assert spa.engine_used == "browser_use_deterministic"
    assert spa.status == "ok"
    assert spa.feature_signals["business_whatsapp"] == "verified"
    assert len(browser_calls) == 1


def test_real_browser_use_01311_renders_spa_and_compares_against_httpx(loopback_server: str) -> None:
    if not detect_chromium_path():
        pytest.skip("No local Chromium binary found")

    http_collector = HttpBs4Collector(allow_private_urls=True)
    bu_collector = DeterministicBrowserUseCollector(
        allow_private_urls=True,
        wait_settle_seconds=0.4,
    )

    spa_http = http_collector.collect_url(f"{loopback_server}/spa", source="official_website")
    spa_bu = bu_collector.collect_url(
        f"{loopback_server}/spa",
        source="official_website",
        budget=CollectionBudget(timeout_seconds=20.0),
    )

    assert spa_http.status == "js_required"
    assert spa_bu.status == "ok"
    assert spa_bu.engine_used == "browser_use_deterministic"
    assert "Odonto Digital" in spa_bu.title
    assert "11222333000181" in spa_bu.cnpjs
    assert "ola@odontodigital.com.br" in spa_bu.emails
    assert spa_bu.feature_signals["client_portal"] == "verified"
    assert spa_bu.feature_signals["business_whatsapp"] == "verified"
    assert spa_bu.feature_signals["auto_reminders"] == "verified"
    assert len(spa_bu.reports) == 1
    assert spa_bu.reports[0].is_negative is True


def test_parse_google_maps_feed_html_and_consent_block() -> None:
    cands, blocked = parse_google_maps_feed_html(MAPS_FEED_HTML, limit=5)
    assert blocked is False
    assert len(cands) == 2
    assert cands[0].name == "Clínica Horizonte"
    assert cands[0].source == "browser_use_maps"
    assert cands[0].extra["maps_rating"] == 4.6
    assert cands[0].extra["maps_reviews_count"] == 112

    empty, wall = parse_google_maps_feed_html("<html><body>Before you continue to Google</body></html>")
    assert wall is True
    assert empty == []


def test_google_places_falls_back_to_hybrid_maps_search(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "gp_s3_fb.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    qm = QuotaManager(db)
    hybrid = HybridMultiSourceCollector(
        browser_collector=DeterministicBrowserUseCollector(
            maps_fetcher=lambda q, lim, b: [
                EntityCandidate(id="bu_1", source="browser_use_maps", name=f"MapsFB:{q}")
            ]
        )
    )
    provider = GooglePlacesProvider(
        config=GooglePlacesConfig(enabled=False, licensing_authorized=False),
        quota_manager=qm,
        fallback_fn=hybrid.fallback_maps_search,
    )
    adapter = GooglePlacesDiscoveryProvider(provider)
    found = adapter.discover(parse_search_intent("dentista Catalão GO"), limit=5)
    assert len(found) == 1
    assert found[0].source == "browser_use_maps"
