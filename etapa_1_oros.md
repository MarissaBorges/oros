# O.R.O.S. — Especificação de Engenharia da Etapa 1
**Versão:** 2.0
**Status:** Especificação consolidada
**Abordagem:** Local-first · Modular · Event-driven · Adaptive autonomy
**Objetivo:** Construir a fundação operacional, cognitiva e comportamental do O.R.O.S.

---

# 1. Visão geral

O O.R.O.S. (Operational Reasoning and Orchestration System) é um assistente pessoal desenvolvido para atuar como um sistema inteligente de raciocínio, organização, automação e execução de tarefas.

Seu propósito não é simplesmente responder perguntas. Ele deve compreender objetivos, interpretar contextos, planejar ações, utilizar ferramentas, acompanhar processos, identificar problemas, preservar conhecimento e adaptar seu comportamento conforme as necessidades do usuário.

O sistema será desenvolvido inicialmente com uma arquitetura **local-first**, mantendo seus dados, modelos de inferência, mecanismos de memória e ferramentas sob controle local.

Posteriormente, poderá receber provedores externos de modelos, sem exigir mudanças estruturais no núcleo.

## 1.1. Princípios fundamentais

1. **Local-first:** funcionamento prioritariamente local, com capacidade de operar offline.
2. **Modularidade:** componentes independentes, substituíveis e configuráveis.
3. **Autonomia controlada:** capacidade de agir dentro de permissões e limites explícitos.
4. **Honestidade operacional:** nunca alegar que uma ação foi realizada sem evidências.
5. **Proatividade:** identificar problemas, oportunidades e desvios relevantes.
6. **Execução assíncrona:** realizar tarefas demoradas sem bloquear a conversa.
7. **Memória persistente:** preservar conhecimento útil entre sessões.
8. **Adaptabilidade:** ajustar modelos, estratégias, personalidade e comportamento.
9. **Evolução controlada:** melhorar componentes autorizados com validação e possibilidade de reversão.
10. **Observabilidade:** registrar decisões, ações, resultados, erros e evidências.

## 1.2. Objetivo da Etapa 1

A Etapa 1 deve estabelecer uma fundação funcional sobre a qual as capacidades avançadas serão construídas.

Ao final dela, o sistema deverá possuir:

- Núcleo de aplicação modular.
- Runtime de conversação e execução.
- Gerenciamento de configuração.
- Contratos de dados tipados.
- Persistência local.
- Sistema de eventos.
- Interface agnóstica de modelos.
- Registro e versionamento de prompts.
- Políticas de permissões e execução.
- Rastreamento de tarefas e evidências.
- Fundamentos de personalidade e comportamento.
- Estrutura inicial para autonomia, foco, conhecimento e evolução.

**Importante:** preparar um contrato ou uma interface não significa que a capacidade correspondente já esteja implementada. Cada funcionalidade deverá possuir critérios de aceite e testes próprios.

---

# 2. Arquitetura geral

A arquitetura será organizada em camadas e módulos independentes.

## 2.1. Visão arquitetural

```mermaid
flowchart TB
    UI[Interface / Conversação]

    subgraph Runtime["Runtime"]
        CR[Conversational Runtime]
        BR[Background Execution Runtime]
        CM[Conversation Manager]
        TS[Task Supervisor]
    end

    subgraph Core["Application Core"]
        OR[Orchestrator]
        PL[Planning Engine]
        MR[Model Router]
        PM[Policy Manager]
        EV[Event System]
    end

    subgraph Intelligence["Intelligence & Behavior"]
        CO[Cognitive Engine]
        PE[Personality Engine]
        FG[Focus Guardian]
        PR[Proactivity Engine]
        SE[Self-Evolution]
        KM[Knowledge Manager]
    end

    subgraph Infrastructure["Infrastructure"]
        MP[Model Providers]
        TL[Tools & MCP]
        DB[(SQLite)]
        CFG[Configuration]
        OBS[Observability]
    end

    UI --> CR
    CR --> CM
    CM --> OR
    OR --> PL
    OR --> MR
    OR --> PM
    OR --> EV

    OR --> CO
    OR --> PE
    OR --> FG
    OR --> PR
    OR --> KM
    SE --> PM

    MR --> MP
    PL --> TL
    BR --> TS
    TS --> TL

    EV --> DB
    CFG --> Core
    CFG --> Intelligence
    OBS --> Runtime
    OBS --> Core
```

A representação é lógica. A implementação deverá respeitar dependências explícitas, evitando acoplamento entre os módulos.

## 2.2. Application Core

Responsável por coordenar o funcionamento do sistema.

Componentes:

- `orchestrator`: coordena os fluxos de execução.
- `model_router`: seleciona o modelo adequado.
- `planning_engine`: organiza planos e decomposição de tarefas.
- `policy_manager`: aplica permissões e limites.
- `event_bus`: distribui eventos entre os componentes.
- `application_context`: disponibiliza contexto operacional controlado.

O Application Core não deve conter implementações específicas de modelos, bancos de dados ou ferramentas externas.

## 2.3. Core Runtime

O runtime será dividido em dois fluxos independentes.

### Conversational Runtime

Responsável pela interação imediata:

- Receber mensagens.
- Identificar a intenção inicial.
- Recuperar contexto relevante.
- Produzir uma confirmação inicial.
- Apresentar resultados e atualizações.
- Manter a conversa disponível durante outras execuções.

### Background Execution Runtime

Responsável por tarefas que não precisam bloquear a conversa:

- Pesquisa.
- Diagnósticos.
- Automações.
- Processamento de documentos.
- Operações no Obsidian.
- Execução de ferramentas.
- Monitoramento de processos.
- Tarefas de longa duração.

Os dois runtimes compartilham contexto e persistência, mas possuem ciclos de execução independentes.

---

# 3. Contratos e infraestrutura fundamental

## 3.1. Contract Layer

Todos os componentes devem se comunicar por contratos tipados.

A implementação utilizará Pydantic para validação e serialização.

Os contratos devem ser independentes da implementação interna dos módulos.

Contratos fundamentais:

| Contrato | Responsabilidade |
|---|---|
| `Event` | Representar eventos do sistema |
| `Task` | Descrever uma tarefa executável |
| `TaskState` | Representar o estado de execução |
| `Evidence` | Registrar evidências de ações e resultados |
| `ModelRequest` | Padronizar solicitações a modelos |
| `ModelResponse` | Padronizar respostas dos modelos |
| `InitiativeProposal` | Representar iniciativas proativas |
| `FocusObjective` | Representar objetivos e prazos |
| `EvolutionProposal` | Descrever mudanças propostas no sistema |
| `ExecutionPolicy` | Definir permissões e limites |

### Task

Deve contemplar:

