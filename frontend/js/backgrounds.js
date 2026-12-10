/* O.R.O.S. Living Environment Background Engine (32 Motores Canvas 2D: 13 v2 + 11 OROS Atual + 8 Generativos) */

export { playOrganicBoot } from "./boot-welcome.js";

export const BACKGROUND_MODES = [
  // HUD (7)
  { id: "grid", name: "Grade Orbital (Artemis)", cat: "HUD", desc: "Malha técnica com aura secundária reativa ao ponteiro." },
  { id: "orbital-blueprint", name: "Orbital Blueprint", cat: "HUD", desc: "Esquemático aeroespacial giratório com arcos de telemetria e estrelas sutis." },
  { id: "jarvis-arcs", name: "Arcos Holográficos JARVIS", cat: "HUD", desc: "Anéis concêntricos contra-rotativos com retículos de precisão." },
  { id: "hex-hive", name: "Colmeia Hexagonal Tática", cat: "HUD", desc: "Malha hexagonal iluminada pelo cursor e ondas secundárias." },
  { id: "brutalist-grid", name: "IND.GRID Scanner", cat: "HUD", desc: "Grade arquitetônica 1px com cruzes táticas e feixe de varredura contínuo." },
  { id: "radar", name: "Radar Sintético (SAR)", cat: "HUD", desc: "Varredura polar aeroespacial com anéis telemétricos." },
  { id: "matrix", name: "Cascata Quântica", cat: "HUD", desc: "Fluxo de glifos táticos e telemetria com lente de foco no cursor." },
  { id: "cymatic-grid", name: "Interferência Cimática", cat: "HUD", desc: "Duas fontes de ondas estacionárias (centro + cursor) criando padrões de interferência." },

  // Orgânico (11)
  { id: "constellation", name: "Constelação Sináptica 3D", cat: "Orgânico", desc: "Rede viva com magnetismo no cursor e pulsos ao clicar." },
  { id: "particles", name: "Partículas Bioluminescentes", cat: "Orgânico", desc: "Enxame flutuante dual-tone orgânico." },
  { id: "neural-matrix", name: "Fluxo Sináptico Vertical", cat: "Orgânico", desc: "Feixes verticais sutis de telemetria descendente." },
  { id: "aurora-mesh", name: "Aurora Volumétrica", cat: "Orgânico", desc: "Nuvens radiais lentas respirando entre primária e secundária." },
  { id: "aurora", name: "Aurora Boreal & Vento Solar", cat: "Orgânico", desc: "Véus luminosos polares ondulantes reativos ao ponteiro." },
  { id: "biolum", name: "Bioluminescência Abissal", cat: "Orgânico", desc: "Filamentos luminosos que reagem e florescem ao clique." },
  { id: "fireflies", name: "Vaga-lumes & Névoa", cat: "Orgânico", desc: "Enxame suave de luzes flutuantes com halos bokeh que seguem você." },
  { id: "caustics", name: "Cáusticas Ópticas", cat: "Orgânico", desc: "Refração luminosa aquática em malha interferométrica dinâmica." },
  { id: "ferrofluid", name: "Ferrofluido Magnético", cat: "Orgânico", desc: "Contornos orgânicos com picos harmônicos que se moldam magneticamente ao ponteiro." },
  { id: "boids-flock", name: "Enxame Sináptico Boids", cat: "Orgânico", desc: "Algoritmo de bando inteligente com drones geométricos que desviam e perseguem cliques." },
  { id: "sakura-embers", name: "Brasas & Pétalas 3D", cat: "Orgânico", desc: "Fragmentos luminosos em queda lenta com rotação 3D e corrente ascendente no cursor." },

  // Espacial (6)
  { id: "cyber-horizon", name: "Cyber Grid Horizon", cat: "Espacial", desc: "Malha de perspectiva 3D retro-futurista em movimento contínuo." },
  { id: "aurora-plasma", name: "Aurora Plasma (Arc)", cat: "Espacial", desc: "Orbes de luz líquida flutuantes e gradientes espaciais estilo Arc." },
  { id: "warp", name: "Motor de Dobra Warp", cat: "Espacial", desc: "Túnel hiperespacial que curva para o ponteiro e acelera no clique." },
  { id: "starfield-warp", name: "Campo Estelar Profundo", cat: "Espacial", desc: "Estrelas em 3 camadas de profundidade com paralaxe no cursor." },
  { id: "gravity-orbits", name: "Órbitas Gravitacionais", cat: "Espacial", desc: "Satélites com rastros luminosos orbitando o centro e o poço gravitacional do cursor." },
  { id: "metaballs", name: "Plasma Metaballs", cat: "Espacial", desc: "Esferas de luz líquida com fusão aditiva suave e atração magnética." },

  // Física (3)
  { id: "lorenz", name: "Atrator de Lorenz 3D", cat: "Física", desc: "Equação do caos em rotação 3D com pulsos energéticos contínuos." },
  { id: "flow-field", name: "Campo de Fluxo Perlin", cat: "Física", desc: "Filamentos luminosos fluindo em campo vetorial contínuo que redemoinha no cursor." },
  { id: "hypercube-4d", name: "Hipercubo Tesseract 4D", cat: "Física", desc: "Projeção real de um hipercubo 4D girando nos planos XW, YZ e ZW ao vivo." },

  // Minimal (4)
  { id: "topography", name: "Relevo Topográfico", cat: "Minimal", desc: "Isolinhas altimétricas vivas que se elevam sob o cursor." },
  { id: "swiss-dots", name: "Swiss Dot Matrix", cat: "Minimal", desc: "Matriz minimalista estilo Dieter Rams com ondas no cursor." },
  { id: "zen", name: "Jardim Zen & Ondas", cat: "Minimal", desc: "Linhas harmônicas com ondas expansivas a cada clique na tela." },
  { id: "solid", name: "Superfície Sólida (Foco)", cat: "Minimal", desc: "Fundo limpo sem animação para concentração máxima." },
];

