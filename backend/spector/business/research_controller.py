"""Four-dimension ResearchController (Digital, Customer, Economic, Competitive) and Sufficiency Gate."""

from __future__ import annotations

import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Literal

from pydantic import Field

from backend.contracts.common import BaseContract
from backend.spector.business.enrichment_engine import (
    PageExtraction,
    WebEnrichmentEngine,
    validate_domain_identity,
)
from backend.spector.business.entity_resolution import ResolvedEntity
from backend.spector.business.evidence import merge_field_evidence
from backend.spector.business.normalization import (
    classify_digital_url,
    is_valid_cnpj,
    normalize_category,
    normalize_cnpj,
    normalize_text,
    resolve_verified_location,
)
from backend.spector.business.pain_intelligence import (
    PainIntelligenceEngine,
    PainIntelligenceReport,
)
from backend.spector.business.schemas import FieldAttribute, FieldEvidence, FieldStatus
from backend.spector.collectors.schemas import (
    FEATURE_KEYS,
    SEGMENT_PROFILES,
    CollectedReport,
    CollectedSourceResult,
    FeatureState,
    default_unknown_features,
)
from backend.spector.digital.quick_scan import QuickScanReport, QuickScanner

if TYPE_CHECKING:
    from backend.spector.collectors.hybrid_collector import HybridMultiSourceCollector
    from backend.spector.providers.cnpj_local import CNPJIntelligenceService
    from backend.spector.providers.google_places.provider import GooglePlacesProvider

# Features searched in HTML on a clean parse: undetected becomes "not_detected", NEVER "absent".
# "absent" requires explicit confirmation (e.g. ABSENCE_CONFIRMED for professional_site).
_HTML_DETECTABLE_SITE_FEATURES: frozenset[str] = frozenset(
    {
        "online_booking",
        "automated_support",
        "client_portal",
        "business_whatsapp",
        "auto_reminders",
    }
)

_REVENUE_LABELS: dict[str, str] = {
    "verified": "Confirmado",
    "estimated": "Estimado",
    "conflicting": "Conflitante",
    "unknown": "Não confirmado",
}
_CAPITAL_ONLY_MARKERS = ("capital_social", "share_capital", "capital social")


class RevenueEstimate(BaseContract):
    """Explicit annual revenue state (never inferred solely from share capital)."""

    status: Literal["verified", "estimated", "unknown", "conflicting"] = "unknown"
    source: str | None = None
    period: str | None = None
    methodology: str | None = None
    min_brl: float | None = None
    max_brl: float | None = None
    point_estimate_brl: float | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    notes: str | None = None


class DigitalIntelligence(BaseContract):
    """Pillar 1: Digital presence, site quality, and deterministic feature matrix."""

    website: str | None = None
    website_status: FieldStatus = FieldStatus.NOT_SEARCHED
    website_classification: str = "unknown_url"
    digital_maturity_score: float = Field(default=0.0, ge=0.0, le=100.0)
    feature_signals: dict[str, FeatureState] = Field(default_factory=default_unknown_features)
    verified_features_count: int = 0
    not_detected_features_count: int = 0
    absent_features_count: int = 0
    unknown_features_count: int = len(FEATURE_KEYS)
    quick_scan_status: str | None = None
    seo_score: float | None = None
    conversion_score: float | None = None
    technologies: list[str] = Field(default_factory=list)
    social_profiles: dict[str, str] = Field(default_factory=dict)
    third_party_presence: list[dict[str, Any]] = Field(default_factory=list)
    issues_count: int = 0


class CustomerIntelligence(BaseContract):
    """Pillar 2: Customer reviews, complaint sources, and validated Pain Intelligence."""

    rating: float | None = None
    reviews_count: int | None = None
    sources_checked: list[str] = Field(default_factory=list)
    sources_blocked: list[str] = Field(default_factory=list)
    raw_reports_count: int = 0
    pain_report: PainIntelligenceReport


class EconomicIntelligence(BaseContract):
    """Pillar 3: Corporate/CNPJ profile with explicit financial uncertainty."""

    cnpj: str | None = None
    cnpj_status: FieldStatus = FieldStatus.NOT_SEARCHED
    legal_name: str | None = None
    registration_status: str | None = None
    company_size: str | None = None
    legal_nature: str | None = None
    cnae_main: str | None = None
    share_capital_brl: float | None = None
    founded_at: str | None = None
    partners_count: int | None = None
    partners: list[dict[str, str]] = Field(default_factory=list)
    rfb_phone: str | None = None
    annual_revenue: RevenueEstimate = Field(default_factory=RevenueEstimate)
    annual_revenue_status: Literal["verified", "estimated", "unknown", "conflicting"] = "unknown"
    annual_revenue_estimate_brl: float | None = None
    annual_revenue_label: str = "Não confirmado"
    structure_summary: str = "Estrutura não confirmada"
    economic_certainty: float = Field(default=0.0, ge=0.0, le=1.0)
    financial_capacity_known: bool = False


class CompetitorBenchmarkEntry(BaseContract):
    """Single row of the Competitive Benchmark matrix (target or peer competitor)."""

    competitor_name: str
    competitor_url: str | None = None
    is_target: bool = False
    rating: float | None = None
    reviews_count: int | None = None
    features: dict[str, FeatureState] = Field(default_factory=default_unknown_features)


class CompetitiveIntelligence(BaseContract):
    """Pillar 4: Segment benchmark separating verified, probable (not_detected), and unknown comparisons."""

    segment: str
    competitors_analyzed: int = 0
    entries: list[CompetitorBenchmarkEntry] = Field(default_factory=list)
    verified_gaps: list[str] = Field(default_factory=list)
    probable_gaps: list[str] = Field(default_factory=list)
    unverified_comparisons: list[str] = Field(default_factory=list)


class SufficiencyDecision(BaseContract):
    """Deterministic early-stop decision separating commercial and economic sufficiency."""

    sufficient: bool
    commercial_sufficient: bool = False
    economic_sufficient: bool = False
    reason: str
    completed_dimensions: list[str] = Field(default_factory=list)
    missing_dimensions: list[str] = Field(default_factory=list)
    skipped_steps: list[str] = Field(default_factory=list)
    coverage_score: float = Field(default=0.0, ge=0.0, le=100.0)


class GapSourceRule(BaseContract):
    """Declarative gap -> primary/fallback source mapping inside ResearchController."""

    gap: str
    primary_source: str
    fallback_sources: list[str] = Field(default_factory=list)
    prerequisites: list[str] = Field(default_factory=list)
    resolves_fields: list[str] = Field(default_factory=list)
    sufficiency_condition: str = ""
    access_constraints: str = ""


class SourceExecutionLog(BaseContract):
    """Audit trail entry recording why a source was consulted, skipped, blocked, or unavailable."""

    gap: str
    source: str
    status: Literal["consulted", "skipped", "blocked", "unavailable"]
    reason: str
    resolved_fields: list[str] = Field(default_factory=list)
    latency_ms: float = 0.0


