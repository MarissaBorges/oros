import csv
from decimal import Decimal, InvalidOperation
import io
import ipaddress
import json
import logging
import os
import re
import shutil
import sqlite3
import threading
from pathlib import Path
from urllib.parse import urlsplit

from django.core import signing
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.views.decorators.csrf import csrf_exempt, csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from pydantic import ValidationError

from backend.app.bootstrap import get_application
import backend.app.bootstrap as _bootstrap_mod
from backend.config.config_manager import ConfigManager
from backend.contracts.common import make_id, utc_now
from backend.contracts.event_execution import EventModule
from backend.contracts.event_triggers import TriggerType
from backend.intelligence.credentials.manager import CredentialManager
from backend.research_runtime.connectors import SearchConnector
from .analytics import SpectorAnalytics
from .approvals import (
    ApprovalError,
    ApprovalNotFound,
    OutreachApprovalService,
    current_draft_version,
    draft_content_hash,
)
from .autonomous import (
    ensure_company_and_contact,
    list_pending_outreach_drafts,
    parse_delegate_intent,
    reject_outreach_draft,
)
from .billing.bigquery_zero_cost import BigQueryZeroCostController
from .billing.google_places.quota_manager import QuotaManager
from .business.discovery import MultiSourceDiscoveryOrchestrator
from .business.enrichment_engine import WebEnrichmentEngine
from .business.evidence import build_attributes_from_company, filter_persistable_attributes
from .business.opportunity_intelligence import QualifiedOpportunityEngine
from .business.pricing_engine import CommercialPricingConfig, PricingEngine
from .business.research_controller import ResearchController
from .business.service_catalog import ServiceCatalogRegistry, build_configured_service_catalog
from .collectors import HybridMultiSourceCollector
from .collectors.browser_use_collector import detect_chromium_path
from .campaigns import CampaignManager, CampaignNotFound
from .channels import ChannelDeliveryError, OutreachDispatcher, WhatsAppWebBotAdapter
from .conversations import ConversationManager
from .discovery import DiscoveryEngine
from .dossier import OpportunityDossierService, OpportunityNotFound
from .enrichment import (
    BRAZILIAN_STATES,
    CorporateEnrichmentService,
    GeoSearchScope,
    normalize_uf,
)
from .handoff import HandoffNotFound, HandoffService
from .models import Company, Contact, OutreachDraft
from .problem_detection import ProblemDetectionEngine
from .providers.bigquery_cnpj import BigQueryCNPJAdapter, BigQueryError
from .providers.brasilapi import BrasilAPICNPJProvider
from .providers.cnpj_local import CNPJIntelligenceService, LocalCNPJIndex
from .providers.ibge_municipality import (
    ibge_catalog_status,
    resolve_by_ibge_code,
    resolve_municipality_ibge,
)
from .providers.google_places import GooglePlacesDiscoveryProvider, GooglePlacesProvider
from .qualification import QualificationEngine
from .repository import SpectorRepository
from .runtime import SpectorBIRuntime, sanitize_dossier_for_client
from .security import OperatorPrincipal, SpectorAuthError, SpectorPermissionError, SpectorSecurityService
from .services import ServiceCatalog, ServiceConflict, ServiceNotFound
from .strategy import SalesStrategyEngine

logger = logging.getLogger(__name__)


@require_GET
def status(request):
    enabled = ConfigManager().load().spector.enabled
    logger.debug("Spector status requested: enabled=%s", enabled)
    return JsonResponse({"module": "spector", "enabled": enabled})


def _catalog() -> ServiceCatalog:
    return ServiceCatalog(get_application().spector_repository)


def _campaigns() -> CampaignManager:
    app = get_application()
    if app.spector_campaigns is not None:
        return app.spector_campaigns
    return CampaignManager(app.spector_repository)


def _approvals() -> OutreachApprovalService:
    app = get_application()
    if app.spector_approvals is not None:
        return app.spector_approvals
    return OutreachApprovalService(
        app.spector_repository,
        approval_manager=app.approval_manager,
        campaigns=_campaigns(),
    )


def _channels() -> OutreachDispatcher:
    app = get_application()
    if app.spector_channels is not None:
        return app.spector_channels
    return OutreachDispatcher(app.spector_repository, _approvals(), campaigns=_campaigns())


def _handoffs() -> HandoffService:
    app = get_application()
    if app.spector_handoff is not None:
        return app.spector_handoff
    channels = _channels()
    conversations = app.spector_conversations or ConversationManager(
        app.spector_repository,
        channels,
        campaigns=_campaigns(),
        inference=getattr(app, "spector_inference", None),
    )
    return HandoffService(
        app.spector_repository, conversations, channels, campaigns=_campaigns()
    )


def _analytics() -> SpectorAnalytics:
    app = get_application()
    if app.spector_analytics is not None:
        return app.spector_analytics
    return SpectorAnalytics(app.spector_repository)


def _security() -> SpectorSecurityService:
    app = get_application()
    if app.spector_security is not None:
        return app.spector_security
    return SpectorSecurityService(app.spector_repository)


_SESSION_COOKIE = "spector_session"
_SESSION_SALT = "spector.session"
_SESSION_MAX_AGE = 86400 * 7


def _dossier() -> OpportunityDossierService:
    app = get_application()
    if app.spector_dossier is not None:
        return app.spector_dossier
    detector = app.spector_problem_detection or ProblemDetectionEngine(app.spector_repository)
    qualifier = app.spector_qualification or QualificationEngine(app.spector_repository, detector)
    strategy = app.spector_strategy or SalesStrategyEngine(app.spector_repository, qualifier)
    return OpportunityDossierService(
        app.spector_repository,
        _campaigns(),
        detector,
        qualifier,
        strategy,
        approvals=_approvals(),
    )


def _discovery() -> DiscoveryEngine:
    app = get_application()
    if app.spector_discovery is not None:
        return app.spector_discovery
    return DiscoveryEngine(app.spector_repository)


def _enrichment() -> CorporateEnrichmentService:
    app = get_application()
    tools = app.spector_agents.tools if getattr(app, "spector_agents", None) is not None else None
    return CorporateEnrichmentService(
        app.spector_repository,
        tool_registry=tools,
        config=app.context.config_manager,
    )


_BQ_IMPORT_LOCK = threading.Lock()
_BQ_IMPORT_STATE: dict = {
    "running": False,
    "stage": "idle",
    "uf": "",
    "municipality_ibge": "",
    "municipality_name": "",
    "records_imported": 0,
    "estimated_bytes": None,
    "processed_bytes": None,
    "billed_bytes": None,
    "error": None,
    "updated_at": None,
}

_RFB_IMPORT_LOCK = threading.Lock()
_RFB_IMPORT_STATE: dict = {
    "running": False,
    "stage": "idle",
    "competencia": "",
    "file": "",
    "current": 0,
    "total": 0,
    "records_imported": 0,
    "capitals_count": 0,
    "error": None,
    "updated_at": None,
}


def _resolve_repo_path(raw_path: str, default_rel: str) -> Path:
    target = Path(str(raw_path or default_rel).strip())
    if not target.is_absolute():
        target = Path(__file__).resolve().parents[2] / target
    return target


def _cnpj_local_path() -> Path:
    raw = get_application().context.config_manager.get().spector.cnpj_local_path
    return _resolve_repo_path(raw, "data/spector-cnpj-local.sqlite3")


def _cnpj_local_health() -> dict:
    return LocalCNPJIndex.inspect_health(_cnpj_local_path())


def _bigquery_adapter() -> BigQueryCNPJAdapter:
    bq_cfg = get_application().context.config_manager.get().spector.bigquery
    quota_path = _resolve_repo_path(bq_cfg.quota_db_path, "data/spector-bigquery-quota.sqlite3")
    controller = BigQueryZeroCostController(
        quota_path,
        monthly_free_limit_bytes=bq_cfg.monthly_free_limit_bytes,
        safety_margin_percent=bq_cfg.safety_margin_percent,
        max_bytes_per_query=bq_cfg.max_bytes_per_query,
        sandbox_only=bq_cfg.sandbox_only,
        allow_paid_queries=False,
    )
    return BigQueryCNPJAdapter(
        enabled=bq_cfg.enabled,
        project_id=bq_cfg.project_id,
        credentials_path=bq_cfg.credentials_path,
        dataset_project=bq_cfg.dataset_project,
        dataset_name=bq_cfg.dataset_name,
        quota_controller=controller,
    )


def _make_regional_cnpj_feeder():
    """Return a region-level feeder callable for ResearchController when auto_prepare_region is enabled."""
    bq_cfg = get_application().context.config_manager.get().spector.bigquery
    if not (bq_cfg.enabled and bq_cfg.auto_prepare_region):
        return None

    def _feed(uf: str, city: str) -> dict:
        match = resolve_municipality_ibge(city, uf)
        if match is None:
            return {"status": "unavailable", "reason": "ibge_municipality_not_resolved"}
        idx_path = _cnpj_local_path()
        if LocalCNPJIndex.open_existing(idx_path).has_regional_coverage(match.uf, match.ibge_code):
            return {"status": "reused_local", "index_path": str(idx_path), "municipality_ibge": match.ibge_code}
        res = _bigquery_adapter().import_region_to_local_index(
            index_path=idx_path,
            uf=match.uf,
            municipality_ibge=match.ibge_code,
            municipality_name=match.canonical_name,
            include_simples=bq_cfg.include_simples,
        )
        return {**res, "index_path": str(idx_path), "municipality_ibge": match.ibge_code}

    return _feed


def _bigquery_status_payload() -> dict:
    bq_cfg = get_application().context.config_manager.get().spector.bigquery
    adapter = _bigquery_adapter()
    payload = adapter.status(_cnpj_local_path())
    payload["ibge_catalog"] = ibge_catalog_status()
    payload["config"] = {
        "enabled": bq_cfg.enabled,
        "project_id": bq_cfg.project_id,
        "credentials_configured": bool(bq_cfg.credentials_path),
        "sandbox_only": bq_cfg.sandbox_only,
        "allow_paid_queries": False,
        "monthly_free_limit_bytes": bq_cfg.monthly_free_limit_bytes,
        "safety_margin_percent": bq_cfg.safety_margin_percent,
        "max_bytes_per_query": bq_cfg.max_bytes_per_query,
        "auto_prepare_region": bq_cfg.auto_prepare_region,
        "include_simples": bq_cfg.include_simples,
        "dataset_project": bq_cfg.dataset_project,
        "dataset_name": bq_cfg.dataset_name,
    }
    with _BQ_IMPORT_LOCK:
        payload["import_progress"] = dict(_BQ_IMPORT_STATE)
    return payload


def _resolve_local_cnpj_index() -> LocalCNPJIndex | None:
    health = _cnpj_local_health()
    if not health.get("available"):
        return None
    return LocalCNPJIndex.open_existing(Path(health["path"]))


def _gp_config_payload(gp_cfg) -> dict:
    return {
        "enabled": gp_cfg.enabled,
        "licensing_authorized": gp_cfg.licensing_authorized,
        "licensing_authorization_mode": gp_cfg.licensing_authorization_mode if gp_cfg.licensing_authorized else "none",
        "licensing_status": gp_cfg.licensing_status,
        "licensing_authorized_by": gp_cfg.licensing_authorized_by,
        "licensing_authorized_at": gp_cfg.licensing_authorized_at,
        "exclusive_billing_declared": gp_cfg.exclusive_billing_declared,
        "exclusive_billing_declared_by": gp_cfg.exclusive_billing_declared_by,
        "exclusive_billing_declared_at": gp_cfg.exclusive_billing_declared_at,
        "require_exclusive_billing_declaration": gp_cfg.billing.require_exclusive_billing_declaration,
        "billing_account_ref": gp_cfg.billing_account_ref,
        "billing_account_verified": False,
        "billing_account_is_placeholder": gp_cfg.is_placeholder_billing_ref,
        "billing_account_status": gp_cfg.billing_account_status,
        "mode": gp_cfg.billing.mode,
        "allow_paid_overage": gp_cfg.billing.allow_paid_overage,
        "safety_margin_percent": gp_cfg.billing.safety_margin_percent,
        "distribution_mode": gp_cfg.quotas.distribution_mode,
    }


def _spector_config_payload() -> dict:
    app = get_application()
    cfg = app.context.config_manager.get().spector
    pricing = cfg.pricing
    pricing_configured = (
        pricing.hourly_cost_brl is not None
        and pricing.target_margin_rate is not None
        and pricing.proportional_tax_rate is not None
    )
    chromium_path = detect_chromium_path()
    catalog_items = [
        {
            "service_id": spec.service_id,
            "enabled": spec.enabled,
            "name": spec.name,
            "category": spec.category,
            "description": spec.description,
            "requirements": list(spec.requirements),
            "limitations": list(spec.limitations),
            "pain_keys": list(spec.pain_keys),
            "implementation_hours_range": list(spec.implementation_hours_range),
            "monthly_maintenance_hours_range": list(spec.monthly_maintenance_hours_range),
        }
        for spec in build_configured_service_catalog(cfg.service_catalog_overrides, include_disabled=True).list_all()
    ]
    return {
        "enabled": cfg.enabled,
        "default_city": cfg.default_city,
        "default_state": normalize_uf(cfg.default_state),
        "default_region": cfg.default_region,
        "default_radius_km": cfg.default_radius_km,
        "default_country": cfg.default_country,
        "default_max_candidates": cfg.default_max_candidates,
        "default_min_rating": cfg.default_min_rating,
        "auto_enrich_corporate": cfg.auto_enrich_corporate,
        "auto_deep_scan": cfg.auto_deep_scan,
        "free_sources_only": cfg.free_sources_only,
        "auto_outreach": cfg.auto_outreach,
        "enabled_sources": list(cfg.enabled_sources),
        "google_places": _gp_config_payload(cfg.google_places),
        "pricing": {
            "hourly_cost_brl": pricing.hourly_cost_brl,
            "target_margin_rate": pricing.target_margin_rate,
            "proportional_tax_rate": pricing.proportional_tax_rate,
            "expenses_brl": pricing.expenses_brl,
            "setup_infra_brl": pricing.setup_infra_brl,
            "monthly_infra_brl": pricing.monthly_infra_brl,
            "integration_unit_cost_brl": pricing.integration_unit_cost_brl,
            "configured": pricing_configured,
        },
        "browser_use": {
            "version": "0.13.11",
            "chromium_path": chromium_path,
            "available": bool(chromium_path),
            "deterministic_zero_llm": True,
        },
        "cnpj_local": _cnpj_local_health(),
        "rfb_capitals": {**_RFB_IMPORT_STATE, "capitals_total": 27},
        "bigquery": _bigquery_status_payload(),
        "lighthouse": {
            "available": bool(shutil.which("lighthouse")),
            "fallback": "quick_scanner",
        },
        "service_catalog": catalog_items,
        "out_of_scope_items": list(cfg.out_of_scope_items),
    }


