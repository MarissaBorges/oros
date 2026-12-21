# OROS Events — abertura visual e janela imersiva (2026-12-18)

## Escopo e estado

Implementação incremental da abertura de eventos na SPA existente. **Aceite visual e nativo parcial**: animação inspecionada em Chromium headless; abertura e fechamento da janela real passaram com suspensão desligada. Fullscreen visual, DPMS e restauração após falha ainda não foram validados fisicamente. EVT-01-VAL-SYSTEM e EVT-01-VAL-VOICE permanecem pendentes. Cenas informativas não foram redesenhadas.

## Fontes de verdade e decisões

- `OROS_DESIGN_SPEC/carregamento_nucleo_oros.html`: `mountOrosLoader`, sequência de 6,4 s, copiada para `frontend/js/event-motion-reference.js` sem alterar a geometria do canvas. Após ignição, `mountLuminousOrb` do Dashboard mostra o núcleo original até a transição.
- `OROS_DESIGN_SPEC/motion_brandbook_load.html`: o arquivo fornece `stream`, `lattice`, `flux`, `harmonic`. O operador confirmou usar essas quatro variantes. O arquivo não contém implementações chamadas DNA Helix, Tree of Life, Vortex ou Energy Wave.
- Dissolve + Expansion: a camada do núcleo perde opacidade e foco, enquanto 48 partículas com cores do tema se expandem. A camada é destruída após 950 ms. Movimento reduzido salta a sequência.
- Tema: canvases leem `--accent-hex` e `--secondary-hex`; observador atualiza as cores ao trocar o tema. Partículas usam os mesmos tokens CSS.
- Hyprland 0.57.2: eDP-1 (340 × 190 mm) e HDMI-A-1 LG (600 × 340 mm), ambos ativos na inspeção. `auto` escolhe a maior área física, HDMI-A-1 nesta máquina; escolha manual fica em Config. Comandos usam `hyprctl eval` da versão instalada. Nenhum comando DPMS foi executado nesta sessão.
- Chrome Stable está instalado. O launcher usa `--app`, perfil temporário isolado e `--start-fullscreen` opcional. Move a janela pelo PID para o monitor escolhido. A mesma janela recebe eventos seguintes por SSE sem novo boot. O processo de guarda restaura DPMS após falha do Chrome ou backend; fechamento explícito também restaura.

## Integração

- `EventRunner._run` inicia a janela ao começar a coleta; o frontend abre a execução do URL e consome `event.execution.started`/`event.execution.updated` pelo SSE existente. A primeira cena aguardada e a ignição controlam a transição. Eventos seguintes mantêm o mesmo documento.
- `event_presentation_close` encerra somente a janela dedicada; `event_presentation_monitors` lista saídas locais para Config. Ambos exigem sessão local. A API de execução e sua autorização permanecem as existentes.
- Preferências persistidas em `data/user.json`: `eventLoaderVersion`, `eventLoaderIndicator`, `eventFullscreen`, `eventSuspendSecondary`, `eventDisplayMonitor`. Valores de versão, indicador e nome de saída são validados. Suspensão é opt in e desligada por padrão.
- Previews da nova aba Apresentações usam as mesmas funções de canvas da abertura. O preview da sequência completa é contido no painel e não chama Chrome nem DPMS.

## Arquivos desta etapa

`frontend/js/event-motion-reference.js`, `frontend/js/event-intro.js`, `frontend/js/event-presentation.js`, `frontend/css/event-presentation.css`, `frontend/js/views/config.js`, `frontend/js/store.js`, `backend/events/presentation_window.py`, `backend/events/presentation_guard.py`, `backend/events/event_runner.py`, `backend/user_prefs.py`, `backend/views.py`, `backend/urls.py`, `tests/events/test_presentation_window.py`, `tests/events/test_event_visual_prefs.py`, `.session-manager/TASKS.md` e `.session-manager/SESSION.md`. Mudanças concorrentes prévias nesses arquivos foram preservadas.

