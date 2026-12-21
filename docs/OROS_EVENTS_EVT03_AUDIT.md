# OROS-EVENTS — EVT-03.0/03.1

**Data:** 2026-12-18. **Estado:** fundação visual implementada, aceite restrito a EVT-03.0/03.1. EVT-01 e EVT-02 permanecem sem aceite integral. EVT-03.2 não foi iniciada.

## Recuperação e escopo

Foram lidos o plano `OROS_EVENTS`, os relatórios EVT-01/02, `TASKS.md`, `SESSION.md` e as instruções recebidas para o repositório. A árvore continha alterações concorrentes extensas; nenhuma foi revertida. O alcance desta mudança é o repositório de execuções, o frontend SPA, testes focados e estes handoffs. Chamadores de `update_module`/`module_state`, payload, API, CSS, bootstrap JS e testes foram verificados antes da edição. Não há migração nova.

## Validação residual EVT-02

Banco **descartável** `/tmp/pytest-of-borges/pytest-44/test_six_event_activation_path0/six-paths.sqlite3`, criado por `create_application`; sem dados pessoais ou tarefas cadastradas. Os gatilhos manuais/textuais foram criados no teste. O caminho EventBus publicou um `EventActivation` aceito diretamente, com trace próprio. RSS BBC/OpenAI foi obtido por HTTPS público real na execução com rede autorizada. O teste repetiu cada ativação no consumidor e confirmou uma execução lógica por `activation_id`, seis linhas persistidas no SQLite, snapshots versionados e ordem configurada.

| Evento | Origem | Execução | Estado | Duração aproximada | Updates persistidos |
| --- | --- | --- | --- | ---: | ---: |
| Cheguei | manual | `exe_03df49d88a8e49f2` | partial | 634 ms | 9 |
| Cheguei | texto | `exe_e0e1bcd7f7a94a35` | partial | 254 ms | 9 |
| Cheguei | EventBus | `exe_e3feae0cab044741` | partial | 225 ms | 9 |
| Bom dia | manual | `exe_8b934fdde052410a` | completed | 161 ms | 4 |
| Bom dia | texto | `exe_c481123ea9ec41f5` | completed | 162 ms | 4 |
| Bom dia | EventBus | `exe_b237b332aa6c40e0` | completed | 177 ms | 4 |

Cheguei seguiu `welcome → news → technology → email → weekly_focus → daily_tasks → progress → motivation`; Bom dia seguiu `welcome → motivation → technology`. Cheguei trouxe cinco URLs BBC e cinco OpenAI, `email=not_configured`, tarefas/foco/progresso `empty`; por isso `partial`. Bom dia trouxe cinco URLs OpenAI. O primeiro Cheguei fez as chamadas RSS; os cinco caminhos seguintes consumiram cache para feeds reutilizados. Todos registraram `tokens_used=0`. Exemplo de fonte: `https://www.bbc.co.uk/news/articles/cm4gnnnyq5pzo?at_medium=RSS&at_campaign=rss` e `https://openai.com/index/global-post-election-report`. Identificadores da primeira execução: `activation_id=act_ca2780ac9d4e4e1e`, `trace_id=a47ba9c2c82e477ba3d7bfc56f410dc7`.

O payload persistido integral de Cheguei foi capturado em `tests/frontend/event_payload_real.json` e consumido pelo teste do controlador. Trecho real:

```json
{
  "schema_version": 1,
  "event_id": "cheguei",
  "execution_id": "exe_36be7f45ccad4fd1",
  "status": "partial",
  "scenes": [{"type": "welcome", "module_id": "welcome", "status": "completed"}, {"type": "news", "module_id": "news", "status": "completed"}],
  "modules": [{"module_id": "email", "status": "unavailable", "availability": "not_configured"}]
}
```

O trecho omite campos e cenas; o arquivo de fixture contém o objeto completo. Cancelamento real da coleta já é exercitado em `test_cancellation_stops_background_event_task`; cancelamento da interface foi exercitado com transporte simulado, sem confundi-lo com reprodução audiovisual. Uma tentativa com rede ficou `pending` na fila por 20 s e foi cancelada no teardown; repetição isolada passou. A causa dessa espera não foi comprovada e merece observação operacional.

