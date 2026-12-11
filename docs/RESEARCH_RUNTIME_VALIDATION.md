# Research Runtime — validação de 2026-12-10

## Alterações

- `runtime.py`, `views.py`: import de semântica, estado terminal SSE, log de exceções, preservação de referências e isolamento de conteúdo externo.
- `providers/base.py`, `multi.py`: métricas, estados corretos, timeout agregado e resultados intercalados por fonte.
- `providers/searxng.py`, `providers/langchain_tools.py`: SearXNG JSON e tools LangChain opcionais para Tavily, Exa e Google Scholar. As chaves vêm somente do ambiente ou do `.env` local, nunca do código.
- `settings.yml`, `docker-compose.yml`: HTML e JSON habilitados, imagem SearXNG fixada em `2026.12.6-410179429`, sem repasse do `.env` inteiro aos contêineres.
- `research.js`: usa o tipo de evento dentro do JSON SSE, distingue estados e interrupção, mantém documentos recebidos e mostra links de referência.
- `pyproject.toml`, `uv.lock`: extra opcional `research-tools` para as integrações LangChain.
- `tests/knowledge/test_research_pipeline.py`: contratos dos cinco estados e terminal SSE; `tests/__init__.py` evita colisão com pacote `tests` de terceiros.

## Comandos e evidências

- `docker pull searxng/searxng:2026.12.6-410179429`: imagem obtida com digest `sha256:649ac027b32c7175cd21f7dfb52d2aac208a4366d8fdb5df9861320b8c377581`.
- `docker compose config --quiet` e `docker compose up -d searxng`: sucesso.
- `curl http://127.0.0.1:8081/healthz`: HTTP 200.
- `curl 'http://127.0.0.1:8081/search?q=machine+learning&format=json'`: HTTP 200, JSON válido, 29 resultados. Antes da correção, o mesmo formato retornava HTTP 403.
- Buscas diretas reais: OpenAlex, Crossref, arXiv, PubMed, Wikipedia, Tavily, Exa e Google Scholar retornaram documentos e URLs. Semantic Scholar respondeu com limite de taxa.
- PubMed com termo inexistente: `EMPTY`, zero documentos.
- Simulação Crossref indisponível com OpenAlex real: `PARTIAL`, dois documentos. Todas as fontes simuladas indisponíveis: `UNAVAILABLE` nos testes novos.
- Django SSE com nove fontes e as três tools: HTTP 200, eventos `started`, `planning`, `searching`, `reranking`, `evidence`, `completed`; estado `PARTIAL` por limite de taxa no Semantic Scholar; citações incluem Tavily, Exa e Google Scholar. Com SearXNG incluído, o SSE também entregou referência de `searxng`.
- Django SSE após isolamento: HTTP 200, `SUCCESS`, cinco documentos OpenAlex, registro externo isolado presente.
- `OROS_CFG__EXECUTION__RESOURCE_AWARE=false .venv/bin/python -B -m pytest -q tests/knowledge/test_research_pipeline.py tests/knowledge/test_web_research_e2.py tests/knowledge/test_research_sessions_e2.py tests/integration/test_frontend_v2_official.py`: 29 passaram. A variável só foi usada no processo de teste porque o probe local mediu CPU 100% contra limite 85%, impedindo despacho de tarefas de fundo.
- `node --check frontend/js/views/research.js`, `compileall`, `git diff --check`: passaram.

## Pendências

- A inspeção visual da aba Research não ocorreu: o host de navegador da sessão informou `browser access host is unavailable`. A entrega dos links foi confirmada no SSE e na renderização do código, sem captura visual.
- Suíte geral sob a variável de teste: 339 passaram, 23 falharam, um foi desmarcado. Uma falha isolada confirma divergência preexistente entre teste que espera Spector desabilitado e configuração carregada que o habilita. Não usar essa rodada como aprovação da suíte integral.
- Suíte geral sob configuração normal: 29 falhas. Elas incluem tarefas de fundo não despachadas com o probe de CPU em 100%, Spector habilitado onde testes esperam desabilitado, contratos antigos de voz/UI, versão instalada do `agy` diferente da esperada, acesso a socket negado no sandbox e Piper TTS sem reprodução. Não houve alteração desses módulos nesta etapa; a suíte integral permanece pendente.
- O traceback histórico `KeyError: default_doi_resolver` não apareceu nos logs atuais; o serviço operacional respondeu à busca JSON real.
- Reiniciar o processo Django já em execução para carregar as novas chaves e registrar as tools opcionais.

