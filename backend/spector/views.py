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
from backend.config.config_manager import ConfigManager
from .analytics import SpectorAnalytics
from .approvals import ApprovalError, ApprovalNotFound, OutreachApprovalService
from .campaigns import CampaignManager, CampaignNotFound
from .channels import ChannelDeliveryError, OutreachDispatcher, WhatsAppWebBotAdapter
from .conversations import ConversationManager
from .dossier import OpportunityDossierService, OpportunityNotFound
from .handoff import HandoffNotFound, HandoffService
from .problem_detection import ProblemDetectionEngine
from .qualification import QualificationEngine
from .security import SpectorAuthError, SpectorPermissionError, SpectorSecurityService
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


def _enabled() -> bool:
    return ConfigManager().load().spector.enabled


def _local_only(request) -> bool:
    try:
        address = ipaddress.ip_address(request.META.get("REMOTE_ADDR", ""))
        hostname = urlsplit("//" + request.get_host()).hostname
    except ValueError:
        return False
    return address.is_loopback and hostname in {"localhost", "127.0.0.1", "::1"}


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
