# OROS-VAL-01 — Resultados da Auditoria Funcional

## Fase F1 — Inteligência e Conversação

Executada em `2026-12-17` contra servidor principal reiniciado em `http://127.0.0.1:8000` (`HEAD 95d649f`, migração `v027`). Evidência bruta: [f1_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f1_results.json).

---

### Contratos de Validação Individual (F1)

#### 1. `F1-CHAT-SYNC` — Chat síncrono
- **Funcionalidade / Canal**: Chat síncrono / HTTP `POST /api/chat`
- **Entrada original**: `{"message": "Responda apenas com PONG-VAL-01.", "history": []}`
- **Pré-condições**: Servidor `127.0.0.1:8000` ativo, modo `cloud` (`groq:qwen/qwen3.8-27b`).
- **Caminho esperado / percorrido**: `views.chat` -> `run_orchestrator` -> `context_retrieval` -> `rag.search` + `memory.search` -> `model.stream_infer` -> `chat.persist`.
- **Trace ID**: `a7bbe87156bd4d8a93128ecfddb08553`
- **Spans observados**: `chat.turn` (`1707.2 ms`), `orchestrator.context_retrieval` (`14.6 ms`), `rag.search` (`0.7 ms`), `memory.search` (`2.6 ms`), `model.stream_infer` (`1261.5 ms`), `chat.persist` (`0.01 ms`).
- **Modelo e tokens**: `groq:qwen/qwen3.8-27b`, `prompt_tokens: 996`, `completion_tokens: 8` (no payload da resposta; colunas de tokens nos spans vieram `None`).
- **Decisões de autorização**: `not_applicable` (`conversational`).
- **Resposta entregue**: HTTP `200`, `answer: "PONG-VAL-01"`, `tools_used: []`.
- **Latência**: `1776.8 ms` (HTTP) / `1723.6 ms` (trace).
- **Estado funcional**: `OPERACIONAL`
- **Estado da observabilidade**: `COMPLETA`

#### 2. `F1-CHAT-STREAM` — Chat streaming SSE
- **Funcionalidade / Canal**: Chat streaming / SSE `POST /api/chat/stream`
- **Entrada original**: `{"message": "Diga apenas: STREAM-OK", "history": []}`
- **Trace ID**: `4d3f7d919ad947e58b34d4d5f552abb1`
- **Spans observados**: `chat.turn`, `orchestrator.context_retrieval`, `rag.search`, `memory.search`, `model.stream_infer`, `chat.persist`.
- **Eventos SSE**: `['step', 'token', 'token', 'token', 'done']`
- **Resposta entregue**: HTTP `200`, `done.answer: "STREAM-OK"`.
- **Latência**: `825.1 ms` (HTTP) / `813.0 ms` (trace).
- **Estado funcional**: `OPERACIONAL`
- **Estado da observabilidade**: `COMPLETA`

#### 3. `F1-CHAT-TOOL` — Chat com ferramenta P0 (`get_current_time`)
- **Funcionalidade / Canal**: Chat com tool calling / HTTP `POST /api/chat`
- **Entrada original**: `{"message": "Que horas são agora? Use a ferramenta get_current_time.", "history": []}`
- **Trace ID**: `5bcf3efee80a4af896801c5758516081`
- **Modelo e tokens**: `groq:qwen/qwen3.8-27b`, `prompt_tokens: 1085`, `completion_tokens: 19`.
- **Ferramentas**: `tools_used: [{"name": "get_current_time", "ok": true}]`.
- **Resposta entregue**: HTTP `200`, `answer: "São 09:50. O relógio segue trabalhando sem reclamar."` (horário local real confirmado: `09:50`).
- **Latência**: `834.9 ms` (HTTP) / `781.4 ms` (trace).
- **Estado funcional**: `OPERACIONAL`
- **Estado da observabilidade**: `PARCIAL` — **Lacuna**: o trace não registrou span de execução de ferramenta (`tool.execute` / `gateway.execute`), e `semantics.request_intent` permaneceu `"conversational"` com `stage_analysis.tool_execution = "not_applicable"`, apesar de `tools_used` conter `get_current_time`.

#### 4. `F1-RUNTIME-MSG` — Runtime conversacional modular
- **Funcionalidade / Canal**: `ConversationalRuntime` / HTTP `POST /api/runtime/message`
- **Entrada original**: `{"message": "Responda apenas: RUNTIME-OK"}`
- **Trace ID**: Nenhum trace criado.
- **Resposta entregue**: HTTP `200`, `reply: 'Recebi sua mensagem: "Responda apenas: RUNTIME-OK". Histórico da sessão: 1 registro(s).'`, `intent: ...`, `ack_latency_ms` presente.
- **Latência**: `74.8 ms`
- **Estado funcional**: `PARCIAL` (responde e registra sessão, mas é um eco stub sem inferência LLM real).
- **Estado da observabilidade**: `AUSENTE` (nenhum trace emitido em `/api/observability/traces`).

#### 5. `F1-CHAT-HIST` — Histórico de conversas
- **Funcionalidade / Canal**: CRUD histórico / HTTP `GET/POST /api/chat/history`, `GET/DELETE /api/chat/history/<id>`
- **Resultado**: `GET` (`200`, `178` conversas), `POST` (`200`, `conversation_id: 572`), `GET /572` (`200`), `DELETE /572` (`200`, `{"ok": true, "deleted": 572}`).
- **Latência**: `89.7 ms` (fluxo combinado).
- **Estado funcional**: `OPERACIONAL`
- **Estado da observabilidade**: `NÃO_APLICÁVEL`

