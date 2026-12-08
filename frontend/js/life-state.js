/* O.R.O.S. Life State Engine : 9 Estados Orgânicos Reais (nunca acionados manualmente no header) */

export const LIFE_STATES = {
  idle: {
    id: "idle",
    label: "Repouso",
    hud: "ESTADO // REPOUSO_ESTÁVEL",
    color: null,
    showPill: false,
  },
  attention: {
    id: "attention",
    label: "Atenção",
    hud: "ESTADO // ATENÇÃO_OPERADOR",
    color: null,
    showPill: true,
  },
  listening: {
    id: "listening",
    label: "Ouvindo",
    hud: "ESTADO // CAPTANDO_ENTRADA",
    color: "#00ffaa",
    showPill: true,
  },
  thinking: {
    id: "thinking",
    label: "Pensando",
    hud: "ESTADO // SÍNTESE_ORQUESTRADOR",
    color: "#ffaa00",
    showPill: true,
  },
  executing: {
    id: "executing",
    label: "Executando",
    hud: "ESTADO // EXECUTANDO_FLUXO",
    color: "#38bdf8",
    showPill: true,
  },
  communicating: {
    id: "communicating",
    label: "Comunicando",
    hud: "ESTADO // MODULAÇÃO_VOCAL",
    color: "#b84dff",
    showPill: true,
  },
  alert: {
    id: "alert",
    label: "Alerta",
    hud: "ESTADO // ALERTA_GUARDIAN",
    color: "#ffaa00",
    showPill: true,
  },
  error: {
    id: "error",
    label: "Erro",
    hud: "ESTADO // BLOQUEIO_SEGURANÇA",
    color: "#ff4d6d",
    showPill: true,
  },
  offline: {
    id: "offline",
    label: "Offline",
    hud: "ESTADO // DESCONECTADO",
    color: "#64748b",
    showPill: true,
  },
};

class SubtleTonePlayer {
  constructor() {
    this.ctx = null;
  }
  play(stateId, enabled) {
    if (!enabled || typeof window === "undefined") return;
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    try {
      if (!this.ctx) this.ctx = new Ctx();
      if (this.ctx.state === "suspended") this.ctx.resume().catch(() => {});
      const map = {
        attention: [520, 620],
        listening: [420, 680],
        thinking: [540, 720],
        executing: [480, 640],
        communicating: [560, 740],
        alert: [440, 340],
        error: [320, 210],
        offline: [260, 180],
      };
      const pair = map[stateId];
      if (!pair) return;
      const now = this.ctx.currentTime;
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(pair[0], now);
      osc.frequency.exponentialRampToValueAtTime(pair[1], now + 0.11);
      gain.gain.setValueAtTime(0.032, now);
      gain.gain.exponentialRampToValueAtTime(0.0008, now + 0.13);
      osc.connect(gain);
      gain.connect(this.ctx.destination);
      osc.start(now);
      osc.stop(now + 0.14);
    } catch {
      // Ignore audio policy block
    }
  }
}

export class OrosLifeStateEngine {
  constructor(store) {
    this.store = store;
    this.listeners = new Set();
    this.revertTimer = null;
    this.offlineLocked = false;
    this.tone = new SubtleTonePlayer();
    this._applyDom("idle");
  }

  _applyDom(stateId) {
    if (typeof document !== "undefined" && document.documentElement) {
      document.documentElement.setAttribute("data-life-state", stateId);
    }
  }

  getState() {
    return this.store.state.lifeState || "idle";
  }

  getMeta() {
    return LIFE_STATES[this.getState()] || LIFE_STATES.idle;
  }

  subscribe(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  setOffline(isOffline, reason = "Modo offline ativado") {
    clearTimeout(this.revertTimer);
    this.offlineLocked = Boolean(isOffline);
    const next = this.offlineLocked ? "offline" : "idle";
    this.set(next, { source: "SYSTEM", reason });
  }

  set(nextState, opts = {}) {
    if (!LIFE_STATES[nextState]) return;
    if (this.offlineLocked && nextState !== "offline") return;

    clearTimeout(this.revertTimer);
    const prev = this.store.state.lifeState;
    this.store.state.lifeState = nextState;
    this._applyDom(nextState);

    if (prev !== nextState && nextState !== "idle") {
      this.tone.play(nextState, Boolean(this.store.state.prefs.soundFeedback));
      if (!opts.silentEvent) {
        this.store.emitEvent(
          opts.source || "CORE",
          `organism.${nextState}`,
          { reason: opts.reason || nextState },
          opts.latencyMs || 1.4
        );
      }
    }

    this.store.notify("lifeState");
    this.listeners.forEach((fn) => {
      try {
        fn(nextState, LIFE_STATES[nextState], opts);
      } catch (err) {
        console.error("[OrosLifeStateEngine listener error]", err);
      }
    });

    if (opts.durationMs && nextState !== "idle" && !this.offlineLocked) {
      this.revertTimer = setTimeout(() => {
        this.set("idle", { silentEvent: true });
      }, opts.durationMs);
    }
  }

  pulseAttention(reason = "Interação do Senhor") {
    if (this.offlineLocked) return;
    const cur = this.getState();
    if (cur !== "idle" && cur !== "attention") return;
    this.set("attention", { reason, durationMs: 1450, silentEvent: true });
  }
}