### Defeito corrigido na publicação progressiva

`event.execution.updated` usava `execution.updated_at` na chave de idempotência, mas alterações de módulo não atualizavam esse campo. Isso suprimia snapshots intermediários: eram apenas dois por execução. `SQLiteEventExecutionRepository.update_module` e `module_state` agora renovam o timestamp na mesma transação da mudança do módulo. A matriz passou a persistir nove snapshots para Cheguei e quatro para Bom dia, com `updated_at` distintos. Não houve mudança no EventBus, runner ou esquema SQLite.

## Frontend e contrato

O frontend existente é SPA JavaScript/HTML/CSS sem framework. `api-client.js` cuida de fetch e CSRF; `observability_events_stream` oferece SSE autenticado, replay e reconexão; `shell.js` fornece temas e Presence; `luminous-orb.js` contém o núcleo visual. `realtime-voice.js` e o pipeline TTS backend foram auditados, mas não são acoplados nesta subetapa. A integração gráfica é Hyprland/Wayland no backend e a página é servida pelo Django. WOR-E aparece apenas como referência visual/plano, sem componente reutilizável confirmado para este controlador. O `presentation-overlay.js` existente usa slides de pesquisa com contrato diferente; não foi alterado.

`PresentationPayload` v1 da EVT-02 é o único contrato: `schema_version`, IDs de evento/execução/ativação/trace, status, cenas ordenadas, dados, narração, marcadores semânticos, fontes, timestamps, erros e resultados dos módulos. `availability` é lida de `modules` pelo `module_id`, preservando compatibilidade da cena. `updated_at` ordena snapshots progressivos. Sem versão nova ou payload paralelo.

`PresentationController` mantém `payload`, índice, pausa e encerramento. Rejeita versões incompatíveis, outra execução no mesmo controlador, duplicatas e snapshots anteriores; conserva a cena atual quando chegam resultados. `mountEventPresentation` abre sob ação explícita, consulta a execução autenticada, escuta SSE apenas enquanto aberto e reconsulta o snapshot ao reconectar. Fechar remove o listener SSE. Ações de cancelamento chamam a API autenticada; a pausa afeta somente a navegação da apresentação e nunca a coleta. A UI distingue `Coleta: ...` de `Reprodução: ...`; esta última é apenas estado de navegação, sem áudio reproduzido.

O registro inicial resolve `welcome`, `news`, `technology` e `generic`. O Generic recebe módulos desconhecidos, ausentes, vazios ou indisponíveis. Texto e dados externos entram via `textContent`; URLs são aceitas somente com protocolo HTTP(S), com `noopener noreferrer`. A interface tem identidade escura, indicação de evento/progresso, controle de navegação, pausa, cancelamento e fechamento. `prefers-reduced-motion` desativa transições. O launcher permite executar Cheguei/Bom dia pelos gatilhos manuais configurados ou abrir uma execução existente pelo ID. A API pode responder 409 se não houver gatilho manual configurado. Em 2026-12-19, os gatilhos manuais `manual_cheguei` e `manual_bom_dia` foram criados e habilitados na base pessoal para permitir essas execuções.

## Arquivos e checks

- `backend/infrastructure/persistence/repositories/event_execution.py`: correção do timestamp para publicação progressiva.
- `frontend/js/event-presentation.js`, `frontend/css/event-presentation.css`, `frontend/js/main.js`, `frontend/index.html`: controlador, cenas e superfície.
- `tests/events/test_event_runner.py`: seis caminhos, persistência, idempotência, ordem e snapshots.
- `tests/frontend/test_event_presentation.mjs`, `tests/frontend/event_payload_real.json`: estado, payload real, reconexão, cancelamento e renderização segura.
- `docs/OROS_EVENTS_EVT03_AUDIT.md`, `.session-manager/TASKS.md`, `.session-manager/SESSION.md`: relatório/handoff.