## Evidências e testes

- Chromium headless estático, sem dados pessoais ou API: captura de formação `/tmp/oros_evt03_visual_probe.png`; captura após transição `/tmp/oros_evt03_reveal_probe.png` mostra a cena sem núcleo. Captura de variante horizontal `/tmp/oros_evt03_original_core.png` mostra o indicador; em tempo virtual do headless a ignição não ocorreu, portanto não prova o quadro do núcleo original.
- Teste real não destrutivo: `PresentationWindow.open("exe_visual_probe")` retornou `True`, `_position` localizou o cliente Chrome via Hyprland e o processo foi encerrado por `close()`. Ambos os monitores continuaram com `dpmsStatus=true` após o teste. O URL de teste apontava para execução inexistente e não valida o conteúdo de uma apresentação.
- `tests/events` + EventBus: 28 aprovados após os testes de escolha de monitor, cancelamento prévio e comando DPMS. `tests/frontend/test_event_presentation.mjs`: 4 aprovados. `manage.py check`, `node --check` e `git diff --check` passaram antes do último ajuste.
- A regressão global permanece pendente e deve ser comparada por identificador ao baseline 742 coletados, 620 aprovados, 26 ignorados, 35 falhas e 61 erros.

## Pendências de aceite

1. Confirmar visualmente fullscreen no HDMI-A-1, sessão Chrome anterior intacta e segunda apresentação na mesma janela. Abertura/fechamento reais e chamada de posicionamento passaram, sem confirmação visual da posição.
2. Validar DPMS off/on real e recuperação após término inesperado do Chrome e backend. Não habilitar suspensão como padrão antes dessa evidência.
3. Testar ativação real por voz/agendamento/sistema depois das pendências físicas da EVT-01. Os caminhos manuais/textuais/EventBus da EVT-02 continuam válidos.
4. Verificar visualmente a troca entre ignição e núcleo do Dashboard em tempo real, além dos previews da Config com a API conectada.
5. Implementar previews visuais para todas as opções antigas de Boot, Animações e Dashboard. A implementação atual cobre as novas opções de apresentação, mas o inventário abaixo mostra controles antigos ainda textuais.

## Inventário crítico da Config e propostas para aprovação

| Área | Sem preview suficiente hoje | Proposta sujeita a aprovação |
|---|---|---|
| Boot e Núcleo | A maioria dos boots tem apenas botão “Testar”; estilos de boas-vindas e presets do núcleo são cartões de texto. `mountLuminousOrb` ignora atualmente o parâmetro `preset`, então as quatro escolhas de núcleo não produzem geometrias distintas nesse componente. | Resolver o contrato dos presets antes de mostrar quatro previews potencialmente enganosos; depois, galeria com replay embutido usando o boot e o núcleo reais. Agrupar “Boot” e “Boas-vindas” em uma jornada de abertura. |
| Animações | Logo tem palco real; imersão, entradas, hover, cursor, atmosfera e algumas transições são chips/cartões textuais ou dependem de teste fora da opção. | Preview vivo por dimensão, com um único controle de intensidade na superfície principal; velocidade, blur e brilho em Avançado. |
| Dashboard | Estilos de capa, layouts e blocos são descrições; a ordem de widgets tem efeito no Dashboard, mas não miniatura antes de aplicar. | Miniatura de composição com dados locais seguros e acesso ao Dashboard completo; agrupar presets de layout semelhantes. |

**Sugestões para aprovação, ainda não aplicadas:** reduzir layouts quase equivalentes (Cockpit/Balanced/2 Colunas), unificar as duas escolhas de estilo de boas-vindas, mover ajustes finos de blur/opacidade/saturação/brilho para Avançado. Adicionar, em uma etapa posterior, presets de identidade que combinem tema, núcleo, abertura e movimento em uma escolha visual coerente. Preservar controle de movimento reduzido e opção de desligar suspensão do monitor em primeiro nível.