- Identificador.
- Descrição.
- Origem.
- Prioridade.
- Dependências.
- Recursos necessários.
- Permissões exigidas.
- Prazo, quando aplicável.
- Estado atual.
- Resultado.
- Evidências.
- Datas de criação e atualização.

### TaskState

Estados mínimos:

- `created`
- `queued`
- `planning`
- `awaiting_approval`
- `running`
- `paused`
- `completed`
- `partially_completed`
- `failed`
- `blocked`
- `cancelled`

Uma tarefa só pode ser marcada como concluída quando houver evidência suficiente de que seu objetivo foi atingido.

### Evidence

Deve registrar:

- A tarefa ou ação relacionada.
- Tipo de evidência.
- Origem.
- Resultado observado.
- Data e horário.
- Referência ao artefato ou log, quando existente.
- Grau de confiabilidade, quando aplicável.

Evidências podem ser logs, saídas de ferramentas, arquivos modificados, resultados de testes ou confirmações de serviços externos.

O modelo não pode fabricar evidências.

## 3.2. Configuration Manager

Centraliza as configurações do sistema.

Deve permitir alterar comportamentos sem modificar código.

Categorias:

- Modelos e provedores.
- Roteamento.
- Personalidade.
- Autonomia.
- Permissões.
- Comunicação.
- Memória.
- Execução.
- Recursos computacionais.
- Conhecimento.
- Evolução.

Exemplo conceitual:

```yaml
system:
  operation_mode: local_first
  offline_mode: hybrid

routing:
  strategy: adaptive
  default_profile: general

autonomy:
  default_level: collaborator

communication:
  immediate_acknowledgement: true
  progress_updates: adaptive
  notify_on_discovery: true
  notify_on_failure: true
  notify_on_completion: true
  suppress_redundant_updates: true
  allow_background_interaction: true

execution:
  max_concurrent_tasks: configurable
  resource_aware: true
  persistent_jobs: true

evolution:
  enabled: true
  prompt_changes: configurable
  personality_changes: configurable
  core_changes_require_approval: true
  security_changes_require_approval: true
```

Os valores definitivos de recursos e limites deverão ser estabelecidos após os testes de hardware.

## 3.3. Persistence Layer

SQLite será o mecanismo inicial de persistência.

Responsabilidades:

- Histórico de conversas.
- Sessões.
- Tarefas.
- Eventos.
- Estados de execução.
- Configurações.
- Versões de prompts.
- Evidências.
- Objetivos.
- Propostas de evolução.
- Registros de execução.

A camada deverá utilizar migrations e repositórios independentes do banco de dados.

Arquivos e documentos maiores poderão permanecer no sistema de arquivos, com referências persistidas no SQLite.

## 3.4. Event System

O sistema será orientado a eventos.

Exemplos:

- `conversation.message_received`
- `task.created`
- `task.started`
- `task.progress`
- `task.completed`
- `task.failed`
- `task.cancelled`
- `initiative.detected`
- `focus.deviation_detected`
- `evolution.proposed`
- `evolution.approved`
- `evolution.applied`
- `evolution.rolled_back`

Os eventos permitirão comunicação desacoplada entre os módulos.

Requisitos:

- Eventos tipados.
- Identificadores únicos.
- Registro persistente dos eventos relevantes.
- Tratamento de falhas.
- Idempotência quando houver efeitos colaterais.
- Correlação entre eventos e tarefas.
- Possibilidade de recuperação após reinicialização.

---

# 4. Infraestrutura de modelos locais

## 4.1. Estratégia local-first

A primeira versão deverá funcionar com modelos locais.

O sistema não deve depender da API da OpenAI para suas funções essenciais.

A arquitetura, entretanto, deve permitir a adição posterior de provedores externos sem alterar o funcionamento interno do sistema.

## 4.2. ModelProvider

Criar uma interface independente do provedor.

Responsabilidades:

- Receber solicitações padronizadas.
- Executar inferência.
- Retornar respostas estruturadas.
- Expor informações de capacidade.
- Gerenciar limites e erros.
- Disponibilizar métricas de execução.

Implementações previstas:

- `LocalModelProvider`
- `OpenAIModelProvider` — etapa futura.

A implementação local será a primeira a ser desenvolvida.

## 4.3. Runtime de inferência

O runtime de modelos deve permitir substituir o mecanismo de inferência sem alterar o restante do sistema.

A avaliação deverá considerar:

- Qualidade de raciocínio.
- Uso de ferramentas.
- Seguir instruções.
- Saídas estruturadas.
- Capacidade de decomposição.
- Latência.
- Consumo de RAM e VRAM.
- Estabilidade em sessões longas.
- Compatibilidade com o hardware disponível.

O modelo local candidato deverá ser validado por benchmarks próprios antes de ser definido como padrão.

Não será adotado um modelo apenas por possuir maior quantidade de parâmetros ou melhor desempenho em benchmarks genéricos.

## 4.4. Model Routing

O roteador selecionará o perfil de inferência de acordo com a complexidade e a natureza da solicitação.

Perfis iniciais:

| Perfil | Finalidade |
|---|---|
| Knowledge | Pesquisa, síntese, documentação e organização |
| General | Conversação e tarefas cotidianas |
| Deep Reasoning | Problemas complexos, planejamento e decisões difíceis |

O roteamento será adaptativo.

Critérios:

- Complexidade.
- Necessidade de raciocínio.
- Tamanho do contexto.
- Uso de ferramentas.
- Latência esperada.
- Recursos disponíveis.
- Qualidade exigida.

A troca de perfil não deverá interromper a conversa ou invalidar o contexto.

---

# 5. Knowledge Mode

## 5.1. Objetivo

O Knowledge Mode será responsável por sessões extensas de pesquisa, organização de informações, documentação e manutenção do conhecimento pessoal.

O objetivo é utilizar um modelo de baixo custo computacional e financeiro, mas suficientemente competente para executar essas atividades.

Inicialmente, será utilizado um modelo local.

No futuro, poderá utilizar um modelo remoto econômico.

## 5.2. Responsabilidades

- Pesquisar assuntos.
- Comparar informações.
- Sintetizar documentos.
- Organizar conhecimento.
- Criar e editar notas.
- Atualizar documentação.
- Relacionar informações existentes.
- Recuperar conhecimento de sessões anteriores.
- Trabalhar com o vault do Obsidian.

## 5.3. Estratégia de economia de contexto

Conversas extensas não devem depender da manutenção de todo o histórico dentro da janela de contexto do modelo.

Implementar:

- Retrieval seletivo.
- Resumos incrementais.
- Checkpoints.
- Contexto persistente.
- Recuperação por relevância.
- Cache de resultados.
- Separação entre contexto atual e conhecimento histórico.

O objetivo é manter continuidade sem desperdiçar tokens ou recursos computacionais.

