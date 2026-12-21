/* Module 06: Focus & Deep Work (Countdown + Real /api/context/active + /api/runtime/message + WebAudio Ambient) */

import { apiGet, apiPost } from "../api-client.js";
import { updateFlipClock } from "../motion.js";

function formatTimer(sec) {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

const SEGMENTS = {
  0: "abcdef", 1: "bc", 2: "abged", 3: "abgcd", 4: "fgbc",
  5: "afgcd", 6: "afgecd", 7: "abc", 8: "abcdefg", 9: "abfgcd",
};

function renderDigitalClock(time) {
  return [...time].map((character) => character === ":"
    ? '<span class="seven-colon" aria-hidden="true"><i></i><i></i></span>'
    : `<span class="seven-digit" aria-hidden="true">${[..."abcdefg"].map((segment) => `<i class="seven-segment seven-${segment} ${SEGMENTS[character]?.includes(segment) ? "is-on" : ""}"></i>`).join("")}</span>`
  ).join("");
}

const FOCUS_ART = {
  mountains: `<rect width="1200" height="720" fill="#102335"/><circle cx="940" cy="145" r="73" fill="var(--accent-hex)" opacity=".55"/><path d="M0 495 175 305 300 430 470 215 640 440 795 265 940 425 1080 300 1200 420V720H0Z" fill="#31566a"/><path d="M0 550 200 410 365 525 555 365 735 535 910 405 1070 530 1200 450V720H0Z" fill="#1c4055"/><path d="M0 600Q260 530 520 600T1200 580V720H0Z" fill="#133449"/><path d="M0 642Q350 590 690 640T1200 620" fill="none" stroke="var(--secondary-hex)" stroke-width="4" opacity=".35"/>`,
  aurora: `<rect width="1200" height="720" fill="#0c1932"/><path d="M0 115Q240 5 465 145T930 95T1200 30V380Q960 190 730 310T240 235T0 355Z" fill="var(--accent-hex)" opacity=".5"/><path d="M0 35Q265 130 490 35T920 110T1200 150V300Q930 230 710 280T225 165T0 260Z" fill="var(--secondary-hex)" opacity=".5"/><path d="M0 540Q300 455 600 530T1200 490V720H0Z" fill="#112c37"/><path d="M0 600Q290 550 610 605T1200 560V720H0Z" fill="#0b222d"/><g fill="#d8f7f4"><circle cx="105" cy="95" r="3"/><circle cx="348" cy="82" r="2"/><circle cx="720" cy="72" r="3"/><circle cx="1040" cy="200" r="2"/></g>`,
  ocean: `<rect width="1200" height="720" fill="#11354e"/><circle cx="890" cy="185" r="82" fill="var(--secondary-hex)" opacity=".72"/><path d="M0 355Q300 335 600 355T1200 350V720H0Z" fill="#1b6279"/><path d="M0 445Q150 415 310 445T620 445T930 445T1200 440V720H0Z" fill="#287b88"/><path d="M0 515Q160 475 325 515T650 515T970 515T1200 510V720H0Z" fill="#15586d"/><path d="M0 590Q210 545 410 590T805 590T1200 575" fill="none" stroke="var(--accent-hex)" stroke-width="6" opacity=".52"/>`,
  dunes: `<rect width="1200" height="720" fill="#49354b"/><circle cx="935" cy="170" r="105" fill="var(--accent-hex)" opacity=".82"/><path d="M0 475Q290 290 565 440T1200 365V720H0Z" fill="#b57966"/><path d="M0 545Q270 480 480 515T910 440T1200 500V720H0Z" fill="#875667"/><path d="M0 645Q290 505 565 600T1200 570V720H0Z" fill="#593d58"/><path d="M0 690Q400 600 760 665T1200 625" fill="none" stroke="var(--secondary-hex)" stroke-width="5" opacity=".38"/>`,
  cosmos: `<rect width="1200" height="720" fill="#11152c"/><circle cx="800" cy="315" r="225" fill="#4e427d" opacity=".35"/><ellipse cx="810" cy="325" rx="360" ry="112" transform="rotate(-20 810 325)" fill="none" stroke="var(--accent-hex)" stroke-width="12" opacity=".45"/><ellipse cx="810" cy="325" rx="295" ry="80" transform="rotate(23 810 325)" fill="none" stroke="var(--secondary-hex)" stroke-width="5" opacity=".5"/><circle cx="800" cy="315" r="95" fill="#7d79bd"/><g fill="#dbe5ff"><circle cx="120" cy="120" r="4"/><circle cx="240" cy="310" r="3"/><circle cx="355" cy="95" r="2"/><circle cx="480" cy="515" r="4"/><circle cx="610" cy="120" r="2"/><circle cx="1030" cy="105" r="3"/><circle cx="1115" cy="480" r="4"/></g>`,
  minimal: `<rect width="1200" height="720" fill="#192834"/><circle cx="930" cy="170" r="150" fill="none" stroke="var(--accent-hex)" stroke-width="3" opacity=".44"/><circle cx="930" cy="170" r="90" fill="none" stroke="var(--accent-hex)" stroke-width="3" opacity=".5"/><path d="M0 515H1200M0 565H1200M0 615H1200" stroke="var(--secondary-hex)" stroke-width="2" opacity=".22"/><path d="M90 0V720M230 0V720M370 0V720M510 0V720M650 0V720M790 0V720M930 0V720M1070 0V720" stroke="var(--secondary-hex)" stroke-width="2" opacity=".12"/><path d="M0 540Q350 500 640 540T1200 515V720H0Z" fill="#13232f"/>`,
  custom: `<rect width="1200" height="720" fill="#172434"/><circle cx="910" cy="195" r="220" fill="var(--accent-hex)" opacity=".5"/><circle cx="910" cy="195" r="150" fill="none" stroke="var(--secondary-hex)" stroke-width="10" opacity=".75"/><path d="M0 520Q260 375 520 520T1200 435V720H0Z" fill="var(--accent-hex)" opacity=".48"/><path d="M0 610Q280 490 560 605T1200 550V720H0Z" fill="#152333" opacity=".65"/><path d="M0 655Q350 590 690 640T1200 610" fill="none" stroke="var(--secondary-hex)" stroke-width="6" opacity=".8"/>`,
};

function focusSceneSvg(background, preview = false) {
  return `<svg class="${preview ? "focus-background-preview-svg" : "focus-scene-art"}" viewBox="0 0 1200 720" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${FOCUS_ART[background] || ""}</svg>`;
}

export function render(container, { store, shell, esc }) {
  const backgrounds = [
    ["mountains", "Montanhas"], ["aurora", "Aurora"], ["ocean", "Oceano"],
    ["dunes", "Dunas"], ["cosmos", "Cosmos"], ["minimal", "Minimal"],
    ["custom", "Cores do tema"],
  ];
  const timerStyles = [["ring", "Circular"], ["bar", "Barra"], ["digital", "Digital"]];
  let intervalId = null;
  let floatingTimer = null;
  let customizeOpen = false;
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
        if (f.timerMode === "pomodoro") {
          if (f.phase === "work") {
            f.pomodoroCount = (f.pomodoroCount || 0) + 1;
            f.phase = f.pomodoroCount % 4 === 0 ? "long_break" : "short_break";
            f.durationMin = f.phase === "long_break" ? 15 : 5;
          } else {
            f.phase = "work";
            f.durationMin = f.pomodoroWorkMin || 25;
          }
          f.remainingSec = f.durationMin * 60;
          store.emitEvent("FOCUS", "focus.pomodoro.phase_completed", { completedPhase: f.phase, durationMin: f.durationMin, pomodoros: f.pomodoroCount }, 1.0);
          shell.notifyUser("Etapa Pomodoro concluída", f.phase === "work" ? "Pausa finalizada; hora de voltar ao foco." : `Próxima etapa: ${f.phase === "long_break" ? "pausa longa" : "pausa curta"}.`, "success");
        } else {
          store.emitEvent("FOCUS", "focus.block.completed", { durationMin: f.durationMin }, 1.0);
          shell.notifyUser("Bloco de foco concluído", `${f.durationMin} minutos finalizados, Senhor.`, "success");
        }
        store.save();
        draw();
      }
    }, 1000);
  }

  function updateClockOnly() {
    const f = store.state.focus;
    const timerRoot = floatingTimer || container;
    const disp = timerRoot.querySelector("#focus-clock");
    const arc = timerRoot.querySelector("#focus-arc");
    const bar = timerRoot.querySelector("#focus-progress-fill");
    if (disp) {
      const time = formatTimer(f.remainingSec);
      if (f.timerStyle === "digital") {
        disp.setAttribute("aria-label", time);
        disp.innerHTML = renderDigitalClock(time);
      } else {
        updateFlipClock(disp, time, store);
      }
    }
    if (bar) bar.style.width = `${Math.max(0, Math.min(100, (f.remainingSec / Math.max(1, f.durationMin * 60)) * 100)).toFixed(1)}%`;
    if (arc) {
      const total = Math.max(1, f.durationMin * 60);
      const pct = f.remainingSec / total;
      const circ = 2 * Math.PI * 96;
      arc.setAttribute("stroke-dasharray", `${(circ * pct).toFixed(1)} ${circ.toFixed(1)}`);
    }
  }

  function draw() {
    customizeOpen = container.querySelector("#focus-customize")?.open ?? customizeOpen;
    floatingTimer?.remove();
    floatingTimer = null;
    const f = store.state.focus;
    const background = backgrounds.some(([id]) => id === f.background) ? f.background : "mountains";
    const timerStyle = timerStyles.some(([id]) => id === f.timerStyle) ? f.timerStyle : "ring";
    const total = Math.max(1, f.durationMin * 60);
    const pct = f.remainingSec / total;
    const circ = 2 * Math.PI * 96;
    const activeObj = f.objectives.find((o) => !o.done) || f.objectives[0];
    const phaseLabel = f.phase === "short_break" ? "Pausa curta" : f.phase === "long_break" ? "Pausa longa" : "Foco";
    const modeLabel = f.timerMode === "pomodoro" ? phaseLabel : "Bloco livre";
    const durations = f.timerMode === "pomodoro" ? (f.phase === "work" ? [25, 50] : [5, 10, 15]) : [25, 45, 90];

    container.innerHTML = `
      <div class="grid-12">
        <section class="panel corner-tick col-span-7 focus-session-panel" data-focus-bg="${background}" style="align-items:center;text-align:center;justify-content:center;gap:20px;">
          ${focusSceneSvg(background)}
          <div class="chip-row">
            <span class="badge ${f.running ? "badge-success" : "badge-accent"}">${f.running ? "EM SESSÃO PROFUNDA" : "PRONTO PARA FLUXO"}</span>
            <span class="badge focus-phase-chip">${esc(modeLabel)}${f.timerMode === "pomodoro" ? ` · ${f.pomodoroCount || 0}/4` : ""}</span>
            <span class="badge">${esc(activeObj?.project || "oros")}</span>
            ${activeWindowLabel ? `<span class="badge">${esc(activeWindowLabel)}</span>` : ""}
          </div>

          <div class="focus-ring-wrap ${f.running ? "focus-running" : ""} ${f.timerFloating ? "is-floating" : ""}" data-timer-style="${timerStyle}" aria-label="Timer Focus">
            <svg class="focus-timer-ring" viewBox="0 0 220 220" aria-hidden="true">
              <circle cx="110" cy="110" r="96" fill="none" stroke="var(--surface-high)" stroke-width="8"></circle>
              <circle id="focus-arc" cx="110" cy="110" r="96" fill="none" stroke="var(--accent-hex)" stroke-width="8" stroke-linecap="round" stroke-dasharray="${(circ * pct).toFixed(1)} ${circ.toFixed(1)}"></circle>
            </svg>
            <div class="focus-time-readout">
              <div id="focus-clock" class="${timerStyle === "digital" ? "focus-clock focus-digital-clock" : "flip-clock focus-clock mono tabular"}" ${timerStyle === "digital" ? `role="timer" aria-label="${formatTimer(f.remainingSec)}"` : ""}>${timerStyle === "digital" ? renderDigitalClock(formatTimer(f.remainingSec)) : formatTimer(f.remainingSec)}</div>
              <span class="kicker focus-timer-caption">${f.durationMin} MIN · ${esc(modeLabel)}</span>
            </div>
            <div class="focus-progress-track" aria-hidden="true"><span id="focus-progress-fill" style="width:${(pct * 100).toFixed(1)}%"></span></div>
          </div>

          <div class="chip-row">
            <button type="button" class="chip ${f.timerMode === "classic" ? "active" : ""}" data-focus-mode="classic">Livre</button>
            <button type="button" class="chip ${f.timerMode === "pomodoro" ? "active" : ""}" data-focus-mode="pomodoro">Pomodoro</button>
            ${durations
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
            <button type="button" id="focus-float-toggle" class="btn btn-ghost" aria-pressed="${f.timerFloating ? "true" : "false"}">
              <span class="material-symbols-outlined" aria-hidden="true">picture_in_picture_alt</span>
              <span>${f.timerFloating ? "Fixar timer" : "Flutuar timer"}</span>
            </button>
            <a href="#immersion" class="btn btn-ghost">Ir para Immersion</a>
          </div>
        </section>

        <aside class="col-span-5" style="display:flex;flex-direction:column;gap:var(--space-4);">
          <details id="focus-customize" class="panel focus-customize" ${customizeOpen ? "open" : ""}>
            <summary>Personalizar Focus <span class="material-symbols-outlined" aria-hidden="true">expand_more</span></summary>
            <div class="focus-customize-section">
              <span class="kicker">Fundo</span>
              <div class="focus-background-options" role="group" aria-label="Fundos do Focus">
                ${backgrounds.map(([id, label]) => `<button type="button" class="focus-background-option ${background === id ? "active" : ""}" data-focus-background="${id}" aria-pressed="${background === id}"><span class="focus-background-swatch">${focusSceneSvg(id, true)}</span><span>${label}</span></button>`).join("")}
              </div>
            </div>
            <div class="focus-customize-section">
              <span class="kicker">Timer</span>
              <div class="focus-timer-options" role="group" aria-label="Aparência do timer">
                ${timerStyles.map(([id, label]) => `<button type="button" class="chip ${timerStyle === id ? "active" : ""}" data-timer-style="${id}" aria-pressed="${timerStyle === id}">${label}</button>`).join("")}
              </div>
            </div>
          </details>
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

    floatingTimer = container.querySelector(".focus-ring-wrap.is-floating");
    if (floatingTimer) {
      document.body.appendChild(floatingTimer);
      const width = floatingTimer.offsetWidth || 196;
      const height = floatingTimer.offsetHeight || 196;
      const left = Math.max(8, Math.min(window.innerWidth - width - 8, f.timerPosition?.left ?? window.innerWidth - width - 24));
      const top = Math.max(8, Math.min(window.innerHeight - height - 8, f.timerPosition?.top ?? window.innerHeight - height - 24));
      floatingTimer.style.left = `${left}px`;
      floatingTimer.style.top = `${top}px`;
      floatingTimer.style.right = "auto";
      floatingTimer.style.bottom = "auto";
    }
    floatingTimer?.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      event.preventDefault();
      const rect = floatingTimer.getBoundingClientRect();
      const startX = event.clientX;
      const startY = event.clientY;
      const originLeft = rect.left;
      const originTop = rect.top;
      floatingTimer.style.left = `${originLeft}px`;
      floatingTimer.style.top = `${originTop}px`;
      floatingTimer.style.right = "auto";
      floatingTimer.style.bottom = "auto";
      floatingTimer.setPointerCapture(event.pointerId);

      const moveTimer = (moveEvent) => {
        if (moveEvent.pointerId !== event.pointerId) return;
        const maxLeft = Math.max(8, window.innerWidth - rect.width - 8);
        const maxTop = Math.max(8, window.innerHeight - rect.height - 8);
        const left = Math.max(8, Math.min(maxLeft, originLeft + moveEvent.clientX - startX));
        const top = Math.max(8, Math.min(maxTop, originTop + moveEvent.clientY - startY));
        floatingTimer.style.left = `${left}px`;
        floatingTimer.style.top = `${top}px`;
        f.timerPosition = { left, top };
      };
      const finishMove = (endEvent) => {
        if (endEvent.pointerId !== event.pointerId) return;
        floatingTimer.removeEventListener("pointermove", moveTimer);
        floatingTimer.removeEventListener("pointerup", finishMove);
        floatingTimer.removeEventListener("pointercancel", finishMove);
        if (floatingTimer.hasPointerCapture(event.pointerId)) floatingTimer.releasePointerCapture(event.pointerId);
        store.save();
      };

      floatingTimer.addEventListener("pointermove", moveTimer);
      floatingTimer.addEventListener("pointerup", finishMove);
      floatingTimer.addEventListener("pointercancel", finishMove);
    });

    container.querySelectorAll("[data-focus-dur]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const m = Number(btn.getAttribute("data-focus-dur"));
        f.durationMin = m;
        if (f.timerMode === "pomodoro" && f.phase === "work") f.pomodoroWorkMin = m;
        f.remainingSec = m * 60;
        f.running = false;
        clearInterval(intervalId);
        store.save();
        draw();
      });
    });

    container.querySelectorAll("[data-focus-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        f.timerMode = btn.getAttribute("data-focus-mode");
        f.running = false;
        f.phase = "work";
        if (f.timerMode === "pomodoro") {
          f.pomodoroWorkMin = f.pomodoroWorkMin || 25;
          f.durationMin = f.pomodoroWorkMin;
        } else {
          f.durationMin = f.durationMin || 45;
        }
        f.remainingSec = f.durationMin * 60;
        store.save();
        draw();
      });
    });

    container.querySelector("#focus-float-toggle")?.addEventListener("click", () => {
      f.timerFloating = !f.timerFloating;
      store.save();
      draw();
    });

    container.querySelectorAll("[data-focus-background]").forEach((btn) => {
      btn.addEventListener("click", () => {
        f.background = btn.dataset.focusBackground;
        store.save();
        draw();
      });
    });
    container.querySelector("#focus-customize")?.addEventListener("toggle", (event) => {
      customizeOpen = event.target.open;
    });
    container.querySelectorAll("[data-timer-style]").forEach((btn) => {
      btn.addEventListener("click", () => {
        f.timerStyle = btn.dataset.timerStyle;
        store.save();
        draw();
      });
    });

    container.querySelector("#focus-start-pause")?.addEventListener("click", () => {
      f.running = !f.running;
      store.emitEvent("FOCUS", f.running ? "focus.started" : "focus.paused", { remainingSec: f.remainingSec }, 1.2);
      apiPost("/api/runtime/message", {
        message: f.running ? `Iniciando bloco de foco de ${f.durationMin} minutos: ${activeObj?.title || "Foco"}` : "Pausando bloco de foco",
        metadata: { source: "focus_timer", running: f.running, duration_min: f.durationMin },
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
    floatingTimer?.remove();
    stopAmbient();
  };
}
