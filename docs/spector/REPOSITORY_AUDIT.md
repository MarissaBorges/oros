# Auditoria do Core para Spector — F00

Data: 2026-12-03. Base: commit `4625723` (`main`), mais `spector.md` não rastreado. Inspeção por símbolos e testes direcionados; caminhos abaixo são os contratos auditados, não uma promessa de integração automática.

| Componente e referência | Responsabilidade, interface e dependências | Reuso e lacuna |
| --- | --- | --- |
| `backend/app/bootstrap.py:create_application`, `backend/app/lifecycle.py:OrosApplication` | Montagem de configuração, SQLite, bus, modelos, gateway e workers; `start/stop/health_check` | Reusar composição. Falta registrar Spector sob flag; inicialização do Django legado não chama esse fluxo em toda rota. |
| `backend/core/model_router.py:DefaultModelRouter.route` | Seleção por perfil/catálogo/recursos, dependente de `ConfigManager` | Reusar na F02; faltam perfis/políticas comerciais. |
| `backend/infrastructure/models/provider.py:ModelProvider`, `inference_runtime.py:InferenceRuntime` | Contrato `infer`, saída estruturada, ferramentas, métricas e troca de providers | Reusar. `openai_provider.py:OpenAIModelProvider.infer` está desabilitado por padrão e chama `/v1/chat/completions`; F02 deve adaptar Responses API e testar contrato. |
| `backend/runtime/background/task_scheduler.py:BackgroundExecutionRuntime` e `background_worker.py:BackgroundWorker` | Handlers, fila, recuperação, pausa/cancelamento e execução persistente; dependem de repositórios de tasks | Reusar para campanha/pesquisa, registrar handlers e validar reinício. Não é ciclo de vida comercial pronto. |
| `backend/core/event_bus.py:EventBus` e `repositories/events.py:SQLiteEventRepository` | Publicação e persistência de eventos, com chave de idempotência | Reusar eventos Spector; definir nomes e payloads comerciais. Separado do bus OpenJarvis em `backend/orchestrator.py`. |
| `backend/infrastructure/persistence/database.py:SQLiteDatabase/MigrationRunner`, `migrations/`, `repositories/{tasks,conversations,evidence}.py` | SQLite WAL, migrações versionadas, tasks, sessões e evidências | Reusar infraestrutura e criar migrações comerciais na F04. Não há entidades comerciais. |
| `backend/security/execution_gateway.py:ExecutionGateway`, `permission_manager.py:PermissionManager`, `backend/guardian.py:Guardian` | Registro de ações, validação de argumentos, permissões e aprovações; Guardian legado usa armazenamento próprio | Reusar Gateway para qualquer ferramenta/envio Spector. Não tratar Guardian legado como aprovação vinculada a mensagem/destinatário; contrato F13 pendente. |
| `backend/cognition/tool_use.py:ToolRegistry`, `backend/tools/web/` | Registro e busca/extração com restrições de URL, isolamento e gateway | Reusar para pesquisa; não há discovery comercial nem prova de cobertura de fontes. |
| `backend/orchestrator.py:run_oros_turn` (linha ~962), `vendor/OpenJarvis/src/openjarvis/{agents/orchestrator.py,agents/operative.py,agents/monitor_operative.py,sdk.py,core/events.py}` | Caminho legado instancia `OrchestratorAgent`, `OllamaEngine`, bus local; vendor inclui `OperativeAgent`, `MonitorOperativeAgent`, `MemoryHandle` e SDK | Presença confirmada; só Orchestrator é importado no caminho OROS observado. Integração de agentes persistentes/SDK/scheduler OpenJarvis com Core não demonstrada: pendente F03, sem duplicar runtime. |
| `backend/views.py:foundation_health/runtime_*`, `backend/urls.py` | Endpoints Django de health, tasks, mensagens e frontend; `backend/settings.py:INSTALLED_APPS` vazio | Reusar padrões de rota. F01 deve escolher registro compatível com Django mínimo e testar; não presumir ORM habilitado. |
| `frontend/js/app.js`, `frontend/index.html` | UI existente usa `fetch`, `/api/chat/stream` e estados locais | Reusar shell visual na F11; não há painel comercial nem streaming Spector. |

## Evidência e limites

- `.venv/bin/python backend/manage.py check`: 0 issues.
- `.venv/bin/pytest -q tests/integration/test_fnd_foundation.py tests/integration/test_runtime_execution.py tests/integration/test_tool_calling_f23.py tests/test_guardian.py tests/unit/test_fnd_event_bus.py tests/unit/test_model_router_f22.py`: 25 passed (2026-12-03).
- Estes testes cobrem inicialização Core, execução, gateway, Guardian, bus e router. Não validam campanha, OpenAI real, OpenJarvis SDK ou frontend Spector; estes permanecem pendentes.
- Dependências instaladas para os testes acima; compatibilidade externa de APIs e envio real não verificada.

## Mapa de reutilização e lacunas

Reusar: bootstrap/lifecycle, router/provider protocol, runtime background, SQLite/migrações, bus, gateway, ferramentas web, endpoints Django e shell frontend. Criar: entidades comerciais, contratos de aprovação vinculada ao conteúdo, providers OpenAI Responses, fluxos de campanha, pesquisa, diagnóstico, UI e canal. Manter separação explícita entre fatos e hipóteses.
