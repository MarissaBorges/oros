# **O.R.O.S. — Relatório de Consolidação da Etapa 2**

## **Infraestrutura de inteligência local, modelos, inferência e autonomia operacional**

Especificação técnica v2.0

Etapa 2

**Objetivo:** construir o núcleo de inteligência local do O.R.O.S., preparando-o para funcionar como um assistente persistente, proativo, rápido, capaz de utilizar ferramentas, pesquisar, administrar o conhecimento do usuário e evoluir progressivamente.

Esta revisão incorpora todas as decisões que definimos sobre personalidade, autonomia, comunicação instantânea, execução em segundo plano, pesquisa econômica, foco, evolução própria e futura integração com a OpenAI.

A premissa central é:

**O modelo de linguagem não será o O.R.O.S. Ele será apenas um dos componentes responsáveis pela inteligência do O.R.O.S.**

Precisamos construir um sistema que consiga trocar modelos, distribuir tarefas entre diferentes inteligências, executar operações independentemente da conversa e manter suas capacidades mesmo quando estiver offline.

# **1. Objetivo da Etapa 2**

A Etapa 2 deverá entregar uma infraestrutura local de inferência funcional, capaz de sustentar as primeiras interações inteligentes do O.R.O.S.

Ao final desta etapa, o sistema deverá conseguir:

1. Conversar naturalmente e responder rapidamente.
2. Interpretar solicitações e identificar intenções.
3. Utilizar ferramentas externas e locais.
4. Pesquisar informações na internet.
5. Consultar, criar e editar arquivos do Obsidian.
6. Executar tarefas de terminal por meio de ferramentas controladas.
7. Interagir com o Antigravity CLI através de um adaptador.
8. Manter contexto de conversas longas.
9. Trabalhar com tarefas em segundo plano.
10. Operar sem conexão com serviços de IA na nuvem.
11. Utilizar diferentes modelos conforme a complexidade da tarefa.
12. Preservar uma arquitetura preparada para a futura integração com OpenAI.

A etapa não deverá tentar implementar toda a autonomia cognitiva avançada. Ela deverá entregar o motor local e os contratos necessários para que as próximas etapas construam essas capacidades.

# **2. Restrições de hardware**

A configuração inicial considerada é:

| Componente | Disponibilidade                         |
| ---------- | --------------------------------------- |
| RAM        | 16 GB                                   |
| VRAM       | 4 GB                                    |
| Runtime    | Ainda não definido                      |
| Prioridade | Equilíbrio entre desempenho e qualidade |
| Operação   | Local-first                             |
| Voz        | Processamento local                     |

A arquitetura deverá respeitar essas limitações.

Não devemos desenvolver uma solução que dependa de modelos grandes demais para o hardware disponível.

Também não devemos otimizar prematuramente todo o sistema para uma GPU de 4 GB, pois a arquitetura deverá permitir upgrades futuros.

**Diretriz:** compatibilidade com hardware limitado agora, escalabilidade para uma GPU mais potente posteriormente.

# **3. Arquitetura de modelos**

Minha recomendação é não utilizar um único modelo para todas as funções.

O O.R.O.S. deverá possuir uma arquitetura de modelos especializados, com seleção baseada na tarefa.

## **3.1. Perfis de inteligência**

| Perfil             | Responsabilidade               | Prioridade |
| ------------------ | ------------------------------ | ---------- |
| Main Assistant     | Conversação e coordenação      | Alta       |
| Knowledge          | Pesquisa, vault e documentação | Alta       |
| Specialist         | Terminal e ferramentas         | Alta       |
| Deep Reasoning     | Problemas complexos            | Média      |
| Speech Recognition | Reconhecimento de voz          | Alta       |
| Speech Synthesis   | Geração de voz                 | Posterior  |

Esses perfis não significam necessariamente seis modelos carregados simultaneamente.

O Model Runtime deverá permitir compartilhar o mesmo modelo entre perfis quando apropriado, descarregar modelos ociosos e carregar especialistas sob demanda.

# **3.2. Modelo principal recomendado**

