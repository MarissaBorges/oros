# OROS-EVT — Fase A: auditoria e fundação compartilhada

Data: 2026-12-20. Esta entrega não conclui OROS-EVT nem a EVT-03. As pendências visuais e físicas da EVT-03 permanecem no registro anterior; nenhuma janela de apresentação nem monitor físico foi aberto nesta sessão.

## Estado encontrado

- O EventBus, `EventRunner`, payload `PresentationPayload` v1, persistência SQLite, cancelamento e launcher são a infraestrutura existente. O runner já fornece dados locais para welcome, motivation, daily tasks, weekly focus e progress; RSS autorizado para news/technology. Não há chamada ao LLM nesse fluxo.
- `email`, `calendar` e `weather` aparecem como módulos, mas o runner os reporta como não configurados/indisponíveis. Não foi localizado provedor de calendário, e-mail ou clima no backend. Não adicionar fixtures à produção.
- `event-presentation.js` era um renderer procedural por `module_id`, sem lifecycle de cena. `event-intro.js` reutiliza o núcleo e loaders existentes. O tema vem dos tokens CSS em `frontend/css/tokens.css`; `--accent-hex`, `--secondary-hex`, superfícies, texto e bordas já existem. Preferências globais persistem em `data/user.json` via `backend/user_prefs.py`; `dashboardConfig.operatorName` existe no store frontend e já é editável na Config, mas não faz parte do payload de apresentação.
- `backend/observability/tracing` e o EventBus são os mecanismos existentes de observabilidade. O TTS e voz ficam em `backend/voice.py`, `backend/speech/` e `frontend/js/realtime-voice.js`; áudio local existe no frontend, mas não foi localizado bridge MPRIS/PipeWire de visualização espectral para Music.
- `OROS_DESIGN_SPEC/` contém protótipos HTML para os 12 módulos, além de `carregamento_nucleo_oros.html` e `motion_brandbook_load.html`. O protótipo Horizon inclui controles e conteúdo demonstrativo no próprio arquivo; esses elementos não devem ser expostos na apresentação. As amostras demonstrativas não são dados de produção.

## Inventário de referência e integração

| Módulo | Referência encontrada | Base de dados/serviço encontrado | Estado após Fase A |
|---|---|---|---|
| M01 Boot & Ignition | `carregamento_nucleo_oros.html`, `motion_brandbook_load.html` | `mountLuminousOrb`, `mountOrosLoader`, `mountOrosHorizontalLoader` | Implementação atual preservada; validação visual EVT-03 continua pendente |
| M02 Welcome Horizon | `OROS_Welcome_Horizon.html` | evento/título e narração determinística; `dashboardConfig.operatorName` existe no store frontend, ausente do payload | Não implementado; integrar preferência existente no renderer sem criar uma segunda fonte |
| M03 Weather & Location | `OROS_Weather_Atmosphere_V21.html` | nenhum provedor de clima encontrado | Bloqueado por integração autorizada |
| M04 News | `OROS_News_Editorial.html` | RSS BBC e ferramenta de pesquisa OROS | Dados existem; renderer editorial não implementado |
| M05 Technology Radar | `OROS_Technology_Radar_V1.html` | RSS OpenAI e ferramenta de pesquisa OROS | Dados existem; renderer editorial não implementado |
| M06 Email Relay + Dispatch | `OROS_Email_Relay_V3.html` | nenhum provedor autorizado/configurado | Bloqueado por integração |
| M07 Calendar Chronos + Orbit | `OROS_Calendar_Chronos_V11.html` | nenhum provedor de agenda encontrado | Bloqueado por integração |
| M08 Daily Tasks Blueprint | `OROS_Daily_Tasks_Blueprint_V3.html` | repositório local de tarefas; sem grafo arquitetônico explícito localizado | Só tarefas existem; não fabricar arquitetura/dependências |
| M09 Weekly Focus Pathfinder | `OROS_Weekly_Focus_Pathfinder_V11.html` | objetivos de foco ativos | Dados-base existem; renderer 3D não implementado |
| M10 Progress Pulse | `OROS_Progress_Pulse_V11.html` | tarefas e objetivos locais, sem histórico de commits por projeto encontrado no runner | Dados parciais; contribuição por tipo precisa de fonte real |
| M11 Motivation Adaptive Journey | `OROS_Motivation_Adaptive_V1.html` | template determinístico atual; TTS existente fora do presentation runner | Renderer e sincronização não implementados |
| M12 Music Harmonic Universe | `OROS_Music_Harmonic_V11.html` | player local/áudio; sem MPRIS/PipeWire bridge espectral encontrado | Renderer e fonte FFT real não implementados; Orbit ausente por decisão |