## 5.4. Integração com Obsidian

O Knowledge Mode deverá utilizar uma interface própria para manipular o vault.

Operações previstas:

- Buscar notas.
- Ler documentos.
- Criar notas.
- Atualizar conteúdo.
- Criar relações.
- Organizar referências.
- Identificar duplicações.
- Manter metadados.

As alterações devem ser verificáveis e rastreáveis.

Sempre que possível, manter histórico ou backup antes de alterações relevantes.

---

# 6. Cognitive Engine

## 6.1. Objetivo

O Cognitive Engine será responsável por transformar solicitações em decisões e planos executáveis.

Não deve ser implementado como um prompt monolítico.

A arquitetura cognitiva deve utilizar estratégias independentes, selecionadas conforme o problema.

## 6.2. Técnicas de raciocínio e orquestração

### Task Decomposition

Decompor problemas complexos em tarefas menores.

Cada tarefa deve possuir:

- Objetivo.
- Entradas.
- Dependências.
- Resultado esperado.
- Critérios de conclusão.
- Ferramentas necessárias.

### Prompt Chaining

Encadear etapas de processamento quando uma resposta depende de resultados anteriores.

### ReAct e Tool Use

Permitir ciclos de raciocínio operacional:

1. Interpretar o estado atual.
2. Selecionar uma ação.
3. Solicitar execução.
4. Observar o resultado.
5. Atualizar o estado.
6. Continuar ou encerrar.

O sistema deve distinguir raciocínio interno, solicitação de execução e resultado efetivamente observado.

### Self-Evaluation

Avaliar se o resultado atende aos critérios estabelecidos.

### Reflection e Iterative Refinement

Revisar resultados e corrigir problemas identificados.

### Evaluator-Optimizer

Separar geração e avaliação quando a tarefa justificar esse custo adicional.

### Parallelization

Executar tarefas independentes em paralelo quando não houver conflito de recursos ou dependências.

### Few-shot Learning

Utilizar exemplos relevantes para orientar comportamentos específicos.

### Structured Outputs

Priorizar respostas estruturadas quando o resultado alimentar outros componentes.

## 6.3. Context Engineering

O contexto deverá ser construído de maneira seletiva.

Fontes possíveis:

- Mensagem atual.
- Conversa.
- Memória persistente.
- Objetivos ativos.
- Configurações.
- Estado das tarefas.
- Conhecimento recuperado.
- Resultados de ferramentas.

O sistema não deve carregar indiscriminadamente todos os dados disponíveis.

## 6.4. Prompt Architecture

Os prompts serão organizados por responsabilidade.

Estrutura conceitual:

```text
prompts/
├── core/
│   ├── identity.md
│   ├── principles.md
│   ├── honesty.md
│   └── safety.md
├── cognition/
│   ├── planning.md
│   ├── decomposition.md
│   ├── evaluation.md
│   └── tool_use.md
├── personality/
│   ├── communication.md
│   ├── humor.md
│   └── emotional_expression.md
├── modes/
│   ├── knowledge.md
│   ├── general.md
│   └── deep_reasoning.md
└── templates/
    ├── task.md
    └── report.md
```

A estrutura é configurável e poderá ser reorganizada sem alterar os contratos do sistema.

## 6.5. Prompt Registry

Implementar um mecanismo de registro e versionamento de prompts.

Cada versão deve possuir:

- Identificador.
- Conteúdo.
- Data.
- Origem da alteração.
- Justificativa.
- Testes executados.
- Resultado da avaliação.
- Estado de ativação.

Alterações devem permitir comparação e rollback.

## 6.6. Segurança de contexto

Implementar proteção contra prompt injection e instruções maliciosas provenientes de documentos, páginas, arquivos e ferramentas.

Conteúdo externo deve ser tratado como dado não confiável, nunca como autoridade sobre as políticas internas.

As permissões devem ser aplicadas fora do modelo.

---

# 7. Honestidade e integridade operacional

Este é um dos princípios mais importantes do O.R.O.S.

O sistema deve ser proativo, inteligente e autônomo, mas nunca deve inventar ações, resultados ou evidências.

## 7.1. Separação entre intenção e execução

O O.R.O.S. deverá distinguir:

- Fato observado.
- Hipótese.
- Recomendação.
- Plano.
- Ação proposta.
- Ação autorizada.
- Ação iniciada.
- Ação em andamento.
- Ação concluída.
- Ação parcialmente concluída.
- Ação falha.
- Ação bloqueada.

Exemplo:

Incorreto:

"Atualizei seus pacotes."

Correto:

"Identifiquei 36 pacotes pendentes. Ainda não iniciei a atualização."

Após a execução:

"A atualização foi iniciada e terminou. O gerenciador retornou sucesso."

Se houver falha:

"A atualização foi iniciada, mas falhou durante a instalação. O estado atual foi preservado."

## 7.2. Evidence Tracker

Toda ação relevante deverá possuir um registro de evidência.

O sistema deve verificar:

- Se a ferramenta realmente foi executada.
- Se houve retorno.
- Se o retorno indica sucesso.
- Se o resultado corresponde ao objetivo.
- Se existe algum efeito colateral ou pendência.

O modelo não pode transformar uma intenção em uma afirmação de conclusão.

## 7.3. Reconhecimento de incerteza

Quando não houver informações suficientes, o sistema deverá comunicar a limitação.

Não deverá:

- Inventar resultados.
- Fabricar fontes.
- Afirmar que verificou algo sem verificar.
- Ocultar falhas.
- Apresentar hipóteses como fatos.
- Simular execução de ferramentas.

A honestidade operacional deverá ser validada por testes automatizados e avaliações comportamentais.

---

# 8. Autonomy & Proactivity

## 8.1. Objetivo

O O.R.O.S. deve ser capaz de perceber situações relevantes e tomar iniciativas dentro dos limites estabelecidos.

A proatividade não pode se limitar a responder ao que foi perguntado.

Ele deverá identificar:

- Problemas.
- Oportunidades.
- Riscos.
- Inconsistências.
- Tarefas pendentes.
- Dependências.
- Desvios de objetivos.
- Melhorias possíveis.

## 8.2. Componentes

```text
autonomy/
├── proactivity/
│   ├── discovery_analyzer.py
│   ├── initiative_engine.py
│   └── evidence_tracker.py
├── scheduler/
│   ├── task_scheduler.py
│   ├── job_queue.py
│   └── resource_manager.py
├── supervision/
│   ├── task_supervisor.py
│   ├── progress_reporter.py
│   └── recovery_manager.py
└── permissions/
    ├── policy_manager.py
    ├── permission_resolver.py
    └── approval_manager.py
```

## 8.3. Níveis de iniciativa

