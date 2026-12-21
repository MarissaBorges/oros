/* Module 02: Immersion Workspace (Orbe luminoso + 4 Quadrantes + Modo Zen + Life State) */

import { apiPost } from "../api-client.js";
import { mountLuminousOrb as mountOrosCore } from "../luminous-orb.js";
import { LIFE_STATES } from "../life-state.js";
import { scrambleReveal, typewriteOnce } from "../text-fx.js";
import { IMMERSION_FX_MODES, mountImmersionFx } from "../immersion-fx.js";
import { isMotionDisabled, animateElementPop } from "../motion.js";

const SLOT_OFFSET = {
  tl: "translate(-24px, -16px) scale(0.95)",
  tr: "translate(24px, -16px) scale(0.95)",
  bl: "translate(-24px, 16px) scale(0.95)",
  br: "translate(24px, 16px) scale(0.95)",
};
const SLOT_KEYS = ["tl", "tr", "bl", "br"];
const LIFE_STATE_LABELS = {
  idle: "REPOUSO",
  listening: "OUVINDO",
  thinking: "PROCESSANDO",
  executing: "EXECUTANDO",
  communicating: "FALANDO",
  speaking: "FALANDO",
  alert: "ALERTA",
  error: "ERRO",
  offline: "OFFLINE",
  attention: "ATENÇÃO",
};

