# Auditoria de implementação — F03

Data: 2026-12-03. Base: `main` após `5244f92` (F02). Estado: concluída e testada offline. Não houve chamada externa real nem envio de mensagens.

## O que foi feito

1. Criado `SpectorAgents` para os papéis discovery, research, analysis, strategy e outreach. Cada papel possui uma allowlist explícita de capacidades. Discovery recebe `web_search` e research recebe `web_search`/`web_extract` já registrados no Core, com P0 e política do Gateway. Os demais começam sem ferramentas. A vinculação manual valida que a ferramenta existe e pertence ao papel ou a um especialista compatível.
2. Cada execução recebe task ID, prompt e limite de 0–3 rodadas de ferramentas. Usa `SpectorInference`, portanto o `InferenceRuntime`, Model Router, providers e controle de consumo são compartilhados. Solicitações de ferramenta passam por `ToolRegistry.execute` e `ExecutionGateway`; o modelo nunca recebe acesso ao handler. Resultado negado/falho bloqueia a tarefa; aprovação pendente interrompe a rodada sem executar. Aprovado por usuário local, o mesmo task ID pode ser retomado em nova chamada.
3. Registrados eventos persistentes `spector.agent_started`, `spector.agent_finished`, `spector.agent_failed` e logs de execução por task ID. O resultado inclui provider, modelo, observações e estado. Atribuição de task/campaign/agent segue ao ledger de consumo da F02.
4. Registrado handler `spector_agent_task` no runtime background existente. Tarefas P0 são persistidas, recuperáveis e idempotentes; tarefas com capacidade acima de P0 não são aceitas no background. O worker registra Evidence operacional do resultado, sem promover a resposta do modelo a fato comercial.

## Arquivos adicionados

- `backend/spector/agents.py`: papéis, capacidades, execução limitada, eventos, logs e submissão background.
- `tests/spector/test_agents_f03.py`: sete testes de integração com Core e providers simulados.
- `docs/spector/phases/F03.md`, `F03_AUDIT.md`: estado e este relatório.

## Arquivos alterados

- `backend/spector/inference.py`: atribuição de task, campaign e agent ao pedido de modelo.
- `backend/cognition/tool_use.py`: propriedade somente leitura `is_governed` para impedir criar Spector com registry sem Gateway.
- `backend/app/bootstrap.py`: instancia agentes, associa capacidades web existentes e registra handler background.
- `backend/app/lifecycle.py`: expõe `spector_agents` pela aplicação.
- `docs/spector/IMPLEMENTATION_STATE.md`, `DECISIONS.md`, `.session-manager/TASKS.md` e `SESSION.md`: estado e decisão de integração.

## Evidências dos critérios obrigatórios

- **Provider local, OpenAI e alternância (1–3):** `test_same_agent_uses_local_and_openai_mock_then_reports_provider_failure` executa o mesmo agente por ambos os providers sem alterar seu código. O OpenAI usa `httpx.MockTransport` e ledger F02.
- **Falha, timeout e saída estruturada inválida (4–6):** o mesmo teste verifica falha registrada; `tests/spector/test_inference_f02.py` cobre timeout e schema inválido/incompleto do provider. Não houve chamada real à API.
- **Ferramenta autorizada/negada (7–8):** `test_allowed_tool_uses_gateway_and_records_events_and_logs` exige Evidence e log Gateway; `test_unregistered_or_unenabled_tool_and_guardian_failure_do_not_execute` comprova bloqueio sem executar handler. `test_openai_function_call_is_executed_only_through_gateway` cobre function call oriunda de resposta OpenAI simulada.
- **Falha de Guardian e execução sem autorização (9–10):** teste injeta falha em `PermissionManager.evaluate` e confirma handler não executado e log `failed`; teste P3 confirma `awaiting_approval`, tentativa do modelo de aprovar rejeitada, e execução somente após aprovação de `local_user`.
- **Persistência/limites:** `test_background_task_is_persisted_and_bounded` verifica conclusão, repositório e limite de rodadas; `test_persisted_agent_task_recovers_after_restart` verifica recuperação após reinício.

## Verificação

- `.venv/bin/pytest -q tests/spector/test_agents_f03.py`: 7 passaram.
- `.venv/bin/pytest -q tests/spector/test_agents_f03.py tests/integration/test_tool_calling_f23.py`: 12 passaram, incluindo regressão da governança existente.
- `OROS_CFG__RESOURCES__MAX_CPU_PERCENT=100 .venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`: passou; 1 teste de vault externo excluído. Override de CPU somente no processo de teste devido ao host saturado, como na F02.
- `.venv/bin/python backend/manage.py check`: 0 issues. `git diff --check`: sem erros.

## Problemas e limites

- Ferramentas P3/P4 exigem fluxo humano síncrono; o handler background permite apenas P0. O retorno `awaiting_approval` não é marcado como execução concluída.
- A continuação OpenAI de tool calls usa uma observação isolada como nova mensagem do modelo, conforme o padrão atual do `CognitiveEngine`. Não usa ainda `function_call_output`/`previous_response_id` da Responses API; isto é uma melhoria de fidelidade do protocolo, sem execução direta de ferramenta. Registrar antes de qualquer fluxo de conversas prolongadas.
- Perfis de agentes não são instâncias de `OperativeAgent` do OpenJarvis: a auditoria F00 não demonstrou vantagem de um segundo runtime. Jobs e estados são persistidos pelo Core; as capacidades são reconstruídas no bootstrap.
- Não foram implementadas pesquisas comerciais, diagnósticos, contato ou aprovação de primeiro envio. Essas fases seguem pendentes.
