# OKE-F2-FINAL — validação parcial (2026-12-15)

F2 permanece `in_progress`; M1 não está liberado. Esta execução não iniciou F3.

## Diagnóstico e reuso

- Session-manager: `SESSION.md`, `TASKS.md` e `F2_PROGRESS.md` confrontados com código e resultados atuais.
- O backend não possuía observador `watchdog`/`watchfiles`/inotify reutilizável. `VaultIndex`, `KnowledgeCore`, PostgreSQL, `pdftotext`/`pdfinfo` e a UI existente foram reutilizados.
- O workspace continha mudanças simultâneas fora de OKE e mudanças não commitadas em `vault_index.py`, `repository.py` e testes Knowledge Core. Nenhuma foi descartada ou incluída em commit OKE.

## Vault e anexos

- Migração v6 registra tipo `vault_attachment` e referências de anexos. O índice aceita PDF, EPUB, DOCX, imagens e mídias usuais, preserva identidade por inode na renomeação e não duplica binários.
- Referências `![[...]]` e Markdown são resolvidas dentro da raiz registrada. Estados `resolved`, `missing`, `invalid` e `ambiguous` são persistidos. Symlinks e caminhos externos não são indexados.
- `VaultMonitor` usa inotify, debounce e `scan_paths` para arquivos; faz reconciliação completa no início, em mudanças de diretório/overflow e em auditoria espaçada. Teste real confirmou criação, edição, renomeação, exclusão e mudança durante parada do monitor sem varredura completa por evento de arquivo.
- Diário de escrita testado com dois processos e interrupções determinísticas em `prepared`, após rename, `claimed`, após link e `published`. Teste de escritor externo com caminho ocupado e outro com inode original aberto preservou as versões. Reconciliação de publicação anterior ao commit PostgreSQL e detecção de edição tardia no backup passaram.
- Garantia efetiva: o OROS não substitui um caminho ocupado no instante da publicação e preserva propostas e backups em conflitos testados. **Não há CAS atômico contra qualquer escritor externo.** A convergência depende de reconciliação posterior; não há garantia para todos os padrões de escrita externa ou todos os sistemas de arquivos.

## OCR real e PDFs do vault

- Tesseract `5.5.5`, idiomas `por` e `eng`, executado localmente. Nenhum PDF original do vault foi alterado.
- `05 Recursos` contém 31 PDFs. `pdftotext` recuperou texto em todas as páginas desses 31 arquivos; não havia amostra digitalizada pura. Uma página de `Tema 2 - Fundamentos de Computação em Nuvem.pdf` foi rasterizada em `/tmp` para amostra digitalizada em português. Outra amostra digitalizada em inglês e uma amostra mista foram geradas em `/tmp`.
- PostgreSQL isolado: amostra portuguesa `ready`, 1 página OCR, localizador página 1; inglesa `ready`, 1 página OCR; mista `ready`, 1 página OCR + 1 textual; PDF original `ready`, 39 páginas textuais.
- PDF vazio: `needs_ocr`, página 1 falhou. PDF corrompido e PDF protegido: `error`, sem seções. Reextração com idioma Tesseract indisponível (`zzz`) retornou `needs_ocr` e preservou o texto anteriormente pesquisável da página 1. Falha geral de reextração também preserva o índice anterior.
- Os PDFs do vault são material de teste do usuário; apenas metadados e contagens estão registrados aqui. As amostras derivadas e o banco de teste estão em `/tmp`.

## Verificações executadas

- `DJANGO_SECRET_KEY=... OROS_TEST_PG_DSN=... .venv/bin/pytest tests/knowledge_core -q`: **43 passed**.
- Regressão Knowledge/Vault/Projects e integração frontend focada: **56 passed** (linha de base anterior: 53 sem os 3 testes frontend).
- `DJANGO_SECRET_KEY=... .venv/bin/python backend/manage.py check`: **0 issues**.
- `node --check` em Notes, Library, Explore e `main.js`: **exit 0**.
- Banco `oros_oke_f2_fresh_20261215`: primeira migração **[1,2,3,4,5,6]**; segunda **[]**. Tipo e tabela de anexos confirmados.

## Inspeção visual e bloqueios

- Instância Django isolada respondeu `HTTP 200` em `127.0.0.1:8765` e foi encerrada. A ferramenta de navegador retornou `The browser access host is unavailable` e inventário sem navegadores; não houve screenshot nem teste visual dos fluxos.
- A validação visual de Notes, Vault, Library e Explore permanece pendente. Não declarar F2/M1 concluídos.
- A implementação local de monitor/anexos depende de trechos simultâneos não commitados em `backend/knowledge_core/vault_index.py` e `repository.py`. Para cumprir a restrição de não incluir trabalho externo, esses trechos OKE não foram commitados nesta execução. Resolver a separação antes de publicar ou integrar a fase.
