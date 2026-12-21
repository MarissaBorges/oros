# OROS-EVENTS EVT-02 — auditoria e implementação incremental

**Status:** em andamento. A infraestrutura de idempotência, registro, execução integrada e payload está implementada; o aceite integral da EVT-02 permanece pendente porque algumas fontes externas não estão configuradas/disponíveis e a regressão geral continua com as 96 falhas/erros do baseline.

**Data:** 2026-12-18

## Diagnóstico e decisões

- O OROS já fornece `EventBus` persistente em SQLite, `BackgroundExecutionRuntime` com fila, tarefas, cancelamento cooperativo e recuperação, `ExecutionGateway`, `ToolRegistry`, `Knowledge/Focus`, repositórios de tarefas, Activities (`execution_logs`) e tracing. A EVT-02 usa esses componentes; não adiciona broker, scheduler ou orquestrador conversacional.
- O `web_search` existente passa pelo `ToolRegistry`/`ExecutionGateway` P0, incluindo validação SSRF e isolamento de conteúdo externo como não confiável. A execução não chama o runtime conversacional nem um LLM.
- A brecha EVT-01 entre persistir ativação e publicar foi mitigada por reserva SQLite `BEGIN IMMEDIATE`: cooldown/deduplicação e uma linha de outbox da ativação são gravados na mesma transação. A outbox é reenviada no startup e o `EventBus` conserva sua própria chave idempotente.
- A reivindicação do consumidor é única em `event_executions.activation_id`; a reserva é transacional e foi disputada por processos distintos. A execução usa o ID persistido como Task ID no `BackgroundExecutionRuntime`. Uma retomada distingue estado ainda pendente de módulo que já começou; resultado incerto vira `indeterminate` e não é repetido automaticamente.
- Efeitos externos não recebem semântica exactly-once. A operação de busca é somente leitura, passa por autorização existente e, após interrupção ambígua, não é repetida automaticamente.
- Eventos Cheguei (`cheguei`) e Bom dia (`bom_dia`) são semeados uma vez e suas sequências/configurações são editáveis por API. Configuração de execução fica em snapshot por execução para preservar a versão usada.
- Coletas locais usam repositórios existentes de tarefas e foco. Notícias/tecnologia usam `web_search`; e-mail, agenda e clima permanecem `unavailable` quando falta provedor autorizado. Não há substitutos fictícios.
- A publicação progressiva usa o EventBus existente. `event.execution.started`, `event.execution.updated`, `event.collection.completed` e `event.content.available` expressam etapas diferentes. Não há estado de apresentação reproduzida.
- Sinais `event_runner` não são encaminhados de volta aos gatilhos internos do EVT-01, evitando ciclo de autoativação.

## Contratos e interfaces

- `EventDefinition`: ID/nome/estado, sequência ordenada, módulo/configuração individual, dependências, política de falhas, concorrência, timeout e versão.
- `ModuleResult`: estado, dados, narração, fontes/timestamps, chamadas externas, evidências, latência, tokens e cache.
- `PresentationPayload` v1: event/execution/activation/trace IDs, estado, cenas na ordem configurada, dados e narração, marcadores semânticos, fontes, estado por módulo e erros.
- API autenticada existente: CRUD em `/api/events/definitions`, catálogo `/api/events/modules`, execução via gatilho manual em `/api/events/definitions/<id>/run`, consulta por execução ou `activation_id`, e cancelamento. As rotas permanecem sob `RemoteAccessMiddleware`.
- O registro inclui: `welcome`, `motivation`, `daily_tasks`, `weekly_focus`, `progress`, `news`, `technology`, `email`, `calendar` e `weather`.

## Alterações