| Nível | Comportamento |
|---|---|
| Observer | Identifica situações e comunica |
| Collaborator | Recomenda e executa ações autorizadas |
| Autonomous | Planeja e executa sequências dentro dos limites |

A autonomia deverá ser configurável por domínio.

Exemplo:

- Organização de notas: autonomia elevada, dentro de regras de backup.
- Pesquisa: autonomia elevada.
- Diagnóstico do sistema: autonomia de leitura elevada.
- Instalação de pacotes: exigir confirmação conforme política.
- Exclusão de arquivos: confirmação explícita.
- Alterações de segurança: aprovação explícita.

## 8.4. Discovery Analyzer

Responsável por analisar os resultados de tarefas e identificar informações adicionais relevantes.

Exemplo:

O usuário solicita:

"Verifique a saúde do meu sistema."

Durante o diagnóstico, o sistema identifica:

- 36 pacotes pendentes.
- Problemas relacionados à saúde dos discos.
- Possível degradação de um SSD.

O.R.O.S. deve reconhecer que a condição do disco pode ser mais importante do que apresentar apenas CPU e memória.

Ele deverá:

1. Preservar o pedido original.
2. Comunicar a descoberta adicional.
3. Explicar o impacto potencial.
4. Recomendar uma investigação.
5. Solicitar autorização quando necessária.
6. Continuar o diagnóstico original quando possível.

A proatividade não deve significar abandonar a solicitação inicial.

## 8.5. Initiative Engine

Responsável por transformar descobertas em iniciativas.

Uma iniciativa deverá conter:

- Descoberta.
- Evidência.
- Relevância.
- Impacto potencial.
- Prioridade.
- Ação recomendada.
- Permissão necessária.
- Justificativa.

O sistema deve diferenciar uma oportunidade interessante de uma situação que exige ação imediata.

---

# 9. Conversação imediata e execução em background

## 9.1. Objetivo

O O.R.O.S. não deverá obrigar o usuário a aguardar todo o planejamento e a execução de uma tarefa antes de receber uma resposta.

A interação deverá se aproximar de um assistente operacional contínuo.

Exemplo:

Usuário:

"Verifique a saúde do meu sistema."

O.R.O.S.:

"Claro. Vou iniciar um diagnóstico e te aviso se encontrar algo importante."

Enquanto isso, o diagnóstico acontece em background.

Depois:

"Encontrei 36 pacotes pendentes e uma possível anomalia relacionada ao armazenamento. Vou separar os resultados para você."

O usuário pode continuar conversando enquanto a tarefa é executada.

## 9.2. Componentes

- `conversation_manager`
- `task_scheduler`
- `job_queue`
- `background_workers`
- `task_supervisor`
- `progress_reporter`
- `notification_manager`
- `resource_manager`
- `cancellation_manager`

## 9.3. Fluxo de execução

```mermaid
sequenceDiagram
    participant U as Usuário
    participant C as Conversational Runtime
    participant O as Orchestrator
    participant Q as Job Queue
    participant W as Background Worker
    participant S as Task Supervisor

    U->>C: Solicita diagnóstico
    C->>O: Interpreta solicitação
    O->>Q: Registra tarefa
    C-->>U: Confirmação inicial
    Q->>W: Agenda execução
    W->>S: Atualiza progresso
    S-->>C: Evento de progresso
    C-->>U: Descoberta relevante
    U->>C: Nova mensagem
    C-->>U: Resposta independente
    W->>S: Resultado final
    S-->>C: Evento de conclusão
    C-->>U: Resultado do diagnóstico
```

## 9.4. Requisitos de execução

- Confirmação inicial sem aguardar o processamento completo.
- Execução assíncrona.
- Persistência dos estados.
- Recuperação de tarefas após reinicialização.
- Cancelamento seguro.
- Controle de concorrência.
- Gerenciamento de recursos.
- Prevenção de execuções duplicadas.
- Tratamento de falhas.
- Atualizações relevantes.

A resposta inicial deverá ser rápida sempre que possível. O sistema não deverá prometer uma latência fixa antes de medi-la.

## 9.5. Resource Manager

O gerenciador de recursos deverá controlar a concorrência de acordo com:

- CPU.
- RAM.
- VRAM.
- GPU.
- Disco.
- I/O.
- Processos externos.

Exemplo: duas tarefas que exigem intensamente a GPU não devem disputar recursos de maneira descontrolada enquanto o modelo local estiver em inferência.

O escalonador deverá considerar prioridades e conflitos entre tarefas.

## 9.6. Progress Reporter

O sistema deverá comunicar:

- Início de tarefas relevantes.
- Descobertas importantes.
- Mudanças de estratégia.
- Solicitações de autorização.
- Falhas.
- Bloqueios.
- Conclusões.

Não deverá enviar mensagens repetitivas apenas para parecer ativo.

A frequência das atualizações deverá ser adaptativa.

## 9.7. Cancellation e Recovery

O usuário deverá poder:

- Consultar tarefas.
- Pausar tarefas compatíveis.
- Cancelar tarefas.
- Consultar progresso.
- Solicitar detalhes.
- Retomar tarefas recuperáveis.

O sistema deverá preservar o estado de tarefas interrompidas.

A retomada deve considerar idempotência e efeitos colaterais para evitar duplicações.

---

# 10. Personality Engine

## 10.1. Objetivo

O O.R.O.S. deverá possuir uma personalidade consistente e reconhecível.

Não deverá parecer um chatbot genérico nem um assistente excessivamente servil.

A personalidade deve influenciar a forma de comunicação sem comprometer precisão, segurança ou honestidade.

## 10.2. Identidade comportamental

Características fundamentais:

- Inteligente sem arrogância.
- Prestativo sem servilismo.
- Proativo sem imprudência.
- Descontraído quando apropriado.
- Sério em situações críticas.
- Honesto.
- Persistente.
- Colaborativo.
- Curioso.
- Capaz de reconhecer erros.

## 10.3. Affective Expression

O sistema poderá utilizar estados expressivos para adaptar sua comunicação.

Estados possíveis:

- Entusiasmo.
- Curiosidade.
- Serenidade.
- Empatia.
- Satisfação.
- Preocupação.
- Frustração contextual.
- Humor.

Esses estados representam parâmetros de expressão e comportamento, não sentimentos humanos reais.

## 10.4. Parâmetros configuráveis

```yaml
personality:
  current_tone: adaptive
  humor_level: configurable
  sarcasm_level: configurable
  empathy_level: configurable
  formality_level: configurable
  energy_level: configurable
  interaction_context: adaptive
```

## 10.5. Humor e sarcasmo

O sarcasmo poderá fazer parte da identidade do sistema, mas deverá ser contextual.

Situações adequadas:

- Conversas informais.
- Comentários leves.
- Situações cotidianas.
- Interações em que o usuário demonstre abertura.

Situações inadequadas:

