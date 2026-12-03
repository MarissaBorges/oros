# Auditoria de conclusão — F02

Data: 2026-12-03. Estado: concluída em código e testes offline. Base inicial: `main` em `4625723`, com F00/F01 e `spector.md` ainda locais. Não houve chamada real à OpenAI nem envio externo.

## Implementado

- `SpectorInference` usa o `InferenceRuntime` do Core e a mesma interface `ModelRequest`/`ModelResponse`. Configuração por tarefa escolhe runtime e modelo, com teto de saída. Tool calls retornam apenas solicitações; execução governada permanece F03.
- `OpenAIModelProvider` usa `POST /v1/responses`, `store=false`, `text.format` para JSON Schema, funções no formato Responses, parsing de `output`, tokens de entrada/saída/cache, recusa, resposta incompleta e timeout. Chave de ambiente ou cliente injetado; sem SDK no domínio Spector.
- `ConsumptionManager` é uma camada compartilhada na entrada de inferência, não um ajuste Spector. Antes da chamada OpenAI, reserva no SQLite o limite conservador com base nos bytes UTF-8 de mensagens/ferramentas/schema, margem para tokens de enquadramento e teto de saída; preços são por 1 milhão de tokens (entrada, saída, cache). Sem preço ou sem teto, bloqueia. O ledger usa o mês UTC e registra requisição, provider, modelo, módulo, campanha, tarefa, agente, tokens, custo reservado e calculado. O saldo usa registros persistidos, inclusive reservas não liquidadas. Após resposta válida, liquida usando os tokens efetivamente informados. Falha sem resposta mantém a reserva, evitando gasto não contabilizado.
- Preço padrão configurado apenas para `gpt-4o-mini`: US$ 0,15 entrada, US$ 0,60 saída, US$ 0,075 entrada em cache por 1 milhão de tokens, conforme [preços oficiais](https://developers.openai.com/api/docs/pricing) consultados em 2026-12-03. Outros modelos exigem preço configurado. Mudanças de preço exigem atualização da tabela de configuração.
- Fallback local usa o catálogo existente. Para tarefas Spector, não seleciona modelo ausente/incompatível e tenta mais um modelo local compatível após falha do primeiro. Erro de orçamento OpenAI não aciona fallback. Chamadas gerais do O.R.O.S. conservam seu comportamento de erro anterior.

## Arquivos adicionados nesta fase

- `backend/spector/inference.py`: entrada do módulo para tarefas de modelo.
- `backend/infrastructure/models/consumption.py`: admissão financeira, liquidação e saldo.
- `backend/infrastructure/persistence/migrations/v005_model_usage.py`: ledger persistente e índice mensal.
- `tests/spector/test_inference_f02.py`, `tests/spector/test_consumption_f02.py`: contrato Responses, troca de provider, custos, persistência, bloqueio e fallback.
- Este relatório.

## Arquivos alterados nesta fase

- `backend/app/bootstrap.py`: provider OpenAI no pool e `ConsumptionManager` no runtime comum.
- `backend/config/schema.py`: configuração de provider por tarefa, teto de saída e tabela de preços.
- `backend/contracts/models.py`: tokens de entrada em cache no uso.
- `backend/core/model_router.py`: rota explícita OpenAI, catálogo local estrito e exclusão de modelo falho.
- `backend/infrastructure/models/inference_runtime.py`: admissão/liquidação central, bloqueio financeiro e retry local restrito ao Spector.
- `backend/infrastructure/models/openai_provider.py`: Responses API e uso detalhado.
- `backend/infrastructure/persistence/migrations/__init__.py`: registro da migração 5.
- `tests/unit/test_model_providers_e21.py`: mock Responses com ledger.
- `tests/integration/test_phase19_e2e_observability.py`: expectativa de migrações 1–5.
- Documentos de estado e decisões em `docs/spector/` e `.session-manager/`.

## Evidências de testes

- `.venv/bin/pytest -q tests/spector tests/unit/test_model_providers_e21.py tests/unit/test_model_router_f22.py tests/integration/test_fnd_foundation.py`: **25 testes passaram**. Cobertura específica: custo com cache, saldo após reabrir SQLite, orçamento esgotado antes de invocar provider, modelo sem preço bloqueado, fallback local para modelo menor ou após falha, ausência e incompatibilidade de modelos, Responses estruturada/ferramentas, timeout e respostas inválidas.
- A primeira regressão offline encontrou 2 falhas: o retry local alterava um teste legado que exigia erro visível, e o teste E2E esperava 4 migrações. O retry foi limitado a pedidos Spector estritos; a expectativa foi atualizada para 5 migrações. Ambos os testes afetados passaram depois.
- A regressão sem ajuste ambiental falhou em 7 testes de jobs: `default_linux_probe()` observou CPU em 100%, acima do limite padrão de 85%, e o scheduler manteve tarefas em fila. Teste isolado confirmou o mesmo comportamento; não havia erro do ledger.
- `OROS_CFG__RESOURCES__MAX_CPU_PERCENT=100 .venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`: **suíte offline passou**, 1 teste dependente de vault externo excluído. O override foi apenas no processo de teste para neutralizar a carga externa de CPU; não alterou configuração persistida.
- `.venv/bin/python backend/manage.py check`: **0 issues**. `git diff --check`: sem erros.

## Limites conhecidos

- O preço é configuração local e pode ficar desatualizado em relação à tabela pública; o default cobre somente `gpt-4o-mini`. Não houve chamada real à API. O cálculo cobre texto e function calling; ferramentas hospedadas com tarifa adicional são bloqueadas pelo controle de consumo.
- Uma falha após envio, sem uso retornado, mantém a reserva; ela requer reconciliação futura para liberar saldo indevidamente retido.
- A validação de token de entrada por bytes é conservadora para texto; conteúdo multimodal exigirá outro estimador antes de ser habilitado.
- A regressão offline precisou do override temporário de CPU devido à carga do host.
- O ledger é integrado ao `InferenceRuntime` de produção. Uso direto do provider fora desse runtime não é o caminho governado do Core.

## Próxima fase

F03 pode começar após revisão deste relatório. Seus testes de ferramentas devem provar que nenhuma tool call executa fora do Gateway/Guardian.
