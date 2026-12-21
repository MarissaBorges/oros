"""Gateway LiteLLM: cliente abstrato OROS <-> LiteLLM (substituível futuramente)."""

from __future__ import annotations

import json
import os
import time
from typing import Optional

# The bundled map avoids a startup fetch that delays offline-first voice sessions.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
import litellm
from litellm.exceptions import (
    APIConnectionError,
    AuthenticationError,
    BadRequestError,
    NotFoundError,
    RateLimitError,
    ServiceUnavailableError,
    Timeout,
)

from backend.contracts.models import ModelRequest, ModelResponse, ModelUsage
from backend.contracts.voice import LlmStreamChunk
from backend.infrastructure.models.provider import ModelProviderError, StreamingModelProvider
from backend.intelligence.credentials.crypto import MasterKeyError
from backend.intelligence.providers.adapter import (
    ExecutionError,
    ModelExecutionAdapter,
)
from backend.intelligence.providers.catalog import normalize_litellm_model


class LiteLLMError(ExecutionError, ModelProviderError):
    """Erro proveniente do gateway LiteLLM."""


class LiteLLMAdapter(ModelExecutionAdapter, StreamingModelProvider):
    """Adaptador de execução via LiteLLM SDK.

    Não é o dono da infraestrutura: é um dos adaptadores cloud registrados no
    ExecutionAdapter. O Model Router continua decidindo qual modelo usar.
    """

    provider_id = "litellm"

    def __init__(self, *, timeout_seconds: float = 60.0, credentials=None, api_key_env: str = "OPENAI_API_KEY") -> None:
        self._timeout = timeout_seconds
        self._credentials = credentials
        self._api_key_env = api_key_env
        litellm.drop_params = True  # não falhar por parâmetros não suportados
        litellm.set_verbose = False

    def can_handle(self, provider_id: str, model_name: str) -> bool:
        return provider_id == self.provider_id

    def has_api_key(self, provider_id: str = "openai") -> bool:
        provider = self._credentials.get_provider(provider_id) if self._credentials is not None else None
        if provider is not None:
            records = self._credentials.list_credentials(provider_id)
            if records:
                return any(c.is_active and c.auth_state != "invalid" for c in records)
            if provider_id != provider.litellm_provider:
                return False
        env_name = self._api_key_env if provider_id == "openai" else f"{provider_id.upper()}_API_KEY"
        return bool(os.getenv(env_name, "").strip())

    def _candidate_keys(self, provider_id: str) -> list[str]:
        provider = self._credentials.get_provider(provider_id) if self._credentials is not None else None
        prefix = provider.litellm_provider if provider is not None else provider_id
        keys: list[str] = []
        if self._credentials is not None:
            if provider is not None:
                if provider.status != "available":
                    raise LiteLLMError(f"Provedor {provider_id} indisponível")
                try:
                    if hasattr(self._credentials, "active_keys_for_provider"):
                        keys = list(self._credentials.active_keys_for_provider(provider_id))
                    else:
                        single = self._credentials.active_key_for_provider(provider_id)
                        keys = [single] if single else []
                except MasterKeyError as exc:
                    raise LiteLLMError(f"Credencial de {provider_id} indisponível: {exc}") from exc
        if not keys and provider_id == prefix and (
            provider is None or not self._credentials.list_credentials(provider_id)
        ):
            env_name = self._api_key_env if prefix == "openai" else f"{prefix.upper()}_API_KEY"
            env_key = os.getenv(env_name, "").strip()
            if env_key:
                keys = [env_key]
        if not keys:
            raise LiteLLMError(f"Nenhuma chave ativa para {provider_id}")
        return keys

    def _completion_kwargs(
        self,
        request: ModelRequest,
        *,
        api_key_override: str | None = None,
    ) -> dict:
        provider_id = str(request.metadata.get("api_provider") or "openai").strip().lower()
        provider = self._credentials.get_provider(provider_id) if self._credentials is not None else None
        prefix = provider.litellm_provider if provider is not None else provider_id
        endpoint = provider.endpoint if provider is not None else None
        if api_key_override is not None:
            if provider is not None and provider.status != "available":
                raise LiteLLMError(f"Provedor {provider_id} indisponível")
            key = api_key_override
        else:
            key = self._candidate_keys(provider_id)[0]
        try:
            model = normalize_litellm_model(prefix, request.model_name or "")
        except ValueError as exc:
            raise LiteLLMError(str(exc)) from exc
        result: dict = {
            "model": model,
            "messages": [m.model_dump(exclude_none=True) for m in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "timeout": self._timeout,
            "api_key": key,
        }
        if request.tools:
            result["tools"] = request.tools
        if endpoint:
            result["api_base"] = endpoint
        return result

    @staticmethod
    def _wrap_litellm_exception(exc: Exception) -> LiteLLMError:
        if isinstance(exc, AuthenticationError):
            return LiteLLMError("Falha de autenticação no provedor via LiteLLM")
        if isinstance(exc, RateLimitError):
            return LiteLLMError("Rate limit atingido via LiteLLM")
        if isinstance(exc, NotFoundError):
            return LiteLLMError("Modelo não encontrado ou indisponível no provedor via LiteLLM")
        if isinstance(exc, ServiceUnavailableError):
            return LiteLLMError("Modelo temporariamente sobrecarregado no provedor via LiteLLM")
        if isinstance(exc, BadRequestError):
            return LiteLLMError(f"Requisição rejeitada pelo provedor via LiteLLM: {type(exc).__name__}")
        if isinstance(exc, Timeout):
            return LiteLLMError("Timeout na chamada via LiteLLM")
        if isinstance(exc, APIConnectionError):
            return LiteLLMError("Provedor indisponível via LiteLLM")
        return LiteLLMError("Falha inesperada via LiteLLM")

    def infer(self, request: ModelRequest) -> ModelResponse:
        provider_id = str(request.metadata.get("api_provider") or "openai").strip().lower()
        keys = self._candidate_keys(provider_id)
        last_exc: Exception | None = None
        for idx, key in enumerate(keys):
            try:
                response = litellm.completion(
                    **self._completion_kwargs(request, api_key_override=key)
                )
                return self._to_model_response(request, response)
            except (RateLimitError, AuthenticationError, ServiceUnavailableError) as exc:
                last_exc = exc
                if idx + 1 < len(keys):
                    continue
                raise self._wrap_litellm_exception(exc) from exc
            except LiteLLMError:
                raise
            except (NotFoundError, BadRequestError, Timeout, APIConnectionError) as exc:
                raise self._wrap_litellm_exception(exc) from exc
            except Exception as exc:  # pragma: no cover - defesa geral
                raise self._wrap_litellm_exception(exc) from exc
        raise self._wrap_litellm_exception(last_exc or RuntimeError("Falha na inferência"))

    async def _stream_async(self, request: ModelRequest):
        response = litellm.completion(**self._completion_kwargs(request), stream=True)
        for chunk in response:
            yield chunk

    def stream_infer(
        self,
        request: ModelRequest,
        *,
        cancel_event=None,
    ):
        if cancel_event is not None and cancel_event.is_set():
            return

        provider_id = str(request.metadata.get("api_provider") or "openai").strip().lower()
        keys = self._candidate_keys(provider_id)
        started = time.perf_counter()
        chunks = None
        last_exc: Exception | None = None
        for idx, key in enumerate(keys):
            try:
                chunks = litellm.completion(
                    **self._completion_kwargs(request, api_key_override=key),
                    stream=True,
                    stream_options={"include_usage": True},
                )
                break
            except (RateLimitError, AuthenticationError, ServiceUnavailableError) as exc:
                last_exc = exc
                if idx + 1 < len(keys):
                    continue
                raise self._wrap_litellm_exception(exc) from exc
            except LiteLLMError:
                raise
            except (NotFoundError, BadRequestError, Timeout, APIConnectionError) as exc:
                raise self._wrap_litellm_exception(exc) from exc
            except Exception as exc:  # pragma: no cover - defesa geral
                raise self._wrap_litellm_exception(exc) from exc
        if chunks is None:
            raise self._wrap_litellm_exception(last_exc or RuntimeError("Falha no streaming"))

        accumulated = ""
        first_ms = None
        prompt_tokens = 0
        completion_tokens = 0
        try:
            for chunk in chunks:
                if cancel_event is not None and cancel_event.is_set():
                    return
                usage = getattr(chunk, "usage", None)
                if usage is not None:
                    p_tok = getattr(usage, "prompt_tokens", None)
                    c_tok = getattr(usage, "completion_tokens", None)
                    if p_tok is not None:
                        prompt_tokens = int(p_tok)
                    if c_tok is not None:
                        completion_tokens = int(c_tok)
                delta = ""
                try:
                    delta = chunk.choices[0].delta.content or ""
                except Exception:
                    delta = ""
                if not delta:
                    continue
                accumulated += delta
                if first_ms is None:
                    first_ms = (time.perf_counter() - started) * 1000
                yield LlmStreamChunk(
                    request_id=request.request_id,
                    provider=self.provider_id,
                    model_name=request.model_name or "",
                    delta=delta,
                    accumulated_text=accumulated,
                    done=False,
                    ttft_ms=first_ms,
                )
        except Exception as exc:
            raise LiteLLMError(f"Falha no streaming via LiteLLM ({type(exc).__name__}: {str(exc)[:180]})") from exc
        yield LlmStreamChunk(
            request_id=request.request_id,
            provider=self.provider_id,
            model_name=request.model_name or "",
            delta="",
            accumulated_text=accumulated,
            done=True,
            ttft_ms=first_ms,
            latency_ms=(time.perf_counter() - started) * 1000,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    @staticmethod
    def _extract_tool_calls(message) -> list[dict]:
        raw_calls = getattr(message, "tool_calls", None) or []
        parsed: list[dict] = []
        for idx, call in enumerate(raw_calls):
            fn = getattr(call, "function", None)
            if fn is None and isinstance(call, dict):
                fn = call.get("function") or {}
            if isinstance(fn, dict):
                name = str(fn.get("name") or "")
                raw_args = fn.get("arguments")
            else:
                name = str(getattr(fn, "name", "") or "")
                raw_args = getattr(fn, "arguments", None)
            args: dict | str = {}
            if isinstance(raw_args, dict):
                args = raw_args
            elif isinstance(raw_args, str) and raw_args.strip():
                try:
                    args = json.loads(raw_args)
                except json.JSONDecodeError:
                    args = {"raw": raw_args}
            call_id = call.get("id") if isinstance(call, dict) else getattr(call, "id", None)
            parsed.append(
                {
                    "id": call_id or f"call_{idx}",
                    "type": "function",
                    "function": {"name": name, "arguments": args},
                }
            )
        return parsed

    def _to_model_response(self, request: ModelRequest, response) -> ModelResponse:
        content = ""
        tool_calls: list[dict] = []
        try:
            msg = response.choices[0].message
            content = msg.content or ""
            tool_calls = self._extract_tool_calls(msg)
        except Exception:
            content = ""
        usage = getattr(response, "usage", None)
        return ModelResponse(
            request_id=request.request_id,
            provider=self.provider_id,
            model_name=request.model_name or getattr(response, "model", ""),
            profile=request.profile,
            content=content,
            tool_calls=tool_calls,
            usage=ModelUsage(
                prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
                total_tokens=getattr(usage, "total_tokens", 0) or 0,
            ),
        )
