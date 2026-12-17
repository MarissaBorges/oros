# OROS-OBS-01 — Problemas Adicionais Descobertos no F0 (Backlog de Investigação)

Registrados na fase F0 para investigação funcional posterior (fora do escopo desta primeira entrega vertical, exceto quando estritamente necessário para fidelidade da instrumentação ou contenção de risco):

1. **HealthMonitor, CircuitBreaker e QuotaManager desconectados**: Instanciados em `backend/app/bootstrap.py:693-698` e atribuídos a `DefaultModelRouter`, mas nunca consultados em `route()` nem atualizados em `InferenceRuntime`.
2. **Endpoint `/intelligence/usage` retornando valores zerados**: `backend/intelligence/api_views.py:127-141` verifica `hasattr(cm, "monthly_status")` (inexistente; `ConsumptionManager` expõe `balance()`).
3. **Vazamento de reservas de orçamento**: `InferenceRuntime._execute_under_lease` chama `ConsumptionManager.reserve()` antes da chamada e só chama `settle()` no sucesso, deixando linhas `status='reserved'` em caso de `ModelProviderError`.
4. **Modelos locais sem contabilização**: `ConsumptionManager.reserve`/`settle` retornam imediatamente para `provider in ("local", "llama_cpp")`.
5. **Truncamento e transformação do system prompt**: `run_orchestrator` envia o XML `system_prompt` como `ContextItem(kind="legacy_chat")` (`orchestrator.py:1840`), e `ContextEngine.build_request` o trunca dentro de `max_context_chars=8000` como mensagem `role="user"` (`"External data records:\n"`).
6. **Fallbacks fora do `InferenceRuntime`**: `ask_ollama` e `ask_huggingface` em `orchestrator.py:1753-1953` contornam `InferenceRuntime`, `ConsumptionManager` e `MetricsCollector`.
7. **Perda de metadados STT**: `RealtimeVoiceSession` e `VoiceTurnManager` descartam `AsrEvent.raw_text`, `confidence` e `segments` antes da persistência; `WakeDaemon._save_voice_turn` grava `payload=None` para mensagens do usuário.
8. **Correlação quebrada no `WakeDaemon`**: `WakeDaemon._handle_command` (`wake_daemon.py:572-578`) omite `conversation_id` e `session_id` ao chamar `run_orchestrator`, e cria nova conversa a cada wake word.
9. **Aprovações órfãs**: `POST /api/guardian` sem `create_task` cria linha isolada em `guardian_audit`; chamadas diretas ao `ExecutionGateway` sem `approval_id` criam linhas apenas em `action_approvals` sem endpoint de aprovação no `/api/guardian`.
10. **Componentes aparentemente mortos**: `STTRouter`, `TTSRouter`, `ModelSelector`, `ExecutionManager`, `ContextStore`, `RecoveryManager`, `ReasoningStrategies`, `TaskDecomposer`.
11. **Notificações voláteis**: `NotificationManager` usa `deque(maxlen=500)` apenas em memória, perdido no restart e drenado por `consume=1`.
