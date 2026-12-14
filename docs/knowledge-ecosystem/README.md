# OROS Knowledge Ecosystem

Auditoria F0 em 2026-12-14. A arquitetura alvo preserva Knowledge, Study, Projects, Research e Library como módulos independentes, ligados por identidade e relações compartilhadas. OROS Intelligence consome esses contratos; operações básicas funcionam sem IA.

## Estado

- F0: auditoria e especificação concluídas com evidência de código e testes locais.
- F1: Core implementado e validado em PostgreSQL isolado; [evidências](F1_VALIDATION.md). A aplicação operacional conserva SQLite para serviços legados durante migração por domínio.
- F2–F7: pendentes.
- A exigência de PostgreSQL/pgvector implica migração da persistência atual em SQLite. O corte exige ensaio, backup e reconciliação antes de qualquer alteração de produção.

## Documentos

- [Arquitetura atual e lacunas](ARCHITECTURE_AUDIT.md)
- [Visão e limites](VISION.md)
- [Inventário de módulos](EXISTING_MODULES.md)
- [Mapa de dependências](DEPENDENCY_MAP.md)
- [Auditoria e plano de migração](DATA_MIGRATION_AUDIT.md)
- [Decisões de implementação](IMPLEMENTATION_DECISIONS.md)
- [Arquitetura alvo](ARCHITECTURE.md)
- [Modelo de dados](DATA_MODEL.md)
- [Contratos internos](API_CONTRACTS.md)
- [Knowledge](KNOWLEDGE_SPEC.md), [vault](VAULT_INTEGRATION.md), [Library](LIBRARY_SPEC.md) e [Study](STUDY_SPEC.md)
- [Projects](PROJECTS_INTEGRATION.md), [Research](RESEARCH_SPEC.md), [Intelligence](INTELLIGENCE_SPEC.md) e [interface](UI_UX_SPEC.md)
- [Plano de migração](MIGRATION_PLAN.md), [estratégia de testes](TEST_STRATEGY.md) e [critérios de aceite](ACCEPTANCE_CRITERIA.md)
- [Backlog e evidências](TASKS.md)

O backlog em `TASKS.md` é específico deste projeto. `.session-manager/TASKS.md` guarda somente o estado operacional da sessão.
