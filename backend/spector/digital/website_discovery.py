"""Website discovery helper combining WebEnrichmentEngine and QuickScanner."""

from __future__ import annotations

from typing import Any

from backend.spector.business.enrichment_engine import WebEnrichmentEngine, WebEnrichmentResult
from backend.spector.business.entity_resolution import EntityCandidate, ResolvedEntity

from .quick_scan import QuickScanner, QuickScanReport


def discover_and_quick_scan(
    entity: ResolvedEntity | EntityCandidate,
    *,
    enrichment_engine: WebEnrichmentEngine | None = None,
    quick_scanner: QuickScanner | None = None,
) -> tuple[WebEnrichmentResult, QuickScanReport | None]:
    """Discover a company's verified website and immediately run Quick Scan when found."""
    enricher = enrichment_engine or WebEnrichmentEngine()
    res = enricher.enrich_entity(entity)
    if not res.website:
        return res, None
    scanner = quick_scanner or QuickScanner(http_client=enricher.http_client)
    return res, scanner.scan(res.website)
