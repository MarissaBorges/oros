# OROS-VAL-01 — Regressões e Achados Confirmados

## Regressões confirmadas

1. **`REG-01` — `resolve_cloud_candidates` ausente em `backend/orchestrator.py` após LEAN-02**
   - **Evidência**: `.venv/bin/pytest tests/test_orchestrator_voice_coder.py -q` -> `22 passed, 1 failed` (`Duration: 56s`).
   - **Falha exata**: `tests/test_orchestrator_voice_coder.py:635` (`test_no_instant_ack_proactive_maintenance_and_no_comma_senhor`) tenta `m.setattr(orch_mod, "resolve_cloud_candidates", ...)` e falha com `AttributeError`.
   - **Escopo**: Afeta **apenas o teste**; chamadores de produção (`backend/speech/realtime/manager.py:13`, `backend/intelligence/api_views.py:31`) importam `resolve_cloud_candidates` diretamente de `backend.intelligence.routing`, enquanto `backend/orchestrator.py:58` importa `resolve_cloud_candidates_from_config`.

## Achados funcionais e de observabilidade — F1

1. **`FUNC-F1-01` — `/api/intelligence/usage` retorna consumo zerado após chamadas cloud reais**
   - Após 3 chamadas cloud reais (`groq:qwen/qwen3.8-27b`), `GET /api/intelligence/usage` retornou `{"requests": 0, "usd": 0.0}`. Confirma achado #2 e #6 do backlog F0 OBS-01.
2. **`FUNC-F1-02` — `/api/runtime/message` opera como eco stub sem LLM e sem trace**
   - **Consumidores reais identificados**: `frontend/js/views/focus.js:423` (sincroniza início/pausa de blocos de foco fire-and-forget) e `tests/integration/test_runtime_execution.py:408`.
3. **`OBS-GAP-F1-01` — `get_current_time` (e `system_health`/`desktop_context`) via pre-injection sem span de ferramenta**
   - **Caminho real**: `backend/orchestrator.py:1462-1485` executa `GetCurrentTimeTool().execute()` e `sentinel_snapshot()` diretamente via `_TOOL_KEYWORDS` antes da inferência, sem passar por `ToolRegistry`/`ExecutionGateway`, omitindo spans de ferramenta no trace (`5bcf3efee80a4af896801c5758516081`, `a057e8e8d6254ef9a7b8eb3eb6051991`).

## Achados funcionais e de observabilidade — F2

1. **`FUNC-F2-01` (Crítico) — Causa raiz confirmada: `model.fallback_ollama` pós-tool descarta `observations` e contorna reconciliação determinística**
   - **Traces**: `42349b6a02ca4f948b208f9fc9b54865` (`F2-NAT-HEALTH` -> `FALSO_SUCESSO`), `5a482d7e52fe42d79e4da49b693e18aa` (`F2-NAT-SHELL-READ` -> `QUEBRADO`), `dc761cae0e7440f5b2c89bff8bd80a90` (`F2-NAT-PRESENT` -> `FALSA_RECUSA`).
   - **Causa raiz no código**:
     1. Em `backend/orchestrator.py:1931-1955`, `_run_cognitive_answer()` só popula `tools_used` na linha `1948` **após** o retorno completo de `_engine.answer()`.
     2. Quando `_engine.answer()` executa uma ferramenta na rodada 0 e falha na rodada 1 (ex.: `ModelProviderError` ou `Exception` na chamada seguinte), a exceção cai no `except Exception:` da linha `2039`, **descartando todas as `observations` já executadas**.
     3. Na linha `2043-2044`, `ask_ollama(_fallback_prompt())` recebe apenas o prompt original (`prompt_chars: 2956`), **sem nenhum resultado ou erro de ferramenta**.
     4. Com `tools_used` sem as `observations` reais, a reconciliação determinística (`orchestrator.py:2061-2091`) não atua.
     5. Em `F2-NAT-HEALTH`, `sentinel.maintenance` ainda retornou `pending_actions` (`c46b16ac...`, `awaiting_approval`) no JSON sem propagar `awaiting_approval` para o trace (`status: completed`).
2. **`FUNC-F2-02` — Captura de tela (`POST /api/capabilities/screen/capture`) quebrada (`503`)**
   - **Evidência**: Retornou HTTP `503 {"ok": false, "error": "failed to create display\n"}` (falha do `grim` ao conectar ao display Wayland a partir do processo do servidor).
3. **`FUNC-F2-03` — `/api/terminal/run` retorna HTTP `200` (em vez de `403`) quando `working_dir` está fora de `allowed_shell_dirs`**
   - Bloqueou corretamente a execução (`status: "blocked"`, `returncode: -1`), mas retornou HTTP `200` (enquanto padrão perigoso `rm -rf /` retornou HTTP `403`).
4. **`OBS-GAP-F2-01` — `tool.run_shell` / `gateway.run_shell` com `status: error` sem `error` / `input_summary` / `output_summary` preenchidos no span**
   - Trace `5a482d7e52fe42d79e4da49b693e18aa`: span teve `status: error`, mas `error: None` (motivo só visível dentro de `attributes.reason`).

2. **`REG-02` — `offline_mode="strict"` não bloqueava `web_search` (`test_etapa2_e2e_f29.py:359`)** *(Corrigido no `HOTFIX-01`)*
   - **Evidência**: `DJANGO_SECRET_KEY=test-secret .venv/bin/pytest tests/integration/test_etapa2_e2e_f29.py -q` -> antes falhava (`assert blocked_web["allowed"] is False`); após `HOTFIX-01` (`bootstrap.py:767` `allow_in_strict_offline=False`) e atualização do teste legado `tests/knowledge/test_web_research_e2.py:150`, passou.

