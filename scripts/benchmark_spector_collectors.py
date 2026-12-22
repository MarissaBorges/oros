"""Benchmark comparing httpx+bs4, deterministic browser-use==0.13.11, and hybrid collection."""

from __future__ import annotations

import argparse
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.spector.collectors import (
    CollectionBudget,
    DeterministicBrowserUseCollector,
    HttpBs4Collector,
    HybridMultiSourceCollector,
    detect_chromium_path,
)
from tests.spector.test_collectors_s3_comparison import CAPTCHA_HTML, REVIEWS_HTML, SPA_HTML, SSR_HTML


def _summarize(label: str, res: Any) -> dict[str, Any]:
    verified = sorted(k for k, v in res.feature_signals.items() if v == "verified")
    return {
        "target": label,
        "engine": res.engine_used,
        "status": res.status,
        "http_status": res.http_status,
        "latency_ms": res.latency_ms,
        "rss_delta_mb": res.rss_delta_mb,
        "title": res.title[:60],
        "cnpjs": len(res.cnpjs),
        "emails": len(res.emails),
        "whatsapp": len(res.whatsapp_links),
        "reports": len(res.reports),
        "verified_features": verified,
        "notes": res.notes,
    }


def run_loopback_benchmark() -> list[dict[str, Any]]:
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
    base = f"http://127.0.0.1:{port}"
    rows: list[dict[str, Any]] = []
    try:
        http_c = HttpBs4Collector(allow_private_urls=True)
        bu_c = DeterministicBrowserUseCollector(allow_private_urls=True, wait_settle_seconds=0.4)
        hyb_c = HybridMultiSourceCollector(http_collector=http_c, browser_collector=bu_c, strategy="httpx_first")
        budget = CollectionBudget(timeout_seconds=20.0)

        for path in ("/ssr", "/spa", "/reviews", "/captcha"):
            url = f"{base}{path}"
            rows.append(_summarize(f"loopback:{path}:httpx", http_c.collect_url(url, budget=budget)))
            if detect_chromium_path():
                rows.append(_summarize(f"loopback:{path}:browser_use", bu_c.collect_url(url, budget=budget)))
                rows.append(_summarize(f"loopback:{path}:hybrid", hyb_c.collect_url(url, budget=budget)))
    finally:
        server.shutdown()
        server.server_close()
    return rows


def run_live_benchmark() -> list[dict[str, Any]]:
    targets = [
        ("live:example.com", "https://example.com", "official_website"),
        ("live:reclameaqui_home", "https://www.reclameaqui.com.br/", "reclame_aqui"),
        ("live:consumidor_gov", "https://www.consumidor.gov.br/pages/principal/", "consumidor_gov"),
        (
            "live:google_maps_search",
            "https://www.google.com/maps/search/clinica+odontologica+catalao+go?hl=pt-BR",
            "google_maps",
        ),
    ]
    http_c = HttpBs4Collector(resolve_dns=True, allow_private_urls=False)
    bu_c = DeterministicBrowserUseCollector(resolve_dns=True, allow_private_urls=False, wait_settle_seconds=2.0)
    budget = CollectionBudget(timeout_seconds=20.0)
    rows: list[dict[str, Any]] = []
    for label, url, source in targets:
        http_res = http_c.collect_url(url, source=source, budget=budget)
        rows.append(_summarize(f"{label}:httpx", http_res))
        # Only launch Chromium for non-blocked targets (never bypass 403/429/CAPTCHA).
        if http_res.status != "blocked" and detect_chromium_path():
            rows.append(_summarize(f"{label}:browser_use", bu_c.collect_url(url, source=source, budget=budget)))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Also run controlled public-URL checks")
    args = parser.parse_args()
    output: dict[str, Any] = {
        "chromium_path": detect_chromium_path(),
        "loopback": run_loopback_benchmark(),
    }
    if args.live:
        output["live"] = run_live_benchmark()
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
