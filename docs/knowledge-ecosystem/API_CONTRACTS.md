# Contratos internos a validar antes da F1

Estes contratos são funcionais, independentes do formato HTTP final. Toda chamada recebe contexto de autorização, identificador de operação e resultado/erro tipado.

| Contrato | Entrada mínima | Saída e invariantes |
| --- | --- | --- |
| `register_entity` | módulo, tipo, `origin_system`, `origin_key`, título, metadados | ID estável; mesma chave de origem é idempotente; não copia corpo |
| `get_entity` | ID, escopo | identidade + estado; não expõe registro fora do escopo |
| `link_entities` | origem, destino, tipo, metadados | valida existência e tipo; evita aresta duplicada; relação reversa consultável |
| `list_relations` | ID, direção, filtros, paginação | arestas e entidades resolvidas, inclusive tombstone quando aplicável |
| `attach_document` | ID de documento, ID de entidade | múltiplos vínculos sem duplicar binário; versão/hash explícitos |
| `record_progress` | ID de atividade, estado, evidência | um estado real por atividade; composições apenas referenciam |
| `index_source` | ID, versão/hash, conteúdo extraído, localizadores | operação idempotente; índice derivado; origem e página preservadas |
| `retrieve` | consulta, escopo, módulos, filtros | trechos com ID, versão, origem, localizador e score; lacunas sinalizadas |

Testes de contrato obrigatórios: idempotência e colisão de identidade; ida/volta de relações; exclusão referencial; reuso de documento/curso/fonte; conflitos de escrita do vault; resultado sem fonte recuperada; independência sem IA. Rotas existentes `/api/vault/*`, `/api/projects` e `/api/research/*` permanecem compatíveis até migração explícita.