GAP_SOURCE_MATRIX: tuple[GapSourceRule, ...] = (
    GapSourceRule(
        gap="website",
        primary_source="google_places",
        fallback_sources=["web_enrichment"],
        prerequisites=[],
        resolves_fields=["website", "social_profiles"],
        sufficiency_condition="website.status in {VERIFIED, ABSENCE_CONFIRMED}",
        access_constraints="Zero-cost Places primary; web enrichment only if missing/unverified.",
    ),
    GapSourceRule(
        gap="contacts",
        primary_source="google_places",
        fallback_sources=["web_enrichment", "official_website"],
        prerequisites=[],
        resolves_fields=["phone", "email", "whatsapp"],
        sufficiency_condition="phone or email verified",
        access_constraints="Public business contacts only; ToS-safe persistence.",
    ),
    GapSourceRule(
        gap="cnpj",
        primary_source="cnpj_local",
        fallback_sources=["web_enrichment"],
        prerequisites=["name_and_location"],
        resolves_fields=["cnpj"],
        sufficiency_condition="cnpj.status == VERIFIED",
        access_constraints="Zero remote calls when LocalCNPJIndex resolves unambiguously; fed regionally by bigquery_basedosdados (never per-company).",
    ),
    GapSourceRule(
        gap="regional_cnpj_feeder",
        primary_source="bigquery_basedosdados",
        fallback_sources=["rfb_zip_importer"],
        prerequisites=["uf_and_municipality_ibge", "zero_cost_preflight"],
        resolves_fields=["cnpj_local_index"],
        sufficiency_condition="cnpj_regional_coverage exists with records_count > 0",
        access_constraints="Regional batch index feeder ONLY (never per-company); mandatory dryRun + maximumBytesBilled; Zero-Cost Sandbox default.",
    ),
    GapSourceRule(
        gap="economic_registry",
        primary_source="cnpj_local",
        fallback_sources=["cnpj_remote_api"],
        prerequisites=["valid_cnpj_for_remote"],
        resolves_fields=["legal_name", "cnae_main", "company_size", "registration_status", "legal_nature"],
        sufficiency_condition="legal_name + registration_status + cnae_main + company_size verified",
        access_constraints="Remote CNPJ mirrors share receita_federal provenance family; never call without valid CNPJ.",
    ),
    GapSourceRule(
        gap="share_capital",
        primary_source="cnpj_local",
        fallback_sources=["cnpj_remote_api"],
        prerequisites=["valid_cnpj_for_remote"],
        resolves_fields=["share_capital"],
        sufficiency_condition="share_capital.value is not None",
        access_constraints="Never used to estimate revenue, liquidity, or budget.",
    ),
    GapSourceRule(
        gap="annual_revenue",
        primary_source="public_financial_statements",
        fallback_sources=[],
        prerequisites=["verified_source"],
        resolves_fields=["annual_revenue"],
        sufficiency_condition="annual_revenue.status in {verified, estimated}",
        access_constraints="Optional; unknown revenue does not block commercial diagnosis.",
    ),
    GapSourceRule(
        gap="digital_features",
        primary_source="official_website",
        fallback_sources=["browser_use_deterministic"],
        prerequisites=["verified_website"],
        resolves_fields=["feature_signals"],
        sufficiency_condition="clean site parse (ok) recording verified/not_detected",
        access_constraints="httpx_first; escalate to browser-use 0.13.11 only on js_required; fail-closed on blocked.",
    ),
    GapSourceRule(
        gap="ux_performance",
        primary_source="lighthouse_local",
        fallback_sources=["quick_scanner"],
        prerequisites=["verified_website"],
        resolves_fields=["seo_score", "conversion_score", "performance_score"],
        sufficiency_condition="quick_scan.status == ok or lighthouse.available == True",
        access_constraints="Never fabricate Lighthouse metrics when binary is unavailable.",
    ),
    GapSourceRule(
        gap="customer_pains",
        primary_source="google_places_reviews",
        fallback_sources=["reclame_aqui", "consumidor_gov", "social_public"],
        prerequisites=[],
        resolves_fields=["pain_report"],
        sufficiency_condition="sources_checked >= 1 and (raw_reports >= 3 or rating != None)",
        access_constraints="Zero-cost Atmosphere gate; fail-closed on anti-bot/CAPTCHA; no raw Google review persistence.",
    ),
    GapSourceRule(
        gap="competitive_benchmark",
        primary_source="session_peers",
        fallback_sources=["google_places_nearby"],
        prerequisites=[],
        resolves_fields=["competitive"],
        sufficiency_condition="competitors_analyzed >= 1",
        access_constraints="Bounded by max_competitors and Zero-Cost gateway.",
    ),
)


class FourDimensionResearchResult(BaseContract):
    """Unified deterministic research dossier across all 4 intelligence dimensions."""

    entity_id: str
    session_id: str | None = None
    segment_profile: str = "default"
    digital: DigitalIntelligence
    customer: CustomerIntelligence
    economic: EconomicIntelligence
    competitive: CompetitiveIntelligence
    sufficiency: SufficiencyDecision
    field_attributes: dict[str, FieldAttribute] = Field(default_factory=dict)
    quick_scan: QuickScanReport | None = None
    gaps_initial: list[str] = Field(default_factory=list)
    gaps_remaining: list[str] = Field(default_factory=list)
    investigation_trace: list[SourceExecutionLog] = Field(default_factory=list)
    lighthouse_available: bool = False
    llm_tokens_used: int = 0


def _resolve_segment_profile(category: str | None, name: str) -> str:
    family = normalize_category(category or name)
    if family in ("dentistry", "healthcare", "beauty"):
        return "healthcare_dental"
    if family == "food_service":
        return "food_hospitality"
    if family == "retail":
        return "retail_ecommerce"
    if family in ("architecture_design", "engineering", "legal", "accounting"):
        return "services_b2b"
    return "default"


def _parse_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _build_feature_signals(
    *,
    website_status: FieldStatus,
    quick_scan: QuickScanReport | None,
    site_collection: CollectedSourceResult | None,
    website_url: str | None = None,
    domain_identity_verified: bool = True,
) -> dict[str, FeatureState]:
    features = default_unknown_features()
    own_site = bool(website_url and classify_digital_url(website_url).is_own_institutional_site) if website_url is not None else True
    clean_site_parsed = bool(site_collection is not None and site_collection.status == "ok")
    clean_quick_scan = bool(quick_scan is not None and quick_scan.status == "ok")

    if site_collection is not None and clean_site_parsed and own_site:
        for key in FEATURE_KEYS:
            sig = site_collection.feature_signals.get(key)
            if key == "professional_site" and not domain_identity_verified:
                continue
            if sig == "verified":
                features[key] = "verified"
            elif sig == "absent":
                features[key] = "absent"

    if clean_quick_scan and quick_scan is not None and own_site:
        if quick_scan.whatsapp_links:
            features["business_whatsapp"] = "verified"
        if features["professional_site"] != "verified" and domain_identity_verified and quick_scan.title.strip():
            features["professional_site"] = "verified"

    # Never mark third-party URLs or unverified domain matches as professional_site=verified.
    if not own_site or not domain_identity_verified:
        if features["professional_site"] == "verified":
            features["professional_site"] = "unknown"

    # professional_site absence only when explicitly confirmed absent across sources
    if features["professional_site"] != "verified":
        if website_status == FieldStatus.ABSENCE_CONFIRMED:
            features["professional_site"] = "absent"

    # Successful HTML parse never proves absence — mark undetected features as "not_detected"
    if clean_site_parsed and own_site:
        for key in _HTML_DETECTABLE_SITE_FEATURES:
            if features[key] == "unknown":
                features[key] = "not_detected"

    return features


def _compute_digital_maturity_score(
    *,
    website_status: FieldStatus,
    quick_scan: QuickScanReport | None,
    features: dict[str, FeatureState],
    social_profiles: dict[str, str],
    third_party_presence: list[dict[str, Any]] | None = None,
) -> float:
    score = 0.0
    if features.get("professional_site") == "verified":
        score += 25.0
    elif website_status in (FieldStatus.VERIFIED, FieldStatus.UNVERIFIED):
        score += 12.0

    if quick_scan is not None and quick_scan.status == "ok":
        if quick_scan.uses_https:
            score += 10.0
        if quick_scan.has_viewport_meta:
            score += 5.0
        score += (max(0.0, min(100.0, quick_scan.seo_score)) / 100.0) * 15.0
        score += (max(0.0, min(100.0, quick_scan.conversion_score)) / 100.0) * 15.0

    if features.get("online_booking") == "verified":
        score += 10.0
    if features.get("automated_support") == "verified":
        score += 8.0
    if features.get("client_portal") == "verified":
        score += 6.0
    if features.get("auto_reminders") == "verified":
        score += 6.0
    if features.get("business_whatsapp") == "verified":
        score += 4.0
    presence_count = len(social_profiles) + sum(
        1
        for item in (third_party_presence or [])
        if isinstance(item, dict) and item.get("category") != "social_network"
    )
    if presence_count:
        score += min(6.0, presence_count * 2.0)

    return round(min(100.0, score), 1)


def _build_revenue_estimate(
    attrs: dict[str, FieldAttribute],
    entity: ResolvedEntity | None = None,
) -> RevenueEstimate:
    """Resolve explicit revenue observations into verified/estimated/unknown/conflicting.

    Never estimates revenue solely from share capital (capital_social).
    """
    raw_observations: list[dict[str, Any]] = []
    rev_attr = attrs.get("annual_revenue")
    if rev_attr is not None and rev_attr.value is not None:
        if isinstance(rev_attr.value, dict):
            raw_observations.append(rev_attr.value)
        elif isinstance(rev_attr.value, list):
            raw_observations.extend(x for x in rev_attr.value if isinstance(x, dict))
    if entity is not None:
        for member in entity.members:
            obs = (member.extra or {}).get("annual_revenue")
            if isinstance(obs, dict):
                raw_observations.append(obs)
            elif isinstance(obs, list):
                raw_observations.extend(x for x in obs if isinstance(x, dict))

    valid_obs: list[RevenueEstimate] = []
    rejected_capital_only = False
    for obs in raw_observations:
        methodology = str(obs.get("methodology") or "").strip()
        meth_lower = methodology.casefold()
        if meth_lower and any(m in meth_lower for m in _CAPITAL_ONLY_MARKERS):
            # Reject methodology grounded solely in share capital
            if not any(tok in meth_lower for tok in ("dre", "balanço", "balanco", "pgdas", "simples", "nf-e", "nfe", "declarad", "setor", "funcionari", "cnae")):
                rejected_capital_only = True
                continue
        raw_status = str(obs.get("status") or "estimated").strip().casefold()
        if raw_status not in ("verified", "estimated", "unknown", "conflicting"):
            raw_status = "estimated"
        if raw_status == "unknown":
            continue
        point = _parse_float(obs.get("point_estimate_brl") or obs.get("value_brl"))
        min_v = _parse_float(obs.get("min_brl"))
        max_v = _parse_float(obs.get("max_brl"))
        if point is None and min_v is None and max_v is None:
            continue
        if point is not None and min_v is None and max_v is None:
            min_v = point
            max_v = point
        elif min_v is not None and max_v is not None and point is None:
            point = round((min_v + max_v) / 2.0, 2)
        if min_v is not None and max_v is not None and min_v > max_v:
            min_v, max_v = max_v, min_v
        conf = _parse_float(obs.get("confidence"))
        if conf is None:
            conf = 0.85 if raw_status == "verified" else 0.55
        valid_obs.append(
            RevenueEstimate(
                status=raw_status,  # type: ignore[arg-type]
                source=str(obs.get("source") or "").strip() or None,
                period=str(obs.get("period") or "").strip() or None,
                methodology=methodology or None,
                min_brl=min_v,
                max_brl=max_v,
                point_estimate_brl=point,
                confidence=max(0.0, min(1.0, conf)),
                notes=str(obs.get("notes") or "").strip() or None,
            )
        )

    if not valid_obs:
        return RevenueEstimate(
            status="unknown",
            notes="Capital social não é utilizado para estimar faturamento" if rejected_capital_only else None,
        )

    if len(valid_obs) == 1:
        single = valid_obs[0]
        if rejected_capital_only and not single.notes:
            return single.model_copy(update={"notes": "Observação baseada apenas em capital social descartada"})
        return single

    # Check agreement across multiple valid observations
    points = [o.point_estimate_brl for o in valid_obs if o.point_estimate_brl is not None and o.point_estimate_brl > 0]
    lows = [o.min_brl for o in valid_obs if o.min_brl is not None]
    highs = [o.max_brl for o in valid_obs if o.max_brl is not None]
    disjoint = bool(lows and highs and max(lows) > min(highs))
    high_ratio = bool(points and (max(points) / min(points)) > 1.5)
    if disjoint or high_ratio:
        return RevenueEstimate(
            status="conflicting",
            source="; ".join(dict.fromkeys(o.source for o in valid_obs if o.source)) or None,
            period="; ".join(dict.fromkeys(o.period for o in valid_obs if o.period)) or None,
            methodology="; ".join(dict.fromkeys(o.methodology for o in valid_obs if o.methodology)) or None,
            min_brl=min(lows) if lows else None,
            max_brl=max(highs) if highs else None,
            point_estimate_brl=None,
            confidence=0.25,
            notes="Fontes divergem significativamente sobre o faturamento anual.",
        )

    # Prefer verified observation when concordant
    valid_obs.sort(key=lambda o: (1 if o.status == "verified" else 0, o.confidence), reverse=True)
    primary = valid_obs[0]
    return primary.model_copy(
        update={
            "min_brl": min(lows) if lows else primary.min_brl,
            "max_brl": max(highs) if highs else primary.max_brl,
        }
    )


