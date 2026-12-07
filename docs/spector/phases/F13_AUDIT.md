# Auditoria de implementação — F13

Data: 2026-12-07. Base: `main` após `acf0bba` (F12). Estado: concluída e validada offline (encerra a Etapa 05 / MVP Funcional). Nenhuma mensagem externa foi enviada nesta fase.

## O que foi feito

1. A migração 13 (`v013_spector_send_approvals.py`) cria `spector_send_approval` e `spector_send_approval_audit` com triggers de vínculo ao rascunho/campanha/empresa e imutabilidade da trilha de auditoria.
2. `OutreachApprovalService` (`backend/spector/approvals.py`) emite tokens de uso único (`token_sha256` persistido, token bruto retornado somente no ato da aprovação), vinculados ao `content_sha256` de `(draft_id, campaign_id, company_id, contact_id, recipient, channel, draft_version, message)`, com validade configurável (`expires_at`) e integração ao `ApprovalManager` (P3) do Core fora da transação SQLite de escrita para evitar contenção de lock.
3. `verify_and_consume` valida atomicamente status ativo, expiração, token em tempo constante (`hmac.compare_digest`), versão atual do rascunho, destinatário, canal e mensagem; em caso de divergência ou expiração, grava e confirma (`commit`) a revogação/expiração e auditoria antes de lançar `ApprovalError`.
4. `OpportunityDossierService` (`backend/spector/dossier.py`) passa a revogar automaticamente aprovações ativas em `edit_draft_message` e `regenerate_approach`, e inclui `content_sha256` e resumo seguro da aprovação (sem segredos) na ficha.
5. Adicionadas as rotas locais `/draft/approve`, `/approvals/<id>` e `/approvals/<id>/revoke` em `views.py`/`urls.py`, rejeitando `approved=True` ingênuo ou hash desatualizado, e estendido `dashboard.html` com fluxo de aprovação vinculada e revogação.
6. `OutreachApprovalService` foi conectado em `backend/app/bootstrap.py` e `backend/app/lifecycle.py` como `OrosApplication.spector_approvals`.

## Arquivos adicionados

- `backend/infrastructure/persistence/migrations/v013_spector_send_approvals.py`: tabela de aprovações vinculadas e auditoria imutável.
- `backend/spector/approvals.py`: `OutreachApprovalService`, `draft_content_hash`, `ApprovalError`, `ApprovalNotFound`.
- `tests/spector/test_approvals_f13.py`: cinco testes focados cobrindo aprovação inalterada, consumo único, reuso, expiração, alteração de destinatário, revogação automática ao editar rascunho, rejeição de ator não humano e bypass `approved=True`, auditoria/imutabilidade e bootstrap/disabled.
- `docs/spector/phases/F13.md` e `F13_AUDIT.md`.

## Arquivos alterados

- `backend/infrastructure/persistence/migrations/__init__.py`: migração 13.
- `backend/spector/dossier.py`, `views.py`, `urls.py`, `dashboard.html`: exposição de hash seguro, revogação na edição e rotas de aprovação/revogação.
- `backend/app/bootstrap.py` e `lifecycle.py`: `spector_approvals`.
- Testes F04/F06–F12 e integração: expectativa de migrações 1–13.
- `docs/spector/IMPLEMENTATION_STATE.md`, `DATA_MODEL.md`, `DECISIONS.md`, `.session-manager/SESSION.md`, `TASKS.md`, `PROJECT_CONTEXT.md`.

## Pendências preservadas

- `SPECTOR-SEC-01` continua aberta: autenticação e autorização próprias nas rotas locais do Spector (F05, F11–F13) antes de qualquer exposição em rede.
- `SPECTOR-VAL-01` continua aberta: validação controlada da F07 com fontes públicas reais.
- Interfaces F05, F11–F13 testadas via Django Client, ainda sem inspeção visual em navegador.

## Evidências

- `.venv/bin/pytest -q tests/spector/test_approvals_f13.py tests/spector/test_dossier_f12.py tests/spector/test_campaigns_f11.py tests/spector/test_strategy_f10.py tests/spector/test_qualification_f09.py tests/spector/test_problem_detection_f08.py tests/spector/test_research_f07.py tests/spector/test_discovery_f06.py tests/spector/test_services_f05.py tests/spector/test_data_f04.py`: 67 testes passaram (5 F13 e 62 F04–F12).
- `.venv/bin/python backend/manage.py check`: `System check identified no issues (0 silenced).`
- `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint --disable-warnings`: 269 testes passaram, 1 excluído (vault externo).
- `git diff --check`: sem erros.

## Próxima fase

F14 Channel Adapter (início da Etapa 06 — Comunicação e atendimento), preservando `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.
