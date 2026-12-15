# F2 — Progresso verificável (2026-12-15)

## Implementado e exercitado

- Migrações transacionais `oke` v3–v5: notas, revisões, links, vaults, documentos, seções e histórico de escrita do vault.
- Notas nativas: criação, edição com hash esperado, revisões, wikilinks, backlinks, busca lexical e API/UI inicial.
- Vault: registro explícito, varredura de Markdown sem alteração dos originais, detecção de mudança/renomeação/ausência e escrita solicitada com lock entre processos, diário durável, backup e publicação sem substituir caminho ocupado. A identidade é preservada em renomeação por inode no mesmo filesystem. Ver [protocolo](VAULT_INTEGRATION.md).
- Library: importação com SHA-256, deduplicação, extração PDF com página, EPUB/DOCX com localizador, busca lexical, vínculos múltiplos e API/UI inicial. Arquivos compactados têm limite de entradas e de texto descompactado. Reextração por API aceita OCR/idioma e grava método por página, páginas falhadas, qualidade por cobertura e data.

## Evidência executada

- `DJANGO_SECRET_KEY=... OROS_TEST_PG_DSN=... .venv/bin/pytest tests/knowledge_core -q`: **30 passed** no PostgreSQL local isolado `oros_oke_f1`. Inclui dois processos escritores, ocupação externa do caminho, recuperação de operação interrompida, lock abandonado, documento corrompido, preservação do índice anterior após falha de reextração e contratos OCR simulados.
- `.venv/bin/pytest tests/knowledge tests/integration/test_knowledge_phase18.py tests/integration/test_vault_bridge_api.py tests/test_vault.py tests/test_vault_graph.py tests/test_api.py::test_projects_endpoint -q`: **53 passed**.
- `.venv/bin/python backend/manage.py check`: **0 issues**.
- `node --check frontend/js/views/native-notes.js` e `node --check frontend/js/views/library.js`: **exit 0** após correção de sintaxe.

## Pendências para aceite F2

- O novo protocolo não substitui um caminho ocupado por outro processo, mas não oferece CAS atômico contra aplicações externas que ignoram o lock. Faltam testes de todas as etapas de interrupção, detecção contínua de alterações em inode antigo, anexos e reconciliação automática do índice após crash entre publicação e commit PostgreSQL.
- Tesseract não está instalado no ambiente de teste. A seleção de páginas e falha do OCR foram testadas por simulação; a qualidade do OCR em PDFs digitalizados reais e o suporte a PDFs protegidos ainda não foram validados. A confiança por palavra permanece indisponível; a métrica registrada é cobertura de páginas.
- A interface ainda precisa de verificação visual e navegação contextual; filtros, tags compartilhadas e relações completas do Knowledge ainda não foram integrados.

F2 permanece `in_progress`. Nenhum marco M1 está declarado concluído.