def _build_economic_intelligence(
    attrs: dict[str, FieldAttribute],
    entity: ResolvedEntity | None = None,
) -> EconomicIntelligence:
    cnpj_attr = attrs.get("cnpj") or FieldAttribute(field="cnpj")
    legal_name_attr = attrs.get("legal_name") or FieldAttribute(field="legal_name")
    reg_attr = attrs.get("registration_status") or FieldAttribute(field="registration_status")
    size_attr = attrs.get("company_size") or FieldAttribute(field="company_size")
    nature_attr = attrs.get("legal_nature") or FieldAttribute(field="legal_nature")
    cnae_attr = attrs.get("cnae_main") or FieldAttribute(field="cnae_main")
    capital_attr = attrs.get("share_capital") or FieldAttribute(field="share_capital")
    founded_attr = attrs.get("founded_at") or FieldAttribute(field="founded_at")
    partners_attr = attrs.get("partners") or FieldAttribute(field="partners")
    rfb_phone_attr = attrs.get("rfb_phone") or FieldAttribute(field="rfb_phone")

    share_capital = _parse_float(capital_attr.value)
    partners_list = partners_attr.value if isinstance(partners_attr.value, list) else None
    partners_count = len(partners_list) if partners_list is not None else None
    revenue = _build_revenue_estimate(attrs, entity)

    # share_capital is an independent cadastral attribute (never revenue, liquidity, or budget).
    certainty = 0.0
    if cnpj_attr.status == FieldStatus.VERIFIED:
        certainty += 0.25
    elif cnpj_attr.status == FieldStatus.UNVERIFIED:
        certainty += 0.12
    if reg_attr.value:
        certainty += 0.12
    if size_attr.value:
        certainty += 0.13
    if share_capital is not None:
        certainty += 0.15
    if founded_attr.value:
        certainty += 0.08
    if partners_count is not None:
        certainty += 0.07
    if revenue.status == "verified":
        certainty += 0.20
    elif revenue.status == "estimated":
        certainty += 0.10

    structure_parts: list[str] = []
    if size_attr.value:
        structure_parts.append(str(size_attr.value))
    if nature_attr.value:
        structure_parts.append(str(nature_attr.value))
    if partners_count:
        structure_parts.append(f"{partners_count} sócio(s)")
    structure_summary = " · ".join(structure_parts) if structure_parts else "Estrutura não confirmada"

    return EconomicIntelligence(
        cnpj=str(cnpj_attr.value) if cnpj_attr.value else None,
        cnpj_status=cnpj_attr.status,
        legal_name=str(legal_name_attr.value) if legal_name_attr.value else None,
        registration_status=str(reg_attr.value) if reg_attr.value else None,
        company_size=str(size_attr.value) if size_attr.value else None,
        legal_nature=str(nature_attr.value) if nature_attr.value else None,
        cnae_main=str(cnae_attr.value) if cnae_attr.value else None,
        share_capital_brl=share_capital,
        founded_at=str(founded_attr.value) if founded_attr.value else None,
        partners_count=partners_count,
        partners=[dict(p) for p in (partners_list or []) if isinstance(p, dict)][:10],
        rfb_phone=str(rfb_phone_attr.value) if rfb_phone_attr.value else None,
        annual_revenue=revenue,
        annual_revenue_status=revenue.status,
        annual_revenue_estimate_brl=revenue.point_estimate_brl,
        annual_revenue_label=_REVENUE_LABELS.get(revenue.status, "Não confirmado"),
        structure_summary=structure_summary,
        economic_certainty=round(min(1.0, certainty), 3),
        financial_capacity_known=revenue.status in ("verified", "estimated") or share_capital is not None,
    )


def _infer_source_from_url(url: str) -> str:
    lower = (url or "").casefold()
    if "reclameaqui.com" in lower:
        return "reclame_aqui"
    if "consumidor.gov.br" in lower:
        return "consumidor_gov"
    if "instagram.com" in lower:
        return "instagram"
    if "facebook.com" in lower or "fb.com" in lower:
        return "facebook"
    if "linkedin.com" in lower:
        return "linkedin"
    if "tripadvisor." in lower:
        return "tripadvisor"
    if "trustpilot." in lower:
        return "trustpilot"
    if "play.google.com" in lower or "apps.apple.com" in lower:
        return "app_store"
    if "google." in lower and "maps" in lower:
        return "browser_use_maps"
    return "web_signals"


def _extract_entity_rating(entity: ResolvedEntity, attrs: dict[str, FieldAttribute]) -> tuple[float | None, int | None]:
    rating = _parse_float((attrs.get("rating") or FieldAttribute(field="rating")).value)
    reviews_count = _parse_int((attrs.get("reviews_count") or FieldAttribute(field="reviews_count")).value)
    for member in entity.members:
        extra = member.extra or {}
        if rating is None:
            rating = _parse_float(extra.get("rating"))
        if reviews_count is None:
            reviews_count = _parse_int(extra.get("user_rating_count") or extra.get("reviews_count"))
    return rating, reviews_count


def _build_competitive_intelligence(
    *,
    segment_profile: str,
    target_name: str,
    target_url: str | None,
    target_rating: float | None,
    target_reviews_count: int | None,
    target_features: dict[str, FeatureState],
    competitor_entries: list[CompetitorBenchmarkEntry],
) -> CompetitiveIntelligence:
    entries = [
        CompetitorBenchmarkEntry(
            competitor_name=target_name,
            competitor_url=target_url,
            is_target=True,
            rating=target_rating,
            reviews_count=target_reviews_count,
            features=dict(target_features),
        ),
        *competitor_entries,
    ]
    verified_gaps: list[str] = []
    probable_gaps: list[str] = []
    unverified_comparisons: list[str] = []
    if competitor_entries:
        for key in FEATURE_KEYS:
            any_peer_verified = any(c.features.get(key) == "verified" for c in competitor_entries)
            if not any_peer_verified:
                continue
            target_state = target_features.get(key, "unknown")
            if target_state == "absent":
                verified_gaps.append(key)
            elif target_state == "not_detected":
                probable_gaps.append(key)
            elif target_state == "unknown":
                unverified_comparisons.append(key)

    return CompetitiveIntelligence(
        segment=segment_profile,
        competitors_analyzed=len(competitor_entries),
        entries=entries,
        verified_gaps=verified_gaps,
        probable_gaps=probable_gaps,
        unverified_comparisons=unverified_comparisons,
    )


