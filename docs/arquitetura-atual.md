# Arquitetura Atual — O.R.O.S.

## Camada de LLM (model_router + provedores)
- Seleção: `backend/core/model_router.py` (DefaultModelRouter; perfis knowledge/general/specialist/deep_reasoning; sensível a VRAM, latência, ferramentas).
- Contratos: `backend/contracts/models.py` (ModelRequest, ModelResponse, ModelCapabilities, ModelCatalogEntry, ModelProfile, ProviderHealth, ProviderMetrics).
- Provedores reaproveitados: `backend/infrastructure/models/{openai,local,llama_cpp}_provider.py`, `inference_runtime.py`, `inference_manager.py`, `consumption.py`.
- Bootstrap: `backend/app/bootstrap.py` monta `provider_pool` = {openai, local, llama_cpp} + `InferenceRuntime` + `ConsumptionManager`.
- Rastreio de consumo: `model_usage` (migração `v005_model_usage.py`); `CloudBudgetStatus` e `cloud_monthly_budget_usd` em `ModelsConfig`.
- LangChain: usado apenas em `backend/research_runtime/providers/langchain_tools.py` (pesquisa web), não no caminho principal de chat.

## Configuração e persistência
- Config: `backend/config/schema.py` (`OrosConfig` pydantic v2; seções system/models/routing/personality/.../voice/spector/research_runtime).
- Persistência: SQLite WAL + 18 migrações (`backend/infrastructure/persistence/database.py` + `repositories/` + `migrations/`).
- Preferências do usuário: `backend/user_prefs.py` → `data/user.json` (voz, rate, sttModel, asrEngine).

## Voz (STT/TTS)
- Pipeline: `backend/speech/{asr,pipeline,realtime}` (faster-whisper / nemotron ASR; Piper/Edge TTS; VAD; barge-in).
- Seleção de voz: `backend/user_prefs.py` (substituição silenciosa `pt-BR-FabioNeural → en-AU-WilliamMultilingualNeural` a corrigir).

## Rollback
- `backend/evolution/{rollback_manager,patch_generator,change_planner,version_manager}.py`.

## Pontos de risco de regressão
- Filtros `runtime != "openai"` em `model_router.py` (não modificar indiscriminadamente).
- Substituição silenciosa de voz em `user_prefs.py`.
- 22 arquivos com alterações não commitadas (trabalho de voz em andamento) — preservar.
