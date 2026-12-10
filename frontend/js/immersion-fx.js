/* O.R.O.S. v2 Immersion Chamber Holodeck FX (6 Live Canvas 2D + SVG Reticle Modes) */

import { isMotionDisabled, getSpeedFactor } from "./motion.js";

export const IMMERSION_FX_MODES = [
  {
    id: "holodeck-halo",
    name: "Halo JARVIS",
    tag: "HUD",
    desc: "Retículos contra-rotativos, marcadores cardeais e espectro radial de 48 barras reativo à voz.",
  },
  {
    id: "gravity-well",
    name: "Poço Gravitacional",
    tag: "ÓRBITA",
    desc: "Partículas de luz orbitando e espiralando em torno do núcleo conforme o estado cognitivo.",
  },
  {
    id: "synaptic-lightning",
    name: "Arcos Sinápticos",
    tag: "NEURAL",
    desc: "Filamentos elétricos conectam o núcleo vivo aos quadrantes ativos ao passar o mouse.",
  },
  {
    id: "harmonic-cymatics",
    name: "Cimática 14.8 Hz",
    tag: "ONDAS",
    desc: "Padrões harmônicos de Lissajous/Chladni que mudam de geometria conforme O.R.O.S. pensa ou fala.",
  },
  {
    id: "chrono-astrolabe",
    name: "Astrolábio Quântico",
    tag: "PRECISÃO",
    desc: "Bússola orbital translúcida, varredura polar contínua e ondas concêntricas de ping.",
  },
  {
    id: "zen-breath",
    name: "Respiração Orgânica",
    tag: "SERENO",
    desc: "Aura bioluminescente em expansão rítmica minimalista para imersão profunda sem ruído.",
  },
  {
    id: "minimal",
    name: "Minimal",
    tag: "LIMPO",
    desc: "Sem efeitos visuais adicionais. Apenas o Núcleo e os quadrantes.",
  },
];

function readThemePalette(life) {
  try {
    const cs = getComputedStyle(document.documentElement);
    const accent = cs.getPropertyValue("--accent-hex").trim() || "#00f0ff";
    const secondary = cs.getPropertyValue("--secondary-hex").trim() || "#0077ff";
    const stateMap = {
      listening: ["#00ffaa", "#00b894"],
      thinking: ["#ffaa00", "#ff5500"],
      executing: ["#38bdf8", secondary],
      communicating: ["#b84dff", "#ff2a85"],
      alert: ["#ffaa00", "#ff4422"],
      error: ["#ff4d6d", "#991b1b"],
      offline: ["#64748b", "#334155"],
    };
    const pair = stateMap[life];
    return {
      primary: pair ? pair[0] : accent,
      secondary: pair ? pair[1] : secondary,
    };
  } catch {
    return { primary: "#00f0ff", secondary: "#0077ff" };
  }
}

function drawLightningBolt(ctx, x1, y1, x2, y2, displace, depth) {
  if (depth <= 0) {
    ctx.lineTo(x2, y2);
    return;
  }
  const midX = (x1 + x2) * 0.5 + (Math.random() - 0.5) * displace;
  const midY = (y1 + y2) * 0.5 + (Math.random() - 0.5) * displace;
  drawLightningBolt(ctx, x1, y1, midX, midY, displace * 0.55, depth - 1);
  drawLightningBolt(ctx, midX, midY, x2, y2, displace * 0.55, depth - 1);
}

/**
 * Mounts the live Canvas 2D + SVG reticle Holodeck FX layer behind the Immersion 3D Core.
 */