## Research no Chat (2026-12-10)

- `backend/research_runtime/chat_bridge.py`: sessões e documentos do Research persistidos em SQLite; associação à conversa; recuperação lexical de passagens com proveniência e URLs. O texto completo extraído fica no banco, enquanto apenas trechos relevantes entram no prompt.
- `backend/views.py`, `backend/urls.py`: endpoint `POST /api/research/attach`; pesquisa pedida diretamente no Chat aciona o Research Runtime, emite eventos `research_start` e `research_done`, associa a sessão e entrega citações no evento `done`. Perguntas posteriores recuperam documentos da mesma conversa.
- `backend/orchestrator.py`: `web_search` do Chat usa o Research Runtime; `research_documents` permite ao próprio agente fazer outras consultas sobre os documentos persistidos. Conteúdo externo entra no prompt como dados não confiáveis e com limite de tamanho.
- `frontend/js/views/research.js`, `frontend/js/views/chat.js`: ação “Perguntar ao OROS”, referências clicáveis nas respostas e exibição explícita de fontes indisponíveis.
- `tests/knowledge/test_research_chat_bridge.py`: persistência, recuperação após reabertura do banco, intenção de pesquisa, associação por HTTP e entrega de citações pelo SSE.
- Comando: `DJANGO_SETTINGS_MODULE=backend.settings .venv/bin/pytest -q tests/knowledge/test_research_chat_bridge.py tests/knowledge/test_research_pipeline.py tests/integration/test_frontend_v2_official.py` → 18 passaram.
- Teste real via `django.test.Client` no endpoint `/api/chat/stream` com OpenAlex, Crossref, arXiv e PubMed registrados e Ollama `qwen3:4b-instruct`: primeira execução emitiu `research_start`, `research_done` com `SUCCESS` e cinco documentos (arXiv/Crossref) e `done` com resposta citando URL real. O agente iniciou uma consulta complementar (`research_start`, `research_done` com dez documentos), e uma pergunta posterior emitiu `done` com cinco referências recuperadas e resposta referenciando `http://hdl.handle.net/11449/138929`. Histórico persistido: duas mensagens após primeiro turno. Banco temporário em `/tmp`, sem alterar o histórico do usuário.
- O navegador integrado da sessão estava indisponível (`browser access host is unavailable`), mas a inspeção visual foi concluída em Chrome headless via Playwright, com servidor Django e banco SQLite temporários. Pesquisa real `perovskite solar cell efficiency` → `POST /api/research/stream` HTTP 200, 12 links renderizados e botão “Perguntar ao OROS” visível (`/tmp/oros-research-ui.png`). Clique → `POST /api/chat/history` HTTP 200, `POST /api/research/attach` HTTP 200, navegação para Chat com título da pesquisa (`/tmp/oros-chat-ui.png`). Pergunta de seguimento → `POST /api/chat/stream` HTTP 200 e cinco links clicáveis na resposta (`/tmp/oros-chat-citations-ui.png`).
- A inspeção dessa resposta revelou fontes de baixa relevância para uma pergunta curta; `chat_bridge.retrieve` agora combina a pergunta com o tema da pesquisa associada e remove títulos duplicados. Uma consulta sobre o banco real reordenou o estudo diretamente pertinente para a primeira posição.
- Nova rodada visual após o ajuste: `POST /api/research/stream` HTTP 200, 12 referências; `POST /api/research/attach` HTTP 200; `POST /api/chat/stream` HTTP 200, cinco referências visíveis e primeira referência `https://doi.org/10.1016/j.mset.2023.04.007`. Capturas finais: `docs/evidence/research-to-chat-research.png` e `docs/evidence/research-to-chat-citations.png`.
- Repetição após adicionar `research_documents`: `research_done: success` com cinco documentos; o próprio agente iniciou outra consulta (`research_done: success`, onze documentos); `done` devolveu cinco URLs e resposta citando estudo identificável. A pergunta posterior gerou `done` com cinco fontes e referência `http://hdl.handle.net/11449/138929`, sem novo `research_start`.
