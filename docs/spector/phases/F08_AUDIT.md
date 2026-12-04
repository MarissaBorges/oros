# Auditoria de implementação — F08

Data: 2026-12-04. Base: `main` após `b03ab2a` (registro da validação real F07 pendente). Estado: concluída e validada offline. Nenhuma fonte pública real foi consultada nesta fase.

## O que foi feito

1. Registrada separadamente `SPECTOR-VAL-01` antes da F08: a F07 foi testada com fontes simuladas e ainda requer validação controlada com fontes reais. `SPECTOR-SEC-01` permanece aberta, com O.R.O.S. restrito ao ambiente local.
2. A migração 9 cria avaliações imutáveis por empresa/campanha e vínculos às hipóteses, com fingerprint dos insumos e da versão das regras. O repositório continua a guardar `ProblemHypothesis`, evidências relacionadas e histórico; triggers protegem a relação da avaliação e a hipótese avaliada contra alterações posteriores.
3. `ProblemDetectionEngine` aplica regras explícitas a sinais específicos da F07. Só considera afirmações rastreáveis, atuais, não conflitantes e com trecho de fonte. Exige ao menos dois domínios independentes e conteúdos diferentes antes de registrar hipótese para os casos cadastrados. Observações genéricas de páginas e perfis empresariais não geram problema.
4. Toda hipótese fica com `verification_status=hypothesis`, mesmo quando suas evidências são fortes. A confiança é calculada por regra determinística a partir de domínios independentes, hashes e estado das evidências; não usa confiança de modelo como comprovação. O resultado mostra a base do cálculo, a classe de confiança e cada URL/trecho que sustentou a hipótese.
5. Impacto potencial só é mencionado quando há sinais de impacto correspondentes e corroborados por fontes independentes. O texto é qualitativo, rotulado como estimativa, sem números ou texto externo incorporado à hipótese. Sem esse suporte, `impact_hypothesis` fica vazio e a lacuna é registrada.
6. Ausência de sinal, sinal único, cópia de conteúdo, evidência conflitante ou vencida e contra-sinal explícito geram avaliação `no_supported_hypothesis` ou `insufficient_evidence`, sem fabricar oportunidade. Avaliações repetidas com os mesmos insumos são idempotentes; nova evidência/estado produz nova avaliação. Hipótese histórica com suporte vencido, contestado ou com evidência nova pendente de reavaliação deixa de ser oferecida no contexto de agente.
7. `agent_context` contém apenas texto fixo e trechos externos isolados como dados não confiáveis, com origem. Nenhum score de lead, service matching, draft ou comunicação foi criado.

## Arquivos adicionados

- `backend/infrastructure/persistence/migrations/v009_spector_problem_assessment.py`: avaliações e vínculos imutáveis.
- `backend/spector/problem_detection.py`: regras, avaliação, explicação e contexto isolado.
- `tests/spector/test_problem_detection_f08.py`: dez testes focados.
- `docs/spector/phases/F08.md` e `F08_AUDIT.md`.

## Arquivos alterados

- `backend/infrastructure/persistence/migrations/__init__.py`: migração 9.
- `backend/app/bootstrap.py` e `lifecycle.py`: `spector_problem_detection` no Core compartilhado.
- Testes F04/F06/F07 e integração: expectativa de migrações 1–9.
- `docs/spector/IMPLEMENTATION_STATE.md`, `DATA_MODEL.md`, `DECISIONS.md`, `.session-manager/SESSION.md`, `TASKS.md`, `PROJECT_CONTEXT.md`: estado e retomada.

## Problemas e decisões

- Texto externo colocado diretamente no campo de impacto poderia parecer conclusão interna e carregar instruções maliciosas. A implementação usa frase fixa de estimativa e vincula os IDs das fontes; trechos externos só aparecem na explicação como `untrusted` e no contexto do agente via `isolate_external`.
- Evidências novas podem contestar uma hipótese antiga. A avaliação histórica não é reescrita, mas `explain` marca `contested_support`, `outdated_support` ou `new_evidence_requires_reassessment`; `agent_context` não entrega hipóteses com suporte comprometido. Contra-sinais específicos bloqueiam uma nova hipótese até revisão.
- As regras iniciais abrangem apenas sinais específicos de agendamento por telefone e cadastro manual de pedidos. Não identificar problema fora dessas regras é resultado válido. F08 não diagnostica todos os setores nem quantifica impacto sem fontes.
- `SPECTOR-VAL-01` continua aberta: testes com fontes reais ainda não realizados. `SPECTOR-SEC-01` continua aberta: sem autenticação/autorização nas rotas F05, não expor API em rede. A interface F05 continua sem inspeção visual em navegador.

## Evidências

- `.venv/bin/pytest -q tests/spector/test_problem_detection_f08.py tests/spector/test_research_f07.py tests/spector/test_discovery_f06.py tests/spector/test_services_f05.py tests/spector/test_data_f04.py`: 37 testes passaram (10 F08 e 27 F04–F07). Cobrem falta de evidência, sinal único, duas fontes independentes, cópia de conteúdo, conflito, contra-sinal, impacto com base, expiração, explicação, idempotência, isolamento por campanha e prompt injection como dado.
- `.venv/bin/python backend/manage.py check`: zero problemas.
- `OROS_CFG__RESOURCES__MAX_CPU_PERCENT=100 .venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`: passou com 1 teste de vault externo excluído. O override de CPU vale apenas para o processo de teste devido à carga do host.
- `git diff --check`: sem erros.

## Próxima fase

F09 Service Matching e Qualification, sem tratar hipótese como fato e sem antecipar abordagem F10. Preservar as pendências `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.
