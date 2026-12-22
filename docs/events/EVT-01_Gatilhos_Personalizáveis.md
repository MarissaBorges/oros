> **Status:** IMPLEMENTADO (2026-12-22)

Etapa 01 — Gatilhos personalizáveis
EVT-01
O objetivo desta etapa é criar uma infraestrutura genérica capaz de identificar acontecimentos, avaliar condições e emitir solicitações de execução de eventos.

Ainda não implementaremos a busca de notícias, leitura de e-mails ou apresentações animadas.
EVT-01.1 — Auditoria da infraestrutura existente
Antes de escrever código, o agente deverá identificar os mecanismos existentes que podem ser reutilizados.
Componente	O que investigar
Runtime	Entrada e encaminhamento de solicitações
Speech/STT	Reconhecimento de comandos verbais
Scheduler	Agendamentos e tarefas em background
Persistência	Armazenamento de configurações
Activities	Registro e rastreamento de eventos
Guardian	Permissões e segurança
Presence	Comunicação com o ambiente gráfico
Sistema operacional	Sinais de sessão e bloqueio
O objetivo é evitar duplicação de responsabilidades e aproveitar a arquitetura existente.
EVT-01.2 — Registro de gatilhos
Criar um contrato padronizado para representar qualquer gatilho configurado pelo usuário.

Cada gatilho deverá possuir identificador, nome, tipo, parâmetros, condições, estado de ativação, evento associado e histórico de acionamentos.

Exemplo de configuração:
id: arrival_trigger
name: Retorno ao computador
enabled: true

event_id: arrival

triggers:
  - type: voice
    phrases:
      - "oros cheguei"
      - "oros voltei"
      - "oros estou de volta"

  - type: system
    signal: session_unlocked

conditions:
  minimum_locked_seconds: 1800
  cooldown_seconds: 7200
  require_active_session: true
  respect_do_not_disturb: true


Nesse exemplo, o tempo mínimo de bloqueio deve ser aplicado ao gatilho de sistema, não ao comando verbal explícito.

As configurações deverão ser persistentes e sobreviver à reinicialização do OROS.
EVT-01.3 — Tipos de gatilhos
Voice Trigger

Reconhecimento de frases e aliases configuráveis.
Oros, cheguei

Text Trigger

Ativação pelo chat ou entrada textual.
Oros, iniciar briefing

System Trigger

Acontecimentos do sistema operacional.
session_unlocked

Schedule Trigger

Horários e recorrências utilizando o scheduler.
Segunda a sexta, às 07:00

Manual Trigger

Ativação por interface, atalho ou API.
Executar evento Cheguei

Internal Trigger

Acontecimentos emitidos pelos componentes do OROS.
agent.task_completed


Os gatilhos verbais devem utilizar correspondência determinística, normalização textual e aliases cadastrados. Não deve haver consumo de tokens para identificar uma frase predefinida.

Se nenhuma frase corresponder a um gatilho, a solicitação seguirá normalmente para o runtime do OROS.
EVT-01.4 — Integração com o sistema operacional
Para o ambiente Linux, investigar a utilização de D-Bus, systemd-logind e os sinais disponibilizados pelo compositor ou bloqueador de tela.
Sinal	Significado
system.session_started	Sessão iniciada
system.session_locked	Tela bloqueada
system.session_unlocked	Tela desbloqueada
system.suspend	Sistema entrando em suspensão
system.resume	Retorno da suspensão
system.idle_started	Inatividade detectada
system.idle_ended	Retorno da atividade
oros.started	Inicialização do OROS
Esses identificadores representam o contrato interno proposto. Os adaptadores deverão converter os sinais reais do Linux para esse padrão.

Não utilizar monitoramento contínuo por polling quando houver sinais nativos disponíveis.
EVT-01.5 — Motor de condições
Os gatilhos deverão aceitar condições configuráveis para evitar ativações indevidas ou excessivas.
Simulador de gatilho

Evento: Cheguei · Desbloqueio da tela[x] Gatilho habilitado
Tempo mínimo de ausência30 min

Intervalo entre ativações120 min

