"""Contracts and segment investigation profiles for deterministic SPECTOR collectors."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from backend.contracts.common import BaseContract

FeatureState = Literal["verified", "not_detected", "absent", "unknown"]

FEATURE_KEYS: tuple[str, ...] = (
    "professional_site",
    "online_booking",
    "automated_support",
    "client_portal",
    "auto_reminders",
    "business_whatsapp",
)


def default_unknown_features() -> dict[str, FeatureState]:
    return {key: "unknown" for key in FEATURE_KEYS}


class CollectionBudget(BaseContract):
    """Hard deterministic resource caps for any single-source collection."""

    max_steps: int = Field(default=8, ge=1, le=50)
    max_pages: int = Field(default=4, ge=1, le=20)
    timeout_seconds: float = Field(default=20.0, ge=1.0, le=120.0)
    max_html_bytes: int = Field(default=1_048_576, ge=4096, le=5_242_880)


class CollectedReport(BaseContract):
    """Normalized customer review or complaint excerpt (author PII minimized via hash)."""

    source: str
    source_url: str | None = None
    author_hash: str | None = None
    rating: float | None = None
    published_at: str | None = None
    text: str
    is_negative: bool = False
    resolved_by_company: bool | None = None


class CollectedSourceResult(BaseContract):
    """Unified output produced by both httpx+bs4 and deterministic browser-use collectors."""

    source: str
    url: str
    engine_used: Literal["httpx_bs4", "browser_use_deterministic", "none"] = "none"
    status: Literal["ok", "js_required", "blocked", "unavailable", "invalid_url"]
    http_status: int | None = None
    latency_ms: float = 0.0
    rss_delta_mb: float | None = None
    title: str = ""
    description: str = ""
    text_excerpt: str = ""
    json_ld: list[dict[str, Any]] = Field(default_factory=list)
    emails: list[str] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)
    whatsapp_links: list[str] = Field(default_factory=list)
    social_profiles: dict[str, str] = Field(default_factory=dict)
    cnpjs: list[str] = Field(default_factory=list)
    feature_signals: dict[str, FeatureState] = Field(default_factory=default_unknown_features)
    reports: list[CollectedReport] = Field(default_factory=list)
    notes: str = ""


class InvestigationProfile(BaseContract):
    """Ordered priority sources and budget per business segment."""

    key: str
    label: str
    priority_sources: list[str]
    budget: CollectionBudget = Field(default_factory=CollectionBudget)


SEGMENT_PROFILES: dict[str, InvestigationProfile] = {
    "default": InvestigationProfile(
        key="default",
        label="Perfil Geral",
        priority_sources=[
            "official_website",
            "google_maps",
            "reclame_aqui",
            "consumidor_gov",
            "instagram",
            "facebook",
            "linkedin",
        ],
        budget=CollectionBudget(max_steps=8, max_pages=4, timeout_seconds=20.0),
    ),
    "healthcare_dental": InvestigationProfile(
        key="healthcare_dental",
        label="Saúde e Odontologia",
        priority_sources=[
            "official_website",
            "google_maps",
            "instagram",
            "reclame_aqui",
            "facebook",
            "consumidor_gov",
        ],
        budget=CollectionBudget(max_steps=10, max_pages=5, timeout_seconds=25.0),
    ),
    "food_hospitality": InvestigationProfile(
        key="food_hospitality",
        label="Restaurantes, Hotéis e Turismo",
        priority_sources=[
            "google_maps",
            "tripadvisor",
            "instagram",
            "official_website",
            "reclame_aqui",
            "facebook",
        ],
        budget=CollectionBudget(max_steps=10, max_pages=5, timeout_seconds=25.0),
    ),
    "retail_ecommerce": InvestigationProfile(
        key="retail_ecommerce",
        label="Varejo e E-commerce",
        priority_sources=[
            "official_website",
            "reclame_aqui",
            "consumidor_gov",
            "trustpilot",
            "app_store",
            "google_maps",
            "instagram",
        ],
        budget=CollectionBudget(max_steps=10, max_pages=5, timeout_seconds=25.0),
    ),
    "services_b2b": InvestigationProfile(
        key="services_b2b",
        label="Serviços B2B e Escritórios",
        priority_sources=[
            "official_website",
            "linkedin",
            "google_maps",
            "reclame_aqui",
            "trustpilot",
            "instagram",
        ],
        budget=CollectionBudget(max_steps=8, max_pages=4, timeout_seconds=20.0),
    ),
}
