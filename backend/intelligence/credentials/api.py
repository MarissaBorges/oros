"""Endpoints administrativos de credenciais (somente JSON; chave nunca exposta)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.http import JsonResponse, HttpRequest
from django.views.decorators.http import require_http_methods

from backend.infrastructure.persistence.database import SQLiteDatabase
from backend.infrastructure.persistence.migrations.v019_credentials import MIGRATION_V019
from backend.infrastructure.persistence.migrations.v021_added_providers import MIGRATION_V021
from backend.infrastructure.persistence.migrations.v022_provider_instances import MIGRATION_V022
from backend.intelligence.credentials.manager import CredentialManager, MasterKeyError
from backend.intelligence.providers.catalog import (
    DEFAULT_VALIDATION_MODELS,
    normalize_litellm_model,
)

_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_DB_PATH = _ROOT / "data" / "database" / "oros.sqlite3"


def _manager(request: HttpRequest) -> CredentialManager:
    db = SQLiteDatabase(_DB_PATH)
    # Some existing databases recorded v19 but lack these tables. Repair that
    # state before serving either the provider list or registration request.
    with db.transaction() as conn:
        MIGRATION_V019.apply(conn)
        MIGRATION_V021.apply(conn)
        MIGRATION_V022.apply(conn)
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
                "litellm_provider": p.litellm_provider,
                "name": p.name,
                "type": p.type,
                "endpoint": p.endpoint,
                "status": p.status,
                "priority": p.priority,
                "credentials": [
                    {"credential_id": c.credential_id, "masked_key": c.masked_key,
                     "is_active": c.is_active, "auth_state": c.auth_state,
                     "last_validated_at": c.last_validated_at}
                    for c in mgr.list_credentials(p.provider_id) if not c.credential_id.startswith("google-oauth-")
                ],
            }
            for p in mgr.list_providers() if p.provider_id != "google-workspace"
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
    if not provider_id:
        return _error("provider_id é obrigatório.")
    try:
        mgr = _manager(request)
        if data.get("name"):
            provider = mgr.add_custom_provider(str(provider_id), str(data["name"]), data.get("endpoint"))
        else:
            provider = mgr.add_catalog_provider(str(provider_id))
        return JsonResponse({"ok": True, "provider_id": provider.provider_id})
    except ValueError as exc:
        return _error(str(exc))
    except MasterKeyError as exc:
        return _error(str(exc), 503)
    except Exception as exc:
        return _error(str(exc), 500)


@require_http_methods(["GET", "POST"])
def providers(request: HttpRequest) -> JsonResponse:
    return list_providers(request) if request.method == "GET" else register_provider(request)


@require_http_methods(["GET"])
def provider_catalog(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"ok": True, "providers": _manager(request).catalog()})


@require_http_methods(["PATCH"])
def edit_provider(request: HttpRequest, provider_id: str) -> JsonResponse:
    try:
        data = json.loads(request.body or b"{}")
        mgr = _manager(request)
        existing = mgr.get_provider(provider_id)
        if existing is None or not mgr.is_provider_added(provider_id):
            return _error("Provedor não encontrado.", 404)
        provider = mgr.update_provider(
            provider_id,
            name=str(data.get("name", existing.name)),
            type=str(data.get("type", existing.type)),
            endpoint=data.get("endpoint", existing.endpoint),
            status=str(data.get("status", existing.status)),
            priority=int(data.get("priority", existing.priority)),
        )
        return JsonResponse({"ok": True, "provider_id": provider.provider_id})
    except (ValueError, TypeError) as exc:
        return _error(str(exc))
    except Exception:
        return _error("Não foi possível editar o provedor.", 500)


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


@require_http_methods(["GET", "POST"])
def provider_credentials(request: HttpRequest, provider_id: str) -> JsonResponse:
    if request.method == "GET":
        return list_credentials(request, provider_id)
    return add_credential(request, provider_id)


@require_http_methods(["GET", "POST"])
def voice_llm_selection(request: HttpRequest) -> JsonResponse:
    from backend.app.bootstrap import get_application

    app = get_application()
    config = app.context.config_manager
    if request.method == "GET":
        voice = config.get().voice
        return JsonResponse({"ok": True, "profile": voice.profile,
                             "api_provider": voice.llm.api_provider, "api_model": voice.llm.api_model})
    try:
        data = json.loads(request.body or b"{}")
        provider_id = str(data.get("api_provider") or "").strip().lower()
        model = str(data.get("api_model") or "").strip()
        mgr = _manager(request)
        provider = mgr.get_provider(provider_id)
        if provider is None or not mgr.is_provider_added(provider_id) or provider.type != "cloud" or provider.status != "available":
            return _error("Selecione um provedor cloud disponível.")
        try:
            normalize_litellm_model(provider.litellm_provider, model)
        except ValueError:
            return _error("Informe um modelo do provedor selecionado.")
        key_check = getattr(app.inference_runtime.providers.get("openai"), "has_api_key", lambda *_: False)
        if not key_check(provider_id):
            return _error("Cadastre uma chave ativa para este provedor antes de ativar a voz por API.")
        if config.get().system.offline_mode == "strict":
            return _error("O modo offline estrito impede o LLM por API.")
        from backend.voice_manager import get_voice_configuration_manager

        voices = get_voice_configuration_manager()
        active_voice = voices.get()
        if active_voice.provider_id != "piper":
            local_voice = config.get().voice.tts.voice
            if not local_voice.startswith("piper:"):
                return _error("Selecione uma voz Piper local antes de ativar o LLM por API.")
            active_voice = voices.update_selection(voice_id=local_voice, rate=config.get().voice.tts.rate,
                                                   validate_capabilities=True)
        config.update({"voice": {"profile": "hybrid", "llm": {"provider": "api",
                       "api_provider": provider_id, "api_model": model}}}, persist=True, updated_by="ui")
        app.voice_runtime.switch_profile("hybrid", reason="api_provider_selected")
        return JsonResponse({"ok": True, "profile": "hybrid", "api_provider": provider_id,
                             "api_model": model, "tts_voice": active_voice.voice_id})
    except (ValueError, TypeError) as exc:
        return _error(str(exc))
    except Exception as exc:
        return _error(f"Não foi possível ativar o LLM por API ({type(exc).__name__}).", 500)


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
    try:
        mgr = _manager(request)
        record = mgr.get_credential(credential_id)
        if record is None:
            return _error("Credencial não encontrada.", 404)
        provider = mgr.get_provider(record.provider_id)
        prefix = provider.litellm_provider if provider else record.provider_id
        model = str(data.get("model") or DEFAULT_VALIDATION_MODELS.get(prefix, "")).strip()
        if not model:
            return _error("Informe um modelo do provedor para testar a chave.")
        try:
            normalized_model = normalize_litellm_model(prefix, model)
        except ValueError as exc:
            return _error(str(exc))
        import litellm

        kwargs = {"model": normalized_model,
                  "messages": [{"role": "user", "content": "ping"}], "max_tokens": 16,
                  "timeout": 20, "api_key": mgr.get_decrypted_key(credential_id)}
        if provider and provider.endpoint:
            kwargs["api_base"] = provider.endpoint
        try:
            litellm.completion(**kwargs)
        except litellm.AuthenticationError:
            mgr.validate_credential(credential_id, auth_state="invalid")
            return _error("Autenticação rejeitada pelo provedor.", 401)
        except (
            litellm.NotFoundError,
            litellm.RateLimitError,
            litellm.ServiceUnavailableError,
            litellm.BadRequestError,
            litellm.Timeout,
        ) as exc:
            return _error(f"Falha ao validar no provedor ({type(exc).__name__}).", 502)
        except Exception as exc:
            return _error(f"Não foi possível verificar a chave no provedor agora ({type(exc).__name__}).", 502)
        mgr.validate_credential(credential_id, auth_state="valid")
        return JsonResponse({"ok": True, "credential_id": credential_id, "auth_state": "valid"})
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