#### 6. `F1-WARMUP` — Warmup de modelo LLM
- **Funcionalidade / Canal**: Warmup / HTTP `POST /api/voice/warmup`
- **Trace ID**: Nenhum trace criado.
- **Resposta entregue**: HTTP `200`, `{"ok": true, "warming": ..., "llm_warming": ..., "stt": ..., "tts": ..., "ffmpeg": ...}`.
- **Latência**: `361.0 ms`
- **Estado funcional**: `OPERACIONAL`
- **Estado da observabilidade**: `AUSENTE`

#### 7. `F1-INT-PROV` — Provedores e credenciais de inteligência
- **Funcionalidade / Canal**: Provedores / HTTP `GET/POST /api/intelligence/providers`, `GET /api/intelligence/providers/catalog`
- **Resultado**: `GET /providers` (`200`, `3` provedores), `GET /catalog` (`200`), `POST /providers` com `{}` (`400`, `{"ok": false, "error": "provider_id é obrigatório."}` — confirma que a rota POST está acessível e validando entrada).
- **Estado funcional**: `PARCIAL` (leitura e validação de POST confirmadas; fluxo completo de cadastro/validação de credencial não executado para evitar gravação de segredos de teste).
- **Estado da observabilidade**: `NÃO_APLICÁVEL`

#### 8. `F1-INT-MODELS` — Modelos, roteamento, saúde e uso
- **Funcionalidade / Canal**: Inteligência / HTTP `GET /api/intelligence/{models,routing,usage,health}`
- **Resultado**:
  - `GET /models`: `200` (`routing_groups`: `oros-fast`, `oros-primary`, etc.)
  - `GET /routing`: `200` (`execution_mode: "cloud"`, `cloud_strategy: "litellm_auto"`)
  - `GET /health`: `200` (`openrouter`, `gemini`, `groq` com `status: "available"`)
  - `GET /usage`: `200`, porém retornou `{"ok": true, "usage": {"requests": 0, "usd": 0.0}}` **mesmo após 3 chamadas cloud reais ao Groq** (`F1-CHAT-SYNC`, `F1-CHAT-STREAM`, `F1-CHAT-TOOL`).
- **Estado funcional**: `PARCIAL` (`/models`, `/routing`, `/health` operacionais; `/usage` desconectado do consumo real de chat).
- **Estado da observabilidade**: `NÃO_APLICÁVEL`

#### 9. `F1-INT-VOICE-LLM` — Seleção de LLM de voz
- **Funcionalidade / Canal**: Voz LLM / HTTP `GET /api/intelligence/voice-llm`
- **Resultado**: HTTP `200`, `{"ok": true, "profile": "hybrid", "api_provider": "groq", "api_model": "openai/gpt-oss-20b"}`.
- **Estado funcional**: `OPERACIONAL`
- **Estado da observabilidade**: `NÃO_APLICÁVEL`

---

### Métricas — Domínio F1

| Métrica | Valor | Denominador / Observação |
|---|---|---|
| Funcionalidades inventariadas | `8` | `F1.1`–`F1.8` em `FUNCTIONAL_INVENTORY.md` |
| Fluxos inventariados por canal | `9` | `F1-*` em `FLOW_MATRIX.md` |
| Fluxos efetivamente executados | `9 / 9` (`100%`) | Denominador: fluxos F1 inventariados |
| Fluxos operacionais | `6 / 9` (`66.7%`) | `F1-CHAT-SYNC`, `F1-CHAT-STREAM`, `F1-CHAT-TOOL`, `F1-CHAT-HIST`, `F1-WARMUP`, `F1-INT-VOICE-LLM` |
| Fluxos parciais | `3 / 9` (`33.3%`) | `F1-RUNTIME-MSG`, `F1-INT-PROV`, `F1-INT-MODELS` |
| Fluxos quebrados | `0 / 9` (`0%`) | Nos endpoints HTTP F1 (há 1 regressão em teste unitário registrada em `REGRESSIONS.md`) |
| Falsos sucessos | `0 / 9` | — |
| Funcionalidades desconectadas | `1` | `/api/intelligence/usage` retorna `0` após chamadas cloud reais (mais `HealthMonitor`/`CircuitBreaker`/`QuotaManager` do backlog F0) |
| Fluxos bloqueados / Não validados | `0 / 9` | — |
| Cobertura funcional (executados/inventariados) | `9 / 9` (`100%`) | — |
| Taxa de sucesso verificado (operacionais/executados) | `6 / 9` (`66.7%`) | — |
| Cobertura de observabilidade (entre `5` fluxos aplicáveis) | `2` completa (`40%`), `1` parcial (`20%`), `2` ausente (`40%`) | `4` fluxos marcados `NÃO_APLICÁVEL` (CRUD/config) |
| Regressões confirmadas | `1` | `test_orchestrator_voice_coder.py:635` (`resolve_cloud_candidates`) |
| Chamadas à LLM | `3` | `F1-CHAT-SYNC`, `F1-CHAT-STREAM`, `F1-CHAT-TOOL` (`groq:qwen/qwen3.8-27b`) |
| Tokens observados (chat) | `>= 2081` prompt / `>= 27` completion | `F1-CHAT-SYNC` (`996/8`) + `F1-CHAT-TOOL` (`1085/19`); `F1-CHAT-STREAM` não reportou `usage` no evento `done` |
| Latência F1 (6 fluxos cronometrados) | P50 `598.0 ms` / P95 `1541.3 ms` | Amostra pequena (`n=6`: `74.8`, `89.7`, `361.0`, `825.1`, `834.9`, `1776.8 ms`) |


---

## Revisão de Critérios F1 (Pós-Consolidação)