export function render(container, { store, lifeState, shell, esc }) {
  const remoteVoice = window.orosTestApp?.remoteVoice;
  let coreCtrl = null;
  let coreCanvas = null;
  let immFxCtrl = null;
  let unsubLife = null;
  let unsubStore = null;
  let lastGlobalHeard = "";
  let lastGlobalReply = "";
  let zenMode = false;
  let immFxMenuOpen = false;
  const hiddenSlots = new Set(SLOT_KEYS);
  let lastUserLine = "Valide os contratos da Etapa 1 e mantenha o áudio em PipeWire.";
  let lastOrosLine = "Contratos verificados, Senhor. 14 testes unitários passaram e a nota do Vault está pronta no quadrante.";
  let voiceReplyDraft = "";
  let diffApplied = false;
  let cycleTimers = [];
  let collisionFrame = null;
  const slotResizeObserver = typeof ResizeObserver === "undefined"
    ? null
    : new ResizeObserver(scheduleSlotCollisionResolution);
  let stopOrosFx = null;
  let stopHudFx = null;

  function getUiScale() {
    return Number.parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--ui-scale")) || 1;
  }

  function clearCycleTimers() {
    cycleTimers.forEach((id) => clearTimeout(id));
    cycleTimers = [];
  }

  function animateSlotReveal(el, slotKey) {
    if (!el || isMotionDisabled(store) || typeof el.animate !== "function") return;
    el.animate(
      [
        { opacity: 0, transform: SLOT_OFFSET[slotKey] || "scale(0.96)" },
        { opacity: 1, transform: "none" },
      ],
      { duration: 280, easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "backwards" }
    );
  }

  // Corrige colisões reais entre as áreas dos quadrantes, inclusive com os efeitos de hover.
  function resolveSlotCollisions() {
    const allSlots = SLOT_KEYS.map((k) => container.querySelector(`#imm-slot-${k}`)).filter(Boolean);
    allSlots.forEach((el) => { el.style.translate = "0px 0px"; });
    const slots = allSlots.filter((el) => !el.classList.contains("hidden"));
    if (slots.length < 2) return;
    const rects = slots.map((el) => {
      const r = el.getBoundingClientRect();
      return { el, left: r.left, top: r.top, right: r.right, bottom: r.bottom };
    });
    const offsets = new Map();
    for (const el of slots) offsets.set(el, { x: 0, y: 0 });

    for (let pass = 0; pass < 8; pass++) {
      let collided = false;
      for (let i = 0; i < rects.length; i++) {
        for (let j = i + 1; j < rects.length; j++) {
          const a = rects[i];
          const b = rects[j];
          const oa = offsets.get(a.el);
          const ob = offsets.get(b.el);
          const overlapX = Math.min(a.right + oa.x, b.right + ob.x) - Math.max(a.left + oa.x, b.left + ob.x);
          const overlapY = Math.min(a.bottom + oa.y, b.bottom + ob.y) - Math.max(a.top + oa.y, b.top + ob.y);
          if (overlapX <= 0 || overlapY <= 0) continue;

          collided = true;
          if (overlapX < overlapY) {
            const direction = (a.left + a.right) <= (b.left + b.right) ? -1 : 1;
            const push = (overlapX + 8) / 2;
            oa.x += direction * push;
            ob.x -= direction * push;
          } else {
            const direction = (a.top + a.bottom) <= (b.top + b.bottom) ? -1 : 1;
            const push = (overlapY + 8) / 2;
            oa.y += direction * push;
            ob.y -= direction * push;
          }
        }
      }
      if (!collided) break;
    }

    const scale = getUiScale();
    SLOT_KEYS.forEach((key) => {
      const el = container.querySelector(`#imm-slot-${key}`);
      const off = el && offsets.get(el);
      if (el) el.style.translate = off ? `${off.x / scale}px ${off.y / scale}px` : "0px 0px";
    });
  }

  function scheduleSlotCollisionResolution() {
    if (collisionFrame !== null) return;
    collisionFrame = requestAnimationFrame(() => {
      collisionFrame = null;
      resolveSlotCollisions();
    });
  }

  function summonSlotsForReply(userText, orosText) {
    const subject = `${userText || ""} ${orosText || ""}`
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();
    const rules = [
      ["tl", /\b(codig\w*|arquivo\w*|diff|backend|implement\w*|commit\w*|git)\b/],
      ["tr", /\b(test\w*|pytest|terminal\w*|erro\w*|log\w*|execu\w*|build|process\w*)\b/],
      ["bl", /\b(memoria\w*|vault|nota\w*|conhec\w*|contrato\w*|document\w*|plano\w*)\b/],
    ];
    hiddenSlots.delete("br");
    rules.forEach(([key, pattern]) => {
      if (pattern.test(subject)) hiddenSlots.delete(key);
    });
  }

  function syncVoiceButton(status, pending = false) {
    const button = container.querySelector("#imm-mic-btn");
    const active = Boolean(status?.active && !status?.paused);
    const paused = Boolean(status?.active && status?.paused);
    if (button) {
      button.disabled = pending;
      button.setAttribute("aria-pressed", active ? "true" : "false");
      button.setAttribute("aria-label", pending ? "Atualizando captura de voz" : active ? "Parar de ouvir" : paused ? "Retomar captura" : "Iniciar captura de voz");
      button.title = pending ? "Atualizando captura de voz…" : active ? "Parar de ouvir" : paused ? "Retomar captura" : "Iniciar captura de voz";
      button.style.borderColor = active ? "var(--accent)" : "";
      button.style.color = active ? "var(--accent)" : "";
      const icon = button.querySelector(".material-symbols-outlined");
      if (icon) icon.textContent = active ? "graphic_eq" : paused ? "play_arrow" : "mic";
    }
    const pauseButton = container.querySelector("#imm-voice-pause-btn");
    if (pauseButton) {
      pauseButton.disabled = pending || !status?.active;
      pauseButton.textContent = paused ? "Retomar" : "Pausar";
      pauseButton.setAttribute("aria-label", paused ? "Retomar escuta" : "Pausar escuta");
    }
    const interruptButton = container.querySelector("#imm-voice-interrupt-btn");
    if (interruptButton) interruptButton.disabled = pending || !status?.active;
  }

  function draw() {
    // Preserve the live canvas/controller across UI redraws so the core simulation never restarts.
    if (coreCtrl && coreCanvas?.parentNode) coreCanvas.remove();
    const s = store.state;
    const curLife = lifeState.getState();
    const meta = LIFE_STATES[curLife] || LIFE_STATES.idle;
    const rtVoice = window.orosTestApp?.rtVoice;
    const rtStatus = remoteVoice ? null : rtVoice?.getStatus?.();
    const remoteStatus = remoteVoice?.getStatus?.();
    const isListening = remoteVoice ? remoteStatus?.phase === "recording" : rtStatus ? Boolean(rtStatus.active && !rtStatus.paused) : curLife === "listening";
    const activeImmFx = s.prefs.immersionFx || "holodeck-halo";
    document.documentElement.dataset.immersionZen = zenMode ? "true" : "false";

    container.innerHTML = `
      <div class="immersion-stage" id="imm-stage-root" data-immersion-active="true">
        <canvas id="imm-fx-canvas" class="imm-fx-canvas" aria-hidden="true"></canvas>

        <div class="module-toolbar" style="position:relative;z-index:2;">
          <div class="chip-row">
            <span class="badge badge-accent">${remoteVoice ? "VOZ REMOTA · ESTE DISPOSITIVO" : "VOZ FULL-DUPLEX · PIPEWIRE"}</span>
            <span class="badge">${esc((s.prefs.asrEngine || "faster-whisper") === "nemotron" ? "NEMOTRON 0.6B STREAMING" : "FASTER-WHISPER")} + ${esc(s.prefs.ttsVoice || "VOZ CONFIGURADA")}</span>
          </div>
          <div class="chip-row">
            <button type="button" id="imm-show-all" class="btn btn-sm">Exibir 4 Quadrantes</button>
            <button type="button" id="imm-toggle-zen" class="btn btn-sm ${zenMode ? "btn-primary" : ""}">
              <span class="material-symbols-outlined" aria-hidden="true">${zenMode ? "close_fullscreen" : "open_in_full"}</span>
              <span>${zenMode ? "Sair do Modo Zen" : "Modo Zen (Imersão Pura)"}</span>
            </button>
            <button type="button" id="imm-fx-menu-btn" class="btn btn-sm" title="Efeitos de Imersão" aria-label="Abrir efeitos de imersão" aria-controls="imm-fx-dropdown" aria-expanded="${immFxMenuOpen ? "true" : "false"}">
              <span class="material-symbols-outlined" aria-hidden="true">menu</span>
            </button>
          </div>
        </div>

        ${immFxMenuOpen ? `
        <div class="imm-fx-dropdown" id="imm-fx-dropdown" role="menu" style="position:absolute;top:0;right:0;transform-origin:top right;background:color-mix(in oklch, var(--surface) 92%, transparent);border:1px solid var(--border);border-radius:var(--radius-md);padding:8px;z-index:21;box-shadow:0 4px 12px color-mix(in oklch, black 15%, transparent);min-width:210px;pointer-events:auto;">
          <div style="font-size:var(--text-2xs);font-weight:600;color:var(--text-soft);margin-bottom:8px;padding:0 10px;">EFEITOS DE FUNDO</div>
          ${IMMERSION_FX_MODES.map(
            (m) => `<button type="button" role="menuitem" class="imm-fx-option" data-pick-imm-fx-menu="${esc(m.id)}" style="display:flex;justify-content:space-between;align-items:center;width:100%;padding:8px 12px;background:${activeImmFx === m.id ? "color-mix(in oklch, var(--accent) 12%, transparent)" : "transparent"};border:none;border-radius:var(--radius-sm);color:var(--text);cursor:pointer;font-size:var(--text-xs);pointer-events:auto;">
              <span>${esc(m.name)}</span>
              <span style="font-size:10px;color:var(--text-muted);">${esc(m.tag)}</span>
            </button>`
          ).join("")}
          <div style="border-top:1px solid var(--border);margin:8px 0;padding-top:8px;">
            <div style="font-size:var(--text-2xs);font-weight:600;color:var(--text-soft);margin-bottom:8px;padding:0 10px;">AÇÕES</div>
            <button type="button" role="menuitem" class="imm-fx-option" id="imm-fx-supernova-btn" style="display:flex;justify-content:space-between;align-items:center;width:100%;padding:8px 12px;background:transparent;border:none;border-radius:var(--radius-sm);color:var(--text);cursor:pointer;font-size:var(--text-xs);pointer-events:auto;">
              <span>Supernova Ping</span>
              <span style="font-size:10px;color:var(--text-muted);">FLASH</span>
            </button>
            <button type="button" role="menuitem" class="imm-fx-option" id="imm-fx-cycle-btn" style="display:flex;justify-content:space-between;align-items:center;width:100%;padding:8px 12px;background:transparent;border:none;border-radius:var(--radius-sm);color:var(--text);cursor:pointer;font-size:var(--text-xs);pointer-events:auto;">
              <span>Ciclo Cognitivo</span>
              <span style="font-size:10px;color:var(--text-muted);">SEQ</span>
            </button>
          </div>
        </div>
        ` : ""
        }

        <div class="immersion-grid ${zenMode ? "zen-mode" : ""}" style="position:relative;z-index:2;">
          <!-- SLOT TL: CODE / DIFF -->
          <article id="imm-slot-tl" class="panel immersion-slot slot-tl ${zenMode || hiddenSlots.has("tl") ? "hidden" : ""}">
            <header class="panel-head">
              <div style="display:flex;align-items:center;gap:8px;">
                <span class="dot-live" style="background:var(--accent);"></span>
                <span class="kicker" style="color:var(--accent);">CODE // backend/core/event_bus.py</span>
              </div>
              <button type="button" data-hide-slot="tl" class="btn btn-sm btn-ghost">Ocultar</button>
            </header>
            <div class="code-box">class Event(BaseModel):
  id: str
<span style="color:var(--state-listening);">+ correlation_id: str</span>
<span style="color:var(--state-listening);">+ schema_version: Literal["v2"] = "v2"</span></div>
            <footer class="module-toolbar">
              <span class="mono" style="font-size:10px;color:var(--text-muted);">/home/borges/dev/oros</span>
              <button type="button" id="imm-apply-diff" class="btn btn-sm ${diffApplied ? "btn-ghost" : "btn-primary"}">${diffApplied ? "Aplicado ✓" : "Aplicar Diff"}</button>
            </footer>
          </article>

          <!-- CENTER: ORBE LUMINOSO -->
          <section class="immersion-center" aria-label="Orbe central do O.R.O.S." style="align-self:stretch;height:100%;min-height:0;justify-content:center;">
            <div class="chip-row">
              <span id="imm-state-badge" class="badge" style="font-size:var(--text-2xs);padding:2px 8px;">${LIFE_STATE_LABELS[curLife] || curLife.toUpperCase()}</span>
              <span id="imm-state-hud" class="mono" style="font-size:var(--text-2xs);color:var(--text-soft);">${esc(meta.hud)}</span>
              <span id="imm-tele-hud" class="mono" style="font-size:var(--text-2xs);color:var(--text-muted);">· ORBE · 16 FILAMENTOS</span>
              <span id="imm-voice-feedback" class="badge badge-danger hidden" role="status"></span>
            </div>

            <div id="imm-core-frame" class="immersion-core-frame" title="Clique no orbe para alternar captura de voz (Alt+V)">
              <svg id="imm-core-svg" style="width:100%;height:100%;position:relative;z-index:2;" role="img" aria-label="Orbe luminoso do O.R.O.S."></svg>
            </div>

            <p class="mono" style="margin:28px 0 0;font-size:var(--text-2xs);color:var(--text-muted);">
              [ARRASTAR] Interagir com os filamentos · [CLIQUE] Escuta por voz
            </p>
          </section>

          <!-- SLOT TR: TERMINAL / PYTEST -->
          <article id="imm-slot-tr" class="panel immersion-slot slot-tr ${zenMode || hiddenSlots.has("tr") ? "hidden" : ""}">
            <header class="panel-head">
              <div style="display:flex;align-items:center;gap:8px;">
                <span class="dot-live" style="background:var(--state-success);"></span>
                <span class="kicker" style="color:var(--state-success);">TERMINAL // pytest</span>
              </div>
              <button type="button" data-hide-slot="tr" class="btn btn-sm btn-ghost">Ocultar</button>
            </header>
            <div class="code-box">$ .venv/bin/pytest tests/unit/test_fnd_event_bus.py
<span style="color:var(--state-success);">✓ test_correlation_id_propagates PASSED</span>
<span style="color:var(--state-success);">✓ test_protocol_boundary_clean PASSED</span></div>
            <footer class="module-toolbar">
              <span class="mono" style="font-size:10px;color:var(--text-muted);">Exit code 0 · 0.19s</span>
              <span class="badge badge-success">VERIFICADO</span>
            </footer>
          </article>

          <!-- SLOT BL: VAULT NOTE -->
          <article id="imm-slot-bl" class="panel immersion-slot slot-bl ${zenMode || hiddenSlots.has("bl") ? "hidden" : ""}">
            <header class="panel-head">
              <div style="display:flex;align-items:center;gap:8px;">
                <span class="dot-live" style="background:var(--state-warning);"></span>
                <span class="kicker" style="color:var(--state-warning);">VAULT // Etapa-1-Arquitetura.md</span>
              </div>
              <button type="button" data-hide-slot="bl" class="btn btn-sm btn-ghost">Ocultar</button>
            </header>
            <p style="margin:0;font-size:var(--text-xs);color:var(--text-soft);">
              backend/core/ mantém zero acoplamento direto a sqlite3. Nenhuma Task é concluída sem Evidence registrada.
            </p>
            <footer class="module-toolbar">
              <span class="mono" style="font-size:10px;color:var(--text-muted);">/home/borges/minha-mente</span>
              <button type="button" id="imm-open-dock" class="btn btn-sm btn-primary">Editar no Dock</button>
            </footer>
          </article>

          <!-- SLOT BR: LIVE VOICE TRANSCRIPT -->
          <article id="imm-slot-br" class="panel immersion-slot slot-br ${zenMode || hiddenSlots.has("br") ? "hidden" : ""}">
            <header class="panel-head">
              <div style="display:flex;align-items:center;gap:8px;">
                <span class="dot-live" style="background:var(--state-speaking);"></span>
                <span class="kicker" style="color:var(--state-speaking);">VOZ // TRANSCRIÇÃO</span>
              </div>
              <button type="button" data-hide-slot="br" class="btn btn-sm btn-ghost">Ocultar</button>
            </header>
            <div style="display:flex;flex-direction:column;gap:6px;font-size:var(--text-xs);">
              <p style="margin:0;color:var(--text-soft);"><strong>Senhor:</strong> <span id="imm-user-line">${esc(lastUserLine)}</span></p>
              <p style="margin:0;font-size:var(--text-xs);"><strong style="color:var(--accent);">O.R.O.S.:</strong> <span id="imm-oros-line">${esc(lastOrosLine)}</span></p>
            </div>
            <footer class="module-toolbar">
              <span class="mono" style="font-size:10px;color:var(--text-muted);">${remoteVoice ? `Conversa ${remoteStatus?.conversationId || "nova"}` : "Sessão Realtime #042"}</span>
              <span class="badge">VOZ + TEXTO</span>
            </footer>
          </article>
        </div>

        <!-- MULTIMODAL PROMPT BAR -->
        <form id="imm-prompt-form" class="prompt-dock">
          <button type="button" id="imm-mic-btn" class="icon-btn" title="${isListening ? "Parar de ouvir" : "Iniciar captura de voz"}" aria-label="${isListening ? "Parar de ouvir" : "Iniciar captura de voz"}" aria-pressed="${isListening ? "true" : "false"}" style="${isListening ? "border-color:var(--accent);color:var(--accent);" : ""}">
            <span class="material-symbols-outlined" aria-hidden="true">${isListening ? "graphic_eq" : "mic"}</span>
          </button>
          ${remoteVoice ? `<button type="button" id="imm-remote-end-btn" class="btn btn-sm btn-ghost" ${remoteStatus?.sessionId ? "" : "disabled"}>Encerrar conversa</button>` : `
          <button type="button" id="imm-voice-pause-btn" class="btn btn-sm btn-ghost" ${rtStatus?.active ? "" : "disabled"}>${rtStatus?.paused ? "Retomar" : "Pausar"}</button>
          <button type="button" id="imm-voice-interrupt-btn" class="btn btn-sm btn-ghost" ${rtStatus?.active ? "" : "disabled"}>Interromper</button>`}
          <input id="imm-prompt-input" class="cmd-input" placeholder="Fale ou digite para o O.R.O.S. atualizar os quadrantes ao redor do Núcleo...">
          <button type="submit" class="btn btn-primary btn-sm">Enviar</button>
        </form>
      </div>
    `;

    SLOT_KEYS.forEach((key) => {
      const slot = container.querySelector(`#imm-slot-${key}`);
      if (slot) slotResizeObserver?.observe(slot);
    });
    if (remoteVoice) syncRemoteButton(remoteStatus);
    else syncVoiceButton(rtStatus, Boolean(rtVoice?.sessionPending));
    const stageEl = container.querySelector("#imm-stage-root");
    const fxDropdown = container.querySelector("#imm-fx-dropdown");
    const fxButton = container.querySelector("#imm-fx-menu-btn");
    if (stageEl && fxDropdown && fxButton) {
      const stageRect = stageEl.getBoundingClientRect();
      const buttonRect = fxButton.getBoundingClientRect();
      const scale = getUiScale();
      fxDropdown.style.top = `${(buttonRect.bottom - stageRect.top + 6) / scale}px`;
      fxDropdown.style.right = `${Math.max(8, stageRect.right - buttonRect.right) / scale}px`;
    }

    const coreSvg = container.querySelector("#imm-core-svg");
    if (coreCtrl && coreCanvas && coreSvg) {
      coreSvg.style.display = "none";
      coreSvg.parentNode?.insertBefore(coreCanvas, coreSvg.nextSibling);
      coreCtrl.resize?.();
    } else if (coreSvg) {
      coreCtrl = mountOrosCore(coreSvg, {
        initialState: curLife,
        preset: s.prefs.corePreset,
        // The Dashboard uses a 276px frame and a canvas 150% as large.
        densityReferenceSize: 276 * 1.5,
        onClick: () => remoteVoice ? remoteVoice.toggle() : window.orosTestApp?.rtVoice?.toggleSession?.(),
      });
      coreCanvas = coreSvg.nextElementSibling?.classList.contains("oros-core-canvas")
        ? coreSvg.nextElementSibling
        : null;
    }

    immFxCtrl?.destroy();
    immFxCtrl = mountImmersionFx({
      stageEl: container.querySelector("#imm-stage-root"),
      canvasEl: container.querySelector("#imm-fx-canvas"),
      haloEl: null,
      store,
      lifeState,
    });

    container.querySelector("#imm-toggle-zen")?.addEventListener("click", () => {
      zenMode = !zenMode;
      draw();
      animateElementPop(container.querySelector("#imm-core-frame"), store);
    });

    container.querySelector("#imm-show-all")?.addEventListener("click", () => {
      zenMode = false;
      hiddenSlots.clear();
      draw();
      SLOT_KEYS.forEach((k) => animateSlotReveal(container.querySelector(`#imm-slot-${k}`), k));
    });

    container.querySelectorAll("[data-hide-slot]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-hide-slot");
        const slotEl = container.querySelector(`#imm-slot-${key}`);
        if (slotEl && !isMotionDisabled(store) && typeof slotEl.animate === "function") {
          const anim = slotEl.animate(
            [
              { opacity: 1, transform: "none" },
              { opacity: 0, transform: SLOT_OFFSET[key] || "scale(0.94)" },
            ],
            { duration: 180, easing: "cubic-bezier(0.3, 0, 1, 1)", fill: "forwards" }
          );
          anim.onfinish = () => {
            hiddenSlots.add(key);
            draw();
          };
          return;
        }
        hiddenSlots.add(key);
        draw();
      });
    });

    container.querySelector("#imm-apply-diff")?.addEventListener("click", () => {
      diffApplied = true;
      coreCtrl?.burst(0.9);
      immFxCtrl?.pulseBurst();
      lifeState.set("executing", { source: "PROJECTS", reason: "Aplicando diff em event_bus.py", durationMs: 1100 });
      store.emitEvent("PROJECTS", "patch.applied", { file: "backend/core/event_bus.py" }, 8.4);
      shell.notifyUser({
        title: "Diff aplicado",
        detail: "event_bus.py atualizado na sessão de teste, Senhor.",
        module: "Immersion",
        statusLabel: "Concluído",
        level: "success",
      });
      draw();
    });

    container.querySelector("#imm-open-dock")?.addEventListener("click", () => shell.openVaultDock("etapa-1-arquitetura"));
    container.querySelector("#imm-mic-btn")?.addEventListener("click", () => {
      if (remoteVoice) { remoteVoice.toggle(); return; }
      const rt = window.orosTestApp?.rtVoice;
      if (rt?.getStatus?.()?.paused) rt.pause?.();
      else rt?.toggleSession?.();
    });
    container.querySelector("#imm-voice-pause-btn")?.addEventListener("click", () => window.orosTestApp?.rtVoice?.pause?.());
    container.querySelector("#imm-voice-interrupt-btn")?.addEventListener("click", () => window.orosTestApp?.rtVoice?.interrupt?.());
    container.querySelector("#imm-remote-end-btn")?.addEventListener("click", () => { void remoteVoice?.end(); });

    const promptInp = container.querySelector("#imm-prompt-input");
    promptInp?.addEventListener("focus", () => lifeState.pulseAttention("Foco no prompt da Câmara"));

    container.querySelector("#imm-prompt-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const text = (promptInp.value || "").trim();
      if (!text) return;
      promptInp.value = "";
      lastUserLine = text;
      lastOrosLine = "Processando sua solicitação…";
      lifeState.set("thinking", { source: "ORCHESTRATOR", reason: `Processando "${text}"` });
      coreCtrl?.burst(0.8);
      immFxCtrl?.pulseBurst();
      draw();
      try {
        const res = await apiPost("/api/chat", { message: text, origin: "immersion" });
        lastOrosLine = res?.answer || "Não recebi resposta do orquestrador, Senhor.";
        if (res?.presentation) window.dispatchEvent(new CustomEvent("oros:display", { detail: res.presentation }));
        if (Array.isArray(res?.pending_approvals) && res.pending_approvals.length) {
          shell?.notifyUser?.({
            title: "Aprovação Guardian pendente",
            detail: "Aprove ou rejeite a ação no módulo Tasks.",
            module: "Tasks",
            statusLabel: "Aguardando",
            level: "warning",
          });
        }
      } catch (err) {
        lastOrosLine = `Não consegui falar com o backend, Senhor (${String(err?.message || err).slice(0, 120)}). Nada foi processado.`;
      }
      summonSlotsForReply(text, lastOrosLine);
      lifeState.set("communicating", { source: "VOICE", reason: "Resposta vocal", durationMs: 1400 });
      draw();
      const lineEl = container.querySelector("#imm-oros-line");
      if (lineEl) {
        stopOrosFx?.();
        stopOrosFx = typewriteOnce(lineEl, lastOrosLine, { store, speedMs: 22 });
      }
    });

    resolveSlotCollisions();
  }

  draw();

  function syncRemoteButton(status) {
    const button = container.querySelector("#imm-mic-btn");
    if (!button) return;
    const recording = status?.phase === "recording";
    const busy = !["idle", "recording"].includes(status?.phase);
    button.disabled = busy;
    button.setAttribute("aria-pressed", String(recording));
    button.setAttribute("aria-label", recording ? "Enviar fala" : "Falar deste dispositivo");
    button.title = recording ? "Enviar fala" : "Falar deste dispositivo";
    button.querySelector(".material-symbols-outlined").textContent = recording ? "stop" : "mic";
    button.style.borderColor = recording ? "var(--accent)" : "";
    button.style.color = recording ? "var(--accent)" : "";
    const endButton = container.querySelector("#imm-remote-end-btn");
    if (endButton) endButton.disabled = !status?.sessionId;
  }

  const unsubRemoteVoice = remoteVoice?.subscribe((ev) => {
    if (ev.type === "status") {
      syncRemoteButton(ev.status);
      if (ev.status?.phase === "recording") container.querySelector("#imm-voice-feedback")?.classList.add("hidden");
      else coreCtrl?.setAudioLevel?.(0);
      return;
    }
    if (ev.type === "audio_level") { coreCtrl?.setAudioLevel?.(ev.level); return; }
    if (ev.type === "session") { draw(); return; }
    if (ev.type === "reply") {
      lastUserLine = ev.transcript || "";
      lastOrosLine = ev.answer || "";
      summonSlotsForReply(lastUserLine, lastOrosLine);
      draw();
      return;
    }
    if (ev.type === "error") {
      const feedback = container.querySelector("#imm-voice-feedback");
      if (feedback) { feedback.textContent = ev.message; feedback.classList.remove("hidden"); }
    }
  });

  let voiceReplyPending = false;
  function finishVoiceReply() {
    const answer = voiceReplyDraft.trim();
    if (!voiceReplyPending || !answer) return;
    voiceReplyPending = false;
    lastOrosLine = answer;
    summonSlotsForReply(lastUserLine, answer);
    draw();
  }

  const unsubRtVoice = remoteVoice ? null : window.orosTestApp?.rtVoice?.subscribe?.((ev) => {
    if (ev?.type === "status") {
      syncVoiceButton(ev.status, Boolean(window.orosTestApp?.rtVoice?.sessionPending));
      if (ev.status?.active) container.querySelector("#imm-voice-feedback")?.classList.add("hidden");
      if (!ev.status?.active || ev.status?.paused) coreCtrl?.setAudioLevel?.(0);
      if (ev.status?.active && !ev.status?.paused && ev.status?.state === "listening") finishVoiceReply();
      return;
    }
    if (ev?.type === "state") {
      if (!["listening", "recognizing"].includes(ev.state)) coreCtrl?.setAudioLevel?.(0);
      if (ev.state === "listening") finishVoiceReply();
      return;
    }
    if (ev?.type === "audio_level") {
      coreCtrl?.setAudioLevel?.(ev.level);
      return;
    }
    if (ev?.type === "session_pending") {
      syncVoiceButton(window.orosTestApp?.rtVoice?.getStatus?.(), ev.pending);
      return;
    }
    if (ev?.type === "error") {
      const feedback = container.querySelector("#imm-voice-feedback");
      if (feedback) {
        feedback.textContent = ev.message || "Falha na captura de voz.";
        feedback.classList.remove("hidden");
      }
      if (voiceReplyPending) {
        voiceReplyPending = false;
        lastOrosLine = ev.message || "O.R.O.S. não conseguiu processar a resposta de voz.";
        const answerLine = container.querySelector("#imm-oros-line");
        if (answerLine) answerLine.textContent = lastOrosLine;
      }
      return;
    }
    if (ev?.type === "asr_partial" && ev.text) {
      lastUserLine = ev.text;
      if (!voiceReplyPending) {
        voiceReplyDraft = "";
        voiceReplyPending = true;
        lastOrosLine = "Processando sua fala…";
      }
      const line = container.querySelector("#imm-user-line");
      const answerLine = container.querySelector("#imm-oros-line");
      if (answerLine) answerLine.textContent = lastOrosLine;
      if (line) {
        line.textContent = ev.text;
      } else {
        hiddenSlots.delete("br");
        draw();
      }
      return;
    }
    if (ev?.type === "asr_final" && ev.text) {
      lastUserLine = ev.text;
      voiceReplyDraft = "";
      voiceReplyPending = true;
      lastOrosLine = "Processando sua solicitação…";
      hiddenSlots.delete("br");
      draw();
      return;
    }
    if (ev?.type === "approval_required") {
      const feedback = container.querySelector("#imm-voice-feedback");
      const names = (ev.approvals || []).map((a) => a.title || a.action || a.task_id).filter(Boolean).slice(0, 2).join(", ");
      if (feedback) {
        feedback.textContent = names ? `Aprovação pendente em Tasks: ${names}` : (ev.message || "Aprovação pendente em Tasks.");
        feedback.classList.remove("hidden");
      }
      shell?.notifyUser?.({
        title: "Aprovação pendente",
        detail: names || "Confirme a tarefa solicitada por voz no módulo Tasks.",
        module: "Tasks",
        level: "warning",
      });
      return;
    }
    if (ev?.type === "llm_chunk") {
      if (ev.delta) voiceReplyDraft += ev.delta;
      const line = container.querySelector("#imm-oros-line");
      if (line && voiceReplyDraft) line.textContent = voiceReplyDraft;
      if (ev.done) finishVoiceReply();
    }
  });

  let lastGlobalWakeState = null;
  const unsubGlobalWake = window.orosTestApp?.globalWake?.subscribe?.((status, wakeState, realtimeActive) => {
    if (realtimeActive) {
      lastGlobalWakeState = null;
      return;
    }
    if (wakeState !== lastGlobalWakeState) {
      lastGlobalWakeState = wakeState;
      if (wakeState === "hearing" || wakeState === "activated") coreCtrl?.burst?.(0.65);
    }
    coreCtrl?.setAudioLevel?.(wakeState === "hearing" ? Number(status.audio_level) || 0 : 0);
    coreCtrl?.setSpeechLevel?.(
      wakeState === "speaking" ? Number(status.audio_level) || 0 : 0,
      wakeState === "speaking" ? Number(status.pitch_hz) || 0 : 0,
    );
    const heard = String(status.last_heard || "").trim();
    const reply = String(status.last_reply || "").trim();
    if (heard && heard !== lastGlobalHeard) {
      lastGlobalHeard = heard;
      lastUserLine = heard;
      const line = container.querySelector("#imm-user-line");
      if (line) line.textContent = heard;
    }
    if (reply && reply !== lastGlobalReply) {
      lastGlobalReply = reply;
      lastOrosLine = reply;
      const line = container.querySelector("#imm-oros-line");
      if (line) line.textContent = reply;
    }
  });

  unsubLife = lifeState.subscribe((nextState, meta) => {
    coreCtrl?.setState(nextState);
    const hud = container.querySelector("#imm-state-hud");
    const badge = container.querySelector("#imm-state-badge");
    if (hud) {
      hud.style.color = "var(--text-soft)";
      stopHudFx?.();
      stopHudFx = scrambleReveal(hud, meta.hud, { store, durationMs: 220 });
    }
    if (badge) {
      badge.textContent = LIFE_STATE_LABELS[nextState] || nextState.toUpperCase();
      badge.style.background = meta.color ? `color-mix(in oklch, ${meta.color} 15%, transparent)` : "var(--surface)";
      badge.style.color = meta.color || "var(--text-soft)";
      badge.style.border = meta.color ? `1px solid ${meta.color}` : "1px solid var(--border)";
    }
  });

  unsubStore = store.subscribe((state, topic) => {
    if (topic === "prefs") {
      coreCtrl?.setPreset(state.prefs.corePreset);
      coreCtrl?.refreshColors();
      coreCtrl?.syncMotion?.();
      immFxCtrl?.setMode(state.prefs.immersionFx || "holodeck-halo");
      immFxCtrl?.refresh();
    }
  });

  // Event delegation para o dropdown, pois draw() recria seus controles.
  const fxMenuClickHandler = (e) => {
    if (e.target?.closest("#imm-fx-menu-btn")) {
      e.stopPropagation();
      immFxMenuOpen = !immFxMenuOpen;
      draw();
      return;
    }

    const option = e.target?.closest("[data-pick-imm-fx-menu]");
    if (option) {
      e.stopPropagation();
      const modeId = option.getAttribute("data-pick-imm-fx-menu");
      store.updatePrefs({ immersionFx: modeId });
      immFxCtrl?.setMode(modeId);
      immFxMenuOpen = false;
      draw();
      immFxCtrl?.pulseBurst();
      shell.notifyUser({
        title: "Efeito de Imersão",
        detail: `Modo: ${IMMERSION_FX_MODES.find((m) => m.id === modeId)?.name || modeId}`,
        module: "Immersion",
        statusLabel: "FX",
        level: "info",
      });
      return;
    }

    if (e.target?.closest("#imm-fx-supernova-btn")) {
      e.stopPropagation();
      coreCtrl?.burst(1.25);
      immFxCtrl?.pulseBurst();
      lifeState.pulseAttention("Supernova Ping na Câmara");
      immFxMenuOpen = false;
      draw();
      shell.notifyUser({
        title: "Supernova Ping",
        detail: "Onda de choque emitida do Núcleo.",
        module: "Immersion",
        statusLabel: "FX",
        level: "info",
      });
      return;
    }

    if (e.target?.closest("#imm-fx-cycle-btn")) {
      e.stopPropagation();
      clearCycleTimers();
      const seq = [
        { delay: 0, st: "listening", reason: "Ciclo: escuta ativa" },
        { delay: 1100, st: "thinking", reason: "Ciclo: raciocínio neural" },
        { delay: 2200, st: "executing", reason: "Ciclo: orquestrando ferramentas" },
        { delay: 3300, st: "communicating", reason: "Ciclo: síntese vocal Piper" },
        { delay: 4600, st: "idle", reason: "Ciclo concluído" },
      ];
      seq.forEach((step) => {
        cycleTimers.push(
          setTimeout(() => {
            lifeState.set(step.st, { source: "IMMERSION", reason: step.reason });
            if (step.st === "thinking" || step.st === "communicating") {
              coreCtrl?.burst(0.75);
              immFxCtrl?.pulseBurst();
            }
          }, step.delay)
        );
      });
      immFxMenuOpen = false;
      draw();
      shell.notifyUser({
        title: "Ciclo Cognitivo",
        detail: "Sequência de estados iniciada.",
        module: "Immersion",
        statusLabel: "FX",
        level: "info",
      });
      return;
    }

    // Fecha o menu ao clicar fora
    if (!immFxMenuOpen) return;
    const dropdown = container.querySelector("#imm-fx-dropdown");
    const btn = container.querySelector("#imm-fx-menu-btn");
    if (dropdown && !dropdown.contains(e.target) && e.target !== btn) {
      immFxMenuOpen = false;
      draw();
    }
  };
  document.addEventListener("click", fxMenuClickHandler);
  container.addEventListener("pointermove", scheduleSlotCollisionResolution);
  window.addEventListener("resize", scheduleSlotCollisionResolution);

  return () => {
    unsubGlobalWake?.();
    clearCycleTimers();
    if (collisionFrame !== null) cancelAnimationFrame(collisionFrame);
    container.removeEventListener("pointermove", scheduleSlotCollisionResolution);
    window.removeEventListener("resize", scheduleSlotCollisionResolution);
    document.removeEventListener("click", fxMenuClickHandler);
    slotResizeObserver?.disconnect();
    delete document.documentElement.dataset.immersionZen;
    stopOrosFx?.();
    stopHudFx?.();
    immFxCtrl?.destroy();
    coreCtrl?.destroy();
    unsubLife?.();
    unsubStore?.();
    unsubRtVoice?.();
    unsubRemoteVoice?.();
  };
}
