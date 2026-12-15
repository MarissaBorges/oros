# Backlog técnico OKE

Estados permitidos: `pending → in_progress → review → completed`, além de `blocked` e `cancelled`. Evidência significa comando, artefato ou teste efetivamente executado. Uma fase só fecha após implementação, integração, testes e evidência. F1 depende da F0; as fases seguintes seguem a ordem do [mapa](DEPENDENCY_MAP.md).

## F0 — Bootstrap (10 tarefas)

| ID / estado | Objetivo e descrição técnica | Dependência; arquivos | Aceite, teste e evidência |
| --- | --- | --- | --- |
| OKE-ARCH-001 `completed` | Auditar Knowledge, notas, vault e dados | Nenhuma; `backend/knowledge/`, `backend/vault.py`, `backend/vault_bridge.py` | Inventário e duplicações em `EXISTING_MODULES.md`; 53 testes focados aprovados em `ARCHITECTURE_AUDIT.md` |
| OKE-ARCH-002 `completed` | Auditar Projects e Research, serviços, APIs e fontes | Nenhuma; `backend/orchestrator.py`, `backend/research_runtime/`, `backend/views.py` | Scanner, runtime, fallback e lacunas documentados em `EXISTING_MODULES.md`; teste Projects incluído nos 53 |
| OKE-ARCH-003 `completed` | Auditar Library e arquivos | Nenhuma; `backend/vault_bridge.py`, `frontend/js/views/knowledge.js` | Catálogo de livros separado de pipeline documental em `EXISTING_MODULES.md`; Vault Bridge incluído nos 53 testes |
| OKE-ARCH-004 `completed` | Verificar Obsidian, Markdown, links e garantias de escrita | OKE-ARCH-001; `backend/vault.py`, `backend/vault_bridge.py`, `backend/knowledge/vault_manager.py` | Dois caminhos de escrita e risco de conflito em `ARCHITECTURE_AUDIT.md`; testes de vault/grafo incluídos nos 53 |
| OKE-ARCH-005 `completed` | Mapear banco, ORM, tabelas e migrações | Nenhuma; `backend/settings.py`, `backend/infrastructure/persistence/`, `data/database/oros.sqlite3` somente metadados | 26 versões e 71 tabelas observadas; ausência de ORM de domínio e plano de migração em `DATA_MIGRATION_AUDIT.md` |
| OKE-ARCH-006 `completed` | Mapear busca, embeddings, RAG e proveniência | OKE-ARCH-001/002; `backend/knowledge/retrieval/`, `backend/research_runtime/` | BM25, semântica opcional, Qdrant e fallback hash distinguidos em `ARCHITECTURE_AUDIT.md`; 115 testes focados aprovados |
| OKE-ARCH-007 `completed` | Mapear interface, navegação e componentes reusáveis | Nenhuma; `frontend/js/main.js`, `frontend/js/views/`, `frontend/index.html` | Rotas, grafo e seed identificados em `DEPENDENCY_MAP.md`; 3 testes Node aprovados |
| OKE-ARCH-008 `completed` | Identificar reuso, duplicações e conflitos | OKE-ARCH-001–007; `backend/vault.py`, `backend/vault_bridge.py`, `backend/research.py`, `backend/research_runtime/` | Riscos e decisões explícitos em `ARCHITECTURE_AUDIT.md` e `IMPLEMENTATION_DECISIONS.md`; revisão cruzada dos caminhos |
| OKE-ARCH-009 `completed` | Produzir arquitetura e contratos alvo | OKE-ARCH-001–008; `ARCHITECTURE.md`, `API_CONTRACTS.md`, `IMPLEMENTATION_DECISIONS.md` | Camadas, identidade, relações, exclusão e proveniência definidos; validação por revisão documental; nenhum contrato alegado como implementado |
| OKE-ARCH-010 `completed` | Criar backlog e linha de base de testes | OKE-ARCH-001–009; `TASKS.md`, `ARCHITECTURE_AUDIT.md` | IDs permanentes, dependências, aceite e evidência; execução: 53 e 115 testes Python, 3 Node, resultados no audit |

## F1–F7 — Tarefas de implementação

