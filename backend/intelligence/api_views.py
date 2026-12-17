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
from backend.intelligence.credentials.manager import CredentialManager
from backend.intelligence.gateway.litellm_client import LiteLLMAdapter
from backend.intelligence.providers.catalog import (
    DEFAULT_VALIDATION_MODELS,
    FREE_CLOUD_MODELS,
    canonical_model_name,
    normalize_litellm_model,
)
from backend.intelligence.routing import (
    has_any_cloud_api_key,
    parse_routed_model,
    resolve_cloud_candidates,
)

_ROOT = Path(__file__).resolve().parent.parent.parent
_DB_PATH = _ROOT / "data" / "database" / "oros.sqlite3"


def _db() -> SQLiteDatabase:
    return SQLiteDatabase(_DB_PATH)


def _app_and_config() -> tuple[Any | None, ConfigManager]:
    try:
        from backend.app.bootstrap import get_application

        app = get_application()
        if Path(app.db.db_path).resolve() == Path(_DB_PATH).resolve():
            cfg = app.context.config_manager
            if getattr(cfg, "_repository", None) is not None:
                cfg.reload()
            return app, cfg
    except Exception:
        pass
    cfg = ConfigManager()
    if _DB_PATH.exists():
        try:
            repo = SQLiteConfigRepository(_db())
            repo.list_overrides()
            cfg.attach_repository(repo)
        except Exception:
            pass
    cfg.load()
    return None, cfg


def _config() -> ConfigManager:
    return _app_and_config()[1]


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


def _build_routing_payload(app: Any | None, cfg: ConfigManager) -> dict[str, Any]:
    from backend.rag import get_ollama_models

    c = cfg.get()
    db = _db()
    mgr = CredentialManager(db)
    litellm_adapter = (
        app.inference_runtime.providers.get("openai")
        if app is not None
        else LiteLLMAdapter(credentials=mgr)
    )
    if litellm_adapter is None:
        litellm_adapter = LiteLLMAdapter(credentials=mgr)

    groups = dict(c.intelligence.routing_groups)
    ollama_ok, installed_ollama = get_ollama_models()
    local_models: list[str] = []
    seen_local: set[str] = set()
    for name in (
        *installed_ollama,
        *(entry.model_name for entry in c.models.catalog),
        *(groups.get("oros-local") or ()),
    ):
        clean = str(name or "").strip()
        if clean and clean.lower() != "auto" and clean not in seen_local:
            seen_local.add(clean)
            local_models.append(clean)

    candidates = resolve_cloud_candidates(
        c, litellm_adapter, groups=("oros-primary", "oros-fast", "oros-backup")
    )
    litellm_ready = has_any_cloud_api_key(c, litellm_adapter)
    has_key_fn = getattr(litellm_adapter, "has_api_key", lambda *_: False)

    cloud_providers: list[dict[str, Any]] = []
    for p in mgr.list_providers():
        if p.type != "cloud":
            continue
        suggested: list[str] = []
        seen_m: set[str] = set()
        for gid in ("oros-primary", "oros-fast", "oros-reasoning", "oros-backup"):
            for raw_entry in groups.get(gid, ()) or ():
                parsed = parse_routed_model(raw_entry)
                if parsed and parsed[0] in (p.provider_id, p.litellm_provider):
                    m = canonical_model_name(p.litellm_provider, parsed[1])
                    if m and m not in seen_m:
                        seen_m.add(m)
                        suggested.append(m)
        for cap in FREE_CLOUD_MODELS.get(p.litellm_provider, ()):
            if cap.model_name not in seen_m:
                seen_m.add(cap.model_name)
                suggested.append(cap.model_name)
        default_m = DEFAULT_VALIDATION_MODELS.get(p.litellm_provider)
        if default_m and default_m not in seen_m:
            seen_m.add(default_m)
            suggested.append(default_m)
        try:
            key_ok = bool(has_key_fn(p.provider_id))
        except Exception:
            key_ok = False
        cloud_providers.append(
            {
                "provider_id": p.provider_id,
                "name": p.name,
                "litellm_provider": p.litellm_provider,
                "status": p.status,
                "has_active_key": key_ok,
                "models": suggested,
            }
        )

    return {
        "routing": {
            "execution_mode": c.intelligence.execution_mode,
            "local_provider": c.intelligence.local_provider,
            "local_model": c.intelligence.local_model,
            "cloud_strategy": c.intelligence.cloud_strategy,
            "cloud_provider": c.intelligence.cloud_provider,
            "cloud_model": c.intelligence.cloud_model,
            "allow_local_fallback": c.voice.llm.fallback != "none",
            "voice_profile": c.voice.profile,
            "monthly_budget_usd": c.models.cloud_monthly_budget_usd,
        },
        "litellm_ready": litellm_ready,
        "litellm_candidates": [f"{pid}:{mdl}" for pid, mdl in candidates],
        "local_models": local_models,
        "ollama_ok": bool(ollama_ok),
        "ollama_installed": list(installed_ollama),
        "cloud_providers": cloud_providers,
        "routing_groups": groups,
    }


