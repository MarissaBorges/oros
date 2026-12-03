# Auditoria de implementação — F04

Data: 2026-12-03. Base: `main` após `aaffa73` (F03). Estado: concluída e validada offline. Nenhum dado do usuário foi migrado ou apagado.

## O que foi feito

1. Inspecionados `spector.md` §5/F04, esquema e repositórios do Core. Decisão: usar o mesmo SQLite WAL/migrações; tabelas Spector próprias para entidades comerciais sem equivalente semântico no Core. `Evidence` operacional e sessão usuário↔assistente não substituem evidência de empresa ou conversa com lead.
2. Criados contratos Pydantic para Campaign, Company, Contact, Evidence, ProblemHypothesis, LeadQualification, OutreachDraft, Conversation, ConversationMessage, Handoff, Service e ServiceVersion.
3. Migração 6 cria tabelas, FKs, checks de estado/confiança/score, índices de consulta e unicidade de documento/domínio/IDs externos. Triggers rejeitam vínculos entre empresas ou campanhas diferentes e adulteração de versões, mensagens e histórico.
4. Repositório transacional grava entidades e relações (incluindo vínculo campanha↔empresa idempotente), registra snapshots de criação/atualização e gera `ServiceVersion` em cada edição do serviço. Deduplicação por documento/domínio é automática; `company_candidates` retorna coincidências exatas de nome/localização sem mesclar empresas. Aprovação/envio de draft ficam bloqueados até F13/F14.
5. O bootstrap disponibiliza `SpectorRepository` sobre o mesmo `SQLiteDatabase` da aplicação.

## Arquivos adicionados

- `backend/spector/models.py`: 12 contratos tipados.
- `backend/spector/repository.py`: persistência, busca, relações, histórico, deduplicação e validações.
- `backend/infrastructure/persistence/migrations/v006_spector_foundation.py`: esquema e triggers.
- `tests/spector/test_data_f04.py`: seis testes de entidades, integridade, concorrência e reinício.
- `docs/spector/DATA_MODEL.md`, `phases/F04.md`, `phases/F04_AUDIT.md`.

## Arquivos alterados

- `backend/infrastructure/persistence/migrations/__init__.py`: registro da migração 6.
- `backend/app/bootstrap.py` e `lifecycle.py`: repositório Spector compartilhado.
- `tests/integration/test_phase19_e2e_observability.py`: expectativa de migrações 1–6.
- Estado e decisões em `docs/spector/`, `.session-manager/` e mapa estável em `PROJECT_CONTEXT.md`.

## Problemas encontrados e decisões

- O primeiro teste retornou versões de serviço mais recentes primeiro, conforme a ordenação padrão do repositório. O teste passou a verificar os números de versão independentemente da ordem.
- Nome semelhante não é prova de identidade empresarial. Documento e domínio são chaves fortes; nome+localização produz apenas candidatos à revisão.
- `LeadQualification.overall_score` é armazenado, mas ainda não calculado pela F04; a lógica determinística fica na F09. Não há aprovação/envio real nem integração de contatos nesta fase.

## Evidências

- `.venv/bin/pytest -q tests/spector/test_data_f04.py`: seis testes passaram. Incluem round trip das 12 entidades, relações campanha↔empresa/serviço/evidência, histórico de serviço/evidência, dedup por documento/domínio, candidatos nome/localização, FKs/triggers, transação, 8 criações concorrentes para o mesmo domínio, reabertura do banco e migração idempotente.
- `OROS_CFG__RESOURCES__MAX_CPU_PERCENT=100 .venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`: passou após o vínculo campanha↔empresa; 1 teste de vault externo excluído. O override de CPU é restrito ao processo de teste devido à carga do host.
- Uma execução intermediária teve falha intermitente em `test_aut01_aut02_immediate_ack_and_non_blocking_conversation`: tarefa concluída, notificação `completed` ainda não observada. O teste passou isolado e a repetição da suíte completa passou sem alterar o código.
- `.venv/bin/python backend/manage.py check`: 0 issues. `git diff --check`: sem erros.

## Próxima fase

F05: cadastro e evolução da base de serviços sobre `Service`/`ServiceVersion`, com validação de conteúdo verificável. Ler `DATA_MODEL.md` e não implementar lógica de score F09 ou envio F14 antecipadamente.
