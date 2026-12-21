# OROS-VAL-01 — Baseline do Ambiente (F0)

Data de coleta: `2026-12-17`

## 1. Repositório e Git

- **Branch**: `main`
- **HEAD**: `95d649fea72f8f7603cacb7250cf074224d1e2f2` (`chore(repo): add CI workflows, update pyproject/uv.lock, gitignore, and startup scripts`, `2026-12-17 09:43:57 -0300`)
- **`git_dirty`**: `false` (`git status --short` vazio no momento da coleta)
- **Últimos 5 commits**:
  - `95d649f` — `chore(repo): add CI workflows, update pyproject/uv.lock, gitignore, and startup scripts`
  - `9f6c0f8` — `feat(frontend): update markdown-live, config/knowledge/projects/research views, and UI styles`
  - `012ef3c` — `feat(intelligence): update API views, LiteLLM voice routing, Spector providers, and security tests`
  - `10d805f` — `feat(speech): enhance Nemotron ASR streaming, barge-in, TTS routing, and voice orchestrator`
  - `30dd0cb` — `feat(knowledge-core): add SQLite core, vault monitor/recovery/attachments, and update tests`

## 2. Runtime e Dependências

- **OS**: Linux (Arch Linux / Hyprland)
- **Python**: `3.12.11` (`.venv/bin/python`)
- **Pytest**: `9.2.0` (`.venv/bin/pytest`)

## 3. Bancos de Dados e Migrações

- **Banco principal**: `data/database/oros.sqlite3` (`17M`)
  - **Migração máxima aplicada**: `v027` (`schema_migrations` max = `27`; confirmado também via `GET /api/foundation/health` com `[1..27]`)
  - **Contagem inicial de observabilidade**: `172` traces em `traces`, `320` spans em `trace_spans`
- **Bancos auxiliares observados em `data/`**:
  - `data/chat-history.sqlite3` (`176K`)
  - `data/guardian.sqlite3` (`52K`)
  - `data/learned-memory.sqlite3` (`32K`)
  - `data/oke-postgres/` (diretório PostgreSQL local para Knowledge Ecosystem)

## 4. Serviços Ativos no Host (pré-reinício)

Observado via `ps aux` no host:
- **OROS Server**: `PID 2641457` — `/home/borges/dev/oros/.venv/bin/python /home/borges/dev/oros/backend/manage.py runserver 0.0.0.0:8000 --noreload` (iniciado às `08:40`, **anterior** aos commits das `09:43`; requer reinício autorizado para carregar `HEAD 95d649f`).
- **Ollama**: `PID 1080` — `/usr/bin/ollama serve` (`127.0.0.1:11434`).
- **WakeDaemon**: `PID 188905` — `/home/borges/dev/oros/.venv/bin/python -m backend.wake_daemon` (desde `dez16`).
- **Spector WhatsApp Bridge**: `PID 188904` — `node /home/borges/dev/oros/services/spector-whatsapp-bridge/server.mjs` (desde `dez16`, fora do escopo principal da auditoria funcional).

### Health Snapshot (`GET http://127.0.0.1:8000/api/foundation/health`)

- `ok`: `true`, `state`: `"running"`, `db_ok`: `true`
- `operation_mode`: `"local_first"`, `offline_mode`: `"hybrid"`, `default_profile`: `"general"`
- `runtime.registered_handlers` (8): `antigravity_task`, `desktop_action`, `knowledge_research`, `sentinel_maintenance`, `spector_agent_task`, `system_diagnostics`, `terminal_command`, `vault_operation`
- `observability`: `{"spans": 320, "metrics_ready": true}`

## 5. Modelos Disponíveis (Ollama `127.0.0.1:11434`)

- `qwen3:4b` (`4.0B`)
- `qwen3:4b-instruct` (`4.0B`)
- `qwen2.5:3b` (`3.1B`)
- `qwen2.5-coder:7b` (`7.6B`)
- `qwen2.5-coder:3b` (`3.1B`)
- `deepseek-coder:1.3b` (`1B`)
- `deepseek-r1:1.5b` (`1.8B`)
- `phi4-mini:latest` (`3.8B`)
- `gemma4:e2b` (`4.6B`)
- `nomic-embed-text:latest` (`137M`)

## 6. Configurações e Variáveis de Ambiente (apenas chaves)

- **`config/oros.json`**:
  - `vault`: `/home/borges/minha-mente`
  - `allowed_project_dirs`: `["/home/borges/dev"]`
  - `allowed_shell_dirs`: `["/home/borges/dev", "/home/borges/minha-mente"]`
  - `autonomy`: `"automacao_ampla_com_aprovacao_para_riscos"`
  - `browser_mode`: `"ambos"`, `browser_preferred`: `"zen-browser"`
  - `capture_dir`: `"/tmp/oros-captures"`
- **`.env` (nomes de variáveis presentes, valores omitidos)**:
  - `DJANGO_SECRET_KEY`, `EXA_API_KEY`, `OROS_KNOWLEDGE_DATABASE_URL`, `QDRANT_URL`, `REDIS_URL`, `SEARXNG_BASE_URL`, `SEARXNG_CONTACT_URL`, `SEARXNG_SECRET`, `SERP_API_KEY`, `TAVILY_API_KEY`.
