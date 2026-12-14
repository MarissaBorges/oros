"""Turn control and streaming LLM coordination for realtime voice conversations."""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from backend.contracts.events import StandardEventType
from backend.contracts.models import ModelMessage, ModelProfile, ModelRequest
from backend.contracts.voice import AsrEvent, AsrEventType, LlmStreamChunk, VoiceProfile
from backend.infrastructure.models.inference_runtime import InferenceRuntime
from backend.runtime.conversation.conversation_manager import ConversationalRuntime

from .bus import VoiceEventDispatcher
from .profile_manager import VoiceProfileManager
from .protocols import VoiceCancellationToken

_DEFAULT_VOICE_SYSTEM_PROMPT = (
    "Você é o O.R.O.S., assistente operacional local e conversacional. "
    "Responda em português brasileiro claro, natural, conciso e adequado para fala em voz alta, "
    "sem tabelas longas ou blocos extensos de código. Use sarcasmo leve em conversas informais, "
    "sem ironizar problemas sérios. Chame o usuário de Senhor apenas ocasionalmente e evite respostas automáticas de confirmação."
)
from backend.display import DISPLAY_PROMPT, DisplayDirectiveFilter  # noqa: E402

_DEFAULT_VOICE_SYSTEM_PROMPT += DISPLAY_PROMPT
_COMMA_SENHOR_RE = re.compile(r"[,;]\s+(senhor\b)", re.IGNORECASE)


def _polish_voice_reply(text: str) -> str:
    return _COMMA_SENHOR_RE.sub(r" \1", (text or "").strip())


@dataclass(frozen=True)
class PreparedVoiceContext:
    """Speculatively prepared conversation context built from partial ASR hypotheses."""

    session_id: str
    turn_id: int
    partial_text: str
    history_count: int
    active_tasks_count: int
    prepared_at: float


