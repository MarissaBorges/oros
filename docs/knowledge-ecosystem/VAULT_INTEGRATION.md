# F2 — Integração com vault

O cadastro define raiz permitida e escopo de indexação. A varredura inicial é somente leitura, exclui `.obsidian`, `.git`, `.trash` e caminhos de sistema. Índice incremental usa caminho, inode quando disponível, tamanho, mtime e SHA-256; renomeação e exclusão geram eventos recuperáveis.

Uma escrita OKE exige hash esperado, backup verificável e substituição atômica. Divergência entre hash esperado e arquivo atual gera conflito, sem sobrescrever. O registro de sync mantém pendências após reinício. Links Obsidian, frontmatter, anexos e caminhos originais são preservados; abrir em Obsidian usa URL da origem.

Reutilizar parsing e leitura do `VaultBridgeService`; alinhar a escrita com o histórico do `VaultManager` antes de permitir sincronização bidirecional. Não habilitar escrita automática em vaults preexistentes sem ensaio de conflito e restauração.

Aceite: indexar sem modificar originais; detectar edição externa; bloquear overwrite conflitante; recuperar após interrupção; abrir arquivo original; testes com renomeação, anexos, falha de gravação e rollback.