def _enabled() -> bool:
    if os.getenv("OROS_CFG__SPECTOR__ENABLED", "").strip() != "":
        return ConfigManager().load().spector.enabled
    if _bootstrap_mod._APP_SINGLETON is not None:
        return _bootstrap_mod._APP_SINGLETON.context.config_manager.get().spector.enabled
    return ConfigManager().load().spector.enabled


_TAILSCALE_CGNAT = ipaddress.ip_network("100.64.0.0/10")


def _local_only(request) -> bool:
    try:
        address = ipaddress.ip_address(request.META.get("REMOTE_ADDR", ""))
        hostname = (urlsplit("//" + request.get_host()).hostname or "").strip().lower()
    except ValueError:
        return False
    if address.is_loopback and hostname in {"localhost", "127.0.0.1", "::1"}:
        return True
    explicit_hosts = {
        h.strip().lower()
        for h in os.getenv("DJANGO_ALLOWED_HOSTS", "").split(",")
        if h.strip() and h.strip() not in {"*", "localhost", "127.0.0.1", "::1"}
    }
    return hostname in explicit_hosts and (address.is_loopback or address in _TAILSCALE_CGNAT)


def _availability_error(request, *, permission: str | None = None):
    if not _local_only(request):
        return JsonResponse({"error": "Local access only"}, status=403)
    if not _enabled():
        return JsonResponse({"error": "Spector disabled"}, status=404)
    if permission is None:
        return None
    auth_header = (request.META.get("HTTP_AUTHORIZATION") or "").strip()
    cookie_val = request.COOKIES.get(_SESSION_COOKIE)
    try:
        if auth_header.lower().startswith("bearer "):
            raw_token = auth_header[7:].strip()
            principal = _security().authorize(raw_token, permission)
        elif cookie_val:
            data = signing.loads(cookie_val, salt=_SESSION_SALT, max_age=_SESSION_MAX_AGE)
            token_id = data["token_id"] if isinstance(data, dict) else ""
            principal = _security().authorize_token_id(token_id, permission)
        else:
            raise SpectorAuthError("Authentication required")
    except (SpectorAuthError, signing.BadSignature, KeyError, TypeError) as exc:
        msg = str(exc) if isinstance(exc, SpectorAuthError) else "Authentication required"
        return JsonResponse({"error": msg}, status=401)
    except SpectorPermissionError as exc:
        return JsonResponse({"error": str(exc)}, status=403)
    request.spector_principal = principal
    return None


def _local_operator_or_rbac(request, *, permission: str):
    """Authorize local operator directly when no RBAC tokens are provisioned, or validate RBAC."""
    if not _local_only(request):
        return JsonResponse({"error": "Local access only"}, status=403)
    auth_header = (request.META.get("HTTP_AUTHORIZATION") or "").strip()
    cookie_val = request.COOKIES.get(_SESSION_COOKIE)
    if auth_header or cookie_val:
        try:
            if auth_header.lower().startswith("bearer "):
                principal = _security().authorize(auth_header[7:].strip(), permission)
            elif cookie_val:
                data = signing.loads(cookie_val, salt=_SESSION_SALT, max_age=_SESSION_MAX_AGE)
                token_id = data["token_id"] if isinstance(data, dict) else ""
                principal = _security().authorize_token_id(token_id, permission)
            else:
                raise SpectorAuthError("Authentication required")
        except (SpectorAuthError, signing.BadSignature, KeyError, TypeError) as exc:
            msg = str(exc) if isinstance(exc, SpectorAuthError) else "Authentication required"
            return JsonResponse({"error": msg}, status=401)
        except SpectorPermissionError as exc:
            return JsonResponse({"error": str(exc)}, status=403)
        request.spector_principal = principal
        return None

    app = get_application()
    with app.spector_repository.db.connect() as conn:
        has_tokens = conn.execute(
            "SELECT 1 FROM spector_operator_token WHERE revoked_at IS NULL LIMIT 1"
        ).fetchone()
    if has_tokens is not None:
        return JsonResponse({"error": "Authentication required"}, status=401)

    request.spector_principal = OperatorPrincipal(
        token_id="local-operator",
        label="Senhor",
        role="admin",
        permissions=["read", "write", "approve", "admin"],
    )
    return None