Suíte focada `tests/events` + `test_fnd_event_bus.py`: **24 passed** (22,02 s); matriz nova passou isolada com e sem rede. `tests/frontend/test_event_presentation.mjs`: **4 passed**. `manage.py check`, `node --check` e `git diff --check`: aprovados. Regressão global permanece **pendência independente**: baseline anterior 742 coletados, 620 aprovados, 26 ignorados, 35 falhas e 61 erros; não foi repetida aqui e igualdade de totais não provaria ausência de regressões.

## Limitações e próximo gate

Não houve captura de tela: a aplicação Django não estava ativa na porta 8000 e iniciar a interface contra o banco pessoal não era necessário para validar este contrato. Testes DOM e SSE rodaram em ambiente isolado; a renderização em navegador e a reprodução audiovisual real ainda carecem de evidência. A interface inicial não inclui Design System/Events Studio, animações cinematográficas, TTS sincronizado ou modos compacto/flutuante/imersivo. E-mail, calendário e clima permanecem integrações opcionais sem configuração; não bloqueiam esta base visual. `EVT-01-VAL-SYSTEM` e `EVT-01-VAL-VOICE` seguem pendentes. EVT-03.2 depende de autorização posterior.

## Revalidação EVT-03 e monitor — 2026-12-18

- A regressão global agora tem resultado agregado: `748` coletados, `609 passed`, `26 skipped`, `52 failed`, `61 errors`. Comparação individual por node ID: [EVT-03-REGRESSION-COMPARISON.csv](validation/EVT-03-REGRESSION-COMPARISON.csv). `92` ocorrências repetem o outcome do baseline; `4` falhas antigas passaram no rerun individual; `21` falhas novas na lista global, incluindo seis testes `test_event_runner.py` que passaram na suíte focada `tests/events` (`26 passed`). Não há regressão EVT-03 confirmada; as outras 15 novas falhas são fora desta frente e permanecem sem causa atribuída.
- A execução anterior não exibiu agregado porque o `-q` da linha de comando se somou ao `addopts = "-q"` em `pyproject.toml` (`-qq`). O rerun explícito `-o addopts='' -q` exibiu o resumo e o exit code.
- Seleção de monitor registra identificador e fonte. Ordem: escolha Config, primário exposto como `primary`/`isPrimary` ou via `OROS_PRIMARY_MONITOR`, monitor focado e primeiro disponível. Hyprland não estava acessível nesta sessão, então a seleção de primário permanece pendente de confirmação local.
- A janela do browser não estava disponível para captura. O preview local da Config reproduz a abertura com renderizadores existentes sem chamar execução/LLM; ver procedimento e pendências em `docs/validation/EVT-03-CONFIG-AND-IMMERSION.md` e `EVT-03-PHYSICAL-TESTS.md`.
- Nenhum teste de DPMS/fullscreen físico foi executado; a etapa permanece aberta para validação assistida pelo operador.

## Correção da experiência imersiva — 2026-12-19

### Causa identificada e limite da evidência

- O launcher consultava `hyprctl -j monitors` e, depois de abrir/posicionar o Chrome, enviava `hyprctl eval hl.dispatch(hl.dsp.dpms({ action = "disable", monitor = ... }))` para cada saída secundária ativa quando `eventSuspendSecondary` estava ligado. O encerramento normal, o fechamento da janela e o guard enviavam `dpms enable`. Esse ciclo desligava fisicamente a saída e podia causar apagamento/reconexão; é a causa comprovada da interrupção disruptiva prevista no fluxo anterior.
- O apagamento simultâneo das duas telas e o alerta LG de 10 bits não podem ser atribuídos integralmente ao código com as evidências disponíveis. O comando DPMS era endereçado às secundárias, mas não há log de sessão Hyprland do incidente nem registro do estado/ordem das saídas no momento. A reativação DPMS pode provocar renegociação do link, mas isso é hipótese, não causa confirmada do OSD.
- No código revisado não há comandos de resolução, refresh rate, escala, profundidade, HDR ou DPMS. Os flags Chrome da apresentação são `--app`, `--ozone-platform=wayland`, `--start-fullscreen` (conforme Config), diretório de perfil temporário e posição inicial; nenhuma flag força profundidade ou HDR. Isso prova ausência dessas operações no launcher atual, não o estado externo do Hyprland/driver.

