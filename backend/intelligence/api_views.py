"""Views de inteligência para o Intelligence Control Center (Fase 7).

Expõe provedores, modelos, roteamento, uso e saúde pela interface existente.
Nunca devolve chaves de API completas.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.http import JsonResponse, HttpRequest
from django.views.decorators.http import require_http_methods

from backend.config.config_manager import ConfigManager
from backend.infrastructure.persistence.database import SQLiteDatabase
from backend.infrastructure.persistence.repositories.configs import SQLiteConfigRepository
from backend.infrastructure.models.consumption import ConsumptionManager

_ROOT = Path(__file__).resolve().parent.parent.parent
_DB_PATH = _ROOT / "data" / "database" / "oros.sqlite3"


def _db() -> SQLiteDatabase:
    return SQLiteDatabase(_DB_PATH)


def _config() -> ConfigManager:
    cfg = ConfigManager()
    if _DB_PATH.exists():
        try:
            repo = SQLiteConfigRepository(_db())
            repo.list_overrides()
            cfg.attach_repository(repo)
        except Exception:
            pass
    cfg.load()
    return cfg


@require_http_methods(["GET"])
def intelligence_providers(request: HttpRequest) -> JsonResponse:
    try:
        from backend.intelligence.credentials.manager import CredentialManager
        mgr = CredentialManager(_db())
        providers = []
        for p in mgr.list_providers():
            creds = mgr.list_credentials(p.provider_id)
            providers.append({
                "provider_id": p.provider_id,
                "name": p.name,
                "type": p.type,
                "endpoint": p.endpoint,
                "status": p.status,
                "priority": p.priority,
                "credentials": [
                    {
                        "credential_id": c.credential_id,
                        "masked_key": c.masked_key,
                        "is_active": c.is_active,
                        "auth_state": c.auth_state,
                        "last_validated_at": c.last_validated_at,
                    }
                    for c in creds
                ],
            })
        return JsonResponse({"ok": True, "providers": providers})
    except Exception as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=500)


@require_http_methods(["GET", "POST"])
def intelligence_models(request: HttpRequest) -> JsonResponse:
    try:
        cfg = _config()
        if request.method == "POST":
            data = json.loads(request.body or b"{}")
            groups = dict(cfg.get().intelligence.routing_groups)
            group_id = data.get("group_id")
            model_id = data.get("model_id")
            if group_id in groups and model_id:
                models = list(groups[group_id])
                if model_id not in models:
                    models.append(model_id)
                groups[group_id] = models
                cfg.get().intelligence.routing_groups = groups
                # nota: gravação persistente de config via ConfigManager override
                from backend.infrastructure.persistence.repositories.configs import SQLiteConfigRepository
                repo = SQLiteConfigRepository(_db())
                repo.set_override("intelligence.routing_groups", groups, updated_by="ui")
            return JsonResponse({"ok": True, "routing_groups": groups})
        return JsonResponse({"ok": True, "routing_groups": dict(cfg.get().intelligence.routing_groups)})
    except Exception as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=500)


@require_http_methods(["GET"])
def intelligence_usage(request: HttpRequest) -> JsonResponse:
    try:
        cm = ConsumptionManager(_config(), _db())
        # Consumo observado (reaproveita rastreio existente)
        try:
            usage = cm.monthly_status() if hasattr(cm, "monthly_status") else {"requests": 0, "usd": 0.0}
        except Exception:
            usage = {"requests": 0, "usd": 0.0}
        return JsonResponse({
            "ok": True,
            "usage": usage,
            "note": "Consumo observado pelo OROS (não é quota oficial do provedor).",
        })
    except Exception as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=500)


@require_http_methods(["GET"])
def intelligence_health(request: HttpRequest) -> JsonResponse:
    try:
        from backend.intelligence.credentials.manager import CredentialManager
        mgr = CredentialManager(_db())
        providers = []
        for p in mgr.list_providers():
            providers.append({
                "provider_id": p.provider_id,
                "name": p.name,
                "status": p.status,
            })
        return JsonResponse({"ok": True, "providers": providers})
    except Exception as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=500)
