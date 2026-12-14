"""Typed Spector records. Operational Core Evidence and Conversation remain separate."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from backend.contracts.common import BaseContract, make_id, utc_now


class Entity(BaseContract):
    id: str = Field(default_factory=lambda: make_id("spc"), min_length=1)
    created_at: datetime = Field(default_factory=utc_now)


class MutableEntity(Entity):
    updated_at: datetime = Field(default_factory=utc_now)


class Campaign(MutableEntity):
    name: str = Field(min_length=1)
    description: str = ""
    objective: str = ""
    target_market: str = ""
    target_region: str = ""
    target_business_types: list[str] = Field(default_factory=list)
    target_profile: dict[str, Any] = Field(default_factory=dict)
    service_ids: list[str] = Field(default_factory=list)
    status: Literal["draft", "active", "paused", "completed", "cancelled"] = "draft"
    configuration: dict[str, Any] = Field(default_factory=dict)
    completed_at: datetime | None = None


class Company(MutableEntity):
    legal_name: str = Field(min_length=1)
    trade_name: str | None = None
    document_number: str | None = None
    website: str | None = None
    industry: str | None = None
    description: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    phone: str | None = None
    email: str | None = None
    social_profiles: dict[str, str] = Field(default_factory=dict)
    source_status: Literal["unknown", "observed", "verified"] = "unknown"
    company_type: str | None = None
    legal_nature: str | None = None
    company_size: str | None = None
    tax_regime: str | None = None
    share_capital: float | None = None
    revenue_info: str | None = None
    revenue_source: Literal["observado", "estimativa_porte", "nao_informado"] | None = None
    employee_count_info: str | None = None
    employee_count_source: Literal["observado", "nao_informado"] | None = None
    owner_full_name: str | None = None
    partners: list[dict[str, str]] = Field(default_factory=list)
    cnae_main: str | None = None
    cnae_description: str | None = None
    registration_status: str | None = None
    founded_at: str | None = None
    maps_url: str | None = None
    maps_category: str | None = None
    enrichment_status: Literal["pending", "maps_only", "partial", "enriched"] = "pending"
    enrichment_sources: list[str] = Field(default_factory=list)
    maps_rating: float | None = Field(default=None, ge=0.0, le=5.0)
    maps_reviews_count: int | None = Field(default=None, ge=0)
    website_status: Literal["unknown", "no_website", "social_only", "broken_website", "has_website"] = "unknown"
    website_checked_at: str | None = None
    offer_eligible: bool = False
    offer_reason: str | None = None
    field_attributes: dict[str, Any] = Field(default_factory=dict)


class Contact(MutableEntity):
    company_id: str
    name: str = Field(min_length=1)
    role: str | None = None
    email: str | None = None
    phone: str | None = None
    channel: str | None = None
    profile_url: str | None = None
    source_id: str | None = None
    verification_status: Literal["unknown", "observed", "verified"] = "unknown"
    consent_status: Literal["unknown", "granted", "denied", "withdrawn"] = "unknown"


class Evidence(Entity):
    company_id: str
    campaign_id: str | None = None
    source_url: str | None = None
    source_type: str = Field(min_length=1)
    title: str = ""
    extracted_content: str = ""
    relevant_excerpt: str = ""
    evidence_type: str = Field(min_length=1)
    confidence: float = Field(ge=0, le=1)
    observed_at: datetime = Field(default_factory=utc_now)
    published_at: datetime | None = None
    expires_at: datetime | None = None
    verification_status: Literal["verified", "observed", "not_found", "unknown", "conflicting", "outdated"] = "unknown"


class ProblemHypothesis(MutableEntity):
    company_id: str
    campaign_id: str
    title: str = Field(min_length=1)
    description: str = ""
    problem_category: str | None = None
    supporting_evidence: list[str] = Field(default_factory=list)
    impact_hypothesis: str | None = None
    confidence: float = Field(ge=0, le=1)
    verification_status: Literal["hypothesis", "observed", "verified", "rejected"] = "hypothesis"
    suggested_solution: str | None = None


class LeadQualification(MutableEntity):
    company_id: str
    campaign_id: str
    fit_score: float = Field(ge=0, le=100)
    need_score: float = Field(ge=0, le=100)
    timing_score: float = Field(ge=0, le=100)
    evidence_score: float = Field(ge=0, le=100)
    overall_score: float = Field(ge=0, le=100)
    qualification_status: Literal["unqualified", "review", "qualified", "discarded"] = "review"
    rationale: str = ""
    missing_information: list[str] = Field(default_factory=list)


class OutreachDraft(MutableEntity):
    company_id: str
    contact_id: str | None = None
    campaign_id: str
    service_id: str | None = None
    problem_hypothesis_id: str | None = None
    message: str = Field(min_length=1)
    channel: str = Field(min_length=1)
    personalization_context: dict[str, Any] = Field(default_factory=dict)
    approval_status: Literal["draft", "pending", "approved", "rejected", "revoked"] = "draft"
    approved_by: str | None = None
    approved_at: datetime | None = None
    sent_at: datetime | None = None


class Conversation(MutableEntity):
    company_id: str
    contact_id: str | None = None
    campaign_id: str
    channel: str = Field(min_length=1)
    external_conversation_id: str | None = None
    status: Literal["open", "paused", "human", "closed"] = "open"
    assigned_to: str | None = None
    current_agent_state: dict[str, Any] = Field(default_factory=dict)
    last_interaction_at: datetime | None = None


class ConversationMessage(Entity):
    conversation_id: str
    direction: Literal["inbound", "outbound"]
    content: str = Field(min_length=1)
    external_message_id: str | None = None
    delivery_status: Literal["unknown", "queued", "sent", "delivered", "read", "failed"] = "unknown"
    sender_type: Literal["human", "agent", "contact"]
    sent_at: datetime | None = None
    received_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class Handoff(Entity):
    conversation_id: str
    reason: str = Field(min_length=1)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    summary: str = ""
    suggested_response: str | None = None
    status: Literal["pending", "accepted", "resolved", "cancelled"] = "pending"
    resolved_at: datetime | None = None


class Service(MutableEntity):
    name: str = Field(min_length=1)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    short_description: str = ""
    full_description: str = ""
    category: str | None = None
    target_market: str | None = None
    ideal_customer_profile: str | None = None
    problems_solved: list[str] = Field(default_factory=list)
    benefits: list[str] = Field(default_factory=list)
    deliverables: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    pricing_model: str | None = None
    pricing_information: str | None = None
    case_studies: list[str] = Field(default_factory=list)
    sales_arguments: list[str] = Field(default_factory=list)
    objections: list[str] = Field(default_factory=list)
    responses_to_objections: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    status: Literal["draft", "active", "archived"] = "draft"


class ServiceVersion(Entity):
    service_id: str
    version: int = Field(ge=1)
    snapshot: dict[str, Any]
    change_description: str = ""


Record = (Campaign | Company | Contact | Evidence | ProblemHypothesis | LeadQualification |
          OutreachDraft | Conversation | ConversationMessage | Handoff | Service | ServiceVersion)
