# F1 — Plano de migração controlada

1. Criar backup consistente do SQLite principal e legado e snapshot do vault; registrar checksums e testar restauração em diretório isolado.
2. Subir PostgreSQL local isolado e verificar a disponibilidade de pgvector para F5. Aplicar migrações F1 versionadas em banco vazio e em cópia; testar reversão das alterações reversíveis. Ausência de pgvector bloqueia a indexação semântica, não o registro de identidade F1.
3. Mapear chaves legadas para IDs globais sem alterar registros originais. Migrar por lotes idempotentes, reconciliando contagens, FKs e checksums por domínio.
4. Executar leitura comparativa; manter SQLite como fonte de escrita até passar testes de equivalência e recuperação após falha.
5. Preparar corte com janela, backup novo, plano de rollback e observabilidade. A mudança da fonte de escrita é ação separada e só ocorre com evidência de restauração.

`DATA_MIGRATION_AUDIT.md` contém o inventário inicial. Índices lexicais/vetoriais são recriáveis; arquivos originais não são movidos durante F1. Falha de PostgreSQL deixa o legado íntegro e sinaliza indisponibilidade do Core.
