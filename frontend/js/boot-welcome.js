/* O.R.O.S. v2 Boot Sequence Engine (22 Sequências: 3 Signature Cinéticas + 5 Core/DOM v2 + 13 Canvas HD + Instantâneo) & Welcome Cockpit */

import { mountOrosCore } from "./core-engine.js";
import { playSoundCue } from "./sound.js";
import { typewriteOnce, typeCycle, scrambleReveal, countUpNumber } from "./text-fx.js";
import { createOrosBrandMarkup, runOrosBrand } from "./brand-kinetic.js";
import { updateFlipClock } from "./motion.js";

export const BOOT_STYLES = [
  // v2 Core & DOM (8)
  { id: "orbital-kinetic", name: "Ignição Cinética O.R.O.S.", cat: "JARVIS / Core", tag: "SIGNATURE", desc: "Logo O.R.O.S. entra com física orbital real, grade luminosa, faíscas e laser de boot." },
  { id: "neural-prism", name: "Prisma Neural Holográfico", cat: "JARVIS / Core", tag: "PRISMA", desc: "Túnel hexagonal 3D em Canvas envolvendo a montagem cinética do logotipo O.R.O.S." },
  { id: "cymatic-ignition", name: "Ignição Cimática 14.8 Hz", cat: "JARVIS / Core", tag: "RESSONÂNCIA", desc: "Ondas estacionárias cimáticas expandem do núcleo enquanto O.R.O.S. coalesce no centro." },
  { id: "jarvis-hud", name: "JARVIS · Arc Ignition", cat: "JARVIS / Core", tag: "v2 COCKPIT", desc: "Anéis HUD contra-rotativos ao redor do Núcleo 3D com barra de ignição." },
  { id: "synaptic-pulse", name: "Despertar Sináptico (Core)", cat: "JARVIS / Core", tag: "ORGÂNICO", desc: "Núcleo 3D oficial pulsante com checklist sereno de inicialização." },
  { id: "bios-terminal", name: "Arch / Systemd Console", cat: "Terminal", tag: "TTY1", desc: "Console estruturado de kernel [ OK ] com barra de progresso." },
  { id: "iris-aperture", name: "Abertura Óptica (Iris)", cat: "JARVIS / Core", tag: "CINÉTICO", desc: "Cortinas geométricas se abrindo a partir do feixe central do núcleo." },
  { id: "waveform-lock", name: "Sintonia Acústica 14.8 Hz", cat: "JARVIS / Core", tag: "ÁUDIO", desc: "Espectro harmônico travando na frequência portadora do núcleo." },

  // Portadas do OROS Atual (13 Canvas HD)
  { id: "artemis-telemetry", name: "Artemis Launch Sequence", cat: "Canvas Sci-Fi", tag: "AEROSPACE", desc: "Arco telemétrico aeroespacial, checklist nominal e leitura de prontidão." },
  { id: "monolith-slice", name: "Monolith Reveal", cat: "Canvas Sci-Fi", tag: "EDITORIAL", desc: "Corte arquitetônico minimalista com feixe luminoso e assinatura OROS." },
  { id: "brutalist-bios", name: "IND.GRID Terminal BIOS", cat: "Terminal", tag: "SECTOR_7", desc: "Log de inicialização em grade brutalista com autoridade verificada." },
  { id: "singularity", name: "Colapso de Singularidade", cat: "Canvas Sci-Fi", tag: "CÓSMICO", desc: "Disco de acreção gravitacional espirala até o horizonte de eventos." },
  { id: "dyson", name: "Esfera de Dyson 3D", cat: "Canvas Sci-Fi", tag: "ORBITAL", desc: "Anéis giroscópicos tridimensionais se alinham e travam em órbita." },
  { id: "tesseract", name: "Tesseract 4D", cat: "Canvas Sci-Fi", tag: "GEOMETRIA", desc: "Projeção real de um hipercubo 4D rotacionando nos planos XW e YZ." },
  { id: "radar", name: "Radar Sintético (SAR)", cat: "Canvas Sci-Fi", tag: "TÁTICO", desc: "Feixe polar varre o espaço revelando alvos e telemetria ativa." },
  { id: "kernel", name: "Kernel Arch / OROS", cat: "Terminal", tag: "ARCH LINUX", desc: "Sequência de boot real: OpenJarvis, Ollama CUDA, Whisper e PipeWire." },
  { id: "decrypt", name: "Decriptação Quântica", cat: "Terminal", tag: "MATRIX", desc: "Glifos cifrados convergem caractere por caractere para OROS CORE." },
  { id: "lidar", name: "Varredura LIDAR 3D", cat: "Canvas Sci-Fi", tag: "SCAN", desc: "Laser volumétrico reconstrói a malha topográfica do núcleo." },
  { id: "fission", name: "Fissão em Cadeia", cat: "Canvas Sci-Fi", tag: "ENERGIA", desc: "Cascata de partículas com arcos energéticos em expansão controlada." },
  { id: "solaris", name: "Pulso Solaris LXXXV", cat: "Canvas Sci-Fi", tag: "STARK", desc: "Anéis concêntricos de reator carregando radialmente em alta precisão." },

  // Direto (1)
  { id: "none", name: "Instantâneo (Sem Boot)", cat: "Rápido", tag: "DIRETO", desc: "Abre a área de trabalho imediatamente sem sequência visual." },
];

export const CANVAS_BOOT_IDS = new Set([
  "artemis-telemetry",
  "monolith-slice",
  "brutalist-bios",
  "singularity",
  "dyson",
  "tesseract",
  "radar",
  "kernel",
  "decrypt",
  "lidar",
  "fission",
  "solaris",
]);

export const WELCOME_STYLES = [
  { id: "jarvis-cockpit", name: "JARVIS Cockpit", tag: "COMPLETO", desc: "Núcleo central com retículo orbital, relógio vivo e 4 cards táticos." },
  { id: "minimal-orb", name: "Minimal Orbital", tag: "SERENO", desc: "Foco limpo no núcleo 3D, horário e botão único de entrada." },
  { id: "briefing-wall", name: "Painel de Briefing", tag: "ESTATÍSTICO", desc: "Layout em 2 colunas com briefing detalhado de tarefas, vault e GPU." },
];

function escHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function greetingForNow(dashCfg) {
  if (dashCfg?.greetingMode === "custom" && dashCfg.customGreeting?.trim()) {
    return dashCfg.customGreeting.trim();
  }
  const h = new Date().getHours();
  if (h < 12) return "Bom dia";
  if (h < 18) return "Boa tarde";
  return "Boa noite";
}

function formatClock(now = new Date()) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
}

function formatDatePt(now = new Date()) {
  const days = ["DOMINGO", "SEGUNDA", "TERÇA", "QUARTA", "QUINTA", "SEXTA", "SÁBADO"];
  const months = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"];
  return `${days[now.getDay()]} · ${String(now.getDate()).padStart(2, "0")} ${months[now.getMonth()]} ${now.getFullYear()}`;
}

