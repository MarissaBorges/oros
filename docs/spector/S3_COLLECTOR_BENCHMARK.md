# SPECTOR S3 — Comparativo `httpx + bs4` vs `browser-use==0.13.11` (Determinístico)

Data: 2026-12-21  
Chromium local: `/usr/bin/chromium`  
Versão fixada: **`browser-use==0.13.11`** (sem upgrade, modo **100% determinístico / zero tokens de LLM**, `enable_default_extensions=False`)

> **Esclarecimento técnico:** `htmx` é uma biblioteca frontend de atributos HTML; o equivalente Python já presente no `.venv` para scraping HTTP + HTML estruturado é **`httpx` (`0.28.1`) + `beautifulsoup4` (`4.15.0`)**. Ambos os coletores compartilham o **mesmo parser determinístico BS4 + JSON-LD** (`parse_html_to_source_result`).

---

## 1. Resultados Medidos — Servidor Loopback Determinístico (`127.0.0.1`)

| Alvo | Motor | Status | HTTP | Latência (ms) | CNPJs / Emails / WA / Relatos | Features Verificadas |
| --- | --- | --- | ---: | ---: | --- | --- |
| `/ssr` (Site institucional SSR + JSON-LD) | `httpx + bs4` | `ok` | 200 | **1,18** / **1,04** (hybrid) | 1 / 1 / 1 / 1 | 4/4 esperadas |
| `/ssr` | `browser-use 0.13.11` | `ok` | 200 | 1.466,36 | 1 / 1 / 1 / 1 | 4/4 esperadas |
| `/spa` (CSR/SPA hidratado por JS) | `httpx + bs4` | `js_required` | 200 | 0,66 | 0 / 0 / 0 / 0 | *(detectou shell JS e escalou)* |
| `/spa` | `browser-use 0.13.11` | `ok` | 200 | **887,51** | **1 / 1 / 1 / 1** | **5/5 esperadas** |
| `/spa` | `hybrid (httpx_first)` | `ok` (`browser_use`) | 200 | **886,48** | **1 / 1 / 1 / 1** | **5/5 esperadas** |
| `/reviews` (Listagem HTML estática) | `httpx + bs4` | `ok` | 200 | **0,97** / **1,04** (hybrid) | 0 / 0 / 0 / **3** | 0 *(sem falso positivo)* |
| `/reviews` | `browser-use 0.13.11` | `ok` | 200 | 903,26 | 0 / 0 / 0 / **3** | 0 *(sem falso positivo)* |
| `/captcha` (HTTP 403 + Turnstile) | `httpx + bs4` / `hybrid` | **`blocked`** | 403 | **0,65–2,02** | 0 / 0 / 0 / 0 | 0 *(não escalou Chromium)* |
| `/captcha` | `browser-use 0.13.11` | **`blocked`** | 200* | 896,01 | 0 / 0 / 0 / 0 | 0 *(gastou browser à toa)* |

\*`BrowserSession` não expõe o status HTTP bruto do documento principal; a detecção de bloqueio ocorreu pelo conteúdo Turnstile/CAPTCHA.

> **Nota sobre memória (RAM):** `rss_delta_mb` reportou `0.0` porque `resource.getrusage(RUSAGE_SELF).ru_maxrss` mede apenas o pico do processo pai Python — o Chromium roda em processos filhos separados (overhead real significativamente maior que `httpx + bs4`).

---

## 2. Resultados Medidos — URLs Públicas Controladas (`--live`, sem contorno de bloqueios)

