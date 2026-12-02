# Validação `OROS-F26` — Inspeção Real do `agy 1.5.17` e `AntigravityAdapter` Independente

> Data: 2026-12-02 · Workspace: `/home/borges/dev/oros` · Branch: `main`
> Referências: [etapa_2_oros.md](../../etapa_2_oros.md) §6.3, [etapa-2-wbs.md](etapa-2-wbs.md), [TASKS.md](../TASKS.md)

---

## 1. Inspeção Real das Capacidades do `/usr/bin/agy` (`1.5.17`)

Verificação executada diretamente em `2026-12-02` via `agy --version`, `agy --help`, `agy help models`, `agy help agent` e `agy help acp`:

- **Binário / versão:** `/usr/bin/agy` · `1.5.17`.
- **Flags não-interativas e estruturadas confirmadas:**
  - `--print` (`-p`, `--prompt`), `--output-format <text|json|stream-json>`, `--input-format <text|stream-json>`, `--json-schema <str|path>`, `--print-timeout <duration>`.
  - `--mode <accept-edits|auto|plan>`, `--add-dir <dir>` (repetível), `--sandbox`, `--disable-slash-commands`, `--log-file <path>`, `--settings <json|path>`.
  - `--conversation <id>` (`-r`, `--resume`), `--continue` (`-c`), `--model <name>`, `--agent <name>`, `--effort <low|medium|high|xhigh|max>`, `--project <id|name>`.
- **Subcomandos confirmados:** `acp` (Agent Client Protocol stdio server), `agent`/`agents`, `models`, `mcp`, `plugin`/`plugins`, `changelog`, `help`, `install`, `mic-serve`, `remote-control`, `update`.
- **Flags excluídas por política de segurança (nunca emitidas pelo adaptador):** `--dangerously-skip-permissions`, `--remote-agent`, `--remote-control`.

---

## 2. Arquitetura Entregue (`backend/tools/antigravity/`)

1. **Adaptador Independente e Substituível ([adapter.py](file:///home/borges/dev/oros/backend/tools/antigravity/adapter.py)):**
   - Protocolo `ExternalAgentAdapter` desacopla `backend/core/` e permite trocar a implementação do agente externo sem alterar o núcleo.
   - `inspect_capabilities()` consulta `--version` e `--help` dinamicamente (com cache thread-safe TTL) e valida qualquer pedido contra os recursos reais descobertos.
   - `validate_and_build_argv()` confina `project_dir` e `extra_dirs` via `Path.resolve(strict=True)` a `permissions.allowed_project_dirs` / `allowed_shell_dirs` (bloqueando diretórios externos e symlinks) e constrói `argv` sem `shell=True`.
   - Sessões persistentes em `antigravity_sessions/sessions.json` (escrita atômica) e logs em `<session_id>.log`, preservando `conversation_id` para retomada via `--conversation`.
   - Limites de saída (`max_output_bytes` com flags `stdout_truncated`/`stderr_truncated`), timeout e cancelamento ativo por grupo de processos (`start_new_session=True` + `os.killpg`).

2. **Integração ao `ExecutionGateway` e Background Runtime ([antigravity_tools.py](file:///home/borges/dev/oros/backend/tools/antigravity/antigravity_tools.py), [bootstrap.py](file:///home/borges/dev/oros/backend/app/bootstrap.py), [lifecycle.py](file:///home/borges/dev/oros/backend/app/lifecycle.py)):**
   - Ferramentas registradas em `ToolRegistry` + `ExecutionGateway` (`specialist="antigravity"`):
     - `antigravity_inspect` (`P0`, `diagnostics`)
     - `antigravity_plan` (`P1`, `terminal_workspace`, restrita a `mode="plan"`)
     - `antigravity_execute` (`P2`, `shell`, exigindo aprovação explícita para `accept-edits`/`auto`)
   - `AntigravityAdapter.run_task()` exige `ExecutionGateway` (recusa execução direta sem Gateway e audita rejeições pré-execução em `execution_logs`).
   - Handler background `antigravity_task` conectado ao `BackgroundExecutionRuntime` com cancelamento cooperativo, recuperação após reinício (`recover_on_start=True`) e preservação integral do caminho legado [coder.py](file:///home/borges/dev/oros/backend/coder.py).

---

## 3. Evidências de Verificação (2026-12-02)

### 3.1 Suíte Dedicada `OROS-F26` + Honestidade (`E2-15`) + Terminal (`OROS-F25`) + Fundação
- **Comando:** `.venv/bin/python -m compileall backend tests/tools && .venv/bin/pytest -v tests/tools/ tests/integration/test_fnd_foundation.py`
- **Resultado:** **`31 passed in 3.78s`**:
  - [test_antigravity_adapter_e2.py](file:///home/borges/dev/oros/tests/tools/test_antigravity_adapter_e2.py) (6 testes — `E2-06`, `E2-14`): inspeção real contra `/usr/bin/agy 1.5.17`, `antigravity_inspect` (P0) e `antigravity_plan` (P1) via Gateway + retomada de `conversation_id` entre turnos e reinícios, aprovação P2 obrigatória para `accept-edits`/`auto` (sem `--dangerously-skip-permissions`), bloqueio de escape de diretório/symlink/escalação de modo/binário ausente/execução sem Gateway, tratamento de erro/timeout/truncamento, execução em background não bloqueante + cancelamento + recuperação após reinício.
  - [test_evidence_honesty_e2.py](file:///home/borges/dev/oros/tests/tools/test_evidence_honesty_e2.py) (`E2-15`): garante que falhas de terminal/Antigravity ou execuções P2 sem aprovação nunca sejam marcadas como `COMPLETED` e aprova `app.evidence_auditor.audit()` (`ok=True`, `false_completion_rate=0.0`, `unverified_completed_task_ids=()`).

### 3.2 Suíte Completa Offline do Repositório
- **Comando:** `.venv/bin/pytest --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`
- **Resultado:** **`170 passed, 1 deselected in 19.32s`** (zero regressões).

---

## 4. Fechamento da Decisão Técnica #7 (§17)

- **Decisão #7:** Runtime definitivo para execução do Antigravity.
- **Decisão adotada (`decided`):** Subprocesso controlado (`subprocess.Popen(..., shell=False, start_new_session=True)`) com `agy --print --output-format json|stream-json --sandbox --add-dir ...` encapsulado atrás do `AntigravityAdapter` independente (`ExternalAgentAdapter`) e governado 100% pelo `ExecutionGateway`, mantendo `backend/coder.py` + `live_terminal.py` apenas como caminho legado visual opcional.
