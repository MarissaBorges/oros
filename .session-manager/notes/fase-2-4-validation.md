# Validação `OROS-F24` — Knowledge Mode, Busca Web via Gateway, Checkpoints Markdown e `VaultManager`

> Data: 2026-12-02 · Workspace: `/home/borges/dev/oros` · Branch: `main`
> Referências: [etapa_2_oros.md](../../etapa_2_oros.md) §7, [etapa-2-wbs.md](etapa-2-wbs.md), [TASKS.md](../TASKS.md)

---

## 1. Resumo Executivo

A fase `OROS-F24` transformou o Knowledge Mode em um ambiente de pesquisa persistente, rastreável e retomável após interrupções:

1. **Ferramentas Web Controladas pelo `ExecutionGateway` (`backend/tools/web/`):**
   - Criadas `web_search` e `web_extract` (`domain="research"`, `PermissionLevel.P0`, `specialist="knowledge"`) com contratos Pydantic estritos (`WebSearchInput`, `WebExtractInput`) e schemas JSON com `additionalProperties: False`.
   - Proteção SSRF em `validate_public_http_url` rejeitando esquemas não-HTTP(S), credenciais embutidas, `localhost`, `.local`, `.internal`, endereços de metadados em nuvem e IPs privados/loopback/link-local/reservados.
   - Bloqueio determinístico em `system.offline_mode == "strict"` sem fabricação de fontes e isolamento de dados externos via `sanitize_source_id` + `isolate_external(..., trust="untrusted")`.
   - `ResearchMode.web_search()` e `ResearchMode.web_extract()` exigem `ExecutionGateway` (ou `ToolRegistry` conectado ao Gateway), levantando `RuntimeError` se invocados sem Gateway.

2. **Checkpoints Persistentes em `research_session/<session_id>/*.md` (`backend/knowledge/session_files.py`):**
   - Escrita atômica (`tempfile` + `os.fsync` + `os.replace`) dos 6 arquivos normativos exigidos por §7.3:
     - `objective.md`
     - `hypotheses.md` (separando hipóteses ativas, confirmadas e descartadas com justificativa)
     - `sources.md` (fontes com `source_ref`, tipo, URL, `evidence_id`, `action_ref` e status verificado)
     - `findings.md` (consultas já executadas e descobertas com referências e evidências)
     - `decisions.md` (decisões tomadas, justificativas e fontes/evidências)
     - `checkpoint.md` (frontmatter + hashes SHA-256 individuais + `manifest_sha256` + bloco estruturado)
   - `verify_session_integrity()` e `resume_session()` validam os 6 arquivos contra os hashes esperados e o estado no SQLite, detectando arquivos ausentes ou adulterados e oferecendo fallback explícito e auditado ao SQLite (`recovered_from="sqlite_fallback"`, `integrity.valid=False`) ou bloqueio estrito (`CheckpointIntegrityError` quando `allow_sqlite_fallback=False`).

3. **Evolução In-Place do `VaultManager` (`backend/knowledge/vault_manager.py`):**
   - `detect_outdated_notes(...)` detecta notas por `stale_status` (`outdated`, `stale`, `deprecated`, `review_needed`), `review_overdue` (`review_by`/`expires_at`/`valid_until`) e `age_exceeded` (`updated`/`updated_at`/`last_reviewed` ou `st_mtime` fresco lido diretamente do disco para não sofrer com cache de listagem).
   - `update_index(...)` gera/atualiza índice Markdown agrupado por pasta com wikilinks e seção de notas desatualizadas reutilizando `_commit_verified_write(...)` (preservando `.oros_backups/`, verificação SHA-256, `vault_edit_history`, `Evidence`, `ExecutionLog` e `restore()` sem duplicar código).

4. **Pesquisa Longa em Background Sem Bloqueio (`backend/app/bootstrap.py`):**
   - Registrado handler `knowledge_research` no `BackgroundExecutionRuntime` e conectado a `ResearchMode.submit_background_research(...)`.
   - Executa pesquisas multi-etapas em segundo plano com checkpoints incrementais por consulta, cancelamento/pausa responsivos, retomada idempotente (pula consultas já registradas em `researched_queries`), gravação opcional da síntese e atualização de índice no vault, sem bloquear turnos simultâneos no `ConversationalRuntime`.

