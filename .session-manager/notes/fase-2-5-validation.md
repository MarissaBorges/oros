# Validação `OROS-F25` — Terminal Specialist, CommandExecutor Controlado e Integração ao Execution Gateway

> Data: 2026-12-02 · Workspace: `/home/borges/dev/oros` · Branch: `main`
> Referências: [etapa_2_oros.md](../../etapa_2_oros.md) §6.1–§6.2, [etapa-2-wbs.md](etapa-2-wbs.md), [TASKS.md](../TASKS.md)

---

## 1. Arquitetura Entregue (`backend/tools/terminal/`)

1. **`CommandExecutor` ([command_executor.py](file:///home/borges/dev/oros/backend/tools/terminal/command_executor.py)):**
   - Execução exclusivamente por `subprocess.Popen(..., shell=False, start_new_session=True)` sem invocação de shell nem variáveis sensíveis no ambiente (`_SAFE_ENV_KEYS` + `PYTHONUTF8=1`).
   - Allowlist estrita de executáveis e subcomandos (`P0` leitura/diagnóstico, `P1` workspace/scripts `.py` locais, `P2` mutação local/`shell`, `P3` `rm`), rejeitando executáveis não listados (`bash`, `sh`, `sudo`, `dd`, `mkfs.*`, `shutdown`, `curl`, etc.), flags de escape (`find -exec/-delete`, `git -c/--exec-path/--git-dir`, `python3 -m http.server`) e operadores de encadeamento/subshell (`;`, `&&`, `||`, `|`, `` ` ``, `$(`, `>`, `<`).
   - Confinamento em `permissions.allowed_shell_dirs`: valida `working_dir` e argumentos de caminho resolvendo **symlinks** (`Path.resolve`) contra escape relativo, absoluto ou via link simbólico, além de impedir `rm` sobre diretórios raiz da allowlist.
   - Timeout com encerramento completo do grupo de processos (`os.killpg` `SIGTERM -> SIGKILL`), limites individuais de saída (`max_output_bytes`) por threads leitoras com sinalização `stdout_truncated`/`stderr_truncated`, semáforo de concorrência e cancelamento cooperativo thread-local via `CancellationToken` (`bind_cancellation_token`).

2. **Ferramentas Graduadas no `ExecutionGateway` ([terminal_tools.py](file:///home/borges/dev/oros/backend/tools/terminal/terminal_tools.py)):**
   - Registradas `terminal_read` (`P0`, `diagnostics`), `terminal_workspace` (`P1`, `terminal_workspace`), `terminal_execute` (`P2`, `shell`) e `terminal_sensitive` (`P3`, `files_delete`) com schema JSON estrito (`TERMINAL_COMMAND_PARAMETERS`, `additionalProperties: False`) e teto de permissão aplicado dentro do próprio executor (`max_allowed_permission`).

3. **`TerminalSpecialist` e Execução em Background ([specialist.py](file:///home/borges/dev/oros/backend/tools/terminal/specialist.py), [bootstrap.py](file:///home/borges/dev/oros/backend/app/bootstrap.py), [lifecycle.py](file:///home/borges/dev/oros/backend/app/lifecycle.py)):**
   - Orquestra classificação -> `ToolCallRequest` -> `ExecutionGateway` (recusando operar sem Gateway e auditando rejeições pré-execução em `execution_logs`) -> `TerminalSpecialistReport` com diagnóstico honesto em PT-BR e `Evidence`.
   - Handler background `terminal_command` registrado no `BackgroundExecutionRuntime` com cancelamento ativo do processo filho, recuperação após reinício (`recover_on_start=True`) e bloqueio de conclusão falsa quando `report.ok` é falso ou pendente de aprovação.
   - Legado `backend/shell.py` preservado sem regressão.

---

## 2. Evidências de Verificação (2026-12-02)

### 2.1 Suíte Dedicada `OROS-F25` + Segurança Tool Calling + Fundação AST
- **Comando:** `.venv/bin/python -m compileall backend tests/tools && .venv/bin/pytest -v tests/tools/test_terminal_specialist_e2.py tests/integration/test_tool_calling_f23.py tests/integration/test_fnd_foundation.py`
- **Resultado:** **`29 passed in 2.87s`** (21 cenários parametrizados em [test_terminal_specialist_e2.py](file:///home/borges/dev/oros/tests/tools/test_terminal_specialist_e2.py) + 5 de `test_tool_calling_f23.py` + 3 de `test_fnd_foundation.py`), cobrindo:
  - Execução autorizada P0 (`pwd`, `cat`, `python3 --version`) e P1 (`mkdir`, `touch`, `cp`) via `ExecutionGateway` com `Evidence` e `ExecutionLog`.
  - Barreira explícita de aprovação para P2 (`mv`) e P3 (`rm`) com `ApprovalManager.approve(...)` e `approval_id` de uso único.
  - Bloqueio auditado de 12 comandos perigosos/injeções (`bash`, `sh`, `sudo`, `shutdown`, `dd`, `mkfs.ext4`, `curl`, `find -exec`, `git -c`, `; rm -rf /`, `$(whoami)`, `python3 -m http.server`).
  - Bloqueio de escape de diretório por `working_dir` externo, caminho absoluto, `../` e **symlink** apontando para fora da allowlist, além de rejeição a escalação de privilégio via `terminal_read`/`terminal_workspace`.
  - Obrigatoriedade de `ExecutionGateway` (recusa sem Gateway), fluxo `CognitiveEngine(profile=SPECIALIST)` com falha real (`exit_code != 0`) e relatório honesto (`E2-15`).
  - Timeout encerrando grupo de processos (`< 2,5s` para `timeout_seconds=0.3`), truncamento seguro de `stdout`/`stderr` (`~120 KiB` limitados a `4096 bytes`), execução em background sem bloquear `ConversationalRuntime` (`ack_latency_ms < 200 ms`) com cancelamento imediato, 6 execuções concorrentes em paralelo e recuperação de task `terminal_command` após reinício de `OrosApplication`.

### 2.2 Suíte Completa Offline do Repositório
- **Comando:** `.venv/bin/pytest --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`
- **Resultado:** **`163 passed, 1 deselected in 17.86s`** (zero regressões em todos os módulos existentes).
