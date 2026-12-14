"""Generic benchmark evaluation helpers for SPECTOR BI accuracy and operational KPIs."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from backend.contracts.common import BaseContract
from backend.spector.business.schemas import FieldStatus


class BenchmarkCase(BaseContract):
    """Expected reference truth for a single benchmarked business entity."""

    case_id: str
    segment: str
    canonical_name: str
    city: str
    state: str
    expected_website: str | None = None
    expected_website_reachable: bool = True
    expected_cnpj: str | None = None
    expected_has_public_contact: bool = False
    expected_allow_create_website: bool = False


class BenchmarkMetrics(BaseContract):
    """Evaluated quality, coverage, and safety metrics over a benchmark dataset."""

    total_cases: int
    matched_entities: int
    entity_identification_precision: float
    website_association_precision: float
    cnpj_association_precision: float
    website_coverage: float
    contact_coverage: float
    first_site_false_positives: int
    unterminated_sessions: int
    over_quota_calls: int
    first_result_latency_ms: float | None = None
    median_search_duration_ms: float = 0.0
    p95_search_duration_ms: float = 0.0
    process_rss_mb: float = 0.0
    llm_tokens: int = 0
    mode: str = "offline_fixture"
    notes: list[str] = Field(default_factory=list)


def _norm_domain(url: str | None) -> str:
    if not url:
        return ""
    clean = url.strip().casefold()
    for prefix in ("https://", "http://"):
        if clean.startswith(prefix):
            clean = clean[len(prefix) :]
    clean = clean.split("/", 1)[0]
    if clean.startswith("www."):
        clean = clean[4:]
    return clean


def _norm_digits(value: str | None) -> str:
    if not value:
        return ""
    return "".join(ch for ch in str(value) if ch.isdigit())


def evaluate_benchmark(
    cases: list[BenchmarkCase],
    dossiers: list[dict[str, Any]],
    *,
    unterminated_sessions: int = 0,
    over_quota_calls: int = 0,
    telemetry_snapshot: dict[str, Any] | None = None,
    mode: str = "offline_fixture",
) -> BenchmarkMetrics:
    """Compute SPECTOR-BI-13 accuracy, coverage, and safety metrics from produced dossiers."""
    by_name: dict[str, dict[str, Any]] = {}
    for item in dossiers:
        attrs = item.get("field_attributes") or {}
        trade_attr = attrs.get("trade_name") or {}
        legal_attr = attrs.get("legal_name") or {}
        candidates = [
            item.get("company_name"),
            item.get("trade_name"),
            item.get("legal_name"),
            trade_attr.get("value"),
            legal_attr.get("value"),
            *(c.get("value") for c in (trade_attr.get("conflicts") or []) if isinstance(c, dict)),
            *(c.get("value") for c in (legal_attr.get("conflicts") or []) if isinstance(c, dict)),
            *(item.get("aliases") or []),
        ]
        for raw_name in candidates:
            key = " ".join(str(raw_name or "").casefold().split())
            if key and key not in by_name:
                by_name[key] = item

    matched_entities = 0
    website_assigned = 0
    website_correct = 0
    expected_reachable_sites = 0
    covered_reachable_sites = 0

    cnpj_assigned = 0
    cnpj_correct = 0
    expected_public_contacts = 0
    covered_public_contacts = 0
    first_site_false_positives = 0

    for case in cases:
        key = " ".join(case.canonical_name.casefold().split())
        dossier = by_name.get(key)
        if dossier is None:
            continue
        matched_entities += 1

        attrs = dossier.get("field_attributes") or {}
        web_attr = attrs.get("website") or {}
        web_val = dossier.get("website") or web_attr.get("value")
        web_status = web_attr.get("status")

        if case.expected_website and case.expected_website_reachable:
            expected_reachable_sites += 1
            if _norm_domain(web_val) == _norm_domain(case.expected_website):
                covered_reachable_sites += 1

        if web_val and web_status in (FieldStatus.VERIFIED.value, FieldStatus.UNVERIFIED.value):
            website_assigned += 1
            if case.expected_website and _norm_domain(web_val) == _norm_domain(case.expected_website):
                website_correct += 1

        cnpj_val = dossier.get("document_number") or (attrs.get("cnpj") or {}).get("value")
        if cnpj_val:
            cnpj_assigned += 1
            if case.expected_cnpj and _norm_digits(cnpj_val) == _norm_digits(case.expected_cnpj):
                cnpj_correct += 1

        if case.expected_has_public_contact:
            expected_public_contacts += 1
            phone_val = dossier.get("phone") or (attrs.get("phone") or {}).get("value")
            email_val = dossier.get("email") or (attrs.get("email") or {}).get("value")
            if phone_val or email_val:
                covered_public_contacts += 1

        opps = {o.get("opportunity_type") for o in (dossier.get("opportunities") or [])}
        if not case.expected_allow_create_website and "CREATE_WEBSITE" in opps:
            first_site_false_positives += 1

    total = max(1, len(cases))
    dists = (telemetry_snapshot or {}).get("distributions") or {}
    search_dist = dists.get("spector.search.duration") or {}
    first_dist = dists.get("spector.discovery.first_result_latency") or {}

    return BenchmarkMetrics(
        total_cases=len(cases),
        matched_entities=matched_entities,
        entity_identification_precision=round(matched_entities / total, 4),
        website_association_precision=round(website_correct / website_assigned, 4) if website_assigned else 1.0,
        cnpj_association_precision=round(cnpj_correct / cnpj_assigned, 4) if cnpj_assigned else 1.0,
        website_coverage=round(covered_reachable_sites / expected_reachable_sites, 4) if expected_reachable_sites else 1.0,
        contact_coverage=round(covered_public_contacts / expected_public_contacts, 4) if expected_public_contacts else 1.0,
        first_site_false_positives=first_site_false_positives,
        unterminated_sessions=unterminated_sessions,
        over_quota_calls=over_quota_calls,
        first_result_latency_ms=first_dist.get("median"),
        median_search_duration_ms=float(search_dist.get("median", 0.0)),
        p95_search_duration_ms=float(search_dist.get("p95", 0.0)),
        process_rss_mb=float((telemetry_snapshot or {}).get("process_rss_mb", 0.0)),
        llm_tokens=0,
        mode=mode,
    )
