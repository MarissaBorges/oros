/* Module 02: Immersion Workspace (Núcleo oficial nucleo_orbital_oros + 4 Quadrantes + Modo Zen + Life State) */

import { mountOrosCore } from "../core-engine.js";
import { LIFE_STATES } from "../life-state.js";
import { scrambleReveal, typewriteOnce } from "../text-fx.js";

export function render(container, { store, lifeState, shell, esc }) {
  let coreCtrl = null;
  let unsubLife = null;
  let unsubStore = null;
  let zenMode = false;
  const hiddenSlots = new Set();
  let lastUserLine = "Valide os contratos da Etapa 1 e mantenha o áudio em PipeWire.";
  let lastOrosLine = "Contratos verificados, Senhor. 14 testes unitários passaram e a nota do Vault está pronta no quadrante.";
  let diffApplied = false;
  let voiceTimer = null;
  let stopOrosFx = null;
  let stopHudFx = null;

  function draw() {
    const s = store.state;
    const curLife = lifeState.getState();
    const meta = LIFE_STATES[curLife] || LIFE_STATES.idle;
    const isListening = curLife === "listening";

    container.innerHTML = `
      <div class="immersion-stage">
        <div class="module-toolbar">
          <div class="chip-row">
            <span class="badge badge-accent">VOZ FULL-DUPLEX · PIPEWIRE</span>
            <span class="badge">FASTER-WHISPER + PIPER (${esc(s.prefs.voiceProfile)})</span>
          </div>
          <div class="chip-row">
            <button type="button" id="imm-show-all" class="btn btn-sm">Exibir 4 Quadrantes</button>
            <button type="button" id="imm-toggle-zen" class="btn btn-sm ${zenMode ? "btn-primary" : ""}">
              <span class="material-symbols-outlined" aria-hidden="true">${zenMode ? "close_fullscreen" : "open_in_full"}</span>
              <span>${zenMode ? "Sair do Modo Zen" : "Modo Zen (Imersão Pura)"}</span>
            </button>
          </div>
        </div>

        <div class="immersion-grid ${zenMode ? "zen-mode" : ""}">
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

          <!-- CENTER: NÚCLEO OFICIAL nucleo_orbital_oros -->
          <section class="immersion-center" aria-label="Núcleo central do O.R.O.S.">
            <div class="chip-row">
              <span id="imm-state-hud" class="mono" style="font-size:var(--text-2xs);color:${meta.color || "var(--accent)"};">${esc(meta.hud)}</span>
              <span id="imm-tele-hud" class="mono" style="font-size:var(--text-2xs);color:var(--text-muted);">· 14/48 · 34.2% · 14.8 Hz</span>
            </div>

            <div id="imm-core-frame" class="immersion-core-frame" title="Clique no Núcleo para alternar captura de voz (Alt+V) · Arraste para girar 3D">
              <svg id="imm-core-svg" style="width:100%;height:100%;" role="img" aria-label="Núcleo sináptico-orbital centralizado"></svg>
            </div>

            <p class="mono" style="margin:0;font-size:var(--text-2xs);color:var(--text-muted);">
              [ARRASTAR] Rotacionar 3D · [CLIQUE] Ping &amp; Escuta por Voz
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
              <p style="margin:0;color:var(--text-soft);"><strong>Senhor:</strong> ${esc(lastUserLine)}</p>
              <p style="margin:0;font-size:var(--text-xs);"><strong style="color:var(--accent);">O.R.O.S.:</strong> <span id="imm-oros-line">${esc(lastOrosLine)}</span></p>
            </div>
            <footer class="module-toolbar">
              <span class="mono" style="font-size:10px;color:var(--text-muted);">Sessão Realtime #042</span>
              <span class="badge">VOZ + TEXTO</span>
            </footer>
          </article>
        </div>

        <!-- MULTIMODAL PROMPT BAR -->
        <form id="imm-prompt-form" class="prompt-dock">
          <button type="button" id="imm-mic-btn" class="icon-btn" title="${isListening ? "Encerrar captura" : "Falar com o O.R.O.S."}" style="${isListening ? "border-color:var(--state-listening);color:var(--state-listening);" : ""}">
            <span class="material-symbols-outlined" aria-hidden="true">${isListening ? "graphic_eq" : "mic"}</span>
          </button>
          <input id="imm-prompt-input" class="cmd-input" placeholder="Fale ou digite para o O.R.O.S. atualizar os quadrantes ao redor do Núcleo...">
          <button type="submit" class="btn btn-primary btn-sm">Enviar</button>
        </form>
      </div>
    `;

    coreCtrl?.destroy();
    coreCtrl = mountOrosCore(container.querySelector("#imm-core-svg"), {
      initialState: curLife,
      preset: s.prefs.corePreset,
      onTelemetry: ({ synapses, alignment, freq }) => {
        const th = container.querySelector("#imm-tele-hud");
        if (th) th.textContent = `· ${String(synapses).padStart(2, "0")}/48 · ${alignment}% · ${freq} Hz`;
      },
      onClick: () => runVoiceCycle(),
    });

    container.querySelector("#imm-toggle-zen")?.addEventListener("click", () => {
      zenMode = !zenMode;
      draw();
    });

    container.querySelector("#imm-show-all")?.addEventListener("click", () => {
      zenMode = false;
      hiddenSlots.clear();
      draw();
    });

    container.querySelectorAll("[data-hide-slot]").forEach((btn) => {
      btn.addEventListener("click", () => {
        hiddenSlots.add(btn.getAttribute("data-hide-slot"));
        draw();
      });
    });

    container.querySelector("#imm-apply-diff")?.addEventListener("click", () => {
      diffApplied = true;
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
    container.querySelector("#imm-mic-btn")?.addEventListener("click", () => runVoiceCycle());

    const promptInp = container.querySelector("#imm-prompt-input");
    promptInp?.addEventListener("focus", () => lifeState.pulseAttention("Foco no prompt da Câmara"));

    container.querySelector("#imm-prompt-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const text = (promptInp.value || "").trim();
      if (!text) return;
      promptInp.value = "";
      lastUserLine = text;
      lifeState.set("thinking", { source: "ORCHESTRATOR", reason: `Processando "${text}"` });
      clearTimeout(voiceTimer);
      voiceTimer = setTimeout(() => {
        lastOrosLine = `Compreendido, Senhor. Artefatos sincronizados para "${text}" sem sair da câmara.`;
        lifeState.set("communicating", { source: "VOICE", reason: "Resposta vocal", durationMs: 1400 });
        draw();
        const lineEl = container.querySelector("#imm-oros-line");
        if (lineEl) {
          stopOrosFx?.();
          stopOrosFx = typewriteOnce(lineEl, lastOrosLine, { store, speedMs: 22 });
        }
      }, 650);
    });
  }

  function runVoiceCycle() {
    clearTimeout(voiceTimer);
    if (lifeState.getState() === "listening") {
      lifeState.set("thinking", { source: "VOICE", reason: "Transcrevendo entrada VAD" });
      voiceTimer = setTimeout(() => {
        lastUserLine = "OROS, confirmar prontidão da GPU e aprovações.";
        lastOrosLine = "GTX 1650 estável em 2.6 GB VRAM, Senhor. Há 2 aprovações Guardian aguardando.";
        lifeState.set("communicating", { source: "VOICE", reason: "Síntese Piper PT-BR", durationMs: 1600 });
        draw();
        const lineEl = container.querySelector("#imm-oros-line");
        if (lineEl) {
          stopOrosFx?.();
          stopOrosFx = typewriteOnce(lineEl, lastOrosLine, { store, speedMs: 22 });
        }
      }, 850);
      return;
    }
    lifeState.set("listening", { source: "VOICE", reason: "Escuta ativa na Câmara" });
    draw();
  }

  draw();

  unsubLife = lifeState.subscribe((nextState, meta) => {
    coreCtrl?.setState(nextState);
    const hud = container.querySelector("#imm-state-hud");
    if (hud) {
      hud.style.color = meta.color || "var(--accent)";
      stopHudFx?.();
      stopHudFx = scrambleReveal(hud, meta.hud, { store, durationMs: 220 });
    }
  });

  unsubStore = store.subscribe((state, topic) => {
    if (topic === "prefs") {
      coreCtrl?.setPreset(state.prefs.corePreset);
      coreCtrl?.refreshColors();
      coreCtrl?.syncMotion?.();
    }
  });

  return () => {
    clearTimeout(voiceTimer);
    stopOrosFx?.();
    stopHudFx?.();
    coreCtrl?.destroy();
    unsubLife?.();
    unsubStore?.();
  };
}
