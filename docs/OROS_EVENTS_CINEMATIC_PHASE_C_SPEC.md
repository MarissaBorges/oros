# OROS Events Cinematic — Phase C Spec
## Conteúdo, personalização e inteligência contextual — C1–C6

Status: especificação oficial registrada em 2026-12-21. Este documento substitui integralmente prompts anteriores da Phase C e seu adendo C6.

## 1. Objetivo

Completar a integração funcional dos módulos Welcome, News, Technology Radar e Motivation, utilizando os contratos consolidados na Phase B e preservando integralmente os protótipos cinematográficos aprovados. Preparar News e Technology Radar para receber newsletters do Gmail como fontes complementares, sem implementar conexão efetiva nesta fase.

## 2. Diretrizes obrigatórias

- Utilizar session-manager e CodeGraph, aproveitar a recuperação/auditoria existentes e consultar TASKS, SESSION e relatórios A/B.
- Validar a conclusão da Phase B, agrupar C1–C6 num plano antes de editar e planejar arquivos afetados.
- Abrir cada arquivo apenas uma vez para leitura integral e concentrar suas alterações numa edição planejada; reabrir só para corrigir falhas verificadas.
- Reutilizar EventRunner, PresentationPayload, repositórios, configurações e serviços existentes.
- Preservar arquitetura LEAN, runtime integrado, alterações concorrentes e protótipos. Não adicionar orquestrador, engine, banco, provider ou abstração desnecessária.

## C1 — Welcome / Horizon

- Integrar `dashboardConfig.operatorName` pela sincronização de preferências existente; sem fonte paralela.
- Distinguir Cheguei, Bom dia e demais eventos configuráveis; usar horário/data locais pertinentes.
- Produzir título, saudação e segmentos narrativos compatíveis com Horizon.
- Usar fallback neutro sem nome. Saudações determinísticas sem LLM.

## C2 — News / Editorial

- Preservar RSS, fontes configuráveis, cache e fallback web autorizado existentes.
- Normalizar título, resumo, categoria, fonte, URL original, publicação e imagem quando disponíveis. Extrair imagem somente de metadados da fonte; sem busca indiscriminada.
- Preservar deduplicação, limites, timeout e atualidade; distinguir sem imagem, vazio, erro, provider indisponível e parcial.
- Não inventar fatos, imagens, fontes, datas ou resumos. Conteúdo externo é não confiável. Manter as proteções de URL/SSRF e compatibilidade com a API do Editorial.
- Compartilhar normalização com Technology conforme C6.

## C3 — Technology Radar / Nexus + Quantum

- Reutilizar coleta/normalização de News. Classificar deterministicamente: AI, Hardware, Software, Robotics, Cybersecurity, Research, Other; priorizar metadados/categorias RSS/regras simples; usar Other sem evidência.
- Fornecer disponibilidade, licença, relevância, impacto prático e aplicabilidade OROS somente quando sustentados pela fonte; opcionais ausentes permanecem ausentes.
- A categoria alimentará no frontend futuro os efeitos aprovados: AI redes neurais; Hardware circuitos; Software fluxos de código; Robotics wireframe; Cybersecurity varredura digital; Research partículas; Other efeito neutro.
- Backend entrega categoria/dados. Não gerar HTML/CSS/JS. Preparar múltiplas origens conforme C6.

## C4 — Motivation / Adaptive Journey

- Seleção contextual determinística a partir de evento/horário, objetivos ativos, tarefas elegíveis, dependências explícitas, progresso confirmado, checkpoint, projetos interrompidos e conclusões verificadas, quando já disponíveis.
- Reutilizar resultados do evento; execução isolada consulta apenas o mínimo. Não depender da ordem visual.
- Ambientes: Ascension (conclusões verificadas), Beyond (preparação/objetivos futuros), Ignition (retomada/continuidade), Serenity (fim do dia ou redução objetiva de sobrecarga).
- Contrato: ambiente, contexto utilizado, segmentos, próximo passo e id de tarefa/objetivo quando aplicáveis.
- Sem inferências psicológicas, culpa, pressão, mutações automáticas, dependências/checkpoints/conclusões fabricados, motor decisório separado ou dependência da Phase E. Fallback neutro.

## C5 — Eficiência e compatibilidade

- Preservar concorrência, cache, timeout, cancelamento e resultados parciais; compartilhar snapshots na execução.
- Sem consultas redundantes, chamadas LLM obrigatórias ou alteração das sequências Cheguei/Bom dia.
- Preservar contratos Phase B, disponibilidade/completude/versão, Presentation Controller e autorização.
- Não editar protótipos nem criar infraestrutura paralela de notícias.

## C6 — Email como fonte de informação

Gmail deverá alimentar News por newsletters jornalísticas e Technology por newsletters tecnológicas, além de Relay, por uma coleta compartilhada futura. Nesta fase:

