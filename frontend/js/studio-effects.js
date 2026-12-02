/* OROS Effects Engine: Procedural Web Audio Sound, Spotlight Tracking, Telemetry Chart, 5-Style Notifications & Command Palette */
(function () {
  // 1. Procedural Web Audio Micro-Sound Engine
  class OrosSoundEngine {
    constructor() {
      this.ctx = null;
      this.enabled = false;
    }

    _ensure() {
      if (!this.enabled || typeof window === "undefined") return null;
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return null;
      if (!this.ctx) this.ctx = new Ctx();
      if (this.ctx.state === "suspended") this.ctx.resume().catch(() => {});
      return this.ctx;
    }

    playClick() {
      const ctx = this._ensure();
      if (!ctx) return;
      const now = ctx.currentTime;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(660, now);
      osc.frequency.exponentialRampToValueAtTime(240, now + 0.042);
      gain.gain.setValueAtTime(0.045, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.045);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now);
      osc.stop(now + 0.05);
    }

    playPing() {
      const ctx = this._ensure();
      if (!ctx) return;
      const now = ctx.currentTime;
      const osc1 = ctx.createOscillator();
      const osc2 = ctx.createOscillator();
      const gain = ctx.createGain();
      osc1.type = "sine";
      osc2.type = "triangle";
      osc1.frequency.setValueAtTime(520, now);
      osc1.frequency.exponentialRampToValueAtTime(980, now + 0.13);
      osc1.frequency.exponentialRampToValueAtTime(340, now + 0.40);
      osc2.frequency.setValueAtTime(1040, now);
      osc2.frequency.exponentialRampToValueAtTime(520, now + 0.36);
      gain.gain.setValueAtTime(0.065, now);
      gain.gain.exponentialRampToValueAtTime(0.0008, now + 0.42);
      osc1.connect(gain);
      osc2.connect(gain);
      gain.connect(ctx.destination);
      osc1.start(now);
      osc2.start(now);
      osc1.stop(now + 0.44);
      osc2.stop(now + 0.44);
    }

    playStateChange(state) {
      const ctx = this._ensure();
      if (!ctx) return;
      const now = ctx.currentTime;
      const map = {
        idle: [440, 330],
        listening: [380, 620],
        processing: [520, 760],
        speaking: [480, 700],
      };
      const [f1, f2] = map[state] || [440, 520];
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(f1, now);
      osc.frequency.exponentialRampToValueAtTime(f2, now + 0.13);
      gain.gain.setValueAtTime(0.048, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.15);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now);
      osc.stop(now + 0.16);
    }

    playNotify(level = "info") {
      const ctx = this._ensure();
      if (!ctx) return;
      const now = ctx.currentTime;
      const seqs = {
        info: [523.25, 659.25],
        success: [587.33, 880],
        warning: [440, 349.23],
        ai: [523.25, 783.99, 1046.5],
      };
      (seqs[level] || seqs.info).forEach((freq, idx) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        const start = now + idx * 0.06;
        osc.frequency.setValueAtTime(freq, start);
        gain.gain.setValueAtTime(0.038, start);
        gain.gain.exponentialRampToValueAtTime(0.001, start + 0.16);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(start);
        osc.stop(start + 0.17);
      });
    }
  }

  // 2. Spotlight Card Mouse Tracking (rAF-throttled delegated pointermove)
  function initSpotlightTracking() {
    let activeCard = null;
    let pendingEvent = null;
    let rafScheduled = false;

    const flush = () => {
      rafScheduled = false;
      const e = pendingEvent;
      pendingEvent = null;
      if (!e || document.documentElement.dataset.spotlight === "off") return;
      const card = e.target.closest?.(".spotlight-card, .panel, .kpi-card, .subsys-card");
      if (activeCard && activeCard !== card) {
        activeCard.style.removeProperty("--spot-opacity");
      }
      activeCard = card || null;
      if (!card) return;
      const rect = card.getBoundingClientRect();
      card.style.setProperty("--spot-x", `${(e.clientX - rect.left).toFixed(1)}px`);
      card.style.setProperty("--spot-y", `${(e.clientY - rect.top).toFixed(1)}px`);
      card.style.setProperty("--spot-opacity", "1");
    };

    document.addEventListener(
      "pointermove",
      (e) => {
        if (document.documentElement.dataset.spotlight === "off") return;
        pendingEvent = e;
        if (!rafScheduled) {
          rafScheduled = true;
          requestAnimationFrame(flush);
        }
      },
      { passive: true },
    );
    document.addEventListener("pointerleave", () => {
      pendingEvent = null;
      if (activeCard) {
        activeCard.style.removeProperty("--spot-opacity");
        activeCard = null;
      }
    });
  }

  // 3. Interactive Multi-Line Telemetry Spline Chart (Artemis-7 Style)
  function renderTelemetryChart(container, data) {
    if (!container) return;
    const series = data?.series || [
      { id: "core", label: "Orquestrador", color: "#38bdf8", values: [76, 84, 88, 92, 96] },
      { id: "voice", label: "Voz Local", color: "#10b981", values: [70, 78, 86, 90, 95] },
      { id: "memory", label: "Vault & FTS5", color: "#a855f7", values: [54, 62, 68, 74, 82] },
      { id: "health", label: "Arch Health", color: "#f59e0b", values: [88, 86, 85, 84, 88] },
    ];
    const labels = data?.labels || ["-4h", "-3h", "-2h", "-1h", "AGORA"];
    const w = 440;
    const h = 136;
    const padX = 28;
    const padY = 14;

    const toPts = (vals) =>
      vals.map((v, i) => ({
        x: padX + (i / Math.max(1, vals.length - 1)) * (w - padX * 2),
        y: h - padY - (Math.max(0, Math.min(100, v)) / 100) * (h - padY * 2),
        v,
      }));

    const buildPath = (pts) => {
      if (pts.length < 2) return "";
      let d = `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
      for (let i = 0; i < pts.length - 1; i++) {
        const p0 = pts[i];
        const p1 = pts[i + 1];
        const cx = ((p0.x + p1.x) / 2).toFixed(1);
        d += ` C ${cx} ${p0.y.toFixed(1)}, ${cx} ${p1.y.toFixed(1)}, ${p1.x.toFixed(1)} ${p1.y.toFixed(1)}`;
      }
      return d;
    };

    const gridLines = [25, 50, 75, 100]
      .map((pct) => {
        const y = (h - padY - (pct / 100) * (h - padY * 2)).toFixed(1);
        return `
          <line x1="${padX}" y1="${y}" x2="${w - padX}" y2="${y}" stroke="rgba(255,255,255,0.08)" stroke-width="0.7"/>
          <text x="2" y="${Number(y) + 3}" fill="rgba(148,163,184,0.68)" font-size="8.5" font-family="var(--mono)">${pct}%</text>`;
      })
      .join("");

    const cols = labels
      .map((lbl, idx) => {
        const x = (padX + (idx / Math.max(1, labels.length - 1)) * (w - padX * 2)).toFixed(1);
        return `
          <g class="chart-col" data-col="${idx}">
            <line class="chart-guide" x1="${x}" y1="${padY}" x2="${x}" y2="${h - padY}" stroke="rgba(255,255,255,0.07)" stroke-width="0.7" stroke-dasharray="2 4"/>
            <text x="${x}" y="${h - 2}" text-anchor="middle" fill="rgba(148,163,184,0.65)" font-size="8" font-family="var(--mono)">${lbl}</text>
            <rect class="chart-hit" data-col="${idx}" x="${Number(x) - 34}" y="0" width="68" height="${h}" fill="transparent" style="cursor:crosshair"/>
          </g>`;
      })
      .join("");

    const lines = series
      .map((s) => {
        const pts = toPts(s.values);
        const circles = pts
          .map(
            (pt, i) =>
              `<circle class="chart-dot" data-series="${s.id}" data-col="${i}" cx="${pt.x.toFixed(1)}" cy="${pt.y.toFixed(1)}" r="2.5" fill="${s.color}" stroke="${s.color}" stroke-width="0"/>`,
          )
          .join("");
        return `
          <g filter="url(#oros-spline-glow)">
            <path d="${buildPath(pts)}" fill="none" stroke="${s.color}" stroke-width="1.9" stroke-linecap="round"/>
            ${circles}
          </g>`;
      })
      .join("");

    const legend = series
      .map((s) => {
        const lastVal = s.values[s.values.length - 1];
        return `
          <div class="chart-legend-item">
            <i style="background:${s.color};box-shadow:0 0 8px ${s.color}"></i>
            <span>${s.label}</span>
            <strong data-legend-val="${s.id}">${lastVal}%</strong>
          </div>`;
      })
      .join("");

    container.innerHTML = `
      <svg viewBox="0 0 ${w} ${h}" class="telemetry-spline-svg">
        <defs>
          <filter id="oros-spline-glow" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="2.2" result="blur"/>
            <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
          </filter>
        </defs>
        ${gridLines}
        ${cols}
        ${lines}
      </svg>
      <div class="chart-legend">${legend}</div>`;

    container.querySelectorAll(".chart-hit").forEach((hit) => {
      hit.addEventListener("mouseenter", () => {
        const col = Number(hit.dataset.col);
        container.querySelectorAll(".chart-guide").forEach((g, idx) => {
          g.setAttribute("stroke", idx === col ? "rgba(255,255,255,0.34)" : "rgba(255,255,255,0.07)");
          g.setAttribute("stroke-dasharray", idx === col ? "none" : "2 4");
        });
        container.querySelectorAll(".chart-dot").forEach((dot) => {
          const active = Number(dot.dataset.col) === col;
          dot.setAttribute("r", active ? "4.2" : "2.4");
          dot.setAttribute("stroke-width", active ? "2" : "0");
        });
        series.forEach((s) => {
          const el = container.querySelector(`[data-legend-val="${s.id}"]`);
          if (el) el.textContent = `${s.values[col]}%`;
        });
      });
      hit.addEventListener("mouseleave", () => {
        container.querySelectorAll(".chart-guide").forEach((g) => {
          g.setAttribute("stroke", "rgba(255,255,255,0.07)");
          g.setAttribute("stroke-dasharray", "2 4");
        });
        container.querySelectorAll(".chart-dot").forEach((dot) => {
          dot.setAttribute("r", "2.5");
          dot.setAttribute("stroke-width", "0");
        });
        series.forEach((s) => {
          const el = container.querySelector(`[data-legend-val="${s.id}"]`);
          if (el) el.textContent = `${s.values[s.values.length - 1]}%`;
        });
      });
    });
  }

  // 4. 5-Style Notification Renderer
  function createNotificationElement(opts) {
    const {
      title = "OROS",
      message = "",
      icon = "sparkle",
      level = "info",
      code = "",
      style = "aerospace-alert",
      duration = 3600,
    } = opts;

    const levelColorMap = {
      info: "var(--accent)",
      success: "var(--status-success, #10b981)",
      warning: "var(--status-warning, #f59e0b)",
      ai: "var(--status-ai, #a855f7)",
    };
    const levelLabelMap = {
      info: "SYS // INFO",
      success: "OK // VERIFIED",
      warning: "WARN // ALERT",
      ai: "OROS // NEURAL",
    };
    const color = levelColorMap[level] || levelColorMap.info;
    const tag = code || levelLabelMap[level] || "OROS";

    const esc = (s) =>
      String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");

    const el = document.createElement("div");
    el.className = `oros-toast style-${style}`;
    el.style.setProperty("--toast-color", color);
    el.style.setProperty("--toast-duration", `${duration}ms`);

    if (style === "dynamic-island") {
      el.innerHTML = `
        <span class="toast-icon-badge"><i class="ph ph-${esc(icon)}"></i></span>
        <div class="toast-copy"><strong>${esc(title)}</strong>${message ? `<small>${esc(message)}</small>` : ""}</div>`;
    } else if (style === "brutalist-strip") {
      el.innerHTML = `
        <div class="toast-strip-head"><span>[${esc(tag)}]</span><span>OROS</span></div>
        <div class="toast-strip-body"><i></i><div><strong>${esc(title)}</strong>${message ? `<p>${esc(message)}</p>` : ""}</div></div>`;
    } else if (style === "hologram-pill") {
      el.innerHTML = `
        <i class="ph ph-${esc(icon)} toast-glyph"></i>
        <div class="toast-copy"><strong>${esc(title)}</strong>${message ? `<small>${esc(message)}</small>` : ""}</div>`;
    } else if (style === "minimal-glass") {
      el.innerHTML = `
        <span class="toast-wire"></span>
        <div class="toast-copy"><strong>${esc(title)}</strong>${message ? `<small>${esc(message)}</small>` : ""}</div>`;
    } else {
      el.innerHTML = `
        <span class="toast-icon-badge"><i class="ph ph-${esc(icon)}"></i></span>
        <div class="toast-copy">
          <span class="toast-code">${esc(tag)}</span>
          <strong>${esc(title)}</strong>
          ${message ? `<small>${esc(message)}</small>` : ""}
        </div>
        <span class="toast-decay"></span>`;
    }
    return el;
  }

  window.orosSound = new OrosSoundEngine();
  window.initOrosSpotlight = initSpotlightTracking;
  window.renderOrosTelemetryChart = renderTelemetryChart;
  window.createOrosNotificationEl = createNotificationElement;
})();
