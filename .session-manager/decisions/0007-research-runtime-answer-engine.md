# ADR-0007: O.R.O.S. Research Runtime — Motor de Respostas (Answer Engine)

## Contexto

O O.R.O.S. dependia de scraping direto do DuckDuckGo em `backend/research.py` (`/api/research`), que falha quando o DuckDuckGo bloqueia requisições automatizadas (HTTP 202 com desafio `anomaly.js`). Além disso, não existia um runtime de pesquisa compartilhado: cada módulo (Research Lab, Spector) teria sua própria lógica de busca, duplicando código e aumentando a manutenção.

As mudanças aprovadas anteriormente removeram o gate `offline_mode` de `web_search`/`web_extract` e ativaram o Spector por padrão, mas a busca ainda dependia de uma única fonte externa sujeita a bloqueios.

## Decisão

Criar um **O.R.O.S. Research Runtime** compartilhado, inspirado em motores de resposta (Perplexity, ChatGPT Search, Google AI Mode), com os seguintes pilares:

1. **Agentic RAG + Search as Code**: o orquestrador controla programavelmente recuperação, classificação, filtragem e execução de múltiplas consultas antes de retornar ao LLM, reduzindo chamadas ao modelo, consumo de tokens, latência e ruído no contexto.
2. **Recuperação híbrida**: BM25 (lexical) + BGE-M3 (semântica) + BGE Reranker (cross-encoder), com degradação graciosa para lexical quando torch/sentence-transformers não estiverem disponíveis (restrição VRAM GTX 1650 4 GB).
3. **Metabuscador auto-hospedado**: SearXNG como fonte primária de busca, com fallback para DuckDuckGo (legado) quando indisponível.
4. **Extração seletiva**: Trafilatura + BeautifulSoup; navegador (Playwright) só como último recurso, desligado por padrão.
5. **Evidence Graph**: cruzamento de fontes, detecção de contradições (claims single-valued com múltiplos valores), verificação de independência (>=2 fontes independentes = "verified"), proveniência (URL, título, trecho, confiança).
6. **Knowledge Memory persistente**: Qdrant (indexação vetorial) + Vault (checkpoints SHA-256) para reuso de pesquisas anteriores, detecção de informações desatualizadas e identificação de lacunas de conhecimento.
7. **Streaming de resultados**: endpoint SSE `/api/research/stream` emite eventos incrementais (started, planning, searching, adaptive_search, reranking, evidence, completed, error) para o frontend renderizar à medida que ocorrem.

## Alternativas consideradas

- **Manter scraping direto DuckDuckGo**: rejeitado — bloqueado por anti-bot (HTTP 202 `anomaly.js`), não confiável para produção.
- **Usar apenas SearXNG sem fallback**: rejeitado — SearXNG requer configuração operacional (contact_url, reverse proxy) que pode falhar; o fallback DDG garante funcionamento contínuo.
- **Runtime por módulo (Research Lab e Spector separados)**: rejeitado — duplicaria lógica de busca, violaria o princípio de modularidade propósitoful e aumentaria o custo de manutenção.

## Consequências

### Positivas
- Pesquisa funciona mesmo quando o DuckDuckGo direto bloqueia (SearXNG ou fallback DDG).
- Busca paralela reduz latência (consultas lexicais + semânticas em paralelo).
- Evidence Graph fornece citações rastreáveis e detecção de contradições.
- Knowledge Memory permite reuso de pesquisas; o OROS não começa do zero em investigações futuras.
- Streaming no frontend melhora a percepção de desempenho (resultados aparecem incrementalmente).
- Modelo local (qwen2.5:3b/qwen3:4b) suficiente graças à infraestrutura de recuperação eficiente.

### Negativas / Riscos
- SearXNG requer Docker e configuração operacional (contact_url, reverse proxy com headers X-Forwarded-For para evitar bloqueio de bot detection).
- Dependência externa de metabuscador (SearXNG ou DDG) para descoberta de fontes.
- BGE-M3/BGE Reranker consomem VRAM; carregamento sob demanda mitigado por degradação para BM25.
- Qualidade dos resultados depende das engines configuradas no SearXNG.

## Status

Aceito e implementado (commits `f3b2988`, `c8ac4db`, `1d29dd9`, `c85fdc8`, `48c233b`, `95504ff`).

## Data

2026-12-10
