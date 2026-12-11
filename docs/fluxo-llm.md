# Fluxo Atual de Chamadas de LLM

1. Requisição chega ao `CoreOrchestrator` / `ConversationalRuntime` com `ModelRequest` (`backend/contracts/models.py`).
2. `DefaultModelRouter.select_profile` → escolhe perfil (knowledge/general/specialist/deep_reasoning).
3. `DefaultModelRouter.route` → `RoutingDecision` (provider_name, runtime_name, model_name, preserved_context=True).
4. `InferenceRuntime` despacha para o provedor no `provider_pool` ({openai, local, llama_cpp}).
5. Provedor executa `infer` / `stream_infer` e retorna `ModelResponse` com `ModelUsage`.
6. `ConsumptionManager` registra consumo em `model_usage` (SQLite).
7. Resposta streamada via SSE ao frontend.

Decisão do modelo: `model_router.py`. Execução: provedor direto (não LiteLLM ainda).
