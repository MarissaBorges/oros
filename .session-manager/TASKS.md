# Tasks

<!-- Session Manager task records. Markdown is authoritative. -->

## Active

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