Simular condições do sistema
Tempo que a tela ficou bloqueada45 min

Tempo desde a última ativação180 min

[ ] Modo não perturbe ativo
[ ] Aplicativo em tela cheia
Evento autorizado
Todas as condições foram satisfeitas.


Esse simulador demonstra como as condições deverão funcionar, sem depender de qualquer modelo de linguagem.

O sistema também deverá possuir deduplicação de sinais, proteção contra execuções simultâneas indevidas, prevenção de ciclos entre eventos internos e controle de frequência.
EVT-01.6 — Dispatcher e contrato de saída
Quando um gatilho for autorizado, ele deverá emitir uma solicitação estruturada.
{
  "schema_version": 1,
  "activation_id": "act_001",
  "event_id": "arrival",
  "trigger_id": "arrival_trigger",
  "source": "system.session_unlocked",
  "status": "accepted",
  "context": {
    "locked_duration_seconds": 2700,
    "session_active": true
  },
  "conditions": {
    "passed": true,
    "cooldown_passed": true
  },
  "trace_id": "trace_001"
}


Na primeira etapa, essa solicitação poderá ser recebida por um consumidor de teste, sem executar a rotina real.
Fluxo da primeira etapa
#chatgpt-mermaid-_r_4u0_{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;fill:rgb(237, 237, 237);}@keyframes edge-animation-frame{from{stroke-dashoffset:0;}}@keyframes dash{to{stroke-dashoffset:0;}}#chatgpt-mermaid-_r_4u0_ .edge-animation-slow{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 50s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-_r_4u0_ .edge-animation-fast{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 20s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-_r_4u0_ .error-icon{fill:rgb(48, 48, 48);}#chatgpt-mermaid-_r_4u0_ .error-text{fill:rgb(237, 237, 237);stroke:rgb(237, 237, 237);}#chatgpt-mermaid-_r_4u0_ .edge-thickness-normal{stroke-width:1px;}#chatgpt-mermaid-_r_4u0_ .edge-thickness-thick{stroke-width:3.5px;}#chatgpt-mermaid-_r_4u0_ .edge-pattern-solid{stroke-dasharray:0;}#chatgpt-mermaid-_r_4u0_ .edge-thickness-invisible{stroke-width:0;fill:none;}#chatgpt-mermaid-_r_4u0_ .edge-pattern-dashed{stroke-dasharray:3;}#chatgpt-mermaid-_r_4u0_ .edge-pattern-dotted{stroke-dasharray:2;}#chatgpt-mermaid-_r_4u0_ .marker{fill:rgb(175, 175, 175);stroke:rgb(175, 175, 175);}#chatgpt-mermaid-_r_4u0_ .marker.cross{stroke:rgb(175, 175, 175);}#chatgpt-mermaid-_r_4u0_ svg{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;}#chatgpt-mermaid-_r_4u0_ p{margin:0;}#chatgpt-mermaid-_r_4u0_ .label{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";color:rgb(237, 237, 237);}#chatgpt-mermaid-_r_4u0_ .cluster-label text{fill:rgb(237, 237, 237);}#chatgpt-mermaid-_r_4u0_ .cluster-label span{color:rgb(237, 237, 237);}#chatgpt-mermaid-_r_4u0_ .cluster-label span p{background-color:transparent;}#chatgpt-mermaid-_r_4u0_ .label text,#chatgpt-mermaid-_r_4u0_ span{fill:rgb(237, 237, 237);color:rgb(237, 237, 237);}#chatgpt-mermaid-_r_4u0_ .node rect,#chatgpt-mermaid-_r_4u0_ .node circle,#chatgpt-mermaid-_r_4u0_ .node ellipse,#chatgpt-mermaid-_r_4u0_ .node polygon,#chatgpt-mermaid-_r_4u0_ .node path{fill:rgb(9, 23, 44);stroke:rgb(31, 78, 148);stroke-width:1px;}#chatgpt-mermaid-_r_4u0_ .rough-node .label text,#chatgpt-mermaid-_r_4u0_ .node .label text,#chatgpt-mermaid-_r_4u0_ .image-shape .label,#chatgpt-mermaid-_r_4u0_ .icon-shape .label{text-anchor:middle;}#chatgpt-mermaid-_r_4u0_ .node .katex path{fill:#000;stroke:#000;stroke-width:1px;}#chatgpt-mermaid-_r_4u0_ .rough-node .label,#chatgpt-mermaid-_r_4u0_ .node .label,#chatgpt-mermaid-_r_4u0_ .image-shape .label,#chatgpt-mermaid-_r_4u0_ .icon-shape .label{text-align:center;}#chatgpt-mermaid-_r_4u0_ .node.clickable{cursor:pointer;}#chatgpt-mermaid-_r_4u0_ .root .anchor path{fill:rgb(175, 175, 175)!important;stroke-width:0;stroke:rgb(175, 175, 175);}#chatgpt-mermaid-_r_4u0_ .arrowheadPath{fill:rgb(175, 175, 175);}#chatgpt-mermaid-_r_4u0_ .edgePath .path{stroke:rgb(175, 175, 175);stroke-width:1px;}#chatgpt-mermaid-_r_4u0_ .flowchart-link{stroke:rgb(175, 175, 175);fill:none;}#chatgpt-mermaid-_r_4u0_ .edgeLabel{background-color:rgb(0, 0, 0);text-align:center;}#chatgpt-mermaid-_r_4u0_ .edgeLabel p{background-color:rgb(0, 0, 0);}#chatgpt-mermaid-_r_4u0_ .edgeLabel rect{opacity:0.5;background-color:rgb(0, 0, 0);fill:rgb(0, 0, 0);}#chatgpt-mermaid-_r_4u0_ .labelBkg{background-color:rgba(0, 0, 0, 0.5);}#chatgpt-mermaid-_r_4u0_ .cluster rect{fill:rgb(48, 48, 48);stroke:rgba(255, 255, 255, 0.15);stroke-width:1px;}#chatgpt-mermaid-_r_4u0_ .cluster text{fill:rgb(237, 237, 237);}#chatgpt-mermaid-_r_4u0_ .cluster span{color:rgb(237, 237, 237);}#chatgpt-mermaid-_r_4u0_ div.mermaidTooltip{position:absolute;text-align:center;max-width:200px;padding:2px;font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:12px;background:rgb(48, 48, 48);border:1px solid rgba(255, 255, 255, 0.15);border-radius:2px;pointer-events:none;z-index:100;}#chatgpt-mermaid-_r_4u0_ .flowchartTitleText{text-anchor:middle;font-size:18px;fill:rgb(237, 237, 237);}#chatgpt-mermaid-_r_4u0_ rect.text{fill:none;stroke-width:0;}#chatgpt-mermaid-_r_4u0_ .icon-shape,#chatgpt-mermaid-_r_4u0_ .image-shape{background-color:rgb(0, 0, 0);text-align:center;}#chatgpt-mermaid-_r_4u0_ .icon-shape p,#chatgpt-mermaid-_r_4u0_ .image-shape p{background-color:rgb(0, 0, 0);padding:2px;}#chatgpt-mermaid-_r_4u0_ .icon-shape .label rect,#chatgpt-mermaid-_r_4u0_ .image-shape .label rect{opacity:0.5;background-color:rgb(0, 0, 0);fill:rgb(0, 0, 0);}#chatgpt-mermaid-_r_4u0_ .label-icon{display:inline-block;height:1em;overflow:visible;vertical-align:-0.125em;}#chatgpt-mermaid-_r_4u0_ .node .label-icon path{fill:currentColor;stroke:revert;stroke-width:revert;}#chatgpt-mermaid-_r_4u0_ .node .neo-node{stroke:rgb(31, 78, 148);}#chatgpt-mermaid-_r_4u0_ [data-look="neo"].node rect,#chatgpt-mermaid-_r_4u0_ [data-look="neo"].cluster rect,#chatgpt-mermaid-_r_4u0_ [data-look="neo"].node polygon{stroke:url(#chatgpt-mermaid-_r_4u0_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-_r_4u0_ [data-look="neo"].swimlane.cluster rect{filter:none;}#chatgpt-mermaid-_r_4u0_ [data-look="neo"].node path{stroke:url(#chatgpt-mermaid-_r_4u0_-gradient);stroke-width:1px;}#chatgpt-mermaid-_r_4u0_ [data-look="neo"].node .outer-path{filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-_r_4u0_ [data-look="neo"].node .neo-line path{stroke:rgb(31, 78, 148);filter:none;}#chatgpt-mermaid-_r_4u0_ [data-look="neo"].node circle{stroke:url(#chatgpt-mermaid-_r_4u0_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-_r_4u0_ [data-look="neo"].node circle .state-start{fill:#000000;}#chatgpt-mermaid-_r_4u0_ [data-look="neo"].icon-shape .icon{fill:url(#chatgpt-mermaid-_r_4u0_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-_r_4u0_ [data-look="neo"].icon-shape .icon-neo path{stroke:url(#chatgpt-mermaid-_r_4u0_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-_r_4u0_ .node text{font-size:14px;font-weight:600;letter-spacing:normal;fill:rgb(153, 206, 255);}#chatgpt-mermaid-_r_4u0_ .edgeLabels text{font-size:13px;font-weight:600;letter-spacing:-0.08px;fill:rgb(153, 206, 255);}#chatgpt-mermaid-_r_4u0_ .node tspan[font-weight="normal"],#chatgpt-mermaid-_r_4u0_ .edgeLabels tspan[font-weight="normal"]{font-weight:600;}#chatgpt-mermaid-_r_4u0_ .edgeLabel .label rect{opacity:1;rx:13px;ry:13px;fill:rgb(0, 14, 26);stroke:rgb(26, 62, 95);stroke-width:1px;}#chatgpt-mermaid-_r_4u0_ .node rect,#chatgpt-mermaid-_r_4u0_ .node circle,#chatgpt-mermaid-_r_4u0_ .node ellipse,#chatgpt-mermaid-_r_4u0_ .node polygon,#chatgpt-mermaid-_r_4u0_ .node path{fill:rgb(0, 40, 77);stroke:rgba(255, 255, 255, 0.1);stroke-width:1px;}#chatgpt-mermaid-_r_4u0_ .node rect{rx:16px;ry:16px;}#chatgpt-mermaid-_r_4u0_ .mermaid-decision .label-container{fill:rgb(0, 14, 26);stroke:rgb(26, 62, 95);stroke-dasharray:2,2;}#chatgpt-mermaid-_r_4u0_ .edgePaths .flowchart-link{stroke:rgb(175, 175, 175);stroke-width:1px;stroke-linecap:round;stroke-linejoin:round;}#chatgpt-mermaid-_r_4u0_ .marker{fill:rgb(175, 175, 175);stroke:rgb(175, 175, 175);}#chatgpt-mermaid-_r_4u0_ :root{--mermaid-font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";}Receber sinalNormalizar sinalGatilho cadastrado?Fluxo normal ou ignorar sinalGatilho habilitado?Registrar supressãoAvaliar condiçõesAutorizado?Verificar duplicidadeDisparo duplicado?Emitir ativaçãoConsumidor de testeRegistrar evidênciaNãoSimNãoSimNãoSimSimNão





Critérios de aceite — Etapa 01
Gate de validação EVT-01
0/10
[ ] Criar, editar, listar, habilitar, desabilitar e excluir gatilhos pela API.
[ ] Persistir configurações após reinicialização.
[ ] Reconhecer frases e aliases sem utilizar LLM.
[ ] Preservar o fluxo normal de conversação.
[ ] Detectar bloqueio e desbloqueio reais da sessão Linux.
[ ] Executar gatilhos manuais e agendados.
[ ] Validar condições, cooldown e deduplicação.
[ ] Registrar ativações aceitas, rejeitadas e seus motivos.
[ ] Impedir acesso ou alteração não autorizada dos gatilhos.
[ ] Executar testes unitários e de integração com evidências reais.
Não iniciar EVT-02 enquanto houver critérios obrigatórios sem evidência de aceite.
