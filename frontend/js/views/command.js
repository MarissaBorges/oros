/* Module 10: Command & Terminal (Real Django /api/terminal/run + Guardian P3 Approval + Hyprland) */

import { apiGet, apiPost } from "../api-client.js";
import { triggerShake } from "../motion.js";

export function render(container, { store, lifeState, shell, esc }) {
  let cmdIndex = store.state.commandHistory.length;
  let running = false;
  let pendingCommand = null;

  async function executeCommand(raw, { approvalId = "" } = {}) {
    const cmd = raw.trim();
    if (!cmd || running) return;
    const low = cmd.toLowerCase();
    const now = new Date().toTimeString().slice(0, 8);

    if (low === "clear") {
      store.state.commandHistory = [];
      pendingCommand = null;
      store.save();
      draw();
      return;
    }

    if (low === "help") {
      store.state.commandHistory.push({
        cmd,
        out: "Comandos reais via Django: ls, pwd, git status, pytest, hyprctl activewindow, sentinel health, clear",
        ok: true,
        ts: now,
      });
      store.save();
      draw();
      return;
    }

    running = true;
    pendingCommand = null;
    lifeState.set("executing", { source: "TERMINAL", reason: cmd });
    draw();

    let out = "";
    let ok = true;

    try {
      if (low.startsWith("sentinel")) {
        const res = await apiGet("/api/sentinel/status");
        out = JSON.stringify(res, null, 2);
      } else if (low.startsWith("hyprctl")) {
        const res = await apiGet("/api/capabilities/windows");
        out = JSON.stringify(res, null, 2);
      } else {
        const res = await apiPost("/api/terminal/run", {
          command: cmd,
          working_dir: "/home/borges/dev/oros",
          ...(approvalId ? { approval_id: approvalId } : {}),
        });
        if (res?.requires_approval) {
          ok = false;
          pendingCommand = { cmd, approval: res.approval };
          out = `⚠ GUARDIAN EXIGE APROVAÇÃO (${res.approval?.action || cmd}). Clique em "Aprovar & Executar" abaixo ou aprove em Tasks.`;
          lifeState.set("alert", { source: "GUARDIAN", reason: `Aprovação pendente: ${cmd}`, durationMs: 2200 });
          store.emitEvent("GUARDIAN", "terminal.requires_approval", { cmd }, 2.1);
        } else {
          ok = res?.ok !== false && (res?.returncode === undefined || res.returncode === 0);
          out = [res?.stdout, res?.stderr].filter(Boolean).join("\n").trim() || res?.output || `Exit code ${res?.returncode ?? 0}`;
        }
      }
    } catch (err) {
      ok = false;
      out = `✗ ${err.message}`;
    } finally {
      running = false;
      lifeState.set("idle", { silentEvent: true });
    }

    store.state.commandHistory.push({ cmd, out, ok, ts: now });
    store.emitEvent("TERMINAL", "command.executed", { cmd, ok }, 7.5);
    store.save();
    draw();
    if (!ok) {
      triggerShake(container.querySelector(".terminal-shell"), store);
    }
  }

  function draw() {
    const history = store.state.commandHistory;
    container.innerHTML = `
      <section class="terminal-shell">
        <header class="terminal-head">
          <div class="chip-row">
            <span class="badge badge-accent">bash/zsh</span>
            <span class="mono" style="font-size:11px;color:var(--text-soft);">~/dev/oros (Guardian Gateway)</span>
          </div>
          <div class="chip-row">
            <span class="badge badge-success">EXECUTION GATEWAY · REAL API</span>
            <button type="button" id="cmd-clear-btn" class="btn btn-sm btn-ghost">Limpar</button>
          </div>
        </header>

        <div id="cmd-output" class="terminal-output">
          ${
            history.length
              ? history
                  .map(
                    (h) => `
                  <div>
                    <div style="color:var(--text-muted);">$ ${esc(h.cmd)} <span style="opacity:0.6;">[${esc(h.ts)}]</span></div>
                    <div style="color:${h.ok ? "var(--state-success)" : "var(--state-danger)"};white-space:pre-wrap;">${esc(h.out)}</div>
                  </div>`
                  )
                  .join("")
              : `<div style="color:var(--text-muted);">Terminal O.R.O.S. pronto, Senhor. Digite "help" ou um comando real abaixo.</div>`
          }
        </div>

        ${
          pendingCommand
            ? `<div class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;gap:10px;border-color:var(--state-warning);">
                 <span class="mono" style="font-size:var(--text-xs);">Guardian bloqueou: <strong>${esc(pendingCommand.cmd)}</strong></span>
                 <div class="chip-row">
                   <button type="button" id="cmd-approve-exec" class="btn btn-sm btn-primary">Aprovar &amp; Executar</button>
                   <button type="button" id="cmd-cancel-exec" class="btn btn-sm btn-ghost">Cancelar</button>
                 </div>
               </div>`
            : ""
        }

        <form id="cmd-form" class="terminal-input-row">
          <span class="mono" style="color:var(--accent);font-size:var(--text-xs);">oros&gt;</span>
          <input id="cmd-input" class="cmd-input mono" style="font-size:var(--text-xs);" placeholder="Digite um comando real (ex: git status -s, ls, sentinel, hyprctl)..." autocomplete="off">
          <button type="submit" class="btn btn-primary btn-sm" ${running ? "disabled" : ""}>${running ? "Executando..." : "Executar"}</button>
        </form>
      </section>

      <section class="panel">
        <div class="module-toolbar">
          <span class="kicker">Macros Rápidas</span>
          <div class="chip-row">
            ${["git status -s", "ls -la", "sentinel", "hyprctl", "help"]
              .map((m) => `<button type="button" class="chip" data-macro="${esc(m)}">${esc(m)}</button>`)
              .join("")}
          </div>
        </div>
      </section>
    `;

    const outEl = container.querySelector("#cmd-output");
    if (outEl) outEl.scrollTop = outEl.scrollHeight;

    const inp = container.querySelector("#cmd-input");
    container.querySelector("#cmd-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      executeCommand(inp.value);
    });
    container.querySelector("#cmd-clear-btn")?.addEventListener("click", () => executeCommand("clear"));
    container.querySelector("#cmd-approve-exec")?.addEventListener("click", async () => {
      if (!pendingCommand?.approval?.id) return;
      const { id } = pendingCommand.approval;
      const cmd = pendingCommand.cmd;
      try {
        await apiPost(`/api/guardian/${encodeURIComponent(id)}/approve`, {});
      } catch (err) {
        const msg = `Falha ao aprovar: ${err.message}`;
        shell?.notifyUser?.({ title: "Falha ao aprovar", detail: err.message, module: "Command", level: "danger" });
        store.state.commandHistory.push({ cmd, out: msg, ok: false, ts: new Date().toTimeString().slice(0, 8) });
        draw();
        return;
      }
      executeCommand(cmd, { approvalId: id });
    });
    container.querySelector("#cmd-cancel-exec")?.addEventListener("click", () => {
      pendingCommand = null;
      draw();
    });

    container.querySelectorAll("[data-macro]").forEach((btn) => {
      btn.addEventListener("click", () => executeCommand(btn.getAttribute("data-macro")));
    });

    inp?.addEventListener("keydown", (e) => {
      if (e.key === "ArrowUp") {
        e.preventDefault();
        cmdIndex = Math.max(0, cmdIndex - 1);
        inp.value = store.state.commandHistory[cmdIndex]?.cmd || "";
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        cmdIndex = Math.min(store.state.commandHistory.length, cmdIndex + 1);
        inp.value = store.state.commandHistory[cmdIndex]?.cmd || "";
      }
    });
  }

  draw();
  return () => {};
}
