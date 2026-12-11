# Componentes Reaproveitados (sem alteração ou com extensão mínima)

Sem alteração:
- `backend/core/model_router.py` (base da seleção; evoluir responsabilidades, não duplicar)
- `backend/infrastructure/models/{openai,local,llama_cpp}_provider.py`
- `backend/infrastructure/models/inference_runtime.py`, `inference_manager.py`, `consumption.py`
- `backend/contracts/models.py` (contratos de request/response/capacidades/health/metrics)
- `backend/infrastructure/persistence/` (SQLite WAL + repos + migrações)
- `backend/evolution/` (rollback/patch/change planner)
- `backend/speech/` (pipeline de voz ASR/TTS)
- `backend/app/bootstrap.py`, `backend/urls.py` (registro de componentes/endpoints)

Com extensão:
- `backend/config/schema.py` (grupos lógicos + seção intelligence)
- `backend/user_prefs.py` (corrigir soberania da voz)
- `frontend/js/views/config.js` (Intelligence Control Center)

Novos (realmente necessários):
- `backend/intelligence/credentials/` (manager + crypto)
- `backend/intelligence/providers/` (registry + adapter)
- `backend/intelligence/gateway/litellm_client.py`
- `backend/intelligence/orchestrator/` (selector, quotas, health, circuit_breaker)
- `backend/intelligence/context/`, `backend/intelligence/execution/`, `backend/intelligence/recovery/`
- `backend/speech/stt/router.py`, `backend/speech/voice_profile/`, `backend/speech/tts/router.py`
- `backend/intelligence/observability/`
