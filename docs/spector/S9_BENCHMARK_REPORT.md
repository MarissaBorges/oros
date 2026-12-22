# SPECTOR S9 — Relatório de Benchmark Exploratório (Catalão–GO)

> **Aviso:** Este relatório é um **benchmark exploratório offline simulado** (`offline_simulated`). **Não** constitui homologação ao vivo do Google Places nem do Browser Use em produção.

## 1. Preflight Financeiro Real (`data/database/oros.sqlite3`)
- **Aprovado para chamadas reais:** `False`
- **Bloqueios ativos (fail-closed):** `google_places_licensing_not_authorized, shared_gcp_billing_account_usage_unverified`
- **Credencial `google_places` ativa:** `True` *(valor nunca exibido)*
- **Modo de cobrança:** `zero_cost` (`allow_paid_overage=False`)
- **Catálogo SKU válido:** `True`

## 2. Métricas Consolidadas (15 empresas × 5 segmentos — Catalão–GO simulado)
| Métrica | Resultado |
| --- | --- |
| Empresas analisadas / segmentos | 15 / 5 |
| Duração total / média por empresa | 155.17 ms / 10.34 ms |
| Cobertura CNPJ | 11/15 |
| Falsos positivos `CREATE_WEBSITE` | 0 |
| Problemas identificados / corroborados (≥75) | 20 / 4 |
| Problemas fora do portfólio isolados | 4 |
| Oportunidades duplicadas | 0 |
| Estados de faturamento (`annual_revenue`) | `{"estimated": 1, "unknown": 12, "conflicting": 1, "verified": 1}` |
| Investigações bloqueadas (fail-closed) | 2 |
| Early stops (`SufficiencyGate`) | 8/15 |
| Fontes consultadas / evitadas (`investigation_trace`) | 66 / 4 |
| Fallbacks acionados (`quick_scanner` / `cnpj_remote_api`) | 13 |
| Identificações CNPJ ambíguas rejeitadas | 0 |
| Chamadas `browser_use` (simulado) / `httpx` | 6 / 64 |
| Consumo real de tokens LLM | 0 |
| Chamadas reais Google Places | 0 (bloqueado pelo preflight) |
| Reviews brutos `google_places` expostos ao cliente | 0 |

## 2.1 Comparação Offline: S9 Anterior vs S9 Residual (Gap-Driven)
> **Nota:** métricas abaixo são de fixtures offline; **não** representam ganho medido de latência de rede real.
| Indicador | S9 Anterior (fixo) | S9 Residual (gap-driven) |
| --- | ---: | ---: |
| Cobertura CNPJ | 11/15 | 11/15 |
| Falsos positivos `CREATE_WEBSITE` | 0 | 0 |
| Oportunidades duplicadas | 0 | 0 |
| Early stops | 8/15 | 8/15 |
| Fontes consultadas / evitadas | n/d (sem trace) | 66 / 4 |
| Latência offline total | 170.23 ms | 155.17 ms |
| Consumo LLM | 0 tokens | 0 tokens |

## 3. Amostra por Empresa
| Segmento | Empresa | Site | CNPJ | Faturamento | Score | Prontidão | Pricing |
| --- | --- | --- | --- | --- | ---: | --- | --- |
| Clínicas e saúde | Clínica Sorriso Catalão | weak | sim | estimated | 79.9 | ready | R$ 38080.00 |
| Alimentação | Padaria Estação | spa | não | unknown | 77.5 | partial_economic_unknown | R$ 19680.00 |
| Serviços profissionais | Advocacia Rocha & Dias | weak | sim | unknown | 78.4 | partial_economic_unknown | R$ 38080.00 |
| Prestadores de serviços locais | Studio Movimento Fit | spa | sim | unknown | 77.5 | partial_economic_unknown | R$ 19680.00 |
| Comércio varejista | Varejo Central GO | spa | sim | unknown | 78.3 | partial_economic_unknown | R$ 65440.00 |
| Alimentação | Restaurante Sabor do Cerrado | weak | sim | unknown | 77.5 | partial_economic_unknown | R$ 19680.00 |
| Comércio varejista | Loja Popular Sudeste | weak | não | unknown | 77.5 | partial_economic_unknown | R$ 19680.00 |
| Prestadores de serviços locais | ClimaFrio Manutenção | weak | não | unknown | 77.5 | partial_economic_unknown | R$ 19680.00 |
| Alimentação | Bistrô Avenida | strong | sim | conflicting | 0.0 | insufficient_evidence | pending |
| Serviços profissionais | Contabilidade Triângulo | strong | sim | unknown | 0.0 | insufficient_evidence | pending |
| Comércio varejista | Casa Moderna Catalão | strong | sim | unknown | 0.0 | insufficient_evidence | pending |
| Clínicas e saúde | Centro Médico Goiano | strong | sim | verified | 0.0 | insufficient_evidence | pending |
| Serviços profissionais | Atelier Rosa Arquitetura | strong | sim | unknown | 0.0 | insufficient_evidence | pending |
| Prestadores de serviços locais | AutoTech Catalão | blocked | sim | unknown | 0.0 | insufficient_evidence | pending |
| Clínicas e saúde | Estética Bela Vida | blocked | não | unknown | 0.0 | insufficient_evidence | pending |
