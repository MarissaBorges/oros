# F2 — Knowledge

Notas nativas em Markdown suportam título, tags, metadados, wikilinks, backlinks, revisão e relações com projeto, curso ou pesquisa. Vault externo é registrado como origem distinta; o Markdown do Obsidian continua arquivo original. Identidade da nota não depende exclusivamente do caminho.

Busca lexical por título e corpo e filtros por origem/tipo funcionam sem IA. Backlinks resolvem ambiguidades por identidade; referências não resolvidas permanecem visíveis. A visualização de relações reaproveita a interface existente, mas consulta relações do Core.

Aceite: criar/editar/reabrir nota nativa; relacionar a mais de um módulo; localizar por título/corpo; navegar nos dois sentidos; preservar histórico; nenhuma operação básica exige Intelligence.

Estado F2: `GET /api/knowledge/search` consulta título, corpo de nota e seções de documentos, com filtros `type` e `origin`. `GET /api/knowledge/entities/{id}` devolve identidade, tags, relações nos dois sentidos, backlinks e origem. `POST` no mesmo endpoint adiciona tag compartilhada ou relação pelo Core. A tela Explore apresenta essa navegação e abre PDF/arquivo do vault quando aplicável. Identidades de Projects/Research legados ainda exigem integração F4.
