# Migração do Knowledge Core para SQLite — concluída

> **Diretriz oficial (OROS-VAL-01, 2026-12-17):** O **SQLite é o banco operacional oficial e único exigido** na arquitetura atual do OROS. O suporte a PostgreSQL é **NÃO_APLICÁVEL** na arquitetura operacional corrente: nenhum fluxo ativo depende de PostgreSQL, os módulos de `backend/knowledge_core/` foram desacoplados de `import psycopg2` obrigatório (usando `Json`/`RealDictCursor` via `connection.py`), e os `26` testes exclusivos de PostgreSQL em `tests/knowledge_core/` ficam classificados como **`NÃO_APLICÁVEIS`** (não contabilizados como aprovados).

**Estado: `completed`**. A migração foi concluída em 2026-12-16. O Knowledge Core (entidades, notas, vaults, biblioteca, relacionamentos) usa SQLite como banco padrão, compartilhando a persistência local com os demais serviços.

## Decisão arquitetural

O PostgreSQL foi mantido como **dependência opcional** (`pip install 'oros[postgres]'`). A arquitetura final é:

- **SQLite principal** (`data/database/oros.sqlite3`): todos os dados estruturados — identidades (oke_entities, oke_relations, oke_tags, oke_entity_types, oke_entity_versions), notas nativas (oke_notes, oke_note_links, oke_note_revisions), vaults (oke_vaults, oke_vault_files, oke_vault_write_history, oke_vault_attachment_refs), documentos (oke_documents, oke_document_sections).
- **Índice vetorial separado** (Qdrant, opcional): embeddings derivados dos dados acima, sem acoplamento transacional.
- **PostgreSQL (opcional)**: disponível via `OROS_KNOWLEDGE_DATABASE_URL` para quem precisar de concorrência pesada ou replicação; o código continua compatível.

## Mudanças realizadas

1. **`pyproject.toml`**: `psycopg2-binary` movido para `optional-dependencies.postgres`.
2. **`backend/knowledge_core/connection.py`**: `psycopg2` importado condicionalmente; erro claro se DSN PostgreSQL for usado sem a dependência.
3. **`backend/knowledge_core/migrations.py`**: `apply_migrations`/`rollback_type_registry` exigem `psycopg2` explícito.
4. **`backend/knowledge_core/api.py`**: erro 503 genérico para ambos os drivers; mensagem de indisponibilidade do Core atualizada.
5. **`backend/app/bootstrap.py`**: usa `sqlite:///{resolved_db}` por padrão para o Knowledge Core (mesmo arquivo do banco principal).

## Validação

- Todos os testes `tests/knowledge_core/test_sqlite_core.py` passam (8/8).
- Testes de vault write (`tests/knowledge_core/test_vault_write.py`) passam (10/10) — concorrência, recuperação de crash, conflitos preservados.
- API de bridge do vault (`tests/integration/test_vault_bridge_api.py`) passa (4/4).
- Testes de concorrência e admissão LLM/Whisper (`tests/performance/test_concurrency_e2.py`) passam (3/3).
- Bootstrap da aplicação cria e migra o Knowledge Core no SQLite principal sem configuração extra.

## Como usar PostgreSQL (opcional)

```bash
pip install 'oros[postgres]'
export OROS_KNOWLEDGE_DATABASE_URL="postgresql://user:pass@host/dbname"
```

O bootstrap aplica as migrações `oke` automaticamente. Sem a variável, o padrão é SQLite no mesmo arquivo do banco principal.