- `backend/contracts/event_execution.py`: contratos estritos de evento, módulo, resultado, cena e payload.
- `backend/infrastructure/persistence/migrations/v029_event_execution.py` e `backend/infrastructure/persistence/migrations/__init__.py`: outbox, estado de configuração, execuções com chave única por ativação e resultados por módulo.
- `backend/infrastructure/persistence/repositories/event_execution.py`: CRUD de definições, reivindicação atômica, controle de execução e recuperação.
- `backend/infrastructure/persistence/repositories/event_triggers.py` e `backend/events/trigger_service.py`: reserva atômica de cooldown/deduplicação/outbox e publicação recuperável das ativações EVT-01.
- `backend/events/event_runner.py`: consumidor do EventBus integrado ao runtime de tarefas; módulos locais determinísticos, pesquisa autorizada, concorrência limitada, dependências, cancelamento, falhas parciais e payload progressivo.
- `backend/app/bootstrap.py`, `backend/app/lifecycle.py`: composição e lifecycle do runner no app existente.
- `backend/views.py`, `backend/urls.py`: API de configuração, execução e consulta.
- `tests/events/test_event_runner.py`, `tests/events/test_event_triggers.py`: integração, persistência, autorização, concorrência e recuperação.

## Evidências e validação

- `tests/events`: **20 passed** (`16,78s`) no estado final.
- Suíte focada EVT-01/EventBus/runtime/observabilidade/voz: **42 passed** (`46,34s`).
- Cobertura nova demonstra ativações manuais e textuais reais do serviço EVT-01 chegando ao EventBus persistido; execução dos eventos Cheguei/Bom dia, ordem das cenas, consulta progressiva, bloqueio da rota remota, escrita cross-origin negada, cancelamento e paralelismo máximo configurado.
- Duas disputas com processos distintos validam a reserva de ativação e a reivindicação de execução. Testes de interrupção validam flush da outbox, replay do EventBus e marcação `indeterminate` sem repetição.
- A prova de não uso do orquestrador falha se a execução determinística tentar `run_orchestrator`. Os módulos determinísticos não consomem tokens.
- `web_search` real passou pelo `ExecutionGateway`, registrou `action_ref`/`evidence_id`, mas retornou zero fontes verificáveis neste ambiente. O payload registra `unavailable`, sem conteúdo inventado. E-mail, calendário e clima não têm fonte autorizada disponível nesta implementação.
- `backend/manage.py check`: sem problemas. `compileall`, `git diff --check` e `node --check frontend/js/views/activity.js`: aprovados.
- Regressão completa final: **742 testes: 620 passed, 26 skipped, 35 failed e 61 errors** (`520,94s`). O baseline anterior tinha 733 testes e as mesmas **96 falhas/erros**; os nove testes adicionados passam. Permanecem falhas externas ao EVT-02, com grupo predominante de fixtures que ainda exige migrações exatamente `1..18` embora o baseline já contenha até v027; os módulos EVT-01/EVT-02 não aparecem nas falhas. A suíte global não está verde.

## Limitações e critérios pendentes

- `EVT-01-VAL-SYSTEM`: teste físico de bloqueio/desbloqueio continua pendente.
- `EVT-01-VAL-VOICE`: teste ao vivo por microfone continua pendente. A EVT-01 segue em andamento, tecnicamente apta nos caminhos manual/textual/EventBus, sem aceite integral.
- Notícias/tecnologia tentaram usar o conector real, mas não retornaram fontes verificáveis nesta validação. E-mail, calendário e clima estão registrados e retornam indisponibilidade explícita; dependem de integração/credenciais existentes e autorizadas.
- Nenhuma validação de reprodução audiovisual foi feita ou é requisito da EVT-02.
- A recuperação interprocesso foi validada no mesmo host com SQLite local. O owner é observado por PID sem heartbeat/lease; PID reciclado ou operação travada além dos timeouts próprios do provedor exigirá revisão antes de operação multi-host. Nenhum efeito externo ambíguo é repetido automaticamente.
- A regressão completa continua não verde; os 96 resultados do baseline exigem atualização coordenada das expectativas de migração/testes alheios, não alterada nesta implementação.

## Estado do aceite

EVT-02 tem base técnica operacional pelos gatilhos manuais/textuais/EventBus e pode ser integrada condicionalmente nesses caminhos. **Não declarar a EVT-02 concluída** até validar fontes reais disponíveis, as integrações pendentes ou sua configuração explícita como indisponível e os critérios restantes de regressão/aceite. EVT-03 não foi iniciada.

## EVT-02-RES — aquisição e operacionalidade (2026-12-18)

