# Estado da implementação Spector

- Fase atual: F03 concluída offline; próxima F04.
- Concluídas: F00 (auditoria), F01 (fundação), F02 (inferência, consumo e fallback), F03 (agentes governados).
- Pendentes: F04–F20.
- Base auditada: `4625723`, branch `main`, 2026-12-03.
- Arquivos criados: documentação em `docs/spector/`, pacote `backend/spector/`, `tests/spector/test_foundation.py`.
- Arquivos alterados: `backend/config/schema.py`, `backend/settings.py`, `backend/urls.py`, `.session-manager/TASKS.md`, `.session-manager/SESSION.md`.
- Testes: `manage.py check` (0 issues); 25 testes F00; 7 testes F01; F02 focados: 25 passaram; F03 focados: 7 passaram; regressão offline passou com override temporário `MAX_CPU_PERCENT=100` (host em 100% CPU), 1 excluído; Django check sem problemas.
- Problemas: Django legado e Core coexistem; OpenAI usa Responses e custo por tokens calculado no ledger; não há modelo comercial nem aprovação de envio vinculada.
- Próxima tarefa exata: F04, definir entidades comerciais e migração SQLite; ler F03_AUDIT.md e contratos de dados.
- Dependência: F03 concluída offline; API externa ainda não validada.

- Relatório F03: `phases/F03_AUDIT.md`; regressão offline F03 passou com override temporário de CPU, 1 exclusão.
