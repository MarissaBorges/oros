# F2 — Integração com vault

O cadastro define raiz permitida e escopo de indexação. A varredura inicial é somente leitura, exclui `.obsidian`, `.git`, `.trash` e caminhos de sistema. Índice incremental usa caminho, inode quando disponível, tamanho, mtime e SHA-256; renomeação e exclusão geram eventos recuperáveis.

Uma escrita OKE exige hash esperado, lock por arquivo, diário durável, backup e publicação sem substituir um caminho ocupado. O lock usa `flock`: um processo encerrado o libera automaticamente; metadados de PID e expiração são renovados somente depois da aquisição. A expiração não autoriza roubar um lock ainda mantido pelo kernel.

Protocolo implementado em `backend/knowledge_core/vault_write.py`:

1. Adquirir lock e recuperar operações incompletas do diário.
2. Gravar a nova versão em arquivo temporário no mesmo filesystem, com `fsync`, e registrar estado `prepared`.
3. Verificar inode e hash, mover o original para backup e registrar `claimed`.
4. Verificar o backup e criar o caminho final com `link` exclusivo. Se outro processo ocupou o caminho, registrar conflito e preservar as versões.
5. Verificar os hashes, manter cópia da versão publicada, atualizar o índice/histórico e registrar `completed`.

Após interrupção, a próxima tentativa restaura o backup somente se o caminho final estiver livre. O diário e as versões preservadas permitem inspeção manual. A escrita automática permanece desabilitada. O protocolo **não é compare-and-swap atômico contra escritores externos arbitrários**: uma aplicação que ignore o lock ainda pode escrever em um inode aberto ou substituir o caminho depois da publicação. O backup preserva o inode original, e uma varredura posterior deve detectar divergência; monitoramento contínuo e testes de todas as janelas de interrupção ainda são pendentes.

Reutilizar parsing e leitura do `VaultBridgeService`; alinhar a escrita com o histórico do `VaultManager` antes de permitir sincronização bidirecional. Não habilitar escrita automática em vaults preexistentes sem ensaio de conflito e restauração.

Aceite: indexar sem modificar originais; detectar edição externa; bloquear overwrite conflitante; recuperar após interrupção; abrir arquivo original; testes com renomeação, anexos, falha de gravação e rollback.