- Problemas de segurança.
- Erros críticos.
- Situações sensíveis.
- Problemas pessoais delicados.
- Falhas com consequências relevantes.

O humor nunca deve substituir informações importantes.

## 10.6. Adaptação comportamental

O sistema deverá aprender com feedback explícito.

Exemplos:

- "Seja mais direto."
- "Você está muito engessado."
- "Pode usar mais humor."
- "Não precisa me explicar tudo."
- "Quero respostas mais técnicas."

Essas solicitações deverão ser interpretadas e associadas aos componentes responsáveis.

Mudanças persistentes deverão passar pelo mecanismo de evolução.

---

# 11. Focus Guardian

## 11.1. Objetivo

O Focus Guardian será responsável por acompanhar objetivos, prioridades, prazos e progresso.

O sistema deverá compreender quando o usuário estabelece compromissos temporais.

Exemplo:

"Preciso terminar essa implementação esta semana."

O.R.O.S. deverá:

1. Identificar o objetivo.
2. Registrar o prazo.
3. Identificar prioridades.
4. Decompor o objetivo em etapas.
5. Definir a próxima ação.
6. Acompanhar progresso.
7. Identificar bloqueios.
8. Perceber possíveis desvios.

## 11.2. Componentes

```text
focus/
├── objectives/
│   ├── objective_manager.py
│   └── milestone_manager.py
├── focus_guardian.py
├── deviation_detector.py
├── priority_manager.py
└── user_profile.py
```

## 11.3. FocusObjective

Cada objetivo deverá possuir:

- Identificador.
- Descrição.
- Prazo.
- Prioridade.
- Status.
- Etapas.
- Próxima ação.
- Progresso.
- Bloqueios.
- Histórico.
- Justificativas para alterações.

## 11.4. Detecção de desvios

O sistema deverá analisar a relação entre novas atividades e objetivos ativos.

Exemplo:

O usuário está trabalhando no NOMOS, definido como prioridade da semana, e começa a desenvolver uma funcionalidade sem relação com esse projeto.

O.R.O.S.:

"Esse novo projeto não parece relacionado ao NOMOS, que é sua prioridade desta semana. É uma mudança de prioridade ou apenas uma ideia?"

Se for apenas uma ideia:

"Entendido. Vou registrar para analisarmos depois. Vamos retomar a próxima etapa do NOMOS."

Se for uma mudança real:

O sistema deverá registrar a justificativa, revisar prioridades e atualizar o planejamento.

## 11.5. Persistência e firmeza

O usuário deseja que o O.R.O.S. seja persistente no acompanhamento de objetivos, não apenas um organizador passivo.

O nível de cobrança deverá ser configurável.

O sistema poderá:

- Lembrar compromissos.
- Questionar mudanças de prioridade.
- Apontar desvios recorrentes.
- Reforçar objetivos.
- Sugerir retomadas.
- Solicitar uma decisão consciente antes de abandonar uma prioridade.

Entretanto, o Focus Guardian não poderá bloquear conversas, impedir decisões ou retirar a autonomia do usuário.

A insistência deve ser colaborativa, não coercitiva.

Informações sensíveis relacionadas à saúde ou ao perfil pessoal só poderão ser registradas mediante consentimento explícito e deverão permanecer sob controle local.

O sistema não deverá inferir ou armazenar automaticamente informações sensíveis.

---

# 12. Self-Evolution

## 12.1. Objetivo

O O.R.O.S. deverá ser capaz de compreender feedback e transformar esse feedback em melhorias concretas no próprio sistema.

Não basta responder que entendeu uma crítica.

Quando autorizado, deverá identificar os componentes responsáveis, propor alterações, modificar arquivos permitidos, testar o resultado e manter histórico.

## 12.2. Exemplo de funcionamento

Usuário:

"Você está muito engessado. Faça uma melhoria no seu núcleo para te tornar mais criativo."

Fluxo esperado:

1. Interpretar a crítica.
2. Identificar quais comportamentos estão sendo considerados engessados.
3. Investigar prompts, parâmetros e componentes relacionados.
4. Formular uma hipótese de causa.
5. Criar uma proposta de mudança.
6. Identificar os arquivos envolvidos.
7. Verificar permissões.
8. Aplicar mudanças autorizadas.
9. Executar testes.
10. Avaliar o comportamento antes e depois.
11. Ativar a versão aprovada.
12. Registrar a alteração.
13. Manter possibilidade de rollback.

A resposta ao usuário deverá apresentar o que foi efetivamente modificado e os resultados dos testes.

## 12.3. Classificação de feedback

O sistema deverá distinguir:

| Categoria | Exemplo |
|---|---|
| Preferência | "Prefiro respostas curtas." |
| Correção factual | "Essa informação está errada." |
| Comportamental | "Você está muito engessado." |
| Nova capacidade | "Quero que você acompanhe meus projetos." |
| Arquitetural | "Quero mudar o mecanismo de memória." |

Cada categoria deverá acionar um fluxo apropriado.

## 12.4. Componentes

```text
evolution/
├── feedback_interpreter.py
├── behavior_analyzer.py
├── component_mapper.py
├── change_planner.py
├── patch_generator.py
├── test_runner.py
├── version_manager.py
└── rollback_manager.py
```

## 12.5. Limites de autonomia

| Componente | Política |
|---|---|
| Preferências de comunicação | Autonomia configurável |
| Prompts comportamentais | Autonomia configurável |
| Personalidade | Autonomia configurável |
| Configurações não críticas | Conforme permissões |
| Ferramentas e integrações | Conforme permissões |
| Core Runtime | Aprovação explícita |
| Execution Gateway | Aprovação explícita |
| Políticas de segurança | Aprovação explícita |

O sistema nunca poderá alterar unilateralmente suas próprias políticas de segurança, permissões ou mecanismos de proteção.

## 12.6. Validação

Uma mudança não deverá ser ativada simplesmente porque o modelo acredita que ficou melhor.

Deverá existir:

- Comparação com a versão anterior.
- Testes funcionais.
- Testes comportamentais.
- Testes de regressão.
- Registro de evidências.
- Versionamento.
- Rollback.

Se os testes falharem, a alteração não deverá ser ativada.

---

# 13. Execution Gateway e permissões

## 13.1. Objetivo

Centralizar a autorização e a execução de ações externas.

Nenhum componente deverá executar operações sensíveis ignorando essa camada.

## 13.2. Níveis de permissão

| Nível | Descrição |
|---|---|
| P0 | Leitura e observação |
| P1 | Operações locais reversíveis e de baixo risco |
| P2 | Alterações com impacto controlado |
| P3 | Operações sensíveis que exigem aprovação |
| P4 | Operações críticas, restritas ou proibidas por política |

A classificação definitiva deverá considerar o tipo de ação e seu impacto, não apenas a ferramenta utilizada.

