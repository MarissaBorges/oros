# Modelo de dados proposto

## F1 — Core

`entities(id UUID PK, entity_type, origin_system, origin_key, title, metadata JSONB, created_at, updated_at, deleted_at)`; chave única `(origin_system, origin_key)`. O tipo é validado pelo registro do Core. Corpo de curso, projeto ou documento não entra em `entities`.

`entity_types(key, module)` registra os tipos permitidos; `entities.entity_type` possui FK. Módulos podem registrar novos tipos por contrato interno sem alterar o esquema.

`relations(id UUID PK, source_entity_id FK, target_entity_id FK, relation_type, metadata JSONB, created_at)`; relação dirigida por padrão, com consulta reversa. Simetria é semântica do tipo e não exige duas linhas. Índice em ambos os FKs; política explícita de tombstone para exclusões.

`tags`, `entity_tags`, `entity_versions` com unicidade por namespace/tag, FK e histórico de alterações. `entity_versions` guarda delta/metadados de identidade, não cópia do corpo. Mudanças de conteúdo pertencem ao módulo original.

## F2–F5 — propriedade por módulo

- Knowledge: `notes`, `vaults`, `vault_files`, revisões de nota e estado de sync; chave estável de origem separada do caminho mutável.
- Library: `documents`, `document_versions`, `document_pages` e extrações; SHA-256 do binário para deduplicação. Documento pode ter múltiplas relações com cursos/projetos.
- Study: cursos, módulos, aulas, trilhas, etapas, planos, itens de plano, exercícios, tentativas, sessões, competências e evidências. Progresso por ID do conteúdo ou atividade; ordenação de etapa é apenas composição.
- Projects: registro persistido de projeto e entregas, ligado ao scanner existente por chave de origem.
- Research: investigação, fonte única, uso de fonte, descoberta e referências rastreáveis.
- Intelligence: chunks e embeddings derivados por `(entity_id, version_hash, locator)`; citação preserva página, URL ou caminho. Reindexação não altera o original.

Toda tabela nova será versionada e terá política de reversão. Detalhes de constraints serão verificados com testes PostgreSQL antes de corte.
