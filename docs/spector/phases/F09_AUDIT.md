# Auditoria de implementação — F09

Data: 2026-12-07. Base: `main` após `0984b59` (F08). Estado: concluída e validada offline. Nenhuma abordagem, mensagem ou consulta pública real foi executada nesta fase.

## O que foi feito

1. A migração 10 (`v010_spector_matching_qualification.py`) cria `spector_qualification_assessment` e `spector_service_match` com vínculos verificados por trigger a `spector_lead_qualification` e `spector_problem_assessment`, além de triggers de imutabilidade para avaliações, correspondências e registros `LeadQualification` avaliados.
2. `QualificationEngine` (`backend/spector/qualification.py`) avalia apenas hipóteses F08 com `current_validity == "current_snapshot"` contra serviços com `status == "active"` (respeitando `campaign.service_ids` quando definido). Serviços em `draft` ou `archived` ficam excluídos e registrados em `missing_information`.
3. A compatibilidade verifica correspondência de problema (`problems_solved`), aderência de público-alvo (`target_market` e `ideal_customer_profile` contra segmento/descrição conhecidos), conflito explícito em `limitations` e confirmação de `requirements`. Benefícios e limitações exibidos ao agente vêm exclusivamente do catálogo F05 (com versão exata registrada em `service_version`).
4. Os scores (`fit_score`, `need_score`, `timing_score`, `evidence_score`, `overall_score`) são calculados deterministicamente com pesos e limiares configuráveis (`QualificationWeights` padrão 40/40/20 e `PriorityThresholds`, sobrescrevíveis por campanha ou chamada explícita). `model_score_used` é sempre `False`.
5. Oportunidades sem hipótese válida, sem perfil para validar o serviço, ou com evidência abaixo de `min_evidence_score` recebem `needs_more_research` (`review`). Empresas sem problema sustentado ou sem serviço compatível recebem `no_suitable_service` (`unqualified`).
6. Avaliações repetidas com os mesmos insumos e configuração são idempotentes pelo `input_fingerprint`. Alterações no catálogo (`service_catalog_changed`), expiração de evidências (`outdated_support`), conflito (`contested_support`) ou novas evidências (`new_evidence_requires_reassessment`) invalidam `current_validity` e esvaziam `compatible_services` e `hypotheses` em `agent_context`.
7. `agent_context` expõe apenas serviços compatíveis do catálogo com `no_unregistered_promises=True` e delega hipóteses ao `ProblemDetectionEngine.agent_context` (mantendo `hypothesis_not_fact` e `isolate_external`). Nenhum `OutreachDraft` ou envio foi criado.
8. `QualificationEngine` foi conectado em `backend/app/bootstrap.py` e `backend/app/lifecycle.py` como `OrosApplication.spector_qualification`.

## Arquivos adicionados

- `backend/infrastructure/persistence/migrations/v010_spector_matching_qualification.py`: avaliações imutáveis de qualificação e correspondência de serviços.
- `backend/spector/qualification.py`: `QualificationWeights`, `PriorityThresholds` e `QualificationEngine`.
- `tests/spector/test_qualification_f09.py`: oito testes focados.
- `docs/spector/phases/F09.md` e `F09_AUDIT.md`.

## Arquivos alterados

- `backend/infrastructure/persistence/migrations/__init__.py`: migração 10.
- `backend/app/bootstrap.py` e `lifecycle.py`: `spector_qualification` no Core compartilhado.
- Testes F04/F06/F07/F08 e integração: expectativa de migrações 1–10.
- `docs/spector/IMPLEMENTATION_STATE.md`, `DATA_MODEL.md`, `DECISIONS.md`, `.session-manager/SESSION.md`, `TASKS.md`, `PROJECT_CONTEXT.md`: estado e retomada.

## Pendências preservadas

- `SPECTOR-SEC-01` continua aberta: autenticação e autorização próprias nas rotas F05 antes de qualquer exposição em rede.
- `SPECTOR-VAL-01` continua aberta: validação controlada da F07 com fontes públicas reais.
- Interface F05 continua sem inspeção visual em navegador.

## Evidências

- `.venv/bin/pytest -q tests/spector/test_qualification_f09.py tests/spector/test_problem_detection_f08.py tests/spector/test_research_f07.py tests/spector/test_discovery_f06.py tests/spector/test_services_f05.py tests/spector/test_data_f04.py`: 45 testes passaram (8 F09 e 37 F04–F08). Cobrem score determinístico 40/40/20, pesos customizados, imutabilidade, idempotência, reinício, serviço incompatível/rascunho/arquivado, ausência de serviço adequado, evidência/perfil insuficientes, alta prioridade, invalidação por mudança de catálogo/expiração/conflito, isolamento de campanha, prompt injection e bootstrap/disabled.
- `.venv/bin/python backend/manage.py check`: `System check identified no issues (0 silenced).`
- `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint --disable-warnings`: 247 testes passaram, 1 excluído (vault externo).
- `git diff --check`: sem erros.

## Próxima fase

F10 Sales Strategy, usando apenas hipóteses/serviços válidos do `QualificationEngine.agent_context` sem inventar promessas e sem antecipar aprovação/envio F13/F14. Preservar `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.
