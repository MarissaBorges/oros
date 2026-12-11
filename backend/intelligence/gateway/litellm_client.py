"""Gateway LiteLLM: cliente abstrato OROS <-> LiteLLM (substituível futuramente)."""

from __future__ import annotations

from typing import Optional

import litellm
from litellm.exceptions import (
    APIConnectionError,
    AuthenticationError,
    RateLimitError,
    Timeout,
)

from backend.contracts.models import ModelRequest, ModelResponse, ModelUsage
from backend.contracts.voice import LlmStreamChunk
from backend.infrastructure.models.provider import StreamingModelProvider
from backend.intelligence.providers.adapter import (
    ExecutionError,
    ModelExecutionAdapter,
)


class LiteLLMError(ExecutionError):
    """Erro proveniente do gateway LiteLLM."""


class LiteLLMAdapter(ModelExecutionAdapter, StreamingModelProvider):
    """Adaptador de execução via LiteLLM SDK.

    Não é o dono da infraestrutura: é um dos adaptadores cloud registrados no
    ExecutionAdapter. O Model Router continua decidindo qual modelo usar.
    """

    provider_id = "litellm"

    def __init__(self, *, timeout_seconds: float = 60.0) -> None:
        self._timeout = timeout_seconds
        litellm.drop_params = True  # não falhar por parâmetros não suportados
        litellm.set_verbose = False

    def can_handle(self, provider_id: str, model_name: str) -> bool:
        return provider_id == self.provider_id

    def infer(self, request: ModelRequest) -> ModelResponse:
        try:
            response = litellm.completion(
                model=request.model_name,
                messages=[m.model_dump() for m in request.messages],
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                timeout=self._timeout,
            )
        except AuthenticationError as exc:
            raise LiteLLMError(f"Falha de autenticação no provedor via LiteLLM: {exc}") from exc
        except RateLimitError as exc:
            raise LiteLLMError(f"Rate limit atingido via LiteLLM: {exc}") from exc
        except Timeout as exc:
            raise LiteLLMError(f"Timeout na chamada via LiteLLM: {exc}") from exc
        except APIConnectionError as exc:
            raise LiteLLMError(f"Provedor indisponível via LiteLLM: {exc}") from exc
        except Exception as exc:  # pragma: no cover - defesa geral
            raise LiteLLMError(f"Falha inesperada via LiteLLM: {exc}") from exc

        return self._to_model_response(request, response)

    async def _stream_async(self, request: ModelRequest):
        response = litellm.completion(
            model=request.model_name,
            messages=[m.model_dump() for m in request.messages],
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            stream=True,
            timeout=self._timeout,
        )
        for chunk in response:
            yield chunk

    def stream_infer(
        self,
        request: ModelRequest,
        *,
        cancel_event=None,
    ):
        import threading

        if cancel_event is not None and cancel_event.is_set():
            return

        try:
            chunks = litellm.completion(
                model=request.model_name,
                messages=[m.model_dump() for m in request.messages],
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                stream=True,
                timeout=self._timeout,
            )
        except AuthenticationError as exc:
            raise LiteLLMError(f"Falha de autenticação no provedor via LiteLLM: {exc}") from exc
        except RateLimitError as exc:
            raise LiteLLMError(f"Rate limit atingido via LiteLLM: {exc}") from exc
        except Timeout as exc:
            raise LiteLLMError(f"Timeout na chamada via LiteLLM: {exc}") from exc
        except APIConnectionError as exc:
            raise LiteLLMError(f"Provedor indisponível via LiteLLM: {exc}") from exc
        except Exception as exc:  # pragma: no cover - defesa geral
            raise LiteLLMError(f"Falha inesperada via LiteLLM: {exc}") from exc

        accumulated = ""
        for chunk in chunks:
            if cancel_event is not None and cancel_event.is_set():
                return
            delta = ""
            try:
                delta = chunk.choices[0].delta.content or ""
            except Exception:
                delta = ""
            accumulated += delta
            yield LlmStreamChunk(
                request_id=request.request_id,
                provider=self.provider_id,
                model_name=request.model_name or "",
                delta=delta,
                accumulated_text=accumulated,
                done=False,
            )
        yield LlmStreamChunk(
            request_id=request.request_id,
            provider=self.provider_id,
            model_name=request.model_name or "",
            delta="",
            accumulated_text=accumulated,
            done=True,
        )

    def _to_model_response(self, request: ModelRequest, response) -> ModelResponse:
        content = ""
        try:
            content = response.choices[0].message.content or ""
        except Exception:
            content = ""
        usage = response.usage
        return ModelResponse(
            request_id=request.request_id,
            provider=self.provider_id,
            model_name=request.model_name or getattr(response, "model", ""),
            content=content,
            usage=ModelUsage(
                prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
                total_tokens=getattr(usage, "total_tokens", 0) or 0,
            ),
        )