def _body(request) -> dict:
    if len(request.body) > 65536:
        raise ValueError("Request body too large")
    try:
        payload = json.loads(request.body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid JSON body") from exc
    if not isinstance(payload, dict):
        raise ValueError("JSON object required")
    return payload


def _error(exc: Exception) -> JsonResponse:
    if isinstance(exc, (ServiceNotFound, CampaignNotFound, OpportunityNotFound, ApprovalNotFound, HandoffNotFound)):
        status_code = 404
    elif isinstance(exc, (ServiceConflict, sqlite3.IntegrityError)) or (
        isinstance(exc, ApprovalError)
        and any(marker in str(exc) for marker in ("hash mismatch", "status=", "expired", "revoked"))
    ):
        status_code = 409
    else:
        status_code = 400
    return JsonResponse({"error": str(exc)}, status=status_code)


@csrf_protect
def auth_login(request):
    if error := _availability_error(request):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        token = payload.get("token")
        if not isinstance(token, str) or not token.strip():
            raise ValueError("token is required")
        principal = _security().authenticate(token)
    except SpectorAuthError as exc:
        return JsonResponse({"error": str(exc)}, status=401)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    response = JsonResponse({"authenticated": True, "principal": principal.model_dump()})
    signed = signing.dumps({"token_id": principal.token_id}, salt=_SESSION_SALT)
    response.set_cookie(
        _SESSION_COOKIE,
        signed,
        max_age=_SESSION_MAX_AGE,
        httponly=True,
        samesite="Strict",
    )
    return response


@csrf_protect
def auth_logout(request):
    if error := _availability_error(request):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    response = JsonResponse({"authenticated": False})
    response.delete_cookie(_SESSION_COOKIE, samesite="Strict")
    return response


@ensure_csrf_cookie
@require_GET
def services_page(request):
    if error := _availability_error(request):
        return error
    page = Path(__file__).resolve().parent / "services.html"
    return HttpResponse(page.read_text(encoding="utf-8"), content_type="text/html; charset=utf-8")


@csrf_protect
def services_collection(request):
    required_permission = "read" if request.method == "GET" else "write"
    if error := _availability_error(request, permission=required_permission):
        return error
    if request.method not in ("GET", "POST"):
        return JsonResponse({"error": "Use GET or POST"}, status=405)
    try:
        catalog = _catalog()
        if request.method == "POST":
            service = catalog.create(_body(request))
            return JsonResponse(service.model_dump(mode="json"), status=201)
        limit = int(request.GET.get("limit", "100"))
        services = catalog.search(request.GET.get("q", ""), campaign_id=request.GET.get("campaign_id"),
                                  include_archived=request.GET.get("include_archived") == "1", limit=limit)
        return JsonResponse({"services": [service.model_dump(mode="json") for service in services]})
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def service_detail(request, service_id: str):
    required_permission = "read" if request.method == "GET" else "write"
    if error := _availability_error(request, permission=required_permission):
        return error
    if request.method not in ("GET", "PATCH"):
        return JsonResponse({"error": "Use GET or PATCH"}, status=405)
    try:
        catalog = _catalog()
        if request.method == "GET":
            service = catalog.get(service_id)
        else:
            payload = _body(request)
            version = payload.pop("expected_version", None)
            if type(version) is not int:
                raise ValueError("expected_version integer required")
            service = catalog.update(service_id, payload, expected_version=version)
        return JsonResponse(service.model_dump(mode="json"))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def service_archive(request, service_id: str):
    if error := _availability_error(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        if set(payload) != {"expected_version"} or type(payload["expected_version"]) is not int:
            raise ValueError("expected_version integer required")
        service = _catalog().archive(service_id, expected_version=payload["expected_version"])
        return JsonResponse(service.model_dump(mode="json"))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@require_GET
def service_versions(request, service_id: str):
    if error := _availability_error(request, permission="read"):
        return error
    try:
        versions = _catalog().versions(service_id)
        return JsonResponse({"versions": [version.model_dump(mode="json") for version in versions]})
    except ServiceNotFound as exc:
        return _error(exc)


@ensure_csrf_cookie
@require_GET
def panel_page(request):
    if error := _availability_error(request):
        return error
    page = Path(__file__).resolve().parent / "dashboard.html"
    return HttpResponse(page.read_text(encoding="utf-8"), content_type="text/html; charset=utf-8")


@csrf_protect
def campaigns_collection(request):
    required_permission = "read" if request.method == "GET" else "write"
    if error := _availability_error(request, permission=required_permission):
        return error
    if request.method not in ("GET", "POST"):
        return JsonResponse({"error": "Use GET or POST"}, status=405)
    try:
        manager = _campaigns()
        if request.method == "POST":
            campaign = manager.create_campaign(_body(request))
            return JsonResponse(manager.get_campaign(campaign.id), status=201)
        limit = int(request.GET.get("limit", "100"))
        campaigns = manager.list_campaigns(
            status=request.GET.get("status") or None,
            query=request.GET.get("q", ""),
            limit=limit,
        )
        return JsonResponse({"campaigns": campaigns})
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def campaign_detail(request, campaign_id: str):
    required_permission = "read" if request.method == "GET" else "write"
    if error := _availability_error(request, permission=required_permission):
        return error
    if request.method not in ("GET", "PATCH"):
        return JsonResponse({"error": "Use GET or PATCH"}, status=405)
    try:
        manager = _campaigns()
        if request.method == "GET":
            return JsonResponse(manager.get_campaign(campaign_id))
        updated = manager.update_campaign(campaign_id, _body(request))
        return JsonResponse(manager.get_campaign(updated.id))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


def _campaign_action(request, campaign_id: str, action: str):
    if error := _availability_error(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        manager = _campaigns()
        campaign = getattr(manager, action)(campaign_id)
        return JsonResponse(manager.get_campaign(campaign.id))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def campaign_activate(request, campaign_id: str):
    return _campaign_action(request, campaign_id, "activate")


@csrf_protect
def campaign_pause(request, campaign_id: str):
    return _campaign_action(request, campaign_id, "pause")


@csrf_protect
def campaign_resume(request, campaign_id: str):
    return _campaign_action(request, campaign_id, "resume")


@csrf_protect
def campaign_cancel(request, campaign_id: str):
    return _campaign_action(request, campaign_id, "cancel")


@require_GET
def campaign_opportunities(request, campaign_id: str):
    if error := _availability_error(request, permission="read"):
        return error
    try:
        min_raw = request.GET.get("min_score")
        min_score = float(min_raw) if min_raw not in (None, "") else None
        limit = int(request.GET.get("limit", "100"))
        items = _campaigns().list_opportunities(
            campaign_id,
            state=request.GET.get("state") or None,
            priority=request.GET.get("priority") or None,
            min_score=min_score,
            query=request.GET.get("q", ""),
            limit=limit,
        )
        return JsonResponse({"opportunities": items})
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@require_GET
def campaign_events_stream(request, campaign_id: str):
    if error := _availability_error(request, permission="read"):
        return error
    try:
        after_id = int(request.GET.get("after_id", "0"))
        events = _campaigns().list_events(campaign_id, after_id=after_id, limit=200)
    except (ValueError, ValidationError) as exc:
        return _error(exc)

    def _stream():
        for event in events:
            payload = json.dumps(event, ensure_ascii=False)
            yield f"id: {event['id']}\nevent: spector\ndata: {payload}\n\n"
        if not events:
            yield ": heartbeat\n\n"

    response = StreamingHttpResponse(_stream(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    return response


@require_GET
def opportunity_dossier(request, campaign_id: str, company_id: str):
    if error := _availability_error(request, permission="read"):
        return error
    try:
        return JsonResponse(_dossier().get_dossier(campaign_id, company_id))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def opportunity_approve_review(request, campaign_id: str, company_id: str):
    if error := _availability_error(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        return JsonResponse(_dossier().approve_opportunity(campaign_id, company_id, notes=str(payload.get("notes", ""))))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def opportunity_discard(request, campaign_id: str, company_id: str):
    if error := _availability_error(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        return JsonResponse(_dossier().discard_opportunity(campaign_id, company_id, reason=str(payload.get("reason", ""))))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def opportunity_pause(request, campaign_id: str, company_id: str):
    if error := _availability_error(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        return JsonResponse(_dossier().pause_opportunity(campaign_id, company_id, reason=str(payload.get("reason", ""))))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def opportunity_resume(request, campaign_id: str, company_id: str):
    if error := _availability_error(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        return JsonResponse(_dossier().resume_opportunity(campaign_id, company_id))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def opportunity_request_research(request, campaign_id: str, company_id: str):
    if error := _availability_error(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        return JsonResponse(_dossier().request_more_research(campaign_id, company_id, notes=str(payload.get("notes", ""))))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def opportunity_update_company(request, campaign_id: str, company_id: str):
    if error := _availability_error(request, permission="write"):
        return error
    if request.method != "PATCH":
        return JsonResponse({"error": "Use PATCH"}, status=405)
    try:
        return JsonResponse(_dossier().update_company_info(campaign_id, company_id, _body(request)))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def opportunity_edit_draft(request, campaign_id: str, company_id: str):
    if error := _availability_error(request, permission="write"):
        return error
    if request.method != "PATCH":
        return JsonResponse({"error": "Use PATCH"}, status=405)
    try:
        payload = _body(request)
        draft_id = payload.get("draft_id")
        message = payload.get("message")
        if not isinstance(draft_id, str) or not isinstance(message, str):
            raise ValueError("draft_id and message strings required")
        channel = payload.get("channel")
        if channel is not None and not isinstance(channel, str):
            raise ValueError("channel must be a string")
        return JsonResponse(_dossier().edit_draft_message(
            campaign_id, company_id, draft_id=draft_id, message=message, channel=channel
        ))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def opportunity_regenerate(request, campaign_id: str, company_id: str):
    if error := _availability_error(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        service_id = payload.get("service_id")
        channel = payload.get("channel")
        return JsonResponse(_dossier().regenerate_approach(
            campaign_id, company_id, service_id=service_id, channel=channel
        ))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def opportunity_approve_send(request, campaign_id: str, company_id: str):
    if error := _availability_error(request, permission="approve"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        draft_id = payload.get("draft_id")
        recipient = payload.get("recipient")
        channel = payload.get("channel")
        approved_by = payload.get("approved_by")
        expected_hash = payload.get("expected_content_sha256")
        if not all(
            isinstance(v, str) and v.strip()
            for v in (draft_id, recipient, channel, approved_by, expected_hash)
        ):
            raise ApprovalError(
                "Explicit draft_id, recipient, channel, approved_by and expected_content_sha256 are required"
            )
        ttl_seconds = payload.get("ttl_seconds")
        if ttl_seconds is not None and type(ttl_seconds) is not int:
            raise ApprovalError("ttl_seconds must be an integer")
        contact_id = payload.get("contact_id")
        if contact_id is not None and not isinstance(contact_id, str):
            raise ApprovalError("contact_id must be a string")
        issued = _approvals().approve_draft(
            campaign_id=campaign_id,
            company_id=company_id,
            draft_id=draft_id,
            recipient=recipient,
            channel=channel,
            approved_by=approved_by,
            expected_content_sha256=expected_hash,
            contact_id=contact_id,
            ttl_seconds=ttl_seconds,
        )
        return JsonResponse(issued, status=201)
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def approval_revoke(request, approval_id: str):
    if error := _availability_error(request, permission="approve"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        actor = str(payload.get("actor") or request.spector_principal.label)
        reason = str(payload.get("reason") or "manual_revocation")
        return JsonResponse(_approvals().revoke(approval_id, actor=actor, reason=reason))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@require_GET
def approval_detail(request, approval_id: str):
    if error := _availability_error(request, permission="read"):
        return error
    try:
        return JsonResponse(_approvals().get(approval_id))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_exempt
def channel_webhook(request, channel: str):
    if error := _availability_error(request):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        dispatcher = _channels()
        adapter = dispatcher.adapter_for(channel)
        if isinstance(adapter, WhatsAppWebBotAdapter) and (
            os.getenv(adapter._webhook_secret_env, "").strip()
        ):
            sig = request.META.get("HTTP_X_SPECTOR_SIGNATURE", "")
            if not adapter.verify_webhook_signature(request.body, sig):
                return JsonResponse({"error": "Invalid webhook signature"}, status=403)
        payload = _body(request)
        result = dispatcher.receive_inbound(channel, payload, auto_reply=True)
        return JsonResponse(result)
    except (ValueError, ValidationError, ChannelDeliveryError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@require_GET
def handoffs_collection(request):
    if error := _availability_error(request, permission="read"):
        return error
    try:
        items = _handoffs().list_handoffs(
            status=request.GET.get("status") or None,
            campaign_id=request.GET.get("campaign_id") or None,
            limit=int(request.GET.get("limit", "100")),
        )
        return JsonResponse({"handoffs": items})
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def handoff_accept(request, handoff_id: str):
    if error := _availability_error(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        assigned_to = payload.get("assigned_to")
        if not isinstance(assigned_to, str) or not assigned_to.strip():
            raise ValueError("assigned_to string required")
        return JsonResponse(_handoffs().accept_handoff(handoff_id, assigned_to=assigned_to))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def handoff_resolve(request, handoff_id: str):
    if error := _availability_error(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        resolved_by = payload.get("resolved_by")
        if not isinstance(resolved_by, str) or not resolved_by.strip():
            raise ValueError("resolved_by string required")
        resume_mode = payload.get("resume_mode")
        if resume_mode is not None and not isinstance(resume_mode, str):
            raise ValueError("resume_mode must be a string")
        return JsonResponse(
            _handoffs().resolve_handoff(handoff_id, resolved_by=resolved_by, resume_mode=resume_mode)
        )
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@require_GET
def campaign_metrics(request, campaign_id: str):
    if error := _availability_error(request, permission="read"):
        return error
    try:
        return JsonResponse(_analytics().campaign_metrics(campaign_id))
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@require_GET
def trace_detail(request, trace_id: str):
    if error := _availability_error(request, permission="read"):
        return error
    try:
        return JsonResponse({"trace_id": trace_id, "spans": _analytics().trace_timeline(trace_id)})
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_protect
def contact_erase(request, contact_id: str):
    if error := _availability_error(request, permission="admin"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request) if request.body else {}
        requested_by = str(payload.get("requested_by") or request.spector_principal.label)
        reason = str(payload.get("reason") or "lgpd_erasure")
        result = _security().erase_contact_data(contact_id, requested_by=requested_by, reason=reason)
        return JsonResponse(result)
    except KeyError as exc:
        return JsonResponse({"error": str(exc)}, status=404)
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


def _whatsapp_adapter():
    try:
        return _channels().adapter_for("whatsapp")
    except ValueError:
        return None


def _whatsapp_status_payload() -> dict:
    adapter = _whatsapp_adapter()
    if adapter is None:
        return {
            "connected": False,
            "status": "unconfigured",
            "phone_number": None,
            "qr_code": None,
            "qr_expires_at": None,
            "bot_url_configured": False,
            "provider": "none",
            "detail": "Nenhum adaptador WhatsApp registrado.",
        }
    if hasattr(adapter, "get_session_status"):
        return adapter.get_session_status()
    return {
        "connected": False,
        "status": "unknown",
        "phone_number": None,
        "qr_code": None,
        "qr_expires_at": None,
        "bot_url_configured": isinstance(adapter, WhatsAppWebBotAdapter),
        "provider": type(adapter).__name__,
        "detail": "",
    }


def _sources_payload() -> list[dict]:
    descriptions = {
        "google_maps_places": "Busca comercial no Mapa (OpenStreetMap / Google Maps Places) sem API key",
        "google_maps_web": "Busca direcionada em Google Maps e diretórios empresariais (CNPJ/Telefone)",
        "web_search": "Busca web genérica via ExecutionGateway (use apenas como complemento)",
        "web_extract": "Extração de páginas públicas via ExecutionGateway",
    }
    cfg_enabled = set(get_application().context.config_manager.get().spector.enabled_sources or [])
    discovery = _discovery()
    items = []
    for name, conn in discovery.connectors.items():
        default_on = name in cfg_enabled if cfg_enabled else (name != "web_search")
        items.append(
            {
                "name": name,
                "enabled": default_on,
                "kind": type(conn).__name__,
                "description": descriptions.get(name, f"Conector de descoberta {name}"),
            }
        )
    return items


def _ensure_manual_campaign(
    *,
    campaign_id: str | None = None,
    target_market: str = "",
    target_region: str = "",
    query: str = "",
    sync_search_terms: bool = False,
) -> str:
    manager = _campaigns()
    repo = get_application().spector_repository
    if campaign_id:
        existing = manager.get_campaign(campaign_id)
        if existing["status"] == "draft":
            manager.activate(campaign_id)
        return campaign_id

    clean_market = target_market.strip() or query.strip() or "Empresas locais"
    clean_region = target_region.strip()
    business_types = [query.strip()] if query.strip() else []

    with repo.db.connect() as conn:
        row = conn.execute(
            "SELECT id, status FROM spector_campaign WHERE name = ? ORDER BY created_at DESC LIMIT 1",
            ("Prospecção Manual Spector",),
        ).fetchone()

    if row is not None:
        cid = str(row["id"])
        if sync_search_terms or query.strip() or target_market.strip() or target_region.strip():
            update_payload: dict = {}
            if sync_search_terms or target_market.strip() or query.strip():
                update_payload["target_market"] = clean_market
            if sync_search_terms or target_region.strip():
                update_payload["target_region"] = clean_region
            if sync_search_terms or business_types:
                update_payload["target_business_types"] = business_types
            if update_payload:
                manager.update_campaign(cid, update_payload)
        if row["status"] == "draft":
            manager.activate(cid)
        elif row["status"] == "paused":
            manager.resume(cid)
        return cid

    created = manager.create_campaign(
        {
            "name": "Prospecção Manual Spector",
            "description": "Campanha operacional acionada pela interface do Spector no O.R.O.S.",
            "objective": "Descobrir potenciais clientes e conduzir abordagem personalizada com aprovação humana.",
            "target_market": clean_market,
            "target_region": clean_region,
            "target_business_types": business_types,
        }
    )
    manager.activate(created.id)
    return created.id


def _format_opportunity_row(row: sqlite3.Row) -> dict:
    item = dict(row)
    item["company_name"] = item.get("trade_name") or item.get("legal_name") or "Empresa"
    item["partners"] = json.loads(item.pop("partners_json", "[]") or "[]")
    item["social_profiles"] = json.loads(item.pop("social_profiles_json", "{}") or "{}")
    item["enrichment_sources"] = json.loads(item.pop("enrichment_sources_json", "[]") or "[]")
    item["field_attributes"] = json.loads(item.pop("field_attributes_json", "{}") or "{}")
    item["offer_eligible"] = bool(item.get("offer_eligible"))
    item["recipient"] = item.get("contact_value") or item.get("company_phone") or item.get("company_email") or ""
    item["status"] = item.get("workflow_state") or item.get("link_status") or "discovered"
    return item


def _build_overview_payload() -> dict:
    app = get_application()
    enabled = _enabled()
    whatsapp = _whatsapp_status_payload()
    sources = _sources_payload()

    with app.spector_repository.db.connect() as conn:
        last_search_row = conn.execute(
            "SELECT MAX(COALESCE(updated_at, created_at)) AS ts FROM spector_discovery_run"
        ).fetchone()
        last_search_at = last_search_row["ts"] if last_search_row else None

        last_msg_row = conn.execute(
            """SELECT MAX(sent_at) AS ts FROM spector_outbox_message
               WHERE status IN ('sent', 'delivered') AND sent_at IS NOT NULL"""
        ).fetchone()
        last_message_sent_at = last_msg_row["ts"] if last_msg_row else None
        if not last_message_sent_at:
            conv_msg_row = conn.execute(
                """SELECT MAX(sent_at) AS ts FROM spector_conversation_message
                   WHERE direction = 'outbound' AND sent_at IS NOT NULL"""
            ).fetchone()
            last_message_sent_at = conv_msg_row["ts"] if conv_msg_row else None

        last_event_row = conn.execute(
            "SELECT MAX(created_at) AS ts FROM spector_opportunity_event"
        ).fetchone()
        last_event_at = last_event_row["ts"] if last_event_row else None

        candidates_ts = [ts for ts in (last_search_at, last_message_sent_at, last_event_at) if ts]
        last_run_at = max(candidates_ts) if candidates_ts else None

        counts = {
            "campaigns_total": int(conn.execute("SELECT COUNT(*) FROM spector_campaign").fetchone()[0]),
            "campaigns_active": int(
                conn.execute("SELECT COUNT(*) FROM spector_campaign WHERE status = 'active'").fetchone()[0]
            ),
            "companies_total": int(conn.execute("SELECT COUNT(*) FROM spector_company").fetchone()[0]),
            "opportunities_total": int(conn.execute("SELECT COUNT(*) FROM spector_campaign_company").fetchone()[0]),
            "messages_sent": int(
                conn.execute(
                    "SELECT COUNT(*) FROM spector_outbox_message WHERE status IN ('sent', 'delivered')"
                ).fetchone()[0]
            ),
            "handoffs_open": int(
                conn.execute(
                    "SELECT COUNT(*) FROM spector_handoff WHERE status IN ('pending', 'accepted')"
                ).fetchone()[0]
            ),
        }

        campaign_rows = conn.execute(
            """SELECT id, name, status, target_market, target_region, updated_at
               FROM spector_campaign ORDER BY updated_at DESC LIMIT 20"""
        ).fetchall()
        campaigns = [dict(r) for r in campaign_rows]

        run_rows = conn.execute(
            """SELECT r.id, r.campaign_id, r.status, r.candidate_count, r.max_candidates,
                      r.filters_json, r.last_error, r.created_at, r.updated_at,
                      (SELECT COUNT(*) FROM spector_discovery_query q WHERE q.run_id = r.id) AS queries_count,
                      (SELECT COUNT(*) FROM spector_discovery_hit h WHERE h.run_id = r.id) AS hits_count
               FROM spector_discovery_run r
               ORDER BY r.created_at DESC LIMIT 10"""
        ).fetchall()
        recent_runs = []
        for r in run_rows:
            item = dict(r)
            raw_filters = item.pop("filters_json", "{}")
            try:
                item["filters"] = json.loads(raw_filters) if raw_filters else {}
            except ValueError:
                item["filters"] = {}
            recent_runs.append(item)

        opp_rows = conn.execute(
            """SELECT cc.campaign_id, cc.company_id, cc.discovered_at, cc.status AS link_status,
                      c.legal_name, c.trade_name, c.document_number, c.website, c.address,
                      c.city, c.state, c.phone AS company_phone, c.email AS company_email,
                      c.social_profiles_json,
                      c.company_type, c.legal_nature, c.company_size, c.tax_regime, c.share_capital,
                      c.revenue_info, c.revenue_source, c.employee_count_info, c.employee_count_source,
                      c.owner_full_name, c.partners_json, c.cnae_main, c.cnae_description,
                      c.registration_status, c.founded_at, c.maps_url, c.maps_category,
                      c.enrichment_status, c.enrichment_sources_json,
                      c.maps_rating, c.maps_reviews_count, c.website_status,
                      c.website_checked_at, c.offer_eligible, c.offer_reason,
                      c.field_attributes_json,
                      os.state AS workflow_state,
                      (SELECT ct.id FROM spector_contact ct WHERE ct.company_id = c.id ORDER BY ct.updated_at DESC LIMIT 1) AS contact_id,
                      (SELECT ct.name FROM spector_contact ct WHERE ct.company_id = c.id ORDER BY ct.updated_at DESC LIMIT 1) AS contact_name,
                      (SELECT COALESCE(ct.phone, ct.email) FROM spector_contact ct WHERE ct.company_id = c.id ORDER BY ct.updated_at DESC LIMIT 1) AS contact_value,
                      (SELECT od.id FROM spector_outreach_draft od WHERE od.company_id = c.id AND od.campaign_id = cc.campaign_id ORDER BY od.updated_at DESC LIMIT 1) AS latest_draft_id,
                      (SELECT od.message FROM spector_outreach_draft od WHERE od.company_id = c.id AND od.campaign_id = cc.campaign_id ORDER BY od.updated_at DESC LIMIT 1) AS latest_draft_content,
                      (SELECT od.sent_at FROM spector_outreach_draft od WHERE od.company_id = c.id AND od.campaign_id = cc.campaign_id ORDER BY od.updated_at DESC LIMIT 1) AS latest_draft_sent_at
               FROM spector_campaign_company cc
               JOIN spector_company c ON c.id = cc.company_id
               LEFT JOIN spector_opportunity_state os ON os.campaign_id = cc.campaign_id AND os.company_id = cc.company_id
               ORDER BY cc.discovered_at DESC
               LIMIT 25"""
        ).fetchall()
        recent_opportunities = [_format_opportunity_row(row) for row in opp_rows]

        companies_enriched = int(
            conn.execute(
                "SELECT COUNT(*) FROM spector_company WHERE enrichment_status IN ('enriched', 'partial')"
            ).fetchone()[0]
        )
        companies_with_cnpj = int(
            conn.execute(
                "SELECT COUNT(*) FROM spector_company WHERE document_number IS NOT NULL AND trim(document_number) != ''"
            ).fetchone()[0]
        )
        runs_total = int(conn.execute("SELECT COUNT(*) FROM spector_discovery_run").fetchone()[0])
        by_type = {
            (r["company_type"] or "Não informado"): int(r["cnt"])
            for r in conn.execute(
                "SELECT COALESCE(company_type, 'Não informado') AS company_type, COUNT(*) AS cnt FROM spector_company GROUP BY COALESCE(company_type, 'Não informado')"
            ).fetchall()
        }
        by_size = {
            (r["company_size"] or "Não informado"): int(r["cnt"])
            for r in conn.execute(
                "SELECT COALESCE(company_size, 'Não informado') AS company_size, COUNT(*) AS cnt FROM spector_company GROUP BY COALESCE(company_size, 'Não informado')"
            ).fetchall()
        }
        offer_eligible_count = int(
            conn.execute("SELECT COUNT(*) FROM spector_company WHERE offer_eligible = 1").fetchone()[0]
        )
        without_website_count = int(
            conn.execute(
                "SELECT COUNT(*) FROM spector_company WHERE website_status IN ('no_website', 'social_only', 'broken_website')"
            ).fetchone()[0]
        )
        by_website_status = {
            (r["website_status"] or "unknown"): int(r["cnt"])
            for r in conn.execute(
                "SELECT COALESCE(website_status, 'unknown') AS website_status, COUNT(*) AS cnt FROM spector_company GROUP BY COALESCE(website_status, 'unknown')"
            ).fetchall()
        }

    is_active = bool(enabled and (whatsapp.get("connected") or counts["campaigns_active"] > 0))
    return {
        "module": "spector",
        "enabled": enabled,
        "active": is_active,
        "status_label": "active" if is_active else ("ready" if enabled else "inactive"),
        "config": _spector_config_payload(),
        "brazilian_states": [
            {"uf": uf, "name": info["name"], "capital": info["capital"], "macro_region": info["macro_region"]}
            for uf, info in BRAZILIAN_STATES.items()
        ],
        "whatsapp": whatsapp,
        "timestamps": {
            "last_run_at": last_run_at,
            "last_search_at": last_search_at,
            "last_message_sent_at": last_message_sent_at,
        },
        "sources": sources,
        "counts": counts,
        "indicators": {
            "companies_enriched": companies_enriched,
            "companies_with_cnpj": companies_with_cnpj,
            "runs_total": runs_total,
            "offer_eligible_count": offer_eligible_count,
            "without_website_count": without_website_count,
            "by_company_type": by_type,
            "by_company_size": by_size,
            "by_website_status": by_website_status,
        },
        "campaigns": campaigns,
        "recent_opportunities": recent_opportunities,
        "recent_runs": recent_runs,
    }


@require_GET
def overview(request):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    return JsonResponse(_build_overview_payload())


@csrf_exempt
def spector_config(request):
    if request.method == "GET":
        if error := _local_operator_or_rbac(request, permission="read"):
            return error
        return JsonResponse({"ok": True, "config": _spector_config_payload()})
    if request.method != "POST":
        return JsonResponse({"error": "Use GET or POST"}, status=405)
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    try:
        payload = _body(request) if request.body else {}
        patch: dict = {}
        for key in ("default_city", "default_region", "default_country", "cnpj_local_path"):
            if key in payload:
                patch[key] = str(payload[key] or "").strip()
        if "default_state" in payload:
            patch["default_state"] = normalize_uf(str(payload["default_state"] or ""))
        if "default_radius_km" in payload:
            patch["default_radius_km"] = int(payload["default_radius_km"])
        if "default_max_candidates" in payload:
            patch["default_max_candidates"] = int(payload["default_max_candidates"])
        if "default_min_rating" in payload:
            patch["default_min_rating"] = float(payload["default_min_rating"])
        for bool_key in ("auto_enrich_corporate", "auto_deep_scan", "free_sources_only", "auto_outreach"):
            if bool_key in payload:
                if not isinstance(payload[bool_key], bool):
                    raise ValueError(f"{bool_key} must be a boolean")
                patch[bool_key] = payload[bool_key]
        if "enabled_sources" in payload:
            if not isinstance(payload["enabled_sources"], list):
                raise ValueError("enabled_sources must be a list")
            patch["enabled_sources"] = [str(s).strip() for s in payload["enabled_sources"] if str(s).strip()]
        if "pricing" in payload:
            raw_pricing = payload["pricing"]
            if not isinstance(raw_pricing, dict):
                raise ValueError("pricing must be an object")
            pricing_patch: dict = {}

            def _opt_dec(key: str) -> Decimal | None:
                val = raw_pricing.get(key)
                if val in (None, ""):
                    return None
                try:
                    dec = Decimal(str(val))
                except (InvalidOperation, ValueError) as exc:
                    raise ValueError(f"{key} inválido") from exc
                if not dec.is_finite():
                    raise ValueError(f"{key} deve ser finito")
                return dec

            for key in ("hourly_cost_brl", "target_margin_rate", "proportional_tax_rate"):
                if key in raw_pricing:
                    dec = _opt_dec(key)
                    if dec is not None:
                        if key == "hourly_cost_brl" and dec <= 0:
                            raise ValueError("hourly_cost_brl deve ser maior que zero")
                        if key in ("target_margin_rate", "proportional_tax_rate") and (dec < 0 or dec >= 1):
                            raise ValueError(f"{key} deve estar em [0, 1)")
                    pricing_patch[key] = float(dec) if dec is not None else None
            for key in ("expenses_brl", "setup_infra_brl", "monthly_infra_brl", "integration_unit_cost_brl"):
                if key in raw_pricing:
                    dec = _opt_dec(key)
                    if dec is not None and dec < 0:
                        raise ValueError(f"{key} não pode ser negativo")
                    pricing_patch[key] = float(dec) if dec is not None else 0.0

            cur_pricing = get_application().context.config_manager.get().spector.pricing
            eff_margin = pricing_patch.get("target_margin_rate", cur_pricing.target_margin_rate)
            eff_tax = pricing_patch.get("proportional_tax_rate", cur_pricing.proportional_tax_rate)
            if eff_margin is not None and eff_tax is not None:
                if Decimal(str(eff_margin)) + Decimal(str(eff_tax)) >= Decimal("1"):
                    raise ValueError("target_margin_rate + proportional_tax_rate deve ser menor que 1")
            if pricing_patch:
                patch["pricing"] = pricing_patch
        if "service_catalog_overrides" in payload:
            raw_ov = payload["service_catalog_overrides"]
            if not isinstance(raw_ov, dict):
                raise ValueError("service_catalog_overrides must be an object")
            valid_ids = {s.service_id for s in ServiceCatalogRegistry().list_all()}
            clean_ov: dict[str, dict] = {}
            for sid, item in raw_ov.items():
                if sid not in valid_ids:
                    raise ValueError(f"service_id desconhecido: {sid}")
                if not isinstance(item, dict):
                    raise ValueError(f"override inválido para {sid}")
                entry: dict = {}
                if "enabled" in item:
                    if not isinstance(item["enabled"], bool):
                        raise ValueError(f"enabled inválido para {sid}")
                    entry["enabled"] = item["enabled"]
                if "name" in item:
                    nm = str(item["name"] or "").strip()
                    if not nm or len(nm) > 120:
                        raise ValueError(f"name inválido para {sid}")
                    entry["name"] = nm
                if "description" in item:
                    desc = str(item["description"] or "").strip()
                    if not desc or len(desc) > 600:
                        raise ValueError(f"description inválida para {sid}")
                    entry["description"] = desc
                for list_key in ("requirements", "limitations", "pain_keys"):
                    if list_key in item:
                        raw_list = item[list_key]
                        if not isinstance(raw_list, list):
                            raise ValueError(f"{list_key} deve ser lista em {sid}")
                        entry[list_key] = [str(v).strip()[:240] for v in raw_list if str(v).strip()][:20]
                for rng_key in ("implementation_hours_range", "monthly_maintenance_hours_range"):
                    if rng_key in item:
                        raw_rng = item[rng_key]
                        if not isinstance(raw_rng, list) or len(raw_rng) != 2:
                            raise ValueError(f"{rng_key} deve ter [min, max] em {sid}")
                        lo, hi = float(raw_rng[0]), float(raw_rng[1])
                        if lo < 0 or hi < lo or (rng_key == "implementation_hours_range" and hi <= 0):
                            raise ValueError(f"Faixa de horas inválida em {sid} ({rng_key})")
                        entry[rng_key] = [lo, hi]
                if entry:
                    clean_ov[sid] = entry
            patch["service_catalog_overrides"] = clean_ov
        if "out_of_scope_items" in payload:
            raw_oos = payload["out_of_scope_items"]
            if not isinstance(raw_oos, list):
                raise ValueError("out_of_scope_items deve ser uma lista")
            patch["out_of_scope_items"] = [
                str(v).strip()[:240] for v in raw_oos if str(v).strip()
            ][:30]

        app = get_application()
        cfg_mgr = app.context.config_manager
        persist = cfg_mgr._repository is not None
        if patch:
            cfg_mgr.update({"spector": patch}, persist=persist, updated_by=request.spector_principal.label)
            _BI_RUNTIMES.clear()
        return JsonResponse({"ok": True, "config": _spector_config_payload(), "overview": _build_overview_payload()})
    except (ValueError, ValidationError) as exc:
        return _error(exc)


@require_GET
def location_detect(request):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    return JsonResponse(_enrichment().detect_approximate_location())


@csrf_exempt
def toggle(request):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request) if request.body else {}
        if "enabled" in payload:
            if not isinstance(payload["enabled"], bool):
                raise ValueError("enabled must be a boolean")
            desired = payload["enabled"]
        else:
            desired = not _enabled()
        app = get_application()
        cfg_mgr = app.context.config_manager
        persist = cfg_mgr._repository is not None
        cfg_mgr.update(
            {"spector": {"enabled": desired}},
            persist=persist,
            updated_by=request.spector_principal.label,
        )
        return JsonResponse({"ok": True, "enabled": desired, "overview": _build_overview_payload()})
    except (ValueError, ValidationError) as exc:
        return _error(exc)


@require_GET
def whatsapp_status(request):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    return JsonResponse(_whatsapp_status_payload())


@csrf_exempt
def whatsapp_qr(request):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    adapter = _whatsapp_adapter()
    if adapter is None or not hasattr(adapter, "request_qr_code"):
        return JsonResponse({"error": "Adaptador WhatsApp sem suporte a QR Code"}, status=501)
    return JsonResponse(adapter.request_qr_code())


@csrf_exempt
def whatsapp_disconnect(request):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    adapter = _whatsapp_adapter()
    if adapter is None or not hasattr(adapter, "disconnect_session"):
        return JsonResponse({"error": "Adaptador WhatsApp sem suporte a desconexão"}, status=501)
    return JsonResponse(adapter.disconnect_session())


@require_GET
def discovery_sources(request):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    return JsonResponse({"sources": _sources_payload()})


@csrf_exempt
def discovery_run(request):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    if not _enabled():
        return JsonResponse(
            {"error": "Spector está desativado. Ative o módulo Spector antes de executar uma busca."},
            status=409,
        )
    try:
        payload = _body(request) if request.body else {}
        discovery = _discovery()
        app_cfg = get_application().context.config_manager.get().spector

        raw_sources = payload.get("sources")
        if raw_sources is None:
            preferred = [s for s in ("google_maps_places", "google_maps_web") if s in discovery.connectors]
            sources = preferred or list(discovery.connectors.keys())
        else:
            sources = raw_sources
        if not isinstance(sources, list) or not sources:
            raise ValueError("Selecione ao menos uma fonte de prospecção")

        raw_geo = payload.get("filters") if isinstance(payload.get("filters"), dict) else {}
        scope_val = str(payload.get("scope") or raw_geo.get("scope") or "regional").strip().lower()
        city_val = str(payload.get("city") if "city" in payload else raw_geo.get("city") or "").strip()
        state_val = normalize_uf(str(payload.get("state") if "state" in payload else raw_geo.get("state") or ""))
        region_val = str(payload.get("region") if "region" in payload else raw_geo.get("region") or "").strip()
        if scope_val == "regional" and not city_val and not state_val and not payload.get("target_region"):
            city_val = app_cfg.default_city.strip()
            state_val = normalize_uf(app_cfg.default_state)
            region_val = region_val or app_cfg.default_region.strip()
        elif scope_val == "estadual" and not state_val:
            state_val = normalize_uf(app_cfg.default_state)

        specific_cities = payload.get("specific_cities") if "specific_cities" in payload else raw_geo.get("specific_cities", [])
        if isinstance(specific_cities, str):
            specific_cities = [c.strip() for c in specific_cities.split(",") if c.strip()]
        states_list = payload.get("states") if "states" in payload else raw_geo.get("states", [])
        if isinstance(states_list, str):
            states_list = [normalize_uf(s) for s in states_list.split(",") if normalize_uf(s)]

        raw_min_rating = payload.get("min_rating") if "min_rating" in payload else raw_geo.get("min_rating")
        min_rating_val = float(raw_min_rating) if raw_min_rating not in (None, "") else None
        raw_min_reviews = payload.get("min_reviews") if "min_reviews" in payload else raw_geo.get("min_reviews")
        min_reviews_val = int(raw_min_reviews) if raw_min_reviews not in (None, "") else None
        website_filter_val = str(payload.get("website_filter") or raw_geo.get("website_filter") or "all").strip()
        if website_filter_val not in ("all", "without_website", "social_only", "with_website"):
            website_filter_val = "all"
        only_offer_val = bool(
            payload.get("only_offer_eligible")
            if "only_offer_eligible" in payload
            else raw_geo.get("only_offer_eligible", False)
        )
        offer_mode_val = bool(
            payload.get("offer_mode")
            or raw_geo.get("offer_mode")
            or only_offer_val
            or website_filter_val in ("without_website", "social_only")
        )

        geo = GeoSearchScope(
            scope=scope_val if scope_val in ("regional", "estadual", "federal") else "regional",
            city=city_val,
            state=state_val,
            region=region_val,
            radius_km=int(payload.get("radius_km") or raw_geo.get("radius_km") or app_cfg.default_radius_km or 30),
            state_mode=str(payload.get("state_mode") or raw_geo.get("state_mode") or "all"),
            specific_cities=list(specific_cities or []),
            macro_region=str(payload.get("macro_region") or raw_geo.get("macro_region") or "").strip(),
            states=list(states_list or []),
            capitals_only=bool(payload.get("capitals_only") if "capitals_only" in payload else raw_geo.get("capitals_only", False)),
            company_types=list(payload.get("company_types") or raw_geo.get("company_types") or []),
            company_sizes=list(payload.get("company_sizes") or raw_geo.get("company_sizes") or []),
            min_rating=min_rating_val,
            min_reviews=min_reviews_val,
            website_filter=website_filter_val,
            only_offer_eligible=only_offer_val,
            offer_mode=offer_mode_val,
        )
        filters_dict = geo.model_dump(mode="json")
        computed_region = str(payload.get("target_region") or "").strip() or geo.build_location_label()

        max_queries = int(payload.get("max_queries", max(2, len(sources))))
        max_candidates = int(payload.get("max_candidates", app_cfg.default_max_candidates or 10))
        discovery_max = (
            min(max_candidates * 2, 30)
            if (geo.only_offer_eligible or geo.website_filter != "all")
            else max_candidates
        )
        campaign_id = _ensure_manual_campaign(
            campaign_id=payload.get("campaign_id") or None,
            target_market=str(payload.get("target_market") or ""),
            target_region=computed_region,
            query=str(payload.get("query") or ""),
            sync_search_terms=True,
        )
        run_id = discovery.start(
            campaign_id,
            sources=[str(s) for s in sources],
            max_queries=max_queries,
            max_candidates=discovery_max,
            excluded_domains=payload.get("excluded_domains") or None,
            filters=filters_dict,
        )
        run_data = discovery.get_run(run_id)
        for _ in range(max_queries + 1):
            if run_data["status"] not in ("ready", "running"):
                break
            run_data = discovery.execute_next(run_id)
        hits = discovery.hits(run_id)

        uses_maps_sources = any(s in ("google_maps_places", "google_maps_web") for s in sources)
        if "auto_enrich" in payload:
            should_enrich = bool(payload["auto_enrich"])
        else:
            should_enrich = bool(app_cfg.auto_enrich_corporate and uses_maps_sources)

        companies: list[dict] = []
        if should_enrich and hits:
            companies = _enrichment().enrich_batch(
                hits,
                campaign_id=campaign_id,
                task_id=run_id,
                company_types=geo.company_types,
                company_sizes=geo.company_sizes,
                min_rating=geo.min_rating,
                min_reviews=geo.min_reviews,
                website_filter=geo.website_filter,
                only_offer_eligible=geo.only_offer_eligible,
                max_items=max_candidates,
            )
            hits = discovery.hits(run_id)

        offer_list = [c for c in companies if c.get("offer_eligible")]

        return JsonResponse(
            {
                "ok": True,
                "campaign_id": campaign_id,
                "run": run_data,
                "hits": hits,
                "companies": companies,
                "offer_list": offer_list,
                "filters": filters_dict,
                "last_search_at": run_data.get("updated_at"),
                "overview": _build_overview_payload(),
            }
        )
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)
    except RuntimeError as exc:
        return JsonResponse({"error": str(exc)}, status=409)


@csrf_exempt
def company_enrich(request, company_id: str):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    if not _enabled():
        return JsonResponse({"error": "Spector está desativado."}, status=409)
    try:
        app = get_application()
        company = app.spector_repository.get(Company, company_id)
        if company is None:
            return JsonResponse({"error": "Empresa não encontrada"}, status=404)
        payload = _body(request) if request.body else {}
        enriched = _enrichment().enrich_company_candidate(
            {
                "company_id": company.id,
                "legal_name": company.legal_name,
                "trade_name": company.trade_name,
                "document_number": payload.get("document_number") or company.document_number,
                "website": payload.get("website") or company.website,
                "city": payload.get("city") or company.city,
                "state": payload.get("state") or company.state,
                "address": company.address,
                "phone": company.phone,
                "maps_url": company.maps_url,
            },
            campaign_id=payload.get("campaign_id") or None,
            task_id=make_id("spe"),
        )
        return JsonResponse({"ok": True, "company": enriched, "overview": _build_overview_payload()})
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_exempt
def enrich_adhoc(request):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    if not _enabled():
        return JsonResponse({"error": "Spector está desativado."}, status=409)
    try:
        payload = _body(request) if request.body else {}
        campaign_id = _ensure_manual_campaign(
            campaign_id=payload.get("campaign_id") or None,
            target_region=str(payload.get("city") or payload.get("state") or ""),
            query=str(payload.get("name") or payload.get("company_name") or ""),
        )
        enriched = _enrichment().enrich_company_candidate(
            payload,
            campaign_id=campaign_id,
            task_id=make_id("spe"),
        )
        return JsonResponse({"ok": True, "company": enriched, "overview": _build_overview_payload()})
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_exempt
def outreach_send(request):
    if error := _local_operator_or_rbac(request, permission="approve"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    if not _enabled():
        return JsonResponse(
            {"error": "Spector está desativado. Ative o módulo Spector antes de enviar mensagens."},
            status=409,
        )
    try:
        payload = _body(request)
        recipient = str(payload.get("recipient") or "").strip()
        content = str(payload.get("content") or "").strip()
        channel = str(payload.get("channel") or "whatsapp").strip().lower()
        approved_by = str(payload.get("approved_by") or request.spector_principal.label or "Senhor").strip()
        if not recipient or not content:
            raise ValueError("recipient e content são obrigatórios")

        app = get_application()
        repo = app.spector_repository
        campaign_id = _ensure_manual_campaign(campaign_id=payload.get("campaign_id") or None)

        company_id = str(payload.get("company_id") or "").strip() or None
        company_name = str(payload.get("company_name") or "").strip() or f"Cliente {recipient}"
        contact_name = str(payload.get("contact_name") or "").strip() or company_name

        company_id, contact_id = ensure_company_and_contact(
            repo,
            campaign_id=campaign_id,
            company_id=company_id,
            company_name=company_name,
            recipient=recipient,
            channel=channel,
        )
        if contact_id is None:
            raise ValueError("recipient é obrigatório")

        draft = OutreachDraft(
            company_id=company_id,
            contact_id=contact_id,
            campaign_id=campaign_id,
            message=content,
            channel=channel,
            personalization_context={"source": "spector_ui_manual_send"},
        )
        repo.save(draft)

        expected_hash = draft_content_hash(
            draft_id=draft.id,
            campaign_id=campaign_id,
            company_id=company_id,
            contact_id=contact_id,
            recipient=recipient,
            channel=channel,
            draft_version=1,
            message=content,
        )
        approval = _approvals().approve_draft(
            campaign_id=campaign_id,
            company_id=company_id,
            draft_id=draft.id,
            recipient=recipient,
            channel=channel,
            approved_by=approved_by,
            expected_content_sha256=expected_hash,
            contact_id=contact_id,
        )
        outbox_result = _channels().send_initial_outreach(
            campaign_id=campaign_id,
            company_id=company_id,
            draft_id=draft.id,
            approval_id=approval["approval_id"],
            approval_token=approval["token"],
            recipient=recipient,
            channel=channel,
            idempotency_key=make_id("idem"),
            contact_id=contact_id,
        )
        return JsonResponse(
            {
                "ok": True,
                "campaign_id": campaign_id,
                "company_id": company_id,
                "contact_id": contact_id,
                "draft_id": draft.id,
                "approval_id": approval["approval_id"],
                "outbox": outbox_result,
                "last_message_sent_at": outbox_result.get("sent_at") or utc_now().isoformat(),
                "overview": _build_overview_payload(),
            },
            status=201,
        )
    except ChannelDeliveryError as exc:
        return JsonResponse({"error": str(exc)}, status=409)
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


_BI_RUNTIMES: dict[int, SpectorBIRuntime] = {}


def _quota_manager() -> QuotaManager:
    app = get_application()
    gp_cfg = app.context.config_manager.get().spector.google_places
    return QuotaManager(
        app.db,
        safety_margin=gp_cfg.billing.safety_margin_percent / 100.0,
        distribution_mode=gp_cfg.quotas.distribution_mode,
        enforce_daily_limit=gp_cfg.quotas.daily_limit,
        enforce_minute_limit=gp_cfg.quotas.minute_limit,
        per_search_limit=gp_cfg.quotas.max_requests_per_search if gp_cfg.quotas.per_search_limit else None,
    )


def _credentials_manager() -> CredentialManager:
    return CredentialManager(get_application().db)


def _bi_runtime() -> SpectorBIRuntime:
    app = get_application()
    key = id(app)
    runtime = _BI_RUNTIMES.get(key)
    if runtime is not None:
        return runtime
    search_conn = SearchConnector(config_manager=app.context.config_manager, timeout=6.0)
    qm = _quota_manager()
    gp_cfg = app.context.config_manager.get().spector.google_places
    pricing_raw = app.context.config_manager.get().spector.pricing
    pricing_cfg = (
        CommercialPricingConfig(
            hourly_cost_brl=str(pricing_raw.hourly_cost_brl) if pricing_raw.hourly_cost_brl is not None else None,
            target_margin_rate=str(pricing_raw.target_margin_rate) if pricing_raw.target_margin_rate is not None else None,
            proportional_tax_rate=str(pricing_raw.proportional_tax_rate) if pricing_raw.proportional_tax_rate is not None else None,
            expenses_brl=str(pricing_raw.expenses_brl),
            setup_infra_brl=str(pricing_raw.setup_infra_brl),
            monthly_infra_brl=str(pricing_raw.monthly_infra_brl),
            integration_unit_cost_brl=str(pricing_raw.integration_unit_cost_brl),
        )
        if pricing_raw is not None
        else None
    )
    collector = HybridMultiSourceCollector()
    gp_provider = GooglePlacesProvider(
        config=gp_cfg,
        quota_manager=qm,
        credential_manager=_credentials_manager(),
        fallback_fn=collector.fallback_maps_search,
    )
    web_enricher = WebEnrichmentEngine(search_connector=search_conn)
    cnpj_service = CNPJIntelligenceService(
        local_index=_resolve_local_cnpj_index(),
        remote_provider=BrasilAPICNPJProvider(),
    )
    research_controller = ResearchController(
        web_enricher=web_enricher,
        cnpj_service=cnpj_service,
        collector=collector,
        places_provider=gp_provider,
        regional_feeder=_make_regional_cnpj_feeder(),
    )
    spector_cfg = app.context.config_manager.get().spector
    configured_catalog = build_configured_service_catalog(
        spector_cfg.service_catalog_overrides, include_disabled=False
    )
    orch = MultiSourceDiscoveryOrchestrator([GooglePlacesDiscoveryProvider(gp_provider)])
    runtime = SpectorBIRuntime(
        discovery_orchestrator=orch,
        web_enricher=web_enricher,
        cnpj_service=cnpj_service,
        research_controller=research_controller,
        opportunity_intelligence_engine=QualifiedOpportunityEngine(catalog=configured_catalog),
        pricing_engine=PricingEngine(catalog=configured_catalog),
        pricing_config=pricing_cfg,
        repository=SpectorRepository(app.db),
        notification_manager=app.notification_manager,
        quota_manager=qm,
    )
    _BI_RUNTIMES[key] = runtime
    return runtime


@csrf_exempt
def bi_search_start(request):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    if not _enabled():
        return JsonResponse({"error": "Spector está desativado."}, status=409)
    try:
        payload = _body(request)
        query = str(payload.get("query") or "").strip()
        if not query:
            raise ValueError("query é obrigatória")
        app_cfg = get_application().context.config_manager.get().spector
        session = _bi_runtime().start_search(
            query,
            default_city=str(payload.get("city") or app_cfg.default_city or ""),
            default_state=str(payload.get("state") or app_cfg.default_state or ""),
            objective=str(payload.get("objective") or "").strip(),
            max_candidates=max(1, min(50, int(payload.get("max_candidates", app_cfg.default_max_candidates or 10)))),
            auto_enrich=bool(payload.get("auto_enrich", app_cfg.auto_enrich_corporate)),
            auto_quick_scan=bool(payload.get("auto_quick_scan", True)),
            offered_service_tags=list(payload.get("service_tags") or []),
            run_async=bool(payload.get("run_async", True)),
        )
        snap = session.snapshot()
        snap["dossiers"] = [sanitize_dossier_for_client(d) for d in snap.get("dossiers", [])]
        return JsonResponse({"ok": True, "session": snap}, status=202 if payload.get("run_async", True) else 200)
    except (ValueError, ValidationError) as exc:
        return _error(exc)


@require_GET
def bi_search_detail(request, session_id: str):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    session = _bi_runtime().get_session(session_id)
    if session is None:
        return JsonResponse({"error": "Sessão BI não encontrada"}, status=404)
    snap = session.snapshot()
    snap["dossiers"] = [sanitize_dossier_for_client(d) for d in snap.get("dossiers", [])]
    gp_cfg = get_application().context.config_manager.get().spector.google_places
    qsnap = _quota_manager().snapshot(gp_cfg.billing_account_ref)
    snap["quota_summary"] = {
        "mode": gp_cfg.billing.mode,
        "enabled": gp_cfg.enabled,
        "licensing_authorized": gp_cfg.licensing_authorized,
        "exclusive_billing_declared": gp_cfg.exclusive_billing_declared,
        "billing_account_status": gp_cfg.billing_account_status,
        "blocked_requests_count": qsnap.get("blocked_requests_count", 0),
        "circuit_breaker": qsnap.get("circuit_breaker", {"blocked": False}),
    }
    return JsonResponse({"ok": True, "session": snap})


@require_GET
def bi_search_stream(request, session_id: str):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    session = _bi_runtime().get_session(session_id)
    if session is None:
        return JsonResponse({"error": "Sessão BI não encontrada"}, status=404)
    after_seq = int(request.GET.get("after_seq", "0") or 0)
    response = StreamingHttpResponse(
        session.iter_sse(after_seq=after_seq, heartbeat_seconds=1.0),
        content_type="text/event-stream",
    )
    response["Cache-Control"] = "no-cache"
    return response


@csrf_exempt
def bi_search_cancel(request, session_id: str):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    ok = _bi_runtime().cancel_search(session_id)
    if not ok:
        return JsonResponse({"error": "Sessão BI não encontrada"}, status=404)
    session = _bi_runtime().get_session(session_id)
    return JsonResponse({"ok": True, "session": session.snapshot() if session else None})


@csrf_exempt
def company_deep_scan(request, company_id: str):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    if not _enabled():
        return JsonResponse({"error": "Spector está desativado."}, status=409)
    try:
        payload = _body(request) if request.body else {}
        app = get_application()
        company = app.spector_repository.get(Company, company_id)
        url = str(payload.get("url") or (company.website if company else "") or "").strip()
        if not url:
            raise ValueError("URL ou site verificado obrigatório para Deep Scan")
        attrs = (
            build_attributes_from_company(company).to_dict()
            if company is not None
            else dict(payload.get("field_attributes") or {})
        )
        result = _bi_runtime().run_deep_scan(
            url,
            entity_id=company_id,
            field_attributes=attrs,
            offered_service_tags=list(payload.get("service_tags") or []),
        )
        return JsonResponse({"ok": True, "company_id": company_id, **result})
    except (ValueError, ValidationError) as exc:
        return _error(exc)


@require_GET
def bi_export(request):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    fmt = str(request.GET.get("format") or "json").strip().lower()
    session_id = str(request.GET.get("session_id") or "").strip()
    if session_id:
        records = _bi_runtime().export_session_records(session_id)
    else:
        repo = get_application().spector_repository
        companies = repo.list(Company, limit=500)
        records = []
        for comp in companies:
            attrs = filter_persistable_attributes(build_attributes_from_company(comp).to_dict())
            records.append(
                {
                    "company_id": comp.id,
                    "legal_name": comp.legal_name,
                    "trade_name": comp.trade_name,
                    "document_number": comp.document_number,
                    "website": attrs.get("website", {}).get("value"),
                    "phone": attrs.get("phone", {}).get("value"),
                    "email": attrs.get("email", {}).get("value"),
                    "city": comp.city,
                    "state": comp.state,
                    "registration_status": comp.registration_status,
                    "website_status": comp.website_status,
                    "field_attributes": attrs,
                }
            )
    if fmt == "csv":
        buf = io.StringIO()
        fieldnames = [
            "company_id",
            "legal_name",
            "document_number",
            "website",
            "phone",
            "email",
            "city",
            "state",
            "registration_status",
            "primary_opportunity",
            "commercial_score",
        ]
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        for r in records:
            score_obj = r.get("score") if isinstance(r.get("score"), dict) else {}
            writer.writerow(
                {
                    "company_id": r.get("company_id") or r.get("entity_id") or "",
                    "legal_name": r.get("legal_name") or r.get("company_name") or "",
                    "document_number": r.get("document_number") or "",
                    "website": r.get("website") or "",
                    "phone": r.get("phone") or "",
                    "email": r.get("email") or "",
                    "city": r.get("city") or "",
                    "state": r.get("state") or "",
                    "registration_status": r.get("registration_status") or "",
                    "primary_opportunity": r.get("primary_opportunity") or "",
                    "commercial_score": score_obj.get("commercial_score", ""),
                }
            )
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="spector-leads.csv"'
        return resp
    return JsonResponse({"ok": True, "count": len(records), "records": records})


@require_GET
def bi_dossiers_list(request):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    session_id = str(request.GET.get("session_id") or "").strip() or None
    try:
        limit = max(1, min(500, int(request.GET.get("limit", "100") or 100)))
    except ValueError:
        limit = 100
    items = get_application().spector_repository.list_opportunity_dossiers(
        session_id=session_id, limit=limit
    )
    sanitized = [sanitize_dossier_for_client(d) for d in items]
    return JsonResponse({"ok": True, "count": len(sanitized), "dossiers": sanitized})


@require_GET
def bi_sessions_list(request):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    try:
        limit = max(1, min(200, int(request.GET.get("limit", "30") or 30)))
    except ValueError:
        limit = 30
    items = get_application().spector_repository.list_investigation_sessions(limit=limit)
    return JsonResponse({"ok": True, "count": len(items), "sessions": items})


@require_GET
def outreach_pending_list(request):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    try:
        limit = max(1, min(200, int(request.GET.get("limit", "50") or 50)))
    except ValueError:
        limit = 50
    drafts = list_pending_outreach_drafts(get_application().spector_repository, limit=limit)
    return JsonResponse({"ok": True, "count": len(drafts), "drafts": drafts})


@csrf_exempt
def outreach_pending_approve(request, draft_id: str):
    if error := _local_operator_or_rbac(request, permission="approve"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    if not _enabled():
        return JsonResponse(
            {"error": "Spector está desativado. Ative o módulo Spector antes de aprovar envios."},
            status=409,
        )
    try:
        payload = _body(request) if request.body else {}
        app = get_application()
        repo = app.spector_repository
        draft = repo.get(OutreachDraft, draft_id)
        if draft is None:
            return JsonResponse({"error": "Rascunho não encontrado"}, status=404)
        if draft.sent_at is not None or draft.approval_status == "sent":
            return JsonResponse({"error": "Rascunho já foi enviado"}, status=409)
        if draft.approval_status == "rejected":
            return JsonResponse({"error": "Rascunho já foi descartado"}, status=409)

        approved_by = str(payload.get("approved_by") or request.spector_principal.label or "").strip()
        new_message = payload.get("message")
        if new_message is not None:
            clean_msg = str(new_message).strip()
            if not clean_msg:
                raise ValueError("Mensagem não pode ficar vazia")
            if clean_msg != draft.message:
                draft = draft.model_copy(update={"message": clean_msg, "updated_at": utc_now()})
                repo.save(draft)

        ctx = dict(draft.personalization_context or {})
        recipient = str(payload.get("recipient") or ctx.get("recipient") or "").strip()
        if not recipient and draft.contact_id:
            ct = repo.get(Contact, draft.contact_id)
            if ct is not None:
                recipient = str(ct.phone or ct.email or "").strip()
        if not recipient:
            raise ValueError("recipient (telefone WhatsApp) é obrigatório para aprovar o envio")

        company = repo.get(Company, draft.company_id)
        company_name = (company.legal_name if company else None) or str(ctx.get("company_name") or "Empresa")
        channel = (draft.channel or "whatsapp").strip().lower()
        _, contact_id = ensure_company_and_contact(
            repo,
            campaign_id=draft.campaign_id,
            company_id=draft.company_id,
            company_name=company_name,
            recipient=recipient,
            channel=channel,
        )
        if contact_id and contact_id != draft.contact_id:
            draft = draft.model_copy(update={"contact_id": contact_id, "updated_at": utc_now()})
            repo.save(draft)

        with repo.db.connect() as conn:
            version = current_draft_version(conn, draft.id)
        expected_hash = draft_content_hash(
            draft_id=draft.id,
            campaign_id=draft.campaign_id,
            company_id=draft.company_id,
            contact_id=draft.contact_id,
            recipient=recipient,
            channel=channel,
            draft_version=version,
            message=draft.message,
        )
        approval = _approvals().approve_draft(
            campaign_id=draft.campaign_id,
            company_id=draft.company_id,
            draft_id=draft.id,
            recipient=recipient,
            channel=channel,
            approved_by=approved_by,
            expected_content_sha256=expected_hash,
            contact_id=draft.contact_id,
        )
        outbox_result = _channels().send_initial_outreach(
            campaign_id=draft.campaign_id,
            company_id=draft.company_id,
            draft_id=draft.id,
            approval_id=approval["approval_id"],
            approval_token=approval["token"],
            recipient=recipient,
            channel=channel,
            idempotency_key=make_id("idem"),
            contact_id=draft.contact_id,
        )
        return JsonResponse(
            {
                "ok": True,
                "draft_id": draft.id,
                "approval_id": approval["approval_id"],
                "outbox": outbox_result,
                "overview": _build_overview_payload(),
            },
            status=201,
        )
    except ChannelDeliveryError as exc:
        return JsonResponse({"error": str(exc)}, status=409)
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)


@csrf_exempt
def outreach_pending_reject(request, draft_id: str):
    if error := _local_operator_or_rbac(request, permission="approve"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request) if request.body else {}
        reason = str(payload.get("reason") or "operator_rejected").strip()[:200]
        res = reject_outreach_draft(
            get_application().spector_repository,
            draft_id,
            actor=request.spector_principal.label,
            reason=reason,
        )
        return JsonResponse({"ok": True, "draft": res})
    except LookupError as exc:
        return JsonResponse({"error": str(exc)}, status=404)
    except (ValueError, ValidationError) as exc:
        return _error(exc)


def _is_spector_event(definition) -> bool:
    return any(m.id == "spector_prospecting" for m in definition.modules)


def _serialize_spector_event(app, definition) -> dict:
    mod = next((m for m in definition.modules if m.id == "spector_prospecting"), None)
    triggers = [
        {
            "id": t.id,
            "name": t.name,
            "type": t.type.value,
            "enabled": t.enabled,
            "parameters": t.parameters,
        }
        for t in app.event_trigger_service.list()
        if t.event_id == definition.id
    ]
    last_exec = None
    with app.event_runner.repository.db.connect() as conn:
        row = conn.execute(
            """SELECT execution_id, status, created_at, updated_at, error
               FROM event_executions
               WHERE event_id = ?
               ORDER BY created_at DESC LIMIT 1""",
            (definition.id,),
        ).fetchone()
    if row is not None:
        exec_payload = app.event_runner.get_execution(str(row["execution_id"]))
        mod_data = {}
        if exec_payload is not None:
            for mres in exec_payload.modules:
                if mres.module_id == "spector_prospecting":
                    mod_data = dict(mres.data or {})
                    break
        last_exec = {
            "execution_id": str(row["execution_id"]),
            "status": str(row["status"]),
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
            "error": row["error"],
            "result": mod_data,
        }
    return {
        "id": definition.id,
        "name": definition.name,
        "enabled": definition.enabled,
        "config": dict(mod.config) if mod else {},
        "triggers": triggers,
        "last_execution": last_exec,
    }


def _slug_event_id(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_")[:48]
    if not base or not base[0].isalpha():
        base = f"evt_{base or 'busca'}"
    if not base.startswith("spector_"):
        base = f"spector_{base}"
    return base[:100]


def _create_or_update_spector_event(app, payload: dict) -> dict:
    app_cfg = app.context.config_manager.get().spector
    raw_name = str(payload.get("name") or "").strip()
    query = str(payload.get("query") or "").strip()
    city = str(payload["city"] if "city" in payload else (app_cfg.default_city or "")).strip()
    state = str(payload["state"] if "state" in payload else (app_cfg.default_state or "")).strip().upper()
    objective = str(payload.get("objective") or "").strip()
    scope_label = city or (f"Estado {state}" if state else "Nacional")
    name = raw_name or f"Spector · {query[:45] or 'Todos segmentos'} · {scope_label}"
    max_candidates = max(1, min(20, int(payload.get("max_candidates", 5))))
    min_score = float(payload.get("min_opportunity_score", 50.0))
    prepare_drafts = bool(payload.get("prepare_whatsapp_drafts", True))
    enabled = bool(payload.get("enabled", True))
    schedule_time = str(payload.get("schedule_time") or "").strip()
    raw_days = payload.get("schedule_days")
    schedule_days = (
        [int(d) for d in raw_days if isinstance(d, int) and 0 <= d <= 6]
        if isinstance(raw_days, list) and raw_days
        else list(range(7))
    )
    tz = str(payload.get("timezone") or app.context.config_manager.get().system.timezone or "America/Sao_Paulo").strip()

    req_id = str(payload.get("id") or "").strip()
    event_id = req_id or f"{_slug_event_id(name)}_{make_id('ev')[-6:].lower()}"
    existing = app.event_runner.get_event(event_id)
    if existing is not None and not _is_spector_event(existing):
        raise ValueError("Conflito com evento não pertencente ao Spector")

    module_cfg = {
        "query": query[:160],
        "city": city[:80],
        "state": state[:4],
        "objective": objective[:160],
        "max_candidates": max_candidates,
        "min_opportunity_score": max(0.0, min(100.0, min_score)),
        "prepare_whatsapp_drafts": prepare_drafts,
    }
    defn = app.event_runner.save_event(
        {
            "id": event_id,
            "name": name[:120],
            "enabled": enabled,
            "modules": [
                EventModule(
                    id="spector_prospecting",
                    enabled=True,
                    config=module_cfg,
                    timeout_seconds=300,
                ).model_dump(mode="json")
            ],
            "max_concurrency": 1,
            "timeout_seconds": 300,
        }
    )

    existing_triggers = [t for t in app.event_trigger_service.list() if t.event_id == defn.id]
    has_manual = any(t.type == TriggerType.MANUAL for t in existing_triggers)
    if not has_manual:
        app.event_trigger_service.create(
            {
                "name": f"Manual · {defn.name}"[:120],
                "type": TriggerType.MANUAL.value,
                "event_id": defn.id,
                "enabled": enabled,
                "parameters": {},
                "conditions": {
                    "require_active_session": False,
                    "respect_do_not_disturb": False,
                    "cooldown_seconds": 0,
                    "deduplication_seconds": 0,
                },
            }
        )
    sched_triggers = [t for t in existing_triggers if t.type == TriggerType.SCHEDULE]
    if schedule_time:
        sched_params = {"schedule": {"time": schedule_time, "days": schedule_days, "timezone": tz}}
        if sched_triggers:
            app.event_trigger_service.update(
                sched_triggers[0].id,
                {"parameters": sched_params, "enabled": enabled},
            )
        else:
            app.event_trigger_service.create(
                {
                    "name": f"Agenda {schedule_time} · {defn.name}"[:120],
                    "type": TriggerType.SCHEDULE.value,
                    "event_id": defn.id,
                    "enabled": enabled,
                    "parameters": sched_params,
                    "conditions": {
                        "require_active_session": False,
                        "respect_do_not_disturb": False,
                        "cooldown_seconds": 60,
                        "deduplication_seconds": 3600,
                    },
                }
            )
    else:
        for st in sched_triggers:
            app.event_trigger_service.delete(st.id)

    return _serialize_spector_event(app, defn)


@csrf_exempt
def spector_events_collection(request):
    if error := _local_operator_or_rbac(request, permission="read" if request.method == "GET" else "write"):
        return error
    app = get_application()
    if request.method == "GET":
        events = [
            _serialize_spector_event(app, defn)
            for defn in app.event_runner.list_events()
            if _is_spector_event(defn)
        ]
        pending_count = len(list_pending_outreach_drafts(app.spector_repository, limit=200))
        return JsonResponse(
            {
                "ok": True,
                "count": len(events),
                "events": events,
                "pending_approvals_count": pending_count,
            }
        )
    if request.method == "POST":
        try:
            payload = _body(request)
            created = _create_or_update_spector_event(app, payload)
            return JsonResponse({"ok": True, "event": created}, status=201)
        except (ValueError, ValidationError) as exc:
            return _error(exc)
    return JsonResponse({"error": "Use GET ou POST"}, status=405)


@csrf_exempt
def spector_event_run(request, event_id: str):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    if not _enabled():
        return JsonResponse({"error": "Spector está desativado."}, status=409)
    app = get_application()
    defn = app.event_runner.get_event(event_id)
    if defn is None or not _is_spector_event(defn):
        return JsonResponse({"error": "Evento Spector não encontrado"}, status=404)
    if not defn.enabled:
        return JsonResponse({"error": "Evento está pausado"}, status=409)
    manual = next(
        (t for t in app.event_trigger_service.list() if t.event_id == event_id and t.type == TriggerType.MANUAL and t.enabled),
        None,
    )
    if manual is None:
        return JsonResponse({"error": "Gatilho manual não encontrado"}, status=409)
    outcome = app.event_trigger_service.activate_manual(manual.id, context={"requested_via": "spector_ui"})
    activation_id = (outcome.get("activation") or {}).get("activation_id")
    execution_id = app.event_runner.find_execution(activation_id) if activation_id else None
    return JsonResponse(
        {"ok": bool(outcome.get("accepted")), **outcome, "execution_id": execution_id},
        status=202 if outcome.get("accepted") else 409,
    )


@csrf_exempt
def spector_event_toggle(request, event_id: str):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    app = get_application()
    defn = app.event_runner.get_event(event_id)
    if defn is None or not _is_spector_event(defn):
        return JsonResponse({"error": "Evento Spector não encontrado"}, status=404)
    payload = _body(request) if request.body else {}
    target_enabled = bool(payload["enabled"]) if "enabled" in payload else (not defn.enabled)
    updated = app.event_runner.update_event(event_id, {"enabled": target_enabled})
    for t in app.event_trigger_service.list():
        if t.event_id == event_id:
            app.event_trigger_service.set_enabled(t.id, target_enabled)
    return JsonResponse({"ok": True, "event": _serialize_spector_event(app, updated)})


@csrf_exempt
def spector_event_delete(request, event_id: str):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method not in ("POST", "DELETE"):
        return JsonResponse({"error": "Use DELETE ou POST"}, status=405)
    app = get_application()
    defn = app.event_runner.get_event(event_id)
    if defn is None or not _is_spector_event(defn):
        return JsonResponse({"error": "Evento Spector não encontrado"}, status=404)
    for t in app.event_trigger_service.list():
        if t.event_id == event_id:
            app.event_trigger_service.delete(t.id)
    app.event_runner.delete_event(event_id)
    return JsonResponse({"ok": True, "deleted": event_id})


@csrf_exempt
def spector_delegate(request):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    if not _enabled():
        return JsonResponse({"error": "Spector está desativado."}, status=409)
    try:
        payload = _body(request)
        prompt = str(payload.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("prompt é obrigatório")
        app = get_application()
        app_cfg = app.context.config_manager.get().spector
        default_city = str(payload.get("city") or app_cfg.default_city or "").strip()
        default_state = str(payload.get("state") or app_cfg.default_state or "").strip()
        intent = parse_delegate_intent(
            prompt,
            default_city=default_city,
            default_state=default_state,
            default_max_candidates=app_cfg.default_max_candidates or 10,
        )
        action = intent["action"]

        if action == "whatsapp_qr":
            wa = _channels().request_qr("whatsapp")
            return JsonResponse({"ok": True, "action": action, "message": f"QR Code WhatsApp atualizado ({wa.get('status', 'ok')}).", "whatsapp": wa, "llm_tokens_used": 0})
        if action == "whatsapp_status":
            wa = _channels().channel_status("whatsapp")
            st_lbl = "conectado" if wa.get("connected") else wa.get("status", "desconectado")
            return JsonResponse({"ok": True, "action": action, "message": f"WhatsApp: {st_lbl}.", "whatsapp": wa, "llm_tokens_used": 0})
        if action == "pending_approvals":
            drafts = list_pending_outreach_drafts(app.spector_repository, limit=20)
            msg = (
                f"{len(drafts)} rascunho(s) de 1ª abordagem WhatsApp aguardando sua aprovação na aba Eventos."
                if drafts
                else "Nenhuma abordagem WhatsApp pendente de aprovação."
            )
            return JsonResponse({"ok": True, "action": action, "message": msg, "count": len(drafts), "drafts": drafts, "target_tab": "events", "llm_tokens_used": 0})
        if action == "status":
            gp_cfg = app_cfg.google_places
            qsnap = _quota_manager().snapshot(gp_cfg.billing_account_ref)
            ent_sku = next((s for s in qsnap.get("skus", []) if s.get("key") == "text_search_enterprise"), None)
            avail = ent_sku.get("available") if ent_sku else "n/d"
            idx_h = _cnpj_local_health()
            msg = (
                f"Google Places: {'ativo' if gp_cfg.enabled else 'desativado'} (Enterprise disp.: {avail}) · "
                f"CNPJ Local: {idx_h.get('records_count', 0)} reg. · "
                f"Circuito: {'ABERTO' if qsnap.get('circuit_breaker', {}).get('blocked') else 'fechado'}."
            )
            return JsonResponse({"ok": True, "action": action, "message": msg, "quota": qsnap, "cnpj_local": idx_h, "target_tab": "config", "llm_tokens_used": 0})
        if action == "list_opportunities":
            dossiers = [
                sanitize_dossier_for_client(d)
                for d in app.spector_repository.list_opportunity_dossiers(limit=20)
            ]
            top_names = ", ".join(
                f"{d.get('company_name') or d.get('legal_name')} ({d.get('opportunity_score', 0)})"
                for d in dossiers[:5]
            )
            msg = f"{len(dossiers)} dossiê(s) persistido(s)." + (f" Principais: {top_names}." if top_names else "")
            return JsonResponse({"ok": True, "action": action, "message": msg, "count": len(dossiers), "dossiers": dossiers, "target_tab": "opportunities", "llm_tokens_used": 0})
        if action == "list_events":
            events = [
                _serialize_spector_event(app, d)
                for d in app.event_runner.list_events()
                if _is_spector_event(d)
            ]
            return JsonResponse({"ok": True, "action": action, "message": f"{len(events)} evento(s) autônomo(s) configurado(s).", "events": events, "target_tab": "events", "llm_tokens_used": 0})
        if action == "create_event":
            created = _create_or_update_spector_event(
                app,
                {
                    "name": f"Auto · {intent['query'][:45]}",
                    "query": intent["query"],
                    "city": intent.get("city") or default_city,
                    "state": intent.get("state") or default_state,
                    "max_candidates": intent.get("max_candidates", 5),
                    "schedule_time": intent.get("time") or "",
                    "prepare_whatsapp_drafts": True,
                },
            )
            when_txt = f" agendado às {intent['time']}" if intent.get("time") else " (manual)"
            return JsonResponse(
                {
                    "ok": True,
                    "action": action,
                    "message": f"Evento '{created['name']}' criado{when_txt}. Rascunhos exigirão aprovação humana no WhatsApp.",
                    "event": created,
                    "target_tab": "events",
                    "llm_tokens_used": 0,
                },
                status=201,
            )

        # Default: search (never auto-approves outreach)
        run_async = bool(payload.get("run_async", True))
        session = _bi_runtime().start_search(
            intent["query"],
            default_city=intent.get("city") or default_city,
            default_state=intent.get("state") or default_state,
            max_candidates=intent.get("max_candidates", app_cfg.default_max_candidates or 10),
            auto_enrich=app_cfg.auto_enrich_corporate,
            auto_quick_scan=True,
            run_async=run_async,
        )
        snap = session.snapshot()
        snap["dossiers"] = [sanitize_dossier_for_client(d) for d in snap.get("dossiers", [])]
        msg = (
            f"Investigação iniciada ({snap['session_id']}) para '{intent['query']}'"
            + (f" em {intent['city']}/{intent['state']}." if intent.get("city") else ".")
            if run_async
            else f"Investigação concluída: {len(snap['dossiers'])} dossiê(s) gerado(s)."
        )
        return JsonResponse(
            {
                "ok": True,
                "action": "search",
                "message": msg,
                "session": snap,
                "target_tab": "discovery" if run_async else "opportunities",
                "llm_tokens_used": 0,
            },
            status=202 if run_async else 200,
        )
    except (ValueError, ValidationError) as exc:
        return _error(exc)


@require_GET
def google_places_quota(request):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    app = get_application()
    gp_cfg = app.context.config_manager.get().spector.google_places
    qm = _quota_manager()
    snap = qm.snapshot(gp_cfg.billing_account_ref)
    creds = _credentials_manager()
    has_key = bool(creds.active_key_for_provider("google_places"))
    _bi_runtime().publish_quota_alerts(gp_cfg.billing_account_ref)
    return JsonResponse(
        {
            "ok": True,
            "credential_configured": has_key,
            "config": _gp_config_payload(gp_cfg),
            "quota": snap,
        }
    )


@csrf_exempt
def google_places_config(request):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        if payload.get("allow_paid_overage") is True:
            raise ValueError("allow_paid_overage não pode ser ativado no modo Zero-Cost (R$ 0,00)")

        app = get_application()
        cfg_mgr = app.context.config_manager
        gp_patch: dict = {}
        actor = request.spector_principal.label
        now_iso = utc_now().isoformat()
        for bool_k in ("enabled", "licensing_authorized", "exclusive_billing_declared"):
            if bool_k in payload:
                if not isinstance(payload[bool_k], bool):
                    raise ValueError(f"{bool_k} must be a boolean")
                gp_patch[bool_k] = payload[bool_k]
        if "licensing_authorized" in payload:
            if payload["licensing_authorized"]:
                gp_patch["licensing_authorization_mode"] = "operator_declared"
                gp_patch["licensing_authorized_by"] = actor
                gp_patch["licensing_authorized_at"] = now_iso
            else:
                gp_patch["licensing_authorization_mode"] = "none"
                gp_patch["licensing_authorized_by"] = ""
                gp_patch["licensing_authorized_at"] = ""
        if "exclusive_billing_declared" in payload:
            if payload["exclusive_billing_declared"]:
                gp_patch["exclusive_billing_declared_by"] = actor
                gp_patch["exclusive_billing_declared_at"] = now_iso
            else:
                gp_patch["exclusive_billing_declared_by"] = ""
                gp_patch["exclusive_billing_declared_at"] = ""
        if "billing_account_ref" in payload and str(payload["billing_account_ref"]).strip():
            gp_patch["billing_account_ref"] = str(payload["billing_account_ref"]).strip()
        if "distribution_mode" in payload:
            mode = str(payload["distribution_mode"]).strip()
            if mode not in ("adaptive", "intensive"):
                raise ValueError("distribution_mode must be adaptive or intensive")
            gp_patch["quotas"] = {"distribution_mode": mode}

        api_key = str(payload.get("api_key") or "").strip()
        if api_key:
            creds = _credentials_manager()
            if creds.get_provider("google_places") is None:
                creds.register_provider(
                    provider_id="google_places",
                    name="Google Places API (New)",
                    type="cloud",
                    endpoint="https://places.googleapis.com/v1",
                    priority=50,
                    litellm_provider="google_places",
                )
            existing_creds = creds.list_credentials("google_places")
            if existing_creds:
                creds.replace_credential(credential_id=existing_creds[0].credential_id, key=api_key)
            else:
                creds.add_credential(provider_id="google_places", key=api_key)

        if gp_patch:
            persist = cfg_mgr._repository is not None
            cfg_mgr.update({"spector": {"google_places": gp_patch}}, persist=persist, updated_by=actor)
            _BI_RUNTIMES.clear()

        gp_cfg = cfg_mgr.get().spector.google_places
        return JsonResponse(
            {
                "ok": True,
                "credential_configured": bool(_credentials_manager().active_key_for_provider("google_places")),
                "config": _gp_config_payload(gp_cfg),
                "quota": _quota_manager().snapshot(gp_cfg.billing_account_ref),
            }
        )
    except (ValueError, ValidationError) as exc:
        return _error(exc)
    except RuntimeError as exc:
        return JsonResponse({"error": str(exc)}, status=409)


@require_GET
def bigquery_status(request):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    return JsonResponse({"ok": True, **_bigquery_status_payload()})


@csrf_exempt
def bigquery_config(request):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        if payload.get("allow_paid_queries") is True:
            raise ValueError("allow_paid_queries não pode ser ativado no modo Zero-Cost")

        app = get_application()
        cfg_mgr = app.context.config_manager
        patch: dict = {}
        for bool_k in ("enabled", "sandbox_only", "auto_prepare_region", "include_simples"):
            if bool_k in payload:
                if not isinstance(payload[bool_k], bool):
                    raise ValueError(f"{bool_k} must be a boolean")
                patch[bool_k] = payload[bool_k]
        for str_k in ("project_id", "credentials_path", "dataset_project", "dataset_name"):
            if str_k in payload:
                if not isinstance(payload[str_k], str):
                    raise ValueError(f"{str_k} must be a string")
                patch[str_k] = payload[str_k].strip()
        for int_k in ("max_bytes_per_query", "monthly_free_limit_bytes", "safety_margin_percent"):
            if int_k in payload and payload[int_k] is not None:
                val = int(payload[int_k])
                if int_k == "safety_margin_percent" and not (1 <= val <= 50):
                    raise ValueError("safety_margin_percent must be between 1 and 50")
                if int_k != "safety_margin_percent" and val < 1_048_576:
                    raise ValueError(f"{int_k} must be at least 1048576 bytes (1 MiB)")
                patch[int_k] = val

        if patch:
            persist = cfg_mgr._repository is not None
            cfg_mgr.update({"spector": {"bigquery": patch}}, persist=persist, updated_by=request.spector_principal.label)
            _BI_RUNTIMES.clear()

        return JsonResponse({"ok": True, **_bigquery_status_payload()})
    except (ValueError, ValidationError) as exc:
        return _error(exc)


@csrf_exempt
def bigquery_estimate(request):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        uf = str(payload.get("uf") or "").strip().upper()
        ibge = str(payload.get("municipality_ibge") or "").strip()
        city_name = str(payload.get("municipality_name") or "").strip()
        if not ibge and uf and city_name:
            resolved = resolve_municipality_ibge(city_name, uf)
            if resolved is not None:
                ibge = resolved.ibge_code
                city_name = resolved.canonical_name
        competencia = str(payload.get("competencia") or "").strip() or None
        include_simples = bool(payload.get("include_simples", False))
        adapter = _bigquery_adapter()
        result = adapter.estimate_regional_import(
            uf,
            ibge,
            competencia=competencia,
            include_simples=include_simples,
        )
        return JsonResponse(result, status=200 if result.get("ok") else 409)
    except (ValueError, ValidationError, BigQueryError) as exc:
        return _error(exc)


@csrf_exempt
def bigquery_import(request):
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)
    try:
        payload = _body(request)
        uf = str(payload.get("uf") or "").strip().upper()
        ibge = str(payload.get("municipality_ibge") or "").strip()
        city_name = str(payload.get("municipality_name") or "").strip()
        if not ibge and uf and city_name:
            resolved = resolve_municipality_ibge(city_name, uf)
            if resolved is not None:
                ibge = resolved.ibge_code
                city_name = resolved.canonical_name
        elif ibge and not city_name:
            resolved_by_code = resolve_by_ibge_code(ibge)
            if resolved_by_code is not None:
                city_name = resolved_by_code.canonical_name
                if not uf:
                    uf = resolved_by_code.uf
        competencia = str(payload.get("competencia") or "").strip() or None
        force_refresh = bool(payload.get("force_refresh", False))
        include_simples = bool(payload.get("include_simples", False))
        if not uf or not ibge:
            raise ValueError("uf e municipality_ibge (ou municipality_name reconhecido no IBGE) são obrigatórios")

        with _BQ_IMPORT_LOCK:
            if _BQ_IMPORT_STATE["running"]:
                return JsonResponse({"error": "Importação BigQuery já está em execução"}, status=409)
            _BQ_IMPORT_STATE.update(
                {
                    "running": True,
                    "stage": "starting",
                    "uf": uf,
                    "municipality_ibge": ibge,
                    "municipality_name": city_name,
                    "records_imported": 0,
                    "estimated_bytes": None,
                    "processed_bytes": None,
                    "billed_bytes": None,
                    "error": None,
                    "updated_at": utc_now().isoformat(),
                }
            )

        def _on_progress(evt: dict) -> None:
            with _BQ_IMPORT_LOCK:
                _BQ_IMPORT_STATE.update({**evt, "updated_at": utc_now().isoformat()})

        try:
            adapter = _bigquery_adapter()
            result = adapter.import_region_to_local_index(
                index_path=_cnpj_local_path(),
                uf=uf,
                municipality_ibge=ibge,
                municipality_name=city_name,
                competencia=competencia,
                force_refresh=force_refresh,
                include_simples=include_simples,
                on_progress=_on_progress,
            )
            with _BQ_IMPORT_LOCK:
                _BQ_IMPORT_STATE.update(
                    {
                        "running": False,
                        "stage": result.get("status") or "done",
                        "records_imported": int(result.get("records_imported") or 0),
                        "estimated_bytes": result.get("estimated_bytes"),
                        "processed_bytes": result.get("processed_bytes"),
                        "billed_bytes": result.get("billed_bytes"),
                        "error": result.get("reason") if not result.get("ok") else None,
                        "updated_at": utc_now().isoformat(),
                    }
                )
            if result.get("ok") and result.get("status") == "imported":
                _BI_RUNTIMES.clear()
            return JsonResponse(
                {**result, "status_snapshot": _bigquery_status_payload()},
                status=200 if result.get("ok") else 409,
            )
        except Exception as exc:
            with _BQ_IMPORT_LOCK:
                _BQ_IMPORT_STATE.update(
                    {
                        "running": False,
                        "stage": "error",
                        "error": str(exc),
                        "updated_at": utc_now().isoformat(),
                    }
                )
            raise
    except (ValueError, ValidationError, BigQueryError) as exc:
        return _error(exc)


@require_GET
def rfb_capitals_status(request):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    with _RFB_IMPORT_LOCK:
        snap = dict(_RFB_IMPORT_STATE)
    return JsonResponse({"ok": True, "rfb_capitals": snap, "cnpj_local": _cnpj_local_health()})


@csrf_exempt
@require_POST
def rfb_capitals_import(request):
    """Download Receita Federal Dados Abertos ZIPs filtered ONLY for Brazilian capitals."""
    if error := _local_operator_or_rbac(request, permission="write"):
        return error
    try:
        payload = _body(request) if request.body else {}
        active_only = bool(payload.get("active_only", True))
        competencia = str(payload.get("competencia") or "").strip() or None
        raw_ufs = payload.get("ufs")
        ufs = [str(u).strip().upper() for u in raw_ufs] if isinstance(raw_ufs, list) else None
        run_sync = bool(payload.get("sync", False))

        with _RFB_IMPORT_LOCK:
            if _RFB_IMPORT_STATE["running"]:
                return JsonResponse({"error": "Download das capitais RFB já está em andamento."}, status=409)
            _RFB_IMPORT_STATE.update(
                {
                    "running": True,
                    "stage": "starting",
                    "competencia": competencia or "",
                    "file": "",
                    "current": 0,
                    "total": 0,
                    "records_imported": 0,
                    "capitals_count": 0,
                    "error": None,
                    "updated_at": utc_now().isoformat(),
                }
            )

        def _on_progress(evt: dict) -> None:
            with _RFB_IMPORT_LOCK:
                _RFB_IMPORT_STATE.update({**evt, "updated_at": utc_now().isoformat()})

        def _worker() -> dict:
            from .providers.receita_importer import download_and_import_rfb_capitals

            try:
                res = download_and_import_rfb_capitals(
                    output_db_path=_cnpj_local_path(),
                    competencia=competencia,
                    ufs=ufs,
                    active_only=active_only,
                    on_progress=_on_progress,
                )
                with _RFB_IMPORT_LOCK:
                    _RFB_IMPORT_STATE.update(
                        {
                            "running": False,
                            "stage": "completed",
                            "competencia": res.get("competencia", ""),
                            "records_imported": res.get("records_imported", 0),
                            "capitals_count": res.get("capitals_count", 0),
                            "error": None,
                            "updated_at": utc_now().isoformat(),
                        }
                    )
                _BI_RUNTIMES.clear()
                return res
            except Exception as exc:  # noqa: BLE001
                with _RFB_IMPORT_LOCK:
                    _RFB_IMPORT_STATE.update(
                        {
                            "running": False,
                            "stage": "error",
                            "error": str(exc),
                            "updated_at": utc_now().isoformat(),
                        }
                    )
                if run_sync:
                    raise
                return {"ok": False, "error": str(exc)}

        if run_sync:
            res = _worker()
            return JsonResponse(res, status=200)

        threading.Thread(target=_worker, name="oros-rfb-capitals", daemon=True).start()
        with _RFB_IMPORT_LOCK:
            snap = dict(_RFB_IMPORT_STATE)
        return JsonResponse({"ok": True, "status": "started", "rfb_capitals": snap}, status=202)
    except (ValueError, ValidationError) as exc:
        with _RFB_IMPORT_LOCK:
            _RFB_IMPORT_STATE["running"] = False
        return _error(exc)


@require_GET
def bi_metrics(request):
    """Return redacted SPECTOR BI telemetry metrics."""
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    return JsonResponse({"ok": True, "metrics": _bi_runtime().telemetry.snapshot()})


@csrf_exempt
@require_POST
def companies_lookup(request):
    """Resolve saved favorite company identifiers (id, maps_url, trade/legal name) from SQLite."""
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    try:
        payload = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "Corpo JSON inválido."}, status=400)
    raw_ids = payload.get("ids") if isinstance(payload, dict) else []
    if not isinstance(raw_ids, list):
        return JsonResponse({"error": "ids deve ser uma lista."}, status=400)
    keys = [str(x).strip() for x in raw_ids if str(x or "").strip()][:200]
    if not keys:
        return JsonResponse({"ok": True, "companies": []})

    placeholders = ",".join("?" for _ in keys)
    params = [*keys, *keys, *keys, *keys]
    sql = f"""
        SELECT (SELECT cc.campaign_id FROM spector_campaign_company cc
                WHERE cc.company_id = c.id ORDER BY cc.discovered_at DESC LIMIT 1) AS campaign_id,
               c.id AS company_id,
               (SELECT cc.discovered_at FROM spector_campaign_company cc
                WHERE cc.company_id = c.id ORDER BY cc.discovered_at DESC LIMIT 1) AS discovered_at,
               (SELECT cc.status FROM spector_campaign_company cc
                WHERE cc.company_id = c.id ORDER BY cc.discovered_at DESC LIMIT 1) AS link_status,
               c.legal_name, c.trade_name, c.document_number, c.website, c.address,
               c.city, c.state, c.phone AS company_phone, c.email AS company_email,
               c.social_profiles_json,
               c.company_type, c.legal_nature, c.company_size, c.tax_regime, c.share_capital,
               c.revenue_info, c.revenue_source, c.employee_count_info, c.employee_count_source,
               c.owner_full_name, c.partners_json, c.cnae_main, c.cnae_description,
               c.registration_status, c.founded_at, c.maps_url, c.maps_category,
               c.enrichment_status, c.enrichment_sources_json,
               c.maps_rating, c.maps_reviews_count, c.website_status,
               c.website_checked_at, c.offer_eligible, c.offer_reason,
               c.field_attributes_json,
               (SELECT os.state FROM spector_opportunity_state os
                WHERE os.company_id = c.id ORDER BY os.updated_at DESC LIMIT 1) AS workflow_state,
               (SELECT ct.id FROM spector_contact ct WHERE ct.company_id = c.id ORDER BY ct.updated_at DESC LIMIT 1) AS contact_id,
               (SELECT ct.name FROM spector_contact ct WHERE ct.company_id = c.id ORDER BY ct.updated_at DESC LIMIT 1) AS contact_name,
               (SELECT COALESCE(ct.phone, ct.email) FROM spector_contact ct WHERE ct.company_id = c.id ORDER BY ct.updated_at DESC LIMIT 1) AS contact_value,
               (SELECT od.id FROM spector_outreach_draft od WHERE od.company_id = c.id ORDER BY od.updated_at DESC LIMIT 1) AS latest_draft_id,
               (SELECT od.message FROM spector_outreach_draft od WHERE od.company_id = c.id ORDER BY od.updated_at DESC LIMIT 1) AS latest_draft_content,
               (SELECT od.sent_at FROM spector_outreach_draft od WHERE od.company_id = c.id ORDER BY od.updated_at DESC LIMIT 1) AS latest_draft_sent_at
        FROM spector_company c
        WHERE c.id IN ({placeholders})
           OR c.maps_url IN ({placeholders})
           OR c.trade_name IN ({placeholders})
           OR c.legal_name IN ({placeholders})
        ORDER BY c.updated_at DESC
    """
    app = get_application()
    companies: list[dict] = []
    seen_ids: set[str] = set()
    with app.spector_repository.db.connect() as conn:
        for row in conn.execute(sql, params).fetchall():
            item = _format_opportunity_row(row)
            cid = str(item.get("company_id") or "")
            if cid and cid in seen_ids:
                continue
            if cid:
                seen_ids.add(cid)
            companies.append(item)
    return JsonResponse({"ok": True, "companies": companies})
