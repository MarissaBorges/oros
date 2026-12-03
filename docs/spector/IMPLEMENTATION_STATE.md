# Estado da implementação Spector

- Fase atual: F05 concluída offline; próxima F06.
- Concluídas: F00 (auditoria), F01 (fundação), F02 (inferência, consumo e fallback), F03 (agentes governados), F04 (modelo de dados comercial), F05 (base de serviços).
- Pendentes: F06–F20.
- Base auditada: `4625723`, branch `main`, 2026-12-03.
- Arquivos criados: documentação em `docs/spector/`, pacote `backend/spector/`, `tests/spector/test_foundation.py`.
- Arquivos alterados: `backend/config/schema.py`, `backend/settings.py`, `backend/urls.py`, `.session-manager/TASKS.md`, `.session-manager/SESSION.md`.
- Testes: `manage.py check` (0 issues); 25 testes F00; 7 testes F01; F02 focados: 25 passaram; F03 focados: 7 passaram; F04 focados: 6 passaram; F05 focados: 5 passaram; regressão offline passou com override temporário `MAX_CPU_PERCENT=100` (host em 100% CPU), 1 excluído; Django check sem problemas.
- Problemas: Django legado e Core coexistem; OpenAI usa Responses e custo por tokens calculado no ledger; modelo comercial estruturado na migração 6; aprovação de envio vinculada ainda pendente F13.
- Próxima tarefa exata: F06, Discovery Engine sobre as entidades e a base de serviços; ler `phases/F05_AUDIT.md`.
- Dependência: F05 concluída offline; interface local e API comercial ainda requerem validação visual manual e autenticação/isolamento de acesso antes de exposição em rede.

- Relatório F03: `phases/F03_AUDIT.md`; regressão offline F03 passou com override temporário de CPU, 1 exclusão.

- Relatório F04: `phases/F04_AUDIT.md`; migração 6, 12 entidades, seis testes focados, regressão offline final passou com override temporário de CPU.

- Relatório F05: `phases/F05_AUDIT.md`; catálogo editável, busca, versões, arquivamento, API e tela inicial.
