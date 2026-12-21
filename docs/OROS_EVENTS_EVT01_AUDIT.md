# OROS-EVENTS EVT-01 — auditoria e implementação

**Status:** em andamento; os critérios verificáveis por código foram implementados. O aceite de sinais físicos de bloqueio/desbloqueio e a validação por microfone continuam pendentes.

**Data:** 2026-12-18

## Diagnóstico inicial

- O OROS já possui `EventBus`, contrato `Event`, persistência SQLite com migrações versionadas e idempotência. Esses componentes são usados para registrar sinais e ativações.
- `BackgroundExecutionRuntime` já mantém o loop de despacho de tarefas. Ele não tinha vencimentos de agenda; EVT-01 acrescenta callbacks temporizados nesse loop e limita a avaliação de agendas a uma vez por segundo.
- `ConversationManager` é o caminho comum do runtime textual e das intenções determinísticas da voz realtime. `/api/chat` também chama o runtime existente, mas segue por um caminho separado; ambos foram conectados ao reconhecedor determinístico.
- `ExecutionTracer` fornece contexto de rastreamento; atividades e sinais persistentes usam o EventBus existente.
- O Guardian e o `ExecutionGateway` permanecem responsáveis por aprovações de ações. EVT-01 somente emite ativações estruturadas e não inicia execução de módulos.
- A API já usa `RemoteAccessMiddleware`: chamadas remotas exigem sessão autenticada; chamadas locais são aceitas em loopback e escritas cross-origin são recusadas.
- O ambiente observado é Wayland com Hyprland e systemd-logind. O bloqueio/desbloqueio é consumido pelo monitor D-Bus de logind; suspensão e retorno usam `PrepareForSleep`. O estado fullscreen vem de `hyprctl` quando disponível.
- A árvore já estava com alterações locais extensas, inclusive em runtime, voz, segurança, `TASKS.md` e `SESSION.md`. Elas foram preservadas; alterações desta EVT-01 foram aplicadas em hunks específicos.

## Decisões e implementação

- Contratos Pydantic estritos para tipos, parâmetros essenciais, condições e payload de ativação.
- Registro em `event_triggers`, criado pela migração SQLite `v028`; os campos de ativação mais recente permitem cooldown e deduplicação após reinício.
- Reconhecimento por igualdade após normalização Unicode (caixa, acentos e pontuação), sem LLM. Aliases ambíguos do mesmo tipo são recusados no cadastro.
- Os aliases de voz entram no caminho de voz realtime; os de texto entram no `ConversationManager` e no `/api/chat`. Ausência de correspondência preserva o runtime normal.
- Gatilhos de sistema são recebidos por `gdbus monitor` conectado ao serviço systemd-logind, sem polling. A conexão só inicia enquanto houver gatilhos que dependem do estado da sessão. O tempo mínimo de bloqueio é válido somente para `system.session_unlocked`.
- Agendamentos usam callbacks do loop já existente no `BackgroundExecutionRuntime`; não foi criado outro scheduler ou orquestrador.
- DND lê `doNotDisturb` do armazenamento de preferências existente. Fullscreen consulta `active_windows()` do adaptador Hyprland. Gatilhos manuais, agendados e internos que exigem sessão ativa usam o estado observado por logind.
- A emissão `event.trigger_activated` contém versão, activation ID, evento, gatilho, origem, contexto, resultado das condições e trace ID. `event.trigger_suppressed` e eventos de CRUD registram motivos e mudanças. Um consumidor pode receber a emissão; ela não é reportada como execução concluída.
- Ativações e supressões sem trace caller criam trace no `ExecutionTracer`; a aba Activities atualiza ao receber eventos de gatilho/sistema e distingue supressões.
- Contextos de eventos internos carregam somente IDs de correlação/sessão, sem encaminhar o payload arbitrário de origem.
- A serialização de cooldown/deduplicação usa o lock do serviço e foi validada com concorrência de threads no processo singleton do OROS. Não há coordenação atômica entre processos distintos.

## Arquivos desta implementação

- Contratos: `backend/contracts/event_triggers.py`.
- Dispatch e adaptador Linux: `backend/events/trigger_service.py`, `backend/events/linux_adapter.py`.
- Persistência: `backend/infrastructure/persistence/migrations/v028_event_triggers.py`, `backend/infrastructure/persistence/migrations/__init__.py`, `backend/infrastructure/persistence/repositories/event_triggers.py`.
- Integração com runtime, voz, ciclo de vida, API e Activities: `backend/runtime/background/task_scheduler.py`, `backend/runtime/conversation/conversation_manager.py`, `backend/speech/realtime/turn_manager.py`, `backend/app/bootstrap.py`, `backend/app/lifecycle.py`, `backend/views.py`, `backend/urls.py`, `frontend/js/views/activity.js`.
- Condições do ambiente existente: `backend/user_prefs.py`, `backend/desktop.py`.
- Testes: `tests/events/test_event_triggers.py`.

## Validação e evidências

