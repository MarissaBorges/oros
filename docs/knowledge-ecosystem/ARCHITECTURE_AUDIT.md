# F0 — Auditoria da arquitetura

Data: 2026-12-14. Base: `main` após os commits locais de organização; auditoria do código e leitura de metadados do banco em modo somente leitura. Não foi executada migração.

## Resultado por camada

| Camada | Implementação observada | Lacuna para OKE |
| --- | --- | --- |
| Interface | SPA vanilla JS; rotas Knowledge, Projects e Research em `frontend/js/main.js:15-17,42-44`; navegação em `frontend/index.html:99-106` | Study e Library independentes não existem; estados de indexação e relações transversais faltam |
| Aplicação | Django com views diretas em `backend/urls.py:69-100,127`; serviços modulares de Knowledge e Research coexistem com `views.py` legado | Definir contratos de módulo e evitar acesso direto da UI ao banco |
| Conhecimento | `VaultBridgeService` lê Markdown, links, frontmatter e backlinks (`backend/vault_bridge.py:266-428,501-531`); `Vault` produz grafo de wikilinks (`backend/vault.py:171-196`) | Identidade global, notas nativas, relações tipadas e sincronização segura não existem |
| Persistência | `SQLiteDatabase` com WAL/FK e runner próprio (`backend/infrastructure/persistence/database.py:25-111`); Django não configura `DATABASES` (`backend/settings.py:1-18`) | PostgreSQL como fonte estruturada e pgvector requerem nova camada e migração controlada |
| Recuperação | `KnowledgeRetriever` lê checkpoints e vault (`backend/knowledge/retrieval/retriever.py:98-173`); Research usa BM25 + semântica opcional (`backend/research_runtime/hybrid_retriever.py:56-163`) e Qdrant opcional (`knowledge_memory.py:40-120`) | Índice transversal, proveniência uniforme, permissões e pgvector não existem |

## Riscos observados

1. Há dois caminhos de escrita no vault: `backend/vault_bridge.py:534-557` faz substituição atômica, enquanto `backend/knowledge/vault_manager.py:119-212` registra hash e histórico. Unificar o contrato de escrita antes de sincronização bidirecional; não presumir que toda edição tenha histórico.
2. O índice do Vault Bridge percorre o vault e mantém cache por 8 segundos (`backend/vault_bridge.py:332-428`); isso não demonstra watcher, atualização incremental durável ou resolução de conflitos externos.
3. `backend/vault.py:171-196` liga wikilinks por nome, com primeiro candidato e limites de 3.000 nós/10.000 arestas. Reutilizar a visualização, mas resolver identidade e ambiguidade no Core.
4. `backend/research_runtime/knowledge_memory.py:86-140` usa vetor por hash como fallback; isso não equivale a embedding semântico. `SemanticRanker` é opcional e recai em pontuação neutra quando indisponível (`hybrid_retriever.py:56-110`).
5. `frontend/js/store.js:182-401` contém projetos e relatórios seed; `frontend/js/views/projects.js:17-50` substitui o seed por snapshot do servidor quando disponível. Não tomar dados seed como persistência de domínio.
6. `backend/views.py:644-727` possui fallback de pesquisa legado. Uma consulta transversal deverá registrar qual fonte foi realmente recuperada; não inferir leitura de arquivos apenas da existência do vault.

## Linha de base verificada

- `.venv/bin/pytest tests/knowledge tests/integration/test_knowledge_phase18.py tests/integration/test_vault_bridge_api.py tests/test_vault.py tests/test_vault_graph.py tests/test_api.py::test_projects_endpoint -q`: **53 passed**, exit 0.
- `.venv/bin/pytest tests/knowledge tests/voice_manager tests/intelligence tests/spector/google_places tests/spector/test_business_e2e.py tests/spector/test_spector_free_providers.py tests/integration/test_frontend_v2_official.py -q`: **115 passed**, exit 0.
- `node --test tests/frontend/*.mjs`: **3 passed**, exit 0. `tests/spector` integral foi interrompido após pouca saída; não há alegação de aprovação da suíte completa.
- `.venv/bin/python backend/manage.py check`: **0 issues**, exit 0.
- Aviso não bloqueante nos testes Python: `urllib3` informa ausência de `PySocks` opcional.

Os testes provam os caminhos exercitados em ambiente local; não provam sincronização externa, PostgreSQL, OCR, RAG transversal ou restauração de backup.
