/* Module 13: System & Diagnostics (Arch Linux + Hyprland + GTX 1650 + Systemd Daemons) */

export function render(container, { store, lifeState, shell, esc }) {
  let diagLog = [];
  let runningDiag = false;
  let diagTimer = null;

  function draw() {
    const hw = store.state.hardware;
    const services = store.state.services;
    const onlineCount = services.filter((s) => s.status === "online").length;

    container.innerHTML = `
      <section class="grid-12">
        <div class="panel col-span-3">
          <span class="kicker">CPU LOCAL</span>
          <strong class="kpi-value tabular">${hw.cpuPct}%</strong>
          <span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(hw.cpuName)} · ${hw.tempC}°C</span>
        </div>
        <div class="panel col-span-3">
          <span class="kicker">MEMÓRIA RAM</span>
          <strong class="kpi-value tabular">${hw.ramUsedGb} GB</strong>
          <span style="font-size:var(--text-xs);color:var(--text-soft);">de ${hw.ramTotalGb} GB DDR4</span>
        </div>
        <div class="panel col-span-3">
          <span class="kicker">VRAM GTX 1650 (sm_75)</span>
          <strong class="kpi-value tabular">${hw.vramUsedGb} / ${hw.vramTotalGb} GB</strong>
          <span style="font-size:var(--text-xs);color:var(--text-soft);">Ollama CUDA · qwen2.5:3b</span>
        </div>
        <div class="panel col-span-3">
          <span class="kicker">DISCO RAIZ (/)</span>
          <strong class="kpi-value tabular">${hw.diskPct}%</strong>
          <span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(hw.os)}</span>
        </div>
      </section>

      <div class="master-detail">
        <section class="panel">
          <header class="panel-head">
            <div>
              <span class="kicker">DAEMONS // SYSTEMD --USER &amp; RUNTIME</span>
              <h2 class="panel-title">Serviços do Ecossistema O.R.O.S.</h2>
            </div>
            <span class="badge badge-success">${onlineCount}/${services.length} ONLINE</span>
          </header>

          <div style="display:flex;flex-direction:column;gap:8px;">
            ${services
              .map(
                (srv) => `
              <div class="panel-quiet" style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;">
                <div>
                  <strong class="mono" style="font-size:var(--text-xs);display:block;">${esc(srv.name)}</strong>
                  <span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(srv.detail)} · ${esc(srv.latency)}</span>
                </div>
                <div class="chip-row">
                  <span class="badge ${srv.status === "online" ? "badge-success" : "badge-warning"}">${srv.status === "online" ? "ATIVO" : "REINICIANDO"}</span>
                  <button type="button" data-restart-srv="${esc(srv.id)}" class="btn btn-sm" ${srv.status !== "online" ? "disabled" : ""}>Reiniciar</button>
                </div>
              </div>`
              )
              .join("")}
          </div>
        </section>

        <aside class="panel corner-tick sticky-inspector">
          <header class="panel-head">
            <div>
              <span class="kicker">SENTINEL &amp; SAÚDE</span>
              <h2 class="panel-title">Diagnóstico Geral</h2>
            </div>
            <button type="button" id="sys-run-diag" class="btn btn-sm btn-primary" ${runningDiag ? "disabled" : ""}>
              ${runningDiag ? "Verificando..." : "Executar Diagnóstico"}
            </button>
          </header>

          <div class="code-box" style="min-height:170px;">${
            diagLog.length
              ? diagLog.map((ln) => esc(ln)).join("\n")
              : "Clique em 'Executar Diagnóstico' para validar Ollama CUDA, PipeWire, SQLite WAL, FTS5 e Vault."
          }</div>

          <div style="display:flex;justify-content:space-between;align-items:center;padding-top:6px;border-top:1px solid var(--border);gap:8px;flex-wrap:wrap;">
            <button type="button" id="sys-toggle-offline" class="btn btn-sm ${lifeState.getState() === "offline" ? "btn-primary" : ""}">
              ${lifeState.getState() === "offline" ? "Reconectar Organismo" : "Simular Offline"}
            </button>
            <button type="button" id="sys-open-bench" class="btn btn-sm">Benchmark GTX 1650</button>
          </div>
        </aside>
      </div>
    `;

    container.querySelectorAll("[data-restart-srv]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-restart-srv");
        const srv = store.state.services.find((s) => s.id === id);
        if (!srv) return;
        srv.status = "restarting";
        lifeState.set("executing", { source: "SYSTEM", reason: `Reiniciando ${srv.name}` });
        draw();
        setTimeout(() => {
          srv.status = "online";
          lifeState.set("idle", { silentEvent: true });
          store.emitEvent("SYSTEM", "service.restarted", { service: srv.name }, 28.0);
          shell.notifyUser({
            title: "Serviço reiniciado",
            detail: `${srv.name} voltou ao estado ativo, Senhor.`,
            module: "System",
            statusLabel: "Concluído",
            level: "success",
          });
          draw();
        }, 700);
      });
    });

    container.querySelector("#sys-run-diag")?.addEventListener("click", () => {
      runningDiag = true;
      lifeState.set("executing", { source: "SYSTEM", reason: "Diagnóstico geral" });
      diagLog = ["[1/5] Verificando Ollama CUDA (GTX 1650 sm_75)..."];
      draw();
      const steps = [
        "[2/5] ✓ qwen2.5:3b residente (2.6/4.0 GB VRAM, num_ctx=4096)",
        "[3/5] ✓ PipeWire + oros-wake.service escuta contínua nominal",
        "[4/5] ✓ SQLite WAL + FTS5 (learned-memory.sqlite3) íntegro",
        "[5/5] ✓ Vault /home/borges/minha-mente acessível · Diagnóstico aprovado, Senhor.",
      ];
      let idx = 0;
      clearInterval(diagTimer);
      diagTimer = setInterval(() => {
        if (idx < steps.length) {
          diagLog.push(steps[idx]);
          idx += 1;
          draw();
        } else {
          clearInterval(diagTimer);
          runningDiag = false;
          lifeState.set("idle", { silentEvent: true });
          store.emitEvent("SYSTEM", "diagnostics.completed", { checks: 5, ok: true }, 42.0);
          shell.notifyUser({
            title: "Diagnóstico concluído",
            detail: "Todos os 5 subsistemas aprovados, Senhor.",
            module: "System",
            statusLabel: "Saudável",
            level: "success",
          });
          draw();
        }
      }, 320);
    });

    container.querySelector("#sys-toggle-offline")?.addEventListener("click", () => {
      const nextOffline = lifeState.getState() !== "offline";
      lifeState.setOffline(nextOffline, nextOffline ? "Desconexão simulada em System" : "Organismo reconectado");
      draw();
    });

    container.querySelector("#sys-open-bench")?.addEventListener("click", () => {
      shell.openVaultDock("benchmark-gtx1650");
    });
  }

  draw();
  return () => clearInterval(diagTimer);
}