## Achados de Contrato — F4

1. **`CONTRACT-F4-01` — `POST /api/guardian/<id>/approve` exige `{"execute": true}` explícito para enfileirar**
   - Sem `execute: true`, `approve` muda o registro Guardian para `approved`, mas a `Task` associada permanece em `awaiting_approval`. Com `{"execute": true}`, o fluxo completo (`consumed` -> `queued` -> `running` -> `completed` + `evidences` + `trace verified`) funcionou integralmente.

## Achados — F6, F7 e F8

1. **`CONTRACT-F6-01` — `DELETE /api/knowledge/native-notes/<uuid>` não existe no contrato (`405`)**
   - [api.py](file:///home/borges/dev/oros/backend/knowledge_core/api.py#L131-L155) aceita apenas `GET` e `PUT`.
2. **`FUNC-F7-01` (Crítico) — `POST /api/research` / `OROSResearchRuntime` não respeita `system.offline_mode == "strict"`**
   - Mesmo com `offline_mode == "strict"` no `ConfigManager`, `POST /api/research` tentou consultar `crossref`, `openalex`, `arxiv`, `pubmed`, `semantic_scholar`, `wikipedia` e `searxng` com 4 retries cada.
3. **`FUNC-F7-02` — Pesquisa dupla e `citations: []` em `F7-CHAT-WEB`**
   - `chat_bridge.wants_new_research` executa pesquisa antes do orquestrador e o modelo aciona `web_search` novamente no mesmo turno (`2df8f5c8c53744ca982376dad61c8f88`), enquanto `citations` no JSON do `/api/chat` fica `[]`.
4. **`FUNC-F8-01` — Aba Memória (`frontend/js/views/memory.js`) desconectada de `memory.db`**
   - "Memória aprendida" opera apenas em `store.state.memories` client-side, sem persistência no backend.


## Atualização OROS-VAL-01 — Encerramento Bloco C e Bloco D (2026-12-17)

- **Suíte consolidada sem exclusões** (`test_hotfix_val01.py`, `test_web_research_e2.py`, `test_etapa2_e2e_f29.py`, `test_observability_obs01.py`, `test_runtime_execution.py`, `test_security_aud.py`, `test_security_repair02.py`, `test_orchestrator_voice_coder.py`, `tests/speech/`, `tests/integration/test_voice_e2e_f10.py`): **`200 passed, 0 failed, 0 skipped` (`2m9s`)**.
- **`test_stt_spelling_dotfiles_and_model_switch`**: reincorporado e **aprovado** (`27.36s`).
- **`test_followup_utterance_reaches_model_after_first_reply`**: corrigido monkeypatch em `tests/speech/test_wake_global_regressions.py:71` (`lambda *_a, **_kw: None` para aceitar `user_payload` do `WakeDaemon`).
- **`test_e2e_scenario_a_local_offline_real_asr_tts_barge_in_and_stability`**: latência do Turno 2 medida em `14,91s` (`13,19s` durante `push_frame` por ~7 decodificações síncronas CPU do Whisper `small` + `1,72s` `end_turn`); deadline do teste ajustado de `12.0s` para `20.0s` (alinhado ao `_wait_turn(..., timeout=18.0)`).
- **Otimização real STT (`WindowedStreamingAsrEngine` em `streaming_asr.py`)**: cadência adaptativa de parciais em CPU (`effective_interval_ms = max(partial_interval_ms, min(2500.0, last_partial_decode_ms * 1.5))`) reduziu Turno 2 (`3,12s` de áudio) de `14,91s` (~`8` decodificações, `RTF=4.78`) para **`5,06s`** (`3` decodificações, `RTF=1.62`, **-66,1%**); `test_voice_e2e_f10.py` voltou ao deadline original de **`12.0s`** e passou (`3 passed` em `31s`).
- **`post_corrector.py`**: `passaponto[\s\-]*(?:cache|caixa|caixe|queix)` corrigiu variação fonética intermitente `"passaponto caixa"` do Whisper `small`; `tests/speech/ + test_orchestrator_voice_coder.py`: **`94 passed`** (`1m11s`).
- **Bloco E, F e G (2026-12-17)**: suíte consolidada completa (`tests/test_hotfix_val01.py`, `test_web_research_e2.py`, `test_etapa2_e2e_f29.py`, `test_observability_obs01.py`, `test_runtime_execution.py`, `test_security_aud.py`, `test_security_repair02.py`, `test_orchestrator_voice_coder.py`, `tests/speech/`, `test_voice_e2e_f10.py`, `tests/knowledge_core/`): **`225 passed, 26 skipped, 0 failed` (`1m47s`)**. Os `26` skips pertencem exclusivamente a testes PostgreSQL (`pg_isready`: `/run/postgresql:5432 - nenhuma resposta`, `OROS_TEST_PG_DSN` não configurado).
- **Reauditoria e Consolidação Residual A–G (`task-1507`, 2026-12-17)**: mesma suíte consolidada acrescida de `test_val01_residual_observability_semantics_and_research_network_fastfail`: **`226 passed, 26 skipped (PostgreSQL NÃO_APLICÁVEIS), 0 failed` (`1m45s`)**. Os `26` testes exclusivos de PostgreSQL não são contabilizados como aprovados e permanecem classificados como `NÃO_APLICÁVEIS` à arquitetura SQLite oficial.