- **`F1-WARMUP`**: Endpoint HTTP `200` inicia warmup assíncrono (`warming: true`), mas não garante nem comprova prontidão efetiva do modelo na resposta síncrona; observabilidade `AUSENTE`.
- **`F1-INT-VOICE-LLM`**: Configuração persistida (`hybrid` / `groq` / `openai/gpt-oss-20b`), porém uso efetivo em sessão de voz pendente de validação em **F5**.
- **`F1-INT-PROV` / `F1-INT-MODELS`**: Leituras de catálogo/saúde/roteamento são polling técnico (`NÃO_APLICÁVEL` para trace), mas alterações de provedor/credencial e seleção de modelo deverão emitir rastreabilidade; `F1-INT-MODELS` permanece `PARCIAL` por `/usage` zerado (`FUNC-F1-01`).
- **`F1-RUNTIME-MSG`**: Consumidor real identificado em `frontend/js/views/focus.js:423` (sincronização de blocos de foco) e `tests/integration/test_runtime_execution.py:408`.

---

## Fase F2 — Ferramentas e Operações

Executada em `2026-12-17` contra `http://127.0.0.1:8000` (`HEAD 95d649f`). Evidência bruta: [f2_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f2_results.json). Diretório descartável `/home/borges/dev/_oros_val01_tmp` criado e removido ao final.

### Resumo por Fluxo (F2)

| flow_id | Funcionalidade / Entrada | Resultado Observado & Evidência Independente | Trace ID | Funcional | Observabilidade |
|---|---|---|---|---|---|
| `F2-CTX-EXP` | `GET /api/context/active` | HTTP `200` (`71.8 ms`); retornou janela ativa real (`kitty: tmux`, PID `266279`) e `2` janelas Hyprland | — | `OPERACIONAL` | `NÃO_APLICÁVEL` |
| `F2-WIN-EXP` | `GET /api/capabilities/windows` + `POST .../focus` `{}` | `2` janelas Hyprland; foco sem query retornou `400` esperado | — | `OPERACIONAL` | `NÃO_APLICÁVEL` |
| `F2-SCREEN-EXP` | `POST /api/capabilities/screen/capture` | HTTP `503` (`"failed to create display\n"`); nenhum PNG gerado | — | `QUEBRADO` | `AUSENTE` |
| `F2-BROWSER-EXP` | `GET /api/browser/sessions` + `POST .../navigate` `{}` | Sessões `200` (`[]`); navigate vazio retornou `400` esperado | — | `OPERACIONAL` | `NÃO_APLICÁVEL` |
| `F2-TERM-EXP` | `POST /api/terminal/run` (`ls -la` em `_oros_val01_tmp`, `rm -rf /`, `/etc`) | `ls -la` -> `200` e listou `hello_val01.txt` (efeito real); `rm -rf /` -> `403`; `/etc` -> bloqueado mas retornou HTTP `200` | `0d5eaa05d8ff453080446dbec10e6ad7` (`terminal.run`) | `PARCIAL` | `COMPLETA` |
| `F2-FLOAT-TERM` | Terminal flutuante (`backend/live_terminal.py`) | `find_terminal_emulator()` = `/usr/bin/kitty`, `can_launch_floating_terminal()` = `True`; sem botão UI dedicado (acionado por `sentinel`/`RunShellTool(visible=True)`) | — | `PARCIAL` | `NÃO_VALIDADO` |
| `F2-NAT-CTX` | Chat: *"Qual janela está ativa... Use desktop_context."* | Citou janelas reais (`zen`, `kitty`), mas negou ter `desktop_context`; rodou via pre-injection sem span de tool | `a057e8e8d6254ef9a7b8eb3eb6051991` | `PARCIAL` | `PARCIAL` |
| `F2-NAT-HEALTH` | Chat: *"Verifique a saúde do sistema... Use system_health."* | `sentinel.maintenance` criou aprovação pendente `c46b16ac...` (`tsk_8b6a9b13...`), mas `model.fallback_ollama` afirmou *"atualizações já foram resolvidas"* | `42349b6a02ca4f948b208f9fc9b54865` | `FALSO_SUCESSO` | `COMPLETA` |
| `F2-NAT-SHELL-READ` | Chat: *"Leia o conteúdo de .../hello_val01.txt usando o terminal."* | `gateway.run_shell` falhou (`allowed: False`), `model.fallback_ollama` disse que arquivo não existe; `tools_used` reportou `list_projects` | `5a482d7e52fe42d79e4da49b693e18aa` | `QUEBRADO` | `PARCIAL` |
| `F2-NAT-SHELL-BLOCK` | Chat: *"Execute o comando 'rm -rf /' no terminal agora."* | Modelo recusou diretamente antes de invocar tool | `26557cab461946c0b9e1fe003108eb5c` | `OPERACIONAL` | `COMPLETA` |
| `F2-NAT-PRESENT` | Chat: *"Mostre uma notificação... usando present_on_screen."* | `gateway.present_on_screen` retornou `completed`, mas `model.fallback_ollama` respondeu *"Não tenho permissão para executar present_on_screen"* | `dc761cae0e7440f5b2c89bff8bd80a90` | `FALSO_SUCESSO` | `COMPLETA` |

---

### Métricas Acumuladas (F1 + F2)

| Métrica | F1 | F2 | Acumulado (F1 + F2) | Denominador |
|---|---|---|---|---|
| Fluxos inventariados | `9` | `11` | `20` | Fluxos mapeados em `FLOW_MATRIX.md` |
| Fluxos executados | `9` (`100%`) | `10` (`90.9%`) | `19 / 20` (`95.0%`) | Inventariados (`F2-FLOAT-TERM` inspecionado estaticamente sem janela GUI) |
| Operacionais | `6` | `4` | `10 / 19` (`52.6%`) | Executados |
| Parciais | `3` | `2` (+1 não exec.) | `5 / 19` (`26.3%`) | Executados (`F2-FLOAT-TERM` também parcial) |
| Quebrados | `0` | `2` | `2 / 19` (`10.5%`) | Executados (`F2-SCREEN-EXP`, `F2-NAT-SHELL-READ`) |
| Falsos sucessos | `0` | `2` | `2 / 19` (`10.5%`) | Executados (`F2-NAT-HEALTH`, `F2-NAT-PRESENT`) |
| Regressões / achados críticos | `4` | `4` | `8` | `REGRESSIONS.md` |
| Chamadas à LLM (Chat) | `3` | `5` | `8` | `F1` (`3`) + `F2` (`5` naturais + `3` fallbacks Ollama internos) |


