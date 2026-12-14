# Decisões de implementação após F0

| ID | Decisão | Evidência / consequência |
| --- | --- | --- |
| OKE-D01 | PostgreSQL será a fonte dos dados estruturados novos do ecossistema; pgvector será índice semântico derivado | O código atual é SQLite (`backend/infrastructure/persistence/database.py:25-40`); exige adaptador e migração controlada, não troca imediata |
| OKE-D02 | IDs globais estáveis serão atribuídos a registros de domínio por uma chave de origem única; `entities` guardará identidade e metadados mínimos | Evita duplicar cursos, projetos, notas e documentos; conteúdo permanece no módulo ou arquivo original |
| OKE-D03 | Relações tipadas terão origem e destino explícitos; consulta reversa é obrigatória; exclusão usa política de referência e tombstone | O grafo por wikilinks (`backend/vault.py:171-196`) não garante integridade referencial |
| OKE-D04 | Vault continua fonte dos arquivos Obsidian; escrita OKE exige comparação de hash, backup, histórico e tratamento de conflito | Hoje `VaultBridgeService.write_note` e `VaultManager` têm garantias diferentes |
| OKE-D05 | Research pessoal e Spector Research permanecem domínios distintos; fontes podem ser referenciadas por identidade comum sem mover os registros originais | Evita acoplar investigação pessoal a CRM |
| OKE-D06 | Progresso Study pertence ao conteúdo/atividade original; plano guarda apenas agendamento e estado de planejamento | Satisfaz STD-003, STD-006 e STD-009 sem duplicar progresso |
| OKE-D07 | Busca lexical funciona sem modelos; resultados semânticos dependem de índice local e nunca substituem proveniência verificável | Recuperação atual tem fallback BM25 e vetor por hash, que não é embedding semântico |
| OKE-D08 | Library distingue documento binário, versão, extração e referência por página; ficha de livro em Markdown não equivale a documento indexado | A aba Books atual é metadado do vault (`backend/vault_bridge.py:676-730`) |

Detalhes de SQL, nomes de endpoints públicos, limites de arquivo e políticas de retenção serão fechados em tarefas de contrato antes das migrações F1/F2. As decisões acima são arquitetura de domínio; não afirmam implementação existente.
