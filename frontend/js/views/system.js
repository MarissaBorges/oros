/* Module 13: System & Diagnostics (Real Sentinel + Foundation Health + Voice + Capabilities + Google) */

import { apiGet } from "../api-client.js";

export function render(container, { store, lifeState, shell, esc }) {
  let diagLog = [];
  let runningDiag = false;
  let liveSnapshot = null;
  let unmounted = false;
  let refreshing = true;
  let refreshLabel = "AGUARDANDO RESPOSTA";
  shell.setSystemFeedback?.("checking", "Consultando os endpoints de saúde do O.R.O.S.");

  async function refreshLiveSystem() {
    try {
      const [statusRes, healthRes, sentRes, voiceRes, googleRes, telemetryRes] = await Promise.allSettled([
        apiGet("/api/status"),
        apiGet("/api/foundation/health"),
        apiGet("/api/sentinel/status"),
        apiGet("/api/voice/status"),
        apiGet("/api/google/status"),
        apiGet("/api/system/telemetry"),
      ]);
      if (unmounted) return;
      refreshing = false;
      refreshLabel = new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
      liveSnapshot = {
        status: statusRes.status === "fulfilled" ? statusRes.value : null,
        health: healthRes.status === "fulfilled" ? healthRes.value : null,
        sentinel: sentRes.status === "fulfilled" ? sentRes.value : null,
        voice: voiceRes.status === "fulfilled" ? voiceRes.value : null,
        google: googleRes.status === "fulfilled" ? googleRes.value : null,
        telemetry: telemetryRes.status === "fulfilled" ? telemetryRes.value : null,
      };
      const t = liveSnapshot.telemetry;
      if (t?.ok) {
        store.state.hardware.os = t.os || "Sistema operacional indisponível";
        store.state.hardware.cpuName = t.cpu?.name;
        store.state.hardware.cpuPct = t.cpu?.percent_used;
        store.state.hardware.tempC = t.cpu?.temperature_c;
        store.state.hardware.ramUsedGb = t.memory?.used_gb;
        store.state.hardware.ramTotalGb = t.memory?.total_gb;
        store.state.hardware.diskPct = t.disk?.percent_used;
        store.state.hardware.gpuName = t.gpu?.name;
        store.state.hardware.vramUsedGb = t.gpu?.vram_used_gb;
        store.state.hardware.vramTotalGb = t.gpu?.vram_total_gb;
      }
      const s = liveSnapshot.sentinel;
      if (liveSnapshot.status?.active_model) {
        store.state.hardware.activeModel = liveSnapshot.status.active_model;
      }
      const srvs = [];
      srvs.push({
        id: "srv-django",
        name: "oros-server.service",
        detail: liveSnapshot.health?.ok ? "Django + Etapa 1 Foundation online" : "Django REST + SSE",
        status: liveSnapshot.health?.ok || liveSnapshot.status?.ok ? "online" : "offline",
        latency: "local",
      });
      srvs.push({
        id: "srv-ollama",
        name: "ollama.service",
        detail: liveSnapshot.status?.ollama_ok
          ? `CUDA · ${liveSnapshot.status.active_model || "modelo ativo"}`
          : "Ollama offline ou sem modelos carregados",
        status: liveSnapshot.status?.ollama_ok ? "online" : "offline",
        latency: liveSnapshot.status?.ollama_ok ? "ativo" : "inativo",
      });
      srvs.push({
        id: "srv-voice",
        name: "voice-realtime-pipewire",
        detail: liveSnapshot.voice?.tts?.active_voice || "Faster-Whisper + Piper",
        status: liveSnapshot.voice?.ok ? "online" : "offline",
        latency: liveSnapshot.voice?.ffmpeg ? "ffmpeg ok" : "sem ffmpeg",
      });
      srvs.push({
        id: "srv-google",
        name: "google-workspace-bridge",
        detail: liveSnapshot.google?.configured ? "OAuth configurado" : "Opcional / não configurado",
        status: liveSnapshot.google?.configured ? "online" : "standby",
        latency: "oauth",
      });
      if (srvs.length) store.state.services = srvs;
      const coreOnline = Boolean(liveSnapshot.health?.ok || liveSnapshot.status?.ok);
      const modelOnline = Boolean(liveSnapshot.status?.ollama_ok);
      const voiceOnline = Boolean(liveSnapshot.voice?.ok);
      const state = !coreOnline ? "offline" : modelOnline && voiceOnline ? "online" : "degraded";
      const detail = `Foundation ${coreOnline ? "online" : "indisponível"} · Ollama ${modelOnline ? "online" : "indisponível"} · Voz ${voiceOnline ? "online" : "indisponível"}`;
      shell.setSystemFeedback?.(state, detail);
      draw();
    } catch (error) {
      refreshing = false;
      refreshLabel = "FALHA NA CONSULTA";
      shell.setSystemFeedback?.("error", error?.message || "Não foi possível consultar os serviços.");
      draw();
    }
  }

  function draw() {
    const hw = store.state.hardware;
    const display = (value, suffix = "") => Number.isFinite(value) ? `${value}${suffix}` : "—";
    const services = store.state.services;
    const onlineCount = services.filter((s) => s.status === "online").length;

    container.innerHTML = `
      <section class="system-refresh-strip ${refreshing ? "is-refreshing" : ""}" role="status" aria-live="polite">
        <span class="system-refresh-orbit" aria-hidden="true"></span>
        <span>${refreshing ? "Sincronizando telemetria local…" : liveSnapshot ? "Leitura atualizada · dados reais do sistema" : "Ainda não foi possível ler a telemetria"}</span>
        <span class="system-refresh-time">${esc(refreshLabel)}</span>
      </section>
      <section class="grid-12">
        <div class="panel col-span-3">
          <span class="kicker">CPU LOCAL</span>
          <strong class="kpi-value tabular">${display(hw.cpuPct, "%")}</strong>
          <span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(hw.cpuName || "CPU indisponível")} · ${display(hw.tempC, "°C")}</span>
        </div>
        <div class="panel col-span-3">
          <span class="kicker">MEMÓRIA RAM</span>
          <strong class="kpi-value tabular">${display(hw.ramUsedGb, " GB")}</strong>
          <span style="font-size:var(--text-xs);color:var(--text-soft);">de ${display(hw.ramTotalGb, " GB")} memória total</span>
        </div>
        <div class="panel col-span-3">
          <span class="kicker">MODELO / VRAM</span>
          <strong class="kpi-value tabular">${display(hw.vramUsedGb)} / ${display(hw.vramTotalGb)} GB</strong>
          <span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(hw.activeModel || hw.gpuName || "GPU indisponível")}</span>
        </div>
        <div class="panel col-span-3">
          <span class="kicker">DISCO RAIZ (/)</span>
          <strong class="kpi-value tabular">${display(hw.diskPct, "%")}</strong>
          <span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(hw.os)}</span>
        </div>
      </section>

      <div class="master-detail">
        <section class="panel">
          <header class="panel-head">
            <div>
              <span class="kicker">DAEMONS // SYSTEMD &amp; RUNTIME</span>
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
                <span class="badge ${srv.status === "online" ? "badge-success" : "badge-warning"}">${srv.status === "online" ? "ATIVO" : esc(srv.status.toUpperCase())}</span>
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
              : "Clique em 'Executar Diagnóstico' para consultar /api/foundation/health, /api/status, /api/sentinel/status e /api/voice/status."
          }</div>

          <div style="display:flex;justify-content:space-between;align-items:center;padding-top:6px;border-top:1px solid var(--border);gap:8px;flex-wrap:wrap;">
            <button type="button" id="sys-toggle-offline" class="btn btn-sm ${lifeState.getState() === "offline" ? "btn-primary" : ""}">
              ${lifeState.getState() === "offline" ? "Reconectar Organismo" : "Simular Offline"}
            </button>
            <button type="button" id="sys-open-bench" class="btn btn-sm">Abrir benchmark de GPU</button>
          </div>
        </aside>
      </div>
    `;

    container.querySelector("#sys-run-diag")?.addEventListener("click", async () => {
      runningDiag = true;
      refreshing = true;
      shell.setSystemFeedback?.("checking", "Executando diagnóstico sob demanda.");
      lifeState.set("executing", { source: "SYSTEM", reason: "Diagnóstico real" });
      diagLog = ["[1/4] Consultando Foundation Health e Ollama..."];
      draw();
      await refreshLiveSystem();
      if (unmounted) return;
      diagLog = [
        `[1/4] Foundation Health: ${liveSnapshot?.health?.ok ? "OK" : "Indisponível"}`,
        `[2/4] Ollama: ${liveSnapshot?.status?.ollama_ok ? `ONLINE (${liveSnapshot.status.active_model})` : "OFFLINE"}`,
        `[3/4] Voice STT/TTS: ${liveSnapshot?.voice?.ok ? "OK" : "Indisponível"} (ffmpeg=${Boolean(liveSnapshot?.voice?.ffmpeg)})`,
        `[4/4] Sentinel Disk: ${store.state.hardware.diskPct}% · Fontes RAG: ${liveSnapshot?.status?.source_count ?? 0}`,
      ];
      runningDiag = false;
      lifeState.set("idle", { silentEvent: true });
      store.emitEvent("SYSTEM", "diagnostics.completed", { ok: true }, 42.0);
      shell.notifyUser({
        title: "Diagnóstico concluído",
        detail: "Leitura real dos subsistemas atualizada, Senhor.",
        module: "System",
        statusLabel: "Saudável",
        level: "success",
      });
      draw();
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
  refreshLiveSystem();
  return () => {
    unmounted = true;
  };
}