@require_http_methods(["GET", "POST"])
def intelligence_routing(request: HttpRequest) -> JsonResponse:
    try:
        app, cfg = _app_and_config()
        if request.method == "GET":
            return JsonResponse({"ok": True, **_build_routing_payload(app, cfg)})

        try:
            data = json.loads(request.body or b"{}")
        except json.JSONDecodeError:
            return JsonResponse({"ok": False, "error": "Corpo JSON inválido."}, status=400)

        c = cfg.get()
        raw_mode = str(data.get("execution_mode") or c.intelligence.execution_mode).strip().lower()
        execution_mode = "cloud" if raw_mode == "hybrid" else raw_mode
        if execution_mode not in ("local", "cloud"):
            return JsonResponse({"ok": False, "error": "Modo de execução inválido."}, status=400)

        local_provider = str(data.get("local_provider") or c.intelligence.local_provider).strip().lower()
        if local_provider not in ("local", "llama_cpp"):
            return JsonResponse({"ok": False, "error": "Provedor local inválido."}, status=400)

        local_model = str(data.get("local_model") or c.intelligence.local_model or "auto").strip() or "auto"
        cloud_strategy = str(data.get("cloud_strategy") or c.intelligence.cloud_strategy).strip().lower()
        if cloud_strategy not in ("litellm_auto", "fixed"):
            return JsonResponse({"ok": False, "error": "Estratégia cloud inválida."}, status=400)

        cloud_provider = str(data.get("cloud_provider") if "cloud_provider" in data else c.intelligence.cloud_provider).strip().lower()
        cloud_model = str(data.get("cloud_model") if "cloud_model" in data else c.intelligence.cloud_model).strip()
        allow_fallback = bool(
            data["allow_local_fallback"] if "allow_local_fallback" in data else (c.voice.llm.fallback != "none")
        )

        db = _db()
        mgr = CredentialManager(db)
        litellm_adapter = (
            app.inference_runtime.providers.get("openai")
            if app is not None
            else LiteLLMAdapter(credentials=mgr)
        )
        if litellm_adapter is None:
            litellm_adapter = LiteLLMAdapter(credentials=mgr)

        eff_provider = c.voice.llm.api_provider
        eff_model = c.voice.llm.api_model
        if execution_mode == "cloud":
            if c.system.offline_mode == "strict":
                return JsonResponse(
                    {"ok": False, "error": "O modo offline estrito impede roteamento em nuvem."},
                    status=400,
                )
            if cloud_strategy == "fixed":
                prov = mgr.get_provider(cloud_provider)
                if prov is None or not mgr.is_provider_added(cloud_provider) or prov.type != "cloud" or prov.status != "available":
                    return JsonResponse(
                        {"ok": False, "error": "Selecione um provedor cloud disponível para o modelo fixo."},
                        status=400,
                    )
                if not getattr(litellm_adapter, "has_api_key", lambda *_: False)(cloud_provider):
                    return JsonResponse(
                        {"ok": False, "error": f"Cadastre uma chave ativa para {cloud_provider} antes de selecioná-lo."},
                        status=400,
                    )
                try:
                    normalize_litellm_model(prov.litellm_provider, cloud_model)
                except ValueError as exc:
                    return JsonResponse({"ok": False, "error": str(exc)}, status=400)
                eff_provider = cloud_provider
                eff_model = canonical_model_name(prov.litellm_provider, cloud_model)
                cloud_model = eff_model
            else:
                candidates = resolve_cloud_candidates(
                    c, litellm_adapter, groups=("oros-fast", "oros-primary", "oros-backup")
                )
                if not has_any_cloud_api_key(c, litellm_adapter) or not candidates:
                    return JsonResponse(
                        {
                            "ok": False,
                            "error": "Nenhuma chave de API ativa configurada para o LiteLLM. Cadastre uma chave em Inteligência -> Provedores.",
                        },
                        status=400,
                    )
                eff_provider, eff_model = candidates[0]

        patch: dict[str, Any] = {
            "intelligence": {
                "execution_mode": execution_mode,
                "local_provider": local_provider,
                "local_model": local_model,
                "cloud_strategy": cloud_strategy,
                "cloud_provider": cloud_provider,
                "cloud_model": cloud_model,
            },
            "voice": {
                "profile": "local" if execution_mode == "local" else "hybrid",
                "llm": (
                    {"provider": local_provider, "model": local_model}
                    if execution_mode == "local"
                    else {
                        "provider": "api",
                        "fallback": "local" if allow_fallback else "none",
                        "api_provider": eff_provider,
                        "api_model": eff_model,
                    }
                ),
            },
        }
        if local_model != "auto":
            patch["models"] = {"default_model": local_model}

        if getattr(cfg, "_repository", None) is None:
            cfg.attach_repository(SQLiteConfigRepository(db))
        cfg.update(patch, persist=True, updated_by="ui")
        if app is not None:
            app.voice_runtime.profile_manager.sync_from_config()
        return JsonResponse({"ok": True, **_build_routing_payload(app, cfg)})
    except Exception as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=500)