export class OrosBackgroundEngine {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.mode = "grid";
    this.intensity = 0.55;
    this.speed = 1.0;
    this.lifeState = "idle";
    this.width = 0;
    this.height = 0;
    this.rafId = null;
    this._pointerRaf = null;
    this._lastDrawMs = 0;
    this.lastTime = 0;
    this.pointer = { x: window.innerWidth * 0.6, y: window.innerHeight * 0.35, down: false };
    this.targetPointer = { x: this.pointer.x, y: this.pointer.y };
    this.ripples = [];
    this.nodes = [];
    this.streams = [];
    this.stars = [];
    this.warpStars = [];
    this.fireflies = [];
    this.lorenzPts = [];
    this.flowAgents = [];
    this.orbiters = [];
    this.boids = [];
    this.metaballs = [];
    this.embers = [];
    this._seededSizes = {};
    this._glowSprites = new Map();
    this._causticsX = null;
    this._causticsY = null;
    this._osReducedMotion = false;
    if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
      const mql = window.matchMedia("(prefers-reduced-motion: reduce)");
      this._osReducedMotion = Boolean(mql.matches);
      const onMql = (e) => {
        this._osReducedMotion = Boolean(e.matches);
      };
      if (typeof mql.addEventListener === "function") mql.addEventListener("change", onMql);
      else if (typeof mql.addListener === "function") mql.addListener(onMql);
    }
    this._cachedColors = this._readColors();

    this.immersionMode = false;
    this._checkImmersion();
    setInterval(() => this._checkImmersion(), 1000);

    this._onResize = () => {
      this.resize();
      this._seed(this.mode);
      this.drawFrame(performance.now());
    };
    this._onPointerMove = (e) => {
      this.targetPointer.x = e.clientX;
      this.targetPointer.y = e.clientY;
      this.pointer.x = e.clientX;
      this.pointer.y = e.clientY;
      if (this.mode === "grid" || this.mode === "swiss-dots" || this.mode === "hex-hive") {
        if (!this._pointerRaf) {
          this._pointerRaf = requestAnimationFrame((now) => {
            this._pointerRaf = null;
            this.drawFrame(now);
          });
        }
      }
    };
    this._onPointerDown = (e) => {
      this.pointer.down = true;
      this.ripples.push({ x: e.clientX, y: e.clientY, born: performance.now(), strength: 1 });
      if (this.ripples.length > 8) this.ripples.shift();
    };
    this._onPointerUp = () => {
      this.pointer.down = false;
    };
    this._onVis = () => {
      if (document.hidden) this.stop();
      else this.start();
    };

    window.addEventListener("resize", this._onResize);
    window.addEventListener("pointermove", this._onPointerMove, { passive: true });
    window.addEventListener("pointerdown", this._onPointerDown, { passive: true });
    window.addEventListener("pointerup", this._onPointerUp, { passive: true });
    document.addEventListener("visibilitychange", this._onVis);

    this.resize();
    this._seed(this.mode);
    this.start();
  }

  _checkImmersion() {
    this.immersionMode = !!document.querySelector("[data-immersion-active]");
  }

  resize() {
    this.width = window.innerWidth || 1280;
    this.height = window.innerHeight || 720;
    this.canvas.width = this.width;
    this.canvas.height = this.height;
    this.ctx.setTransform(1, 0, 0, 1, 0, 0);
  }

  _seed(mode = this.mode) {
    const sizeKey = `${this.width}x${this.height}`;

    if ((mode === "constellation" || mode === "particles") && this._seededSizes.nodes !== sizeKey) {
      this._seededSizes.nodes = sizeKey;
      this.nodes = Array.from({ length: 64 }, () => ({
        x: Math.random() * this.width,
        y: Math.random() * this.height,
        z: 0.3 + Math.random() * 0.9,
        vx: (Math.random() - 0.5) * 0.42,
        vy: (Math.random() - 0.5) * 0.42,
        r: 1.1 + Math.random() * 1.7,
        phase: Math.random() * Math.PI * 2,
      }));
    }

    if (mode === "neural-matrix" && this._seededSizes.streams !== sizeKey) {
      this._seededSizes.streams = sizeKey;
      const cols = Math.max(18, Math.floor(this.width / 46));
      this.streams = Array.from({ length: cols }, (_, i) => ({
        x: (i + 0.5) * (this.width / cols),
        y: Math.random() * this.height,
        len: 48 + Math.random() * 110,
        vel: 0.7 + Math.random() * 1.6,
        sec: i % 3 === 0,
      }));
    }

    if (mode === "starfield-warp" && this._seededSizes.stars !== sizeKey) {
      this._seededSizes.stars = sizeKey;
      this.stars = Array.from({ length: 130 }, (_, i) => ({
        x: Math.random() * this.width,
        y: Math.random() * this.height,
        layer: (i % 3) + 1,
        r: 0.6 + (i % 3) * 0.65,
        twinkle: Math.random() * Math.PI * 2,
      }));
    }

    if ((mode === "orbital-blueprint" || mode === "warp") && this._seededSizes.warpStars !== sizeKey) {
      this._seededSizes.warpStars = sizeKey;
      this.warpStars = Array.from({ length: 150 }, () => ({
        x: (Math.random() - 0.5) * 2.2,
        y: (Math.random() - 0.5) * 2.2,
        z: Math.random() * 0.95 + 0.05,
      }));
    }

    if (mode === "fireflies" && this._seededSizes.fireflies !== sizeKey) {
      this._seededSizes.fireflies = sizeKey;
      this.fireflies = Array.from({ length: 56 }, (_, i) => ({
        x: Math.random() * this.width,
        y: Math.random() * this.height,
        ang: Math.random() * Math.PI * 2,
        spd: 0.25 + Math.random() * 0.55,
        r: 1.3 + (i % 4) * 0.85,
        phase: Math.random() * Math.PI * 2,
      }));
    }

    if (mode === "lorenz" && !this.lorenzPts.length) {
      this.lorenzPts = [];
      let lx = 0.1;
      let ly = 0;
      let lz = 0;
      const dt = 0.008;
      for (let i = 0; i < 420; i++) {
        const dx = 10 * (ly - lx);
        const dy = lx * (28 - lz) - ly;
        const dz = lx * ly - (8 / 3) * lz;
        lx += dx * dt;
        ly += dy * dt;
        lz += dz * dt;
        this.lorenzPts.push({ x: lx, y: ly, z: lz });
      }
    }

    if (mode === "flow-field" && this._seededSizes.flowAgents !== sizeKey) {
      this._seededSizes.flowAgents = sizeKey;
      this.flowAgents = Array.from({ length: 120 }, (_, i) => {
        const x = Math.random() * this.width;
        const y = Math.random() * this.height;
        return { x, y, px: x, py: y, spd: 0.7 + (i % 5) * 0.25, sec: i % 3 === 0 };
      });
    }

    if (mode === "gravity-orbits" && !this.orbiters.length) {
      this.orbiters = Array.from({ length: 26 }, (_, i) => ({
        r: 70 + (i % 10) * 34,
        ang: (i / 26) * Math.PI * 2,
        spd: (i % 2 === 0 ? 1 : -1) * (0.25 + (i % 6) * 0.08),
        tilt: 0.45 + (i % 4) * 0.12,
        sz: 1.6 + (i % 3) * 0.9,
        sec: i % 3 === 0,
      }));
    }

    if (mode === "boids-flock" && this._seededSizes.boids !== sizeKey) {
      this._seededSizes.boids = sizeKey;
      this.boids = Array.from({ length: 42 }, (_, i) => {
        const ang = Math.random() * Math.PI * 2;
        return {
          x: Math.random() * this.width,
          y: Math.random() * this.height,
          vx: Math.cos(ang) * 1.4,
          vy: Math.sin(ang) * 1.4,
          sec: i % 3 === 0,
        };
      });
    }

    if (mode === "metaballs" && this._seededSizes.metaballs !== sizeKey) {
      this._seededSizes.metaballs = sizeKey;
      this.metaballs = Array.from({ length: 9 }, (_, i) => ({
        x: Math.random() * this.width,
        y: Math.random() * this.height,
        vx: (Math.random() - 0.5) * 0.9,
        vy: (Math.random() - 0.5) * 0.9,
        r: 70 + (i % 4) * 36,
        sec: i % 2 === 1,
      }));
    }

    if (mode === "sakura-embers" && this._seededSizes.embers !== sizeKey) {
      this._seededSizes.embers = sizeKey;
      this.embers = Array.from({ length: 46 }, (_, i) => ({
        x: Math.random() * this.width,
        y: Math.random() * this.height,
        vy: 0.35 + (i % 5) * 0.16,
        vx: (Math.random() - 0.5) * 0.35,
        phase: Math.random() * Math.PI * 2,
        sz: 3 + (i % 4) * 1.4,
        sec: i % 3 === 0,
      }));
    }
  }

  setConfig(mode, intensityPct, speedMult) {
    const nextMode = mode === "none" ? "solid" : mode || "grid";
    const nextIntensity = Math.max(0, Math.min(1, Number(intensityPct ?? 55) / 100));
    const nextSpeed = Math.max(0.2, Math.min(2.5, Number(speedMult ?? 1.0)));
    const modeChanged = nextMode !== this.mode;
    const changed = modeChanged || nextIntensity !== this.intensity || nextSpeed !== this.speed;
    this.mode = nextMode;
    this.intensity = nextIntensity;
    this.speed = nextSpeed;
    this._updateColorsCache();
    if (!changed) return;

    this.stop();
    if (this.mode === "solid") {
      this.ctx.clearRect(0, 0, this.width, this.height);
    } else {
      this._seed(this.mode);
      this.drawFrame(performance.now());
      this.start();
    }
  }

  refresh() {
    this._updateColorsCache();
    if (this._reducedMotion()) {
      this.stop();
    } else if (!this.rafId && this.mode !== "solid" && this.mode !== "grid" && this.mode !== "swiss-dots") {
      this.start();
    }
    this.drawFrame(performance.now());
  }

  setLifeState(nextState) {
    this.lifeState = nextState || "idle";
    this._updateColorsCache();
    this.drawFrame(performance.now());
  }

  _updateColorsCache() {
    this._cachedColors = this._readColors();
  }

  _readColors() {
    const s = getComputedStyle(document.documentElement);
    const themeAccent = s.getPropertyValue("--accent-hex").trim() || "#00f0ff";
    const themeSec = s.getPropertyValue("--secondary-hex").trim() || "#0077ff";
    const themeId = document.documentElement.getAttribute("data-theme") || "";
    const light = document.documentElement.getAttribute("data-scheme") === "light" || ["paper-ink", "minimal-light"].includes(themeId);
    const stateColors = {
      listening: ["#00ffaa", "#00b894"],
      thinking: ["#ffaa00", "#ff5500"],
      executing: ["#38bdf8", themeSec],
      communicating: ["#b84dff", "#ff2a85"],
      alert: ["#ffaa00", "#ff4422"],
      error: ["#ff4d6d", "#991b1b"],
      offline: ["#64748b", "#334155"],
    };
    const pair = stateColors[this.lifeState];
    return {
      accent: pair ? pair[0] : themeAccent,
      secondary: pair ? pair[1] : themeSec,
      light,
    };
  }

  _getGlowSprite(color) {
    let spr = this._glowSprites.get(color);
    if (spr) return spr;
    if (this._glowSprites.size >= 8) {
      const firstKey = this._glowSprites.keys().next().value;
      this._glowSprites.delete(firstKey);
    }
    const c = document.createElement("canvas");
    c.width = 64;
    c.height = 64;
    const sctx = c.getContext("2d");
    const g = sctx.createRadialGradient(32, 32, 1, 32, 32, 32);
    g.addColorStop(0, color);
    g.addColorStop(0.45, color);
    g.addColorStop(1, "transparent");
    sctx.fillStyle = g;
    sctx.fillRect(0, 0, 64, 64);
    this._glowSprites.set(color, c);
    return c;
  }

  _reducedMotion() {
    return (
      document.documentElement.getAttribute("data-reduced-motion") === "on" ||
      document.documentElement.getAttribute("data-anim-level") === "off" ||
      this._osReducedMotion
    );
  }

  drawFrame(now) {
    const ctx = this.ctx;
    const w = this.width;
    const h = this.height;
    ctx.clearRect(0, 0, w, h);
    if (this.mode === "solid" || this.intensity <= 0.02) return;

    const { accent, secondary, light } = this._cachedColors || this._readColors();
    const neutral = light ? "#0f172a" : "#ffffff";
    const stateScale =
      this.lifeState === "offline" ? 0.25 : this.lifeState === "attention" ? 1.25 : this.lifeState === "thinking" ? 1.2 : 1.0;
    const alpha = (light ? 0.72 : 1.0) * this.intensity * stateScale;
    const reduced = this._reducedMotion();
    const dt = Math.min(0.05, Math.max(0.012, (now - (this.lastTime || now)) / 1000));
    this.lastTime = now;
    const t = reduced ? 0.8 : now * 0.001 * this.speed;
    this.ripples = this.ripples.filter((r) => now - r.born < 2200);

    ctx.save();

    if (this.mode === "grid") {
      const gx = this.pointer.x || w * 0.65;
      const gy = this.pointer.y || h * 0.25;
      const rad = ctx.createRadialGradient(gx, gy, 10, gx, gy, Math.max(w, h) * 0.45);
      rad.addColorStop(0, secondary);
      rad.addColorStop(0.5, accent);
      rad.addColorStop(1, "transparent");
      ctx.globalAlpha = 0.09 * alpha;
      ctx.fillStyle = rad;
      ctx.fillRect(0, 0, w, h);

      ctx.strokeStyle = accent;
      ctx.globalAlpha = 0.055 * alpha;
      ctx.lineWidth = 1;
      const step = 48;
      ctx.beginPath();
      for (let x = 0; x < w; x += step) {
        ctx.moveTo(x, 0);
        ctx.lineTo(x, h);
      }
      for (let y = 0; y < h; y += step) {
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
      }
      ctx.stroke();

      ctx.fillStyle = secondary;
      ctx.globalAlpha = 0.14 * alpha;
      for (let x = step; x < w; x += step * 3) {
        for (let y = step; y < h; y += step * 3) {
          ctx.fillRect(x - 1, y - 1, 2.5, 2.5);
        }
      }
      ctx.restore();
      return;
    }

    if (this.mode === "orbital-blueprint") {
      const mx = (this.pointer.x / Math.max(1, w) - 0.5) * 34;
      const my = (this.pointer.y / Math.max(1, h) - 0.5) * 34;
      for (let i = 0; i < 85; i++) {
        const s = this.warpStars[i % this.warpStars.length];
        const sx = (s.x * 0.45 + 0.5) * w + mx * s.z * 0.45;
        const sy = (s.y * 0.45 + 0.5) * h + my * s.z * 0.45;
        ctx.fillStyle = neutral;
        ctx.globalAlpha = (0.14 + 0.28 * Math.sin(t * 1.4 + i)) * alpha;
        ctx.beginPath();
        ctx.arc(sx, sy, 0.8 + s.z * 0.9, 0, Math.PI * 2);
        ctx.fill();
      }
      const rad = ctx.createRadialGradient(w * 0.56 + mx, h * 0.5 + my, 20, w * 0.56, h * 0.5, Math.max(w, h) * 0.55);
      rad.addColorStop(0, accent);
      rad.addColorStop(0.5, secondary);
      rad.addColorStop(1, "transparent");
      ctx.fillStyle = rad;
      ctx.globalAlpha = 0.12 * alpha;
      ctx.fillRect(0, 0, w, h);

      const cx = w * 0.56 + mx * 0.65;
      const cy = h * 0.52 + my * 0.65;
      const baseR = Math.min(w, h) * 0.34;
      ctx.translate(cx, cy);
      [0.65, 0.92, 1.22, 1.52].forEach((mult, idx) => {
        ctx.save();
        ctx.rotate(t * (idx % 2 === 0 ? 0.11 : -0.075) + idx);
        ctx.strokeStyle = idx % 2 === 0 ? accent : secondary;
        ctx.globalAlpha = (0.22 - idx * 0.03) * alpha;
        ctx.lineWidth = idx === 1 ? 1.3 : 0.85;
        ctx.setLineDash(idx % 2 === 0 ? [4, 10] : []);
        ctx.beginPath();
        ctx.ellipse(0, 0, baseR * mult, baseR * mult * (0.58 + idx * 0.08), -0.32, 0, Math.PI * 2);
        ctx.stroke();

        ctx.setLineDash([]);
        ctx.strokeStyle = accent;
        ctx.globalAlpha = 0.42 * alpha;
        ctx.lineWidth = 2.0;
        ctx.beginPath();
        ctx.ellipse(0, 0, baseR * mult, baseR * mult * (0.58 + idx * 0.08), -0.32, 0.2, 0.72);
        ctx.stroke();
        ctx.restore();
      });
      ctx.restore();
      return;
    }

    if (this.mode === "brutalist-grid") {
      const cell = 48;
      ctx.strokeStyle = neutral;
      ctx.globalAlpha = 0.085 * alpha;
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let x = 0; x < w; x += cell) {
        ctx.moveTo(x + 0.5, 0);
        ctx.lineTo(x + 0.5, h);
      }
      for (let y = 0; y < h; y += cell) {
        ctx.moveTo(0, y + 0.5);
        ctx.lineTo(w, y + 0.5);
      }
      ctx.stroke();

      ctx.strokeStyle = accent;
      ctx.globalAlpha = 0.36 * alpha;
      for (let x = cell * 2; x < w; x += cell * 4) {
        for (let y = cell * 2; y < h; y += cell * 4) {
          ctx.beginPath();
          ctx.moveTo(x - 4, y);
          ctx.lineTo(x + 4, y);
          ctx.moveTo(x, y - 4);
          ctx.lineTo(x, y + 4);
          ctx.stroke();
        }
      }

      const scanY = ((t * 95) % (h + 160)) - 80;
      const scanGrad = ctx.createLinearGradient(0, scanY - 48, 0, scanY + 2);
      scanGrad.addColorStop(0, "transparent");
      scanGrad.addColorStop(1, accent);
      ctx.fillStyle = scanGrad;
      ctx.globalAlpha = 0.16 * alpha;
      ctx.fillRect(0, scanY - 48, w, 50);
      ctx.fillStyle = secondary;
      ctx.globalAlpha = 0.52 * alpha;
      ctx.fillRect(0, scanY, w, 1.3);
      ctx.restore();
      return;
    }

    if (this.mode === "aurora-plasma") {
      const mx = (this.pointer.x / Math.max(1, w) - 0.5) * 44;
      const my = (this.pointer.y / Math.max(1, h) - 0.5) * 44;
      const orbs = [
        { x: 0.25 + Math.sin(t * 0.35) * 0.14, y: 0.28 + Math.cos(t * 0.28) * 0.12, r: 0.46, col: accent },
        { x: 0.75 + Math.cos(t * 0.31) * 0.14, y: 0.68 + Math.sin(t * 0.26) * 0.14, r: 0.5, col: secondary },
        { x: 0.52 + Math.sin(t * 0.22 + 2) * 0.18, y: 0.52 + Math.cos(t * 0.19) * 0.12, r: 0.38, col: accent },
      ];
      orbs.forEach((orb) => {
        const ox = orb.x * w + mx;
        const oy = orb.y * h + my;
        const radius = Math.max(w, h) * orb.r;
        const grad = ctx.createRadialGradient(ox, oy, 10, ox, oy, radius);
        grad.addColorStop(0, orb.col);
        grad.addColorStop(1, "transparent");
        ctx.fillStyle = grad;
        ctx.globalAlpha = 0.2 * alpha;
        ctx.fillRect(0, 0, w, h);
      });
      ctx.restore();
      return;
    }

    if (this.mode === "warp") {
      const cx = w * 0.5 + (this.pointer.x - w * 0.5) * 0.35;
      const cy = h * 0.5 + (this.pointer.y - h * 0.5) * 0.35;
      const boost = this.pointer.down || this.ripples.length ? 2.6 : 1.0;
      for (let i = 0; i < this.warpStars.length; i++) {
        const s = this.warpStars[i];
        const prevZ = s.z;
        if (!reduced) s.z -= dt * 0.38 * this.speed * boost;
        if (s.z <= 0.02) {
          s.x = (Math.random() - 0.5) * 2.2;
          s.y = (Math.random() - 0.5) * 2.2;
          s.z = 1.0;
          continue;
        }
        const sx = cx + (s.x / s.z) * w * 0.36;
        const sy = cy + (s.y / s.z) * h * 0.36;
        const px = cx + (s.x / prevZ) * w * 0.36;
        const py = cy + (s.y / prevZ) * h * 0.36;
        ctx.beginPath();
        ctx.moveTo(px, py);
        ctx.lineTo(sx, sy);
        ctx.strokeStyle = i % 4 === 0 ? secondary : accent;
        ctx.globalAlpha = (1 - s.z) * 0.62 * alpha;
        ctx.lineWidth = Math.max(0.7, (1 - s.z) * 2.3);
        ctx.stroke();
      }
      ctx.restore();
      return;
    }

    if (this.mode === "aurora") {
      const mx = (this.pointer.x / Math.max(1, w) - 0.5) * 60;
      const my = (this.pointer.y / Math.max(1, h) - 0.5) * 50;
      ctx.globalCompositeOperation = light ? "multiply" : "lighter";
      for (let band = 0; band < 5; band++) {
        ctx.beginPath();
        const baseY = h * (0.2 + band * 0.13) + my * (0.4 + band * 0.12);
        for (let x = -40; x <= w + 40; x += 28) {
          const wave = Math.sin(x * 0.0042 + t * (0.55 + band * 0.12) + band) * 38 + Math.cos(x * 0.0088 - t * 0.38 + mx * 0.02) * 18;
          const y = baseY + wave;
          if (x === -40) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.strokeStyle = band % 2 === 0 ? accent : secondary;
        ctx.globalAlpha = (0.09 + band * 0.015) * alpha;
        ctx.lineWidth = 34 - band * 4;
        ctx.stroke();
      }
      ctx.restore();
      return;
    }

    if (this.mode === "biolum") {
      ctx.globalCompositeOperation = light ? "source-over" : "lighter";
      for (let i = 0; i < 18; i++) {
        const cx = ((i * 193 + Math.sin(t * 0.35 + i) * 90) % (w + 100)) - 50;
        const cy = ((i * 127 + Math.cos(t * 0.28 + i * 1.4) * 70) % (h + 100)) - 50;
        const d = Math.hypot(cx - this.pointer.x, cy - this.pointer.y);
        const excite = Math.max(0, 1 - d / 260);
        const radius = 26 + (i % 5) * 14 + excite * 32;
        const grad = ctx.createRadialGradient(cx, cy, 1, cx, cy, radius);
        grad.addColorStop(0, i % 2 ? accent : secondary);
        grad.addColorStop(1, "transparent");
        ctx.fillStyle = grad;
        ctx.globalAlpha = (0.14 + excite * 0.28) * alpha;
        ctx.beginPath();
        ctx.arc(cx, cy, radius, 0, Math.PI * 2);
        ctx.fill();
      }
      for (const r of this.ripples) {
        const age = (now - r.born) / 1600;
        if (age > 1) continue;
        const grad = ctx.createRadialGradient(r.x, r.y, 4, r.x, r.y, 20 + age * 210);
        grad.addColorStop(0, "transparent");
        grad.addColorStop(0.7, accent);
        grad.addColorStop(1, "transparent");
        ctx.fillStyle = grad;
        ctx.globalAlpha = (1 - age) * 0.28 * alpha;
        ctx.beginPath();
        ctx.arc(r.x, r.y, 20 + age * 210, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
      return;
    }

    if (this.mode === "lorenz" && this.lorenzPts.length) {
      const cx = w * 0.52;
      const cy = h * 0.52;
      const scale = Math.min(w, h) * 0.014;
      const rotY = t * 0.35 + (this.pointer.x / Math.max(1, w) - 0.5) * 1.2;
      const rotX = 0.4 + (this.pointer.y / Math.max(1, h) - 0.5) * 0.8;
      const cosY = Math.cos(rotY);
      const sinY = Math.sin(rotY);
      const cosX = Math.cos(rotX);
      const sinX = Math.sin(rotX);

      ctx.beginPath();
      for (let i = 0; i < this.lorenzPts.length; i++) {
        const p = this.lorenzPts[i];
        const x1 = p.x * cosY - (p.z - 25) * sinY;
        const z1 = p.x * sinY + (p.z - 25) * cosY;
        const y1 = p.y * cosX - z1 * sinX;
        const sx = cx + x1 * scale;
        const sy = cy + y1 * scale;
        if (i === 0) ctx.moveTo(sx, sy);
        else ctx.lineTo(sx, sy);
      }
      ctx.strokeStyle = accent;
      ctx.globalAlpha = 0.3 * alpha;
      ctx.lineWidth = 1.3;
      ctx.stroke();

      for (let k = 0; k < 4; k++) {
        const idx = Math.floor((t * 90 + k * 100) % this.lorenzPts.length);
        const p = this.lorenzPts[idx];
        const x1 = p.x * cosY - (p.z - 25) * sinY;
        const z1 = p.x * sinY + (p.z - 25) * cosY;
        const y1 = p.y * cosX - z1 * sinX;
        ctx.beginPath();
        ctx.fillStyle = k % 2 ? secondary : accent;
        ctx.globalAlpha = 0.82 * alpha;
        ctx.arc(cx + x1 * scale, cy + y1 * scale, 3.2, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
      return;
    }

    if (this.mode === "zen") {
      for (let y = 26; y < h; y += 26) {
        ctx.beginPath();
        for (let x = 0; x <= w; x += 22) {
          let offset = Math.sin(x * 0.008 + y * 0.02 + t * 0.5) * 6;
          for (const r of this.ripples) {
            const age = (now - r.born) / 1000;
            const d = Math.hypot(x - r.x, y - r.y);
            const ring = Math.exp(-Math.pow((d - age * 190) / 42, 2));
            offset += Math.sin(d * 0.14 - age * 7) * 14 * ring * Math.max(0, 1 - age / 2.2);
          }
          if (x === 0) ctx.moveTo(x, y + offset);
          else ctx.lineTo(x, y + offset);
        }
        ctx.strokeStyle = accent;
        ctx.globalAlpha = 0.13 * alpha;
        ctx.lineWidth = 1;
        ctx.stroke();
      }
      for (let ring = 1; ring <= 4; ring++) {
        ctx.beginPath();
        ctx.strokeStyle = secondary;
        ctx.globalAlpha = 0.12 * alpha;
        ctx.arc(this.pointer.x, this.pointer.y, ring * 34 + Math.sin(t * 1.4 + ring) * 4, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.restore();
      return;
    }

    if (this.mode === "caustics") {
      const step = 64;
      const cols = Math.ceil(w / step) + 2;
      const rows = Math.ceil(h / step) + 2;
      const total = rows * cols;
      if (!this._causticsX || this._causticsX.length < total) {
        this._causticsX = new Float32Array(total);
        this._causticsY = new Float32Array(total);
      }
      const xs = this._causticsX;
      const ys = this._causticsY;
      for (let r = 0; r < rows; r++) {
        const by = r * step;
        for (let c = 0; c < cols; c++) {
          const bx = c * step;
          const idx = r * cols + c;
          const d = Math.hypot(bx - this.pointer.x, by - this.pointer.y);
          const pull = Math.max(0, 1 - d / 240) * 20;
          xs[idx] = bx + Math.sin(t * 1.1 + r * 0.9 + c * 0.4) * 18 + (bx - this.pointer.x) * pull * 0.004;
          ys[idx] = by + Math.cos(t * 0.9 + c * 0.8 - r * 0.5) * 18 + (by - this.pointer.y) * pull * 0.004;
        }
      }
      ctx.lineWidth = 1;
      ctx.globalAlpha = 0.13 * alpha;
      for (let parity = 0; parity < 2; parity++) {
        ctx.strokeStyle = parity === 1 ? accent : secondary;
        ctx.beginPath();
        for (let r = 0; r < rows - 1; r++) {
          for (let c = 0; c < cols - 1; c++) {
            if (((r + c) & 1) !== parity) continue;
            const idx = r * cols + c;
            const idxR = idx + 1;
            const idxD = idx + cols;
            ctx.moveTo(xs[idx], ys[idx]);
            ctx.lineTo(xs[idxR], ys[idxR]);
            ctx.lineTo(xs[idxD], ys[idxD]);
          }
        }
        ctx.stroke();
      }
      ctx.restore();
      return;
    }

    if (this.mode === "matrix") {
      ctx.font = "11px JetBrains Mono, monospace";
      const glyphs = "01OROSアイウエオカキクケコ∑∆Ωλ";
      const cols = Math.ceil(w / 28);
      for (let col = 0; col < cols; col++) {
        const x = col * 28 + 8;
        const speedMul = 0.7 + ((col * 17) % 10) * 0.09;
        const head = ((col * 91 + t * 110 * speedMul) % (h + 200)) - 100;
        const nearCursor = Math.abs(x - this.pointer.x) < 95;
        for (let row = 0; row < 10; row++) {
          const y = head - row * 19;
          if (y < -20 || y > h + 20) continue;
          const ch = glyphs[(col * 7 + row * 3 + Math.floor(t * 5)) % glyphs.length];
          ctx.fillStyle = row === 0 ? neutral : nearCursor ? accent : secondary;
          ctx.globalAlpha = (1 - row / 10) * (nearCursor ? 0.42 : 0.18) * alpha;
          ctx.fillText(ch, x, y);
        }
      }
      ctx.restore();
      return;
    }

    if (this.mode === "fireflies") {
      ctx.globalCompositeOperation = light ? "source-over" : "lighter";
      const sprite = this._getGlowSprite(accent);
      for (const f of this.fireflies) {
        if (!reduced) {
          f.ang += Math.sin(t + f.phase) * 0.05;
          f.x += Math.cos(f.ang) * f.spd * this.speed;
          f.y += Math.sin(f.ang) * f.spd * this.speed;
          const dx = this.pointer.x - f.x;
          const dy = this.pointer.y - f.y;
          const d = Math.hypot(dx, dy);
          if (d < 220 && d > 25) {
            f.x += (dx / d) * 0.45;
            f.y += (dy / d) * 0.45;
          }
          if (f.x < 0) f.x = w;
          if (f.x > w) f.x = 0;
          if (f.y < 0) f.y = h;
          if (f.y > h) f.y = 0;
        }
        const glow = 0.35 + 0.65 * Math.abs(Math.sin(t * 1.8 + f.phase));
        const rad = f.r * (6 + glow * 6);
        ctx.globalAlpha = 0.42 * glow * alpha;
        ctx.drawImage(sprite, f.x - rad, f.y - rad, rad * 2, rad * 2);
      }
      ctx.restore();
      return;
    }

    if (this.mode === "jarvis-arcs") {
      const parX = ((this.pointer.x || w * 0.5) - w * 0.5) * 0.025;
      const parY = ((this.pointer.y || h * 0.5) - h * 0.5) * 0.025;
      const cx = w * 0.56 + parX;
      const cy = h * 0.5 + parY;
      const baseR = Math.min(w, h) * 0.44;
      const specs = [
        { r: baseR * 0.36, spd: 0.35, color: accent, width: 1.5, segs: 4, op: 0.24 },
        { r: baseR * 0.56, spd: -0.22, color: secondary, width: 1.2, segs: 6, op: 0.22 },
        { r: baseR * 0.78, spd: 0.14, color: accent, width: 1.8, segs: 3, op: 0.18 },
        { r: baseR * 0.98, spd: -0.09, color: secondary, width: 1.0, segs: 8, op: 0.15 },
      ];
      specs.forEach((sp, idx) => {
        ctx.strokeStyle = sp.color;
        ctx.lineWidth = sp.width;
        ctx.globalAlpha = sp.op * alpha;
        const arcSpan = (Math.PI * 2) / sp.segs;
        for (let sIdx = 0; sIdx < sp.segs; sIdx++) {
          const a0 = t * sp.spd + sIdx * arcSpan + idx * 0.4;
          ctx.beginPath();
          ctx.arc(cx, cy, sp.r, a0, a0 + arcSpan * 0.62);
          ctx.stroke();
        }
      });
      ctx.strokeStyle = accent;
      ctx.globalAlpha = 0.18 * alpha;
      ctx.lineWidth = 1;
      for (let d = 0; d < 36; d++) {
        const a = (d / 36) * Math.PI * 2 + t * 0.05;
        const r1 = baseR * 0.64;
        const r2 = d % 3 === 0 ? r1 + 9 : r1 + 4;
        ctx.beginPath();
        ctx.moveTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1);
        ctx.lineTo(cx + Math.cos(a) * r2, cy + Math.sin(a) * r2);
        ctx.stroke();
      }
      ctx.restore();
      return;
    }

    if (this.mode === "hex-hive") {
      const size = 34;
      const dx = size * 1.732;
      const dy = size * 1.5;
      const px = this.pointer.x;
      const py = this.pointer.y;
      ctx.lineWidth = 1;
      for (let row = -1; row * dy < h + size; row++) {
        for (let col = -1; col * dx < w + size; col++) {
          const cx = col * dx + (row % 2 === 0 ? 0 : dx * 0.5);
          const cy = row * dy;
          const dist = Math.hypot(cx - px, cy - py);
          const near = Math.max(0, 1 - dist / 210);
          const wave = 0.5 + 0.5 * Math.sin(col * 0.45 + row * 0.35 - t * 1.2);
          ctx.strokeStyle = near > 0.25 ? accent : secondary;
          ctx.globalAlpha = (0.045 + near * 0.26 + wave * 0.03) * alpha;
          ctx.beginPath();
          for (let k = 0; k < 6; k++) {
            const ang = (Math.PI / 3) * k + Math.PI / 6;
            const hx = cx + (size - 3) * Math.cos(ang);
            const hy = cy + (size - 3) * Math.sin(ang);
            if (k === 0) ctx.moveTo(hx, hy);
            else ctx.lineTo(hx, hy);
          }
          ctx.closePath();
          ctx.stroke();
          if (near > 0.45) {
            ctx.fillStyle = accent;
            ctx.globalAlpha = (near - 0.45) * 0.14 * alpha;
            ctx.fill();
          }
        }
      }
      ctx.restore();
      return;
    }

    if (this.mode === "neural-matrix") {
      const stepFactor = reduced ? 0 : (this.lifeState === "thinking" ? 1.6 : 1.0) * this.speed;
      this.streams.forEach((st) => {
        st.y += st.vel * stepFactor;
        if (st.y - st.len > h) st.y = -20;
        const grad = ctx.createLinearGradient(st.x, st.y - st.len, st.x, st.y);
        const col = st.sec ? secondary : accent;
        grad.addColorStop(0, "transparent");
        grad.addColorStop(0.85, col);
        grad.addColorStop(1, neutral);
        ctx.strokeStyle = grad;
        ctx.globalAlpha = 0.22 * alpha;
        ctx.lineWidth = 1.3;
        ctx.beginPath();
        ctx.moveTo(st.x, st.y - st.len);
        ctx.lineTo(st.x, st.y);
        ctx.stroke();
      });
      ctx.restore();
      return;
    }

    if (this.mode === "aurora-mesh") {
      const blobs = [
        { cx: w * 0.3 + Math.sin(t * 0.28) * 120, cy: h * 0.35 + Math.cos(t * 0.22) * 80, r: Math.max(w, h) * 0.38, col: accent },
        { cx: w * 0.72 + Math.cos(t * 0.24) * 110, cy: h * 0.6 + Math.sin(t * 0.3) * 90, r: Math.max(w, h) * 0.42, col: secondary },
        { cx: w * 0.52 + Math.sin(t * 0.18 + 2) * 90, cy: h * 0.22 + Math.cos(t * 0.25) * 60, r: Math.max(w, h) * 0.3, col: accent },
      ];
      blobs.forEach((b) => {
        const rg = ctx.createRadialGradient(b.cx, b.cy, 10, b.cx, b.cy, b.r);
        rg.addColorStop(0, b.col);
        rg.addColorStop(1, "transparent");
        ctx.fillStyle = rg;
        ctx.globalAlpha = 0.11 * alpha;
        ctx.fillRect(0, 0, w, h);
      });
      ctx.restore();
      return;
    }

    if (this.mode === "starfield-warp") {
      const parX = ((this.pointer.x || w * 0.5) - w * 0.5) * 0.02;
      const parY = ((this.pointer.y || h * 0.5) - h * 0.5) * 0.02;
      const spdMult = reduced ? 0 : (this.lifeState === "executing" || this.lifeState === "thinking" ? 1.8 : 0.75) * this.speed;
      this.stars.forEach((st, idx) => {
        st.y += st.layer * 0.22 * spdMult;
        if (st.y > h) {
          st.y = 0;
          st.x = Math.random() * w;
        }
        const sx = (st.x + parX * st.layer + w) % w;
        const sy = (st.y + parY * st.layer + h) % h;
        const tw = 0.55 + 0.45 * Math.sin(t * 1.8 + st.twinkle);
        ctx.fillStyle = idx % 3 === 0 ? secondary : accent;
        ctx.globalAlpha = 0.36 * alpha * tw;
        ctx.beginPath();
        ctx.arc(sx, sy, st.r, 0, Math.PI * 2);
        ctx.fill();
      });
      ctx.restore();
      return;
    }

    if (this.mode === "swiss-dots") {
      const step = 34;
      const px = this.pointer.x;
      const py = this.pointer.y;
      for (let x = 18; x < w; x += step) {
        for (let y = 18; y < h; y += step) {
          const dist = Math.hypot(x - px, y - py);
          const near = Math.max(0, 1 - dist / 180);
          ctx.fillStyle = near > 0.35 ? accent : secondary;
          ctx.globalAlpha = (0.09 + near * 0.34) * alpha;
          ctx.beginPath();
          ctx.arc(x, y, 1.3 + near * 2.2, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      ctx.restore();
      return;
    }

    if (this.mode === "cyber-horizon") {
      const hy = h * 0.54;
      const grad = ctx.createLinearGradient(0, hy - 90, 0, hy + 20);
      grad.addColorStop(0, "transparent");
      grad.addColorStop(1, accent);
      ctx.globalAlpha = 0.12 * alpha;
      ctx.fillStyle = grad;
      ctx.fillRect(0, hy - 90, w, 110);

      ctx.strokeStyle = secondary;
      ctx.globalAlpha = 0.14 * alpha;
      ctx.lineWidth = 1;
      const vpX = w * 0.5 + (this.pointer.x - w * 0.5) * 0.08;
      ctx.beginPath();
      for (let i = -10; i <= 10; i++) {
        ctx.moveTo(vpX, hy);
        ctx.lineTo(vpX + i * (w * 0.14), h);
      }
      const scroll = (t * 0.45) % 1;
      for (let r = 0; r < 11; r++) {
        const p = Math.pow((r + scroll) / 11, 2.1);
        const y = hy + p * (h - hy);
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
      }
      ctx.stroke();
      ctx.restore();
      return;
    }

    if (this.mode === "flow-field") {
      const stateMul = this.lifeState === "thinking" || this.lifeState === "executing" ? 1.65 : this.lifeState === "offline" ? 0.12 : 1.0;
      ctx.lineCap = "round";
      for (let i = 0; i < this.flowAgents.length; i++) {
        const f = this.flowAgents[i];
        f.px = f.x;
        f.py = f.y;
        if (!reduced) {
          let ang = Math.sin(f.x * 0.0042 + t * 0.35) * Math.PI + Math.cos(f.y * 0.0042 - t * 0.28) * Math.PI;
          const dxp = f.x - this.pointer.x;
          const dyp = f.y - this.pointer.y;
          const dp = Math.hypot(dxp, dyp);
          if (dp < 210 && dp > 1) {
            const swirl = Math.atan2(dyp, dxp) + Math.PI * 0.5;
            ang = ang * 0.45 + swirl * 0.55;
          }
          const step = f.spd * 2.1 * this.speed * stateMul;
          f.x += Math.cos(ang) * step;
          f.y += Math.sin(ang) * step;
          if (f.x < 0 || f.x > w || f.y < 0 || f.y > h) {
            f.x = Math.random() * w;
            f.y = Math.random() * h;
            f.px = f.x;
            f.py = f.y;
          }
        }
        ctx.beginPath();
        ctx.moveTo(f.px, f.py);
        ctx.lineTo(f.x + 0.5, f.y + 0.5);
        ctx.strokeStyle = f.sec ? secondary : accent;
        ctx.globalAlpha = 0.42 * alpha;
        ctx.lineWidth = 1.6;
        ctx.stroke();
      }
      ctx.restore();
      return;
    }

    if (this.mode === "ferrofluid") {
      const cx = this.immersionMode ? this.pointer.x : w * 0.5;
      const cy = this.immersionMode ? this.pointer.y : h * 0.5;
      const pullAng = Math.atan2(this.pointer.y - cy, this.pointer.x - cx);
      const pullDist = Math.min(1, Math.hypot(this.pointer.x - cx, this.pointer.y - cy) / (Math.max(w, h) * 0.45));
      for (let layer = 0; layer < 4; layer++) {
        ctx.beginPath();
        const rBase = Math.min(w, h) * (0.14 + layer * 0.065);
        for (let i = 0; i <= 140; i++) {
          const a = (i / 140) * Math.PI * 2;
          const align = Math.pow(Math.max(0, Math.cos(a - pullAng)), 3) * (36 * pullDist);
          const spike = Math.sin(a * (7 + layer * 2) + t * (1.6 - layer * 0.2)) * (14 + layer * 3);
          const r = rBase + spike + align;
          const px = cx + Math.cos(a) * r;
          const py = cy + Math.sin(a) * r;
          if (i === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        }
        ctx.closePath();
        ctx.strokeStyle = layer % 2 === 0 ? accent : secondary;
        ctx.globalAlpha = (0.36 - layer * 0.06) * alpha;
        ctx.lineWidth = 1.8 - layer * 0.25;
        ctx.stroke();
      }
      ctx.restore();
      return;
    }

    if (this.mode === "gravity-orbits") {
      const cx = this.immersionMode ? this.pointer.x : w * 0.5 + (this.pointer.x - w * 0.5) * 0.16;
      const cy = this.immersionMode ? this.pointer.y : h * 0.5 + (this.pointer.y - h * 0.5) * 0.16;
      const dir = this.lifeState === "listening" ? -1 : 1;
      for (let i = 0; i < this.orbiters.length; i++) {
        const o = this.orbiters[i];
        if (!reduced) o.ang += dir * o.spd * dt * this.speed * (this.lifeState === "thinking" ? 1.8 : 1);
        const rx = Math.min(w, h) * 0.09 + o.r;
        const ry = rx * o.tilt;
        ctx.strokeStyle = o.sec ? secondary : accent;
        ctx.globalAlpha = 0.08 * alpha;
        ctx.lineWidth = 0.8;
        ctx.beginPath();
        ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
        ctx.stroke();

        const px = cx + Math.cos(o.ang) * rx;
        const py = cy + Math.sin(o.ang) * ry;
        const tx = cx + Math.cos(o.ang - dir * 0.22) * rx;
        const ty = cy + Math.sin(o.ang - dir * 0.22) * ry;
        ctx.beginPath();
        ctx.moveTo(tx, ty);
        ctx.lineTo(px, py);
        ctx.strokeStyle = o.sec ? secondary : accent;
        ctx.globalAlpha = 0.45 * alpha;
        ctx.lineWidth = o.sz;
        ctx.stroke();

        ctx.fillStyle = o.sec ? secondary : accent;
        ctx.globalAlpha = 0.72 * alpha;
        ctx.beginPath();
        ctx.arc(px, py, o.sz, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
      return;
    }

    if (this.mode === "boids-flock") {
      const boids = this.boids;
      for (let i = 0; i < boids.length; i++) {
        const b = boids[i];
        if (!reduced) {
          let ax = 0;
          let ay = 0;
          let count = 0;
          for (let j = 0; j < boids.length; j++) {
            if (i === j) continue;
            const o = boids[j];
            const d = Math.hypot(o.x - b.x, o.y - b.y);
            if (d < 85 && d > 0.1) {
              ax += o.vx * 0.04 + (o.x - b.x) * 0.002;
              ay += o.vy * 0.04 + (o.y - b.y) * 0.002;
              if (d < 26) {
                ax -= ((o.x - b.x) / d) * 0.25;
                ay -= ((o.y - b.y) / d) * 0.25;
              }
              count++;
            }
          }
          if (count > 0) {
            b.vx += ax / count;
            b.vy += ay / count;
          }
          const pdx = b.x - this.pointer.x;
          const pdy = b.y - this.pointer.y;
          const pd = Math.hypot(pdx, pdy);
          if (pd < 170 && pd > 1) {
            b.vx += (pdx / pd) * 0.18;
            b.vy += (pdy / pd) * 0.18;
          }
          const mag = Math.hypot(b.vx, b.vy) || 1;
          const maxSpd = 2.2 * this.speed;
          b.vx = (b.vx / mag) * Math.min(maxSpd, Math.max(0.9, mag));
          b.vy = (b.vy / mag) * Math.min(maxSpd, Math.max(0.9, mag));
          b.x = (b.x + b.vx + w) % w;
          b.y = (b.y + b.vy + h) % h;
        }
        const heading = Math.atan2(b.vy, b.vx);
        ctx.save();
        ctx.translate(b.x, b.y);
        ctx.rotate(heading);
        ctx.beginPath();
        ctx.moveTo(7, 0);
        ctx.lineTo(-4, 3.5);
        ctx.lineTo(-2, 0);
        ctx.lineTo(-4, -3.5);
        ctx.closePath();
        ctx.fillStyle = b.sec ? secondary : accent;
        ctx.globalAlpha = 0.56 * alpha;
        ctx.fill();
        ctx.restore();
      }
      ctx.restore();
      return;
    }

    if (this.mode === "metaballs") {
      ctx.globalCompositeOperation = light ? "multiply" : "lighter";
      const spriteAccent = this._getGlowSprite(accent);
      const spriteSec = this._getGlowSprite(secondary);
      for (let i = 0; i < this.metaballs.length; i++) {
        const m = this.metaballs[i];
        if (!reduced) {
          m.x += m.vx * this.speed * 1.4;
          m.y += m.vy * this.speed * 1.4;
          const dx = this.pointer.x - m.x;
          const dy = this.pointer.y - m.y;
          const dist = Math.hypot(dx, dy);
          if (dist < 260 && dist > 1) {
            m.x += (dx / dist) * 0.55;
            m.y += (dy / dist) * 0.55;
          }
          if (m.x < -40 || m.x > w + 40) m.vx *= -1;
          if (m.y < -40 || m.y > h + 40) m.vy *= -1;
        }
        const rad = m.r * 1.45;
        ctx.globalAlpha = 0.24 * alpha;
        ctx.drawImage(m.sec ? spriteSec : spriteAccent, m.x - rad, m.y - rad, rad * 2, rad * 2);
      }
      ctx.restore();
      return;
    }

    if (this.mode === "hypercube-4d") {
      const cx = w * 0.5;
      const cy = h * 0.5;
      const verts = [];
      for (let i = 0; i < 16; i++) verts.push([i & 1 ? 1 : -1, i & 2 ? 1 : -1, i & 4 ? 1 : -1, i & 8 ? 1 : -1]);
      const a1 = t * 0.42 + (this.pointer.x / Math.max(1, w) - 0.5) * 0.9;
      const a2 = t * 0.29 + (this.pointer.y / Math.max(1, h) - 0.5) * 0.7;
      const proj = verts.map(([x, y, z, ww]) => {
        const nx = x * Math.cos(a1) - ww * Math.sin(a1);
        const nw = x * Math.sin(a1) + ww * Math.cos(a1);
        const ny = y * Math.cos(a2) - z * Math.sin(a2);
        const nz = y * Math.sin(a2) + z * Math.cos(a2);
        const d4 = 2.4 / (3.3 - nw);
        const d3 = Math.min(w, h) * 0.36 / (3.6 - nz * d4);
        return [cx + nx * d4 * d3, cy + ny * d4 * d3];
      });
      for (let i = 0; i < 16; i++) {
        for (let b = 0; b < 4; b++) {
          const j = i ^ (1 << b);
          if (i < j) {
            ctx.beginPath();
            ctx.moveTo(proj[i][0], proj[i][1]);
            ctx.lineTo(proj[j][0], proj[j][1]);
            ctx.strokeStyle = b === 3 ? secondary : accent;
            ctx.globalAlpha = 0.34 * alpha;
            ctx.lineWidth = b === 3 ? 1.5 : 1.1;
            ctx.stroke();
          }
        }
      }
      ctx.restore();
      return;
    }

    if (this.mode === "cymatic-grid") {
      const cx = w * 0.5;
      const cy = h * 0.5;
      const step = Math.max(36, Math.round(Math.hypot(w, h) / 46));
      const accLow = [];
      const accHigh = [];
      const secLow = [];
      const secHigh = [];
      for (let y = step * 0.5; y < h; y += step) {
        for (let x = step * 0.5; x < w; x += step) {
          const d1 = Math.hypot(x - cx, y - cy);
          const d2 = Math.hypot(x - this.pointer.x, y - this.pointer.y);
          const v = Math.sin(d1 * 0.045 - t * 2.2) + Math.sin(d2 * 0.055 - t * 2.6);
          const norm = (v + 2) * 0.25;
          const r = 1.2 + norm * 3.1;
          const arr = v > 0 ? (norm > 0.5 ? accHigh : accLow) : norm > 0.5 ? secHigh : secLow;
          arr.push(x, y, r);
        }
      }
      const drawBucket = (arr, color, op) => {
        if (!arr.length) return;
        ctx.fillStyle = color;
        ctx.globalAlpha = op * alpha;
        ctx.beginPath();
        for (let i = 0; i < arr.length; i += 3) {
          const x = arr[i];
          const y = arr[i + 1];
          const r = arr[i + 2];
          ctx.moveTo(x + r, y);
          ctx.arc(x, y, r, 0, Math.PI * 2);
        }
        ctx.fill();
      };
      drawBucket(accLow, accent, 0.17);
      drawBucket(accHigh, accent, 0.36);
      drawBucket(secLow, secondary, 0.17);
      drawBucket(secHigh, secondary, 0.36);
      ctx.restore();
      return;
    }

    if (this.mode === "sakura-embers") {
      for (let i = 0; i < this.embers.length; i++) {
        const em = this.embers[i];
        if (!reduced) {
          em.y += em.vy * this.speed;
          em.x += em.vx * this.speed + Math.sin(t + em.phase) * 0.35;
          const dx = em.x - this.pointer.x;
          const dy = em.y - this.pointer.y;
          const dp = Math.hypot(dx, dy);
          if (dp < 150 && dp > 1) {
            em.y -= (1 - dp / 150) * 1.4;
            em.x += (dx / dp) * 0.65;
          }
          if (em.y > h + 20) {
            em.y = -15;
            em.x = Math.random() * w;
          }
          if (em.x < -20) em.x = w + 15;
          if (em.x > w + 20) em.x = -15;
        }
        const spin = Math.cos(t * 1.8 + em.phase);
        ctx.save();
        ctx.translate(em.x, em.y);
        ctx.rotate(t * 0.7 + em.phase);
        ctx.scale(1, 0.35 + Math.abs(spin) * 0.65);
        ctx.fillStyle = em.sec ? secondary : accent;
        ctx.globalAlpha = 0.45 * alpha;
        ctx.beginPath();
        ctx.ellipse(0, 0, em.sz, em.sz * 0.55, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
      ctx.restore();
      return;
    }

    if (this.mode === "topography") {
      ctx.lineWidth = 1.1;
      for (let row = 0; row < 14; row++) {
        ctx.beginPath();
        ctx.strokeStyle = row % 2 === 0 ? accent : secondary;
        ctx.globalAlpha = 0.14 * alpha;
        const baseY = (row / 13) * h;
        for (let x = 0; x <= w; x += 28) {
          const dPtr = Math.hypot(x - this.pointer.x, baseY - this.pointer.y);
          const lift = Math.max(0, 1 - dPtr / 240) * 28;
          const y = baseY + Math.sin(x * 0.008 + t * 0.6 + row * 0.7) * 18 - lift;
          if (x === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.stroke();
      }
      ctx.restore();
      return;
    }

    if (this.mode === "radar") {
      const cx = w * 0.56;
      const cy = h * 0.5;
      const maxR = Math.max(w, h) * 0.46;
      ctx.strokeStyle = secondary;
      ctx.lineWidth = 1;
      ctx.globalAlpha = 0.12 * alpha;
      for (let i = 1; i <= 4; i++) {
        ctx.beginPath();
        ctx.arc(cx, cy, (maxR * i) / 4, 0, Math.PI * 2);
        ctx.stroke();
      }
      const ang = t * 0.75;
      const sweep = ctx.createRadialGradient(cx, cy, 8, cx, cy, maxR);
      sweep.addColorStop(0, accent);
      sweep.addColorStop(1, "transparent");
      ctx.fillStyle = sweep;
      ctx.globalAlpha = 0.12 * alpha;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.arc(cx, cy, maxR, ang - 0.55, ang);
      ctx.closePath();
      ctx.fill();

      ctx.strokeStyle = accent;
      ctx.globalAlpha = 0.25 * alpha;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(cx + Math.cos(ang) * maxR, cy + Math.sin(ang) * maxR);
      ctx.stroke();
      ctx.restore();
      return;
    }

    // Constellation & Particles
    const speedFactor =
      this.lifeState === "offline"
        ? 0.08
        : (this.lifeState === "thinking" || this.lifeState === "executing" ? 1.7 : 1.0) * this.speed;
    const cx = w * 0.5;
    const cy = h * 0.5;

    for (let i = 0; i < this.nodes.length; i++) {
      const n = this.nodes[i];
      if (!reduced) {
        n.x += n.vx * speedFactor;
        n.y += n.vy * speedFactor;
        if (this.lifeState === "listening") {
          n.x += (cx - n.x) * 0.0018;
          n.y += (cy - n.y) * 0.0018;
        }
        if (n.x < 0) n.x = w;
        if (n.x > w) n.x = 0;
        if (n.y < 0) n.y = h;
        if (n.y > h) n.y = 0;
      }

      if (this.mode === "constellation") {
        const dxp = this.pointer.x - n.x;
        const dyp = this.pointer.y - n.y;
        const dp = Math.hypot(dxp, dyp);
        if (dp < 160 && dp > 1 && this.lifeState !== "offline") {
          n.x += (dxp / dp) * 0.25;
          n.y += (dyp / dp) * 0.25;
        }
      }

      const pulse = 0.65 + 0.35 * Math.sin(t * (this.lifeState === "communicating" ? 3.2 : 1.4) + n.phase);
      ctx.fillStyle = i % 2 === 0 ? accent : secondary;
      ctx.globalAlpha = (this.mode === "particles" ? 0.5 : 0.38) * alpha * pulse;
      ctx.beginPath();
      ctx.arc(n.x, n.y, this.mode === "particles" ? n.r * 1.45 : n.r, 0, Math.PI * 2);
      ctx.fill();
    }

    if (this.mode === "constellation") {
      ctx.lineWidth = 0.85;
      ctx.globalAlpha = 0.13 * alpha;
      ctx.strokeStyle = accent;
      ctx.beginPath();
      let hasSec = false;
      const secSegs = [];
      for (let i = 0; i < this.nodes.length; i++) {
        const n = this.nodes[i];
        for (let j = i + 1; j < this.nodes.length; j++) {
          const m = this.nodes[j];
          const dx = n.x - m.x;
          const dy = n.y - m.y;
          if (dx * dx + dy * dy < 18225) {
            if ((i + j) % 3 === 0) {
              hasSec = true;
              secSegs.push(n.x, n.y, m.x, m.y);
            } else {
              ctx.moveTo(n.x, n.y);
              ctx.lineTo(m.x, m.y);
            }
          }
        }
      }
      ctx.stroke();
      if (hasSec) {
        ctx.strokeStyle = secondary;
        ctx.beginPath();
        for (let k = 0; k < secSegs.length; k += 4) {
          ctx.moveTo(secSegs[k], secSegs[k + 1]);
          ctx.lineTo(secSegs[k + 2], secSegs[k + 3]);
        }
        ctx.stroke();
      }
    }

    for (const r of this.ripples) {
      const age = (now - r.born) / 1400;
      if (age > 1) continue;
      ctx.beginPath();
      ctx.strokeStyle = accent;
      ctx.globalAlpha = (1 - age) * 0.42 * alpha;
      ctx.lineWidth = 1.5;
      ctx.arc(r.x, r.y, 18 + age * 260, 0, Math.PI * 2);
      ctx.stroke();
    }

    ctx.restore();
  }

  start() {
    if (this.rafId || this.mode === "solid") return;
    const isStaticMode = this.mode === "grid" || this.mode === "swiss-dots";
    if (this._reducedMotion() || isStaticMode) {
      this.drawFrame(performance.now());
      return;
    }
    const FRAME_INTERVAL = 1000 / 32;
    const tick = (now) => {
      if (now - this._lastDrawMs >= FRAME_INTERVAL) {
        this._lastDrawMs = now;
        this.drawFrame(now);
      }
      if (this._reducedMotion() || this.mode === "solid") {
        this.rafId = null;
        return;
      }
      this.rafId = requestAnimationFrame(tick);
    };
    this.rafId = requestAnimationFrame(tick);
  }

  stop() {
    if (this.rafId) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
    if (this._pointerRaf) {
      cancelAnimationFrame(this._pointerRaf);
      this._pointerRaf = null;
    }
  }
}