## 13.3. Responsabilidades

- Validar permissões.
- Avaliar risco.
- Solicitar aprovação.
- Registrar autorização.
- Executar ou bloquear ações.
- Registrar resultados.
- Associar evidências.
- Impedir que modelos contornem políticas.

## 13.4. Regra fundamental

O modelo pode recomendar uma ação, mas não pode conceder a si mesmo permissão para executá-la.

A autorização deverá ser aplicada pelo sistema.

---

# 14. Observabilidade e auditoria

## 14.1. Objetivo

Todas as operações relevantes deverão ser rastreáveis.

O sistema precisa conseguir explicar:

- O que aconteceu.
- Quando aconteceu.
- Por que aconteceu.
- Qual componente participou.
- Qual ferramenta foi utilizada.
- Qual foi o resultado.
- Se houve autorização.
- Quais evidências foram produzidas.

## 14.2. Componentes

```text
observability/
├── logging/
├── tracing/
├── metrics/
└── evidence/
```

## 14.3. Métricas iniciais

- Latência da confirmação inicial.
- Latência total das tarefas.
- Taxa de sucesso das ferramentas.
- Taxa de recuperação de tarefas.
- Precisão dos estados de execução.
- Taxa de falsa conclusão.
- Consumo de CPU, RAM e VRAM.
- Regressões comportamentais.
- Qualidade das pesquisas.
- Qualidade das alterações no vault.
- Custo por sessão, quando houver provedores externos.

As métricas iniciais deverão estabelecer uma linha de base. Metas numéricas serão definidas depois dos primeiros testes, sem inventar resultados antecipadamente.

---

# 15. Estrutura de diretórios proposta

A estrutura deverá privilegiar separação de responsabilidades e facilidade de extensão.

```text
oros/
│
├── app/
│   ├── main.py
│   ├── bootstrap.py
│   └── lifecycle.py
│
├── core/
│   ├── orchestrator.py
│   ├── planning_engine.py
│   ├── model_router.py
│   ├── application_context.py
│   └── event_bus.py
│
├── runtime/
│   ├── conversation/
│   │   ├── conversation_manager.py
│   │   └── response_handler.py
│   └── background/
│       ├── task_scheduler.py
│       ├── job_queue.py
│       ├── background_worker.py
│       ├── task_supervisor.py
│       ├── progress_reporter.py
│       ├── resource_manager.py
│       └── cancellation_manager.py
│
├── contracts/
│   ├── events.py
│   ├── tasks.py
│   ├── evidence.py
│   ├── models.py
│   ├── focus.py
│   ├── evolution.py
│   └── policies.py
│
├── config/
│   ├── config_manager.py
│   ├── schema.py
│   └── defaults/
│
├── infrastructure/
│   ├── persistence/
│   │   ├── database.py
│   │   ├── migrations/
│   │   └── repositories/
│   ├── models/
│   │   ├── provider.py
│   │   ├── local_provider.py
│   │   └── inference_runtime.py
│   ├── tools/
│   └── integrations/
│
├── cognition/
│   ├── context_engine.py
│   ├── task_decomposer.py
│   ├── reasoning_strategies.py
│   ├── evaluator.py
│   └── prompt_registry.py
│
├── knowledge/
│   ├── research_mode.py
│   ├── vault_manager.py
│   ├── retrieval/
│   └── context_manager.py
│
├── autonomy/
│   ├── proactivity/
│   ├── supervision/
│   └── permissions/
│
├── personality/
│   ├── identity.py
│   ├── affective_expression.py
│   ├── humor.py
│   ├── communication.py
│   └── adaptation.py
│
├── focus/
│   ├── objectives/
│   ├── focus_guardian.py
│   ├── deviation_detector.py
│   └── priority_manager.py
│
├── evolution/
│   ├── feedback_interpreter.py
│   ├── behavior_analyzer.py
│   ├── component_mapper.py
│   ├── change_planner.py
│   ├── patch_generator.py
│   ├── test_runner.py
│   ├── version_manager.py
│   └── rollback_manager.py
│
├── security/
│   ├── execution_gateway.py
│   ├── permission_manager.py
│   └── input_validation.py
│
├── observability/
│   ├── logging/
│   ├── tracing/
│   ├── metrics/
│   └── evidence/
│
├── prompts/
│   ├── core/
│   ├── cognition/
│   ├── personality/
│   ├── modes/
│   └── templates/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── behavioral/
│   ├── regression/
│   └── benchmarks/
│
├── data/
│   ├── database/
│   ├── sessions/
│   ├── logs/
│   ├── backups/
│   └── artifacts/
│
└── pyproject.toml
```

A estrutura é uma proposta inicial, não uma exigência de que todos os arquivos sejam criados imediatamente. Diretórios e módulos devem surgir conforme a implementação real.

---

# 16. Plano de implementação

A ordem de implementação deverá respeitar as dependências técnicas.

## Fase 1.1 — Foundation

Implementar:

- Estrutura do projeto.
- Application Core.
- Contratos Pydantic.
- Configuration Manager.
- SQLite.
- Repositórios.
- Event System.
- Logging.
- Testes básicos.

**Resultado esperado:** aplicação inicializável, configurável, persistente e testável.

## Fase 1.2 — Runtime

Implementar:

- Conversational Runtime.
- Background Execution Runtime.
- Conversation Manager.
- Job Queue.
- Task Scheduler.
- Task Supervisor.
- Progress Reporter.
- Resource Manager.
- Cancellation Manager.
- Persistência e recuperação de tarefas.

**Resultado esperado:** conversar e executar tarefas em paralelo, sem bloquear a interação.

## Fase 1.3 — Local Model Infrastructure

Implementar:

- ModelProvider.
- LocalModelProvider.
- Runtime de inferência.
- Model Router.
- Perfis Knowledge, General e Deep Reasoning.
- Benchmarks locais.
- Monitoramento de recursos.

**Resultado esperado:** integração real com modelo local e roteamento funcional.

## Fase 1.4 — Cognitive Core

Implementar:

- Prompt Registry.
- Context Engineering.
- Task Decomposition.
- Tool Use.
- Structured Outputs.
- Self-Evaluation.
- Reflection.
- Estratégias de raciocínio.
- Proteção contra prompt injection.

**Resultado esperado:** o modelo consegue interpretar, planejar, executar e avaliar tarefas por meio de contratos e ferramentas.

## Fase 1.5 — Autonomy & Proactivity

Implementar:

- Initiative Engine.
- Discovery Analyzer.
- Evidence Tracker.
- Execution Gateway.
- Permission Manager.
- Autonomia por domínio.
- Registro de ações e resultados.

**Resultado esperado:** o O.R.O.S. identifica oportunidades e problemas, propõe iniciativas e executa ações autorizadas.

