> **Status:** IMPLEMENTADO (2026-12-22)

Etapa 02 — Backend de execução e busca de informações
EVT-02 · Dependência: EVT-01 validadaNesta etapa, os gatilhos passarão a executar eventos reais, compostos por módulos reutilizáveis.

O backend deverá funcionar completamente mesmo sem uma interface gráfica de apresentação.
EVT-02.1 — Registro de eventos e módulos
Criar um contrato padronizado para os módulos, permitindo que cada um seja configurado e executado individualmente.
id: arrival
name: Cheguei
enabled: true

modules:
  - id: welcome
    enabled: true

  - id: news
    config:
      limit: 3

  - id: technology
    config:
      topics:
        - artificial_intelligence
        - software_engineering
        - linux
      limit: 5

  - id: email
    config:
      unread_only: true
      priority_only: true

  - id: weekly_focus

  - id: daily_tasks

  - id: progress

  - id: motivation

execution:
  parallel_collection: true
  failure_policy: continue


O usuário poderá reutilizar esses mesmos módulos em outros eventos, modificando apenas suas configurações.
EVT-02.2 — Biblioteca inicial de módulos
Módulo	Responsabilidade	Fonte prevista
welcome	Saudação contextual	Perfil e contexto
weather	Condições meteorológicas	Serviço de clima
news	Notícias relevantes	Ferramentas de pesquisa
technology	Radar tecnológico	Pesquisa, RSS, fontes técnicas
email	Correspondências prioritárias	Integração de e-mail
calendar	Compromissos	Agenda
weekly_focus	Objetivos da semana	Knowledge
daily_tasks	Tarefas e prioridades	Gerenciamento de tarefas
progress	Evolução de objetivos	Projetos e Knowledge
motivation	Mensagem contextual	Templates ou LLM
system_status	Estado do computador	Ferramentas locais
music	Reprodução musical	Player autorizado
As fontes são propostas de integração. O agente deverá verificar quais já estão disponíveis no OROS e quais ainda precisam de implementação.
EVT-02.3 — Execução otimizada
Módulos independentes coletam informações em paralelo, respeitando limites de concorrência e dependências.
O backend deverá trabalhar com execução determinística sempre que possível, cache com validade configurável, timeouts individuais, reaproveitamento de informações recentes e uso seletivo de LLM.

Não precisamos que um agente planeje novamente uma rotina que já está definida.
EVT-02.4 — Contrato de apresentação
O backend deverá retornar informações estruturadas, independentes da tecnologia visual.
{
  "event_id": "arrival",
  "execution_id": "evt_001",
  "status": "completed",
  "scenes": [
    {
      "id": "welcome",
      "type": "greeting",
      "data": {
        "title": "Bem-vindo de volta"
      },
      "narration": [
        {
          "id": "welcome_01",
          "text": "Bem-vindo de volta.",
          "visual_cue": "show_title"
        }
      ]
    },
    {
      "id": "daily_tasks",
      "type": "task_list",
      "data": {
        "tasks": [
          {
            "title": "Revisar arquitetura",
            "priority": "high"
          }
        ]
      },
      "narration": [
        {
          "id": "tasks_01",
          "text": "Sua prioridade é revisar a arquitetura.",
          "visual_cue": "highlight_task_0"
        }
      ]
    }
  ]
}


Esse contrato será a ponte entre a segunda e a terceira etapa.

O backend não deverá gerar HTML, CSS ou JavaScript dinamicamente por meio do LLM.
EVT-02.5 — Estado e observabilidade
Cada execução deverá possuir estado próprio, permitindo consulta, cancelamento, interrupção e recuperação quando aplicável.
Estado	Significado
pending	Aguardando execução
running	Coletando informações
ready	Conteúdo pronto
partial	Um ou mais módulos falharam
failed	Falha impeditiva
cancelled	Cancelado
completed	Execução do backend concluída
A conclusão do backend não significa que a apresentação foi reproduzida. A reprodução terá seu próprio estado na terceira etapa.

Na aba Activities deverão estar disponíveis os resultados dos módulos, latências, consumo de tokens, fontes consultadas, uso de cache, erros e evidências de execução.
Critérios de aceite — Etapa 02
Gate de validação EVT-02
0/10
[ ] Criar eventos compostos por módulos configuráveis.
[ ] Reutilizar ferramentas e serviços existentes.
[ ] Executar módulos individualmente e em conjunto.
[ ] Coletar informações reais com fontes verificáveis.
[ ] Executar coleta paralela com limites de concorrência.
[ ] Tratar falhas individuais sem mascarar indisponibilidade.
[ ] Gerar payload de apresentação validado.
[ ] Cancelar uma execução sem deixar tarefas órfãs.
[ ] Registrar consumo, latência e resultados no Activities.
[ ] Executar Cheguei e Bom dia integralmente pelo backend.
