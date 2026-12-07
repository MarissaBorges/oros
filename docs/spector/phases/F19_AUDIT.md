# Auditoria de implementação — F19

Data: 2026-12-07. Base: `main` após `baba375` (F18). Estado: concluída e validada offline (Etapa 07 — Segurança e resiliência; fecha `SPECTOR-SEC-01`).

## O que foi feito

1. A migração 18 (`v018_spector_security_privacy.py`) cria `spector_operator_token` (tokens armazenados apenas como SHA-256, com `role`, `status`, `expires_at`, `last_used_at` e revogação) e a tabela imutável `spector_lgpd_request` (com triggers contra `UPDATE`/`DELETE`).
2. Criado `backend/spector/security.py` com:
   - `ROLE_PERMISSIONS` (`viewer`, `operator`, `approver`, `admin`).
   - `SpectorSecurityService` para emissão, listagem, revogação, autenticação Bearer/token_id e autorização RBAC, além de `erase_contact_data` (anonimiza PII em `spector_contact`, revoga aprovações `approved` associadas, cancela e mascara `spector_outbox_message`, preserva chaves normalizadas na `spector_suppression_list` e registra `spector_lgpd_request`).
   - `validate_public_url` (bloqueio SSRF de esquemas não HTTP(S), credenciais embutidas, hostnames locais/internos, IPs privados/loopback/link-local/CG-NAT/metadata e suporte opcional a resolução DNS anti-rebinding).
   - `redact_secrets` e `sanitize_untrusted_text` / `build_untrusted_prompt_block`.
3. Conectado `spector_security` em `backend/app/bootstrap.py` e `backend/app/lifecycle.py` (`OrosApplication.spector_security`).
4. Atualizados `backend/spector/views.py`, `urls.py`, `services.html` e `dashboard.html`:
   - `_availability_error(request, permission=...)` exige Bearer token ou cookie assinado `spector_session` (`HttpOnly; SameSite=Strict`) em todas as rotas operacionais e de dados do Spector (`read`, `write`, `approve`, `admin`), mantendo públicos locais `/status`, `/catalog`, `/panel`, `/auth/login`, `/auth/logout` e o webhook HMAC `/channels/<channel>/webhook`.
   - Adicionadas rotas `/api/spector/auth/login`, `/api/spector/auth/logout` e `/api/spector/contacts/<contact_id>/erase`.
   - Adicionada barra compacta de login/logout por token de operador em `services.html` e `dashboard.html`.

## Arquivos adicionados

- `backend/infrastructure/persistence/migrations/v018_spector_security_privacy.py`: tabelas `spector_operator_token` e `spector_lgpd_request`.
- `backend/spector/security.py`: `SpectorSecurityService`, `ROLE_PERMISSIONS`, `validate_public_url`, `redact_secrets`, `sanitize_untrusted_text`, `build_untrusted_prompt_block`.
- `tests/spector/test_security_resilience_f19.py`: 6 testes cobrindo 401 sem autenticação, RBAC (`viewer`/`operator`/`approver`/`admin`), hash SHA-256 + sessão cookie + revogação/expiração, bloqueio SSRF, redação de segredos e prompt injection, apagamento LGPD com preservação de supressão e imutabilidade, resiliência a falhas de envio/idempotência e bootstrap/disabled.
- `docs/spector/phases/F19.md` e `F19_AUDIT.md`.

## Pendências encerradas e preservadas

- **Encerrada (`SPECTOR-SEC-01`):** todas as rotas operacionais e de catálogo/painel do Spector agora exigem autenticação e RBAC de operador, além de loopback e CSRF.
- **Preservada (`SPECTOR-VAL-01`):** validação controlada da F07 com fontes públicas reais continua aberta em ambiente offline.
- Interfaces F05, F11–F13 e fluxo de login testados via Django Client; inspeção visual em navegador e bot real de WhatsApp Web continuam externos.

## Evidências

- `.venv/bin/pytest tests/spector/test_data_f04.py ... tests/spector/test_security_resilience_f19.py -o addopts="" -v`: 89 passaram (6 F19 e 83 F04–F18).
- `.venv/bin/python backend/manage.py check`: `System check identified no issues (0 silenced).`
- `.venv/bin/pytest --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint --disable-warnings -o addopts=""`: 291 passaram, 1 excluído (`tests/test_api.py::test_vault_notes_endpoint`).
- `git diff --check`: sem erros.

## Próxima fase

F20 — Testes end-to-end completos e documentação operacional/release, preservando `SPECTOR-VAL-01`.