- `compileall` nos arquivos alterados: passou.
- `tests/events/test_event_triggers.py`: 11 testes passaram.
- Regressões focadas (`test_fnd_event_bus.py`, `test_runtime_execution.py`, `test_streaming_llm_and_turns_f04.py`, `test_observability_obs01.py`) junto com EVT-01: **33 passed em 37,38s**. A execução exigiu `DJANGO_SECRET_KEY` efêmera de teste; nenhum segredo do projeto foi alterado.
- Os testes cobrem CRUD e persistência após reconstrução do serviço, reinicialização da aplicação, reconhecimento de aliases, consumidor de ativação, fluxo normal sem correspondência, API e middleware de acesso, ativação manual, agendamento, condições, cooldown, deduplicação, concorrência, evento interno e callbacks no runtime.
- O teste integrado adicional verifica ativações **textuais e manuais reais** no EventBus persistido, incluindo versão, IDs, origem, condições e rastreamento. A rota textual falha o teste se chamar `run_orchestrator`; o match determinístico retorna antes de qualquer chamada ao LLM.
- Regressão completa: **733 testes coletados; 96 falhas/erros** na execução; nenhum dos 96 pertence a `tests/events`. O grupo predominante de falhas/erros usa expectativas de migração 1–18, embora o baseline em `HEAD` já registre até v027; EVT-01 registra v028. Também há falhas existentes em roteamento, voz, adapters e outros módulos. Não alterei esses testes/módulos alheios durante esta auditoria. Portanto a regressão completa não está verde.
- `node --check frontend/js/views/activity.js` e `git diff --check`: passaram. O monitor gdbus encerrou no lifecycle e não ficou processo do adaptador ativo após a validação.
- Os registros de exemplo Cheguei/Bom dia são criados em bancos temporários de teste; nenhum gatilho foi inserido no banco de usuário.
- Inspeção real do sistema: `loginctl list-sessions` identificou a sessão gráfica `seat0`; o barramento mostrou Hyprland. O adaptador conectou ao D-Bus de logind, escolheu a sessão gráfica `1` e leu `session_active=true`.
- **Pendente por decisão do operador:** não foi capturado um sinal real de bloqueio/desbloqueio. O operador solicitou fazer essa validação depois; o monitor passivo foi encerrado sem alterar o estado da sessão.
- **Pendente:** reconhecimento por microfone físico e prova ponta a ponta com fala real. A rota determinística da voz realtime foi conectada, mas esta sessão não fez uma gravação ao vivo.
- **Auditoria de segurança:** as rotas de gerenciamento passam pelo `RemoteAccessMiddleware` existente; os testes confirmam `401` remoto sem sessão e `403` para escrita local cross-origin. Ativações publicam apenas o evento e não contornam Guardian/ExecutionGateway nem concedem permissões.
- **Limitação de concorrência:** cooldown e deduplicação são serializados dentro do processo por `RLock`; comportamento entre múltiplos processos não foi comprovado. A publicação no EventBus e a gravação da última ativação também não compartilham uma transação, deixando uma janela rara de repetição em caso de crash entre essas operações.
- **Resultado residual:** critérios verificáveis por testes/código estão aprovados para o caminho manual/textual e EventBus. A EVT-01 está **tecnicamente apta para integração**, sem aceite integral; validação do adaptador físico, risco interprocesso e regressão geral permanecem registrados. A EVT-02 pode ser liberada condicionalmente usando manual/texto/EventBus, sem depender dos adaptadores físicos, mas não foi iniciada.

## Critérios de aceite

- [x] Criar, editar, listar, habilitar, desabilitar e excluir pela API autenticada existente.
- [x] Persistir registros após reinicialização da aplicação.
- [x] Reconhecer frases e aliases deterministicamente e preservar solicitações sem correspondência.
- [ ] Detectar e provar bloqueio/desbloqueio reais — conexão e estado logind observados; sinais físicos pendentes para próxima validação.
- [x] Ativar gatilhos manuais e agendados por emissão EVT-01.
- [x] Avaliar condições, cooldown e deduplicação com concorrência.
- [x] Registrar ativações, supressões e seus motivos no EventBus persistente e logger.
- [x] Recusar requisições remotas sem sessão e escritas locais cross-origin; ativações não concedem permissões.
- [ ] Provar fala real por microfone e bloqueio/desbloqueio em sessão gráfica.

Pendências identificadas: `EVT-01-VAL-SYSTEM` (captura física de bloqueio/desbloqueio) e `EVT-01-VAL-VOICE` (teste ao vivo por microfone). Não foram substituídas por mocks.

EVT-02 não foi iniciado. Não há executor de módulos nesta etapa.

## Integridade da sessão

A auditoria do session-manager também apontou status escritos em prosa e referências quebradas em tarefas/ADRs preexistentes, além do tamanho excessivo do `TASKS.md`. A sobreposição automática entre ADR-0003 e ADR-0008 é lexical: ADR-0003 trata seleção de modelos; ADR-0008 trata registro/dispatch de gatilhos. Não rodei autofix nem reescrevi esses registros porque pertencem ao trabalho simultâneo já presente na árvore.
