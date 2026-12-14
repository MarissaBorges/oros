"""Tests for SPECTOR-BI-08 Digital Presence Analyzer (Quick Scan & Deep Scan)."""

from __future__ import annotations

import httpx

from backend.spector.digital.accessibility import AccessibilityAuditor
from backend.spector.digital.deep_scan import DeepScanner
from backend.spector.digital.lighthouse import LighthouseAdapter
from backend.spector.digital.quick_scan import QuickScanner
from backend.spector.digital.technology_detection import detect_technologies


def test_quick_scan_detects_https_seo_tech_contacts_and_distinguishes_unavailable_blocked() -> None:
    sample_html = """
    <html lang="pt-BR">
      <head>
        <title>Letícia Rufino Arquitetura Design</title>
        <meta name="description" content="Projetos residenciais e comerciais em Catalão." />
        <meta name="viewport" content="width=device-width, initial-scale=1.0" />
        <link rel="canonical" href="https://leticiarufino.com.br/" />
        <script src="https://www.googletagmanager.com/gtm.js?id=GTM-XYZ123"></script>
      </head>
      <body>
        <link rel="stylesheet" href="/wp-content/themes/arq/style.css" />
        <h1>Letícia Rufino Arquitetura</h1>
        <form><input type="text" aria-label="Nome" /><button>Solicitar Orçamento</button></form>
        <a href="https://instagram.com/leticiarufino">Instagram</a>
      </body>
    </html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if url.endswith("/sitemap.xml"):
            return httpx.Response(200, text="<urlset></urlset>")
        if "leticiarufino.com.br" in url:
            return httpx.Response(200, text=sample_html, headers={"Server": "cloudflare"})
        if "offline.example.com.br" in url:
            return httpx.Response(503, text="Service Unavailable")
        if "captcha.example.com.br" in url:
            return httpx.Response(403, text="<div class='cf-turnstile'>Verify you are human</div>")
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    scanner = QuickScanner(http_client=client)

    ok_rep = scanner.scan("https://leticiarufino.com.br")
    assert ok_rep.status == "ok"
    assert ok_rep.uses_https is True
    assert ok_rep.has_h1 is True
    assert ok_rep.has_viewport_meta is True
    assert ok_rep.has_contact_form is True
    assert ok_rep.has_sitemap_xml is True
    assert ok_rep.seo_score >= 85.0
    assert ok_rep.visual_audited is False
    assert "WordPress" in ok_rep.technologies
    assert "Google Tag Manager" in ok_rep.technologies
    assert "Cloudflare" in ok_rep.technologies

    unavail_rep = scanner.scan("https://offline.example.com.br")
    assert unavail_rep.status == "unavailable"
    assert unavail_rep.http_status == 503

    blocked_rep = scanner.scan("https://captcha.example.com.br")
    assert blocked_rep.status == "blocked"

    ssrf_rep = scanner.scan("http://127.0.0.1:8080/internal")
    assert ssrf_rep.status == "invalid_url"

    assert detect_technologies("<script>__NEXT_DATA__={}</script>", {"X-Powered-By": "Next.js"}) == ["Next.js"]


def test_deep_scan_with_injected_runners_and_graceful_fallback_without_lighthouse() -> None:
    poor_html = """
    <html>
      <head><title>Site Antigo</title></head>
      <body>
        <img src="banner.jpg" />
        <form><input type="text" name="email" /></form>
        <h1>Titulo</h1><h3>Subtitulo pulado</h3>
      </body>
    </html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        if "siteantigo.example.com.br" in str(request.url):
            return httpx.Response(200, text=poor_html)
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    scanner = QuickScanner(http_client=client, probe_robots_sitemap=False)

    # 1. Without visual auditor and without lighthouse binary -> visual_audited stays False
    deep_no_vis = DeepScanner(
        quick_scanner=scanner,
        lighthouse_adapter=LighthouseAdapter(
            runner_fn=lambda url: {
                "categories": {
                    "performance": {"score": 0.42},
                    "seo": {"score": 0.55},
                    "accessibility": {"score": 0.62},
                },
                "audits": {
                    "largest-contentful-paint": {"numericValue": 4800},
                    "cumulative-layout-shift": {"numericValue": 0.22},
                },
            }
        ),
        accessibility_auditor=AccessibilityAuditor(
            axe_runner_fn=lambda url: [
                {"id": "color-contrast", "impact": "serious", "description": "Low contrast", "nodes": [1, 2]}
            ]
        ),
    )
    rep = deep_no_vis.scan("https://siteantigo.example.com.br")
    assert rep.lighthouse.available is True
    assert rep.performance_score == 42.0
    assert rep.accessibility.used_axe_core is True
    assert rep.accessibility_score < 60.0
    assert rep.responsiveness_score == 40.0  # missing viewport meta
    assert rep.visual_audited is False
    assert rep.visual_score is None
    assert any(i.code == "low_lighthouse_performance" for i in rep.issues)

    # 2. Graceful degradation when lighthouse binary is not installed
    graceful_lh = LighthouseAdapter().run("https://siteantigo.example.com.br")
    assert graceful_lh.available is False
    assert graceful_lh.reason == "lighthouse_not_installed"
