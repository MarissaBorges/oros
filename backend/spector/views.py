import logging
import json
import ipaddress
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET
from pydantic import ValidationError

from backend.app.bootstrap import get_application
from backend.config.config_manager import ConfigManager
from .services import ServiceCatalog, ServiceConflict, ServiceNotFound

logger = logging.getLogger(__name__)


@require_GET
def status(request):
    enabled = ConfigManager().load().spector.enabled
    logger.debug("Spector status requested: enabled=%s", enabled)
    return JsonResponse({"module": "spector", "enabled": enabled})


def _catalog() -> ServiceCatalog:
    return ServiceCatalog(get_application().spector_repository)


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
    if isinstance(exc, ServiceNotFound):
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