class OpportunitySufficiencyGate:
    """Deterministic early-stop gate across the 4 intelligence dimensions."""

    def __init__(
        self,
        *,
        min_dimensions_covered: int = 3,
        min_pain_reports_for_early_stop: int = 3,
        low_digital_maturity_threshold: float = 65.0,
    ) -> None:
        self.min_dimensions_covered = min_dimensions_covered
        self.min_pain_reports_for_early_stop = min_pain_reports_for_early_stop
        self.low_digital_maturity_threshold = low_digital_maturity_threshold

    def evaluate(
        self,
        *,
        digital: DigitalIntelligence,
        customer: CustomerIntelligence,
        economic: EconomicIntelligence,
        competitive: CompetitiveIntelligence,
        remaining_steps: list[str] | None = None,
    ) -> SufficiencyDecision:
        completed: list[str] = []
        missing: list[str] = []

        # 1. Digital (blocked/failed scans with zero inspected features do not prove digital maturity)
        digital_inspected = (
            digital.quick_scan_status == "ok"
            or (
                digital.verified_features_count
                + digital.not_detected_features_count
                + digital.absent_features_count
            )
            > 0
        )
        digital_done = digital.website_status != FieldStatus.NOT_SEARCHED and (
            digital.website_status != FieldStatus.VERIFIED or digital_inspected
        )
        (completed if digital_done else missing).append("digital")

        # 2. Customer
        customer_done = bool(customer.sources_checked) and (
            customer.raw_reports_count >= self.min_pain_reports_for_early_stop
            or customer.rating is not None
        )
        (completed if customer_done else missing).append("customer")

        # 3. Economic (checked CNPJ; unknown values lower certainty without stalling commercial diagnosis)
        economic_done = economic.cnpj_status != FieldStatus.NOT_SEARCHED
        (completed if economic_done else missing).append("economic")
        economic_sufficient = economic.economic_certainty >= 0.45 or economic.annual_revenue_status in (
            "verified",
            "estimated",
        )

        # 4. Competitive
        competitive_done = competitive.competitors_analyzed >= 1
        (completed if competitive_done else missing).append("competitive")

        has_low_maturity_signal = (
            digital_inspected or digital.website_status == FieldStatus.ABSENCE_CONFIRMED
        ) and digital.digital_maturity_score < self.low_digital_maturity_threshold
        has_actionable_signal = (
            customer.pain_report.portfolio_pains_count >= 1
            or has_low_maturity_signal
            or len(competitive.verified_gaps) >= 1
            or len(competitive.probable_gaps) >= 1
        )
        commercial_sufficient = (
            "digital" in completed
            and ("customer" in completed or "competitive" in completed)
            and has_actionable_signal
        )
        non_economic_done = sum(1 for d in completed if d != "economic")
        sufficient = commercial_sufficient and (
            len(completed) >= self.min_dimensions_covered or (non_economic_done >= 2 and economic_done)
        )
        coverage = round((len(completed) / 4.0) * 100.0, 1)

        if sufficient:
            econ_note = (
                "perfil econômico suficiente"
                if economic_sufficient
                else "perfil econômico pendente (não bloqueia diagnóstico comercial)"
            )
            reason = (
                f"Suficiência comercial atingida ({len(completed)}/4 dimensões) com sinal acionável confirmado; "
                f"{econ_note}."
            )
            skipped = list(remaining_steps or [])
        else:
            missing_txt = ", ".join(missing) if missing else "sinal acionável"
            reason = f"Cobertura insuficiente ({len(completed)}/4 dimensões); pendente: {missing_txt}."
            skipped = []

        return SufficiencyDecision(
            sufficient=sufficient,
            commercial_sufficient=commercial_sufficient,
            economic_sufficient=economic_sufficient,
            reason=reason,
            completed_dimensions=completed,
            missing_dimensions=missing,
            skipped_steps=skipped,
            coverage_score=coverage,
        )