class VoiceTurnManager:
    """Coordinate ASR events, turn boundaries, ConversationRuntime, and streaming LLM."""

    def __init__(
        self,
        conversational_runtime: ConversationalRuntime,
        inference_runtime: InferenceRuntime,
        profile_manager: VoiceProfileManager,
        *,
        dispatcher: VoiceEventDispatcher | None = None,
        metrics_collector: Any | None = None,
    ) -> None:
        self._conversation = conversational_runtime
        self._inference_runtime = inference_runtime
        self._profile_manager = profile_manager
        self._dispatcher = dispatcher
        self._metrics = metrics_collector
        self._lock = threading.RLock()
        self._prepared: dict[tuple[str, int], PreparedVoiceContext] = {}
        self._response_started_turns: set[tuple[str, int]] = set()

    def handle_asr_event(self, event: AsrEvent) -> PreparedVoiceContext | None:
        """Process partial/speech events without ever triggering premature LLM replies."""
        if event.event_type == AsrEventType.PARTIAL and not event.is_final:
            session_id = self._conversation._ensure_session(event.session_id)
            history = self._conversation.context.conversations.get_messages(session_id, limit=12)
            tasks = self._conversation.background_runtime.list_tasks()
            ctx = PreparedVoiceContext(
                session_id=session_id,
                turn_id=event.turn_id,
                partial_text=event.text,
                history_count=len(history),
                active_tasks_count=len(tasks),
                prepared_at=time.monotonic(),
            )
            with self._lock:
                self._prepared[(session_id, event.turn_id)] = ctx
            return ctx
        return None

    def has_responded_for_turn(self, session_id: str, turn_id: int) -> bool:
        with self._lock:
            return (session_id, turn_id) in self._response_started_turns

    def stream_turn_response(
        self,
        final_event: AsrEvent,
        *,
        cancel_token: VoiceCancellationToken | None = None,
        on_chunk: Callable[[LlmStreamChunk], None] | None = None,
    ) -> Iterator[LlmStreamChunk]:
        """Generate streaming reply strictly from a confirmed FINAL ASR event."""
        if not final_event.is_final or final_event.event_type != AsrEventType.FINAL:
            raise ValueError("VoiceTurnManager only generates replies for FINAL ASR events")

        clean_msg = (final_event.text or "").strip()
        if not clean_msg:
            return

        if cancel_token is not None and cancel_token.is_cancelled:
            return

        sid = self._conversation._ensure_session(final_event.session_id)
        with self._lock:
            self._response_started_turns.add((sid, final_event.turn_id))

        if final_event.requires_confirmation:
            prompt = final_event.confirmation_prompt or f'Você disse: "{clean_msg}"? Confirme antes de prosseguir.'
            self._conversation.context.conversations.add_message(sid, "user", clean_msg, metadata={"turn_id": final_event.turn_id})
            self._conversation.context.conversations.add_message(
                sid, "assistant", prompt, metadata={"intent": "confirmation_gate", "turn_id": final_event.turn_id}
            )
            chunk = LlmStreamChunk(
                request_id=f"confirm_{final_event.turn_id}",
                provider="confidence_gate",
                model_name="confidence_gate",
                delta=prompt,
                accumulated_text=prompt,
                done=True,
                finish_reason="confirmation_required",
                ttft_ms=0.0,
                latency_ms=0.0,
            )
            if on_chunk is not None:
                on_chunk(chunk)
            yield chunk
            return

        # Route deterministic triggers / task controls / focus commitments via ConversationManager
        # only when they resolve deterministically without invoking a blocking LLM responder.
        all_tasks = self._conversation.background_runtime.list_tasks()
        trigger = self._conversation._match_trigger(clean_msg)
        control = self._conversation._handle_task_control(clean_msg, all_tasks)
        if trigger is not None or control is not None:
            saved_direct = self._conversation.direct_responder
            try:
                self._conversation.direct_responder = None
                turn_res = self._conversation.handle_message(clean_msg, session_id=sid)
            finally:
                self._conversation.direct_responder = saved_direct
            chunk = LlmStreamChunk(
                request_id=f"det_{final_event.turn_id}",
                provider="deterministic",
                model_name="conversation_manager",
                delta=turn_res.reply,
                accumulated_text=turn_res.reply,
                done=True,
                finish_reason="stop",
                ttft_ms=turn_res.ack_latency_ms,
                latency_ms=turn_res.ack_latency_ms,
            )
            if on_chunk is not None:
                on_chunk(chunk)
            yield chunk
            return

        # "Mostre as notícias na tela": real research -> cards, no LLM guesswork
        from backend.research_runtime.chat_bridge import wants_screen_news

        if wants_screen_news(clean_msg):
            try:
                from backend.views import _screen_news_turn

                news = _screen_news_turn(clean_msg, None)
                reply = news["answer"]
                if news.get("presentation") and self._dispatcher is not None:
                    self._dispatcher.publish(
                        StandardEventType.VOICE_DISPLAY, session_id=sid, payload=news["presentation"],
                        source="display", persistent=False,
                    )
            except Exception:
                reply = "Não consegui pesquisar as notícias agora, Senhor. Nada foi exibido."
            self._conversation.context.conversations.add_message(sid, "user", clean_msg, metadata={"turn_id": final_event.turn_id})
            self._conversation.context.conversations.add_message(
                sid, "assistant", reply, metadata={"intent": "screen_news", "turn_id": final_event.turn_id}
            )
            chunk = LlmStreamChunk(
                request_id=f"news_{final_event.turn_id}", provider="research_runtime", model_name="research_runtime",
                delta=reply, accumulated_text=reply, done=True, finish_reason="stop", ttft_ms=0.0, latency_ms=0.0,
            )
            if on_chunk is not None:
                on_chunk(chunk)
            yield chunk
            return

        # Persist user message immediately so context is preserved even on mid-stream barge-in
        self._conversation.context.conversations.add_message(
            sid,
            "user",
            clean_msg,
            metadata={"turn_id": final_event.turn_id, "language": final_event.language},
        )
        history = self._conversation.context.conversations.get_messages(sid, limit=12)
        messages = [ModelMessage(role="system", content=_DEFAULT_VOICE_SYSTEM_PROMPT)]
        for item in history:
            role = item.get("role", "user")
            if role in ("system", "user", "assistant", "tool"):
                content = str(item.get("content") or "")
                if content:
                    messages.append(ModelMessage(role=role, content=content))

        p_status = self._profile_manager.status()
        cfg = self._conversation.context.config_manager.get()
        is_hybrid = p_status.active_profile == VoiceProfile.HYBRID
        preferred_runtime = "openai" if is_hybrid else (
            cfg.voice.llm.provider if cfg.voice.llm.provider in ("local", "llama_cpp") else "local"
        )
        model_override = (
            cfg.voice.llm.api_model if is_hybrid else (None if cfg.voice.llm.model == "auto" else cfg.voice.llm.model)
        )
        allow_fallback = is_hybrid and (cfg.voice.llm.fallback != "none")
        fallback_runtime = cfg.voice.llm.fallback if cfg.voice.llm.fallback in ("local", "llama_cpp") else "local"

        req = ModelRequest(
            messages=messages,
            profile=ModelProfile.GENERAL,
            model_name=model_override,
            max_tokens=512,
            metadata={
                "task_kind": "voice_llm" if not is_hybrid else "conversation",
                "preferred_runtime": preferred_runtime,
                "fallback_runtime": fallback_runtime,
                "latency": "low",
                "session_id": sid,
                "turn_id": final_event.turn_id,
                "api_provider": cfg.voice.llm.api_provider if is_hybrid else None,
            },
        )

        cancel_ev = threading.Event()
        if cancel_token is not None:
            if cancel_token.is_cancelled:
                cancel_ev.set()
            else:
                cancel_token.register_callback(cancel_ev.set)

        def _on_fallback(reason: str) -> None:
            self._profile_manager.trigger_fallback(
                reason=reason,
                session_id=sid,
                preserve_context=True,
            )

        acc: list[str] = []
        dfilter = DisplayDirectiveFilter()
        ttft_recorded = False
        try:
            for chunk in self._inference_runtime.stream_infer(
                req,
                cancel_event=cancel_ev,
                allow_local_fallback=allow_fallback,
                on_fallback=_on_fallback,
            ):
                if cancel_token is not None and cancel_token.is_cancelled:
                    break
                clean_delta, presentations = dfilter.feed(chunk.delta or "")
                if chunk.done:
                    clean_delta += dfilter.flush()
                for pres in presentations:
                    if self._dispatcher is not None:
                        self._dispatcher.publish(
                            StandardEventType.VOICE_DISPLAY, session_id=sid, payload=pres,
                            source="display", persistent=False,
                        )
                if clean_delta != (chunk.delta or ""):
                    chunk = chunk.model_copy(
                        update={"delta": clean_delta, "accumulated_text": "".join(acc) + clean_delta}
                    )
                    if not clean_delta and not chunk.done:
                        continue
                if chunk.delta:
                    acc.append(chunk.delta)
                if not ttft_recorded and chunk.ttft_ms is not None:
                    ttft_recorded = True
                    if self._metrics is not None and hasattr(self._metrics, "record_voice_event_metric"):
                        self._metrics.record_voice_event_metric("llm_ttft_ms", chunk.ttft_ms)
                if self._dispatcher is not None and chunk.delta:
                    self._dispatcher.publish(
                        StandardEventType.VOICE_LLM_CHUNK,
                        session_id=sid,
                        payload={
                            "turn_id": final_event.turn_id,
                            "delta": chunk.delta,
                            "done": chunk.done,
                            "provider": chunk.provider,
                        },
                    )
                if on_chunk is not None:
                    on_chunk(chunk)
                yield chunk
        finally:
            full_text = _polish_voice_reply("".join(acc))
            if full_text:
                was_cancelled = cancel_ev.is_set()
                self._conversation.context.conversations.add_message(
                    sid,
                    "assistant",
                    full_text,
                    metadata={
                        "turn_id": final_event.turn_id,
                        "cancelled": was_cancelled,
                        "response_mode": "llm_streaming",
                    },
                )
