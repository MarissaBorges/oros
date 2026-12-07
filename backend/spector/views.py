import logging
import json
import ipaddress
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET
from pydantic import ValidationError

from backend.app.bootstrap import get_application
from backend.config.config_manager import ConfigManager
from .campaigns import CampaignManager, CampaignNotFound
from .services import ServiceCatalog, ServiceConflict, ServiceNotFound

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


def _enabled() -> bool:
    return ConfigManager().load().spector.enabled


def _local_only(request) -> bool:
    try:
        address = ipaddress.ip_address(request.META.get("REMOTE_ADDR", ""))
        hostname = urlsplit("//" + request.get_host()).hostname
    except ValueError:
        return False
    return address.is_loopback and hostname in {"localhost", "127.0.0.1", "::1"}


def _availability_error(request):
    if not _local_only(request):
        return JsonResponse({"error": "Local access only"}, status=403)
    if not _enabled():
        return JsonResponse({"error": "Spector disabled"}, status=404)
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
    if isinstance(exc, (ServiceNotFound, CampaignNotFound)):
        status_code = 404
    elif isinstance(exc, (ServiceConflict, sqlite3.IntegrityError)):
        status_code = 409
    else:
        status_code = 400
    return JsonResponse({"error": str(exc)}, status=status_code)


@ensure_csrf_cookie
@require_GET
def services_page(request):
    if error := _availability_error(request):
        return error
    page = Path(__file__).resolve().parent / "services.html"
    return HttpResponse(page.read_text(encoding="utf-8"), content_type="text/html; charset=utf-8")


@csrf_protect
def services_collection(request):
    if error := _availability_error(request):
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
    if error := _availability_error(request):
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
    if error := _availability_error(request):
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
    if error := _availability_error(request):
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
    if error := _availability_error(request):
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
    if error := _availability_error(request):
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
    if error := _availability_error(request):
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
    if error := _availability_error(request):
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
    if error := _availability_error(request):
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