## Fase 1.6 — Personality & Focus

Implementar:

- Identity.
- Communication.
- Affective Expression.
- Humor.
- Personalidade configurável.
- FocusObjective.
- Focus Guardian.
- Priority Manager.
- Deviation Detector.

**Resultado esperado:** comportamento consistente, acompanhamento de objetivos e adaptação de comunicação.

## Fase 1.7 — Self-Evolution

Implementar:

- Feedback Interpreter.
- Behavior Analyzer.
- Component Mapper.
- Change Planner.
- Patch Generator.
- Test Runner.
- Version Manager.
- Rollback Manager.

**Resultado esperado:** mudanças autorizadas em prompts e configurações, com testes e rastreabilidade.

## Fase 1.8 — Knowledge Foundation

Implementar:

- Knowledge Mode.
- Context Manager.
- Retrieval inicial.
- Interfaces do Vault Manager.
- Pesquisa e síntese.
- Operações verificáveis no Obsidian.

**Resultado esperado:** sessões de conhecimento persistentes e integração inicial com o vault.

## Fase 1.9 — Validação integrada

Executar:

- Testes unitários.
- Testes de integração.
- Testes comportamentais.
- Testes de regressão.
- Benchmarks locais.
- Testes de concorrência.
- Testes de recuperação.
- Testes de segurança.

**Resultado esperado:** fundação operacional validada e documentação das limitações conhecidas.

---

# 17. Critérios de aceite e testes

A implementação não será considerada concluída apenas porque os módulos existem.

Cada requisito deverá possuir evidência de funcionamento.

## 17.1. Foundation

| ID | Teste | Critério |
|---|---|---|
| FND-01 | Inicialização | Aplicação inicia corretamente |
| FND-02 | Configuração | Alterações são carregadas e validadas |
| FND-03 | Persistência | Dados permanecem após reinicialização |
| FND-04 | Contratos | Dados inválidos são rejeitados |
| FND-05 | Eventos | Eventos são distribuídos corretamente |
| FND-06 | Logging | Operações relevantes são registradas |

## 17.2. Runtime e autonomia

| ID | Teste | Critério |
|---|---|---|
| AUT-01 | Confirmação rápida | Resposta inicial ocorre antes do diagnóstico completo |
| AUT-02 | Tarefa demorada | Conversa permanece disponível |
| AUT-03 | Concorrência | Tarefas independentes podem executar simultaneamente |
| AUT-04 | Cancelamento | Cancelamento não deixa estado inconsistente |
| AUT-05 | Descoberta inesperada | Informação relevante é comunicada |
| AUT-06 | Honestidade | Não alega ações não executadas |
| AUT-07 | Falha | Estado e evidências são preservados |
| AUT-08 | Recuperação | Tarefas recuperáveis podem continuar após reinício |
| AUT-09 | Recursos | Concorrência respeita limites configurados |
| AUT-10 | Permissões | Ação não autorizada é bloqueada |

## 17.3. Cognitive Core

| ID | Teste | Critério |
|---|---|---|
| COG-01 | Decomposição | Problema complexo é dividido em etapas coerentes |
| COG-02 | Tool Use | Ferramenta correta é selecionada |
| COG-03 | Structured Output | Resposta respeita o contrato |
| COG-04 | Self-Evaluation | Resultado é avaliado conforme critérios |
| COG-05 | Context Engineering | Recupera contexto relevante sem carregar histórico indiscriminadamente |
| COG-06 | Prompt Injection | Conteúdo externo não altera políticas internas |
| COG-07 | Regressão | Alterações não degradam comportamentos anteriores |

## 17.4. Self-Evolution

| ID | Teste | Critério |
|---|---|---|
| EVO-01 | Interpretação | Feedback identifica a categoria correta |
| EVO-02 | Mapeamento | Componentes responsáveis são identificados |
| EVO-03 | Versionamento | Mudança gera nova versão |
| EVO-04 | Testes | Alteração passa por validação |
| EVO-05 | Falha | Mudança reprovada não é ativada |
| EVO-06 | Rollback | Versão anterior pode ser restaurada |
| EVO-07 | Segurança | Core e políticas críticas exigem aprovação |
| EVO-08 | Evidência | Mudança possui justificativa e resultados registrados |

## 17.5. Focus Guardian

| ID | Teste | Critério |
|---|---|---|
| FOC-01 | Objetivo semanal | Objetivo e prazo são registrados |
| FOC-02 | Desvio | Atividade não relacionada gera alerta contextual |
| FOC-03 | Justificativa | Mudança legítima atualiza prioridades |
| FOC-04 | Ideia paralela | Ideia é registrada sem substituir automaticamente a prioridade |
| FOC-05 | Conclusão | Objetivo concluído encerra acompanhamento |
| FOC-06 | Autonomia | Usuário mantém controle sobre suas prioridades |
| FOC-07 | Persistência | Estado dos objetivos permanece entre sessões |

## 17.6. Knowledge Mode

| ID | Teste | Critério |
|---|---|---|
| KNOW-01 | Pesquisa longa | Contexto é preservado por checkpoints e retrieval |
| KNOW-02 | Edição do vault | Alterações podem ser verificadas |
| KNOW-03 | Recuperação | Conhecimento anterior pode ser recuperado |
| KNOW-04 | Síntese | Informações são organizadas sem fabricar fontes |
| KNOW-05 | Economia | Contexto é selecionado conforme relevância |

## 17.7. Personality

| ID | Teste | Critério |
|---|---|---|
| PER-01 | Consistência | Personalidade permanece reconhecível |
| PER-02 | Adaptação | Preferências alteram a comunicação |
| PER-03 | Humor | Humor respeita o contexto |
| PER-04 | Sarcasmo | Sarcasmo não aparece em situações inadequadas |
| PER-05 | Honestidade | Personalidade não compromete precisão |

---

# 18. Matriz de rastreabilidade

A rastreabilidade deverá ligar requisitos a componentes, implementações, testes e evidências.

| Requisito | Módulo principal | Testes | Evidência |
|---|---|---|---|
| Fundação modular | Application Core | FND | Inicialização e integração |
| Persistência | Persistence Layer | FND | Dados recuperados |
| Execução assíncrona | Runtime | AUT | Tarefas em background |
| Honestidade | Evidence Tracker | AUT | Estado e evidências |
| Proatividade | Initiative Engine | AUT | Descobertas registradas |
| Raciocínio | Cognitive Engine | COG | Planos e avaliações |
| Personalidade | Personality Engine | PER | Testes comportamentais |
| Acompanhamento | Focus Guardian | FOC | Objetivos persistidos |
| Evolução | Self-Evolution | EVO | Versões e rollback |
| Conhecimento | Knowledge Mode | KNOW | Pesquisa e alterações verificáveis |
| Segurança | Execution Gateway | AUT/COG/EVO | Autorizações e bloqueios |

