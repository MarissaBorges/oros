# Arquitetura alvo para F1–F7

1. **Interface:** SPA chama somente contratos HTTP de aplicação; estado seed é demonstração e não fonte de verdade.
2. **Serviços por módulo:** Knowledge, Study, Projects, Research e Library mantêm validação e conteúdo próprios. Cada serviço publica uma referência de identidade no Core.
3. **Shared Knowledge Core:** identidade estável, tipos, tags, relações, versões e política de exclusão. Uma transação mantém registro de domínio e identidade coerentes; operações entre filesystem e banco usam estado de sincronização recuperável.
4. **Dados:** PostgreSQL contém estruturas transacionais; pgvector e índice lexical são derivados; originais ficam em filesystem/vault. O Core não armazena o corpo integral dos conteúdos.
5. **Intelligence:** solicita recuperação por contrato, aplica escopo/permissões, anexa fonte, hash/versão e página quando disponível. Resposta sem trecho recuperado não cita aquele material.

O caminho local/offline exige que CRUD, navegação, progresso e busca lexical operem sem modelos ou serviço pago. Falhas de extração, OCR ou embeddings devem aparecer como estado reprocessável sem corromper o registro original.