export function mountImmersionFx({ stageEl, canvasEl, haloEl, store, lifeState }) {
  if (!stageEl || !canvasEl) {
    return { setMode() {}, pulseBurst() {}, refresh() {}, destroy() {} };
  }

  const ctx = canvasEl.getContext("2d");
  let mode = store?.state?.prefs?.immersionFx || "holodeck-halo";
  let width = 800;
  let height = 560;
  let rafId = null;
  let destroyed = false;
  let lastTime = 0;

  const pointer = { x: 400, y: 280, active: false };
  let hoveredSlotEl = null;
  let hoveredSlotCenter = null;
  const bursts = [];
  let cachedCenter = { cx: 400, cy: 280, coreR: 120 };
  let cachedSlotCenters = [];
  let cachedStageRect = { left: 0, top: 0 };
  let lastPaletteLife = null;
  let cachedPalette = readThemePalette("idle");
  let lastDrawMs = 0;
  const FRAME_INTERVAL = 27;

  const orbiters = Array.from({ length: 72 }, (_, i) => ({
    angle: (i / 72) * Math.PI * 2 + (i % 5) * 0.14,
    radius: 0.36 + (i % 12) * 0.055,
    spd: 0.28 + (i % 7) * 0.08,
    size: 1.2 + (i % 3) * 0.8,
    phase: i * 0.61,
  }));

  const syncHaloDom = () => {
    if (!haloEl) return;
    haloEl.setAttribute("data-imm-mode", mode);
    if (!haloEl.childElementCount) {
      haloEl.innerHTML = `
        <div class="imm-halo-ring imm-halo-ring-a"></div>
        <div class="imm-halo-ring imm-halo-ring-b"></div>
        <div class="imm-halo-crosshair">
          <span></span><span></span><span></span><span></span>
        </div>
      `;
    }
  };

  const updateLayoutCache = () => {
    const sr = stageEl.getBoundingClientRect();
    cachedStageRect = { left: sr.left, top: sr.top };
    const coreFrame = stageEl.querySelector("#imm-core-frame");
    if (coreFrame && sr.width > 0) {
      const cr = coreFrame.getBoundingClientRect();
      cachedCenter = {
        cx: cr.left - sr.left + cr.width * 0.5,
        cy: cr.top - sr.top + cr.height * 0.5,
        coreR: Math.min(cr.width, cr.height) * 0.37,
      };
    } else {
      cachedCenter = { cx: width * 0.5, cy: height * 0.5, coreR: Math.min(width, height) * 0.25 };
    }
    cachedSlotCenters = Array.from(stageEl.querySelectorAll(".immersion-slot:not(.hidden)")).map((slot) => {
      const hr = slot.getBoundingClientRect();
      return {
        el: slot,
        x: hr.left - sr.left + hr.width * 0.5,
        y: hr.top - sr.top + hr.height * 0.5,
      };
    });
    if (hoveredSlotEl) {
      const match = cachedSlotCenters.find((s) => s.el === hoveredSlotEl);
      hoveredSlotCenter = match || null;
    }
  };

  const resize = () => {
    const rect = stageEl.getBoundingClientRect();
    width = Math.max(320, rect.width || 800);
    height = Math.max(320, rect.height || 560);
    const ratio = Math.min(typeof window !== "undefined" ? window.devicePixelRatio || 1 : 1, 1.25);
    canvasEl.width = Math.floor(width * ratio);
    canvasEl.height = Math.floor(height * ratio);
    ctx?.setTransform?.(ratio, 0, 0, ratio, 0, 0);
    updateLayoutCache();
  };

  const drawFrame = (now) => {
    if (!ctx || destroyed) return;
    ctx.clearRect(0, 0, width, height);

    const reduced = isMotionDisabled(store);
    const spd = getSpeedFactor(store);
    const life = lifeState?.getState?.() || "idle";
    if (life !== lastPaletteLife) {
      lastPaletteLife = life;
      cachedPalette = readThemePalette(life);
    }
    const { primary, secondary } = cachedPalette;
    const { cx, cy, coreR } = cachedCenter;

    const dt = Math.min(0.05, Math.max(0.01, (now - (lastTime || now)) / 1000));
    lastTime = now;
    const t = reduced ? 0.6 : now * 0.001 * spd;

    const lifeEnergy =
      life === "offline"
        ? 0.15
        : life === "thinking" || life === "executing"
          ? 1.55
          : life === "communicating"
            ? 1.4
            : life === "listening"
              ? 1.25
              : 1.0;

    ctx.save();

    if (mode === "holodeck-halo") {
      const bars = 48;
      const baseR = coreR * 0.96;
      ctx.lineWidth = 2;
      for (let i = 0; i < bars; i++) {
        const ang = (i / bars) * Math.PI * 2 + t * 0.18;
        const amp =
          (0.28 + 0.72 * Math.abs(Math.sin(t * (2.4 * lifeEnergy) + i * 0.55) * Math.cos(t * 1.1 - i * 0.3))) *
          (14 + lifeEnergy * 10);
        const r1 = baseR;
        const r2 = baseR + amp;
        ctx.strokeStyle = i % 3 === 0 ? secondary : primary;
        ctx.globalAlpha = 0.26 + (i % 4 === 0 ? 0.26 : 0.08);
        ctx.beginPath();
        ctx.moveTo(cx + Math.cos(ang) * r1, cy + Math.sin(ang) * r1);
        ctx.lineTo(cx + Math.cos(ang) * r2, cy + Math.sin(ang) * r2);
        ctx.stroke();
      }
      ctx.strokeStyle = primary;
      ctx.globalAlpha = 0.16;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.arc(cx, cy, baseR * 1.18, 0, Math.PI * 2);
      ctx.stroke();
    } else if (mode === "gravity-well") {
      const dir = life === "listening" ? -1 : 1;
      for (let i = 0; i < orbiters.length; i++) {
        const o = orbiters[i];
        if (!reduced) {
          o.angle += dir * o.spd * dt * spd * lifeEnergy * (life === "thinking" ? 1.5 : 1);
        }
        const wob = Math.sin(t * 1.7 + o.phase) * 14;
        const rad = coreR * o.radius * 1.65 + wob;
        const px = cx + Math.cos(o.angle) * rad + (pointer.active ? (pointer.x - cx) * 0.04 : 0);
        const py = cy + Math.sin(o.angle) * rad * 0.76 + (pointer.active ? (pointer.y - cy) * 0.04 : 0);

        ctx.fillStyle = i % 3 === 0 ? secondary : primary;
        ctx.globalAlpha = 0.25 + 0.45 * Math.abs(Math.sin(t + o.phase));
        ctx.beginPath();
        ctx.arc(px, py, o.size, 0, Math.PI * 2);
        ctx.fill();
      }
    } else if (mode === "synaptic-lightning") {
      const targets = [];

      if (hoveredSlotCenter) {
        targets.push({ x: hoveredSlotCenter.x, y: hoveredSlotCenter.y, strong: true });
      } else if (cachedSlotCenters.length) {
        const activeIdx = Math.floor(t * 1.2) % cachedSlotCenters.length;
        const slot = cachedSlotCenters[activeIdx];
        targets.push({ x: slot.x, y: slot.y, strong: false });
      }
      if (pointer.active) {
        targets.push({ x: pointer.x, y: pointer.y, strong: false });
      }

      targets.forEach((tgt, idx) => {
        const ang = Math.atan2(tgt.y - cy, tgt.x - cx);
        const sx = cx + Math.cos(ang) * (coreR * 0.65);
        const sy = cy + Math.sin(ang) * (coreR * 0.65);
        ctx.beginPath();
        ctx.moveTo(sx, sy);
        drawLightningBolt(ctx, sx, sy, tgt.x, tgt.y, tgt.strong ? 26 : 18, 4);
        ctx.strokeStyle = idx % 2 === 0 ? primary : secondary;
        ctx.lineWidth = tgt.strong ? 1.8 : 1.1;
        ctx.globalAlpha = tgt.strong ? 0.62 : 0.28;
        ctx.stroke();
      });

      // Ambient orbital halo nodes
      for (let i = 0; i < 16; i++) {
        const a = (i / 16) * Math.PI * 2 + t * 0.35;
        const rx = cx + Math.cos(a) * (coreR * 1.08);
        const ry = cy + Math.sin(a) * (coreR * 1.08);
        ctx.fillStyle = i % 2 === 0 ? primary : secondary;
        ctx.globalAlpha = 0.4;
        ctx.beginPath();
        ctx.arc(rx, ry, 2, 0, Math.PI * 2);
        ctx.fill();
      }
    } else if (mode === "harmonic-cymatics") {
      const k = life === "thinking" ? 9 : life === "listening" ? 6 : life === "communicating" ? 5 : 4;
      for (let layer = 0; layer < 3; layer++) {
        ctx.beginPath();
        const rBase = coreR * (0.78 + layer * 0.22);
        const amp = (12 + layer * 6) * lifeEnergy;
        for (let i = 0; i <= 180; i++) {
          const theta = (i / 180) * Math.PI * 2;
          const r = rBase + Math.sin(k * theta + t * (1.2 + layer * 0.35)) * amp * Math.cos(theta * 2 - t * 0.5);
          const x = cx + Math.cos(theta) * r;
          const y = cy + Math.sin(theta) * r;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.closePath();
        ctx.strokeStyle = layer % 2 === 0 ? primary : secondary;
        ctx.lineWidth = layer === 0 ? 1.8 : 1.1;
        ctx.globalAlpha = 0.42 - layer * 0.1;
        ctx.stroke();
      }
    } else if (mode === "chrono-astrolabe") {
      const outerR = coreR * 1.24;
      ctx.strokeStyle = secondary;
      ctx.globalAlpha = 0.28;
      ctx.lineWidth = 1;
      for (let i = 0; i < 60; i++) {
        const a = (i / 60) * Math.PI * 2 + t * 0.08;
        const len = i % 5 === 0 ? 12 : 5;
        ctx.beginPath();
        ctx.moveTo(cx + Math.cos(a) * (outerR - len), cy + Math.sin(a) * (outerR - len));
        ctx.lineTo(cx + Math.cos(a) * outerR, cy + Math.sin(a) * outerR);
        ctx.stroke();
      }

      const sweepAng = t * 0.9;
      const grad = ctx.createRadialGradient(cx, cy, coreR * 0.2, cx, cy, outerR);
      grad.addColorStop(0, "transparent");
      grad.addColorStop(1, primary);
      ctx.fillStyle = grad;
      ctx.globalAlpha = 0.16;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.arc(cx, cy, outerR, sweepAng - 0.5, sweepAng);
      ctx.closePath();
      ctx.fill();
    } else if (mode === "zen-breath") {
      for (let i = 0; i < 4; i++) {
        const wave = 0.5 + 0.5 * Math.sin(t * 1.1 + i * 0.8);
        const rad = coreR * (0.65 + i * 0.18 + wave * 0.14);
        ctx.strokeStyle = i % 2 === 0 ? primary : secondary;
        ctx.globalAlpha = 0.14 + wave * 0.12;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.arc(cx, cy, rad, 0, Math.PI * 2);
        ctx.stroke();
      }
    }

    // Active Supernova / Interaction bursts
    for (let i = bursts.length - 1; i >= 0; i--) {
      const b = bursts[i];
      const age = (now - b.born) / 950;
      if (age >= 1) {
        bursts.splice(i, 1);
        continue;
      }
      const ease = 1 - Math.pow(1 - age, 3);
      ctx.beginPath();
      ctx.strokeStyle = b.sec ? secondary : primary;
      ctx.globalAlpha = (1 - age) * 0.65;
      ctx.lineWidth = 2.4 * (1 - age);
      ctx.arc(b.x ?? cx, b.y ?? cy, coreR * 0.35 + ease * Math.max(width, height) * 0.42, 0, Math.PI * 2);
      ctx.stroke();
    }

    ctx.restore();
  };

  const loop = (now) => {
    if (destroyed) return;
    if (now - lastDrawMs >= FRAME_INTERVAL) {
      lastDrawMs = now;
      drawFrame(now);
    }
    if (!isMotionDisabled(store) && !document.hidden) {
      rafId = requestAnimationFrame(loop);
    } else {
      rafId = null;
    }
  };

  const startLoop = () => {
    if (destroyed) return;
    if (isMotionDisabled(store) || document.hidden) {
      drawFrame(performance.now());
      return;
    }
    if (!rafId) rafId = requestAnimationFrame(loop);
  };

  const onMove = (e) => {
    pointer.x = e.clientX - cachedStageRect.left;
    pointer.y = e.clientY - cachedStageRect.top;
    pointer.active = true;
    const nextHover = e.target?.closest?.(".immersion-slot") || null;
    if (nextHover !== hoveredSlotEl) {
      hoveredSlotEl = nextHover;
      hoveredSlotCenter = nextHover ? cachedSlotCenters.find((s) => s.el === nextHover) || null : null;
    }
  };

  const onLeave = () => {
    pointer.active = false;
    hoveredSlotEl = null;
    hoveredSlotCenter = null;
  };

  const onVis = () => {
    if (document.hidden && rafId) {
      cancelAnimationFrame(rafId);
      rafId = null;
    } else if (!document.hidden) {
      startLoop();
    }
  };

  let ro = null;
  if (typeof ResizeObserver === "function") {
    ro = new ResizeObserver(() => resize());
    ro.observe(stageEl);
  }
  window.addEventListener("resize", resize);
  stageEl.addEventListener("pointermove", onMove, { passive: true });
  stageEl.addEventListener("pointerleave", onLeave, { passive: true });
  document.addEventListener("visibilitychange", onVis);

  syncHaloDom();
  resize();
  startLoop();

  return {
    setMode(nextMode) {
      mode = nextMode || "holodeck-halo";
      syncHaloDom();
      drawFrame(performance.now());
    },
    pulseBurst(x, y) {
      const now = performance.now();
      bursts.push({ born: now, x, y, sec: false });
      bursts.push({ born: now + 90, x, y, sec: true });
      if (!rafId) startLoop();
    },
    refresh() {
      cachedPalette = readThemePalette(lifeState?.getState?.() || "idle");
      lastPaletteLife = lifeState?.getState?.() || "idle";
      syncHaloDom();
      updateLayoutCache();
      startLoop();
    },
    destroy() {
      destroyed = true;
      if (rafId) cancelAnimationFrame(rafId);
      ro?.disconnect();
      window.removeEventListener("resize", resize);
      stageEl.removeEventListener("pointermove", onMove);
      stageEl.removeEventListener("pointerleave", onLeave);
      document.removeEventListener("visibilitychange", onVis);
    },
  };
}
