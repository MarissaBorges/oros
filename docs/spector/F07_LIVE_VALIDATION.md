# F07 — validação externa controlada

Data: 2026-12-11. Execução local de `tests/spector/validate_research_f07_live.py` com banco SQLite temporário. Nenhum endpoint foi exposto nem dado do operador foi enviado.

## Fontes e resultado

| Fonte pública | Resultado F07 | Tentativas |
|---|---|---:|
| `https://www.python.org/psf-landing/` | `completed`; afirmação literal sobre o nome da Python Software Foundation | 1 |
| `https://en.wikipedia.org/wiki/Python_Software_Foundation` | `completed`; mesma afirmação, outro domínio e conteúdo | 1 |
| `https://www.python.org/robots.txt` | `no_result`; campo não preenchido | 1 |
| `https://www.python.org/psf-landing/404-validation-nonexistent` | `failed`; `HTTPError` | 1 |

As duas afirmações sobre o nome ficaram `verified` com `source_url`, `observed_at` e `expires_at`. `products_services` permaneceu em `missing`. Após avanço simulado de dois dias para TTL de um dia, ambas ficaram `outdated`; o contexto do agente manteve duas fontes isoladas e a regra de dados externos não confiáveis.

Uma segunda execução usou os textos **obtidos dessas páginas** e mapeou deliberadamente os rótulos literais `Python Software Foundation` e `PSF` ao mesmo campo singular: o motor marcou dois registros `conflicting`. Esse é um teste controlado da classificação, não uma alegação de contradição factual; os rótulos são aliases. O caso de conflito factual da suíte offline permanece em `tests/spector/test_research_f07.py`.

## Verificação

- Validação externa: script concluído sem assertivas falhas; duas fontes confirmadas, uma sem resultado e uma falha HTTP registrada.
- Suíte F07 offline: `9 passed` após tornar a expectativa de migração dependente de `ALL_MIGRATIONS` (as migrações 19 e 20 foram adicionadas depois da F07).
- Limite: o script usa `StructuredResearchConnector` com GET de páginas públicas e afirmações literais; o caminho governado `WebExtractResearchConnector` permanece coberto pelos testes offline, sem execução web real nesta validação.
