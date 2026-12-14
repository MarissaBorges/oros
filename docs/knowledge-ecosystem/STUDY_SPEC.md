# F3 — Study

Cursos são independentes de trilhas e planos. Suportam origem externa/interna/autodidata, plataforma, instrutor, URL, carga estimada, módulos, aulas, materiais, avaliação e conclusão. Trilhas compõem cursos existentes, leituras, exercícios e projetos em etapas ordenáveis, opcionais ou paralelas, com pré-requisitos. Planos compõem atividades e guardam metas, prazos, cronograma e execução planejada.

Exercícios/labs são objetos independentes, com instruções, avaliação, tentativas, resultados e evidências. Sessões registram tempo, notas, dificuldade e retomada. Competências têm níveis configuráveis e evidências próprias; domínio não é inferido da conclusão do curso.

**Invariante:** progresso real pertence ao ID do conteúdo/atividade, nunca ao item da trilha. Reordenar trilha não altera progresso; concluir curso em uma trilha reflete em todas. Plano pode guardar estado de agendamento separado.

Aceite obrigatório: STD-001–STD-010 em `ACCEPTANCE_CRITERIA.md`, com testes de contrato e interface. Study funciona com Intelligence e Knowledge Graph desligados.
