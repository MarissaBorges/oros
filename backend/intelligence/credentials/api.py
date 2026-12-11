"""Endpoints administrativos de credenciais (somente JSON; chave nunca exposta).

Requerem a variável de ambiente ``OROS_MASTER_KEY``. Se ausente, as operações
de gravação devolvem um erro genérico instruindo o operador a defini-la.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.http import JsonResponse, HttpRequest
from django.views.decorators.http import require_http_methods

from backend.infrastructure.persistence.database import SQLiteDatabase
from backend.intelligence.credentials.manager import CredentialManager, MasterKeyError

_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_DB_PATH = _ROOT / "data" / "database" / "oros.sqlite3"


def _manager(request: HttpRequest) -> CredentialManager:
    db = SQLiteDatabase(_DB_PATH)
    return CredentialManager(db)


def _error(message: str, status: int = 400) -> JsonResponse:
    return JsonResponse({"ok": False, "error": message}, status=status)


@require_http_methods(["GET"])
def list_providers(request: HttpRequest) -> JsonResponse:
    try:
        mgr = _manager(request)
        providers = [
            {
                "provider_id": p.provider_id,
                "name": p.name,
                "type": p.type,
                "endpoint": p.endpoint,
                "status": p.status,
                "priority": p.priority,
            }
            for p in mgr.list_providers()
        ]
        return JsonResponse({"ok": True, "providers": providers})
    except Exception as exc:  # pragma: no cover - infraestrutura
        return _error(str(exc), 500)


@require_http_methods(["POST"])
def register_provider(request: HttpRequest) -> JsonResponse:
    try:
        data = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return _error("Corpo JSON inválido.")
    provider_id = data.get("provider_id")
    name = data.get("name")
    if not provider_id or not name:
        return _error("provider_id e nome são obrigatórios.")
    try:
        mgr = _manager(request)
        mgr.register_provider(
            provider_id=provider_id,
            name=name,
            type=data.get("type", "cloud"),
            endpoint=data.get("endpoint"),
            status=data.get("status", "available"),
            priority=int(data.get("priority", 0)),
        )
        return JsonResponse({"ok": True, "provider_id": provider_id})
    except MasterKeyError as exc:
        return _error(str(exc), 503)
    except Exception as exc:
        return _error(str(exc), 500)


@require_http_methods(["GET"])
def list_credentials(request: HttpRequest, provider_id: str) -> JsonResponse:
    try:
        mgr = _manager(request)
        creds = [
            {
                "credential_id": c.credential_id,
                "provider_id": c.provider_id,
                "masked_key": c.masked_key,
                "is_active": c.is_active,
                "auth_state": c.auth_state,
                "created_at": c.created_at,
                "last_validated_at": c.last_validated_at,
            }
            for c in mgr.list_credentials(provider_id)
        ]
        return JsonResponse({"ok": True, "credentials": creds})
    except MasterKeyError as exc:
        return _error(str(exc), 503)
    except Exception as exc:
        return _error(str(exc), 500)


@require_http_methods(["POST"])
def add_credential(request: HttpRequest, provider_id: str) -> JsonResponse:
    try:
        data = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return _error("Corpo JSON inválido.")
    key = data.get("key")
    if not key:
        return _error("A chave da API é obrigatória.")
    try:
        mgr = _manager(request)
        credential_id = mgr.add_credential(provider_id=provider_id, key=key)
        return JsonResponse(
            {"ok": True, "credential_id": credential_id, "masked": mgr.list_credentials(provider_id)[-1].masked_key}
        )
    except MasterKeyError as exc:
        return _error(str(exc), 503)
    except ValueError as exc:
        return _error(str(exc), 400)
    except Exception as exc:
        return _error(str(exc), 500)


@require_http_methods(["POST"])
def toggle_credential(request: HttpRequest, credential_id: str) -> JsonResponse:
    try:
        data = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return _error("Corpo JSON inválido.")
    active = bool(data.get("active", False))
    try:
        mgr = _manager(request)
        mgr.set_credential_active(credential_id, active)
        return JsonResponse({"ok": True, "credential_id": credential_id, "active": active})
    except MasterKeyError as exc:
        return _error(str(exc), 503)
    except Exception as exc:
        return _error(str(exc), 500)


@require_http_methods(["POST"])
def validate_credential(request: HttpRequest, credential_id: str) -> JsonResponse:
    try:
        data = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return _error("Corpo JSON inválido.")
    auth_state = data.get("auth_state", "valid")
    try:
        mgr = _manager(request)
        mgr.validate_credential(credential_id, auth_state=auth_state)
        return JsonResponse({"ok": True, "credential_id": credential_id, "auth_state": auth_state})
    except MasterKeyError as exc:
        return _error(str(exc), 503)
    except Exception as exc:
        return _error(str(exc), 500)


@require_http_methods(["POST"])
def replace_credential(request: HttpRequest, credential_id: str) -> JsonResponse:
    try:
        data = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return _error("Corpo JSON inválido.")
    key = data.get("key")
    if not key:
        return _error("A nova chave é obrigatória.")
    try:
        mgr = _manager(request)
        mgr.replace_credential(credential_id=credential_id, key=key)
        return JsonResponse({"ok": True, "credential_id": credential_id})
    except MasterKeyError as exc:
        return _error(str(exc), 503)
    except KeyError as exc:
        return _error(str(exc), 404)
    except Exception as exc:
        return _error(str(exc), 500)


@require_http_methods(["DELETE"])
def remove_credential(request: HttpRequest, credential_id: str) -> JsonResponse:
    try:
        mgr = _manager(request)
        removed = mgr.remove_credential(credential_id)
        if not removed:
            return _error("Credencial não encontrada.", 404)
        return JsonResponse({"ok": True, "credential_id": credential_id})
    except MasterKeyError as exc:
        return _error(str(exc), 503)
    except Exception as exc:
        return _error(str(exc), 500)
