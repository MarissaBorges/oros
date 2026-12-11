# Tasks

<!-- Session Manager task records. Markdown is authoritative. -->

## Active

### VOICE-VAL-01 — Validação real e visual do Voice Manager
- Status: blocked
- Created: 2026-12-11
- Updated: 2026-12-11
- Objective: Confirmar áudio local/remoto e a aba Config fora dos mocks.
- Acceptance criteria:
  - [x] Piper real sintetiza WAV e chunks PCM no caminho realtime
  - [x] Edge real sintetiza MP3 e transmite chunks com monitor
  - [x] API local retorna `active_voice_config` alinhada à seleção
  - [ ] Inspeção visual da aba Config no navegador
- Target files: `backend/voice_manager/adapters.py`, `tests/voice_manager/test_adapters.py`, `frontend/js/views/config.js`
- Progress: Piper 2,15 s/39 chunks PCM; Edge MP3 e 19 chunks. Streaming Edge tenta de novo antes do primeiro chunk e cancela prontamente.
- Evidence: `tests/voice_manager/ tests/speech/` (74 passed); GET `/api/voice/config` HTTP 200; `git diff --check` passou.
- Blockers: Ferramenta de navegador retornou “browser access host is unavailable”; inspeção visual não concluída.
- Next action: Abrir a aba Config no navegador da máquina e conferir voz/rate exibidos e mudança sem reiniciar.

### SPECTOR-VAL-01 — Validação F07 com fontes públicas reais
- Status: blocked
- Created: 2026-12-04
- Updated: 2026-12-09
- Objective: Validar o `ResearchEngine` (F07) com fontes públicas web reais, além dos mocks offline.
- Acceptance criteria:
  - [ ] Execução controlada com URLs públicas reais (data, origem, resultados e falhas)
  - [ ] Rastreabilidade, conflito, atualidade, ausência de evidência e isolamento verificados
  - [ ] Relatório separado dos testes offline, sem exposição da API em rede
- Progress:
  - F00–F20 validadas offline (`SPECTOR-SEC-01` encerrada na F19).
- Evidence:
  - [IMPLEMENTATION_STATE.md](../docs/spector/IMPLEMENTATION_STATE.md), [F07_AUDIT.md](../docs/spector/phases/F07_AUDIT.md)
- Blockers:
  - Requer fontes públicas web reais; pendem também pareamento QR WhatsApp real e inspeção visual em navegador.
- Next action: Executar validação externa controlada da F07 e registrar relatório em `docs/spector/`.

### OROS-F27 — [Etapa 2.7 · Whisper & Voz] Modularização ASR, Correção Contextual e Benchmark WER
- Status: blocked
- Created: 2026-12-02T14:20:00-03:00
- Updated: 2026-12-09
- Objective: Modularizar `backend/voice.py` em `backend/speech/`, configurar vocabulário/pós-correção/gate e validar ganho de WER sobre Whisper Base em dataset real.
- Acceptance criteria:
  - [x] 2.7.1 Modularizar `backend/speech/` preservando compatibilidade com `backend/voice.py` (`E2-10`)
  - [x] 2.7.2 Vocabulário YAML, pós-correção não-alucinatória e gate por baixa confiança
  - [ ] 2.7.3 Medir WER, termos-chave, latência e correções incorretas (`base` vs `small`) em gravações reais
- Progress:
  - Modularização `backend/speech/`, benchmark sintético Piper (18 amostras) e integração `InferenceManager` concluídos.
- Evidence:
  - [fase-2-7-validation.md](notes/fase-2-7-validation.md); `tests/speech/` (`10 passed`); Piper sintético: WER `0.2426` -> `0.1541`, recall `14/22` -> `19/22`, erros `0/18`.
- Blockers:
  - Aguardando corpus de gravações reais autorizadas do operador (`E2-09`/`E2-10`).
- Next action: Rodar `HF_HUB_OFFLINE=1 .venv/bin/python tests/benchmarks/benchmark_whisper_f27.py --manifest <caminho>` com gravações reais e fechar Decisão #5.

## Backlog

## Completed

- VOICE-F01–F10 completed; records in [VOICE-A-20261211.md](archive/VOICE-A-20261211.md).

- 51 completed tasks archived on 2026-12-09 in [TASKS-202612.md](archive/TASKS-202612.md).

### OROS-UI-DASH-LAYOUT — Personalização visual do layout Dashboard
- Status: completed
- Created: 2026-12-10
- Updated: 2026-12-11
- Objective: Organizar visualmente os cards do Dashboard diretamente no botão Visual.
- Acceptance criteria:
  - [x] Canvas de 12 colunas com retângulos por card (x, y, w, h) persistidos.
  - [x] Drag move o retângulo, placeholder tracejado mostra destino e colisões empurram outros cards.
  - [x] Oito alças redimensionam lados/cantos e atualizam conteúdo por container.
  - [x] Presets de colunas por largura podem inicializar o canvas; linhas antigas migram para retângulos.
  - [x] Sem regressão visual (filetes) nem outline forçado após reload.