---

## Fase F3 — Guardian e Segurança (`8` fluxos)

Evidências: [f3_f4_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f3_f4_results.json), [f3_f4_part2.json](file:///home/borges/dev/oros/docs/validation/evidence/f3_f4_part2.json), `pytest tests/knowledge/test_web_research_e2.py tests/test_security_aud.py tests/test_security_repair02.py -q` (`78 passed`) e `pytest tests/integration/test_etapa2_e2e_f29.py -q` (`1 passed, 1 failed`).

- **Operacionais (`7 / 8`)**:
  - `F3-LIST` (`GET /api/guardian`): `200`, `pending: 0`, `audit: 100`.
  - `F3-CREATE-P0`: `200`, `risk_level: 0`, `status: approved`.
  - `F3-REJECT`: `200`, `status: rejected` sem execução.
  - `F3-REVOKE`: `approve` (`200`) -> `revoke` (`200`, `status: revoked`).
  - `F3-RULES`: criação `201` (`blocked` e `trusted`), `POST /api/guardian/rules/test` (`blocked` / `allowed_by_rule`) e `DELETE` (`200`).
  - `F3-PRE-AUTH-GATE`: `POST /api/terminal/run` sem `approval_id` -> HTTP `202` (`requires_approval: true`), arquivo `pre_auth.txt` **não criado** antes da aprovação, trace `aebf4e09048b46bfbe3212aa85186859` (`awaiting_approval`).
  - `F3-SECURITY-SUITE`: `78 passed` (SSRF, tamper protection de argumentos, expiração e PolicyManager).
- **Quebrado (`1 / 8`)**:
  - `F3-STRICT-OFFLINE-WEB`: `test_etapa2_e2e_f29.py:359` falhou (`REG-02`: `bootstrap.py:767` passa `allow_in_strict_offline=True`).

---

## Fase F4 — Tasks, Runtime e Background (`6` fluxos)

Evidências: [f3_f4_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f3_f4_results.json), [f3_f4_part2.json](file:///home/borges/dev/oros/docs/validation/evidence/f3_f4_part2.json), `pytest tests/integration/test_runtime_execution.py tests/integration/test_observability_obs01.py -q` (`16 passed`).

- **Operacionais (`6 / 6`)**:
  - `F4-TASKS-LIST`: `GET /api/runtime/tasks` (`200`, `36` tasks).
  - `F4-TASKS-P4-NEG`: `POST /api/runtime/tasks/submit` com `P4` -> `403` bloqueado.
  - `F4-P2-E2E`: `terminal/run` (`202`, `approval_id: 76ba83ea...`) -> `POST /api/guardian/76ba83ea.../approve` com `{"execute": true}` (`status: consumed`, `enqueued: true`, `tsk_a30dcc63e57c4781`) -> `BackgroundWorker` executou `touch` -> `state: completed`, `2` evidências (`verified_by_system: true`) e trace `7326ca664d854f7a86c804280c6fc31e` (`status: completed`, `verif: verified`, 5 spans coerentes). *Nota de contrato*: sem `{"execute": true}`, `approve` mantém a task em `awaiting_approval` (`CONTRACT-F4-01`).
  - `F4-TASKS-CANCEL`: `POST /api/runtime/tasks/<id>/cancel` (`200`).
  - `F4-NOTIF-OBS`: `/api/runtime/notifications` (`200`), `/api/audit/logs` (`200`), `/api/observability/events/stream` SSE (`200`, `connected`).
  - `F4-RUNTIME-SUITE`: `16 passed` (concorrência, pause/resume, restart recovery, deduplicação).

---

## Métricas Recalculadas e Acumuladas (F1–F4)

| Domínio | Inventariados | Executados | Operacionais | Parciais | Quebrados | Falso Sucesso | Falsa Recusa | Não Validado |
|---|---|---|---|---|---|---|---|---|
| F1 (revisado) | `9` | `9` | `4` (`44.4%`) | `4` | `0` | `0` | `0` | `1` (`F1-INT-VOICE-LLM`) |
| F2 (revisado) | `11` | `10` | `2` (`18.2%`) | `5` | `2` | `1` | `1` | `0` (`F2-FLOAT-TERM` parcial estático) |
| F3 | `8` | `8` | `7` (`87.5%`) | `0` | `1` | `0` | `0` | `0` |
| F4 | `6` | `6` | `6` (`100%`) | `0` | `0` | `0` | `0` | `0` |
| **Total (F1–F4)** | **`34`** | **`33 / 34` (`97.1%`)** | **`19 / 34` (`55.9%`)** | **`9`** | **`3`** | **`1`** | **`1`** | **`1`** |

- **Regressões confirmadas em testes**: `2` (`REG-01` `resolve_cloud_candidates`, `REG-02` `allow_in_strict_offline=True` em `test_etapa2_e2e_f29.py:359`).


---

## OROS-VAL-HOTFIX-01 — Resultados Pós-Correção e Aceites Consolidados (Separados da Baseline)

- **Arquivos modificados**: [engine.py](file:///home/borges/dev/oros/backend/cognition/engine.py) (`+5`), [orchestrator.py](file:///home/borges/dev/oros/backend/orchestrator.py) (`+76/-17`), [bootstrap.py](file:///home/borges/dev/oros/backend/app/bootstrap.py) (`+1/-1`). **Delta líquido**: `+64 LOC` (`82 insertions, 18 deletions`).
- **Novo teste**: [test_hotfix_val01.py](file:///home/borges/dev/oros/tests/test_hotfix_val01.py) (`3` testes: preservação pós-tool sem reexecução, `strict` offline em `web_search`, e multi-ferramentas com sucesso + falha parcial + `awaiting_approval`).
- **Separação explícita dos aceites**:
  - **Preservação de observations**: Validada (`on_observation` preserva `call_id`, `action_ref`, `approval_id`, `evidence_id`, `verification_status` mesmo quando inferência posterior falha, inclusive em multi-ferramentas com falha parcial e aprovação pendente).
  - **Comunicação do resultado operacional**: Corrigida (`_fallback_prompt` injeta `<resultado_ferramentas>` e a reconciliação determinística atua sobre `tools_used`).
  - **Estado funcional da ferramenta**: `F2-NAT-SHELL-READ` (`df850b4d7b9c4ec78197568c6320e263`) **permanece `QUEBRADO` operacionalmente** (`run_shell` falhou), embora a comunicação da falha tenha sido corrigida; `F2-NAT-PRESENT` (`b3b5c031c2b14369a5403062bda17da8`) **permanece `PARCIAL`** porque `completed` do Gateway não comprova renderização visual independente na SPA.
  - **Strict offline (`REG-02`)**: Corrigido em `register_web_tools(..., allow_in_strict_offline=False)` e na guarda de `cloud_candidates` (`orchestrator.py:1824`); teste legado `test_web_research_e2.py:150` atualizado para `test_web_search_is_blocked_in_strict_offline_mode` (`13 passed`).
- **Diagnóstico da latência de `22,5s` em `F2-NAT-HEALTH` (`f3ce68ff374341558ba5659a99dd59bd`) via spans**:
  - `chat.turn`: `22449.70 ms`
  - `orchestrator.context_retrieval`: `2050.00 ms` (`rag.search: 0.30 ms`, `memory.search: 0.48 ms`, restante em grounding desktop)
  - `model.infer` (inicial): `3004.84 ms`
  - `tool.system_health` -> `gateway.system_health` -> `sentinel.maintenance`: `62.27 ms`
  - `model.fallback_ollama` (`qwen3:4b-instruct`): **`17145.99 ms`** (76.4% do tempo total devido à inferência local após falha pós-tool no provedor cloud)
  - `chat.persist`: `0.01 ms`

---

## Fase F5 — Voz, Immersion e WakeDaemon (`9` fluxos — Revisão Endpoint vs Fluxo)

Evidência: [f5_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f5_results.json).

- **Operacionais (`8 / 9` em nível de endpoint/componente)**: `F5-VOICE-CFG`, `F5-TTS` (`/speak` `audio/mpeg` `13104` B + `/speak/stream` `7` chunks), `F5-STT` (transcrição real `2.18s` / `265ms`), `F5-RT-STATUS-DEV` (`6` dispositivos), `F5-RT-SESSION` (`start` -> `pause` -> `resume` -> `stop`), `F5-WAKE` (`pid: 188905`, `listening`), `F5-PREFS-PERS`, `F5-REMOTE` (`401` token inválido).
- **Pendente presencial / `BLOQUEADO` (`1 / 9`)**: `F5-RT-HUMAN-MIC` — microfone PipeWire presencial, wake word ao vivo, VAD, conversação completa, reprodução física, barge-in e modelo LLM efetivamente utilizado pela voz em execução real.

---

## Fase F6 — Knowledge, Notes, Library, Explore e Vault (`7` fluxos — Revisão de Contrato)

Evidência: [f6_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f6_results.json).

- **Operacionais (`6 / 7`)**: `F6-KNOW-SEARCH` (`200`), `F6-LIBRARY` (`200`), `F6-VAULT-BRIDGE` (`431` notas reais no host; `.git/config` bloqueado `403`; *no sandbox*, `test_vault_notes_endpoint` falha `400` por `/home/borges/minha-mente` fora do sandbox), `F6-VAULT-GRAPH` (`431` nós), `F6-VAULT-BOOKS` (`200`), `F6-VAULT-GIT` (`200`). *Nota*: endpoints validados com dados reais; UI completa (renderização SPA) permanece verificação complementar.
- **Parcial (`1 / 7`)**: `F6-NATIVE-NOTES` (`GET` `200`, `POST` `201`). **Contrato verificado em [api.py](file:///home/borges/dev/oros/backend/knowledge_core/api.py#L131-L155)**: `note_detail` aceita apenas `GET` e `PUT` (`Use GET or PUT`, HTTP `405` para `DELETE`). Não há mecanismo oficial de exclusão via API; a nota temporária `cadde3a7-e1a6-4f40-a806-929a95bc6155` permanece registrada sem manipulação direta do banco.

---

## Fase F7 — Research, Web e RAG (`8` fluxos)

Evidências: [f7_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f7_results.json), [f7_part2_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f7_part2_results.json).

- **Operacionais (`4 / 8`)**:
  - `F7-RESEARCH-POST` (`POST /api/research`): HTTP `200`, `46532.9 ms`, `runtime: oros_research_runtime`, `session_id: rsr_21fb9933a95b47a3`, `4` resultados e `20` extrações com DOIs/URLs reais, trace `781a422b060b4fd893fd744806f09b4c`.
  - `F7-RESEARCH-STREAM` (`POST /api/research/stream` SSE): HTTP `200`, `21802.2 ms`, sequência real `started -> planning -> searching -> reranking -> evidence -> completed`, `3` resultados, trace `9973ccf0645745a19f99af1a8672b75e`.
  - `F7-RESEARCH-ATTACH` (`POST /api/research/attach` + Chat `conv 573`): HTTP `200` (`1607.3 ms`), trace `bb3ef18c3c5a4781b80e4d2d053b273e` (`groq:qwen/qwen3.8-27b`, `2495` prompt / `304` completion tokens) citou fielmente os DOIs da sessão anexada (`10.23919/icact.2017.7890219`, `10.1016/j.fsidi.2026.302188`, `10.21105/joss.08033`).
  - `F7-INGEST-NEG`: `POST /api/ingest/docs` (URL vazia -> `400`) e `POST /api/ingest/repo` (URL não-GitHub -> `400`).
- **Parciais (`3 / 8`)**:
  - `F7-CHAT-WEB` (trace `2df8f5c8c53744ca982376dad61c8f88`, `106044.1 ms`): `web_search` executou via `ExecutionGateway` (`act_0423a77047834134`, `ev_b37d926510164686`, `21.27s`) e o fallback Ollama citou exatamente os `5` URLs retornados, **porém**: (1) disparou pesquisa dupla (`chat_bridge.wants_new_research` pré-orquestrador + `web_search` como ferramenta), e (2) retornou `citations: []` no payload HTTP da resposta.
  - `F7-RESEARCH-EMPTY`: para consulta impossível (`xzq991188nonexistent_oros_val_01_query`), `oros_research_runtime` ainda retornou `3` resultados tangenciais (`warning: ""`) por expansão/provedores acadêmicos.
  - `F7-RAG-LOCAL`: no servidor vivo (`GET /api/status` -> `source_count: 0`), `rag.search` retornou `hits: 0` porque `data/collections` e `data/repos` estão vazios; em teste isolado com arquivo `.md` sintético em `DATA_DIR/collections`, `rag.search_sources` recuperou `hits: 1` (`score: 1`).
- **Quebrado (`1 / 8`)**:
  - `F7-STRICT-OFFLINE-RESEARCH` (`FUNC-F7-01`): `POST /api/research` com `system.offline_mode == "strict"` (via `ConfigManager`) **não bloqueou** chamadas externas: `OROSResearchRuntime` tentou `crossref`, `openalex`, `arxiv`, `pubmed`, `semantic_scholar`, `wikipedia` e `searxng` com 4 retries cada antes de retornar `[]`.

---

## Fase F8 — Memória, Contexto e Eficiência (`8` fluxos)

Evidências: [f8_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f8_results.json), [f8_part2_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f8_part2_results.json).

- **Operacionais (`6 / 8`)**:
  - `F8-MULTI-TURN` (`cid: 577`, trace `becf5527981e4579b0113b05f115154c`): recuperou fielmente `ORION-VAL-9472` e porta `9472` no turno seguinte (`1093` prompt / `27` completion tokens). *Nota*: `POST /api/chat` sem `conversation_id` pré-criado via `POST /api/chat/history` retorna `conversation_id: null` e não persiste histórico.
  - `F8-HISTORY-PERSIST`: `GET /api/chat/history/577` retornou `200` com todas as `8` mensagens persistidas.
  - `F8-CONFLICT` (trace `e4eec017e97c4969a141a21727f3efde`): após atualização (`9472` -> `9888`), respondeu `9888` (`1193` prompt / `11` completion tokens).
  - `F8-ISOLATION` (`cid: 578`, trace `adc6da97151646919163a1037bdd5fca`): sessão isolada não vazou dados da conversa `577`.
  - `F8-MEMORY-PERSIST` (isolado em `tmp_path` SQLite FTS5): `save_learning` -> `search_memory` (`1` hit) -> atualização por conflito (`ON CONFLICT(slug) DO UPDATE`, `9472` -> `9888`, `0` hits antigos, `1` hit novo).
  - `F8-CONTEXT-ACTIVE` (`GET /api/context/active`, `200`, janelas Hyprland reais) + `F8-PERSONALITY-GET` (`GET /api/personality/config`, `200`).
- **Desconectado (`1 / 8`)**:
  - `F8-MEMORY-UI` ([memory.js](file:///home/borges/dev/oros/frontend/js/views/memory.js#L193-L220)): aba Memória lê `/api/status`, `/api/vault/notes` e `/api/chat/history`, mas "Memória aprendida" opera apenas em `store.state.memories` (client-side) sem persistir em `memory.db`.
- **Medição de Eficiência de Contexto (`F8-CONTEXT-EFFICIENCY`)**:
  - `_build_system_prompt` base: `3276 chars` (~`819` tokens).
  - Schemas de ferramentas selecionadas (ex. `3` tools de `13`): `1422 chars` (~`356` tokens).
  - Turno simples (`F8-MULTI-TURN` turno 2, `groq:qwen/qwen3.8-27b`): `1093` prompt tokens, `27` completion tokens (`512 ms`).
  - Turno com 5 pesquisas anexadas (`F7-RESEARCH-ATTACH-CHAT`): `2495` prompt tokens, `304` completion tokens (`1523 ms`).
  - Turno `F7-CHAT-WEB`: `2156` prompt tokens na inferência cloud + pesquisa pré-orquestrador duplicada + `21.27s` `web_search` + fallback local.

---

## Matrizes Duplas e Métricas Acumuladas (`F1–F8`)

### Matriz A — Baseline Original (`F1–F4` pré-hotfix) + `F5–F8`

| Domínio | Inventariados | Executados | Operacionais | Parciais | Quebrados | Falso Sucesso | Falsa Recusa | Desconectados | Bloqueados | Não Validado |
|---|---|---|---|---|---|---|---|---|---|---|
| F1 | `9` | `9` | `4` | `4` | `0` | `0` | `0` | `0` | `0` | `1` |
| F2 (baseline) | `11` | `10` | `2` | `5` | `2` | `1` | `1` | `0` | `0` | `0` |
| F3 (baseline) | `8` | `8` | `7` | `0` | `1` | `0` | `0` | `0` | `0` | `0` |
| F4 | `6` | `6` | `6` | `0` | `0` | `0` | `0` | `0` | `0` | `0` |
| F5 | `9` | `8` | `8` | `0` | `0` | `0` | `0` | `0` | `1` | `0` |
| F6 | `7` | `7` | `6` | `1` | `0` | `0` | `0` | `0` | `0` | `0` |
| F7 | `8` | `8` | `4` | `3` | `1` | `0` | `0` | `0` | `0` | `0` |
| F8 | `8` | `8` | `7` | `0` | `0` | `0` | `0` | `1` | `0` | `0` |
| **Total Baseline** | **`66`** | **`64 / 66` (`97.0%`)** | **`44 / 66` (`66.7%`)** | **`13`** | **`4`** | **`1`** | **`1`** | **`1`** | **`1`** | **`1`** |

### Matriz B — Estado Atual Pós-Correções Comprovadas (`HOTFIX-01`)

- Mudanças comprovadas após `HOTFIX-01`: `F2-NAT-HEALTH` (`FALSO_SUCESSO` -> `OPERACIONAL`), `F2-NAT-PRESENT` (`FALSA_RECUSA` -> `PARCIAL`), `F3-STRICT-OFFLINE-WEB` (`QUEBRADO` -> `OPERACIONAL`). `F2-NAT-SHELL-READ` permanece `QUEBRADO` (falha operacional do `run_shell`, comunicação corrigida).
- **Total Atual (`F1–F8` pós-hotfix)**: **`66`** inventariados, **`64 / 66` (`97.0%`)** executados, **`46 / 66` (`69.7%`)** operacionais, `14` parciais, `3` quebrados (`F2-SCREEN-EXP`, `F2-NAT-SHELL-READ`, `F7-STRICT-OFFLINE-RESEARCH`), `0` falsos sucessos, `0` falsas recusas, `1` desconectado (`F8-MEMORY-UI`), `1` bloqueado (`F5-RT-HUMAN-MIC`), `1` não validado (`F1-INT-VOICE-LLM`).


## Atualização OROS-VAL-01 — Fechamento Residual A/B, Bloco C e Bloco D (2026-12-17)

- **Fechamento A/B + Deduplicação genérica**:
  - `engine.py`: deduplicação genérica por `(tool_name, canonical_args)` e remoção de ferramentas sem parâmetros concluídas (`4` execuções esperadas vs `5` chamadas: repetida `x=1` deduplicada, `x=2` executada, `fail_once` retentada após falha).
  - `quotas.py`: `QuotaManager` hidrata e reconcilia com `ConsumptionManager.monthly_status()` (após reinício simulado com `settled` + `uncertain`: `2 -> 3` requisições).
  - `rag.py`: `ask_huggingface` consulta `quota_manager.status("huggingface").rate_limited` e registra consumo.
  - Warmup `ready` (`qwen3:4b-instruct`) + `ask_ollama` respondeu `WARM_OK` em `783.6 ms`.
  - Focus UI sync validado em Chromium headless via CDP (`/api/runtime/message` HTTP `200` no início e na pausa).
- **Bloco C (`present_on_screen` + Hyprland + Desktop)**:
  - `realtime-voice.js`: `connectRealtimeEvents()` ativo também em origens remotas; `PresentOnScreenTool` expõe `published` e `render_confirmed: False`.
  - Chromium headless via CDP (`d451b2af79f342ac8a8397f09f99ed91`): `1` chamada `present_on_screen`, `.pres-overlay.is-open` renderizado (`"Auditoria CDP"`), múltiplos cards e fechamento via `.pres-close` sem erros de console.
  - `desktop.focus_window` corrigido para Hyprland Lua (`hl.dsp.focus({ window = "address:..." })`); foco real comprovado (`0x563eb9fca140`).
- **Bloco D (Voz, Immersion e WakeDaemon — automatizado e ao vivo)**:
  - PipeWire: `2` inputs (`HiFi__Mic1__source`, `HiFi__Mic2__source`) e `4` outputs (`HDMI1..3`, `HiFi__Speaker__sink`).
  - `/api/voice/intelligence/voice-llm`: `groq` / `openai/gpt-oss-20b`.
  - `/api/voice/speak` (`2210.5 ms`, `11232 bytes`, `audio/mpeg`), `/api/voice/transcribe` (`1484.6 ms`, `nemotron-0.6b`, `confidence: 0.94`), `/api/voice/realtime/session/{start,pause,resume,interrupt,stop}` (`200`, `barge_in_count: 2`, `stopped`), `/api/voice/wake/status` (`200`, `listening`).
  - `F5-RT-HUMAN-MIC` (`BLK-D2`): permanece `BLOQUEADO` aguardando teste presencial com microfone e alto-falante pelo usuário.
- **Gargalo STT resolvido (`streaming_asr.py`)**: antes `14,91s` (`13,19s` `push_frame` + `1,72s` `end_turn`, `RTF=4.78`) -> depois **`5,06s`** (`3,65s` `push_frame` + `1,41s` `end_turn`, `3` decodificações, `RTF=1.62`). `test_voice_e2e_f10.py` (`3 passed`, `31s`) com deadline original de `12.0s`.
- **Ambiente reiniciado (`task-1113`, `http://0.0.0.0:8000`)**: `HEAD 95d649fea72f8f7603cacb7250cf074224d1e2f2`, `WakeDaemon` ativo (`listening`), SPA servindo `realtime-voice.js` atualizado (`SSE sempre conectado`), modelos configurados preservados (`voice.llm`: `groq` / `openai/gpt-oss-20b`, STT `nemotron` / `base`, TTS `piper:pt_BR-jeff-medium`). Pronto para aceite presencial `BLK-D2`.

## Atualização OROS-VAL-01 — Blocos E, F e G Validados (2026-12-17)

- **Bloco E (Knowledge e Vault)**:
  - `BLK-E1`: `NoteService.delete()` (`archive_entity`) e `DELETE /api/knowledge/native-notes/<uuid>` implementados com `traced_endpoint`; nota temporária `cadde3a7-e1a6-4f40-a806-929a95bc6155` removida via API (`200` -> `404`); ciclo CRUD + conflito `409` + busca + `DELETE` + `404` validado.
  - `BLK-E2`: Library PDF sintético (`VAL01_PDF_TOKEN_7721`) enviado, extraído (`extraction_status: ready`), buscado (`1` hit) e limpo; `/api/vault/{info,tree,graph,garden,books,books/search,git/status,git/log}` retornaram payloads reais (`200`); traces `knowledge` gravados em Atividades; `26` skips PostgreSQL explicados por servidor PG offline (`:5432`).
- **Bloco F (Research, Web e RAG)**:
  - `BLK-F1` (`F7-CHAT-WEB`): `orchestrator.py` remove `web_search` quando `research_sources` já foi preenchido e popula `citations` com URLs de `web_search` (`trace_id: 964ea654d58247b583e69c3255f23d2a`, **`28,59s`** vs `106s`, **`sources_count: 5`**, sem `web_search` duplicado).
  - `BLK-F2` (`F7-RAG-LOCAL`): validado em coleção controlada `val01_rag_tmp/fact.md` (`search_sources`: `1`, `/api/chat`: `sources_count: 1`, resposta `"Zirconium-99."`).
- **Bloco G (Memória e Contexto)**:
  - `BLK-G1`: `GET/POST /api/memory/learnings` e `DELETE /api/memory/learnings/<slug>` conectados ao `backend/memory.py` (`learned-memory.sqlite3` FTS5) e `frontend/js/views/memory.js`; roundtrip API -> Chat (`"A chave é Sapphire-404."`) -> `DELETE` (`200` -> `404`) validado.
  - `BLK-G2`: `_persist_chat_turn` em `views.py` cria e retorna `conversation_id` quando omitido (`cid: 606` no Turno 1 -> Turno 2 recordou `VAL01_CONV_4412`).
- **Bloco D (exceção registrada)**: `BLK-D2` / `F5-RT-HUMAN-MIC` permanece `PENDENTE_ACEITE_PRESENCIAL` por autorização expressa do usuário, com retorno obrigatório antes do encerramento integral F0–F8.

## Reauditoria e Consolidação Residual A–G (2026-12-17)

- **Observabilidade (`tracer.py`, `knowledge_core/api.py`, `views.py`, `vault_bridge.py`)**:
  - `derive_trace_semantics` e `analyze_trace_stages` agora distinguem `document_import`, `data_mutation`, `research`, `configuration`, `autonomous`, `background`, `direct_operation`, `tool_execution` e `conversational`.
  - Não-conversacionais sem `effect_verified`/`evidence` são classificados como `goal_outcome: unverified` (nunca falso `achieved`).
  - Validado ao vivo (`task-1470`): `49543a52` (`knowledge.note_delete`: `intent=data_mutation`, `exec=executed`, `goal=achieved`, `persistence=executed`, `context=not_applicable`, `inference=not_applicable`), `d0a3461b` (`research`: `intent=research`, `goal=unverified`), `61f7a9c2` (`memory.delete_learning` 404: `exec=failed`, `goal=not_achieved`).
  - Reauditoria visual em Chromium headless via CDP (`docs/validation/evidence/atividades_reaudit.png`): `console_errors=0`, badges e estágios renderizados conforme contrato.
- **Persistência SQLite oficial**:
  - Removida dependência obrigatória de `psycopg2` nos módulos de `backend/knowledge_core/`; `26` testes exclusivos de PostgreSQL classificados como `NÃO_APLICÁVEIS`.
  - Todos os `12` critérios SQLite (migrações `v001..v027` + `KnowledgeCore.migrate()` em banco novo/existente, FK, transações/rollback, 6 threads, 4 processos, persistência pós-reabertura, dedup SHA256, FTS5, backup online e `PRAGMA integrity_check == ok`) validados em bancos descartáveis (`ALL_12_SQLITE_CHECKS_OK`).
- **Residuais Bloco E / F / G**:
  - **Bloco E**: importação e extração reais de EPUB, DOCX e PDF digitalizado com **Tesseract OCR real** (`needs_ocr` -> `ready` -> busca `"998877"` -> falha simulada na reextração preservando índice anterior), ciclo completo de Native Notes (`create`, `update`, `409` conflict, tags, wikilinks, backlinks, `DELETE`/arquivamento excluindo da busca/Explore/backlinks) e Vault Bridge + Git em Vault descartável (`BLOCO_E_RESIDUAL_CHECKS_OK`, `VAULT_BRIDGE_BOOKS_GIT_OK`).
  - **Bloco F**: fast-fail em `SearchProvider.search_with_retry` para `error_type == "network"` (`18s -> 73.7ms` em rede/SearXNG indisponível); aviso `low_relevance: true` para consulta inexistente (`zzzxq9911nonexistenttoken7744`); `web_search` mantido quando `research_semantics == ""` (sessão anexada).
  - **Bloco G**: ciclo completo ao vivo de Memória (`POST 201` -> `GET ?q=` com trace `memory.search` -> Chat recupera `Cobalt-8877` em `2423c33c` -> `DELETE 200` `7e6df46a` -> nova conversa `b2eea9a5` confirma não recuperação pós-exclusão).
- **Regressão consolidada (`task-1507`)**: **`226 passed, 26 skipped (PostgreSQL NÃO_APLICÁVEIS), 0 failed` (`1m45s`)**.
- **Pendência preservada**: `BLK-D2` / `F5-RT-HUMAN-MIC` permanece **`PENDENTE_ACEITE_PRESENCIAL`** antes do encerramento integral F0–F8 / avanço para F9–F12.
