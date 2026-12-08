/* Module 10: Command & Terminal (Interactive Sandbox Shell + ExecutionGateway P0-P3 Guard) */

import { triggerShake } from "../motion.js";

export function render(container, { store, lifeState, shell, esc }) {
  let cmdIndex = store.state.commandHistory.length;

  function executeCommand(raw) {
    const cmd = raw.trim();
    if (!cmd) return;
    const low = cmd.toLowerCase();
    const now = new Date().toTimeString().slice(0, 8);
    let out = "";
    let ok = true;

    if (low === "clear") {
      store.state.commandHistory = [];
      store.save();
      draw();
      return;
    } else if (low === "help") {
      out = "Comandos: oros status, pytest, vault sync, vault list, pulse trace, agy status, hyprctl activewindow, sentinel health, clear";
    } else if (low.startsWith("oros status")) {
      out = `✓ Core 14.8 Hz · GTX 1650 VRAM ${store.state.hardware.vramUsedGb}/${store.state.hardware.vramTotalGb} GB (${store.state.hardware.activeModel}) · ${store.getPendingTasksCount()} pendências`;
    } else if (low.startsWith("pytest")) {
      out = "✓ .venv/bin/pytest tests/unit/ : 24 passed in 0.42s (offline sandbox)";
    } else if (low.startsWith("vault sync")) {
      out = `✓ /home/borges/minha-mente: ${store.state.notes.length} notas indexadas · FTS5 ok · .trash íntegro`;
    } else if (low.startsWith("vault list")) {
      out = store.state.notes.map((n) => `  - ${n.folder}/${n.title} [${n.status}]`).join("\n");
    } else if (low.startsWith("pulse trace")) {
      out = store.state.pulseEvents
        .slice(0, 4)
        .map((e) => `  ${e.time} [${e.source}] ${e.name} (${e.corr}) ${e.latencyMs}ms`)
        .join("\n");
    } else if (low.startsWith("agy")) {
      out = "✓ Antigravity CLI 1.5.17 pronto · --conversation ativo · 0 jobs travados";
    } else if (low.startsWith("hyprctl")) {
      out = "✓ Window: Zen Browser [workspace 2] · Wayland Hyprland compositor nominal";
    } else if (low.startsWith("sentinel")) {
      out = `✓ Arch Linux · Disco / ${store.state.hardware.diskPct}% · Temp ${store.state.hardware.tempC}°C · RAM ${store.state.hardware.ramUsedGb}/${store.state.hardware.ramTotalGb} GB`;
    } else if (low.startsWith("rm ") || low.includes("sudo ")) {
      ok = false;
      out = "✗ GUARDIAN BLOQUEIOU (P3/Destrutivo): shell=False e allowlist impedem execução direta. Crie aprovação em Tasks, Senhor.";
      lifeState.set("error", { source: "GUARDIAN", reason: `Comando destrutivo bloqueado: ${cmd}`, durationMs: 2400 });
      store.emitEvent("GUARDIAN", "terminal.command_blocked", { cmd }, 1.1);
      shell.notifyUser({
        title: "Comando bloqueado pelo Guardian",
        detail: cmd,
        module: "Command",
        statusLabel: "Bloqueado",
        level: "danger",
        actions: [{ label: "Ir para Tasks", onClick: () => shell.navigate("tasks") }],
      });
    } else {
      lifeState.set("executing", { source: "TERMINAL", reason: cmd, durationMs: 850 });
      out = `✓ Executado em sandbox P1 (${cmd}) · exit 0`;
    }

    if (ok) {
      lifeState.set("executing", { source: "TERMINAL", reason: cmd, durationMs: 750 });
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
            <span class="badge badge-accent">zsh</span>
            <span class="mono" style="font-size:11px;color:var(--text-soft);">~/dev/oros (main)</span>
          </div>
          <div class="chip-row">
            <span class="badge badge-success">EXECUTION GATEWAY · SHELL=FALSE</span>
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
              : `<div style="color:var(--text-muted);">Terminal sandbox pronto, Senhor. Digite "help" ou clique em uma macro abaixo.</div>`
          }
        </div>

        <form id="cmd-form" class="terminal-input-row">
          <span class="mono" style="color:var(--accent);font-size:var(--text-xs);">oros&gt;</span>
          <input id="cmd-input" class="cmd-input mono" style="font-size:var(--text-xs);" placeholder="Digite um comando (ex: oros status, pytest, vault list, rm -rf)..." autocomplete="off">
          <button type="submit" class="btn btn-primary btn-sm">Executar</button>
        </form>
      </section>

      <section class="panel">
        <div class="module-toolbar">
          <span class="kicker">Macros Allowlisted (P0 a P2)</span>
          <div class="chip-row">
            ${["oros status", "pytest", "vault sync", "vault list", "pulse trace", "agy status", "sentinel health", "rm -rf /tmp/test"]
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
