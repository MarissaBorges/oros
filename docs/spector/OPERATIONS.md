# Spector — Guia de Operação e Release

Este guia descreve configuração local, provedores de IA, credenciais de operador, operação do canal WhatsApp Web bot, privacidade/LGPD, execução de testes e os itens externos que continuam dependentes de validação em ambiente real.

## 1. Habilitação local (`spector`)

O Spector permanece desabilitado por padrão no O.R.O.S. (`spector.enabled = false`). Para habilitar localmente via arquivo YAML (`config_override_path` do `ConfigManager`), via banco de overrides (`ConfigManager.update(...)`) ou variável de ambiente (`OROS_CFG__spector__enabled=true`), seguindo `SpectorConfig` em `backend/config/schema.py`:

```yaml
spector:
  enabled: true
  default_provider: "local" # opções: "local", "llama_cpp", "openai"
  openai_model: "gpt-4o-mini"
  max_output_tokens: 512
  task_providers:
    discovery: "local"
    research: "local"
    diagnosis: "local"
    strategy: "openai"
  task_models:
    strategy: "gpt-4o-mini"
```

- **Local (`local` / `llama_cpp`):** toda inferência permanece no runtime local (Ollama / OpenJarvis). Dados comerciais não são enviados à API externa quando `default_provider` e `task_providers` apontam para provedores locais.
- **OpenAI (`openai`):** usa exclusivamente a **Responses API** via adaptador encapsulado (`OPENAI_API_KEY` somente por variável de ambiente, nunca em código, logs ou histórico).
- **Híbrido:** configure `spector.task_providers` por etapa apenas onde a política comercial permitir.

## 2. Autenticação de operadores, RBAC e painel web

Todas as rotas operacionais e de leitura de dados do Spector em `/api/spector/*` exigem loopback local (`REMOTE_ADDR` loopback e `Host` `localhost`/`127.0.0.1`/`::1`) **e** credencial válida:

- Papéis disponíveis (`ROLE_PERMISSIONS` em `backend/spector/security.py`):
  - `viewer`: leitura (`read`) — campanhas, catálogo, dossiês, handoffs, métricas e traces.
  - `operator`: leitura + escrita (`read`, `write`) — criar/atualizar serviços e campanhas, revisar dossiês, aceitar/resolver handoffs.
  - `approver`: leitura + escrita + aprovação de envio (`approve`) — emitir e revogar aprovações vinculadas de envio inicial (`POST .../draft/approve` e `POST .../approvals/<id>/revoke`).
  - `admin`: todas as permissões + apagamento LGPD (`admin`, `POST /api/spector/contacts/<contact_id>/erase`).
- Tokens têm formato `spector_tok_*` e são gravados **somente como hash SHA-256** na tabela `spector_operator_token`.

Emissão de token inicial em ambiente local (Python / shell Django):

```bash
.venv/bin/python - <<'PY'
from backend.app.bootstrap import create_application
app = create_application(auto_start=False)
app.start()
try:
    rec, raw_token = app.spector_security.issue_token(
        label="operador-local",
        role="admin",
        created_by="cli",
        expires_in_days=30,
    )
    print("ID:", rec["id"])
    print("TOKEN (guarde agora, não pode ser recuperado depois):", raw_token)
finally:
    app.stop()
PY
```

- **Uso no navegador:** acesse `http://127.0.0.1:8000/api/spector/catalog` ou `http://127.0.0.1:8000/api/spector/panel`, informe o token na barra superior e clique em **Entrar**. O endpoint `POST /api/spector/auth/login` cria o cookie assinado `spector_session` (`HttpOnly; SameSite=Strict`) validado contra o status ativo do token a cada requisição.
- **Revogação:** `app.spector_security.revoke_token(token_id, reason="...")` invalida imediatamente tanto uso via `Authorization: Bearer ...` quanto sessões `spector_session` já emitidas.

## 3. Canal WhatsApp Web bot (`WhatsAppWebBotAdapter`)

Para operar com serviço local do bot WhatsApp Web em vez do adaptador simulado:

- Variáveis de ambiente esperadas pelo `WhatsAppWebBotAdapter` (`backend/spector/channels.py`):
  - URL base do bot (ex.: `http://127.0.0.1:3001`) informada ao registrar o adaptador.
  - Token de autenticação do bot (padrão `SPECTOR_WHATSAPP_BOT_TOKEN`).
  - Segredo HMAC para validação do webhook de entrada (padrão `SPECTOR_WHATSAPP_WEBHOOK_SECRET`), verificado via cabeçalho `X-Spector-Signature: sha256=<hmac_hex>` em `POST /api/spector/channels/whatsapp/webhook`.
- Nunca envie mensagens iniciais sem token de aprovação válido (`spector_send_approval`), `expected_content_sha256` idêntico ao rascunho revisado e liberação da `OutreachPolicyGuard`.
- **Recepção e resposta automática via IA:** o webhook encaminha mensagens com resolução de `@lid` para número real (`resolveInboundSender`), aplica normalização BR (`55` + 9º dígito) e responde automaticamente via `SpectorInference` (`InferenceRuntime` do O.R.O.S.) isolado exclusivamente ao catálogo e contexto da conversa no Spector. Consulte detalhes completos em [WHATSAPP_INBOUND_AI.md](WHATSAPP_INBOUND_AI.md).

## 4. Proteção contra bloqueios, opt-out e LGPD

- **Supressão global (`spector_suppression_list`):** qualquer recusa ou pedido de opt-out bloqueia imediatamente todas as campanhas futuras e cancela envios na fila outbox.
- **Auto-pausa (`spector_protection_state`):** excesso de recusas muda o estado operacional para `CAUTION`, `PAUSED` ou `MANUAL_REVIEW`, bloqueando novos envios enquanto descoberta, pesquisa e qualificação seguem disponíveis. Retomada exige ação humana.
- **Apagamento LGPD (`POST /api/spector/contacts/<contact_id>/erase` ou `erase_contact_data`):** anonimiza PII do contato (`spector_contact`), cancela outbox pendente, revoga aprovações ativas, **preserva chaves normalizadas na `spector_suppression_list`** para evitar recontato acidental e registra trilha imutável em `spector_lgpd_request`.

## 5. Verificação e suítes de teste

```bash
# Toda a suíte do módulo Spector (F00–F20)
.venv/bin/pytest tests/spector/ -o addopts="" -v

# Check Django
.venv/bin/python backend/manage.py check

# Regressão offline completa do O.R.O.S. (deseleciona teste que acessa vault externo fora do repo)
.venv/bin/pytest --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint --disable-warnings -o addopts=""
```

## 6. Validações externas e manuais ainda abertas

Os itens abaixo **não** são simulados automaticamente no sandbox offline e precisam ser validados manualmente em ambiente conectado antes de uso comercial em produção:

1. **`SPECTOR-VAL-01` — Pesquisa pública real (F07):** executar `ResearchEngine` com fontes web públicas reais e registrar comportamento real de rede, ausência de evidência, conflitos e latência.
2. **Pareamento e envio real do bot WhatsApp Web (F14):** testar pareamento QR real, entrega e recepção via webhook HMAC com o serviço bot ativo.
3. **Inspeção visual em navegador real (F05, F11–F13, F19):** abrir `/api/spector/catalog` e `/api/spector/panel` em navegador real, validar login com token, SSE em tempo real e responsividade.