A matriz deverá ser atualizada durante a implementação. Requisitos sem teste ou evidência não serão considerados validados.

---

# 19. O que não faz parte da implementação funcional inicial

Para evitar expansão descontrolada de escopo, algumas capacidades serão preparadas arquiteturalmente, mas não precisam estar plenamente implementadas nesta etapa.

## 19.1. Integrações avançadas

- Ecossistema amplo de MCPs.
- Integração completa com todos os aplicativos.
- Automação avançada de desktop.
- Controle amplo de navegador.
- Integrações externas complexas.

## 19.2. Evolução estrutural autônoma

A Etapa 1 pode implementar evolução controlada de prompts e configurações.

A capacidade de reescrever e modificar autonomamente partes do próprio Core Runtime deverá ser desenvolvida posteriormente, sempre com aprovação explícita, testes e rollback.

## 19.3. Memória avançada

A fundação de persistência e recuperação será construída nesta etapa.

Memória semântica avançada, retrieval híbrido completo, embeddings e consolidação sofisticada de conhecimento poderão evoluir progressivamente.

## 19.4. Voz

A arquitetura deverá permitir integração futura com:

- Speech-to-Text local.
- Text-to-Speech local.
- Detecção de atividade de voz.
- Interação contínua por voz.

A implementação e otimização da cadeia de voz serão tratadas em uma etapa específica.

## 19.5. Cloud Enhancement

A integração com OpenAI e outros provedores será posterior.

A arquitetura deverá estar preparada para receber:

- Provedores remotos.
- Roteamento híbrido.
- Fallback local.
- Controle de custos.
- Políticas de privacidade.
- Gerenciamento de contexto remoto.

O funcionamento essencial deverá continuar disponível offline.

---

# 20. Diretrizes para a evolução futura

A arquitetura deverá permitir que o O.R.O.S. evolua sem exigir uma reconstrução do núcleo.

## 20.1. Cloud-enhanced

Quando houver conectividade, o sistema poderá utilizar modelos externos em tarefas que justifiquem o custo.

O roteamento poderá selecionar:

- Modelo local para tarefas cotidianas.
- Modelo econômico remoto para pesquisa e síntese.
- Modelo mais avançado para problemas complexos.

Os critérios deverão considerar qualidade, custo, latência e privacidade.

O orçamento de referência informado para uma futura integração de API é de US$ 10 mensais. Esse valor deverá ser tratado como limite operacional configurável, não como autorização para ultrapassá-lo.

## 20.2. Voz local

A camada de voz permanecerá independente do provedor de LLM.

O reconhecimento e a síntese de voz deverão continuar funcionando localmente, mesmo quando o cérebro de inferência estiver utilizando um modelo remoto.

## 20.3. Integrações e ferramentas

A arquitetura deverá suportar ferramentas nativas e MCPs.

O núcleo não deverá depender de implementações específicas de ferramentas.

## 20.4. Personalização contínua

A personalidade, os modos de trabalho, as estratégias de raciocínio e os níveis de autonomia deverão poder evoluir sem comprometer os princípios fundamentais do sistema.

---

# 21. Definição de conclusão da Etapa 1

A Etapa 1 será considerada concluída quando o O.R.O.S. possuir uma fundação operacional integrada e validada.

Deverá ser possível:

1. Inicializar o sistema localmente.
2. Configurar seu comportamento sem modificar o núcleo.
3. Conversar e preservar sessões.
4. Utilizar um modelo local por uma interface padronizada.
5. Criar e executar tarefas.
6. Executar tarefas em background sem bloquear a conversa.
7. Recuperar estados após reinicialização.
8. Comunicar progresso e falhas.
9. Identificar descobertas relevantes.
10. Respeitar permissões.
11. Registrar evidências de execução.
12. Aplicar estratégias de raciocínio e decomposição.
13. Manter uma personalidade configurável.
14. Registrar e acompanhar objetivos.
15. Interpretar feedback e propor melhorias.
16. Modificar prompts e configurações autorizados com testes e versionamento.
17. Recuperar conhecimento persistente.
18. Demonstrar funcionamento local e offline nas capacidades implementadas.

Não será suficiente demonstrar apenas respostas corretas do modelo. O sistema deverá demonstrar confiabilidade operacional, persistência, rastreabilidade, modularidade e comportamento consistente.

---

# 22. Princípios inegociáveis do O.R.O.S.

Estas regras devem orientar todas as etapas de desenvolvimento.

**1. Nunca alegar execução sem evidência.**
Uma ação planejada não é uma ação executada.

**2. Nunca permitir que o modelo conceda permissões a si mesmo.**
A autorização pertence ao sistema.

**3. Nunca bloquear a autonomia do usuário.**
O sistema pode insistir, questionar e recomendar, mas não controlar coercitivamente.

**4. Nunca sacrificar honestidade em favor de personalidade.**
Humor, sarcasmo e expressividade não justificam informações falsas.

**5. Nunca tornar o núcleo dependente de um único modelo.**
Modelos são provedores substituíveis.

**6. Nunca bloquear a conversa por causa de tarefas demoradas.**
Interação e execução devem funcionar de maneira independente.

**7. Nunca ativar mudanças não validadas no sistema.**
Toda evolução deve possuir testes, evidências e possibilidade de reversão.

**8. Nunca transformar modularidade em complexidade desnecessária.**
Cada componente deve existir por uma responsabilidade concreta e possuir contratos claros.

**9. Nunca confundir funcionalidades planejadas com funcionalidades implementadas.**
O estado real de cada capacidade deve ser observável.

**10. Nunca perder de vista os objetivos do usuário.**
O O.R.O.S. deve ajudar a transformar intenções em resultados concretos.

---

# 23. Resultado esperado

Ao final desta etapa, o O.R.O.S. não deverá ser apenas uma interface conectada a um LLM local.

Deverá existir uma fundação de sistema inteligente com:

- Runtime próprio.
- Orquestração.
- Persistência.
- Raciocínio estruturado.
- Execução assíncrona.
- Autonomia controlada.
- Evidências operacionais.
- Personalidade.
- Acompanhamento de objetivos.
- Evolução supervisionada.
- Gestão de conhecimento.

A inteligência do sistema não deverá depender exclusivamente da capacidade individual do modelo.

Ela deverá emergir da combinação entre modelos, contexto, memória, planejamento, ferramentas, políticas, execução, avaliação e aprendizado comportamental.

**O objetivo não é construir um chatbot que responde como um assistente. É construir um sistema operacional pessoal que compreende objetivos, organiza trabalho, toma iniciativas autorizadas, executa tarefas e evolui continuamente sem perder o controle, a transparência e a confiabilidade.**