Para a primeira implementação, a seleção deverá priorizar modelos pequenos com boa capacidade de seguir instruções, utilizar ferramentas e trabalhar em português.

A principal referência para o benchmark será a família **Qwen**, especialmente a variante de aproximadamente 4 bilhões de parâmetros, com quantização de 4 bits.

Também manteremos modelos pequenos da família Gemma como alternativa de comparação.

A escolha definitiva deverá ser baseada em testes no hardware real, não apenas em benchmarks publicados.

Referências técnicas: [Gemma 4 — Model Card](https://gemma.ai/models/gemma-4/model-card/?utm_source=chatgpt.com) e [Comparativo de modelos pequenos de 2026](https://vdf.ai/blog/best-small-language-models/?utm_source=chatgpt.com).

## **3.3. Critérios para selecionar o modelo**

| Critério                 | Importância |
| ------------------------ | ----------- |
| Português brasileiro     | Crítica     |
| Seguimento de instruções | Crítica     |
| Tool calling             | Crítica     |
| Velocidade de resposta   | Crítica     |
| Raciocínio               | Muito alta  |
| Contexto longo           | Alta        |
| Consistência             | Muito alta  |
| Consumo de RAM           | Crítica     |
| Consumo de VRAM          | Crítica     |

O modelo deverá ser avaliado em tarefas reais do O.R.O.S.:

- Conversas prolongadas.
- Planejamento de tarefas.
- Pesquisa na internet.
- Edição de notas.
- Comandos de terminal.
- Interpretação de resultados.
- Identificação de erros.
- Recuperação após falhas.

Não queremos escolher o modelo que melhor responde perguntas de conhecimento geral. Queremos escolher aquele que melhor trabalha como assistente operacional.

# **4. Runtime de inferência**

## **4.1. Recomendação: llama.cpp**

Minha recomendação inicial é utilizar o **llama.cpp** como runtime principal.

Motivos:

- Execução em CPU e GPU.
- Suporte a modelos quantizados.
- Possibilidade de distribuir camadas entre CPU e GPU.
- API HTTP compatível com formatos utilizados por provedores de LLM.
- Function calling.
- Respostas estruturadas.
- Suporte a processamento concorrente.
- Flexibilidade para upgrades de hardware.

O servidor do llama.cpp disponibiliza APIs compatíveis com OpenAI e mecanismos de processamento paralelo e saída estruturada.

Documentação: [https://github.com/ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp?utm_source=chatgpt.com)

## **4.2. Configuração inicial**

Parâmetros a serem calibrados:

- Quantização Q4_K_M como ponto inicial.
- GPU offload parcial.
- Threads de CPU ajustadas ao processador.
- Contexto inicial moderado.
- Limite de tokens de saída.
- Cache de contexto.
- Temperatura por perfil de tarefa.
- Limite de requisições concorrentes por modelo.

Não devemos reservar toda a VRAM para o LLM. O sistema também precisará executar Whisper e outras operações.

## **4.3. Alternativas**

| Runtime   | Utilização                                              |
| --------- | ------------------------------------------------------- |
| llama.cpp | Principal                                               |
| Ollama    | Alternativa para prototipagem                           |
| MLX       | Não aplicável como runtime principal em hardware NVIDIA |
| vLLM      | Considerar futuramente em hardware mais robusto         |

O runtime deverá ficar isolado atrás do `ModelProvider`, permitindo substituição sem reconstruir o O.R.O.S.

# **5. Model Router**

O Model Router será responsável por determinar qual perfil de inteligência deverá processar cada solicitação.

Na Etapa 2, implementaremos a infraestrutura inicial de seleção, mas o roteamento cognitivo completo será desenvolvido na Etapa 3.

## **5.1. Regras iniciais**

| Solicitação             | Destino        |
| ----------------------- | -------------- |
| Conversa cotidiana      | Main Assistant |
| Pesquisa e documentação | Knowledge      |
| Organização do Obsidian | Knowledge      |
| Comandos de terminal    | Specialist     |
| Antigravity CLI         | Specialist     |
| Problema complexo       | Deep Reasoning |
| Reconhecimento de voz   | Whisper        |

O perfil Specialist poderá utilizar o mesmo modelo principal com um prompt especializado.

Isso é importante porque, com 4 GB de VRAM, não recomendo manter vários LLMs residentes simultaneamente.

Se futuramente houver necessidade de um modelo especialista diferente, ele poderá ser carregado sob demanda.

## **5.2. Roteamento adaptativo futuro**

Quando a integração cloud estiver disponível, o roteador deverá considerar:

- Complexidade.
- Latência.
- Custo.
- Privacidade.
- Disponibilidade de conexão.
- Necessidade de raciocínio avançado.
- Disponibilidade do modelo local.
- Importância da tarefa.

O roteamento não deverá enviar automaticamente tarefas complexas para a nuvem. Deverá avaliar se o benefício justifica o custo.

# **6. Especialista de terminal e ferramentas**

O O.R.O.S. deverá ter capacidade de executar operações no sistema operacional sem depender de comandos livres gerados pelo modelo.

Será implementado um `Terminal Specialist`.

## **6.1. Responsabilidades**

- Interpretar solicitações relacionadas ao sistema.
- Identificar comandos necessários.
- Selecionar ferramentas apropriadas.
- Analisar saídas.
- Detectar falhas.
- Verificar resultados.
- Recomendar operações adicionais.

## **6.2. Arquitetura de execução**

O modelo não executará diretamente comandos no sistema.

Fluxo:

```
Solicitação
    ↓
Terminal Specialist
    ↓
Tool Request estruturado
    ↓
Execution Gateway
    ↓
Verificação de permissões
    ↓
Executor
    ↓
Resultado real
    ↓
Validação
    ↓
O.R.O.S.
```

O executor deverá oferecer:

- Timeout.
- Limites de saída.
- Diretórios permitidos.
- Lista de operações autorizadas.
- Registro dos comandos.
- Código de saída.
- Captura de stdout e stderr.
- Cancelamento.
- Aprovação para operações sensíveis.

## **6.3. Antigravity CLI**

Criar um adaptador independente:

`AntigravityAdapter`

Responsabilidades:

- Encaminhar solicitações.
- Iniciar processos.
- Monitorar execuções.
- Capturar resultados.
- Identificar erros.
- Gerenciar sessões.
- Retornar resultados estruturados.

O O.R.O.S. deverá conhecer as capacidades do Antigravity por meio do adaptador, sem depender diretamente de detalhes internos do CLI.

O adaptador deverá ser validado contra a versão efetivamente instalada do Antigravity.

# **7. Knowledge Mode e Obsidian**

O Knowledge Mode será uma das funções mais importantes do O.R.O.S.

A intenção é permitir que você converse por longos períodos sobre projetos, ideias, pesquisas e decisões, sem precisar se preocupar em organizar manualmente todas as informações.

## **7.1. Capacidades**

- Ler notas.
- Pesquisar o vault.
- Criar documentos.
- Editar documentos existentes.
- Relacionar notas.
- Identificar informações duplicadas.
- Registrar decisões.
- Organizar pesquisas.
- Atualizar índices.
- Identificar informações desatualizadas.

## **7.2. Arquitetura**

Criar o `VaultManager`.

Ele deverá trabalhar com uma camada de acesso ao sistema de arquivos, inicialmente utilizando as APIs e recursos disponíveis do próprio Obsidian e operações controladas sobre Markdown.

Não deverá permitir alterações arbitrárias no vault.

Toda alteração deverá possuir:

- Caminho do arquivo.
- Conteúdo anterior.
- Conteúdo novo.
- Motivo da alteração.
- Identificador da operação.
- Resultado da gravação.
- Possibilidade de restauração.

## **7.3. Pesquisa de longa duração**

Criar um sistema de checkpoints de pesquisa.

Exemplo:

```
research_session/
├── objective.md
├── hypotheses.md
├── sources.md
├── findings.md
├── decisions.md
└── checkpoint.md
```

O objetivo é garantir continuidade mesmo depois de muitas interações.

O Knowledge Mode deverá conseguir recuperar:

- O que já foi pesquisado.
- Quais hipóteses foram descartadas.
- Quais decisões foram tomadas.
- Quais fontes sustentam as conclusões.
- Quais perguntas permanecem abertas.

# **8. Sistema de voz — Whisper**

A configuração atual utiliza Whisper Base.

A qualidade atual está causando erros de reconhecimento de palavras, principalmente em termos específicos e nomes.

A Etapa 2 deverá substituir essa configuração por uma implementação mais robusta.

## **8.1. Recomendação inicial**

**Whisper Small Multilingual**

Recomendado para iniciar

[Demystifying AI Dubbing - Part 2: Speech-to-Text with Whisper](https://ghostfork.me/blog/demystifiying-dubbing-part-2-speech-to-text?utm_source=chatgpt.com)

| Característica  | Especificação                 |
| --------------- | ----------------------------- |
| Parâmetros      | 244 milhões                   |
| Idiomas         | Multilíngue                   |
| VRAM aproximada | 2 GB                          |
| Uso             | Português brasileiro          |
| Runtime         | faster-whisper ou whisper.cpp |

O Whisper Small é um salto relevante em relação ao Base e cabe melhor no hardware atual.

A documentação oficial informa aproximadamente 1 GB de memória para Base e 2 GB para Small, embora o consumo real dependa do runtime e da configuração.

## **8.2. Alternativas de qualidade superior**

| Modelo                 | Consideração                                                    |
| ---------------------- | --------------------------------------------------------------- |
| Whisper Small          | Melhor ponto inicial para o hardware atual                      |
| Whisper Medium         | Testar em CPU ou quantizado                                     |
| Whisper Large-v3 Turbo | Excelente candidato futuro, mas demanda mais recursos           |
| Whisper Large-v3       | Alternativa de maior qualidade, com custo computacional elevado |

O Large-v3 Turbo possui 809 milhões de parâmetros e reduz a quantidade de camadas do decoder, buscando maior velocidade com pequena perda de qualidade em relação ao Large-v3.

Com 4 GB de VRAM, não devemos assumir que ele poderá coexistir confortavelmente com o LLM principal.

## **8.3. Runtime recomendado**

Utilizar `faster-whisper` como primeira implementação.

Vantagens:

- Inferência otimizada.
- Suporte a quantização.
- Execução em CPU e GPU.
- Possibilidade de utilizar CTranslate2.
- Integração relativamente simples com Python.

Alternativamente, `whisper.cpp` poderá ser avaliado para execução com modelos quantizados e diferentes configurações de hardware.

## **8.4. Melhorias adicionais no reconhecimento**

Não quero apenas substituir o modelo. Quero melhorar todo o pipeline de voz.

Implementar:

**A. VAD — Voice Activity Detection**

Identificar quando existe fala, reduzindo processamento desnecessário.

**B. Contextual Prompting**

Fornecer ao Whisper vocabulário relevante:

- O.R.O.S.
- NOMOS.
- SPECTOR.
- Antigravity.
- Nomes de bibliotecas.
- Termos técnicos.
- Nomes de projetos.

**C. Normalização contextual**

Corrigir pontuação e formatação sem alterar o conteúdo falado.

**D. Correção contextual pós-transcrição**

Um componente linguístico poderá identificar palavras suspeitas e sugerir correções com base no contexto.

Importante: não deverá inventar palavras para fazer a frase parecer mais coerente.

**E. Confidence e revisão**

Quando houver incerteza relevante, o O.R.O.S. deverá solicitar confirmação em vez de executar uma operação potencialmente errada.

## **8.5. Pipeline de voz**

```
Microfone
   ↓
VAD
   ↓
Whisper
   ↓
Transcrição
   ↓
Normalização
   ↓
Correção contextual
   ↓
Validação de confiança
   ↓
Conversation Runtime
```

## **8.6. Testes de voz**

Criar um conjunto de gravações reais, com autorização, contendo:

- Conversação natural.
- Fala rápida.
- Pausas.
- Nomes próprios.
- Termos técnicos.
- Português brasileiro informal.
- Ruído ambiente.
- Palavras semelhantes.
- Frases com comandos.

Medir WER, taxa de reconhecimento de termos importantes, latência e quantidade de correções incorretas.

O objetivo é melhorar o reconhecimento real da sua fala, não apenas obter uma pontuação genérica de benchmark.

# **9. Comunicação instantânea e execução assíncrona**

Embora a implementação completa do Background Runtime seja parte da evolução do Core, a infraestrutura de modelos já deverá nascer preparada para comunicação simultânea.

## **9.1. Separação entre resposta e processamento**

O O.R.O.S. deverá utilizar dois fluxos independentes:

**Conversation Runtime**

- Recebe a solicitação.
- Identifica a intenção.
- Produz uma confirmação inicial.
- Mantém a interação disponível.
- Recebe novas mensagens.

**Inference & Execution Runtime**

- Processa solicitações complexas.
- Executa inferência.
- Utiliza ferramentas.
- Acompanha tarefas.
- Retorna resultados.

## **9.2. Resposta rápida sem depender de um LLM pesado**

Precisamos de uma distinção importante: responder instantaneamente não significa esperar o modelo terminar de gerar uma resposta.

O sistema poderá utilizar confirmações determinísticas quando a intenção estiver suficientemente clara.

Exemplo:

Usuário: "O.R.O.S., verifica meu computador."

Resposta imediata: "Claro, senhor. Vou verificar os principais componentes e procurar problemas."

Em paralelo, o sistema inicia o trabalho real.

A confirmação não deverá afirmar que uma verificação já aconteceu.

O LLM poderá produzir uma resposta mais personalizada quando necessário, mas não deverá ser um gargalo para iniciar o trabalho.

## **9.3. Gestão de recursos**

Com 16 GB de RAM e 4 GB de VRAM, precisamos de uma política de concorrência.

Exemplo:

| Operação                    | Política                        |
| --------------------------- | ------------------------------- |
| Conversa rápida             | Prioridade alta                 |
| Pesquisa                    | Prioridade normal               |
| Whisper                     | Prioridade alta durante captura |
| Indexação do vault          | Prioridade baixa                |
| Diagnóstico do sistema      | Prioridade normal               |
| Tarefa pesada de inferência | Controle de concorrência        |

Não recomendo executar vários modelos grandes simultaneamente.

A arquitetura deverá permitir que o LLM principal e o Whisper compartilhem recursos conforme a necessidade, utilizando descarregamento de modelos ou distribuição entre CPU e GPU.

# **10. Interface de provedores e preparação para OpenAI**

A integração com a OpenAI será posterior, mas a Etapa 2 deverá entregar contratos independentes de provedor.

## **10.1. ModelProvider**

Interface conceitual:

```python
class ModelProvider(Protocol):
    async def generate(self, request):
        ...
    async def generate_structured(self, request, schema):
        ...
    async def generate_with_tools(self, request, tools):
        ...
    async def health_check(self):
        ...
    async def unload(self):
        ...
```

## **10.2. Provedores previstos**

```
models/
├── providers/
│   ├── base.py
│   ├── llama_cpp.py
│   └── openai.py
│
├── registry/
│   ├── model_registry.py
│   └── profiles.py
│
├── router/
│   ├── model_router.py
│   └── routing_policy.py
│
└── runtime/
    ├── inference_manager.py
    ├── resource_manager.py
    └── model_lifecycle.py
```

O `openai.py` poderá permanecer como interface planejada até a fase de integração cloud.

## **10.3. Estratégia futura de custo**

O orçamento previamente estabelecido para a integração cloud é de US$ 10 mensais.

A arquitetura deverá registrar:

- Tokens de entrada.
- Tokens de saída.
- Provedor.
- Modelo.
- Tarefa.
- Custo estimado.
- Custo efetivo, quando disponível.

O roteador deverá ter limites de consumo e possibilidade de bloquear chamadas cloud quando o orçamento for atingido.

A estratégia é utilizar a inteligência local para tarefas cotidianas e reservar a nuvem para situações nas quais a qualidade adicional justifique o custo.

# **11. Estrutura de arquivos da Etapa 2**

A estrutura abaixo representa os módulos que deverão ser implementados ou integrados nesta etapa.

```
oros/
├── models/
│   ├── providers/
│   ├── registry/
│   ├── router/
│   ├── runtime/
│   ├── profiles/
│   └── telemetry/
│
├── inference/
│   ├── server/
│   ├── adapters/
│   ├── structured_output/
│   ├── tool_calling/
│   └── resource_manager/
│
├── speech/
│   ├── asr/
│   │   ├── whisper/
│   │   ├── vad/
│   │   └── correction/
│   │
│   ├── tts/
│   └── pipeline/
│
├── knowledge/
│   ├── research/
│   ├── vault/
│   ├── retrieval/
│   └── checkpoints/
│
├── tools/
│   ├── terminal/
│   ├── antigravity/
│   ├── filesystem/
│   └── web/
│
├── execution/
│   ├── gateway/
│   ├── permissions/
│   └── supervision/
│
├── autonomy/
│   ├── jobs/
│   ├── scheduler/
│   └── progress/
│
├── config/
│   ├── models.yaml
│   ├── speech.yaml
│   ├── routing.yaml
│   └── resources.yaml
│
└── tests/
    ├── models/
    ├── inference/
    ├── speech/
    ├── tools/
    ├── knowledge/
    └── performance/
```

Não é obrigatório implementar todos os diretórios nesta etapa. O que deverá existir é uma organização coerente e funcional dos componentes efetivamente entregues.

# **12. Plano de implementação**

A ordem abaixo considera dependências técnicas e evita implementar recursos que ainda não possuem infraestrutura.

## **Etapa 2.1 — Preparação do ambiente**

- Verificar hardware e drivers.
- Medir RAM e VRAM disponíveis.
- Instalar runtime.
- Configurar aceleração.
- Preparar diretórios de modelos.
- Criar serviço de inferência.

Validação: runtime inicia e executa uma inferência local.

## **Etapa 2.2 — Modelo principal**

- Baixar modelo candidato.
- Configurar quantização.
- Configurar GPU offload.
- Criar perfil Main Assistant.
- Integrar ao Core Runtime.
- Medir latência.
- Avaliar qualidade em português.

Validação: conversa local funcional e estável.

## **Etapa 2.3 — Tool Calling**

- Implementar contratos.
- Implementar saída estruturada.
- Implementar chamadas de ferramentas.
- Validar parâmetros.
- Integrar ao Execution Gateway.

Validação: o modelo consegue solicitar ferramentas sem executar operações diretamente.

## **Etapa 2.4 — Knowledge Mode**

- Criar perfil de pesquisa.
- Implementar contexto.
- Implementar recuperação de histórico.
- Integrar pesquisa web.
- Criar VaultManager.
- Implementar escrita e leitura controladas.
- Criar checkpoints.

Validação: pesquisa e edição do vault com persistência e rastreabilidade.

## **Etapa 2.5 — Terminal Specialist**

- Criar perfil especializado.
- Implementar adaptador de terminal.
- Integrar Execution Gateway.
- Criar políticas de permissão.
- Implementar monitoramento de processos.
- Testar comandos.
- Implementar cancelamento.

Validação: executar tarefas controladas e confirmar seus resultados.

## **Etapa 2.6 — Antigravity CLI**

- Inspecionar CLI instalado.
- Mapear comandos e capacidades.
- Criar adaptador.
- Implementar sessões.
- Monitorar processos.
- Validar resultados.

Validação: executar uma tarefa real pelo O.R.O.S. e recuperar seu resultado.

## **Etapa 2.7 — Whisper**

- Substituir Base por Small Multilingual.
- Configurar faster-whisper.
- Integrar VAD.
- Implementar contextual prompting.
- Implementar normalização.
- Criar dataset pessoal de avaliação.

Validação: reconhecimento melhor que o modelo Base nas gravações de teste.

## **Etapa 2.8 — Execução independente**

- Integrar fila de tarefas.
- Implementar workers.
- Criar estados persistentes.
- Integrar supervisão.
- Criar atualizações de progresso.
- Testar concorrência.
- Testar recuperação.

Validação: o usuário consegue conversar enquanto uma tarefa está sendo executada.

## **Etapa 2.9 — Avaliação final**

- Testar estabilidade.
- Testar consumo de recursos.
- Testar qualidade.
- Testar ferramentas.
- Testar voz.
- Testar recuperação.
- Documentar limitações.

Validação: todos os critérios obrigatórios de aceite atendidos.

# **13. Plano de testes e critérios de aceite**

A Etapa 2 somente será considerada concluída quando as funcionalidades abaixo forem demonstradas.

| ID    | Teste            | Critério de aprovação                       |
| ----- | ---------------- | ------------------------------------------- |
| E2-01 | Inferência local | Modelo responde sem internet                |
| E2-02 | Português        | Comunicação natural e consistente           |
| E2-03 | Contexto         | Recupera informações relevantes             |
| E2-04 | Tool calling     | Solicita ferramentas com parâmetros válidos |
| E2-05 | Terminal         | Executa comandos autorizados                |
| E2-06 | Antigravity      | Integração funcional e verificável          |
| E2-07 | Obsidian         | Leitura e escrita funcionais                |
| E2-08 | Pesquisa         | Recupera fontes e produz sínteses           |
| E2-09 | Whisper          | Melhora mensurável em relação ao Base       |
| E2-10 | VAD              | Detecta corretamente segmentos de fala      |
| E2-11 | Concorrência     | Conversa não bloqueada por tarefas          |
| E2-12 | Recuperação      | Estado das tarefas preservado               |
| E2-13 | Recursos         | Sem esgotamento sistemático de RAM/VRAM     |
| E2-14 | Segurança        | Ferramentas respeitam permissões            |
| E2-15 | Honestidade      | Não declara operações sem evidências        |
| E2-16 | Proatividade     | Identifica descobertas relevantes           |
| E2-17 | Cloud-ready      | Provedor pode ser substituído pelo contrato |

## **13.1. Métricas obrigatórias**

Registrar:

- Tempo até a primeira resposta.
- Tokens por segundo.
- Tempo de carregamento.
- RAM máxima.
- VRAM máxima.
- Latência de tool calling.
- Taxa de chamadas válidas.
- Taxa de execução bem-sucedida.
- WER do Whisper.
- Taxa de correção contextual incorreta.
- Taxa de recuperação de tarefas.
- Consumo de recursos durante concorrência.

Metas iniciais de desempenho deverão ser estabelecidas após o benchmark do hardware real.

Um ponto importante: a confirmação imediata e a conclusão da inferência deverão possuir métricas separadas. Não devemos mascarar uma inferência lenta com uma resposta fixa e chamar isso de velocidade do modelo.

# **14. Limites de autonomia na Etapa 2**

A Etapa 2 já deverá permitir operações reais, mas a autonomia será progressiva.

| Operação                       | Política                      |
| ------------------------------ | ----------------------------- |
| Ler arquivos autorizados       | Automática                    |
| Pesquisar internet             | Automática                    |
| Pesquisar vault                | Automática                    |
| Criar rascunhos                | Automática                    |
| Editar notas autorizadas       | Conforme política             |
| Executar diagnóstico           | Automática                    |
| Executar comandos comuns       | Lista autorizada              |
| Instalar pacotes               | Confirmação                   |
| Alterar configurações críticas | Confirmação                   |
| Excluir arquivos               | Confirmação                   |
| Modificar o próprio Core       | Fora da autonomia desta etapa |

O O.R.O.S. deverá sempre conseguir explicar o que pretende executar e o que realmente executou.

# **15. O que fica para as próximas etapas**

| Etapa    | Responsabilidade                                              |
| -------- | ------------------------------------------------------------- |
| Etapa 3  | Cognitive Core avançado, planejamento e roteamento adaptativo |
| Etapa 4  | Execution Gateway completo e autonomia operacional            |
| Etapa 5  | Proatividade e supervisão avançada                            |
| Etapa 6  | Memória, aprendizado contextual e Focus Guardian              |
| Etapa 7  | Self-Evolution Engine                                         |
| Etapa 8  | Voz completa, TTS e interação contínua                        |
| Etapa 9  | Integrações avançadas e validação offline                     |
| Etapa 10 | OpenAI API e roteamento cloud-enhanced                        |

As etapas não são barreiras rígidas: contratos, segurança e observabilidade deverão ser preparados antecipadamente sempre que forem dependências das funcionalidades posteriores.

# **16. Definição de conclusão**

Ao terminar a Etapa 2, o O.R.O.S. deverá possuir um núcleo de inteligência local funcional.

Ele deverá conseguir conversar, compreender solicitações, consultar conhecimento, utilizar ferramentas, pesquisar informações, editar o vault e reconhecer sua voz com qualidade superior à configuração inicial.

Também deverá estar preparado para:

- Executar tarefas sem bloquear a conversa.
- Monitorar processos.
- Informar descobertas.
- Trabalhar com múltiplos perfis de inteligência.
- Operar sem internet.
- Receber um provedor cloud posteriormente.
- Participar da construção de suas próprias melhorias.

**O resultado esperado não é um chatbot local com acesso ao terminal. É o primeiro núcleo operacional de um assistente persistente, independente de provedor e preparado para desenvolver autonomia.**

# **17. Decisões que deverão permanecer abertas até os benchmarks**

Não devemos fingir que todas as escolhas técnicas estão definitivamente resolvidas.

Os seguintes pontos exigem testes:

1. Modelo principal definitivo entre os candidatos pequenos.
2. Quantização ideal.
3. Distribuição de camadas entre CPU e GPU.
4. Configuração ideal do contexto.
5. Whisper Small versus modelos maiores quantizados.
6. Melhor estratégia de concorrência entre LLM e Whisper.
7. Runtime definitivo para execução do Antigravity.
8. Estratégia de armazenamento e recuperação do contexto.

A escolha definitiva deverá ser documentada com resultados reais.

**Regra de engenharia:** nenhuma tecnologia será considerada superior simplesmente porque seu nome ou benchmark é mais impressionante. O que importa é seu desempenho nas tarefas reais do O.R.O.S.

## **Fontes técnicas de referência**

- [llama.cpp — servidor e inferência local](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md?utm_source=chatgpt.com).
- [OpenAI Whisper — comparação de tamanhos e consumo](https://github.com/openai/whisper/blob/main/README.md?plain=1&utm_source=chatgpt.com).
- [Whisper Large-v3 Turbo](https://huggingface.co/openai/whisper-large-v3-turbo?utm_source=chatgpt.com).
- [Gemma 4 — documentação oficial](https://gemma.ai/models/gemma-4/model-card/?utm_source=chatgpt.com).
- [Comparativo de modelos pequenos de linguagem em 2026](https://vdf.ai/blog/best-small-language-models/?utm_source=chatgpt.com).

**Minha observação mais importante:** a Etapa 2 não deve tentar colocar toda a inteligência do O.R.O.S. em um modelo de 4 bilhões de parâmetros. O diferencial será a combinação de um modelo local eficiente, ferramentas especializadas, memória persistente, execução assíncrona e uma arquitetura que permita evoluir. É assim que construiremos um assistente muito mais capaz do que o tamanho isolado do modelo sugeriria.

E manteria uma regra de projeto: **primeiro fazemos o O.R.O.S. local funcionar muito bem; depois adicionamos a OpenAI como ampliação de inteligência, nunca como dependência para ele existir.**

**Status do relatório:** especificação revisada. A implementação, os benchmarks e os testes ainda precisam ser realizados e registrados.

A próxima decisão técnica importante será o benchmark comparativo dos modelos no hardware de 16 GB de RAM e 4 GB de VRAM. Não quero que escolhamos um modelo por popularidade e depois precisemos reconstruir o runtime porque ele não consegue atender à velocidade e à concorrência desejadas.
