# F1 — Evidências de validação (2026-12-14)

- PostgreSQL 18.7 foi iniciado em cluster isolado `/tmp/oros-oke-pg-f1`, banco `oros_oke_f1`; nenhum banco operacional do OROS foi alterado.
- Migrações transacionais `oke` v1 (identidade/relação/tags/versões) e v2 (catálogo de tipos) aplicadas; repetição idempotente e reversão/reaplicação de v2 passaram.
- `OROS_TEST_PG_DSN=... .venv/bin/pytest tests/knowledge_core -q`: **10 passed**. Cobre identidade concorrente, unicidade por origem, tipos, versões, relações dirigidas/simétricas, tags, tombstone, FK, backfill e injeção no bootstrap.
- `.venv/bin/pytest tests/knowledge tests/integration/test_knowledge_phase18.py tests/integration/test_vault_bridge_api.py tests/test_vault.py tests/test_vault_graph.py tests/test_api.py::test_projects_endpoint -q`: **53 passed**.
- Backup e restauração em diretórios temporários: `data/database/oros.sqlite3` passou integridade e comparação de 70 tabelas de usuário/7.723 linhas; `data/chat-history.sqlite3`, 5 tabelas/241 linhas. Arquivos originais permaneceram no lugar. A base principal tem 71 tabelas contando tabela interna SQLite.
- Backfill de identidades da base real em modo somente leitura para o banco isolado retornou `research_session=0`, `research_checkpoint=0`; não copiou corpos ou conteúdo pessoal.
- `pgvector` não está instalado. Isso bloqueia F5 semântica, não os contratos estruturados F1. O OROS operacional continua usando SQLite legado até migração por domínio e corte controlado.

Comandos de reprodução: iniciar PostgreSQL local de teste, criar banco `oros_oke_f1`, definir `OROS_TEST_PG_DSN` apontando exclusivamente a ele e executar `tests/knowledge_core`. Para ativar o Core na aplicação, definir `OROS_KNOWLEDGE_DATABASE_URL` para um PostgreSQL local preparado; o bootstrap aplica apenas as migrações `oke` e mantém os demais serviços legados.