- Progress:
  - Substituído editor por linhas por canvas retangular: `layoutRects` persiste `{x,y,w,h}`, cards usam `grid-column/grid-row` explícitos, drag/resize via Pointer Events + RAF em capture no document, preview tracejado e resolução de colisões.
  - CSS adiciona trilhas 12-col, preview, alças e container adaptation; store ganhou default `layoutRects`.
- Evidence:
  - `node --check` dashboard/store/shell, integração oficial e `git diff --check` aprovados.
  - Operador confirmou testes manuais no navegador e resultado satisfatório em 2026-12-11.
- Next action: nenhuma.

### OROS-UI-V2-01 — [Interface v2] Melhorar a aba de Knowledge
- Status: completed
- Created: 2026-12-07
- Updated: 2026-12-11
- Objective: Melhorar layout, organização e recursos da aba Knowledge na interface v2 oficial (`frontend/js/views/knowledge.js`).
- Acceptance criteria:
  - [x] Layout atual da aba aceito pelo operador.
- Progress:
  - `frontend-v2-test/` promovido para `frontend/` (`1cdbbf9`) com Vault Bridge ativo (`/api/vault/*`).
- Evidence:
  - Solicitado pelo operador em 2026-12-07; ver [FRONTEND_V2_MIGRATION.md](../docs/FRONTEND_V2_MIGRATION.md).
  - Operador confirmou que o layout está adequado e encerrou a tarefa em 2026-12-11.
- Target files: frontend/js/views/knowledge.js
- Next action: nenhuma.


## Ativo — Trilha OROS LLM / LiteLLM (nova)

### OROS-LLM-00 — Fase 0 — Mapa de integração e auditoria direcionada
- Status: completed
- Updated: 2026-12-11
- Created: 2026-12-11
- Objective: Validar componentes reutilizados, a extender e novos; fluxos de LLM, configuração e voz; pontos de regressão; estratégia de migração/rollback.
- Acceptance criteria:
  - [ ] `docs/arquitetura-atual.md`, `docs/fluxo-llm.md`, `docs/componentes-reaproveitados.md`, `docs/plano-migracao-rollback.md` criados e validados pelo operador
- Target files: `docs/arquitetura-atual.md`, `docs/fluxo-llm.md`, `docs/componentes-reaproveitados.md`, `docs/plano-migracao-rollback.md`
- Progress: Plano técnico revisado alinhado ao repositório (8 lotes mapeados; reaproveita `model_router.py`, provedores existentes, `consumption.py`, persistência SQLite, `evolution/`, `speech/`, `user_prefs.py`).
- Next action: Criar os 4 documentos de auditoria (Lote 0).

### OROS-LLM-01 — Fase 1 — Credential Manager e chave mestra
- Status: completed
- Updated: 2026-12-11
- Created: 2026-12-11
- Objective: Armazenar provedores e credenciais criptografadas; gerenciar via interface; chave mestra fora do banco (DPAPI/Keychain/Secret Service/env protegido).
- Acceptance criteria:
  - [ ] Credenciais cadastradas/validadas/ativadas/desativadas/substituídas/removidas pela interface
  - [ ] Chave completa nunca devolvida ao frontend nem gravada em texto puro no banco
  - [ ] Configuração sobrevive a reinicializações
- Target files: `backend/intelligence/credentials/manager.py`, `backend/intelligence/credentials/crypto.py`, `backend/intelligence/credentials/__init__.py`, `backend/infrastructure/persistence/repositories/credentials.py`, `backend/infrastructure/persistence/migrations/v019_credentials.py`, `backend/app/bootstrap.py`, `backend/urls.py`
- Progress: Nenhum.
- Next action: Definir estratégia de chave mestra e criar repositório + migração.

### OROS-LLM-02 — Fase 2 — Provider Registry e adaptadores de execução
- Status: completed
- Updated: 2026-12-11
- Objective: Registro central de provedores/modelos com capacidades individuais; LiteLLM como um dos adaptadores cloud; modelos locais mantêm caminhos existentes.
- Acceptance criteria:
  - [ ] Modelos locais continuam funcionando pelos caminhos existentes
  - [ ] Modelos cloud executados pelo novo gateway sem regressões
  - [ ] Capacidades por modelo (streaming, tool calling, JSON, visão, janela de contexto)
- Target files: `backend/intelligence/providers/registry.py`, `backend/intelligence/providers/adapter.py`, `backend/intelligence/providers/__init__.py`, `backend/infrastructure/persistence/repositories/intelligence_providers.py`, `backend/infrastructure/persistence/migrations/v020_intelligence_providers.py`, `backend/config/schema.py`, `backend/core/model_router.py`, `backend/app/bootstrap.py`
- Progress: Nenhum.
- Next action: Criar registro + adaptador comum; mapear runtime/provedor/adaptador/modelo/grupo lógico.