## Alteração da Fase A

- Adicionado `EventSceneManager`, um lifecycle pequeno e compartilhado (`mount`, `enter`, `update`, `updateTheme`, `pause`, `resume`, `exit`, `destroy`) integrado ao renderer existente, sem mudar contratos nem payloads.
- A cena permanece montada entre atualizações do mesmo módulo; a troca ou fechamento chama `exit`/`destroy` e limpa seu container. Os módulos ainda existentes usam um adaptador para o renderer atual. Isso é infraestrutura, não aprovação cinematográfica desses módulos.
- Substituído o elemento progress por `SceneIndicator` compartilhado, com estados concluída/atual/próxima e geometria responsiva derivada do indicador Horizon. A lista representa as cenas presentes no payload efetivo.
- M01, efeitos de introdução, launcher, Config, persistência de preferências, cenas informativas e protótipos não foram redesenhados nesta fase.

## Evidências e pendências

- Antes: `tests/events` 28 passed; `node tests/frontend/test_event_presentation.mjs` 5 passed.
- Depois: apresentação frontend 7 passed; `node --check frontend/js/event-presentation.js`, `node --check frontend/js/event-scene-manager.js` e `git diff --check` passaram.
- Diferença em relação aos protótipos: nenhum dos layouts de cenas informativas foi ainda implementado. O indicador segue a geometria Horizon, mas não houve captura visual conectada; a aceitação estética permanece do usuário.
- Não houve regressão global nesta fase; não foi executada novamente por a alteração tocar apenas a apresentação JS. Nenhum teste físico foi executado.
- Riscos restantes: contrato de perfil para saudação personalizada; provedores autorizados para clima/e-mail/agenda; fontes reais para atividade Git e áudio espectral; ciclo de transição cinematográfica e previews por módulo ainda não estão implementados. EVT-03 mantém seus próprios testes físicos/visuais pendentes.

## Próximos blocos

1. Fase B começa por Welcome, conectando `dashboardConfig.operatorName` existente, e News/Technology; Weather somente após confirmação de provider/contrato disponível. Implementar cada módulo contra seu HTML de referência, com preview usando o mesmo renderizador.
2. E-mail e Calendar aguardam integração autorizada; não construir telas com conteúdo substituto.
3. Fases C–E continuam conforme o plano do usuário, e os módulos sem fontes reais ficam indisponíveis de forma explícita.

## Phase B audit correction (2026-12-21)

Phase B re-audited the implementation and prototypes. The earlier provider-coverage statements in this Phase A inventory are superseded: Weather already uses the Open-Meteo `WeatherSource`; News and Technology use EventRunner RSS/public-source collection (with optional configured/authorized sources); Email and Calendar use the existing read-only Google Workspace flow and CalendarSync. Their real field coverage and limitations are documented in `OROS_EVENTS_CINEMATIC_PHASE_B.md`. Boot & Ignition is part of the Presentation Shell, not a content collection module. The approved Cortex prototype is present at `OROS_DESIGN_SPEC/OROS_Cortex_Living_Mind_V11.html`; existing automation, CLI, project, research, service/health and background-task sources are inventoried in Phase B, but no unified Cortex snapshot/provider exists. This correction does not claim visual integration or provider completeness.