| ID / estado | Objetivo e descrição técnica | Dependência; arquivos alvo | Aceite, testes e evidência exigida |
| --- | --- | --- | --- |
| OKE-CORE-001 `completed` | Adaptador PostgreSQL, migrações versionadas e ensaio sem alterar a fonte SQLite | F0; `backend/knowledge_core/`, `backend/app/`, `pyproject.toml`, `uv.lock` | Backup/restauração das duas bases, backfill somente leitura e reversão v2 verificados; [evidência](F1_VALIDATION.md) |
| OKE-CORE-002 `completed` | Registrar identidades, tipos, tags, versões, relações e exclusão controlada | OKE-CORE-001; `backend/knowledge_core/`, `tests/knowledge_core/` | 10 testes PostgreSQL passaram: concorrência, ida/volta, FK, tombstone, tipos e versões; [evidência](F1_VALIDATION.md) |
| OKE-KNOW-001 `in_progress` | Notas nativas Markdown, links, backlinks e histórico; integrar vault com detecção de alterações e conflito | OKE-CORE-002; `backend/knowledge_core/notes.py`, `vault_index.py`, `vault_write.py`, `vault_monitor.py`, `vault_attachments.py`, `vault_recovery.py`, UI Knowledge | 43 testes Core passaram; monitor, anexos, crash e reconciliação testados. Inspeção visual pendente; ausência de CAS externo permanece limite. Código local ainda sem commit por sobreposição externa; [evidência](F2_FINAL_VALIDATION.md) |
| OKE-LIB-001 `in_progress` | Importar e deduplicar PDF/EPUB/DOCX, extrair texto/OCR e páginas, visualizar e vincular documentos | OKE-CORE-002; `backend/knowledge_core/library.py`, UI Library | OCR real por/eng, misto, vazio, corrompido/protegido e preservação na reextração verificados; página e metadados confirmados. Inspeção visual pendente; [evidência](F2_FINAL_VALIDATION.md) |
| OKE-STUDY-001 `pending` | Cursos independentes, módulos, aulas, anexos e progresso do conteúdo | OKE-CORE-002 e F2 para anexos; novo serviço Study | STD-001, STD-003; testes de reutilização e progresso entre trilhas |
| OKE-STUDY-002 `pending` | Trilhas, planos, exercícios, sessões e competências, com progresso separado de domínio | OKE-STUDY-001; Study API/UI | STD-002, STD-004–010; testes de ordenação, pré-requisito, arquivo, sessão e domínio; funciona sem IA |
| OKE-PROJ-001 `pending` | Persistir identidade de projeto e relacionar tarefas, entregas, conhecimento e estudos | OKE-CORE-002, Study; scanner `backend/orchestrator.py`, novo serviço Projects | Projeto reúne módulos sem duplicar originais; testes de contrato e reuso |
| OKE-RES-001 `pending` | Investigações, fontes e descobertas reutilizáveis com rastreabilidade | OKE-CORE-002, Library; `backend/research_runtime/`, novo serviço Research | Fonte compartilhada entre pesquisas e projetos; testes de origem, versão e relações |
| OKE-AI-001 `pending` | Indexação incremental pgvector + lexical, recuperação híbrida e citações verificáveis | F2–F4; `backend/knowledge/retrieval/`, `backend/research_runtime/`, novo índice | Pergunta RAG exemplo encontra notas/documentos/cursos com origem; testes de permissão, falha, reindexação e ausência honesta |
| OKE-UI-001 `pending` | Navegação integrada, Study, Library, estados de sync e Knowledge Graph | F2–F5; `frontend/js/`, CSS, rotas Django | Registros originais abrem pelo grafo; Study sem graph; inspeção visual e testes de navegação |
| OKE-TEST-001 `pending` | Estabilizar, medir e provar aceites F1–F6 | F1–F6; `tests/`, docs de operação | Migração, recuperação, offline, desempenho, backup/restauração e regressão aprovados; relatório de evidências F7 |

**Próxima ação:** concluir os aceites pendentes de OKE-KNOW-001 e OKE-LIB-001, incluindo integração visual e regressão, antes de fechar F2 ou iniciar F3.