class ResearchController:
    """Coordinate all 4 intelligence dimensions deterministically (zero LLM tokens)."""

    def __init__(
        self,
        *,
        web_enricher: WebEnrichmentEngine | None = None,
        cnpj_service: CNPJIntelligenceService | None = None,
        quick_scanner: QuickScanner | None = None,
        collector: HybridMultiSourceCollector | None = None,
        places_provider: GooglePlacesProvider | None = None,
        pain_engine: PainIntelligenceEngine | None = None,
        sufficiency_gate: OpportunitySufficiencyGate | None = None,
        regional_feeder: Callable[[str, str], dict[str, Any]] | None = None,
        max_competitors: int = 3,
        max_complementary_sources: int = 2,
        entity_budget_seconds: float = 35.0,
        social_source_timeout_seconds: float = 10.0,
    ) -> None:
        self.web_enricher = web_enricher or WebEnrichmentEngine()
        if cnpj_service is None:
            from backend.spector.providers.cnpj_local import CNPJIntelligenceService as _CNPJService

            self.cnpj_service = _CNPJService()
        else:
            self.cnpj_service = cnpj_service
        self.quick_scanner = quick_scanner or QuickScanner(http_client=self.web_enricher.http_client)
        self.collector = collector
        self.places_provider = places_provider
        self.pain_engine = pain_engine or PainIntelligenceEngine()
        self.sufficiency_gate = sufficiency_gate or OpportunitySufficiencyGate()
        self.regional_feeder = regional_feeder
        self._prepared_regions: set[tuple[str, str]] = set()
        self._prepared_lock = threading.Lock()
        self.max_competitors = max(0, max_competitors)
        self.max_complementary_sources = max(0, max_complementary_sources)
        self.entity_budget_seconds = max(1.0, float(entity_budget_seconds))
        self.social_source_timeout_seconds = max(1.0, float(social_source_timeout_seconds))

    def _gather_complementary_urls(
        self,
        entity: ResolvedEntity,
        attrs: dict[str, FieldAttribute],
        segment_profile: str,
    ) -> list[tuple[str, str]]:
        profile = SEGMENT_PROFILES.get(segment_profile, SEGMENT_PROFILES["default"])
        priority_index = {src: idx for idx, src in enumerate(profile.priority_sources)}
        candidates: list[tuple[int, str, str]] = []
        seen_urls: set[str] = set()

        def _add(url: Any, source_hint: str | None = None) -> None:
            clean = str(url or "").strip()
            if not clean.startswith(("http://", "https://")) or clean in seen_urls:
                return
            seen_urls.add(clean)
            src = (source_hint or _infer_source_from_url(clean)).strip().casefold()
            if src == "official_website":
                return
            candidates.append((priority_index.get(src, 999), src, clean))

        social_val = (attrs.get("social_profiles") or FieldAttribute(field="social_profiles")).value
        if isinstance(social_val, dict):
            for key, url in social_val.items():
                _add(url, source_hint=str(key))

        for member in entity.members:
            extra = member.extra or {}
            comp = extra.get("complementary_urls")
            if isinstance(comp, dict):
                for key, url in comp.items():
                    _add(url, source_hint=str(key))
            elif isinstance(comp, list):
                for item in comp:
                    if isinstance(item, dict):
                        _add(item.get("url"), source_hint=item.get("source"))
                    elif isinstance(item, str):
                        _add(item)

        candidates.sort(key=lambda t: (t[0], t[1], t[2]))
        return [(src, url) for _, src, url in candidates]

    def _detect_gaps(
        self,
        attrs: dict[str, FieldAttribute],
        *,
        quick_rep: QuickScanReport | None = None,
        site_collection: CollectedSourceResult | None = None,
        raw_reports_count: int = 0,
        rating: float | None = None,
        competitors_count: int = 0,
    ) -> list[str]:
        gaps: list[str] = []
        web_attr = attrs.get("website") or FieldAttribute(field="website")
        if web_attr.status not in (FieldStatus.VERIFIED, FieldStatus.ABSENCE_CONFIRMED):
            gaps.append("website")
        phone_attr = attrs.get("phone") or FieldAttribute(field="phone")
        email_attr = attrs.get("email") or FieldAttribute(field="email")
        if phone_attr.status != FieldStatus.VERIFIED and email_attr.status != FieldStatus.VERIFIED:
            gaps.append("contacts")
        cnpj_attr = attrs.get("cnpj") or FieldAttribute(field="cnpj")
        if cnpj_attr.status != FieldStatus.VERIFIED:
            gaps.append("cnpj")
        reg_missing = any(
            not (attrs.get(k) and attrs[k].value)
            for k in ("legal_name", "registration_status", "cnae_main", "company_size")
        )
        if reg_missing:
            gaps.append("economic_registry")
        if not (attrs.get("share_capital") and attrs["share_capital"].value is not None):
            gaps.append("share_capital")
        rev_attr = attrs.get("annual_revenue")
        if rev_attr is None or rev_attr.value is None:
            gaps.append("annual_revenue")
        has_site = bool(web_attr.value and web_attr.status in (FieldStatus.VERIFIED, FieldStatus.UNVERIFIED))
        if has_site and (site_collection is None or site_collection.status != "ok"):
            gaps.append("digital_features")
        if has_site and (quick_rep is None or quick_rep.status != "ok"):
            gaps.append("ux_performance")
        if raw_reports_count < self.sufficiency_gate.min_pain_reports_for_early_stop and rating is None:
            gaps.append("customer_pains")
        if competitors_count < 1:
            gaps.append("competitive_benchmark")
        return gaps

    def investigate(
        self,
        entity: ResolvedEntity,
        *,
        peer_entities: list[ResolvedEntity] | None = None,
        session_id: str | None = None,
        auto_quick_scan: bool = True,
        portfolio_pain_keys: set[str] | frozenset[str] | None = None,
        cancel_event: threading.Event | None = None,
        on_event: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> FourDimensionResearchResult:
        def _emit(event_type: str, payload: dict[str, Any]) -> None:
            if on_event is not None:
                on_event(event_type, payload)

        def _cancelled() -> bool:
            return cancel_event is not None and cancel_event.is_set()

        if _cancelled():
            raise InterruptedError("cancelled")

        entity_t0 = time.monotonic()
        entity_deadline = entity_t0 + self.entity_budget_seconds
        trace: list[SourceExecutionLog] = []
        attempted: set[tuple[str, str]] = set()
        attrs: dict[str, FieldAttribute] = dict(entity.field_attributes)

        # Resolve and IBGE-validate city/state from address when missing (never overwrite conflicts).
        existing_city = (attrs.get("city") or FieldAttribute(field="city")).value or entity.members[0].city
        existing_state = (attrs.get("state") or FieldAttribute(field="state")).value or entity.members[0].state
        raw_address = (attrs.get("address") or FieldAttribute(field="address")).value or entity.members[0].address
        if (not existing_city or not existing_state) and raw_address:
            geo = resolve_verified_location(
                raw_city=str(existing_city) if existing_city else None,
                raw_state=str(existing_state) if existing_state else None,
                formatted_address=str(raw_address),
            )
            loc_src = str(geo.get("source") or "formatted_address")
            if geo.get("city") and not existing_city:
                attrs["city"] = merge_field_evidence(
                    attrs.get("city"),
                    "city",
                    geo["city"],
                    FieldEvidence(
                        source=entity.members[0].source or "google_places",
                        method="identity_match",
                        observed_value=geo["city"],
                        match_score=0.95 if geo.get("ibge_verified") else 0.75,
                        source_reliability=0.92 if geo.get("ibge_verified") else 0.75,
                        persistable=False,
                        notes=f"geo_source:{loc_src}" + (";conflict" if geo.get("conflict") else ""),
                    ),
                )
            if geo.get("state") and not existing_state:
                attrs["state"] = merge_field_evidence(
                    attrs.get("state"),
                    "state",
                    geo["state"],
                    FieldEvidence(
                        source=entity.members[0].source or "google_places",
                        method="identity_match",
                        observed_value=geo["state"],
                        match_score=0.95 if geo.get("ibge_verified") else 0.75,
                        source_reliability=0.92 if geo.get("ibge_verified") else 0.75,
                        persistable=False,
                        notes=f"geo_source:{loc_src}" + (";conflict" if geo.get("conflict") else ""),
                    ),
                )

        # Preserve third-party URLs reported by discovery sources without confusing them with own websites.
        third_party_presence: list[dict[str, Any]] = []
        seen_tp_urls: set[str] = set()

        def _record_third_party(url_val: Any, *, source_name: str = "") -> None:
            raw_u = str(url_val or "").strip()
            if not raw_u or raw_u in seen_tp_urls:
                return
            cls = classify_digital_url(raw_u)
            if cls.is_own_institutional_site:
                return
            seen_tp_urls.add(raw_u)
            third_party_presence.append(
                {
                    "url": raw_u,
                    "category": cls.category,
                    "platform": cls.platform,
                    "source": source_name or "discovery",
                }
            )

        for member in entity.members:
            m_extra = member.extra or {}
            for tp in m_extra.get("third_party_urls") or []:
                if isinstance(tp, dict):
                    _record_third_party(tp.get("url"), source_name=str(tp.get("source") or member.source))
            if isinstance(m_extra.get("social_profiles"), dict):
                for _k, _v in m_extra["social_profiles"].items():
                    _record_third_party(_v, source_name=member.source)
        social_init_val = (attrs.get("social_profiles") or FieldAttribute(field="social_profiles")).value
        if isinstance(social_init_val, dict):
            for _k, _v in social_init_val.items():
                _record_third_party(_v, source_name="entity")

        category_val = (attrs.get("category") or FieldAttribute(field="category")).value
        segment_profile = _resolve_segment_profile(str(category_val) if category_val else None, entity.canonical_name)
        profile = SEGMENT_PROFILES.get(segment_profile, SEGMENT_PROFILES["default"])
        rating_init, _ = _extract_entity_rating(entity, attrs)
        gaps_initial = self._detect_gaps(attrs, rating=rating_init)
        lighthouse_available = bool(shutil.which("lighthouse"))

        def _build_cand() -> Any:
            return entity.members[0].model_copy(
                update={
                    "name": entity.canonical_name,
                    "website": attrs.get("website", FieldAttribute(field="website")).value or entity.members[0].website,
                    "address": attrs.get("address", FieldAttribute(field="address")).value or entity.members[0].address,
                    "city": attrs.get("city", FieldAttribute(field="city")).value or entity.members[0].city,
                    "state": attrs.get("state", FieldAttribute(field="state")).value or entity.members[0].state,
                    "cnpj": attrs.get("cnpj", FieldAttribute(field="cnpj")).value or entity.members[0].cnpj,
                }
            )

        # ------------------------------------------------------------------
        # Step A0: Optional regional index feeder (runs AT MOST ONCE per region, never per company)
        # ------------------------------------------------------------------
        if (
            self.regional_feeder is not None
            and any(g in gaps_initial for g in ("cnpj", "economic_registry", "share_capital"))
        ):
            ent_uf = str((attrs.get("state") or FieldAttribute(field="state")).value or entity.members[0].state or "").strip().upper()
            ent_city = str((attrs.get("city") or FieldAttribute(field="city")).value or entity.members[0].city or "").strip()
            region_key = (ent_uf, ent_city.casefold())
            should_feed = False
            if ent_uf and ent_city:
                with self._prepared_lock:
                    if region_key not in self._prepared_regions:
                        self._prepared_regions.add(region_key)
                        should_feed = True
            if should_feed:
                try:
                    feed_res = self.regional_feeder(ent_uf, ent_city) or {}
                    feed_status = str(feed_res.get("status") or "unavailable")
                    if feed_status in ("imported", "reused_local"):
                        fed_idx_path = feed_res.get("index_path")
                        if fed_idx_path and self.cnpj_service.local_index is None:
                            from backend.spector.providers.cnpj_local import LocalCNPJIndex as _LocalIdx

                            candidate_idx = _LocalIdx.open_existing(Path(str(fed_idx_path)))
                            if _LocalIdx.inspect_health(Path(str(fed_idx_path))).get("available"):
                                self.cnpj_service.local_index = candidate_idx
                        trace.append(
                            SourceExecutionLog(
                                gap="regional_cnpj_feeder",
                                source="bigquery_basedosdados",
                                status="consulted" if feed_status == "imported" else "skipped",
                                reason=feed_status,
                                resolved_fields=["cnpj_local_index"] if feed_status == "imported" else [],
                            )
                        )
                    elif feed_status == "blocked":
                        trace.append(
                            SourceExecutionLog(
                                gap="regional_cnpj_feeder",
                                source="bigquery_basedosdados",
                                status="blocked",
                                reason=str(feed_res.get("reason") or "zero_cost_blocked"),
                            )
                        )
                    else:
                        trace.append(
                            SourceExecutionLog(
                                gap="regional_cnpj_feeder",
                                source="bigquery_basedosdados",
                                status="unavailable",
                                reason=str(feed_res.get("reason") or feed_status),
                            )
                        )
                except Exception as exc:
                    trace.append(
                        SourceExecutionLog(
                            gap="regional_cnpj_feeder",
                            source="bigquery_basedosdados",
                            status="unavailable",
                            reason=f"feeder_error:{type(exc).__name__}",
                        )
                    )
            elif ent_uf and ent_city:
                trace.append(
                    SourceExecutionLog(
                        gap="regional_cnpj_feeder",
                        source="bigquery_basedosdados",
                        status="skipped",
                        reason="region_already_checked_in_session",
                    )
                )

        # ------------------------------------------------------------------
        # Step A: Local CNPJ index FIRST (resolves CNPJ without prior number, zero remote calls)
        # ------------------------------------------------------------------
        local_resolved_all = False
        if (
            any(g in gaps_initial for g in ("cnpj", "economic_registry", "share_capital"))
            and self.cnpj_service.local_index is not None
        ):
            from backend.spector.providers.cnpj_local import CNPJIntelligenceService as _CNPJService

            attempted.add(("cnpj", "cnpj_local"))
            t_cnpj = time.monotonic()
            local_only_svc = _CNPJService(
                local_index=self.cnpj_service.local_index,
                remote_provider=None,
            )
            local_res = local_only_svc.discover_and_verify(_build_cand(), existing_attributes=attrs)
            cnpj_ms = round((time.monotonic() - t_cnpj) * 1000.0, 2)
            attrs = dict(local_res.field_attributes)
            if local_res.matched:
                if local_res.record and local_res.record.razao_social:
                    rfb_legal = local_res.record.razao_social.strip()
                    cur_trade = attrs.get("trade_name")
                    if cur_trade is None or not cur_trade.value:
                        attrs["trade_name"] = FieldAttribute(
                            field="trade_name",
                            value=local_res.record.nome_fantasia or entity.canonical_name,
                            status=FieldStatus.VERIFIED,
                            confidence=max(0.85, local_res.confidence),
                            checked_sources=list(dict.fromkeys([*((cur_trade.checked_sources if cur_trade else [])), local_res.record.source])),
                        )
                    cur_legal = attrs.get("legal_name")
                    attrs["legal_name"] = FieldAttribute(
                        field="legal_name",
                        value=rfb_legal,
                        status=FieldStatus.VERIFIED,
                        confidence=max(0.92, local_res.confidence),
                        checked_sources=list(dict.fromkeys([*((cur_legal.checked_sources if cur_legal else [])), local_res.record.source])),
                        evidence=[
                            FieldEvidence(
                                source=local_res.record.source,
                                provenance_family="receita_federal",
                                method="cnpj_lookup",
                                observed_value=rfb_legal,
                                persistable=True,
                            )
                        ],
                    )
                local_resolved_all = all(
                    bool(attrs.get(k) and attrs[k].value is not None)
                    for k in ("cnpj", "legal_name", "registration_status", "cnae_main", "company_size", "share_capital")
                )
                trace.append(
                    SourceExecutionLog(
                        gap="cnpj",
                        source="cnpj_local",
                        status="consulted",
                        reason="matched_local_index",
                        resolved_fields=[k for k in ("cnpj", "legal_name", "share_capital", "cnae_main", "company_size") if attrs.get(k) and attrs[k].value],
                        latency_ms=cnpj_ms,
                    )
                )
            elif local_res.ambiguous:
                trace.append(
                    SourceExecutionLog(
                        gap="cnpj",
                        source="cnpj_local",
                        status="blocked",
                        reason="ambiguous_cnpj_candidates",
                        latency_ms=cnpj_ms,
                    )
                )
            else:
                trace.append(
                    SourceExecutionLog(
                        gap="cnpj",
                        source="cnpj_local",
                        status="consulted",
                        reason="no_local_match",
                        latency_ms=cnpj_ms,
                    )
                )
        elif self.cnpj_service.local_index is None:
            trace.append(
                SourceExecutionLog(
                    gap="cnpj",
                    source="cnpj_local",
                    status="unavailable",
                    reason="local_cnpj_index_unavailable",
                )
            )

        # ------------------------------------------------------------------
        # Step B: Web Enrichment ONLY when website, contacts, or CNPJ gap remains open
        # ------------------------------------------------------------------
        gaps_after_local = self._detect_gaps(attrs, rating=rating_init)
        web_needed = any(g in gaps_after_local for g in ("website", "contacts", "cnpj"))
        if web_needed and ("website", "web_enrichment") not in attempted:
            if time.monotonic() >= entity_deadline:
                trace.append(
                    SourceExecutionLog(
                        gap="website",
                        source="web_enrichment",
                        status="unavailable",
                        reason="entity_budget_exhausted",
                    )
                )
            else:
                attempted.add(("website", "web_enrichment"))
                t_web = time.monotonic()
                web_res = self.web_enricher.enrich_entity(entity, existing_attributes=attrs)
                attrs = dict(web_res.field_attributes)
                resolved_web = [
                    k for k in ("website", "phone", "email", "cnpj") if attrs.get(k) and attrs[k].value
                ]
                trace.append(
                    SourceExecutionLog(
                        gap="website",
                        source="web_enrichment",
                        status="consulted",
                        reason="gap_open:" + ",".join(g for g in ("website", "contacts", "cnpj") if g in gaps_after_local),
                        resolved_fields=resolved_web,
                        latency_ms=round((time.monotonic() - t_web) * 1000.0, 2),
                    )
                )
        else:
            trace.append(
                SourceExecutionLog(
                    gap="website",
                    source="web_enrichment",
                    status="skipped",
                    reason="already_sufficient",
                )
            )

        # ------------------------------------------------------------------
        # Step C: Remote CNPJ API ONLY with valid CNPJ AND remaining economic/registry gaps
        # ------------------------------------------------------------------
        gaps_after_web = self._detect_gaps(attrs, rating=rating_init)
        econ_gaps_open = any(g in gaps_after_web for g in ("economic_registry", "share_capital"))
        raw_cnpj = (attrs.get("cnpj") or FieldAttribute(field="cnpj")).value or entity.members[0].cnpj
        valid_cnpj14 = normalize_cnpj(str(raw_cnpj)) if raw_cnpj else None
        has_valid_cnpj = bool(valid_cnpj14 and is_valid_cnpj(valid_cnpj14))

        if not econ_gaps_open and local_resolved_all:
            trace.append(
                SourceExecutionLog(
                    gap="economic_registry",
                    source="cnpj_remote_api",
                    status="skipped",
                    reason="resolved_by_primary:cnpj_local",
                )
            )
        elif not econ_gaps_open:
            trace.append(
                SourceExecutionLog(
                    gap="economic_registry",
                    source="cnpj_remote_api",
                    status="skipped",
                    reason="already_sufficient",
                )
            )
        elif not has_valid_cnpj:
            trace.append(
                SourceExecutionLog(
                    gap="economic_registry",
                    source="cnpj_remote_api",
                    status="skipped",
                    reason="prerequisite_missing:valid_cnpj",
                )
            )
        elif self.cnpj_service.remote_provider is None:
            trace.append(
                SourceExecutionLog(
                    gap="economic_registry",
                    source="cnpj_remote_api",
                    status="unavailable",
                    reason="remote_provider_not_configured",
                )
            )
        else:
            attempted.add(("economic_registry", "cnpj_remote_api"))
            remote_res = self.cnpj_service.discover_and_verify(_build_cand(), existing_attributes=attrs)
            attrs = dict(remote_res.field_attributes)
            if remote_res.matched and remote_res.record and remote_res.record.razao_social:
                rfb_legal = remote_res.record.razao_social.strip()
                cur_trade = attrs.get("trade_name")
                if cur_trade is None or not cur_trade.value:
                    attrs["trade_name"] = FieldAttribute(
                        field="trade_name",
                        value=remote_res.record.nome_fantasia or entity.canonical_name,
                        status=FieldStatus.VERIFIED,
                        confidence=max(0.85, remote_res.confidence),
                        checked_sources=list(dict.fromkeys([*((cur_trade.checked_sources if cur_trade else [])), remote_res.record.source])),
                    )
                cur_legal = attrs.get("legal_name")
                attrs["legal_name"] = FieldAttribute(
                    field="legal_name",
                    value=rfb_legal,
                    status=FieldStatus.VERIFIED,
                    confidence=max(0.92, remote_res.confidence),
                    checked_sources=list(dict.fromkeys([*((cur_legal.checked_sources if cur_legal else [])), remote_res.record.source])),
                    evidence=[
                        FieldEvidence(
                            source=remote_res.record.source,
                            provenance_family="receita_federal",
                            method="cnpj_lookup",
                            observed_value=rfb_legal,
                            persistable=True,
                        )
                    ],
                )
            trace.append(
                SourceExecutionLog(
                    gap="economic_registry",
                    source="cnpj_remote_api",
                    status="consulted",
                    reason="valid_cnpj_economic_gap",
                    resolved_fields=[k for k in ("legal_name", "share_capital", "cnae_main", "company_size", "registration_status") if attrs.get(k) and attrs[k].value],
                )
            )

        website_attr = attrs.get("website") or FieldAttribute(field="website")
        website_classification = "unknown_url"
        raw_site_val = str(website_attr.value).strip() if website_attr.value else ""
        if raw_site_val:
            site_cls = classify_digital_url(raw_site_val)
            website_classification = site_cls.category
            if not site_cls.is_own_institutional_site:
                # Preserve third-party URLs as presence evidence; never treat as institutional website.
                _record_third_party(raw_site_val, source_name="website_field")
                if site_cls.category == "social_network" and site_cls.platform:
                    cur_soc = dict((attrs.get("social_profiles") or FieldAttribute(field="social_profiles")).value or {})
                    cur_soc.setdefault(site_cls.platform, raw_site_val)
                    attrs["social_profiles"] = FieldAttribute(
                        field="social_profiles",
                        value=cur_soc,
                        status=FieldStatus.UNVERIFIED,
                        confidence=0.75,
                    )
                website_attr = FieldAttribute(
                    field="website",
                    value=None,
                    status=FieldStatus.NOT_FOUND,
                    confidence=0.5,
                    checked_sources=list(website_attr.checked_sources) or ["url_classifier"],
                )
                attrs["website"] = website_attr
        verified_site = (
            str(website_attr.value)
            if website_attr.value
            and website_attr.status in (FieldStatus.VERIFIED, FieldStatus.UNVERIFIED)
            and classify_digital_url(str(website_attr.value)).is_own_institutional_site
            else None
        )
        _emit(
            "business.updated",
            {
                "entity_id": entity.entity_id,
                "website": verified_site,
                "website_status": website_attr.status.value,
                "website_classification": website_classification,
                "city": (attrs.get("city") or FieldAttribute(field="city")).value,
                "state": (attrs.get("state") or FieldAttribute(field="state")).value,
                "cnpj": (attrs.get("cnpj") or FieldAttribute(field="cnpj")).value,
            },
        )
        if website_attr.status == FieldStatus.VERIFIED and verified_site:
            _emit(
                "evidence.verified",
                {
                    "entity_id": entity.entity_id,
                    "field": "website",
                    "value": verified_site,
                    "confidence": website_attr.confidence,
                },
            )

        # ------------------------------------------------------------------
        # Step D: UX/Performance (Lighthouse graceful degradation -> QuickScanner)
        # ------------------------------------------------------------------
        quick_rep: QuickScanReport | None = None
        if verified_site and not lighthouse_available:
            trace.append(
                SourceExecutionLog(
                    gap="ux_performance",
                    source="lighthouse_local",
                    status="unavailable",
                    reason="lighthouse_not_installed_fallback_quick_scanner",
                )
            )
        if auto_quick_scan and verified_site and not _cancelled() and time.monotonic() < entity_deadline:
            attempted.add(("ux_performance", "quick_scanner"))
            _emit("analysis.started", {"entity_id": entity.entity_id, "url": verified_site, "mode": "quick_scan"})
            t_qs = time.monotonic()
            quick_rep = self.quick_scanner.scan(verified_site)
            qs_latency_ms = round((time.monotonic() - t_qs) * 1000.0, 2)
            # If the institutional domain redirected to a third-party platform, demote it safely.
            if quick_rep.status == "ok" and quick_rep.final_url:
                final_cls = classify_digital_url(quick_rep.final_url)
                if not final_cls.is_own_institutional_site:
                    _record_third_party(quick_rep.final_url, source_name="quick_scan_redirect")
                    if final_cls.category == "social_network" and final_cls.platform:
                        cur_soc = dict((attrs.get("social_profiles") or FieldAttribute(field="social_profiles")).value or {})
                        cur_soc.setdefault(final_cls.platform, quick_rep.final_url)
                        attrs["social_profiles"] = FieldAttribute(
                            field="social_profiles",
                            value=cur_soc,
                            status=FieldStatus.VERIFIED,
                            confidence=0.85,
                            checked_sources=["quick_scanner"],
                        )
                    prev_checked = list((attrs.get("website") or FieldAttribute(field="website")).checked_sources)
                    if "quick_scanner" not in prev_checked:
                        prev_checked.append("quick_scanner")
                    attrs["website"] = FieldAttribute(
                        field="website",
                        value=None,
                        status=FieldStatus.NOT_FOUND,
                        checked_sources=prev_checked,
                    )
                    verified_site = None
                    website_classification = final_cls.category
                    quick_rep = None
                    trace.append(
                        SourceExecutionLog(
                            gap="ux_performance",
                            source="quick_scanner",
                            status="skipped",
                            reason=f"redirected_to_third_party:{final_cls.category}",
                            latency_ms=qs_latency_ms,
                        )
                    )
            if quick_rep is not None:
                trace.append(
                    SourceExecutionLog(
                        gap="ux_performance",
                        source="quick_scanner",
                        status="consulted" if quick_rep.status == "ok" else "blocked" if quick_rep.status == "blocked" else "unavailable",
                        reason=f"quick_scan:{quick_rep.status}",
                        resolved_fields=["seo_score", "conversion_score"] if quick_rep.status == "ok" else [],
                        latency_ms=qs_latency_ms,
                    )
                )
                _emit(
                    "analysis.completed",
                    {
                        "entity_id": entity.entity_id,
                        "url": verified_site,
                        "status": quick_rep.status,
                        "seo_score": quick_rep.seo_score,
                    },
                )

        site_collection: CollectedSourceResult | None = None
        sources_checked: list[str] = []
        sources_blocked: list[str] = []
        raw_reports: list[CollectedReport | dict[str, Any]] = []

        if self.collector is not None and verified_site and not _cancelled() and time.monotonic() < entity_deadline:
            attempted.add(("digital_features", "official_website"))
            rem_site = max(1.0, entity_deadline - time.monotonic())
            site_budget = profile.budget.model_copy(
                update={"timeout_seconds": min(profile.budget.timeout_seconds, rem_site)}
            )
            t_site = time.monotonic()
            site_collection = self.collector.collect_url(
                verified_site,
                source="official_website",
                budget=site_budget,
            )
            site_ms = round((time.monotonic() - t_site) * 1000.0, 2)
            sources_checked.append("official_website")
            if site_collection.status == "blocked":
                sources_blocked.append("official_website")
                trace.append(
                    SourceExecutionLog(
                        gap="digital_features",
                        source="official_website",
                        status="blocked",
                        reason=site_collection.notes or "blocked_or_anti_bot",
                        latency_ms=site_ms,
                    )
                )
            else:
                trace.append(
                    SourceExecutionLog(
                        gap="digital_features",
                        source="official_website",
                        status="consulted",
                        reason=f"engine:{site_collection.engine_used}",
                        resolved_fields=["feature_signals"],
                        latency_ms=site_ms,
                    )
                )
                if site_collection.reports:
                    raw_reports.extend(site_collection.reports)

        # Validate domain-to-company association before confirming professional_site=verified.
        domain_identity_ok = website_attr.status == FieldStatus.VERIFIED and bool(verified_site)
        if verified_site and not domain_identity_ok:
            if site_collection is not None and site_collection.status == "ok":
                page_ext = PageExtraction(
                    url=site_collection.url or verified_site,
                    title=site_collection.title,
                    description=site_collection.description,
                    text_excerpt=site_collection.text_excerpt,
                    json_ld=site_collection.json_ld,
                    emails=site_collection.emails,
                    phones=site_collection.phones,
                    cnpjs=site_collection.cnpjs,
                )
                id_score = validate_domain_identity(verified_site, page_ext, _build_cand())
                domain_identity_ok = id_score >= 0.45
            elif quick_rep is not None and quick_rep.status == "ok":
                page_ext = PageExtraction(
                    url=quick_rep.final_url or verified_site,
                    title=quick_rep.title,
                )
                id_score = validate_domain_identity(verified_site, page_ext, _build_cand())
                domain_identity_ok = id_score >= 0.45

        target_features = _build_feature_signals(
            website_status=website_attr.status,
            quick_scan=quick_rep,
            site_collection=site_collection,
            website_url=verified_site,
            domain_identity_verified=domain_identity_ok,
        )
        social_val = (attrs.get("social_profiles") or FieldAttribute(field="social_profiles")).value
        social_profiles = dict(social_val) if isinstance(social_val, dict) else {}
        if site_collection is not None and site_collection.social_profiles:
            for k, v in site_collection.social_profiles.items():
                social_profiles.setdefault(k, v)
                _record_third_party(v, source_name="official_website")
        for member in entity.members:
            if isinstance((member.extra or {}).get("social_profiles"), dict):
                for k, v in member.extra["social_profiles"].items():
                    social_profiles.setdefault(k, v)

        digital = DigitalIntelligence(
            website=verified_site,
            website_status=website_attr.status,
            website_classification=website_classification if verified_site else (
                "unknown_url" if website_classification == "official_website" else website_classification
            ),
            digital_maturity_score=_compute_digital_maturity_score(
                website_status=website_attr.status,
                quick_scan=quick_rep,
                features=target_features,
                social_profiles=social_profiles,
                third_party_presence=third_party_presence,
            ),
            feature_signals=target_features,
            verified_features_count=sum(1 for v in target_features.values() if v == "verified"),
            not_detected_features_count=sum(1 for v in target_features.values() if v == "not_detected"),
            absent_features_count=sum(1 for v in target_features.values() if v == "absent"),
            unknown_features_count=sum(1 for v in target_features.values() if v == "unknown"),
            quick_scan_status=quick_rep.status if quick_rep is not None else None,
            seo_score=quick_rep.seo_score if quick_rep is not None else None,
            conversion_score=quick_rep.conversion_score if quick_rep is not None else None,
            technologies=list(quick_rep.technologies) if quick_rep is not None else [],
            social_profiles=social_profiles,
            third_party_presence=third_party_presence,
            issues_count=len(quick_rep.issues) if quick_rep is not None else 0,
        )

        economic = _build_economic_intelligence(attrs, entity)

        # ------------------------------------------------------------------
        # Dimension 3: Customer Intelligence — Pass 1 (inline reviews + optional Place Details)
        # ------------------------------------------------------------------
        rating, reviews_count = _extract_entity_rating(entity, attrs)
        place_id: str | None = None
        member_reviews_found = False
        for member in entity.members:
            extra = member.extra or {}
            if place_id is None and extra.get("place_id"):
                place_id = str(extra["place_id"])
            reviews = extra.get("reviews")
            if isinstance(reviews, list) and reviews:
                member_reviews_found = True
                if member.source not in sources_checked:
                    sources_checked.append(member.source)
                for rev in reviews:
                    if isinstance(rev, dict):
                        raw_reports.append({**rev, "source": rev.get("source") or member.source})
                    elif isinstance(rev, CollectedReport):
                        raw_reports.append(rev)
            elif rating is not None and member.source == "google_places" and member.source not in sources_checked:
                sources_checked.append(member.source)

        if (
            not member_reviews_found
            and place_id
            and self.places_provider is not None
            and self.places_provider.config.requests.auto_fetch_reviews
            and not _cancelled()
        ):
            details_res = self.places_provider.get_place_details(
                place_id,
                include_reviews=True,
                search_id=session_id,
            )
            if details_res.get("used_google_places"):
                if "google_places" not in sources_checked:
                    sources_checked.append("google_places")
                for rev in details_res.get("reviews") or []:
                    if isinstance(rev, dict):
                        raw_reports.append({**rev, "source": "google_places"})

        pain_report = self.pain_engine.analyze(
            entity.entity_id,
            raw_reports,
            session_id=session_id,
            portfolio_pain_keys=portfolio_pain_keys,
            business_segment=segment_profile,
        )
        customer = CustomerIntelligence(
            rating=rating,
            reviews_count=reviews_count,
            sources_checked=list(sources_checked),
            sources_blocked=list(sources_blocked),
            raw_reports_count=len(raw_reports),
            pain_report=pain_report,
        )

        # ------------------------------------------------------------------
        # Dimension 4: Competitive Intelligence — Pass 1
        # ------------------------------------------------------------------
        peers: list[ResolvedEntity] = [
            p for p in (peer_entities or []) if p.entity_id != entity.entity_id
        ][: self.max_competitors]

        competitor_entries: list[CompetitorBenchmarkEntry] = []
        if peers:
            for peer in peers:
                if _cancelled():
                    break
                p_attrs = dict(peer.field_attributes)
                p_site_attr = p_attrs.get("website") or FieldAttribute(field="website")
                p_url = (
                    str(p_site_attr.value)
                    if p_site_attr.value and p_site_attr.status in (FieldStatus.VERIFIED, FieldStatus.UNVERIFIED)
                    else None
                )
                p_rating, p_rev_count = _extract_entity_rating(peer, p_attrs)
                p_features = default_unknown_features()
                if (
                    self.collector is not None
                    and p_url
                    and classify_digital_url(p_url).is_own_institutional_site
                    and time.monotonic() < entity_deadline
                ):
                    rem_peer = max(1.0, entity_deadline - time.monotonic())
                    peer_budget = profile.budget.model_copy(
                        update={"timeout_seconds": min(profile.budget.timeout_seconds, rem_peer, 10.0)}
                    )
                    peer_res = self.collector.collect_url(
                        p_url,
                        source="official_website",
                        budget=peer_budget,
                    )
                    p_features = _build_feature_signals(
                        website_status=p_site_attr.status,
                        quick_scan=None,
                        site_collection=peer_res,
                        website_url=p_url,
                    )
                competitor_entries.append(
                    CompetitorBenchmarkEntry(
                        competitor_name=peer.canonical_name,
                        competitor_url=p_url,
                        is_target=False,
                        rating=p_rating,
                        reviews_count=p_rev_count,
                        features=p_features,
                    )
                )
        elif self.places_provider is not None and self.max_competitors > 0 and not _cancelled():
            lat = entity.members[0].lat
            lon = entity.members[0].lon
            if lat is not None and lon is not None:
                nearby = self.places_provider.search_nearby(
                    lat,
                    lon,
                    limit=self.max_competitors + 1,
                    search_id=session_id,
                )
                for cand_peer in (nearby.get("candidates") or []):
                    if cand_peer.name.casefold() == entity.canonical_name.casefold():
                        continue
                    if len(competitor_entries) >= self.max_competitors:
                        break
                    p_extra = cand_peer.extra or {}
                    p_features = default_unknown_features()
                    if self.collector is not None and cand_peer.website:
                        peer_res = self.collector.collect_url(
                            cand_peer.website,
                            source="official_website",
                            budget=profile.budget,
                        )
                        p_features = _build_feature_signals(
                            website_status=FieldStatus.UNVERIFIED,
                            quick_scan=None,
                            site_collection=peer_res,
                        )
                    competitor_entries.append(
                        CompetitorBenchmarkEntry(
                            competitor_name=cand_peer.name,
                            competitor_url=cand_peer.website,
                            is_target=False,
                            rating=_parse_float(p_extra.get("rating")),
                            reviews_count=_parse_int(p_extra.get("user_rating_count") or p_extra.get("reviews_count")),
                            features=p_features,
                        )
                    )

        competitive = _build_competitive_intelligence(
            segment_profile=segment_profile,
            target_name=entity.canonical_name,
            target_url=verified_site,
            target_rating=rating,
            target_reviews_count=reviews_count,
            target_features=target_features,
            competitor_entries=competitor_entries,
        )

        # ------------------------------------------------------------------
        # Sufficiency Gate & bounded complementary collection (fail-closed)
        # ------------------------------------------------------------------
        complementary_candidates = self._gather_complementary_urls(entity, attrs, segment_profile)
        bounded_complementary = complementary_candidates[: self.max_complementary_sources]
        remaining_labels = [f"{src}:{url}" for src, url in bounded_complementary]

        sufficiency = self.sufficiency_gate.evaluate(
            digital=digital,
            customer=customer,
            economic=economic,
            competitive=competitive,
            remaining_steps=remaining_labels,
        )

        if (
            not sufficiency.sufficient
            and self.collector is not None
            and bounded_complementary
            and not _cancelled()
        ):
            eligible_comp: list[tuple[str, str]] = []
            for src, url in bounded_complementary:
                if ("customer_pains", src) in attempted:
                    continue
                attempted.add(("customer_pains", src))
                eligible_comp.append((src, url))

            rem_before_comp = entity_deadline - time.monotonic()
            if rem_before_comp <= 1.0:
                for src, _url in eligible_comp:
                    trace.append(
                        SourceExecutionLog(
                            gap="customer_pains",
                            source=src,
                            status="unavailable",
                            reason="entity_budget_exhausted",
                        )
                    )
                eligible_comp = []

            def _fetch_comp(src: str, url: str) -> tuple[str, CollectedSourceResult, float]:
                rem_now = max(1.0, entity_deadline - time.monotonic())
                is_social = src in ("instagram", "facebook", "linkedin")
                cap = min(profile.budget.timeout_seconds, self.social_source_timeout_seconds, rem_now) if is_social else min(profile.budget.timeout_seconds, rem_now)
                comp_budget = profile.budget.model_copy(update={"timeout_seconds": max(1.0, cap)})
                t_c = time.monotonic()
                res_c = self.collector.collect_url(url, source=src, budget=comp_budget)
                return src, res_c, round((time.monotonic() - t_c) * 1000.0, 2)

            comp_results: list[tuple[str, CollectedSourceResult, float]] = []
            if len(eligible_comp) >= 2 and rem_before_comp > 2.0:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures = [pool.submit(_fetch_comp, s, u) for s, u in eligible_comp]
                    for fut in as_completed(futures):
                        if _cancelled():
                            break
                        comp_results.append(fut.result())
            else:
                for src, url in eligible_comp:
                    if _cancelled():
                        break
                    if entity_deadline - time.monotonic() <= 1.0:
                        trace.append(
                            SourceExecutionLog(
                                gap="customer_pains",
                                source=src,
                                status="unavailable",
                                reason="entity_budget_exhausted",
                            )
                        )
                        continue
                    comp_results.append(_fetch_comp(src, url))

            fetched_any = bool(comp_results)
            for src, comp_res, comp_ms in comp_results:
                if src not in sources_checked:
                    sources_checked.append(src)
                if comp_res.status == "blocked":
                    if src not in sources_blocked:
                        sources_blocked.append(src)
                    trace.append(
                        SourceExecutionLog(
                            gap="customer_pains",
                            source=src,
                            status="blocked",
                            reason=comp_res.notes or "blocked_or_anti_bot",
                            latency_ms=comp_ms,
                        )
                    )
                    continue
                trace.append(
                    SourceExecutionLog(
                        gap="customer_pains",
                        source=src,
                        status="consulted",
                        reason=f"engine:{comp_res.engine_used}",
                        resolved_fields=["pain_report"] if comp_res.reports else [],
                        latency_ms=comp_ms,
                    )
                )
                if comp_res.reports:
                    raw_reports.extend(comp_res.reports)
            if fetched_any:
                pain_report = self.pain_engine.analyze(
                    entity.entity_id,
                    raw_reports,
                    session_id=session_id,
                    portfolio_pain_keys=portfolio_pain_keys,
                    business_segment=segment_profile,
                )
                customer = CustomerIntelligence(
                    rating=rating,
                    reviews_count=reviews_count,
                    sources_checked=list(sources_checked),
                    sources_blocked=list(sources_blocked),
                    raw_reports_count=len(raw_reports),
                    pain_report=pain_report,
                )
                sufficiency = self.sufficiency_gate.evaluate(
                    digital=digital,
                    customer=customer,
                    economic=economic,
                    competitive=competitive,
                    remaining_steps=[],
                )
        elif sufficiency.sufficient and remaining_labels:
            for step_label in remaining_labels:
                src_name = step_label.split(":", 1)[0]
                trace.append(
                    SourceExecutionLog(
                        gap="customer_pains",
                        source=src_name,
                        status="skipped",
                        reason="early_stop:sufficiency_gate",
                    )
                )

        gaps_remaining = self._detect_gaps(
            attrs,
            quick_rep=quick_rep,
            site_collection=site_collection,
            raw_reports_count=len(raw_reports),
            rating=rating,
            competitors_count=competitive.competitors_analyzed,
        )

        return FourDimensionResearchResult(
            entity_id=entity.entity_id,
            session_id=session_id,
            segment_profile=segment_profile,
            digital=digital,
            customer=customer,
            economic=economic,
            competitive=competitive,
            sufficiency=sufficiency,
            field_attributes=attrs,
            quick_scan=quick_rep,
            gaps_initial=gaps_initial,
            gaps_remaining=gaps_remaining,
            investigation_trace=trace,
            lighthouse_available=lighthouse_available,
            llm_tokens_used=0,
        )
