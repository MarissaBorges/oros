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
from django.views.decorators.http import require_GET
from pydantic import ValidationError

from backend.app.bootstrap import get_application
import backend.app.bootstrap as _bootstrap_mod
from backend.config.config_manager import ConfigManager
from backend.contracts.common import make_id, utc_now
from .analytics import SpectorAnalytics
from .approvals import ApprovalError, ApprovalNotFound, OutreachApprovalService, draft_content_hash
from .campaigns import CampaignManager, CampaignNotFound
from .channels import ChannelDeliveryError, OutreachDispatcher, WhatsAppWebBotAdapter
from .conversations import ConversationManager
from .discovery import DiscoveryEngine
from .dossier import OpportunityDossierService, OpportunityNotFound
from .handoff import HandoffNotFound, HandoffService
from .models import Company, Contact, OutreachDraft
from .problem_detection import ProblemDetectionEngine
from .qualification import QualificationEngine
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
        app.spector_repository, channels, campaigns=_campaigns()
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
        result = dispatcher.receive_inbound(channel, payload)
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
        "web_search": "Busca web governada via ExecutionGateway (DuckDuckGo / Web Search)",
        "web_extract": "Extração de páginas públicas via ExecutionGateway",
    }
    discovery = _discovery()
    items = []
    for name, conn in discovery.connectors.items():
        items.append(
            {
                "name": name,
                "enabled": True,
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
) -> str:
    manager = _campaigns()
    repo = get_application().spector_repository
    if campaign_id:
        existing = manager.get_campaign(campaign_id)
        if existing["status"] == "draft":
            manager.activate(campaign_id)
        return campaign_id

    clean_market = target_market.strip() or query.strip() or "Empresas B2B locais"
    clean_region = target_region.strip()
    business_types = [query.strip()] if query.strip() else []

    with repo.db.connect() as conn:
        row = conn.execute(
            "SELECT id, status FROM spector_campaign WHERE name = ? ORDER BY created_at DESC LIMIT 1",
            ("Prospecção Manual Spector",),
        ).fetchone()

    if row is not None:
        cid = str(row["id"])
        if query.strip() or target_market.strip() or target_region.strip():
            update_payload: dict = {}
            if target_market.strip() or query.strip():
                update_payload["target_market"] = clean_market
            if target_region.strip():
                update_payload["target_region"] = clean_region
            if business_types:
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
                      r.last_error, r.created_at, r.updated_at,
                      (SELECT COUNT(*) FROM spector_discovery_query q WHERE q.run_id = r.id) AS queries_count,
                      (SELECT COUNT(*) FROM spector_discovery_hit h WHERE h.run_id = r.id) AS hits_count
               FROM spector_discovery_run r
               ORDER BY r.created_at DESC LIMIT 10"""
        ).fetchall()
        recent_runs = [dict(r) for r in run_rows]

        opp_rows = conn.execute(
            """SELECT cc.campaign_id, cc.company_id, cc.discovered_at, cc.status AS link_status,
                      c.legal_name AS company_name, c.website, c.city, c.state, c.phone AS company_phone,
                      c.email AS company_email,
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
        recent_opportunities = []
        for row in opp_rows:
            item = dict(row)
            item["recipient"] = item.get("contact_value") or item.get("company_phone") or item.get("company_email") or ""
            item["status"] = item.get("workflow_state") or item.get("link_status") or "discovered"
            recent_opportunities.append(item)

    is_active = bool(enabled and (whatsapp.get("connected") or counts["campaigns_active"] > 0))
    return {
        "module": "spector",
        "enabled": enabled,
        "active": is_active,
        "status_label": "active" if is_active else ("ready" if enabled else "inactive"),
        "whatsapp": whatsapp,
        "timestamps": {
            "last_run_at": last_run_at,
            "last_search_at": last_search_at,
            "last_message_sent_at": last_message_sent_at,
        },
        "sources": sources,
        "counts": counts,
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
        sources = payload.get("sources")
        if sources is None:
            sources = list(discovery.connectors.keys())
        if not isinstance(sources, list) or not sources:
            raise ValueError("Selecione ao menos uma fonte de prospecção")

        max_queries = int(payload.get("max_queries", 3))
        max_candidates = int(payload.get("max_candidates", 10))
        campaign_id = _ensure_manual_campaign(
            campaign_id=payload.get("campaign_id") or None,
            target_market=str(payload.get("target_market") or ""),
            target_region=str(payload.get("target_region") or ""),
            query=str(payload.get("query") or ""),
        )
        run_id = discovery.start(
            campaign_id,
            sources=[str(s) for s in sources],
            max_queries=max_queries,
            max_candidates=max_candidates,
            excluded_domains=payload.get("excluded_domains") or None,
        )
        run_data = discovery.get_run(run_id)
        for _ in range(max_queries + 1):
            if run_data["status"] not in ("ready", "running"):
                break
            run_data = discovery.execute_next(run_id)
        hits = discovery.hits(run_id)
        return JsonResponse(
            {
                "ok": True,
                "campaign_id": campaign_id,
                "run": run_data,
                "hits": hits,
                "last_search_at": run_data.get("updated_at"),
                "overview": _build_overview_payload(),
            }
        )
    except (ValueError, ValidationError, sqlite3.IntegrityError) as exc:
        return _error(exc)
    except RuntimeError as exc:
        return JsonResponse({"error": str(exc)}, status=409)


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
    except RuntimeError as exc:
        return JsonResponse({"error": str(exc)}, status=409)