O diagnóstico da busca vazia identificou SearXNG configurado em `127.0.0.1:8081`, fallback DDG bloqueado por verificação antibot e DNS indisponível no sandbox. Isso explica a coleta anterior sem fontes; não foi atribuída sem prova a um único provedor. Fora do sandbox, HTTPS público funcionou. O feed oficial OpenAI (`https://openai.com/news/rss.xml`) e o feed BBC News (`https://feeds.bbci.co.uk/news/rss.xml`) retornaram XML e itens recentes com URLs verificáveis. O feed NASA News respondeu `200`, mas contém `DOCTYPE` e foi recusado pelo parser seguro; JPL respondeu `403` e não foi cadastrado. Fontes candidatas de Linux, engenharia de agentes e ciência seguem sem validação ao vivo e não foram cadastradas.

O novo `RssSource` usa apenas identificadores de fontes verificadas em configuração por módulo (`sources`), HTTPS público, recusa de redirecionamento/DTD, limite de 1 MB, timeout de 8 s, janela de atualidade de 14 dias, deduplicação por URL, filtro opcional de assunto e cache por instância por 15 min compartilhado entre eventos. XML e descrições externas são dados não confiáveis. `web_search` autorizado permanece como fallback; pesquisa não usa LLM. O cache serializa coletas concorrentes do mesmo runner.

| Módulo | Fonte/dependência e configuração | LLM | Estado real e evidência | Limite |
| --- | --- | --- | --- | --- |
| `welcome` | Título do evento/ativação; sem configuração | Não | Operacional, Cheguei e Bom dia `completed` | Sem nome de perfil associado; a frase do gatilho deixou de ser tratada como nome |
| `daily_tasks` | Repositório SQLite de tarefas; `limit` | Não | Operacional; banco de teste `empty`; banco local: 51 tarefas, 0 ativas | Não inventa tarefas; limite de 100 lidas |
| `weekly_focus` | Repositório Focus; sem configuração | Não | Operacional; `empty`; banco local: 0 objetivos ativos | Sem objetivos cadastrados |
| `progress` | Focus + tarefas; sem configuração | Não | Operacional; `empty` no banco de teste | Dados locais disponíveis exigem execução no banco principal para payload personalizado |
| `motivation` | Template local; sem configuração | Não | Operacional, Cheguei e Bom dia `completed` | Texto genérico determinístico |
| `news` | RSS BBC; `sources`, `topics`, `limit`; fallback `web_search` | Não | Operacional; Cheguei `completed`, 5 URLs atuais | Feed geral em inglês; relevância geográfica ainda não personalizada |
| `technology` | RSS OpenAI; `sources`, `topics`, `limit`; fallback `web_search` | Não | Operacional; Cheguei e Bom dia `completed`, 5 URLs atuais | Uma fonte validada; cobertura de Linux/agentes/software ainda incompleta |
| `email` | Contrato/configuração de preferência; provedor de leitura ausente | Não | `not_configured`, Cheguei parcial | OAuth/autorização de leitura pendentes |
| `calendar` | Contrato/configuração de dias; provedor de leitura ausente | Não | `not_configured`; não integra os eventos padrão | OAuth/autorização de leitura pendentes |
| `weather` | Contrato de local/unidades; provedor ausente | Não | `not_configured`; não integra os eventos padrão | Open-Meteo avaliado: API gratuita para uso não comercial, sem chave; condições de uso e localidade precisam de escolha antes de integrar |
| `system_status` | Ferramentas locais existentes, módulo de evento ausente | — | Ainda sem contrato/execução EVT-02 | Opcional no plano original, fora das sequências iniciais |

`ModuleResult.availability` distingue `available`, `not_configured`, `unauthorized`, `unavailable`, `empty`, `stale` e `failed` sem mudar os estados existentes do runner. Coleções locais vazias são `status=completed`, `availability=empty`; provedor ausente é `status=unavailable`, `availability=not_configured`. `stale` consta no contrato para leitura futura de cache expirado, sem atribuição falsa nesta execução.

### Execuções reais observadas

