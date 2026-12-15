# F2 — Library

Importar PDF, EPUB e DOCX como documentos identificados por hash e origem. Manter binário original no filesystem/vault; extrair metadados e texto em processo reexecutável. OCR é etapa opcional quando extração nativa não produz texto suficiente. Falhas deixam estado e diagnóstico, sem apagar o arquivo.

Representar página/localizador quando o formato permitir. Um documento pode ser vinculado a múltiplos cursos, projetos, notas e pesquisas por relações do Core. A ficha Markdown de livro existente é catálogo, não substitui extração documental.

Aceite: importar e reabrir cada formato; não duplicar binário por reimportação; PDF pesquisável com página citável; múltiplos vínculos preservados; visualizador abre original; testes com documento vazio, corrompido, duplicado e OCR indisponível.

Estado de implementação F2: a reextração usa `POST /api/library/documents/{id}` com `ocr` booleano e `language` (códigos Tesseract). Páginas sem texto entram no OCR somente quando solicitado e quando Poppler/Tesseract estão disponíveis. Metadados registram método, idioma, páginas processadas, método por página, páginas falhadas, data, versão do mecanismo quando disponível e qualidade como fração de páginas com texto. `confidence` fica nulo quando o mecanismo não fornece pontuação. Uma falha geral mantém as seções indexadas anteriormente.
