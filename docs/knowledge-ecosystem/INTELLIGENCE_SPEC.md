# F5 — OROS Intelligence

Indexação incremental por versão do original, com busca lexical sempre disponível e pgvector para embeddings locais. Filtros por módulo, tipo, origem e escopo são aplicados antes de expor trechos. Recuperação combina texto, relações e documentos; reranking entra apenas após medição. Citação contém entidade, origem, versão e página/URL/caminho quando disponível.

O assistente monta contexto pela intenção, relata fontes efetivamente recuperadas e indica lacunas. Sugestões de vínculo, material e exercício são revisáveis; não alteram relações automaticamente. Uma falha de modelo ou índice não impede CRUD/Study.

Aceite: a pergunta sobre materiais de RAG no vault encontra projeto, notas, documentos, cursos e exercícios disponíveis com origem verificável. Se algum módulo não fornecer resultado, o assistente declara a ausência. Testar permissões, reindexação, documento alterado, resultado vazio e modo offline.