- Contratos devem representar RSS, newsletter, web search e fontes oficiais com origem, remetente, data, URL original e id de mensagem quando disponíveis.
- Preparar normalização partilhada, classificação configurável por remetente/labels/categoria e destinos News/Technology/Email/múltiplos/exclusão.
- Preparar deduplicação RSS/newsletter/web com proveniência preservada e exclusão configurável de newsletter já apresentada de Relay.
- Reusar config/auth atuais e fixtures explícitas. Conteúdo é não confiável.
- Nenhuma mensagem real acessada; sem marcar lida, arquivar, apagar, mudar label, enviar ou configurar OAuth.
- Phase D implementará autenticação, coleta compartilhada, cache, classificação/distribuição reais, controle de requisições e permissões. Não declarar Gmail operacional em C.

## 3. Testes obrigatórios

Welcome: nome, fallback, Cheguei/Bom dia/custom. News: RSS com/sem imagem, metadados, deduplicação, falhas/parciais e conteúdo seguro. Technology: sete categorias, Other, opcionais ausentes e contrato. Motivation: quatro ambientes, precedência, fallback, dependências, execução isolada/completa, compartilhamento e ausência de mutações. Newsletters: fixtures, configuração, distribuição, deduplicação multi-origem, proveniência, exclusão Relay, imutabilidade e Gmail não configurado. Regressão: contratos, sequências, EventRunner, Presentation Controller, cache/timeout/cancelamento, sem LLM obrigatório, `git diff --check`. Diferenciar mocks, fixtures, serviços e fontes externas; manter blockers conhecidos documentados.

## 4. Aceite e entregáveis

Critérios: nome/fallback; dados News normalizados; categorias Technology; ambientes e próximo passo elegível de Motivation com snapshots compartilhados; contratos e distribuição multi-origem com proveniência; nenhum Gmail real, LLM obrigatório ou alteração de sequência; compatibilidade Phase B e protótipos; evidências e limitações.

Entregáveis: este spec, implementação C1–C6, relatório `OROS_EVENTS_CINEMATIC_PHASE_C.md`, exemplos de payloads e distribuição, matriz de campos, testes/LLM e atualizações de Phase B, TASKS e SESSION. Critério não atendido deve ser marcado pendente; Phase D não inicia automaticamente.

### Matriz completa de validação solicitada

1. Welcome: nome configurado. 2. Welcome: fallback sem nome. 3. Welcome: Cheguei, Bom dia e evento configurável.
4. News: RSS com/sem imagem. 5. News: metadados/fontes preservados. 6. News: deduplicação. 7. News: provider indisponível/parcial. 8. News: conteúdo externo tratado com segurança.
9. Technology: categorias determinísticas. 10. Technology: Other sem evidência. 11. Technology: opcionais ausentes preservados. 12. Technology: compatibilidade de contrato.
13. Motivation: quatro ambientes. 14. Motivation: precedência. 15. Motivation: fallback. 16. Motivation: próximo passo respeita dependências. 17. Motivation: execução isolada. 18. Motivation: dentro de evento completo. 19. Motivation: reutilização sem consulta redundante. 20. Motivation: nenhuma mutação automática.
21. Newsletter: normalização com fixtures. 22. Newsletter: classificação remetente/configuração. 23. Newsletter: distribuição News/Technology/Email. 24. Newsletter: deduplicação entre origens. 25. Newsletter: proveniência. 26. Newsletter: exclusão Relay configurável. 27. Newsletter: mensagem original não alterada. 28. Newsletter: Gmail não configurado/não acessado.
29. Contratos Phase B compatíveis. 30. Sequências preservadas. 31. EventRunner sem regressão. 32. Presentation Controller sem regressão. 33. Cache/timeout/cancelamento preservados. 34. Sem LLM obrigatório. 35. `git diff --check`.

### Critérios de aceite

- [ ] Welcome usa nome ou fallback neutro.
- [ ] News entrega dados editoriais normalizados.
- [ ] Technology classifica as categorias previstas.
- [ ] Motivation escolhe ambiente a partir de evidências disponíveis.
- [ ] Motivation oferece próximo passo elegível quando disponível.
- [ ] Motivation reutiliza contexto existente.
- [ ] News/Technology suportam contratos de múltiplas fontes.
- [ ] Newsletter tem origem e proveniência identificáveis.
- [ ] Normalização/deduplicação multi-origem testadas.
- [ ] Regras de distribuição preparadas e testadas.
- [ ] Nenhum provider Gmail fictício ou acesso Gmail real.
- [ ] Nenhuma chamada LLM obrigatória.
- [ ] Compatibilidade Phase B e sequências preservadas.
- [ ] Protótipos não alterados.
- [ ] Evidências, limitações e pendências registradas.

## 5. Fora de escopo

Providers de Weather/Email/Calendar; Gmail/OAuth real; Music/Cortex; enriquecimento de projeto Phase E; alterações visuais, Presentation Shell, sequência de eventos ou correções de outras frentes.