| Alvo Público | Motor | Status | HTTP | Latência (ms) | Ganho `httpx + bs4` |
| --- | --- | --- | ---: | ---: | --- |
| `https://example.com` | `httpx + bs4` | `ok` | 200 | **266,92** | **11,5× mais rápido** |
| `https://example.com` | `browser-use 0.13.11` | `ok` | 200 | 3.071,60 | — |
| `https://www.reclameaqui.com.br/` | `httpx + bs4` | `ok` | 200 | **278,92** | Título real da home |
| `https://www.reclameaqui.com.br/` | `browser-use 0.13.11` | `ok`* | 200 | 4.276,72 | Título **`"Um momento…"`** (possível anti-bot PT-BR não detectado como `blocked`) |
| `https://www.consumidor.gov.br/pages/principal/` | `httpx + bs4` | `ok` | 200 | **356,44** | **11,9× mais rápido** |
| `https://www.consumidor.gov.br/pages/principal/` | `browser-use 0.13.11` | `ok` | 200 | 4.252,21 | — |
| `google.com/maps/search/...` | `httpx + bs4` | `js_required` | — | 0,00 | Roteado direto ao browser |
| `google.com/maps/search/...` | `browser-use 0.13.11` | `ok` | 200 | **14.277,33** | Único capaz de renderizar Maps |

\*No acesso headless do Reclame Aqui, o título `"Um momento…"` sugere página de desafio anti-bot/Cloudflare em PT-BR ainda não classificada como `blocked` pelo detector atual.

---

## 3. Veredicto e Estratégia Recomendada por Fonte

**Recomendação:** adotar **`HybridMultiSourceCollector(strategy="httpx_first")`** como padrão oficial do SPECTOR:
- **11× a 1.400× mais rápido** (live / loopback) e sem custo de subprocesso Chromium em páginas SSR/HTML.
- **Mesma precisão estrutural** (parser BS4 + JSON-LD compartilhado).
- **Escala automaticamente** para `browser-use==0.13.11` **apenas** quando `status == "js_required"` (SPAs e Google Maps).
- **Fail-closed absoluto:** nunca escala nem tenta contornar `status == "blocked"` (HTTP 401/403/429, CAPTCHA, Cloudflare Turnstile ou login wall).

| Fonte | Caminho Primário | Observação Real |
| --- | --- | --- |
| Site institucional (SSR / WordPress / JSON-LD) | `httpx + bs4` | Escala para `browser-use` apenas se shell JS vazio |
| Site institucional (SPA React/Next/Vue) | `browser-use 0.13.11` | Detectado automaticamente por `needs_browser_rendering` |
| Google Maps (fallback de cota Places) | `browser-use 0.13.11` | SPA obrigatória; aborta em consent wall/CAPTCHA |
| Consumidor.gov.br | `httpx + bs4` | Respondeu HTTP 200 SSR (~356 ms) |
| Reclame Aqui | `httpx + bs4` → fail-closed | Variável entre HTTP 403 e 200; no `browser-use` exibiu `"Um momento…"`, sinal de desafio anti-bot PT-BR a tratar como `blocked`/`unknown` sem contornar |
| Instagram / Facebook / LinkedIn | `blocked`/`unknown` sem API oficial | Login walls/anti-bot não devem ser contornados |
| Trustpilot / Tripadvisor / Lojas de Apps | `httpx + bs4` (com escalonamento só se `js_required`) | Respeitar 403/CAPTCHA por página |

---

## 4. Correções de Qualidade Encontradas pelo Próprio Benchmark
1. **`"não resolvido"` → falso `resolved=True`:** invertida a ordem de verificação em `http_collector.py` (`unresolved` antes de `resolved`).
2. **Reclamações gerando falso positivo de feature:** `_detect_features` agora roda **somente** quando `source == "official_website"` e **exclui** `<script>` e cards de review/reclamação (evitando que *"Não consigo marcar horário"* marque `online_booking = "verified"`).
3. **Config dir read-only no sandbox:** `_ensure_browser_use_config_dir()` redireciona `BROWSER_USE_CONFIG_DIR`/`XDG_CONFIG_HOME` para `/tmp/oros-browser-use-config` apenas quando `~/.config/browseruse` não é gravável.
4. **Downloads de extensões no boot do Chromium:** `enable_default_extensions=False` evita 3 downloads externos e garante inicialização rápida/offline.

Script reproduzível: [benchmark_spector_collectors.py](../../scripts/benchmark_spector_collectors.py) (`--live` opcional para URLs públicas).