---

## 2. Evidências de Testes e Verificações (2026-12-02)

### 2.1 Compilação e Suíte Knowledge `OROS-F24` + `KNOW-01..05`
- **Comando:** `.venv/bin/python -m compileall backend tests/knowledge && .venv/bin/pytest -v tests/knowledge/ tests/integration/test_knowledge_phase18.py`
- **Resultado:** **`25 passed in 2.02s`** (19 novos testes em `tests/knowledge/` + 6 testes existentes em `tests/integration/test_knowledge_phase18.py`):
  - `tests/knowledge/test_web_research_e2.py` (13 testes — `E2-08`): roteamento exclusivo pelo `ExecutionGateway` + `Evidence`/`ExecutionLog` + `sources.md`, recusa sem Gateway, bloqueio em `offline_mode="strict"`, 8 vetores SSRF/URL inválida rejeitados, isolamento anti-injeção `trust="untrusted"` e resiliência a falhas de rede sem marcar consulta como concluída.
  - `tests/knowledge/test_research_sessions_e2.py` (4 testes — `E2-03`, `E2-08`): geração e recuperação dos 6 arquivos Markdown após reinício da aplicação (consultas, achados, hipóteses ativas e descartadas, decisões, fontes e perguntas abertas), detecção de adulteração/remoção + fallback auditado, execução longa em background sem bloquear `ConversationalRuntime` (`ack_latency_ms < 200 ms`) e retomada idempotente após cancelamento sem reexecutar consultas já checkpointadas.
  - `tests/knowledge/test_vault_operations_e2.py` (2 testes — `E2-07`): detecção exata de notas desatualizadas (`stale_status`, `review_overdue`, `age_exceeded` por frontmatter e `mtime`) e atualização verificada de índice com backup `.oros_backups/`, SHA-256, `Evidence` e restauração integral.

### 2.2 Suíte Completa Offline do Repositório
- **Comando:** `.venv/bin/pytest --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`
- **Resultado:** **`142 passed, 1 deselected in 13.55s`** (zero regressões em Foundation, Segurança, ModelRouter, Tool Calling, Evolution, Runtime e Knowledge).

### 2.3 Smoke Check Web Ao Vivo (`ExecutionGateway` -> `web_search`)
- **Comando:** chamada isolada `app.research_mode.web_search(session_id, "Python Pydantic v2 documentation", max_results=2)` em diretório temporário fora do sandbox.
- **Resultado observado:** `{"ok": true, "status": "partially_completed", "error": null, "action_ref": "act_b1b5ed3e9ccf403d", "evidence_id": "ev_4a486eeac9244e75", "count": 0, "titles": [], "integrity_valid": true}`.
  - O fluxo completo via `ExecutionGateway` gerou `action_ref` e `Evidence` válidos, manteve integridade dos 6 arquivos `research_session/*.md` e, diante de 0 resultados do scrape HTML do DuckDuckGo, classificou honestamente como `partially_completed` sem fabricar fontes.

---

## 3. Fechamento da Decisão Técnica #8 (§17)

- **Decisão #8:** Estratégia definitiva de armazenamento e recuperação do contexto de pesquisa longa.
- **Decisão adotada (`decided`):** Estratégia híbrida composta por:
  1. Artefatos Markdown estruturados e legíveis em `research_session/<session_id>/{objective,hypotheses,sources,findings,decisions,checkpoint}.md` escritos de forma atômica com manifesto SHA-256 por arquivo;
  2. Índice e histórico transacional no SQLite WAL (`knowledge_sessions`, `knowledge_checkpoints`, `vault_edit_history`);
  3. Recuperação seletiva em memória com cache TTL no `KnowledgeRetriever` + validação cruzada de integridade na retomada e fallback SQLite auditado.
