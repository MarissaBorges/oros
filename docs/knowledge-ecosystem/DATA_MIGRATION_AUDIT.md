# Auditoria de dados e migração

## Estado observado

- O bootstrap usa `data/database/oros.sqlite3` por padrão (`backend/app/bootstrap.py:123,444-462`) e `MigrationRunner` próprio (`backend/infrastructure/persistence/database.py:69-111`). São 26 migrações registradas em `backend/infrastructure/persistence/migrations/__init__.py`.
- Leitura **somente de metadados** de `data/database/oros.sqlite3` em 2026-12-14: arquivo de 12.926.976 bytes, 71 tabelas e versões 1–26 aplicadas. Não foram lidos valores de linhas do usuário.
- Tabelas pertinentes existentes: `knowledge_sessions`, `knowledge_checkpoints`, `vault_edit_history`, `spector_research_run`, `spector_research_job`, `spector_research_claim`. Não há tabelas de notas nativas, cursos, trilhas, planos, documentos indexados ou registro global de entidades.
- `backend/settings.py:1-18` não configura `DATABASES`; não há ORM Django operacional para esses domínios. `data/chat-history.sqlite3` também existe e é usado por `backend/views.py:1219-1277` para conversas.
- Originais do vault permanecem em arquivos. `backend/vault_bridge.py:332-428` constrói índice em memória e `backend/knowledge/session_files.py` persiste checkpoints Markdown. Qdrant é opcional para memória Research; pgvector não está configurado.

## Sequência de migração proposta, sem execução nesta fase

1. Congelar inventário de tabelas, versões, contagens por domínio e hashes de arquivos; obter backup consistente dos dois SQLite e snapshot do vault. Testar restauração em ambiente isolado.
2. Adicionar adaptador PostgreSQL e migrações versionadas, reversíveis quando possível. Criar apenas entidades compartilhadas justificadas por F1 e preservar IDs legados como chaves de origem.
3. Migrar dados estruturados em lotes idempotentes com mapeamento `origin_system + origin_key → entity_id`; não copiar conteúdo integral de arquivos para `entities`.
4. Construir índice lexical e pgvector a partir de documentos verificáveis; índices derivados podem ser recriados. Cada chunk mantém origem, versão/hash e página quando conhecida.
5. Fazer leitura paralela comparativa, reconciliar contagens, FKs, hashes e consultas críticas; ensaiar rollback antes de mudar a fonte de escrita.
6. Cortar gravação para PostgreSQL em janela controlada. Manter SQLite legado legível até validação e prazo de retenção definido; reverter com backup se integridade falhar.

**Bloqueio F1:** especificar conexão PostgreSQL local, política de backup/restauração, catálogo de tabelas a migrar e teste de upgrade sobre cópia real anonimizada. Nenhuma migração destrutiva está autorizada por esta auditoria.
