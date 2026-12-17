import csv
import io
import ipaddress
import json
import logging
import os
import sqlite3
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
from backend.intelligence.credentials.manager import CredentialManager
from backend.research_runtime.connectors import SearchConnector
from .analytics import SpectorAnalytics
from .approvals import ApprovalError, ApprovalNotFound, OutreachApprovalService, draft_content_hash
from .billing.google_places.quota_manager import QuotaManager
from .business.discovery import (
    MultiSourceDiscoveryOrchestrator,
    OSMProviderAdapter,
    SearXNGProviderAdapter,
)
from .business.enrichment_engine import WebEnrichmentEngine
from .business.evidence import build_attributes_from_company, filter_persistable_attributes
from .campaigns import CampaignManager, CampaignNotFound
from .channels import ChannelDeliveryError, OutreachDispatcher, WhatsAppWebBotAdapter
from .conversations import ConversationManager
from .discovery import DiscoveryEngine
from .dossier import OpportunityDossierService, OpportunityNotFound
from .enrichment import (
    BRAZILIAN_STATES,
    CorporateEnrichmentService,
    GeoSearchScope,
    GoogleMapsWebConnector,
    MapsBusinessConnector,
    normalize_uf,
)
from .handoff import HandoffNotFound, HandoffService
from .models import Company, Contact, OutreachDraft
from .problem_detection import ProblemDetectionEngine
from .providers.brasilapi import BrasilAPICNPJProvider
from .providers.cnpj_local import CNPJIntelligenceService
from .qualification import QualificationEngine
from .runtime import SpectorBIRuntime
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


def _spector_config_payload() -> dict:
    app = get_application()
    cfg = app.context.config_manager.get().spector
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
        "google_places": {
            "enabled": cfg.google_places.enabled,
            "licensing_authorized": cfg.google_places.licensing_authorized,
            "billing_account_ref": cfg.google_places.billing_account_ref,
            "distribution_mode": cfg.google_places.quotas.distribution_mode,
        },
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
        for key in ("default_city", "default_region", "default_country"):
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

        app = get_application()
        cfg_mgr = app.context.config_manager
        persist = cfg_mgr._repository is not None
        if patch:
            cfg_mgr.update({"spector": patch}, persist=persist, updated_by=request.spector_principal.label)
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

        if company_id is None:
            company = Company(legal_name=company_name, phone=recipient, source_status="observed")
            repo.save(company)
            company_id = company.id
        else:
            existing_company = repo.get(Company, company_id)
            if existing_company is None:
                raise OpportunityNotFound("Empresa não encontrada")

        now_iso = utc_now().isoformat()
        with repo.db.transaction() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO spector_campaign_company (campaign_id, company_id, discovered_at) VALUES (?,?,?)",
                (campaign_id, company_id, now_iso),
            )
            contact_row = conn.execute(
                "SELECT id FROM spector_contact WHERE company_id = ? AND (phone = ? OR email = ?) LIMIT 1",
                (company_id, recipient, recipient),
            ).fetchone()
        if contact_row is not None:
            contact_id = str(contact_row["id"])
        else:
            contact = Contact(
                company_id=company_id,
                name=contact_name,
                phone=recipient if "@" not in recipient else None,
                email=recipient if "@" in recipient else None,
                channel=channel,
                verification_status="observed",
            )
            repo.save(contact)
            contact_id = contact.id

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
    tools = app.spector_agents.tools if getattr(app, "spector_agents", None) is not None else None
    search_conn = SearchConnector(config_manager=app.context.config_manager)
    osm_adapter = OSMProviderAdapter(MapsBusinessConnector(config=app.context.config_manager))
    searx_adapter = (
        SearXNGProviderAdapter(web_connector=GoogleMapsWebConnector(tools))
        if tools is not None and tools.is_governed
        else SearXNGProviderAdapter(search_connector=search_conn)
    )
    orch = MultiSourceDiscoveryOrchestrator([osm_adapter, searx_adapter])
    runtime = SpectorBIRuntime(
        discovery_orchestrator=orch,
        web_enricher=WebEnrichmentEngine(search_connector=search_conn),
        cnpj_service=CNPJIntelligenceService(remote_provider=BrasilAPICNPJProvider()),
        notification_manager=app.notification_manager,
        quota_manager=_quota_manager(),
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
            auto_enrich=bool(payload.get("auto_enrich", app_cfg.auto_enrich_corporate)),
            auto_quick_scan=bool(payload.get("auto_quick_scan", True)),
            offered_service_tags=list(payload.get("service_tags") or []),
            run_async=bool(payload.get("run_async", True)),
        )
        return JsonResponse({"ok": True, "session": session.snapshot()}, status=202 if payload.get("run_async", True) else 200)
    except (ValueError, ValidationError) as exc:
        return _error(exc)


@require_GET
def bi_search_detail(request, session_id: str):
    if error := _local_operator_or_rbac(request, permission="read"):
        return error
    session = _bi_runtime().get_session(session_id)
    if session is None:
        return JsonResponse({"error": "Sessão BI não encontrada"}, status=404)
    return JsonResponse({"ok": True, "session": session.snapshot()})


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
            "config": {
                "enabled": gp_cfg.enabled,
                "licensing_authorized": gp_cfg.licensing_authorized,
                "billing_account_ref": gp_cfg.billing_account_ref,
                "mode": gp_cfg.billing.mode,
                "allow_paid_overage": gp_cfg.billing.allow_paid_overage,
                "distribution_mode": gp_cfg.quotas.distribution_mode,
            },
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
        for bool_k in ("enabled", "licensing_authorized"):
            if bool_k in payload:
                if not isinstance(payload[bool_k], bool):
                    raise ValueError(f"{bool_k} must be a boolean")
                gp_patch[bool_k] = payload[bool_k]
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
            cfg_mgr.update({"spector": {"google_places": gp_patch}}, persist=persist, updated_by=request.spector_principal.label)

        gp_cfg = cfg_mgr.get().spector.google_places
        return JsonResponse(
            {
                "ok": True,
                "credential_configured": bool(_credentials_manager().active_key_for_provider("google_places")),
                "config": {
                    "enabled": gp_cfg.enabled,
                    "licensing_authorized": gp_cfg.licensing_authorized,
                    "billing_account_ref": gp_cfg.billing_account_ref,
                    "distribution_mode": gp_cfg.quotas.distribution_mode,
                    "allow_paid_overage": gp_cfg.billing.allow_paid_overage,
                },
                "quota": _quota_manager().snapshot(gp_cfg.billing_account_ref),
            }
        )
    except (ValueError, ValidationError) as exc:
        return _error(exc)
    except RuntimeError as exc:
        return JsonResponse({"error": str(exc)}, status=409)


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
