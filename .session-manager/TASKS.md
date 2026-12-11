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

- OROS-LLM-00–08: aceite e evidências pendentes de reconciliação; registros em [OROS-LLM-20261211.md](archive/OROS-LLM-20261211.md).

## Completed

### SPECTOR-VAL-01 — Validação F07 com fontes públicas reais
- Status: completed
- Created: 2026-12-04
- Updated: 2026-12-09
- Objective: Validar o `ResearchEngine` (F07) com fontes públicas web reais, além dos mocks offline.
- Acceptance criteria:
  - [x] Execução controlada com URLs públicas reais (data, origem, resultados e falhas)
  - [x] Rastreabilidade, conflito, atualidade, ausência de evidência e isolamento verificados
  - [x] Relatório separado dos testes offline, sem exposição da API em rede
- Progress:
  - F00–F20 validadas offline (`SPECTOR-SEC-01` encerrada na F19).
- Evidence:
  - [IMPLEMENTATION_STATE.md](../docs/spector/IMPLEMENTATION_STATE.md), [F07_AUDIT.md](../docs/spector/phases/F07_AUDIT.md)
- Progress: Execução externa isolada com duas fontes confirmadas, uma sem resultado e uma falha HTTP; conflito exercitado com aliases literais de páginas reais.
- Evidence: [F07_LIVE_VALIDATION.md](../docs/spector/F07_LIVE_VALIDATION.md); `tests/spector/test_research_f07.py`: 9 passed.
- Blockers:
  - Nenhum para F07; pareamento QR WhatsApp e inspeção visual são validações separadas.
- Next action: nenhuma.

- OROS-ADAPT-01–06: adaptador CognitiveEngine validado; registros em [OROS-ADAPT-20261211.md](archive/OROS-ADAPT-20261211.md).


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
