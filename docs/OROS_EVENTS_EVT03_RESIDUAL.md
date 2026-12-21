# EVT-03.1 — validação residual e handoff ao Design Lab

EVT-03.2 suspensa até `OROS_DESIGN_SPEC`. Nenhum layout, tema, animação ou framework foi adicionado nesta rodada.

## Frontend e integração

O frontend é uma SPA HTML/CSS/JavaScript em `frontend/index.html`, inicializada por `frontend/js/main.js`. `shell.js` controla rotas, Presence, preferências e ciclo de views; `store.js` mantém estado e preferências; `api-client.js` oferece fetch/CSRF. `studio-catalog.js` registra temas; `css/tokens.css` define tokens e variantes via `data-theme`; `shell.js` aplica a escolha. `luminous-orb.js`, `boot-welcome.js`, `presentation-overlay.js`, `realtime-voice.js` e `motion.js` são componentes existentes reutilizáveis, sujeitos à especificação visual futura.

O `PresentationController` está em `frontend/js/event-presentation.js`, montado por `main.js`. Consome `PresentationPayload` v1 da API autenticada `/api/events/executions/<id>`, recebe snapshots por `/api/observability/events/stream`, reconsulta ao reconectar e usa `/cancel` para interromper coleta. Não reproduz TTS. Os pontos de integração futuros são o registro `scenes`, o renderer genérico, os tokens de CSS e o pipeline de TTS existente, após aprovação visual.

Busca textual no frontend/backend não encontrou arquivos ou componentes originais identificados como **WOR-E**. O plano `OROS_EVENTS/EVT-03_Frontend.md` o menciona para SVG e integração, mas não fornece asset. Portanto, origem, licença e inventário dos assets originais dependem do pacote do Design Lab; não substituí por arte nova.

## Verificações

- Chromium headless abriu o frontend estático em `127.0.0.1:8765`; captura [oros_evt03_browser.png](/tmp/oros_evt03_browser.png) mostra o boot existente e o launcher “Eventos”. O boot cobriu a superfície da apresentação no momento da captura. O servidor estático não expõe a API Django, portanto esta não é prova visual ponta a ponta do controller.
- Suíte focada: 24 testes backend/EventBus aprovados; 4 testes frontend aprovados; `manage.py check` sem problemas.
- A espera anterior na fila foi observada em uma tentativa com rede: execução permaneceu `pending` até o timeout de 20 s e o teardown a cancelou com módulos ainda `pending`. Repetições isoladas passaram (seis cruzamentos, 9/4 snapshots). Não há evidência suficiente para atribuir a espera ao RSS; fila/runtime e concorrência de inicialização permanecem hipóteses. Nenhuma mudança especulativa foi feita.
- Regressão global atualizada em 2026-12-18: 748 coletados, 609 aprovados, 26 ignorados, 52 falhas, 61 erros. A comparação por identificador está em [EVT-03-REGRESSION-COMPARISON.csv](validation/EVT-03-REGRESSION-COMPARISON.csv); causa agregada e classificação constam em [EVT-03-CONFIG-AND-IMMERSION.md](validation/EVT-03-CONFIG-AND-IMMERSION.md). A suíte `tests/events` passou focada (26 testes), embora seis de seus casos tenham falhado sob carga na suíte global e passado isolados.

Critérios pendentes: inspeção da apresentação em navegador com API Django isolada; causa reproduzível da espera na fila; regressão global comparada por IDs; `EVT-01-VAL-SYSTEM` e `EVT-01-VAL-VOICE`. EVT-01/02 seguem sem aceite integral. Aguardar `OROS_DESIGN_SPEC` antes de EVT-03.2.
