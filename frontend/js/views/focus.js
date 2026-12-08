/* Module 06: Focus & Deep Work (Countdown + Real /api/context/active + /api/runtime/message + WebAudio Ambient) */

import { apiGet, apiPost } from "../api-client.js";
import { updateFlipClock } from "../motion.js";

function formatTimer(sec) {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export function render(container, { store, shell, esc }) {
  let intervalId = null;
  let audioCtx = null;
  let noiseNode = null;
  let gainNode = null;
  let activeWindowLabel = "";
  let unmounted = false;

  async function refreshActiveContext() {
    try {
      const ctx = await apiGet("/api/context/active");
      if (unmounted) return;
      if (ctx?.active_window?.title || ctx?.window?.title) {
        activeWindowLabel = ctx.active_window?.title || ctx.window?.title;
        draw();
      }
    } catch {
      // ignore offline
    }
  }

  function stopAmbient() {
    try {
      noiseNode?.disconnect();
      gainNode?.disconnect();
      if (audioCtx && audioCtx.state !== "closed") audioCtx.close();
    } catch {
      // ignore
    }
    noiseNode = null;
    gainNode = null;
    audioCtx = null;
  }

  function startAmbient(kind) {
    stopAmbient();
    if (kind === "silent") return;
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    audioCtx = new Ctx();
    const bufferSize = audioCtx.sampleRate * 2;
    const buffer = audioCtx.createBuffer(1, bufferSize, audioCtx.sampleRate);
    const out = buffer.getChannelData(0);
    let b0 = 0, b1 = 0, b2 = 0;
    for (let i = 0; i < bufferSize; i++) {
      const white = Math.random() * 2 - 1;
      b0 = 0.99765 * b0 + white * 0.099046;
      b1 = 0.963 * b1 + white * 0.2965164;
      b2 = 0.57 * b2 + white * 1.0526913;
      out[i] = (b0 + b1 + b2 + white * 0.1848) * (kind === "rain" ? 0.04 : 0.03);
    }
    const src = audioCtx.createBufferSource();
    src.buffer = buffer;
    src.loop = true;

    const filter = audioCtx.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.value = kind === "rain" ? 950 : 520;

    gainNode = audioCtx.createGain();
    gainNode.gain.value = 0.18;

    src.connect(filter);
    filter.connect(gainNode);
    gainNode.connect(audioCtx.destination);
    src.start();
    noiseNode = src;
  }

  function ensureTicker() {
    clearInterval(intervalId);
    if (!store.state.focus.running) return;
    intervalId = setInterval(() => {
      const f = store.state.focus;
      if (!f.running) return;
      if (f.remainingSec > 0) {
        f.remainingSec -= 1;
        store.save();
        updateClockOnly();
      } else {
        f.running = false;
        clearInterval(intervalId);
        store.emitEvent("FOCUS", "focus.block.completed", { durationMin: f.durationMin }, 1.0);
        shell.notifyUser("Bloco de foco concluído", `${f.durationMin} minutos finalizados, Senhor.`, "success");
        draw();
      }
    }, 1000);
  }

  function updateClockOnly() {
    const f = store.state.focus;
    const disp = container.querySelector("#focus-clock");
    const arc = container.querySelector("#focus-arc");
    if (disp) updateFlipClock(disp, formatTimer(f.remainingSec), store);
    if (arc) {
      const total = Math.max(1, f.durationMin * 60);
      const pct = f.remainingSec / total;
      const circ = 2 * Math.PI * 96;
      arc.setAttribute("stroke-dasharray", `${(circ * pct).toFixed(1)} ${circ.toFixed(1)}`);
    }
  }

  function draw() {
    const f = store.state.focus;
    const total = Math.max(1, f.durationMin * 60);
    const pct = f.remainingSec / total;
    const circ = 2 * Math.PI * 96;
    const activeObj = f.objectives.find((o) => !o.done) || f.objectives[0];

    container.innerHTML = `
      <div class="grid-12">
        <section class="panel corner-tick col-span-7" style="align-items:center;text-align:center;justify-content:center;gap:20px;">
          <div class="chip-row">
            <span class="badge ${f.running ? "badge-success" : "badge-accent"}">${f.running ? "EM SESSÃO PROFUNDA" : "PRONTO PARA FLUXO"}</span>
            <span class="badge">${esc(activeObj?.project || "oros")}</span>
            ${activeWindowLabel ? `<span class="badge">${esc(activeWindowLabel)}</span>` : ""}
          </div>

          <div class="focus-ring-wrap ${f.running ? "focus-running" : ""}">
            <svg viewBox="0 0 220 220" style="position:absolute;inset:0;width:100%;height:100%;transform:rotate(-90deg);">
              <circle cx="110" cy="110" r="96" fill="none" stroke="var(--surface-high)" stroke-width="8"></circle>
              <circle id="focus-arc" cx="110" cy="110" r="96" fill="none" stroke="var(--accent-hex)" stroke-width="8" stroke-linecap="round" stroke-dasharray="${(circ * pct).toFixed(1)} ${circ.toFixed(1)}"></circle>
            </svg>
            <div class="focus-time-readout">
              <div id="focus-clock" class="flip-clock mono tabular" style="font-size:2.4rem;font-weight:700;">${formatTimer(f.remainingSec)}</div>
              <span class="kicker">${f.durationMin} MIN BLOCO</span>
            </div>
          </div>

          <div class="chip-row">
            ${[25, 45, 90]
              .map(
                (m) => `
              <button type="button" class="chip ${f.durationMin === m ? "active" : ""}" data-focus-dur="${m}">${m}m</button>`
              )
              .join("")}
          </div>

          <p style="margin:0;font-size:var(--text-sm);color:var(--text-soft);max-width:48ch;">
            Objetivo atual: <strong style="color:var(--text);">${esc(activeObj?.title || "Livre")}</strong>
          </p>

          <div class="chip-row">
            <button type="button" id="focus-start-pause" class="btn btn-primary">
              <span class="material-symbols-outlined" aria-hidden="true">${f.running ? "pause" : "play_arrow"}</span>
              <span>${f.running ? "Pausar Sessão" : "Iniciar Sessão"}</span>
            </button>
            <button type="button" id="focus-reset" class="btn">
              <span class="material-symbols-outlined" aria-hidden="true">restart_alt</span>
              <span>Resetar</span>
            </button>
            <a href="#immersion" class="btn btn-ghost">Ir para Immersion</a>
          </div>
        </section>

        <aside class="col-span-5" style="display:flex;flex-direction:column;gap:var(--space-4);">
          <article class="panel">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Escudo Cognitivo</h2>
                <p class="panel-sub">Proteção de atenção e áudio local</p>
              </div>
              <span class="badge badge-success">ATIVO</span>
            </header>

            <label style="display:flex;justify-content:space-between;align-items:center;font-size:var(--text-sm);cursor:pointer;">
              <span>Silenciar notificações não críticas</span>
              <input id="shield-mute" type="checkbox" ${f.shieldMuteNotifs ? "checked" : ""}>
            </label>
            <label style="display:flex;justify-content:space-between;align-items:center;font-size:var(--text-sm);cursor:pointer;">
              <span>Pausar alertas de baixa prioridade</span>
              <input id="shield-pause" type="checkbox" ${f.shieldPauseLowPriority ? "checked" : ""}>
            </label>

            <div style="border-top:1px solid var(--border);padding-top:10px;">
              <span class="kicker" style="display:block;margin-bottom:6px;">Áudio ambiente WebAudio (100% offline)</span>
              <div class="chip-row">
                <button type="button" class="chip ${f.ambient === "pink" ? "active" : ""}" data-ambient="pink">Ruído Rosa</button>
                <button type="button" class="chip ${f.ambient === "rain" ? "active" : ""}" data-ambient="rain">Chuva Orbital</button>
                <button type="button" class="chip ${f.ambient === "silent" ? "active" : ""}" data-ambient="silent">Silêncio</button>
              </div>
            </div>
          </article>

          <article class="panel" style="flex:1;">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Objetivos deste Bloco</h2>
                <p class="panel-sub">Compromissos sincronizados com /api/runtime/message</p>
              </div>
              <span class="mono kicker">${f.objectives.filter((o) => o.done).length}/${f.objectives.length}</span>
            </header>

            <div style="display:flex;flex-direction:column;gap:8px;">
              ${f.objectives
                .map(
                  (obj) => `
                <label class="panel-quiet" style="display:flex;align-items:flex-start;justify-content:space-between;gap:10px;cursor:pointer;">
                  <span style="display:flex;align-items:flex-start;gap:8px;">
                    <input type="checkbox" data-obj-id="${esc(obj.id)}" ${obj.done ? "checked" : ""} style="margin-top:3px;">
                    <span style="font-size:var(--text-xs);${obj.done ? "text-decoration:line-through;color:var(--text-muted);" : ""}">${esc(obj.title)}</span>
                  </span>
                  <span class="mono" style="font-size:10px;color:var(--text-muted);flex-shrink:0;">${obj.minutes}m</span>
                </label>`
                )
                .join("")}
            </div>
          </article>
        </aside>
      </div>
    `;

    container.querySelectorAll("[data-focus-dur]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const m = Number(btn.getAttribute("data-focus-dur"));
        f.durationMin = m;
        f.remainingSec = m * 60;
        f.running = false;
        clearInterval(intervalId);
        store.save();
        draw();
      });
    });

    container.querySelector("#focus-start-pause")?.addEventListener("click", () => {
      f.running = !f.running;
      store.emitEvent("FOCUS", f.running ? "focus.started" : "focus.paused", { remainingSec: f.remainingSec }, 1.2);
      apiPost("/api/runtime/message", {
        message: f.running ? `Iniciando bloco de foco de ${f.durationMin} minutos: ${activeObj?.title || "Foco"}` : "Pausando bloco de foco",
      }).catch(() => {});
      store.save();
      ensureTicker();
      draw();
    });

    container.querySelector("#focus-reset")?.addEventListener("click", () => {
      f.running = false;
      f.remainingSec = f.durationMin * 60;
      clearInterval(intervalId);
      store.save();
      draw();
    });

    container.querySelector("#shield-mute")?.addEventListener("change", (e) => {
      f.shieldMuteNotifs = e.target.checked;
      store.save();
    });
    container.querySelector("#shield-pause")?.addEventListener("change", (e) => {
      f.shieldPauseLowPriority = e.target.checked;
      store.save();
    });

    container.querySelectorAll("[data-ambient]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.getAttribute("data-ambient");
        f.ambient = mode;
        startAmbient(mode);
        store.save();
        draw();
      });
    });

    container.querySelectorAll("[data-obj-id]").forEach((cb) => {
      cb.addEventListener("change", () => {
        const obj = f.objectives.find((o) => o.id === cb.getAttribute("data-obj-id"));
        if (obj) {
          obj.done = cb.checked;
          store.emitEvent("FOCUS", "objective.toggled", { id: obj.id, done: obj.done }, 1.5);
          store.save();
          draw();
        }
      });
    });
  }

  draw();
  ensureTicker();
  refreshActiveContext();

  return () => {
    unmounted = true;
    clearInterval(intervalId);
    stopAmbient();
  };
}
