# Estado da implementação Spector

- Fase atual: Spector (F00–F20) **implementado com pendências** (todas as etapas concluídas e validadas offline; aguardando apenas validações externas/manuais).
- Concluídas: F00 (auditoria), F01 (fundação), F02 (inferência, consumo e fallback), F03 (agentes governados), F04 (modelo de dados comercial), F05 (base de serviços), F06 (Discovery Engine), F07 (Research/Evidence), F08 (Problem Detection), F09 (Service Matching e Qualification), F10 (Sales Strategy), F11 (Painel de campanhas e oportunidades), F12 (Ficha interativa e revisão), F13 (Aprovação de envio), F14 (Channel Adapter), F15 (Conversation Manager), F16 (Human Handoff), F17 (Políticas de atendimento e proteção), F18 (Observabilidade e analytics), F19 (Segurança e resiliência), F20 (Testes end-to-end e release).
- Pendentes: Spector considerado implementado com pendências externas/manuais registradas (`SPECTOR-VAL-01`, bot WhatsApp Web real em F14 e inspeção visual em navegador real de `/api/spector/catalog` e `/api/spector/panel`).
- Base auditada: `4625723`, branch `main`, 2026-12-03.
- Arquivos criados: documentação em `docs/spector/`, pacote `backend/spector/`, `tests/spector/test_foundation.py`.
- Arquivos alterados: `backend/config/schema.py`, `backend/settings.py`, `backend/urls.py`, `.session-manager/TASKS.md`, `.session-manager/SESSION.md`.
- Testes: `manage.py check` (0 issues); suíte Spector completa (`tests/spector/`): 110 passaram (incluindo F20 `test_e2e_release_f20.py`); regressão offline completa: 292 passaram, 1 excluído (`tests/test_api.py::test_vault_notes_endpoint`); `git diff --check` limpo.
- Problemas: Django legado e Core coexistem; OpenAI usa Responses e custo por tokens calculado no ledger; modelo comercial estruturado na migração 6; bot WhatsApp Web real validado apenas via mock HTTP.
- Próxima tarefa exata: validação externa controlada `SPECTOR-VAL-01` (F07 com fontes reais), teste real com bot WhatsApp Web e inspeção visual em navegador (ver `docs/spector/OPERATIONS.md`).

## Pendência de segurança encerrada na F19

- [x] **SPECTOR-SEC-01: autenticação e autorização próprias nas rotas F05/F11–F13+.** Encerrada na F19 (`v018_spector_security_privacy.py`, `backend/spector/security.py`, `views.py`, `urls.py`, `services.html`, `dashboard.html`). Rotas operacionais exigem token Bearer (`spector_tok_*` armazenado só via SHA-256) ou sessão assinada `spector_session` (`HttpOnly; SameSite=Strict`) com RBAC (`viewer`, `operator`, `approver`, `admin`), validado por `tests/spector/test_security_resilience_f19.py` (401 sem auth, 403 sem permissão, revogação e expiração). Manter O.R.O.S. restrito ao loopback local até auditoria externa.
- Validação de interface ainda pendente: telas F05/F11–F13 testadas pelo Django Client, sem inspeção visual em navegador.

## Pendência de validação externa aberta — preservar nas próximas fases

- [ ] **SPECTOR-VAL-01: testar F07 com fontes públicas reais.** Os testes atuais usam conectores e respostas simuladas; ainda não comprovam comportamento de rede, disponibilidade, conteúdo variável nem qualidade das informações retornadas por fontes reais.
- Critério para encerrar: executar pesquisa controlada em fontes públicas reais autorizadas, registrar URLs, datas de coleta, resultados e falhas, verificar rastreabilidade, classificação de confiança, atualização, ausência de dados e proteção contra conteúdo malicioso. Manter essa validação separada dos testes offline; concluir F08 ou outra fase não encerra a pendência.

- Relatório F03: `phases/F03_AUDIT.md`; regressão offline F03 passou com override temporário de CPU, 1 exclusão.

- Relatório F04: `phases/F04_AUDIT.md`; migração 6, 12 entidades, seis testes focados, regressão offline final passou com override temporário de CPU.

- Relatório F05: `phases/F05_AUDIT.md`; catálogo editável, busca, versões, arquivamento, API e tela inicial.

- Relatório F06: `phases/F06_AUDIT.md`; fontes governadas, consultas limitadas, candidatos com origem, dedup forte e retomada.

- Relatório F07: `phases/F07_AUDIT.md`; fontes e trechos rastreáveis, verificação, conflitos, atualidade e retomada.

- Relatório F08: `phases/F08_AUDIT.md`; hipóteses sustentadas por fontes independentes, impacto condicionado e ausência explícita de problema identificado.

- Relatório F09: `phases/F09_AUDIT.md`; matching determinístico com serviços ativos F05, scoring configurável reproduzível e invalidação por mudança de catálogo ou evidência.

- Relatório F10: `phases/F10_AUDIT.md`; estratégia comercial ancorada na F09/F05, perguntas de descoberta e rascunhos sem promessas não cadastradas (encerra Etapa 04).

- Relatório F11: `phases/F11_AUDIT.md`; painel de campanhas, filtros de oportunidades, progresso e stream SSE local.

- Relatório F12: `phases/F12_AUDIT.md`; ficha interativa de 6 seções somente leitura na abertura e ações humanas de revisão/edição.

- Relatório F13: `phases/F13_AUDIT.md`; aprovações vinculadas ao conteúdo, versão, canal e destinatário com token único e auditoria imutável (encerra Etapa 05 / MVP Funcional).

- Relatório F14: `phases/F14_AUDIT.md`; adaptador `ChannelAdapter` / `WhatsAppWebBotAdapter`, outbox persistente com idempotência e ingestão deduplicada de webhooks.

- Relatório F15: `phases/F15_AUDIT.md`; condução de conversas ancorada na base F05, modos de atendimento, bloqueio sob controle humano e tratamento de opt-out/perguntas fora da base.

- Relatório F16: `phases/F16_AUDIT.md`; detecção e execução de transferência humana com pausa automática, resumo §9.4, notificação e rotas de aceite/resolução.

- Relatório F17: `phases/F17_AUDIT.md`; camada central de proteção, atrasos 1–30 min, cadência 5 min, supressão global e suspensão >= 24h por recusas (encerra Etapa 06 / Marco 2).

- Relatório F18: `phases/F18_AUDIT.md`; métricas comerciais por campanha, tokens/custos por provider via `model_usage` e correlação imutável por `trace_id`.
