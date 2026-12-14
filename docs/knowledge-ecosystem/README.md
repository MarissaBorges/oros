# OROS Knowledge Ecosystem

Auditoria F0 em 2026-12-14. A arquitetura alvo preserva Knowledge, Study, Projects, Research e Library como módulos independentes, ligados por identidade e relações compartilhadas. OROS Intelligence consome esses contratos; operações básicas funcionam sem IA.

## Estado

- F0: auditoria e especificação concluídas com evidência de código e testes locais.
- F1–F7: pendentes. Nenhuma tabela, serviço ou interface do ecossistema foi implementada nesta fase.
- A exigência de PostgreSQL/pgvector implica migração da persistência atual em SQLite. O corte exige ensaio, backup e reconciliação antes de qualquer alteração de produção.

## Documentos

- [Arquitetura atual e lacunas](ARCHITECTURE_AUDIT.md)
- [Inventário de módulos](EXISTING_MODULES.md)
- [Mapa de dependências](DEPENDENCY_MAP.md)
- [Auditoria e plano de migração](DATA_MIGRATION_AUDIT.md)
- [Decisões de implementação](IMPLEMENTATION_DECISIONS.md)
- [Arquitetura alvo](ARCHITECTURE.md)
- [Contratos internos](API_CONTRACTS.md)
- [Backlog e evidências](TASKS.md)

O backlog em `TASKS.md` é específico deste projeto. `.session-manager/TASKS.md` guarda somente o estado operacional da sessão.
