# F2 — Progresso verificável (2026-12-15)

Atualização OKE-F2-FINAL: [evidência detalhada](F2_FINAL_VALIDATION.md). F2 e M1 permanecem pendentes.

## Implementado e exercitado

- Migrações transacionais `oke` v3–v5: notas, revisões, links, vaults, documentos, seções e histórico de escrita do vault.
- Notas nativas: criação, edição com hash esperado, revisões, wikilinks, backlinks, busca lexical e API/UI inicial.
- Navegação compartilhada: consulta de relações nos dois sentidos, tags, backlinks, origem e busca filtrável por tipo/origem entre entidades, notas e seções documentais. A tela Explore permite abrir relações e acessar o original quando há vault ou documento.
- Vault: registro explícito, varredura de Markdown sem alteração dos originais, detecção de mudança/renomeação/ausência e escrita solicitada com lock entre processos, diário durável, backup e publicação sem substituir caminho ocupado. A identidade é preservada em renomeação por inode no mesmo filesystem. Ver [protocolo](VAULT_INTEGRATION.md).
- Library: importação com SHA-256, deduplicação, extração PDF com página, EPUB/DOCX com localizador, busca lexical, vínculos múltiplos e API/UI inicial. Arquivos compactados têm limite de entradas e de texto descompactado. Reextração por API aceita OCR/idioma e grava método por página, páginas falhadas, qualidade por cobertura e data.

## Evidência executada

- `DJANGO_SECRET_KEY=... OROS_TEST_PG_DSN=... .venv/bin/pytest tests/knowledge_core -q`: **43 passed** no PostgreSQL local isolado `oros_oke_f1`. Inclui monitor inotify, anexos, interrupções do diário, recuperação PostgreSQL e reextração.
- Regressão Knowledge/Vault/Projects e integração frontend focada: **56 passed**; a linha de base anterior era 53 sem os 3 testes frontend.
- `.venv/bin/python backend/manage.py check`: **0 issues**.
- `node --check frontend/js/views/native-notes.js` e `node --check frontend/js/views/library.js`: **exit 0** após correção de sintaxe.

## Pendências para aceite F2

- O protocolo não oferece CAS atômico contra aplicações externas arbitrárias. Monitor, anexos e reconciliação passaram em testes, mas seus arquivos locais ainda não foram commitados por sobreposição com alterações simultâneas em `vault_index.py`/`repository.py`.
- OCR real com Tesseract `5.5.5` passou em português, inglês, documento misto, vazio, corrompido e protegido; `confidence` por palavra segue indisponível. A amostra digitalizada em português foi derivada temporariamente de PDF de `05 Recursos`.
- A interface Explore e os demais fluxos ainda precisam de verificação visual. O navegador automatizado estava indisponível; apenas HTTP 200, testes de API e sintaxe foram verificados. Projects/Research legados aguardam F4.

F2 permanece `in_progress`. Nenhum marco M1 está declarado concluído.
