Esse diretório é apenas para implementação, não deve ser commitado ou ir para o github. Toda a documentação dessa implementação deve ser feita normalmente na pasta docs/ seguindo os padrões da session-manager

Objetivo: implementar um sistema modular de eventos personalizáveis no OROS, capaz de reagir a comandos do usuário e acontecimentos do sistema operacional, coletar informações, executar capacidades existentes e produzir apresentações audiovisuais dinâmicas inspiradas no KOBI.

A implementação será dividida em três grandes etapas, independentes e incrementalmente testáveis. Não avançaremos para a próxima etapa sem validar os critérios de aceite da anterior.
1. Arquitetura geral
Camada transversal
Activities · Segurança · Persistência · Observabilidade

A arquitetura deve preservar as decisões do OROS 3.0: runtime integrado, execução híbrida, memória híbrida e migração incremental. O sistema de eventos será uma extensão das capacidades existentes, não um novo orquestrador independente.
2. Roadmap de implementação
Progresso do plano
0%

0 de 19 entregas marcadas como concluídasEVT-01Gatilhos personalizáveis

0/6
[ ] Auditoria dos componentes existentes
[ ] Registro persistente de gatilhos
[ ] Reconhecimento por voz e texto
[ ] Integração com eventos do Linux
[ ] Condições e controle de disparos
[ ] API de gerenciamento e validação
EVT-02Backend de execução

0/6
[ ] Contrato e registro de módulos
[ ] Integração com ferramentas existentes
[ ] Coleta paralela de informações
[ ] Composição de conteúdo e narração
[ ] Controle de execução e interrupções
[ ] Validação ponta a ponta do backend
EVT-03Frontend personalizável

0/7
[ ] Design system de apresentações
[ ] Biblioteca de cenas animadas
[ ] Sincronização audiovisual
[ ] Modos de apresentação
[ ] Editor visual de eventos
[ ] Integração Presence e WOR-E
[ ] Validação final ponta a ponta
 Copiar checklist MarkdownChecklist de planejamento. A marcação não representa validação automática do código.