### OROS-LLM-03 — Fase 3 — Integração LiteLLM (SDK; proxy apenas se justificado)
- Status: completed
- Updated: 2026-12-11
- Objective: Chamar Gemini, Groq e OpenRouter via LiteLLM como adaptador cloud; streaming, timeouts, rate limits, erros de autenticação.
- Acceptance criteria:
  - [ ] OROS executa chamadas com pelo menos dois provedores cloud
  - [ ] Modelos locais continuam funcionando independentemente
- Target files: `backend/intelligence/gateway/litellm_client.py`, `backend/intelligence/providers/adapter.py`, `backend/core/model_router.py`, `backend/config/schema.py`
- Progress: Nenhum.
- Next action: Implementar `litellm_client.py` e registrar como adaptador cloud.

### OROS-LLM-04 — Fase 4 — Model Router + Orchestrator (subordinado ao router)
- Status: completed
- Updated: 2026-12-11
- Objective: Seleção automática com quota, health e circuit breaker, tudo subordinado a `model_router.py` (sem roteador paralelo).
- Acceptance criteria:
  - [ ] Roteador seleciona automaticamente provedores/modelos evitando indisponíveis
  - [ ] Quota oficial vs observada vs estimada vs desconhecido diferenciados
  - [ ] Circuit breaker com estados HEALTHY..DISABLED e recuperação automática
- Target files: `backend/intelligence/orchestrator/selector.py`, `backend/intelligence/orchestrator/quotas.py`, `backend/intelligence/orchestrator/health.py`, `backend/intelligence/orchestrator/circuit_breaker.py`, `backend/core/model_router.py`, `backend/infrastructure/models/consumption.py`
- Progress: Nenhum.
- Next action: Criar módulos auxiliares do orchestrator subordinados ao router.

### OROS-LLM-05 — Fase 5 — Continuidade conversacional e recuperação
- Status: completed
- Updated: 2026-12-11
- Objective: Troca de modelo sem perda de contexto, sem repetição de streaming e sem duplicação de ferramentas externas (idempotência).
- Acceptance criteria:
  - [ ] Falha durante resposta não apaga conteúdo já produzido nem reinicia a conversa
  - [ ] Fragmentos de streaming persistidos e recuperados
  - [ ] Ferramentas com efeitos externos não executadas em duplicidade
- Target files: `backend/intelligence/context/store.py`, `backend/intelligence/execution/manager.py`, `backend/intelligence/recovery/`, `backend/infrastructure/persistence/repositories/conversations.py`, `backend/infrastructure/persistence/repositories/execution_logs.py`
- Progress: Nenhum.
- Next action: Estender persistência de conversas/sessões e criar execution manager.

### OROS-LLM-06 — Fase 6 — STT/TTS independentes + soberania da voz
- Status: completed
- Updated: 2026-12-11
- Objective: Roteamento de voz independente do LLM; voz selecionada em Config é fonte de verdade (remover substituição silenciosa `pt-BR-FabioNeural → en-AU-WilliamMultilingualNeural`).
- Acceptance criteria:
  - [ ] STT e TTS operam independentemente do LLM
  - [ ] Falha no STT cloud não encerra sessão (usa local)
  - [ ] Voz de Config sempre respeitada; nenhum TTS substitui silenciosamente
- Target files: `backend/speech/stt/router.py`, `backend/speech/voice_profile/profile.py`, `backend/speech/tts/router.py`, `backend/user_prefs.py`, `backend/speech/realtime/tts_engine.py`
- Progress: Nenhum.
- Next action: Corrigir `user_prefs.py` (remover substituição silenciosa) antes do TTS Router.

### OROS-LLM-07 — Fase 7 — Intelligence Control Center (expandir config.js existente)
- Status: completed
- Updated: 2026-12-11
- Objective: Toda administração da inteligência pela interface existente (Providers, Models, Routing, Usage & Health), sem segunda área desconectada.
- Acceptance criteria:
  - [ ] Interface existente administra provedores, credenciais, modelos, roteamento e uso/saúde
  - [ ] Transparência de por que selecionou/trocou provedor; quota oficial vs estimada diferenciada
- Target files: `frontend/js/views/config.js`, `backend/urls.py`, `backend/intelligence/observability/`
- Progress: Nenhum.
- Next action: Expandir `config.js` com as quatro seções do Intelligence Control Center.

### OROS-LLM-08 — Fase 8 — Testes, rollback e implantação gradual
- Status: completed
- Updated: 2026-12-11
- Objective: Validar falhas reais, concorrência, recuperação e rollback; estágios Shadow → Assisted → Automatic → Resilient → Production.
- Acceptance criteria:
  - [ ] 14 critérios finais da seção 12 verdadeiros; testes de recuperação e continuidade aprovados
  - [ ] Rollback funcional (`evolution/rollback_manager.py`, `patch_generator.py`, `change_planner.py`)
- Target files: `tests/`, `backend/evolution/rollback_manager.py`, `backend/evolution/patch_generator.py`, `backend/evolution/change_planner.py`
- Progress: Nenhum.
- Next action: Criar suíte de testes de falha, recuperação, idempotência, concorrência e consumo de RAM/VRAM.
