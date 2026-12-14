# Critérios de aceite por fase

- **F0:** auditoria dos módulos, banco, arquivos, busca, UI, duplicações, baseline e decisões registrada em documentos próprios. Concluída em 2026-12-14 com limites no audit.
- **F1:** entidades de módulos distintos se relacionam; consulta nos dois sentidos; IDs únicos; exclusão preserva integridade; migração em cópia e contratos aprovados.
- **F2:** vault indexado sem modificação; mudanças externas detectadas; conflitos não perdem dados; documento vinculado a várias entidades; PDF e notas pesquisáveis com páginas quando disponíveis.
- **F3:** STD-001 curso sem trilha; STD-002 trilha sem curso novo; STD-003 curso em várias trilhas; STD-004 plano sem trilha; STD-005 tipos mistos; STD-006 reordenar sem perder progresso; STD-007 pré-requisitos; STD-008 sessões/resultados; STD-009 progresso distinto de domínio; STD-010 arquivar sem quebrar referências.
- **F4:** projeto reúne todos os módulos; pesquisa alimenta vários projetos; exercício liga a entrega; fonte reutilizada; originais únicos.
- **F5:** recuperação transversal com citações verificáveis e escopo; resposta não atribui consulta a material não recuperado; funcionamento local sem serviço pago.
- **F6:** UI consistente, sem duplicação, grafo abre originais e navegação conserva contexto; Study opera sem grafo.
- **F7:** testes de regressão, integridade, sync, recuperação, desempenho, permissões, backup/restauração e offline aprovados; evidências registradas.

Uma fase só muda para `completed` quando implementação, integração, testes e evidências satisfazem todos os itens. Pendência bloqueante mantém `blocked` ou `in_progress`.