function isBootReduced(store) {
  const p = store?.state?.prefs;
  if (!p) return false;
  if (p.reducedMotion || p.animLevel === "off") return true;
  return typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function playCanvasBootSequence({ overlayEl, bootStyle, speed, store, fast, tasks }) {
  const meta = BOOT_STYLES.find((b) => b.id === bootStyle) || BOOT_STYLES[5];
  overlayEl.innerHTML = `
    <canvas id="boot-canvas" class="boot-canvas" aria-hidden="true"></canvas>
    <div class="boot-canvas-hud">
      <span class="mono" style="font-size:var(--text-xs);color:var(--accent);">OROS // ${escHtml(meta.name.toUpperCase())}</span>
      <span id="boot-pct-label" class="badge badge-secondary tabular">00%</span>
      <button id="boot-skip-btn" type="button" class="btn btn-sm">Pular [ESC]</button>
    </div>
  `;

  const canvas = overlayEl.querySelector("#boot-canvas");
  const pctLabel = overlayEl.querySelector("#boot-pct-label");
  const skipBtn = overlayEl.querySelector("#boot-skip-btn");
  const ctx = canvas?.getContext?.("2d");

  const speedDuration = { cinematic: 2450, balanced: 1700, fast: 980 };
  const durationMs = fast ? 650 : speedDuration[speed] || 1700;

  let w = window.innerWidth || 1280;
  let h = window.innerHeight || 720;
  if (canvas && ctx) {
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.floor(w * ratio);
    canvas.height = Math.floor(h * ratio);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  }

  const cs = getComputedStyle(document.documentElement);
  const accent = cs.getPropertyValue("--accent-hex").trim() || "#00f0ff";
  const accent2 = cs.getPropertyValue("--secondary-hex").trim() || "#0077ff";
  const textCol = cs.getPropertyValue("--text").trim() || "#f1f5f9";
  const start = performance.now();

  const seeds = Array.from({ length: 84 }, (_, i) => ({
    a: (i / 84) * Math.PI * 2 + (i % 7) * 0.2,
    r: 90 + ((i * 37) % 260),
    spd: 0.6 + (i % 5) * 0.25,
    sz: 1.4 + (i % 3) * 1.1,
  }));

  const ranTasks = new Set();
  const thresholds = [0, 0.2, 0.45, 0.7, 0.92];
  const runThresholdTasks = (p) => {
    thresholds.forEach((th, i) => {
      if (p >= th && !ranTasks.has(i) && typeof tasks[i] === "function") {
        ranTasks.add(i);
        try {
          tasks[i]();
        } catch {
          // Non-fatal init task
        }
      }
    });
  };

  let finished = false;
  let rafId = null;

  return new Promise((resolve) => {
    const finish = () => {
      if (finished) return;
      finished = true;
      if (rafId) cancelAnimationFrame(rafId);
      tasks.forEach((fn, i) => {
        if (!ranTasks.has(i) && typeof fn === "function") {
          ranTasks.add(i);
          try {
            fn();
          } catch {
            // Non-fatal
          }
        }
      });
      skipBtn?.removeEventListener("click", finish);
      overlayEl.classList.add("hidden");
      overlayEl.setAttribute("aria-hidden", "true");
      overlayEl.removeAttribute("data-boot-style");
      overlayEl.innerHTML = "";
      resolve();
    };

    skipBtn?.addEventListener("click", finish);

    if (!ctx || isBootReduced(store)) {
      runThresholdTasks(1);
      setTimeout(finish, fast ? 60 : 180);
      return;
    }

    const drawCanvasFrame = (now) => {
      if (finished) return;
      const p = Math.min(1, (now - start) / durationMs);
      const ease = 1 - Math.pow(1 - p, 3);
      runThresholdTasks(p);
      if (pctLabel) pctLabel.textContent = `${String(Math.round(ease * 100)).padStart(2, "0")}%`;

      ctx.clearRect(0, 0, w, h);
      const cx = w / 2;
      const cy = h / 2;

      if (bootStyle === "singularity") {
        const collapseEase = p < 0.55 ? p / 0.55 : 1;
        const explodeEase = p > 0.55 ? (p - 0.55) / 0.45 : 0;

        for (const pt of seeds) {
          const angle = pt.a + p * 10 * pt.spd + collapseEase * 4;
          const r = pt.r * (1 - collapseEase * 0.92) + 6;
          const x = cx + Math.cos(angle) * r;
          const y = cy + Math.sin(angle) * r * 0.55;
          const size = pt.sz * (1 - collapseEase * 0.7) + 0.5;

          ctx.beginPath();
          ctx.fillStyle = pt.sz > 2 ? accent : accent2;
          ctx.globalAlpha = 0.35 + collapseEase * 0.5;
          ctx.arc(x, y, size, 0, Math.PI * 2);
          ctx.fill();

          if (collapseEase > 0.3) {
            ctx.beginPath();
            ctx.moveTo(cx + Math.cos(pt.a) * pt.r, cy + Math.sin(pt.a) * pt.r * 0.55);
            ctx.lineTo(x, y);
            ctx.strokeStyle = accent;
            ctx.globalAlpha = 0.15 + collapseEase * 0.25;
            ctx.lineWidth = 0.8;
            ctx.stroke();
          }
        }

        const horizonRad = 30 + (1 - collapseEase) * 120;
        ctx.beginPath();
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 3;
        ctx.globalAlpha = 0.6 + collapseEase * 0.4;
        ctx.arc(cx, cy, horizonRad, 0, Math.PI * 2);
        ctx.stroke();

        const coreRad = 4 + collapseEase * 16 + explodeEase * 10;
        const gCore = ctx.createRadialGradient(cx, cy, 1, cx, cy, coreRad);
        gCore.addColorStop(0, "#0a0a0a");
        gCore.addColorStop(0.35, accent);
        gCore.addColorStop(0.7, accent2);
        gCore.addColorStop(1, "transparent");
        ctx.fillStyle = gCore;
        ctx.globalAlpha = 0.9;
        ctx.beginPath();
        ctx.arc(cx, cy, coreRad, 0, Math.PI * 2);
        ctx.fill();

        if (collapseEase > 0.6) {
          const tension = (collapseEase - 0.6) / 0.4;
          const gFlash = ctx.createRadialGradient(cx, cy, 2, cx, cy, 60 * tension);
          gFlash.addColorStop(0, "#ffffff");
          gFlash.addColorStop(0.5, accent);
          gFlash.addColorStop(1, "transparent");
          ctx.fillStyle = gFlash;
          ctx.globalAlpha = tension * 0.8;
          ctx.beginPath();
          ctx.arc(cx, cy, 60 * tension, 0, Math.PI * 2);
          ctx.fill();
        }

        if (explodeEase > 0) {
          const shockR = 20 + explodeEase * Math.min(w, h) * 0.9;
          const gShock = ctx.createRadialGradient(cx, cy, 2, cx, cy, shockR);
          gShock.addColorStop(0, "rgba(255,255,255,0.9)");
          gShock.addColorStop(0.25, "rgba(0,240,255,0.5)");
          gShock.addColorStop(1, "transparent");
          ctx.fillStyle = gShock;
          ctx.globalAlpha = 0.85 * (1 - explodeEase * 0.4);
          ctx.beginPath();
          ctx.arc(cx, cy, shockR, 0, Math.PI * 2);
          ctx.fill();

          for (let i = 0; i < 12; i++) {
            const a = (i / 12) * Math.PI * 2 + explodeEase * 0.5;
            const dist = explodeEase * 260;
            const ex = cx + Math.cos(a) * dist;
            const ey = cy + Math.sin(a) * dist;
            const s = 3 * (1 - explodeEase * 0.5);
            ctx.beginPath();
            ctx.fillStyle = i % 2 === 0 ? accent : accent2;
            ctx.globalAlpha = 0.95 - explodeEase;
            ctx.arc(ex, ey, s, 0, Math.PI * 2);
            ctx.fill();
            ctx.beginPath();
            ctx.moveTo(cx + Math.cos(a) * 20, cy + Math.sin(a) * 20);
            ctx.lineTo(ex, ey);
            ctx.strokeStyle = i % 2 === 0 ? accent : accent2;
            ctx.globalAlpha = 0.4 * (1 - explodeEase);
            ctx.lineWidth = 2;
            ctx.stroke();
          }
        }

        if (explodeEase > 0.15) {
          const txtAlpha = Math.min(1, (explodeEase - 0.15) / 0.35);
          const scaleTxt = 1 + (1 - txtAlpha) * 0.8;
          ctx.save();
          ctx.translate(cx, cy);
          ctx.scale(scaleTxt, scaleTxt);
          ctx.font = "700 34px JetBrains Mono, monospace";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillStyle = "#ffffff";
          ctx.globalAlpha = txtAlpha * 0.95;
          ctx.fillText("SINGULARIDADE COLAPSADA", 0, 8);
          ctx.font = "500 13px JetBrains Mono, monospace";
          ctx.fillStyle = accent;
          ctx.globalAlpha = txtAlpha * 0.7;
          ctx.fillText("NÚCLEO REINICIADO · O.R.O.S. v2 ONLINE", 0, 30);
          ctx.restore();
        }
      } else if (bootStyle === "dyson") {
        for (let i = 0; i < 6; i++) {
          ctx.save?.();
          ctx.translate?.(cx, cy);
          ctx.rotate?.(p * (i % 2 ? 2.4 : -2.4) + i * 0.45);
          ctx.beginPath();
          ctx.setLineDash?.([14 + i * 6, 10]);
          ctx.strokeStyle = i % 2 ? accent : accent2;
          ctx.globalAlpha = 0.35 + ease * 0.55;
          ctx.lineWidth = i === 0 ? 2.4 : 1.3;
          const rad = (52 + i * 26) * (0.45 + ease * 0.55);
          ctx.ellipse?.(0, 0, rad, rad * (0.42 + (i % 3) * 0.18), 0, 0, Math.PI * 2);
          ctx.stroke();
          ctx.restore?.();
        }
        ctx.beginPath();
        ctx.fillStyle = accent;
        ctx.globalAlpha = 0.9;
        ctx.arc(cx, cy, 10 + Math.sin(p * Math.PI) * 8, 0, Math.PI * 2);
        ctx.fill();
      } else if (bootStyle === "tesseract") {
        const verts = [];
        for (let i = 0; i < 16; i++) verts.push([i & 1 ? 1 : -1, i & 2 ? 1 : -1, i & 4 ? 1 : -1, i & 8 ? 1 : -1]);
        const a1 = p * Math.PI * 1.8;
        const a2 = p * Math.PI * 1.1;
        const proj = verts.map(([x, y, z, ww]) => {
          const nx = x * Math.cos(a1) - ww * Math.sin(a1);
          const nw = x * Math.sin(a1) + ww * Math.cos(a1);
          const ny = y * Math.cos(a2) - z * Math.sin(a2);
          const nz = y * Math.sin(a2) + z * Math.cos(a2);
          const d4 = 2.6 / (3.4 - nw);
          const d3 = 260 / (3.8 - nz * d4);
          return [cx + nx * d4 * d3 * ease, cy + ny * d4 * d3 * ease];
        });
        ctx.strokeStyle = accent;
        ctx.lineWidth = 1.4;
        ctx.globalAlpha = 0.78;
        for (let i = 0; i < 16; i++) {
          for (let j = i + 1; j < 16; j++) {
            const diff = i ^ j;
            if (diff && (diff & (diff - 1)) === 0) {
              ctx.beginPath();
              ctx.moveTo(proj[i][0], proj[i][1]);
              ctx.lineTo(proj[j][0], proj[j][1]);
              ctx.stroke();
            }
          }
        }
      } else if (bootStyle === "radar") {
        const maxR = Math.min(w, h) * 0.24;
        for (let r = 1; r <= 4; r++) {
          ctx.beginPath();
          ctx.strokeStyle = accent;
          ctx.globalAlpha = 0.22;
          ctx.arc(cx, cy, (maxR / 4) * r, 0, Math.PI * 2);
          ctx.stroke();
        }
        const sweep = p * Math.PI * 4 - Math.PI / 2;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.arc(cx, cy, maxR, sweep - 0.55, sweep);
        ctx.closePath();
        ctx.fillStyle = accent;
        ctx.globalAlpha = 0.22;
        ctx.fill();
        for (let b = 0; b < 7; b++) {
          const ba = b * 0.92;
          const br = maxR * (0.32 + (b % 4) * 0.18);
          ctx.beginPath();
          ctx.fillStyle = b % 2 ? accent : accent2;
          ctx.globalAlpha = p > b * 0.1 ? 0.9 : 0.1;
          ctx.arc(cx + Math.cos(ba) * br, cy + Math.sin(ba) * br, 3.5, 0, Math.PI * 2);
          ctx.fill();
        }
      } else if (bootStyle === "kernel") {
        const lines = [
          "[ OK ] Mounted Arch Linux / Hyprland Context",
          "[ OK ] Started OpenJarvis Agent Orchestrator",
          "[ OK ] Loaded Ollama CUDA Engine (qwen2.5:3b · GPU)",
          "[ OK ] Attached Obsidian Vault (/home/borges/minha-mente)",
          "[ OK ] Initialized Faster-Whisper Local STT",
          "[ OK ] Armed PipeWire Always-On Wake Daemon (OROS)",
          "[ OK ] Connected Antigravity CLI Coding Agent",
          "[READY] O.R.O.S. v2 Neural Workspace Online.",
        ];
        const visible = Math.max(1, Math.ceil(p * lines.length));
        ctx.font = "13px JetBrains Mono, monospace";
        const startX = Math.max(36, cx - 260);
        const startY = cy - (lines.length * 24) / 2;
        for (let i = 0; i < visible; i++) {
          const line = lines[i];
          ctx.fillStyle = line.startsWith("[READY]") ? accent : textCol;
          ctx.globalAlpha = i === visible - 1 ? 1 : 0.78;
          ctx.fillText?.(line, startX, startY + i * 26);
        }
      } else if (bootStyle === "decrypt") {
        const target = "O R O S   N E U R A L   C O R E";
        const chars = "01#$%@&*∆ΩΣλ◊▩▤▥▦▧▨▩";
        const gridRows = 14;
        const gridCols = 24;
        const cellW = w / gridCols;
        const cellH = h / gridRows;

        // Matriz de glifos caindo ao redor (estilo cripto/quantum)
        ctx.fillStyle = accent2;
        ctx.globalAlpha = 0.12;
        ctx.font = `600 ${Math.max(10, cellH * 0.85)}px JetBrains Mono, monospace`;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        for (let r = 0; r < gridRows; r++) {
          for (let c = 0; c < gridCols; c++) {
            const seed = (r * 13 + c * 7 + Math.floor(now / 60)) % chars.length;
            const yy = cellH * r + cellH / 2 + Math.sin(now * 0.002 + r) * 12;
            const isTargetZone = Math.abs(cy - yy) < cellH * 2 && Math.abs(cx - (cellW * c + cellW / 2)) < cellW * 2;
            ctx.globalAlpha = isTargetZone ? 0.0 : 0.10;
            ctx.fillStyle = isTargetZone ? "transparent" : accent2;
            ctx.fillText?.(chars[seed], cellW * c + cellW / 2, yy);
          }
        }

        // Linhas de decodização horizontal convergindo para o centro
        ctx.strokeStyle = accent;
        ctx.lineWidth = 1.2;
        for (let i = 0; i < 6; i++) {
          const yy = cy - 60 + i * 24;
          const len = ease * 340;
          ctx.beginPath();
          ctx.moveTo(cx - len, yy);
          ctx.lineTo(cx + len, yy);
          ctx.globalAlpha = 0.35 + (i % 2) * 0.15;
          ctx.stroke();
        }

        // Texto alvo com scramble quântico progressivo
        let out = "";
        for (let i = 0; i < target.length; i++) {
          if (target[i] === " ") out += " ";
          else if (p > (i / target.length) * 0.78) out += target[i];
          else out += chars[(i * 9 + Math.floor(now / 40)) % chars.length];
        }
        ctx.font = "700 28px JetBrains Mono, monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillStyle = accent;
        ctx.globalAlpha = 0.98;
        ctx.fillText?.(out, cx, cy - 10);

        // Barra de progresso de decriptação
        ctx.fillStyle = accent2;
        ctx.globalAlpha = 0.30;
        ctx.fillRect(cx - 200, cy + 34, 400 * ease, 3);
        ctx.fillStyle = accent;
        ctx.globalAlpha = 0.95;
        ctx.fillRect(cx - 200, cy + 34, 400 * ease, 3);

        ctx.textAlign = "start";
        ctx.textBaseline = "alphabetic";
      } else if (bootStyle === "lidar") {
        const maxR = Math.min(w, h) * 0.18;
        const scanY = cy - 150 + ease * 300;
        const rings = 6;
        // Varredura volumétrica com múltiplas varreduras concêntricas
        for (let r = 1; r <= rings; r++) {
          const rad = maxR * (r / rings);
          ctx.beginPath();
          ctx.strokeStyle = r % 2 === 0 ? accent2 : accent;
          ctx.lineWidth = 1.2;
          ctx.globalAlpha = 0.18 + (r / rings) * 0.25;
          ctx.arc(cx, cy, rad, 0, Math.PI * 2);
          ctx.stroke();
        }
        for (let row = -8; row <= 8; row++) {
          const ry = cy + row * 20;
          if (ry > scanY + 40) continue;
          ctx.beginPath();
          for (let col = -10; col <= 10; col++) {
            const x = cx + col * 22;
            const dist = Math.hypot(col * 22, row * 20);
            const dome = Math.max(0, 1 - dist / 200) * -40;
            const y = ry + dome;
            if (col === -10) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
          }
          ctx.strokeStyle = accent;
          ctx.globalAlpha = 0.5 + Math.sin(p * Math.PI + row * 0.3) * 0.2;
          ctx.lineWidth = 1.4;
          ctx.stroke();
        }
        // Laser de varredura principal
        ctx.strokeStyle = accent2;
        ctx.globalAlpha = 0.95;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(cx - 260, scanY);
        ctx.lineTo(cx + 260, scanY);
        ctx.stroke();
        // Ponto focal do laser
        ctx.fillStyle = "#ffffff";
        ctx.globalAlpha = 0.9;
        ctx.beginPath();
        ctx.arc(cx + Math.sin(p * Math.PI * 4) * 120, scanY, 4, 0, Math.PI * 2);
        ctx.fill();
      } else if (bootStyle === "fission") {
        const maxR = Math.min(w, h) * 0.22;
        for (const pt of seeds) {
          const r = ease * pt.r * 1.15;
          const x = cx + Math.cos(pt.a) * r;
          const y = cy + Math.sin(pt.a) * r;
          // Arco energético da partícula até o centro
          ctx.beginPath();
          ctx.moveTo(cx, cy);
          ctx.lineTo(x, y);
          ctx.strokeStyle = pt.sz > 2 ? accent : accent2;
          ctx.globalAlpha = (1 - p * 0.4) * 0.30;
          ctx.lineWidth = 1.5;
          ctx.stroke();
          // Partícula com rastro
          ctx.beginPath();
          ctx.fillStyle = accent;
          ctx.globalAlpha = 0.95;
          ctx.arc(x, y, pt.sz * 1.4, 0, Math.PI * 2);
          ctx.fill();
          // Brilho ao redor da partícula
          const g = ctx.createRadialGradient(x, y, 1, x, y, pt.sz * 4);
          g.addColorStop(0, accent);
          g.addColorStop(1, "transparent");
          ctx.fillStyle = g;
          ctx.globalAlpha = 0.5;
          ctx.beginPath();
          ctx.arc(x, y, pt.sz * 4, 0, Math.PI * 2);
          ctx.fill();
        }
        // Núcleo central pulsante
        const corePulse = 6 + Math.sin(p * Math.PI * 6) * 4;
        const gCore = ctx.createRadialGradient(cx, cy, 1, cx, cy, corePulse);
        gCore.addColorStop(0, "#ffffff");
        gCore.addColorStop(0.4, accent);
        gCore.addColorStop(1, "transparent");
        ctx.fillStyle = gCore;
        ctx.globalAlpha = 0.9;
        ctx.beginPath();
        ctx.arc(cx, cy, corePulse * 1.5, 0, Math.PI * 2);
        ctx.fill();
      } else if (bootStyle === "artemis-telemetry") {
        const pct = Math.round(ease * 100);
        ctx.strokeStyle = accent;
        ctx.lineWidth = 2;
        ctx.globalAlpha = 0.85;
        ctx.beginPath();
        ctx.arc(cx, cy - 28, 72, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * ease);
        ctx.stroke();

        ctx.strokeStyle = accent2;
        ctx.lineWidth = 1;
        ctx.globalAlpha = 0.32;
        ctx.setLineDash?.([4, 8]);
        ctx.beginPath();
        ctx.arc(cx, cy - 28, 92, p * 2, p * 2 + Math.PI * 1.6);
        ctx.stroke();
        ctx.setLineDash?.([]);

        ctx.textAlign = "center";
        ctx.font = "700 22px JetBrains Mono, monospace";
        ctx.fillStyle = textCol;
        ctx.globalAlpha = 0.95;
        ctx.fillText?.(`${pct}%`, cx, cy - 22);
        ctx.font = "600 10px JetBrains Mono, monospace";
        ctx.fillStyle = accent;
        ctx.fillText?.("ARTEMIS LAUNCH TELEMETRY // OROS-PRIME", cx, cy + 72);

        const checks = [
          "OPENJARVIS ORCHESTRATOR ..... NOMINAL",
          "OLLAMA CUDA ENGINE .......... ONLINE",
          "PIPEWIRE WAKE DAEMON ........ ARMED",
          "ANTIGRAVITY CLI (AGY) ....... READY",
        ];
        ctx.font = "500 11px JetBrains Mono, monospace";
        const visible = Math.floor(ease * (checks.length + 0.5));
        checks.slice(0, visible).forEach((line, idx) => {
          ctx.fillStyle = idx === visible - 1 ? accent : textCol;
          ctx.globalAlpha = idx === visible - 1 ? 0.95 : 0.65;
          ctx.fillText?.(line, cx, cy + 100 + idx * 18);
        });
        ctx.textAlign = "start";
      } else if (bootStyle === "monolith-slice") {
        const barW = Math.min(w * 0.62, 540) * ease;
        const g = ctx.createRadialGradient(cx, cy, 4, cx, cy, 240);
        g.addColorStop(0, accent);
        g.addColorStop(1, "transparent");
        ctx.fillStyle = g;
        ctx.globalAlpha = 0.25 * ease;
        ctx.fillRect(0, 0, w, h);

        ctx.fillStyle = accent;
        ctx.globalAlpha = 0.95;
        ctx.fillRect(cx - barW / 2, cy - 1, barW, 2);

        ctx.textAlign = "center";
        ctx.font = "700 44px Syne, Space Grotesk, sans-serif";
        ctx.fillStyle = textCol;
        ctx.globalAlpha = Math.min(1, ease * 1.3);
        ctx.fillText?.("O R O S", cx, cy - 22);
        ctx.font = "500 11px JetBrains Mono, monospace";
        ctx.fillStyle = accent2;
        ctx.globalAlpha = 0.85;
        ctx.fillText?.("MONOLITH NEURAL ARCHITECTURE", cx, cy + 28);
        ctx.textAlign = "start";
      } else if (bootStyle === "brutalist-bios") {
        const cell = 40;
        ctx.strokeStyle = textCol;
        ctx.globalAlpha = 0.06;
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (let x = 0; x < w; x += cell) {
          ctx.moveTo(x, 0);
          ctx.lineTo(x, h);
        }
        for (let y = 0; y < h; y += cell) {
          ctx.moveTo(0, y);
          ctx.lineTo(w, y);
        }
        ctx.stroke();

        const bx = Math.max(40, cx - 230);
        const by = cy - 95;
        ctx.strokeStyle = accent;
        ctx.globalAlpha = 0.85;
        ctx.lineWidth = 1.5;
        ctx.strokeRect?.(bx, by, 460, 190);

        const biosLines = [
          "IND.GRID // SECTOR_7 BIOS v2.8",
          "[01] MOUNTING OPENJARVIS RUNTIME ........ OK",
          "[02] BINDING GPU CUDA CONTEXT ........... OK",
          "[03] CALIBRATING AUDIO FFT MATRIX ....... OK",
          "[04] LOADING OBSIDIAN + FTS5 MEMORY ..... OK",
          "[05] AUTHORITY VERIFIED: SENHOR ......... OK",
        ];
        const count = Math.max(1, Math.floor(ease * (biosLines.length + 0.6)));
        ctx.font = "600 12px Fira Code, JetBrains Mono, monospace";
        biosLines.slice(0, count).forEach((ln, idx) => {
          ctx.fillStyle = idx === 0 || idx === count - 1 ? accent : textCol;
          ctx.globalAlpha = 0.92;
          ctx.fillText?.(ln, bx + 18, by + 32 + idx * 24);
        });
      } else if (bootStyle === "solaris") {
        const maxR = Math.min(w, h) * 0.26;
        // Anéis concêntricos carregando radialmente com rotação
        for (let ring = 0; ring < 7; ring++) {
          const rad = 36 + ring * 24;
          const rot = p * Math.PI * 2 * (ring % 2 === 0 ? 0.5 : -0.3);
          ctx.beginPath();
          ctx.strokeStyle = ring % 2 === 0 ? accent : accent2;
          ctx.lineWidth = ring === 2 ? 5 : 1.8;
          ctx.globalAlpha = 0.9 - ring * 0.1;
          ctx.arc(cx, cy, rad, -Math.PI / 2 + rot, -Math.PI / 2 + rot + Math.PI * 2 * Math.min(1, ease * (1.15 - ring * 0.06)));
          ctx.stroke();
        }
        // Núcleo solar brilhante
        const sunR = 14 + Math.sin(p * Math.PI * 4) * 4;
        const gSun = ctx.createRadialGradient(cx, cy, 1, cx, cy, sunR);
        gSun.addColorStop(0, "#ffffff");
        gSun.addColorStop(0.5, accent);
        gSun.addColorStop(1, "transparent");
        ctx.fillStyle = gSun;
        ctx.globalAlpha = 0.95;
        ctx.beginPath();
        ctx.arc(cx, cy, sunR * 2, 0, Math.PI * 2);
        ctx.fill();
        // Raios solares
        for (let s = 0; s < 12; s++) {
          const a = (s / 12) * Math.PI * 2 + p * 0.5;
          ctx.beginPath();
          ctx.moveTo(cx + Math.cos(a) * sunR * 2, cy + Math.sin(a) * sunR * 2);
          ctx.lineTo(cx + Math.cos(a) * maxR * 0.85, cy + Math.sin(a) * maxR * 0.85);
          ctx.strokeStyle = accent;
          ctx.globalAlpha = 0.25 + ease * 0.3;
          ctx.lineWidth = 2;
          ctx.stroke();
        }
        ctx.font = "600 14px JetBrains Mono, monospace";
        ctx.textAlign = "center";
        ctx.fillStyle = accent;
        ctx.globalAlpha = 0.95;
        ctx.fillText?.(`${Math.round(ease * 100)}%`, cx, cy + 5);
        ctx.textAlign = "start";
      } else {
        // synaptic Canvas default
        for (let i = 0; i < seeds.length; i++) {
          const pt = seeds[i];
          const r = pt.r * (1.15 - ease * 0.72);
          const ang = pt.a + ease * 1.2;
          const x = cx + Math.cos(ang) * r;
          const y = cy + Math.sin(ang) * r;
          ctx.beginPath();
          ctx.moveTo(cx, cy);
          ctx.lineTo(x, y);
          ctx.strokeStyle = i % 3 ? accent : accent2;
          ctx.globalAlpha = 0.25 * ease;
          ctx.stroke();
          ctx.beginPath();
          ctx.fillStyle = i % 3 ? accent : accent2;
          ctx.globalAlpha = 0.85;
          ctx.arc(x, y, pt.sz, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.beginPath();
        ctx.fillStyle = textCol;
        ctx.globalAlpha = 0.9;
        ctx.arc(cx, cy, 8 + ease * 10, 0, Math.PI * 2);
        ctx.fill();
      }

      ctx.globalAlpha = 1;
      if (p >= 1) {
        finish();
        return;
      }
      rafId = requestAnimationFrame(drawCanvasFrame);
    };

    rafId = requestAnimationFrame(drawCanvasFrame);
  });
}

function playKineticSplashBoot({ overlayEl, speed, store, fast, tasks }) {
  overlayEl.classList.remove("out");
  overlayEl.classList.toggle("splash-quick", Boolean(fast));
  overlayEl.innerHTML = `
    <div class="kinetic-bg-stage" aria-hidden="true">
      <div class="kinetic-grid"></div>
      <div class="kinetic-orb o1"></div>
      <div class="kinetic-orb o2"></div>
      <div class="kinetic-orb o3"></div>
    </div>
    <div class="kinetic-splash-stage">
      ${createOrosBrandMarkup({ size: "lg", interactive: true, subtitle: "ORBITAL REASONING & OPERATING SYSTEM · v2" })}
      <div class="kinetic-splash-bar" aria-hidden="true"><span></span></div>
      <p id="kinetic-splash-caption" class="kinetic-splash-text">SINCRONIZANDO NÚCLEO SINÁPTICO...</p>
      <button id="boot-skip-btn" type="button" class="btn btn-sm">Pular [ESC]</button>
    </div>
  `;

  const brandEl = overlayEl.querySelector(".oros-brand-anim");
  const captionEl = overlayEl.querySelector("#kinetic-splash-caption");
  const skipBtn = overlayEl.querySelector("#boot-skip-btn");

  const speedMul = fast ? 0.52 : speed === "cinematic" ? 1.25 : speed === "fast" ? 0.65 : 1.0;
  const userSpd = Math.max(0.5, Math.min(2.0, Number(store?.state?.prefs?.animSpeed || 1)));
  const brandCtrl = runOrosBrand(brandEl, {
    style: store?.state?.prefs?.brandKineticStyle || "orbital-roll",
    speed: userSpd / speedMul,
    force: !fast && !isBootReduced(store),
    store,
  });

  const captions = [
    "SINCRONIZANDO NÚCLEO SINÁPTICO...",
    "CALIBRANDO TOKENS OKLCH & FTS5...",
    "VERIFICANDO ÁUDIO E HARDWARE LOCAL...",
    "SISTEMAS NOMINAIS · PRONTO, SENHOR.",
  ];

  const timers = [];
  const ranTasks = new Set();
  const runTask = (i) => {
    if (ranTasks.has(i)) return;
    ranTasks.add(i);
    try {
      tasks[i]?.();
    } catch {
      // Non-fatal init task
    }
  };

  let stopScramble = null;
  let finished = false;

  const onBrandReplay = () => {
    if (finished) return;
    playSoundCue("click", store?.state?.prefs);
    runOrosBrand(brandEl, {
      style: store?.state?.prefs?.brandKineticStyle || "orbital-roll",
      speed: userSpd,
      force: true,
      store,
    });
  };
  brandEl?.addEventListener("click", onBrandReplay);

  const totalWait = isBootReduced(store)
    ? (fast ? 90 : 220)
    : Math.max(fast ? 720 : 1450, Math.min(3400, (brandCtrl.durationMs || 1800) + (fast ? 160 : 420)));

  return new Promise((resolve) => {
    const finish = () => {
      if (finished) return;
      finished = true;
      timers.forEach((id) => clearTimeout(id));
      stopScramble?.();
      brandCtrl.cancel?.();
      brandEl?.removeEventListener("click", onBrandReplay);
      skipBtn?.removeEventListener("click", finish);
      tasks.forEach((_, idx) => runTask(idx));

      const cleanup = () => {
        overlayEl.classList.add("hidden");
        overlayEl.classList.remove("out", "splash-quick");
        overlayEl.setAttribute("aria-hidden", "true");
        overlayEl.removeAttribute("data-boot-style");
        overlayEl.innerHTML = "";
        resolve();
      };

      if (isBootReduced(store)) {
        cleanup();
        return;
      }
      overlayEl.classList.add("out");
      timers.push(setTimeout(cleanup, 460));
    };

    skipBtn?.addEventListener("click", finish);

    tasks.forEach((_, idx) => {
      const at = Math.round((totalWait * 0.72 * idx) / Math.max(1, tasks.length));
      timers.push(setTimeout(() => runTask(idx), at));
    });

    captions.forEach((txt, idx) => {
      const at = Math.round((totalWait * 0.78 * idx) / captions.length);
      timers.push(
        setTimeout(() => {
          if (finished || !captionEl) return;
          stopScramble?.();
          stopScramble = scrambleReveal(captionEl, txt, { store, durationMs: 240 });
        }, at)
      );
    });

    timers.push(setTimeout(finish, totalWait));
  });
}

function playHybridKineticBoot({ overlayEl, style, speed, store, fast, tasks }) {
  overlayEl.classList.remove("out");
  overlayEl.classList.toggle("splash-quick", Boolean(fast));
  const subtitle =
    style === "neural-prism"
      ? "HOLOGRAPHIC PRISM MATRIX // QUANTUM BOOT"
      : "14.8 Hz CYMATIC HARMONIC LOCK // O.R.O.S. v2";
  const brandChoreo = style === "neural-prism" ? "quantum-assemble" : "supernova-coalesce";

  overlayEl.innerHTML = `
    <canvas id="hybrid-boot-canvas" class="boot-canvas" aria-hidden="true"></canvas>
    <div class="kinetic-splash-stage">
      ${createOrosBrandMarkup({ size: "lg", interactive: true, subtitle })}
      <div class="kinetic-splash-bar" aria-hidden="true"><span></span></div>
      <p id="kinetic-splash-caption" class="kinetic-splash-text">CALIBRANDO RESSONÂNCIA DO NÚCLEO...</p>
      <button id="boot-skip-btn" type="button" class="btn btn-sm">Pular [ESC]</button>
    </div>
  `;

  const canvas = overlayEl.querySelector("#hybrid-boot-canvas");
  const ctx = canvas?.getContext?.("2d");
  const brandEl = overlayEl.querySelector(".oros-brand-anim");
  const captionEl = overlayEl.querySelector("#kinetic-splash-caption");
  const skipBtn = overlayEl.querySelector("#boot-skip-btn");

  const w = (typeof window !== "undefined" ? window.innerWidth : 1280) || 1280;
  const h = (typeof window !== "undefined" ? window.innerHeight : 720) || 720;
  if (canvas && ctx) {
    const ratio = Math.min(typeof window !== "undefined" ? window.devicePixelRatio || 1 : 1, 2);
    canvas.width = Math.floor(w * ratio);
    canvas.height = Math.floor(h * ratio);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  }

  const cs = getComputedStyle(document.documentElement);
  const accent = cs.getPropertyValue("--accent-hex").trim() || "#00f0ff";
  const accent2 = cs.getPropertyValue("--secondary-hex").trim() || "#0077ff";

  const speedMul = fast ? 0.55 : speed === "cinematic" ? 1.25 : speed === "fast" ? 0.65 : 1.0;
  const userSpd = Math.max(0.5, Math.min(2.0, Number(store?.state?.prefs?.animSpeed || 1)));
  const brandCtrl = runOrosBrand(brandEl, {
    style: brandChoreo,
    speed: userSpd / speedMul,
    force: !fast && !isBootReduced(store),
    store,
  });

  const captions =
    style === "neural-prism"
      ? ["PROJETANDO TÚNEL HEXAGONAL 3D...", "ALINHANDO VETORES OKLCH...", "NÚCLEO SINÁPTICO LOCKED · SENHOR."]
      : ["SINTONIZANDO ONDA CIMÁTICA 14.8 Hz...", "SINCRONIZANDO PIPEWIRE & VAULT...", "RESSONÂNCIA ESTABILIZADA · PRONTO."];

  const timers = [];
  const ranTasks = new Set();
  const runTask = (i) => {
    if (ranTasks.has(i)) return;
    ranTasks.add(i);
    try {
      tasks[i]?.();
    } catch {
      // Non-fatal
    }
  };

  let finished = false;
  let rafId = null;
  let stopScramble = null;
  const start = performance.now();

  const drawBg = (now) => {
    if (finished || !ctx) return;
    const t = (now - start) * 0.001;
    ctx.clearRect(0, 0, w, h);
    const cx = w * 0.5;
    const cy = h * 0.5;

    if (style === "neural-prism") {
      for (let ring = 0; ring < 9; ring++) {
        const z = ((ring / 9 + t * 0.35) % 1);
        const rad = Math.pow(z, 1.55) * Math.max(w, h) * 0.62;
        const rot = t * (ring % 2 === 0 ? 0.3 : -0.22) + ring * 0.2;
        ctx.beginPath();
        for (let s = 0; s <= 6; s++) {
          const a = (s / 6) * Math.PI * 2 + rot;
          const x = cx + Math.cos(a) * rad;
          const y = cy + Math.sin(a) * rad;
          if (s === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.strokeStyle = ring % 2 === 0 ? accent : accent2;
        ctx.globalAlpha = (1 - z) * 0.48;
        ctx.lineWidth = 1.6;
        ctx.stroke();
      }
    } else {
      for (let layer = 0; layer < 5; layer++) {
        const rBase = 70 + layer * 54;
        ctx.beginPath();
        for (let i = 0; i <= 180; i++) {
          const th = (i / 180) * Math.PI * 2;
          const r = rBase + Math.sin((6 + layer) * th + t * (1.8 + layer * 0.3)) * (14 + layer * 3);
          const x = cx + Math.cos(th) * r;
          const y = cy + Math.sin(th) * r;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.closePath();
        ctx.strokeStyle = layer % 2 === 0 ? accent : accent2;
        ctx.globalAlpha = 0.44 - layer * 0.07;
        ctx.lineWidth = 1.5;
        ctx.stroke();
      }
    }
    ctx.globalAlpha = 1;
    rafId = requestAnimationFrame(drawBg);
  };

  if (ctx && !isBootReduced(store)) {
    rafId = requestAnimationFrame(drawBg);
  }

  const totalWait = isBootReduced(store)
    ? (fast ? 90 : 220)
    : Math.max(fast ? 720 : 1450, Math.min(3200, (brandCtrl.durationMs || 1600) + (fast ? 140 : 380)));

  return new Promise((resolve) => {
    const finish = () => {
      if (finished) return;
      finished = true;
      if (rafId) cancelAnimationFrame(rafId);
      timers.forEach((id) => clearTimeout(id));
      stopScramble?.();
      brandCtrl.cancel?.();
      skipBtn?.removeEventListener("click", finish);
      tasks.forEach((_, idx) => runTask(idx));

      const cleanup = () => {
        overlayEl.classList.add("hidden");
        overlayEl.classList.remove("out", "splash-quick");
        overlayEl.setAttribute("aria-hidden", "true");
        overlayEl.removeAttribute("data-boot-style");
        overlayEl.innerHTML = "";
        resolve();
      };
      if (isBootReduced(store)) {
        cleanup();
        return;
      }
      overlayEl.classList.add("out");
      timers.push(setTimeout(cleanup, 440));
    };

    skipBtn?.addEventListener("click", finish);
    tasks.forEach((_, idx) => {
      const at = Math.round((totalWait * 0.72 * idx) / Math.max(1, tasks.length));
      timers.push(setTimeout(() => runTask(idx), at));
    });
    captions.forEach((txt, idx) => {
      const at = Math.round((totalWait * 0.72 * idx) / captions.length);
      timers.push(
        setTimeout(() => {
          if (finished || !captionEl) return;
          stopScramble?.();
          stopScramble = scrambleReveal(captionEl, txt, { store, durationMs: 240 });
        }, at)
      );
    });
    timers.push(setTimeout(finish, totalWait));
  });
}

export function playBootSequence({ overlayEl, bootStyle = "orbital-kinetic", speed = "balanced", store = null, fast = false, tasks = [] }) {
  const style = bootStyle || "orbital-kinetic";
  if (!overlayEl || style === "none") {
    try {
      tasks.forEach((fn) => fn?.());
    } catch {
      // Non-fatal init task
    }
    return Promise.resolve();
  }

  overlayEl.classList.remove("hidden");
  overlayEl.setAttribute("aria-hidden", "false");
  overlayEl.setAttribute("data-boot-style", style);
  playSoundCue("boot", store?.state?.prefs);

  if (style === "orbital-kinetic") {
    return playKineticSplashBoot({ overlayEl, speed, store, fast, tasks });
  }

  if (style === "neural-prism" || style === "cymatic-ignition") {
    return playHybridKineticBoot({ overlayEl, style, speed, store, fast, tasks });
  }

  if (CANVAS_BOOT_IDS.has(style)) {
    return playCanvasBootSequence({ overlayEl, bootStyle: style, speed, store, fast, tasks });
  }

  const stepsData = [
    { code: "KERN", msg: "Inicializando consciência operacional O.R.O.S.", detail: "Systemd user slice · PipeWire link", state: "idle", pct: 18, run: tasks[0] },
    { code: "TOKN", msg: "Calibrando tokens OKLCH e geometria HUD", detail: "Render pipeline 60 FPS · Primária + Secundária", state: "attention", pct: 42, run: tasks[1] },
    { code: "VAULT", msg: "Sincronizando memória FTS5 e Vault Obsidian", detail: "/home/borges/minha-mente · 128 notas indexadas", state: "thinking", pct: 68, run: tasks[2] },
    { code: "GPU", msg: "Verificando GPU local e Guardian", detail: "Estado atualizado a partir da máquina", state: "executing", pct: 88, run: tasks[3] },
    { code: "LOCK", msg: "Todos os subsistemas nominais. Pronto para servir.", detail: "OROS LIFE STATE ENGINE · 14.8 Hz LOCKED", state: "idle", pct: 100, run: tasks[4] },
  ];

  const activeSteps = fast ? [stepsData[0], stepsData[2], stepsData[4]] : stepsData;
  const speedMap = { cinematic: 460, balanced: 290, fast: 150 };
  const stepDelay = fast ? 140 : speedMap[speed] || 290;

  if (style === "bios-terminal") {
    overlayEl.innerHTML = `
      <div class="boot-stage boot-stage-terminal">
        <div class="boot-terminal-box">
          <div class="boot-term-head">
            <span class="mono" style="color:var(--accent);">O.R.O.S. ARCH/KERNEL BOOTLOADER v2.4</span>
            <span class="badge badge-secondary">TTY1 · LOCAL</span>
          </div>
          <div id="boot-term-lines" class="boot-term-lines mono"></div>
          <div class="boot-progress-wrap">
            <div class="boot-progress-track"><div id="boot-progress-fill" class="boot-progress-fill"></div></div>
            <span id="boot-pct-label" class="mono" style="font-size:var(--text-xs);color:var(--accent);">0%</span>
          </div>
        </div>
        <button id="boot-skip-btn" type="button" class="btn btn-sm">Pular [ESC]</button>
      </div>
    `;
  } else if (style === "iris-aperture") {
    overlayEl.innerHTML = `
      <div class="boot-iris-top"></div>
      <div class="boot-iris-bottom"></div>
      <div class="boot-iris-beam"></div>
      <div class="boot-stage boot-stage-iris">
        <div class="boot-core-wrap boot-core-hud">
          <svg id="boot-core-svg" style="width:100%;height:100%;" role="img" aria-label="Núcleo O.R.O.S."></svg>
        </div>
        <div class="boot-copy">
          <span class="mono kicker" style="color:var(--secondary);">OPTICAL APERTURE // CALIBRAÇÃO</span>
          <p id="boot-caption" class="boot-status">Abrindo câmara neural...</p>
          <div class="boot-progress-wrap" style="max-width:340px;">
            <div class="boot-progress-track"><div id="boot-progress-fill" class="boot-progress-fill"></div></div>
            <span id="boot-pct-label" class="mono" style="font-size:var(--text-xs);color:var(--accent);">0%</span>
          </div>
          <button id="boot-skip-btn" type="button" class="btn btn-sm">Pular [ESC]</button>
        </div>
      </div>
    `;
  } else if (style === "waveform-lock") {
    const bars = Array.from({ length: 24 }, (_, i) => `<span class="boot-wave-bar" style="--wb-i:${i};"></span>`).join("");
    overlayEl.innerHTML = `
      <div class="boot-stage">
        <div class="boot-core-wrap" style="width:300px;height:300px;">
          <svg id="boot-core-svg" style="width:100%;height:100%;" role="img" aria-label="Sintonia acústica do núcleo"></svg>
        </div>
        <div class="boot-wave-row" aria-hidden="true">${bars}</div>
        <div class="boot-copy">
          <span class="mono kicker" style="color:var(--accent);">ACOUSTIC CARRIER // 14.8 Hz</span>
          <p id="boot-caption" class="boot-status">Sintonizando portadora vocal...</p>
          <ul id="boot-steps" class="boot-steps"></ul>
          <button id="boot-skip-btn" type="button" class="btn btn-sm">Pular [ESC]</button>
        </div>
      </div>
    `;
  } else {
    const showHudRings = style === "jarvis-hud";
    overlayEl.innerHTML = `
      <div class="boot-stage">
        <div class="boot-core-wrap ${showHudRings ? "boot-core-hud" : ""}">
          ${
            showHudRings
              ? `<div class="boot-hud-ring boot-hud-ring-outer" aria-hidden="true"></div>
                 <div class="boot-hud-ring boot-hud-ring-inner" aria-hidden="true"></div>
                 <span class="boot-hud-tag boot-hud-tl mono">SYS // MARK-II</span>
                 <span class="boot-hud-tag boot-hud-tr mono" id="boot-pct-label">00%</span>`
              : ""
          }
          <svg id="boot-core-svg" style="width:100%;height:100%;" role="img" aria-label="Inicialização do Núcleo O.R.O.S."></svg>
        </div>
        <div class="boot-copy">
          <span class="mono kicker" style="color:var(--accent);">O.R.O.S. // ${showHudRings ? "JARVIS IGNITION" : "LIFE STATE ENGINE"}</span>
          <p id="boot-caption" class="boot-status">Inicializando consciência operacional...</p>
          ${
            showHudRings
              ? `<div class="boot-progress-wrap" style="max-width:380px;"><div class="boot-progress-track"><div id="boot-progress-fill" class="boot-progress-fill"></div></div></div>`
              : ""
          }
          <ul id="boot-steps" class="boot-steps"></ul>
          <button id="boot-skip-btn" type="button" class="btn btn-sm">Pular [ESC]</button>
        </div>
      </div>
    `;
  }

  const svgEl = overlayEl.querySelector("#boot-core-svg");
  const statusEl = overlayEl.querySelector("#boot-caption");
  const stepsEl = overlayEl.querySelector("#boot-steps");
  const termLinesEl = overlayEl.querySelector("#boot-term-lines");
  const fillEl = overlayEl.querySelector("#boot-progress-fill");
  const pctEl = overlayEl.querySelector("#boot-pct-label");
  const skipBtn = overlayEl.querySelector("#boot-skip-btn");

  const core = svgEl ? mountOrosCore(svgEl, { initialState: "idle", preset: store?.state?.prefs?.corePreset || "full" }) : null;

  let finished = false;
  let timerId = null;

  return new Promise((resolve) => {
    const finish = () => {
      if (finished) return;
      finished = true;
      clearTimeout(timerId);
      activeSteps.forEach((st) => {
        if (!st._ran) {
          st._ran = true;
          try {
            st.run?.();
          } catch {
            // Non-fatal
          }
        }
      });
      skipBtn?.removeEventListener("click", finish);
      overlayEl.classList.add("hidden");
      overlayEl.setAttribute("aria-hidden", "true");
      overlayEl.removeAttribute("data-boot-style");
      core?.destroy();
      resolve();
    };

    skipBtn?.addEventListener("click", finish);

    let idx = 0;
    const advance = () => {
      if (finished) return;
      const step = activeSteps[idx];
      if (!step) {
        finish();
        return;
      }
      if (!step._ran) {
        step._ran = true;
        try {
          step.run?.();
        } catch {
          // Non-fatal init hook
        }
      }

      core?.setState(step.state);
      if (idx === activeSteps.length - 1) core?.ping();
      if (statusEl) statusEl.textContent = step.msg;
      if (fillEl) fillEl.style.width = `${step.pct}%`;
      if (pctEl) pctEl.textContent = `${String(step.pct).padStart(2, "0")}%`;

      if (termLinesEl) {
        const div = document.createElement("div");
        div.className = "boot-term-line";
        div.innerHTML = `<span style="color:var(--state-success);">[  OK  ]</span> <span>[${step.code}]</span> <span>${escHtml(step.msg)}</span> <span style="color:var(--text-muted);">${escHtml(step.detail)}</span>`;
        termLinesEl.appendChild(div);
      }

      if (stepsEl) {
        stepsEl.innerHTML = activeSteps
          .map((s, sIdx) => {
            const stateCls = sIdx < idx ? "done" : sIdx === idx ? "active" : "";
            return `<li class="boot-step ${stateCls}"><span class="boot-step-dot"></span><span>[${s.code}] ${escHtml(s.msg)}</span></li>`;
          })
          .join("");
      }

      idx += 1;
      timerId = setTimeout(advance, idx === activeSteps.length ? (fast ? 180 : 340) : stepDelay);
    };

    advance();
  });
}

export function playOrganicBoot(opts = {}) {
  return playBootSequence({
    overlayEl: opts.overlayEl,
    bootStyle: opts.bootId || "synaptic-pulse",
    speed: opts.speed || "balanced",
    store: opts.store || null,
    fast: opts.fast || false,
    tasks: opts.tasks || [],
  });
}

export function openWelcomeScreen({ overlayEl, store, lifeState, onEnter }) {
  if (!overlayEl) {
    onEnter?.("dashboard");
    return () => {};
  }

  const s = store.state;
  const p = s.prefs;
  const dc = s.dashboardConfig || {};
  const style = p.welcomeStyle || "jarvis-cockpit";
  const now = new Date();
  const greeting = greetingForNow(dc);
  const operator = dc.operatorName || "Senhor";
  const pendingCount = store.getPendingTasksCount();
  const runningCount = s.tasks.filter((t) => t.state === "running").length;
  const notesCount = s.notes.length;

  overlayEl.classList.remove("hidden");
  overlayEl.setAttribute("aria-hidden", "false");
  overlayEl.setAttribute("data-welcome-style", style);

  const coreBlock = `
    <div class="welcome-core-wrap welcome-stagger" style="--w-delay:0ms;" id="welcome-core-trigger" title="Clique para entrar no painel · Arraste para girar 3D">
      <div class="welcome-reticle welcome-reticle-outer" aria-hidden="true"></div>
      <div class="welcome-reticle welcome-reticle-inner" aria-hidden="true"></div>
      <svg id="welcome-core-svg" style="width:100%;height:100%;" role="img" aria-label="Núcleo de boas-vindas O.R.O.S."></svg>
    </div>
  `;

  const briefingCards = `
    <div class="welcome-briefing-grid welcome-stagger" style="--w-delay:240ms;">
      <div class="welcome-stat-tile">
        <span class="kicker">TAREFAS ATIVAS</span>
        <strong class="kpi-value tabular" data-countup="${runningCount}" data-decimals="0">${runningCount}</strong>
        <span class="mono" style="font-size:10px;color:var(--accent);">${pendingCount} na fila Guardian</span>
      </div>
      <div class="welcome-stat-tile">
        <span class="kicker">WORKSPACES /DEV</span>
        <strong class="kpi-value tabular" data-countup="${s.projects.length}" data-decimals="0">${s.projects.length}</strong>
        <span class="mono" style="font-size:10px;color:var(--secondary);">oros · spector · vault</span>
      </div>
      <div class="welcome-stat-tile">
        <span class="kicker">VAULT OBSIDIAN</span>
        <strong class="kpi-value tabular" data-countup="${notesCount}" data-decimals="0">${notesCount}</strong>
        <span class="mono" style="font-size:10px;color:var(--state-success);">FTS5 indexado</span>
      </div>
      <div class="welcome-stat-tile">
        <span class="kicker">GPU &amp; MODELO</span>
        <strong class="kpi-value tabular" data-countup="${s.hardware.vramUsedGb}" data-decimals="1" data-suffix=" GB">${s.hardware.vramUsedGb} GB</strong>
        <span class="mono" style="font-size:10px;color:var(--text-soft);">${s.hardware.gpuName || "GPU local indisponível"} · ${s.hardware.activeModel || "modelo não detectado"}</span>
      </div>
    </div>
  `;

  const actionButtons = `
    <div class="welcome-actions welcome-stagger" style="--w-delay:320ms;">
      <button type="button" data-welcome-go="dashboard" class="btn btn-primary">
        <span class="material-symbols-outlined" aria-hidden="true">space_dashboard</span>
        <span>Entrar no Dashboard</span>
      </button>
      <button type="button" data-welcome-go="immersion" class="btn btn-secondary">
        <span class="material-symbols-outlined" aria-hidden="true">orbit</span>
        <span>Câmara de Imersão</span>
      </button>
      <button type="button" data-welcome-go="focus" class="btn">
        <span class="material-symbols-outlined" aria-hidden="true">center_focus_strong</span>
        <span>Modo Focus</span>
      </button>
      <button type="button" data-welcome-go="command" class="btn btn-ghost">
        <span class="material-symbols-outlined" aria-hidden="true">terminal</span>
        <span>Terminal</span>
      </button>
    </div>
  `;

  const atmosphericBg = `
    <div class="kinetic-bg-stage" aria-hidden="true">
      <div class="kinetic-grid"></div>
      <div class="kinetic-orb o1"></div>
      <div class="kinetic-orb o2"></div>
      <div class="kinetic-orb o3"></div>
    </div>
  `;

  const brandSignature = `
    <div class="welcome-brand-row welcome-stagger" style="--w-delay:20ms;">
      ${createOrosBrandMarkup({ size: "sm", interactive: true })}
    </div>
  `;

  if (style === "briefing-wall") {
    overlayEl.innerHTML = `
      ${atmosphericBg}
      <div class="welcome-stage welcome-stage-wall">
        <div class="welcome-wall-left">
          ${brandSignature}
          ${coreBlock}
          <div class="welcome-stagger" style="--w-delay:120ms;text-align:center;">
            <div id="welcome-clock" class="welcome-clock flip-clock mono tabular"></div>
            <div class="mono" style="font-size:var(--text-xs);color:var(--text-muted);">${formatDatePt(now)}</div>
          </div>
        </div>
        <div class="welcome-wall-right">
          <div class="welcome-stagger" style="--w-delay:140ms;">
            <span id="welcome-badge-fx" class="badge badge-accent welcome-top-badge">O.R.O.S. COMMAND BRIEFING · 14.8 Hz</span>
            <h1 id="welcome-title-fx" class="welcome-title">${escHtml(greeting)}, ${escHtml(operator)}.</h1>
            <p id="welcome-sub-fx" class="welcome-sub fx-typing-line">${escHtml(dc.subtitle || "Todos os sistemas locais operacionais e sincronizados.")}</p>
          </div>
          ${briefingCards}
          ${actionButtons}
          <p class="mono welcome-stagger" style="--w-delay:400ms;margin:0;font-size:var(--text-2xs);color:var(--text-muted);">
            Pressione [ENTER] para abrir o Dashboard ou clique em um destino acima.
          </p>
        </div>
      </div>
    `;
  } else {
    overlayEl.innerHTML = `
      ${atmosphericBg}
      <div class="welcome-stage ${style === "minimal-orb" ? "welcome-stage-minimal" : ""}">
        ${brandSignature}
        <div class="welcome-top-meta welcome-stagger" style="--w-delay:40ms;">
          <span id="welcome-badge-fx" class="badge badge-accent welcome-top-badge">O.R.O.S. v2 · ONLINE</span>
          <span class="badge badge-secondary">ARCH LINUX · HYPRLAND</span>
          <span class="badge">SANDBOX LOCAL</span>
        </div>

        ${coreBlock}

        <div class="welcome-copy welcome-stagger" style="--w-delay:140ms;">
          <div id="welcome-clock" class="welcome-clock flip-clock mono tabular"></div>
          <div class="mono" style="font-size:var(--text-2xs);color:var(--text-muted);letter-spacing:0.1em;">${formatDatePt(now)}</div>
          <h1 id="welcome-title-fx" class="welcome-title">${escHtml(greeting)}, ${escHtml(operator)}.</h1>
          <p id="welcome-sub-fx" class="welcome-sub fx-typing-line">${escHtml(dc.subtitle || "Contexto operacional sincronizado. Todos os subsistemas prontos.")}</p>
        </div>

        ${style === "minimal-orb" ? "" : briefingCards}
        ${actionButtons}
      </div>
    `;
  }

  const reduced = isBootReduced(store);
  const welcomeBrandEl = overlayEl.querySelector(".oros-brand-anim");
  let brandCtrl = runOrosBrand(welcomeBrandEl, {
    style: p.brandKineticStyle || "orbital-roll",
    speed: p.animSpeed || 1.0,
    store,
  });
  const onReplayWelcomeBrand = () => {
    playSoundCue("click", p);
    brandCtrl.cancel?.();
    brandCtrl = runOrosBrand(welcomeBrandEl, {
      style: p.brandKineticStyle || "orbital-roll",
      speed: p.animSpeed || 1.0,
      force: true,
      store,
    });
  };
  welcomeBrandEl?.addEventListener("click", onReplayWelcomeBrand);

  const welcomeClockEl = overlayEl.querySelector("#welcome-clock");
  if (welcomeClockEl) updateFlipClock(welcomeClockEl, formatClock(now), store);
  const staggers = overlayEl.querySelectorAll(".welcome-stagger");
  if (!reduced && typeof overlayEl.animate === "function") {
    staggers.forEach((el) => {
      const delayStr = el.style.getPropertyValue("--w-delay") || "0ms";
      const delay = parseInt(delayStr, 10) || 0;
      el.animate(
        [
          { opacity: 0, transform: "translateY(16px) scale(0.97)" },
          { opacity: 1, transform: "translateY(0px) scale(1)" },
        ],
        { duration: 420, delay, easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "backwards" }
      );
    });
  }

  // Efeitos de escrita, decodificação e contagem na Tela de Boas-Vindas
  const fxCleanups = [];
  const badgeFxEl = overlayEl.querySelector("#welcome-badge-fx");
  const titleFxEl = overlayEl.querySelector("#welcome-title-fx");
  const subFxEl = overlayEl.querySelector("#welcome-sub-fx");
  if (badgeFxEl) fxCleanups.push(scrambleReveal(badgeFxEl, badgeFxEl.textContent, { store, durationMs: 360 }));
  if (titleFxEl) fxCleanups.push(typewriteOnce(titleFxEl, `${greeting}, ${operator}.`, { store, speedMs: 36, delayMs: 120 }));
  if (subFxEl) {
    fxCleanups.push(
      typeCycle(
        subFxEl,
        [
          dc.subtitle || "Contexto operacional sincronizado. Todos os subsistemas prontos.",
          `${s.hardware.gpuName || "GPU local indisponível"} · Modelo ${s.hardware.activeModel || "não detectado"}.`,
          `Vault Obsidian conectado · ${notesCount} notas indexadas em FTS5.`,
          `PipeWire full-duplex armado · Aguardando suas ordens, ${operator}.`,
        ],
        { store, typeMs: 34, deleteMs: 18, pauseMs: 2200, startDelayMs: 520 }
      )
    );
  }
  overlayEl.querySelectorAll("[data-countup]").forEach((el) => {
    const val = Number(el.getAttribute("data-countup"));
    const decimals = Number(el.getAttribute("data-decimals") || 0);
    const suffix = el.getAttribute("data-suffix") || "";
    fxCleanups.push(countUpNumber(el, val, { store, durationMs: 520, decimals, suffix }));
  });

  const coreSvg = overlayEl.querySelector("#welcome-core-svg");
  let exited = false;
  let core = null;
  let clockId = null;

  const dismiss = (route = "dashboard") => {
    if (exited) return;
    exited = true;
    clearInterval(clockId);
    brandCtrl.cancel?.();
    welcomeBrandEl?.removeEventListener("click", onReplayWelcomeBrand);
    fxCleanups.forEach((fn) => fn?.());
    document.removeEventListener("keydown", onKey);
    lifeState?.pulseAttention("Entrada via Tela de Boas-Vindas");

    const cleanupAndEnter = () => {
      core?.destroy();
      overlayEl.classList.add("hidden");
      overlayEl.setAttribute("aria-hidden", "true");
      overlayEl.innerHTML = "";
      onEnter?.(route);
    };

    if (!reduced && typeof overlayEl.animate === "function") {
      const outAnim = overlayEl.animate(
        [
          { opacity: 1, transform: "scale(1)" },
          { opacity: 0, transform: "scale(1.025)" },
        ],
        { duration: 220, easing: "cubic-bezier(0.3, 0, 1, 1)", fill: "forwards" }
      );
      outAnim.onfinish = () => {
        outAnim.cancel();
        cleanupAndEnter();
      };
    } else {
      cleanupAndEnter();
    }
  };

  if (coreSvg) {
    core = mountOrosCore(coreSvg, {
      initialState: lifeState?.getState?.() || "idle",
      preset: p.corePreset || "full",
      onClick: () => dismiss("dashboard"),
    });
  }

  playSoundCue("welcome", p);

  clockId = setInterval(() => {
    const el = overlayEl.querySelector("#welcome-clock");
    if (el) updateFlipClock(el, formatClock(new Date()), store);
  }, 1000);

  overlayEl.querySelectorAll("[data-welcome-go]").forEach((btn) => {
    btn.addEventListener("click", () => {
      playSoundCue("click", p);
      dismiss(btn.getAttribute("data-welcome-go") || "dashboard");
    });
  });

  const onKey = (e) => {
    if (e.key === "Enter" || e.key === "Escape") {
      e.preventDefault();
      dismiss("dashboard");
    }
  };
  document.addEventListener("keydown", onKey);

  return () => dismiss("dashboard");
}
