# Auditoria de implementação — F12

Data: 2026-12-07. Base: `main` após `0ea6eb9` (F11). Estado: concluída e validada offline. Nenhuma aprovação de envio ou envio externo foi executado nesta fase.

## O que foi feito

1. `OpportunityDossierService` (`backend/spector/dossier.py`) consolida a ficha interativa de 6 seções (§8.1: Identificação, Pesquisa/Evidências, Diagnóstico, Soluções, Qualificação e Abordagem) + estado de workflow (§8.3). A consulta `get_dossier` é estritamente somente leitura e tolera fichas parciais antes de F07–F10.
2. Implementadas as ações interativas de revisão sem envio: `approve_opportunity` (move para `awaiting_approval`, sem autorizar envio), `discard_opportunity`, `pause_opportunity`, `resume_opportunity`, `request_more_research`, `update_company_info` (com histórico), `edit_draft_message` (mantendo validação antipromessa) e `regenerate_approach` (com troca opcional entre serviços compatíveis, rejeitando serviços incompatíveis).
3. Adicionadas as rotas locais em `backend/spector/views.py` e `urls.py` sob loopback + flag + CSRF: GET da ficha e endpoints POST/PATCH das ações interativas.
4. Estendido `backend/spector/dashboard.html` com abertura da ficha, links externos validados (`http:`/`https:`, `rel="noopener noreferrer"`), edição de rascunho, seletor de serviço compatível e botões de revisão, mantendo todo conteúdo dinâmico via `textContent`.
5. `OpportunityDossierService` foi conectado em `backend/app/bootstrap.py` e `backend/app/lifecycle.py` como `OrosApplication.spector_dossier`.

## Arquivos adicionados

- `backend/spector/dossier.py`: `OpportunityDossierService` e `OpportunityNotFound`.
- `tests/spector/test_dossier_f12.py`: cinco testes focados.
- `docs/spector/phases/F12.md` e `F12_AUDIT.md`.

## Arquivos alterados

- `backend/spector/views.py`, `urls.py` e `dashboard.html`: rotas e UI da ficha interativa.
- `backend/app/bootstrap.py` e `lifecycle.py`: `spector_dossier`.
- `docs/spector/IMPLEMENTATION_STATE.md`, `DATA_MODEL.md`, `DECISIONS.md`, `.session-manager/SESSION.md`, `TASKS.md`, `PROJECT_CONTEXT.md`.

## Pendências preservadas

- `SPECTOR-SEC-01` continua aberta: autenticação e autorização próprias nas rotas locais do Spector (F05, F11, F12) antes de qualquer exposição em rede.
- `SPECTOR-VAL-01` continua aberta: validação controlada da F07 com fontes públicas reais.
- Interfaces F05, F11 e F12 testadas via Django Client, ainda sem inspeção visual em navegador.

## Evidências

- `.venv/bin/pytest -q tests/spector/test_dossier_f12.py tests/spector/test_campaigns_f11.py tests/spector/test_strategy_f10.py tests/spector/test_qualification_f09.py tests/spector/test_problem_detection_f08.py tests/spector/test_research_f07.py tests/spector/test_discovery_f06.py tests/spector/test_services_f05.py tests/spector/test_data_f04.py`: 62 testes passaram (5 F12 e 57 F04–F11).
- `.venv/bin/python backend/manage.py check`: `System check identified no issues (0 silenced).`
- `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint --disable-warnings`: 264 testes passaram, 1 excluído (vault externo).
- `git diff --check`: sem erros.

## Próxima fase

F13 Aprovação de envio vinculada (conclusão da Etapa 05 e do MVP funcional), mantendo `SPECTOR-SEC-01` e `SPECTOR-VAL-01` abertas.