### Correção implementada

- `backend/events/presentation_window.py`: removidos os comandos DPMS e a restauração física. A opção já persistida `eventSuspendSecondary` foi preservada sem redefinição e agora controla **Blackout visual no monitor secundário**. Ao ativada, abre Chrome app em página preta `data:` no primeiro monitor secundário ativo, com perfil e grupo de processo isolados; a apresentação abre fullscreen no monitor selecionado. Nenhuma sessão Chrome preexistente é reutilizada.
- `backend/events/presentation_guard.py`: guarda independente monitora o processo do backend e a janela principal; falha do backend ou da janela principal encerra os grupos Chrome da apresentação e do blackout. Também há guarda da superfície preta durante a inicialização. Encerramento normal/cancelamento remove a janela e limpa perfis temporários.
- `frontend/js/event-presentation.js` / `frontend/css/event-presentation.css`: janela dedicada usa viewport integral, `overflow:hidden` externo e conteúdo de cena rolável internamente quando necessário; cabeçalho, navegação, cancelar e fechar permanecem acessíveis. `--app` mantém os elementos do navegador ocultos.
- `frontend/js/views/config.js`: opção física anterior recebeu rótulo e descrição de blackout, sem duplicar persistência nem alterar valor salvo.

### Validação e riscos residuais

- Passaram `DJANGO_SECRET_KEY=evt03-test-only python -m pytest -q tests/events` (**28 passed**), `node tests/frontend/test_event_presentation.mjs` (**5 passed**), `node --check frontend/js/event-presentation.js`, `python -m compileall -q backend/events/presentation_window.py backend/events/presentation_guard.py` e `git diff --check`.
- O teste Django requer `DJANGO_SECRET_KEY`; a suíte EVT-03 foi executada com uma chave temporária de teste, sem gravá-la na configuração.
- Regressão global 2026-12-19: **750 coletados; 623 passed, 26 skipped, 40 failed, 61 errors**. Na execução global anterior (748; 609/26/52/61), 12 casos que falhavam passaram agora; os 101 node IDs restantes mantêm o outcome anterior e nenhum node ID novo falhou. A lista individual recebeu a coluna `2026-12-19_full_suite_outcome` em [EVT-03-REGRESSION-COMPARISON.csv](validation/EVT-03-REGRESSION-COMPARISON.csv). Comparada ao baseline original (742; 620/26/35/61), a suíte ainda tem mais cinco falhas e oito testes adicionados; os 61 erros continuam iguais. O conjunto EVT-03 focado permanece verde (28 backend, 5 frontend).
- Não foi executado `hyprctl` nesta sessão gráfica: `HYPRLAND_INSTANCE_SIGNATURE` e `WAYLAND_DISPLAY` não estavam presentes. Não houve alteração de saída física, screenshot físico, nem teste real do aviso LG. Não há captura de evento do sistema que permita descobrir se o OSD 10-bit veio do monitor, driver ou renegociação DPMS.
- A separação dos Chrome e o cleanup de backend/Chrome foram verificados por mocks e teste do guard, não por falha física real. Um guard morto enquanto backend e Chrome continuam vivos ainda não tem supervisor externo; validar encerramentos reais é parte do aceite assistido. A renderização preta, o fullscreen/scroll e a continuidade visual ainda exigem navegador Hyprland real.
- Roteiro sem operação DPMS em [EVT-03-PHYSICAL-TESTS.md](validation/EVT-03-PHYSICAL-TESTS.md). EVT-03 permanece aberta até observação física assistida; interromper ensaio se o sinal piscar ou o monitor mostrar OSD.
