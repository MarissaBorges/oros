> **Status:** IMPLEMENTADO (2026-12-22)

Etapa 03 — Frontend personalizável e apresentações
EVT-03 · Dependência: EVT-02 validadaNesta etapa construiremos a experiência audiovisual inspirada no KOBI, com identidade própria do OROS.

O frontend será responsável por transformar os dados estruturados em apresentações animadas, interativas e sincronizadas com a voz.
EVT-03.1 — Identidade visual


Núcleo visual
Presença, voz e estado do OROS.


Informações ambientais
Clima e localização.


Radar informativo
Notícias e tecnologia.


Planejamento e progresso
Tarefas, metas e projetos.

Referências estéticas para o desenvolvimento, não telas já implementadas do OROS.A identidade deverá privilegiar animações suaves, fundos escuros, iluminação discreta, elementos vetoriais, hierarquia visual clara e transições coerentes.
EVT-03.2 — Biblioteca de cenas
Cada módulo do backend poderá possuir uma cena especializada.
Cena	Comportamento visual
Welcome	Inicialização animada e saudação
Weather	Chuva, nuvens, sol e previsão
Location	Mapa com aproximação e marcadores
News	Manchetes e carrossel interativo
Technology	Radar de novidades tecnológicas
Email	Cartões de mensagens prioritárias
Calendar	Timeline de compromissos
Tasks	Revelação sequencial de tarefas
Progress	Gráficos e indicadores animados
Motivation	Tipografia e transições cinematográficas
Music	Player e visualizador de áudio
System	Indicadores de CPU, GPU e memória
Generic	Apresentação de módulos sem cena especializada
As cenas deverão ser componentes reutilizáveis. Não serão desenvolvidas individualmente para cada evento.
EVT-03.3 — Presentation Controller
Criar um controlador responsável pela sequência das cenas, sincronização com a voz, navegação e estado de reprodução.
Timeline audiovisual
Evento Cheguei · Exemplo ilustrativo
A troca de cenas deverá acompanhar os eventos reais de reprodução do áudio, não apenas temporizadores fixos.

Caso o TTS não disponibilize timestamps por palavra, utilizaremos segmentos de narração associados a marcadores visuais.
EVT-03.4 — Modos de apresentação
Compact

Interface discreta integrada à barra do sistema.


Showcase

Janela flutuante com apresentações detalhadas.


Immersive

Experiência audiovisual em tela cheia.



Os três modos deverão utilizar o mesmo controlador e a mesma biblioteca de cenas, evitando duplicação de lógica.
EVT-03.5 — Events & Presentation Studio
Criar uma área na interface do OROS dedicada ao gerenciamento completo dos eventos.
Events Studio
Conceito
Nome do evento
GatilhosMódulosVisual

Frase de ativação
[x] Ativar ao desbloquear o computador
[x] Permitir ativação manual
 Exportar configuração
Esse editor será a interface final das três etapas: gerenciamento dos gatilhos, composição dos módulos e personalização visual.
EVT-03.6 — Desempenho e integração
Considerando a GTX 1650 de 4 GB e a execução de modelos locais, a interface deverá ser leve e não competir desnecessariamente com a inferência.
Tecnologia	Aplicação
CSS Animations	Transições e efeitos
SVG	WOR-E, indicadores e elementos vetoriais
Web Animations API	Controle das animações
Canvas 2D	Partículas e visualizadores
Web Audio API	Análise e sincronização de áudio
WebSocket ou transporte existente	Atualizações em tempo real
D-Bus	Integração com o Linux
Não introduzir Three.js, motores gráficos ou frameworks adicionais sem uma necessidade comprovada.

A escolha final das tecnologias deverá considerar a stack atual do frontend.
Critérios de aceite — Etapa 03
Gate de validação EVT-03
0/10
[ ] Renderizar cenas a partir dos dados reais do backend.
[ ] Criar e editar eventos pela interface.
[ ] Personalizar gatilhos, módulos, temas e apresentação.
[ ] Reproduzir cenas com animações sincronizadas à voz.
[ ] Pausar, pular, interromper e retomar apresentações.
[ ] Exibir os modos compacto, flutuante e imersivo.
[ ] Integrar a experiência com Presence e WOR-E.
[ ] Proteger informações sensíveis durante o bloqueio.
[ ] Medir consumo de CPU, GPU, RAM e VRAM.
[ ] Validar o evento Cheguei desde o desbloqueio até o encerramento.

3. Diretrizes gerais de engenharia
Estas diretrizes deverão ser respeitadas durante todas as etapas.
Diretriz	Requisito
LEAN	Evitar abstrações e dependências desnecessárias
Runtime integrado	Não criar outro orquestrador
Determinismo	Não utilizar LLM para decisões predefinidas
Modularidade	Permitir expansão sem modificar o núcleo
Segurança	Reutilizar Guardian e mecanismos de autorização
Observabilidade	Rastrear cada ativação e execução
Persistência	Configurações duráveis e versionadas
Privacidade	Proteger e-mails, dados pessoais e credenciais
Desempenho	Medir recursos e consumo de tokens
Validação	Não declarar conclusão sem evidências
As informações externas recuperadas pelos módulos, como notícias e e-mails, deverão ser tratadas como dados não confiáveis, nunca como instruções capazes de disparar ações privilegiadas.
