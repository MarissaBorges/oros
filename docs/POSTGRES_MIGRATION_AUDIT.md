# Migração de toda a persistência OROS para PostgreSQL — auditoria inicial

Estado: `in_progress`. Inventário observado em 2026-12-15. Nenhum domínio legado teve a fonte de escrita alterada.

## Fontes de dados ativas

| Fonte | Tabelas | Linhas observadas | Consumidores principais |
| --- | ---: | ---: | --- |
| `data/database/oros.sqlite3` | 70 | 8.186 | `SQLiteDatabase`, repositórios base, Spector, Intelligence, aprovações |
| `data/chat-history.sqlite3` | 5 | 343 | `backend/views.py`, `wake_daemon.py`, Research, voz remota |
| `data/guardian.sqlite3` | 1 | 119 | `backend/guardian.py` |
| `data/learned-memory.sqlite3` | 7, incluindo FTS | 3 | `backend/memory.py` |
| PostgreSQL `oros_knowledge` | migrações OKE 1–6 | banco novo | Knowledge Core, Notes, Vault, Library |

Os números são um retrato, não uma contagem de corte. Outros bancos SQLite opcionais podem ser criados por provedores locais, como o índice CNPJ de `backend/spector/providers/cnpj_local.py`.

## Bloqueios técnicos para o corte

- `backend/app/bootstrap.py` sempre cria `SQLiteDatabase` e `create_sqlite_repositories`; Spector e Intelligence recebem essas conexões. Alterar somente `OROS_KNOWLEDGE_DATABASE_URL` não migra esses serviços.
- As migrações legadas usam `PRAGMA`, triggers SQLite e sintaxe como `INSERT OR REPLACE`; precisam de esquemas PostgreSQL e equivalência das restrições antes de copiar dados.
- Chat, Guardian e memória abrem SQLite diretamente. A memória usa FTS virtual; sua busca precisa de implementação PostgreSQL equivalente.
- Chaves de API e credenciais estão no banco principal. Cópias de ensaio devem permanecer locais, privadas e fora do Git.
- O workspace contém mudanças simultâneas nos módulos afetados. Qualquer corte requer conciliação dessas alterações e regressão dos fluxos ativos.

## Cópia de segurança e sequência de execução

Snapshot online e `PRAGMA integrity_check=ok` dos quatro bancos em `data/backups/postgres-migration-20261215T194919Z/`; `manifest.json` registra hashes SHA-256. O diretório é ignorado pelo Git. Antes do corte, criar novo snapshot e testar restauração e contagem atualizada.

1. Criar adaptador PostgreSQL e migrações versionadas para o banco principal, preservando contratos dos repositórios. Testar consultas, transações, locks, constraints e triggers por domínio.
2. Copiar dados por domínio para banco de ensaio local; reconciliar contagens, identidades, FKs e amostras de conteúdo. Repetir após falha simulada sem duplicações.
3. Migrar chat, Guardian, memória e bancos opcionais efetivamente usados. Substituir FTS SQLite por busca PostgreSQL e validar os resultados.
4. Executar regressão dos módulos, teste de restauração e leitura comparativa. Preparar corte com parada de escritores, snapshot novo e rollback verificado.
5. Só então alterar a fonte de escrita; observar erros e manter cópias SQLite até confirmar integridade e uso real.

Critério de aceite: nenhum fluxo operacional escreve SQLite; dados e permissões preservados; testes de regressão e restauração aprovados. A cópia de um esquema sem adaptação dos repositórios não satisfaz esse critério.