Banco descartável de integração `pytest-35/test_real_manual_and_text_acti0/runner.sqlite3`, com feeds públicos reais e sem dados pessoais: Cheguei manual `act_9ebc89f65cae4f13` → `exe_a71db87d57984f02`, trace `77c0f1e8e31344c0b87b98ee4321aac7`, versão 1, `partial`, 698 ms. Bom dia textual `act_db497eb0ac8f4c9f` → `exe_1e35d3512ecd4f0a`, trace `7cae99d23e79458297009ba666246d36`, versão 1, `completed`, 273 ms. Ambos constam no EventBus; os testes também validam replay/claim direto por EventBus. Uma falha opcional em e-mail não interrompeu os outros sete módulos.

Cheguei preservou a ordem `welcome → news → technology → email → weekly_focus → daily_tasks → progress → motivation`. Latências de coleta: notícias 512,6 ms, tecnologia 116,0 ms, foco 10,6 ms, tarefas 11,1 ms, progresso 7,9 ms; e-mail `not_configured`. Bom dia preservou `welcome → motivation → technology`, com tecnologia 142,3 ms. Todos os módulos registraram `tokens_used=0`. Esses dois eventos foram disparados juntos, por isso o primeiro snapshot não teve cache hit; o coletor foi ajustado para serializar a primeira leitura e reaproveitar a segunda. A prova isolada de cache retornou `cache_hit=True` na segunda chamada.

Trecho de payload persistido, com valores observados:

```json
{"schema_version":1,"event_id":"cheguei","execution_id":"exe_a71db87d57984f02","activation_id":"act_9ebc89f65cae4f13","trace_id":"77c0f1e8e31344c0b87b98ee4321aac7","status":"partial","scenes":[{"module_id":"news","status":"completed","sources":[{"url":"https://www.bbc.co.uk/news/articles/c6e9kklepmvgo?at_medium=RSS&at_campaign=rss","feed":"bbc_news"}]},{"module_id":"email","status":"unavailable"}]}
```

O trecho mostra campos e valores de cenas reais; as demais cenas e metadados foram omitidos apenas na documentação. A fonte externa OpenAI observada foi `https://openai.com/index/global-post-election-report` (publicação de 2026-12-17). Dados locais do banco principal foram consultados somente para contagens: 51 tarefas, nenhuma ativa e nenhum objetivo ativo; o payload acima foi produzido em banco de integração descartável e, portanto, exibe coleções vazias legítimas.

Suíte focada com rede: **39 passed em 44,57 s**. Após o último ajuste de configuração/cache: `tests/events`: **20 passed em 17,31 s**. `manage.py check`, `compileall` e `git diff --check` aprovados. Regressão geral EVT-02-RES: **742 coletados, 620 passed, 26 skipped, 35 failed, 61 errors em 516,87 s**. O total coincide com o baseline anterior. Na rodada atual, as 61 exceções estão nas fixtures Spector que exigem a lista de migrações 1–18; a primeira falha é `tests/integration/test_phase19_e2e_observability.py::test_etapa1_integrated_offline_e2e_pyramid`, pela mesma expectativa. Entre as 35 falhas atuais há `tests/intelligence/test_routing.py::test_quota_source_differentiated`, testes Spector, `tests/test_orchestrator_adapter.py`, voz e ferramentas; a lista completa está em `/tmp/oros_evt02_res_regression.txt`. Nenhuma falha/erro está em `tests/events`.

O relatório do baseline preservou categorias e totais, não os 96 identificadores. Portanto a identidade exata de cada falha histórica não pode ser comparada; a causa dominante e alguns identificadores conhecidos coincidem, e não há regressão comprovada nos caminhos EVT-01/02, mas a ausência de regressões em todos os módulos não está demonstrada. `EVT-01-VAL-SYSTEM` e `EVT-01-VAL-VOICE` continuam abertos. EVT-03 não iniciada.

Fontes e termos: [OpenAI News RSS](https://openai.com/news/rss.xml), [NASA RSS](https://www.nasa.gov/rss-feeds/), [Open-Meteo Terms](https://open-meteo.com/en/terms), [Open-Meteo Pricing](https://open-meteo.com/en/pricing).
