# Auditoria de implementação — F20

Data: 2026-12-07. Base: `main` após `282624a` (F19). Estado: concluída e validada offline (Etapa 07 — Testes end-to-end e release; conclusão das fases F00–F20 no modo offline).

## O que foi feito

1. Criada a suíte end-to-end integrada `tests/spector/test_e2e_release_f20.py` exercitando o fluxo comercial completo de 16 etapas sobre `create_application` com SQLite real em disco (`spector.enabled = true` via YAML override):
   - Cadastro de serviço ativo no `ServiceCatalog`, criação/ativação de campanha, Discovery, Research com 2 fontes independentes, Problem Detection, Matching & Qualification (`matched`/`qualified`), Sales Strategy e Ficha Interativa (6 seções + workflow).
   - Aprovação de envio vinculada a hash (`OutreachApprovalService`) e envio inicial governado pela `OutreachPolicyGuard` e `SimulatedChannelAdapter`.
   - Resposta automática ancorada no catálogo (`queued_auto_reply` -> `dispatch_due`), escalonamento por interesse comercial/negociação (`handoff_triggered`) e registro de spans/custos (`spector_trace_span` + `model_usage`).
   - Reinício completo da aplicação (`app.stop()` seguido de novo `create_application` + `app2.start()` no mesmo SQLite), confirmando sobrevivência intacta de campanha, estado da conversa, handoff pendente, timeline de trace e credenciais de operador.
   - Aceite e resposta humana no handoff, resolução com retomada controlada, opt-out com supressão global (`spector_suppression_list`) bloqueando novas campanhas, conferência de métricas (`campaign_metrics`), RBAC HTTP (`viewer` 200 GET / 403 POST, `admin` 200 LGPD) e apagamento LGPD preservando supressão.
2. Criado `docs/spector/OPERATIONS.md` documentando habilitação YAML/env do `SpectorConfig`, provedores local vs OpenAI (Responses API) vs híbrido, emissão/revogação de tokens `spector_tok_*`, sessão assinada no navegador, configuração do bot WhatsApp Web, proteção/supressão/LGPD, comandos de verificação e pendências externas abertas.

## Pendências externas / manuais mantidas abertas

- **`SPECTOR-VAL-01` (aberta):** validação controlada da F07 com fontes públicas web reais em ambiente conectado.
- **Bot WhatsApp Web real (F14):** pareamento QR e webhook HMAC reais com serviço bot ativo.
- **Inspeção visual em navegador real (F05, F11–F13, F19):** verificação visual e SSE ao vivo em navegador.

## Evidências

- `.venv/bin/pytest tests/spector/ -o addopts="" -v`: 110 passaram (todas as fases F00–F20, incluindo `tests/spector/test_e2e_release_f20.py`).
- `.venv/bin/python backend/manage.py check`: `System check identified no issues (0 silenced).`
- `.venv/bin/pytest --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint --disable-warnings -o addopts=""`: 292 passaram, 1 excluído (`tests/test_api.py::test_vault_notes_endpoint`).
- `git diff --check`: sem erros.
