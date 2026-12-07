# Auditoria de implementação — F10

Data: 2026-12-07. Base: `main` após `5234e48` (F09). Estado: concluída e validada offline (encerra Etapa 04). Nenhuma aprovação de envio ou mensagem externa foi executada nesta fase.

## O que foi feito

1. A migração 11 (`v011_spector_sales_strategy.py`) cria `spector_sales_strategy` com vínculos verificados por trigger a `spector_qualification_assessment`, `spector_problem_hypothesis` e `spector_outreach_draft`, além de triggers de imutabilidade.
2. `SalesStrategyEngine` (`backend/spector/strategy.py`) só gera estratégia quando a qualificação F09 está `current_snapshot`, `matching_status == "matched"` e possui serviço ativo compatível. Serviços incompatíveis, rascunhos, arquivados ou qualificações vencidas são recusados.
3. Os argumentos comerciais, restrições e perguntas de descoberta são derivados deterministicamente do serviço ativo F05, da hipótese F08 (sempre enquadrada como hipótese a confirmar) e das lacunas F09.
4. `validate_message_grounding` bloqueia promessas não cadastradas (preços, descontos, garantias absolutas, prazos), afirmações de hipótese como fato comprovado e tentativas de injeção de prompt, tanto em geração determinística quanto via `SpectorInference` (`use_model=True`) e edições manuais (`edit_draft`).
5. Todo `OutreachDraft` gerado ou editado permanece com `approval_status="draft"`, `approved_by=None`, `approved_at=None` e `sent_at=None`.
6. `SalesStrategyEngine` foi conectado em `backend/app/bootstrap.py` e `backend/app/lifecycle.py` como `OrosApplication.spector_strategy`, reutilizando a instância única de `SpectorInference`.

## Arquivos adicionados

- `backend/infrastructure/persistence/migrations/v011_spector_sales_strategy.py`: estratégia comercial imutável ligada ao rascunho.
- `backend/spector/strategy.py`: `validate_message_grounding` e `SalesStrategyEngine`.
- `tests/spector/test_strategy_f10.py`: oito testes focados.
- `docs/spector/phases/F10.md` e `F10_AUDIT.md`.

## Arquivos alterados

- `backend/infrastructure/persistence/migrations/__init__.py`: migração 11.
- `backend/app/bootstrap.py` e `lifecycle.py`: `spector_strategy` no Core compartilhado.
- Testes F04/F06/F07/F08/F09 e integração: expectativa de migrações 1–11.
- `docs/spector/IMPLEMENTATION_STATE.md`, `DATA_MODEL.md`, `DECISIONS.md`, `.session-manager/SESSION.md`, `TASKS.md`, `PROJECT_CONTEXT.md`: estado e retomada.

## Pendências preservadas

- `SPECTOR-SEC-01` continua aberta: autenticação e autorização próprias nas rotas F05 antes de qualquer exposição em rede.
- `SPECTOR-VAL-01` continua aberta: validação controlada da F07 com fontes públicas reais.
- Interface F05 continua sem inspeção visual em navegador.

## Evidências

- `.venv/bin/pytest -q tests/spector/test_strategy_f10.py tests/spector/test_qualification_f09.py tests/spector/test_problem_detection_f08.py tests/spector/test_research_f07.py tests/spector/test_discovery_f06.py tests/spector/test_services_f05.py tests/spector/test_data_f04.py`: 53 testes passaram (8 F10 e 45 F04–F09). Cobrem geração ancorada no catálogo, recusa em não qualificado/vencido/incompatível, bloqueio de promessas não cadastradas (edição e LLM simulado), permissão a preço cadastrado, idempotência/reinício/imutabilidade, regeneração com serviço alternativo, isolamento de campanha/prompt injection e bootstrap/disabled.
- `.venv/bin/python backend/manage.py check`: `System check identified no issues (0 silenced).`
- `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint --disable-warnings`: 255 testes passaram, 1 excluído (vault externo).
- `git diff --check`: sem erros.

## Próxima fase

F11 Painel de campanhas e oportunidades (início da Etapa 05), mantendo `SPECTOR-SEC-01` e `SPECTOR-VAL-01` abertas.
