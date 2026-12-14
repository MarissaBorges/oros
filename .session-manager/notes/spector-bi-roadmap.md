# Roadmap SPECTOR Business Intelligence & Google Places Zero-Cost

Programa de evolução multifonte do SPECTOR preservando a arquitetura OROS/SPECTOR.

## Fases SPECTOR-BI (14 tarefas)

| Ordem | ID | Título | Fase | Prioridade | Dependências | Status |
|---|---|---|---|---|---|---|
| 01 | SPECTOR-BI-01 | Auditoria da implementação atual | Fase I | P0 | — | completed |
| 02 | SPECTOR-BI-02 | Modelo de dados e semântica de evidências | Fase I | P0 | BI-01 | completed |
| 03 | SPECTOR-BI-03 | Entity Resolution Engine | Fase I | P0 | BI-02 | completed |
| 04 | SPECTOR-BI-04 | Discovery Engine multifonte | Fase II | P0 | BI-02, BI-03 | completed |
| 05 | SPECTOR-BI-07 | Web Enrichment Engine | Fase II | P0 | BI-02, BI-03, BI-04 | completed |
| 06 | SPECTOR-BI-06 | Inteligência cadastral e CNPJ (DuckDB/Parquet + BrasilAPI) | Fase II | P1 | BI-02, BI-03 | completed |
| 07 | SPECTOR-BI-05 | Integração Google Places API (condicional + Zero-Cost) | Fase II | P1 | BI-02, BI-04, GP-01..12 | completed |
| 08 | SPECTOR-BI-08 | Digital Presence Analyzer (Quick Scan + Deep Scan) | Fase III | P1 | BI-07 | completed |
| 09 | SPECTOR-BI-09 | Opportunity Engine orientado a evidências | Fase III | P1 | BI-02, BI-08 | completed |
| 10 | SPECTOR-BI-10 | Lead Scoring Engine | Fase III | P1 | BI-09 | completed |
| 11 | SPECTOR-BI-11 | Orquestração, performance e streaming SSE | Fase IV | P1 | BI-04..BI-10 | completed |
| 12 | SPECTOR-BI-12 | Evolução da interface e Config | Fase IV | P1 | BI-11, GP-07 | completed |
| 13 | SPECTOR-BI-13 | Testes de regressão e benchmark (50 empresas Catalão) | Fase V | P0 | BI-01..BI-12 | completed (offline suite verified; live internet benchmark pending) |
| 14 | SPECTOR-BI-14 | Segurança (SSRF/prompt isolation), observabilidade e estabilização | Fase V | P0 | BI-13 | completed |

## Trilha complementar — Google Places Zero-Cost Controller (12 tarefas)

| ID | Título | Prioridade | Dependências | Status |
|---|---|---|---|---|
| SPECTOR-GP-01 | Catálogo completo de 15 SKUs (Places API New) | P0 | BI-01 | completed |
| SPECTOR-GP-02 | FieldMask Intelligence e SKU Resolver | P0 | GP-01 | completed |
| SPECTOR-GP-03 | Quota Manager persistente (SQLite) | P0 | GP-01 | completed |
| SPECTOR-GP-04 | Reserva atômica transacional | P0 | GP-03 | completed |
| SPECTOR-GP-05 | Política de limites multinível (mensal/diário/minuto/pesquisa) | P0 | GP-03, GP-04 | completed |
| SPECTOR-GP-06 | Billing Cycle Manager (`America/Los_Angeles`) | P0 | GP-03 | completed |
| SPECTOR-GP-07 | Painel de consumo na aba Config e alertas OROS Pulse | P1 | GP-03, BI-12 | completed |
| SPECTOR-GP-08 | Reconciliação financeira com Google Cloud | P0 | GP-03 | completed |
| SPECTOR-GP-09 | Fail-Closed Policy e Circuit Breaker financeiro | P0 | GP-01..GP-08 | completed |
| SPECTOR-GP-10 | Intelligent Quota Router | P1 | GP-02, GP-05, GP-09 | completed |
| SPECTOR-GP-11 | Integração com SPECTOR Runtime e fallback gratuito | P0 | GP-09, BI-05 | completed |
| SPECTOR-GP-12 | Testes de segurança financeira (17 critérios obrigatórios) | P0 | GP-01..GP-11 | completed |

## Dependências de ambiente observadas
- Para Fase I (`BI-03`): fallback determinístico em Python puro ativo quando `rapidfuzz` não está instalado.
- Para Fases II/III: instalar `duckdb`, `pyarrow`, `selectolax`, `rapidfuzz`, `playwright` (+ Chromium) e `lighthouse` quando houver janela de instalação com rede.
