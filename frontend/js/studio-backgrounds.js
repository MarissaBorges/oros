/* OROS Interactive Background Animation Library (10 Procedural Canvas Engines) */
(function () {
  const OROS_BACKGROUNDS = [
    { id: "orbital-blueprint", name: "Orbital Blueprint", category: "Artemis HUD", desc: "Esquemático aeroespacial giratório com arcos de telemetria e estrelas sutis." },
    { id: "constellation", name: "Constelação Sináptica 3D", category: "Neural", desc: "Rede sináptica 3D com magnetismo no cursor e pulsos ao clicar." },
    { id: "cyber-horizon", name: "Cyber Grid Horizon", category: "Synth 3D", desc: "Malha de perspectiva 3D retro-futurista com ondas luminosas no horizonte." },
    { id: "swiss-dots", name: "Swiss Dot Matrix", category: "Minimal", desc: "Matriz minimalista de pontos com ondas reativas ao movimento do cursor." },
    { id: "brutalist-grid", name: "IND.GRID Scanner", category: "Brutalist", desc: "Grade arquitetônica 1px com cruzes táticas e feixe de varredura contínuo." },
    { id: "aurora-plasma", name: "Aurora Plasma", category: "Spatial Arc", desc: "Orbes de luz líquida flutuantes e gradientes espaciais estilo Arc." },
    { id: "warp", name: "Motor de Dobra Warp", category: "Espaço", desc: "Túnel hiperespacial que curva para o ponteiro e acelera no clique." },
    { id: "aurora", name: "Aurora Boreal & Vento Solar", category: "Atmosfera", desc: "Véus luminosos polares ondulantes com partículas solares interativas." },
    { id: "topography", name: "Relevo Topográfico", category: "Cartografia", desc: "Isolinhas altimétricas vivas que se elevam sob o cursor." },
    { id: "biolum", name: "Bioluminescência Abissal", category: "Orgânico", desc: "Filamentos marinhos luminosos que reagem e florescem ao toque." },
    { id: "lorenz", name: "Atrator de Lorenz 3D", category: "Física", desc: "Equação do caos em rotação 3D com rastros energéticos contínuos." },
    { id: "zen", name: "Jardim Zen & Ondas", category: "Calmo", desc: "Areia harmônica com ondas expansivas a cada clique na tela." },
    { id: "caustics", name: "Cáusticas Ópticas", category: "Óptica", desc: "Refração luminosa aquática em malha interferométrica dinâmica." },
    { id: "matrix", name: "Cascata Quântica", category: "Cyber", desc: "Fluxo de glifos táticos e telemetria com lente de foco no cursor." },
    { id: "fireflies", name: "Vaga-lumes & Névoa", category: "Orgânico", desc: "Enxame suave de luzes flutuantes com halos bokeh que seguem você." },
    { id: "none", name: "Minimalista (Desligado)", category: "Foco", desc: "Fundo limpo sem animação para máxima economia de recursos." },
  ];

  class OrosBackgroundEngine {
    constructor(canvas) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.mode = "constellation";
      this.speed = 1.0;
      this.intensity = 0.72;
      this.width = 0;
      this.height = 0;
      this.pointer = { x: window.innerWidth * 0.68, y: window.innerHeight * 0.35, vx: 0, vy: 0, down: false };
      this.targetPointer = { x: this.pointer.x, y: this.pointer.y };
      this.ripples = [];
      this.nodes = [];
      this.stars = [];
      this.fireflies = [];
      this.lorenzPts = [];
      this.lastDraw = 0;
      this.rafId = null;
      this.cachedColors = null;

      this._bindEvents();
      this.resize();
      this._seedAll();
      this.refreshColors();
      window.orosBgRefreshColors = () => this.refreshColors();
      this.start();
    }

    _bindEvents() {
      window.addEventListener("resize", () => this.resize());
      document.addEventListener("visibilitychange", () => {
        if (document.hidden) {
          this.stop();
        } else if (this.mode !== "none") {
          this.start();
        }
      });
      window.addEventListener(
        "pointermove",
        (e) => {
          this.targetPointer.x = e.clientX;
          this.targetPointer.y = e.clientY;
        },
        { passive: true },
      );
      window.addEventListener(
        "pointerdown",
        (e) => {
          this.pointer.down = true;
          this.ripples.push({ x: e.clientX, y: e.clientY, born: performance.now(), strength: 1 });
          if (this.ripples.length > 8) this.ripples.shift();
        },
        { passive: true },
      );
      window.addEventListener("pointerup", () => { this.pointer.down = false; }, { passive: true });
    }

    resize() {
      const ratio = Math.min(window.devicePixelRatio || 1, 1.25);
      this.width = window.innerWidth;
      this.height = window.innerHeight;
      this.canvas.width = Math.floor(this.width * ratio);
      this.canvas.height = Math.floor(this.height * ratio);
      this.canvas.style.width = `${this.width}px`;
      this.canvas.style.height = `${this.height}px`;
      this.ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    }

    _seedAll() {
      this.nodes = Array.from({ length: 68 }, () => ({
        x: Math.random() * this.width,
        y: Math.random() * this.height,
        z: 0.3 + Math.random() * 0.9,
        vx: (Math.random() - 0.5) * 0.45,
        vy: (Math.random() - 0.5) * 0.45,
        phase: Math.random() * Math.PI * 2,
      }));
      this.stars = Array.from({ length: 160 }, () => ({
        x: (Math.random() - 0.5) * 2.2,
        y: (Math.random() - 0.5) * 2.2,
        z: Math.random(),
      }));
      this.fireflies = Array.from({ length: 56 }, (_, i) => ({
        x: Math.random() * this.width,
        y: Math.random() * this.height,
        ang: Math.random() * Math.PI * 2,
        spd: 0.25 + Math.random() * 0.55,
        r: 1.3 + (i % 4) * 0.85,
        phase: Math.random() * Math.PI * 2,
      }));
      this.lorenzPts = [];
      let x = 0.1, y = 0, z = 0;
      const dt = 0.008;
      for (let i = 0; i < 420; i++) {
        const dx = 10 * (y - x);
        const dy = x * (28 - z) - y;
        const dz = x * y - (8 / 3) * z;
        x += dx * dt; y += dy * dt; z += dz * dt;
        this.lorenzPts.push({ x, y, z });
      }
    }

    setConfig({ mode, speed, intensity }) {
      if (mode) this.mode = mode;
      if (typeof speed === "number") this.speed = Math.max(0.25, Math.min(2.5, speed));
      if (typeof intensity === "number") this.intensity = Math.max(0.15, Math.min(1, intensity));
      this.refreshColors();
      if (this.mode === "none") {
        this.stop();
        this.ctx.clearRect(0, 0, this.width, this.height);
      } else if (!document.hidden && this.rafId === null) {
        this.start();
      }
    }

    refreshColors() {
      const s = getComputedStyle(document.documentElement);
      this.cachedColors = {
        accent: s.getPropertyValue("--accent").trim() || "#7bf4c7",
        accent2: s.getPropertyValue("--accent-2").trim() || "#67b8ff",
        light: document.documentElement.dataset.colorMode === "light",
      };
    }

    _colors() {
      if (!this.cachedColors) this.refreshColors();
      return this.cachedColors;
    }

    stop() {
      if (this.rafId !== null) {
        cancelAnimationFrame(this.rafId);
        this.rafId = null;
      }
    }

    start() {
      if (this.rafId !== null || document.hidden || this.mode === "none") return;
      const loop = (now) => {
        if (document.hidden || this.mode === "none") {
          this.rafId = null;
          return;
        }
        this.rafId = requestAnimationFrame(loop);
        if (now - this.lastDraw < 28) return; // ~36fps smooth & CPU-friendly
        const dt = Math.min(50, now - (this.lastDraw || now)) / 1000;
        this.lastDraw = now;

        const prevX = this.pointer.x;
        const prevY = this.pointer.y;
        this.pointer.x += (this.targetPointer.x - this.pointer.x) * 0.12;
        this.pointer.y += (this.targetPointer.y - this.pointer.y) * 0.12;
        this.pointer.vx = this.pointer.x - prevX;
        this.pointer.vy = this.pointer.y - prevY;

        this.ripples = this.ripples.filter((r) => now - r.born < 2200);
        this.ctx.clearRect(0, 0, this.width, this.height);

        const t = now * 0.001 * this.speed;
        const colors = this._colors();
        const alphaScale = (colors.light ? 0.62 : 1.0) * (0.4 + this.intensity * 0.6);

        switch (this.mode) {
          case "orbital-blueprint": this._drawOrbitalBlueprint(t, colors, alphaScale); break;
          case "cyber-horizon": this._drawCyberHorizon(t, colors, alphaScale); break;
          case "swiss-dots": this._drawSwissDots(t, colors, alphaScale); break;
          case "brutalist-grid": this._drawBrutalistGrid(t, colors, alphaScale); break;
          case "aurora-plasma": this._drawAuroraPlasma(t, colors, alphaScale); break;
          case "warp": this._drawWarp(t, dt, colors, alphaScale); break;
          case "aurora": this._drawAurora(t, colors, alphaScale); break;
          case "topography": this._drawTopography(t, colors, alphaScale); break;
          case "biolum": this._drawBiolum(t, now, colors, alphaScale); break;
          case "lorenz": this._drawLorenz(t, colors, alphaScale); break;
          case "zen": this._drawZen(t, now, colors, alphaScale); break;
          case "caustics": this._drawCaustics(t, colors, alphaScale); break;
          case "matrix": this._drawMatrix(t, colors, alphaScale); break;
          case "fireflies": this._drawFireflies(t, now, colors, alphaScale); break;
          default: this._drawConstellation(t, now, colors, alphaScale); break;
        }
        this.ctx.globalAlpha = 1;
        this.ctx.globalCompositeOperation = "source-over";
      };
      this.rafId = requestAnimationFrame(loop);
    }

    _drawConstellation(t, now, colors, a) {
      const ctx = this.ctx;
      const w = this.width, h = this.height;
      for (const n of this.nodes) {
        n.x += n.vx * this.speed * n.z;
        n.y += n.vy * this.speed * n.z;
        if (n.x < -20) n.x = w + 20;
        if (n.x > w + 20) n.x = -20;
        if (n.y < -20) n.y = h + 20;
        if (n.y > h + 20) n.y = -20;

        const dx = this.pointer.x - n.x;
        const dy = this.pointer.y - n.y;
        const dist = Math.hypot(dx, dy);
        if (dist < 220 && dist > 1) {
          n.x += (dx / dist) * 0.35 * n.z;
          n.y += (dy / dist) * 0.35 * n.z;
        }
      }

      for (let i = 0; i < this.nodes.length; i++) {
        const p1 = this.nodes[i];
        for (let j = i + 1; j < this.nodes.length; j++) {
          const p2 = this.nodes[j];
          const d = Math.hypot(p1.x - p2.x, p1.y - p2.y);
          if (d < 145) {
            ctx.beginPath();
            ctx.moveTo(p1.x, p1.y);
            ctx.lineTo(p2.x, p2.y);
            ctx.strokeStyle = (i + j) % 3 === 0 ? colors.accent2 : colors.accent;
            ctx.globalAlpha = (1 - d / 145) * 0.22 * a;
            ctx.lineWidth = 0.85;
            ctx.stroke();
          }
        }
        const pd = Math.hypot(p1.x - this.pointer.x, p1.y - this.pointer.y);
        if (pd < 200) {
          ctx.beginPath();
          ctx.moveTo(p1.x, p1.y);
          ctx.lineTo(this.pointer.x, this.pointer.y);
          ctx.strokeStyle = colors.accent;
          ctx.globalAlpha = (1 - pd / 200) * 0.32 * a;
          ctx.lineWidth = 1;
          ctx.stroke();
        }
        const pulse = 1 + Math.sin(t * 2.4 + p1.phase) * 0.28;
        ctx.beginPath();
        ctx.fillStyle = i % 5 === 0 ? colors.accent2 : colors.accent;
        ctx.globalAlpha = (0.28 + 0.45 * p1.z) * a;
        ctx.arc(p1.x, p1.y, (1.2 + p1.z * 1.4) * pulse, 0, Math.PI * 2);
        ctx.fill();
      }

      for (const r of this.ripples) {
        const age = (now - r.born) / 1400;
        if (age > 1) continue;
        ctx.beginPath();
        ctx.strokeStyle = colors.accent;
        ctx.globalAlpha = (1 - age) * 0.45 * a;
        ctx.lineWidth = 1.6;
        ctx.arc(r.x, r.y, 18 + age * 260, 0, Math.PI * 2);
        ctx.stroke();
      }
    }

    _drawWarp(t, dt, colors, a) {
      const ctx = this.ctx;
      const cx = this.width * 0.5 + (this.pointer.x - this.width * 0.5) * 0.35;
      const cy = this.height * 0.5 + (this.pointer.y - this.height * 0.5) * 0.35;
      const boost = this.pointer.down || this.ripples.length ? 2.6 : 1.0;

      for (let i = 0; i < this.stars.length; i++) {
        const s = this.stars[i];
        const prevZ = s.z;
        s.z -= dt * 0.38 * this.speed * boost;
        if (s.z <= 0.02) {
          s.x = (Math.random() - 0.5) * 2.2;
          s.y = (Math.random() - 0.5) * 2.2;
          s.z = 1.0;
          continue;
        }
        const sx = cx + (s.x / s.z) * this.width * 0.36;
        const sy = cy + (s.y / s.z) * this.height * 0.36;
        const px = cx + (s.x / prevZ) * this.width * 0.36;
        const py = cy + (s.y / prevZ) * this.height * 0.36;

        ctx.beginPath();
        ctx.moveTo(px, py);
        ctx.lineTo(sx, sy);
        ctx.strokeStyle = i % 4 === 0 ? colors.accent2 : colors.accent;
        ctx.globalAlpha = (1 - s.z) * 0.65 * a;
        ctx.lineWidth = Math.max(0.7, (1 - s.z) * 2.4);
        ctx.stroke();
      }
    }

    _drawAurora(t, colors, a) {
      const ctx = this.ctx;
      const w = this.width, h = this.height;
      const mx = (this.pointer.x / Math.max(1, w) - 0.5) * 60;
      const my = (this.pointer.y / Math.max(1, h) - 0.5) * 50;
      ctx.globalCompositeOperation = colors.light ? "multiply" : "lighter";

      for (let band = 0; band < 5; band++) {
        ctx.beginPath();
        const baseY = h * (0.20 + band * 0.13) + my * (0.4 + band * 0.12);
        for (let x = -40; x <= w + 40; x += 28) {
          const wave =
            Math.sin(x * 0.0042 + t * (0.55 + band * 0.12) + band) * 38 +
            Math.cos(x * 0.0088 - t * 0.38 + mx * 0.02) * 18;
          const y = baseY + wave;
          if (x === -40) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.strokeStyle = band % 2 === 0 ? colors.accent : colors.accent2;
        ctx.globalAlpha = (0.09 + band * 0.015) * a;
        ctx.lineWidth = 36 - band * 4;
        ctx.stroke();
      }
    }

    _drawTopography(t, colors, a) {
      const ctx = this.ctx;
      const w = this.width, h = this.height;
      const rows = 16;
      for (let r = 0; r < rows; r++) {
        ctx.beginPath();
        const baseY = (r / (rows - 1)) * (h + 80) - 40;
        for (let x = 0; x <= w; x += 24) {
          const d = Math.hypot(x - this.pointer.x, baseY - this.pointer.y);
          const lift = Math.max(0, 1 - d / 260) * -42;
          const y = baseY + Math.sin(x * 0.006 + t * 0.7 + r * 0.55) * 20 + Math.cos(x * 0.013 - r * 0.4 + t * 0.4) * 10 + lift;
          if (x === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.strokeStyle = r % 4 === 0 ? colors.accent : colors.accent2;
        ctx.globalAlpha = (r % 4 === 0 ? 0.24 : 0.12) * a;
        ctx.lineWidth = r % 4 === 0 ? 1.4 : 0.9;
        ctx.stroke();
      }
    }

    _drawBiolum(t, now, colors, a) {
      const ctx = this.ctx;
      const w = this.width, h = this.height;
      ctx.globalCompositeOperation = colors.light ? "source-over" : "lighter";
      for (let i = 0; i < 18; i++) {
        const cx = ((i * 193 + Math.sin(t * 0.35 + i) * 90) % (w + 100)) - 50;
        const cy = ((i * 127 + Math.cos(t * 0.28 + i * 1.4) * 70) % (h + 100)) - 50;
        const d = Math.hypot(cx - this.pointer.x, cy - this.pointer.y);
        const excite = Math.max(0, 1 - d / 260);
        const radius = 26 + (i % 5) * 14 + excite * 32;
        const grad = ctx.createRadialGradient(cx, cy, 1, cx, cy, radius);
        grad.addColorStop(0, i % 2 ? colors.accent : colors.accent2);
        grad.addColorStop(1, "transparent");
        ctx.fillStyle = grad;
        ctx.globalAlpha = (0.14 + excite * 0.28) * a;
        ctx.beginPath();
        ctx.arc(cx, cy, radius, 0, Math.PI * 2);
        ctx.fill();
      }
      for (const r of this.ripples) {
        const age = (now - r.born) / 1600;
        if (age > 1) continue;
        const grad = ctx.createRadialGradient(r.x, r.y, 4, r.x, r.y, 20 + age * 210);
        grad.addColorStop(0, "transparent");
        grad.addColorStop(0.7, colors.accent);
        grad.addColorStop(1, "transparent");
        ctx.fillStyle = grad;
        ctx.globalAlpha = (1 - age) * 0.28 * a;
        ctx.beginPath();
        ctx.arc(r.x, r.y, 20 + age * 210, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    _drawLorenz(t, colors, a) {
      const ctx = this.ctx;
      const cx = this.width * 0.52;
      const cy = this.height * 0.52;
      const scale = Math.min(this.width, this.height) * 0.014;
      const rotY = t * 0.35 + (this.pointer.x / Math.max(1, this.width) - 0.5) * 1.2;
      const rotX = 0.4 + (this.pointer.y / Math.max(1, this.height) - 0.5) * 0.8;
      const cosY = Math.cos(rotY), sinY = Math.sin(rotY);
      const cosX = Math.cos(rotX), sinX = Math.sin(rotX);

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
      ctx.strokeStyle = colors.accent;
      ctx.globalAlpha = 0.32 * a;
      ctx.lineWidth = 1.3;
      ctx.stroke();

      // Traveling energy pulses along attractor
      for (let k = 0; k < 4; k++) {
        const idx = Math.floor((t * 90 + k * 100) % this.lorenzPts.length);
        const p = this.lorenzPts[idx];
        const x1 = p.x * cosY - (p.z - 25) * sinY;
        const z1 = p.x * sinY + (p.z - 25) * cosY;
        const y1 = p.y * cosX - z1 * sinX;
        ctx.beginPath();
        ctx.fillStyle = k % 2 ? colors.accent2 : colors.accent;
        ctx.globalAlpha = 0.85 * a;
        ctx.arc(cx + x1 * scale, cy + y1 * scale, 3.2, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    _drawZen(t, now, colors, a) {
      const ctx = this.ctx;
      const w = this.width, h = this.height;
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
        ctx.strokeStyle = colors.accent;
        ctx.globalAlpha = 0.13 * a;
        ctx.lineWidth = 1;
        ctx.stroke();
      }
      for (let ring = 1; ring <= 4; ring++) {
        ctx.beginPath();
        ctx.strokeStyle = colors.accent2;
        ctx.globalAlpha = 0.12 * a;
        ctx.arc(this.pointer.x, this.pointer.y, ring * 34 + Math.sin(t * 1.4 + ring) * 4, 0, Math.PI * 2);
        ctx.stroke();
      }
    }

    _drawCaustics(t, colors, a) {
      const ctx = this.ctx;
      const w = this.width, h = this.height;
      const step = 64;
      const cols = Math.ceil(w / step) + 2;
      const rows = Math.ceil(h / step) + 2;
      const pts = [];
      for (let r = 0; r < rows; r++) {
        pts[r] = [];
        for (let c = 0; c < cols; c++) {
          const bx = c * step;
          const by = r * step;
          const d = Math.hypot(bx - this.pointer.x, by - this.pointer.y);
          const pull = Math.max(0, 1 - d / 240) * 20;
          pts[r][c] = {
            x: bx + Math.sin(t * 1.1 + r * 0.9 + c * 0.4) * 18 + (bx - this.pointer.x) * pull * 0.004,
            y: by + Math.cos(t * 0.9 + c * 0.8 - r * 0.5) * 18 + (by - this.pointer.y) * pull * 0.004,
          };
        }
      }
      ctx.lineWidth = 1;
      for (let r = 0; r < rows - 1; r++) {
        for (let c = 0; c < cols - 1; c++) {
          const p = pts[r][c], pr = pts[r][c + 1], pd = pts[r + 1][c];
          ctx.beginPath();
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(pr.x, pr.y);
          ctx.lineTo(pd.x, pd.y);
          ctx.strokeStyle = (r + c) % 2 ? colors.accent : colors.accent2;
          ctx.globalAlpha = 0.13 * a;
          ctx.stroke();
        }
      }
    }

    _drawMatrix(t, colors, a) {
      const ctx = this.ctx;
      const w = this.width, h = this.height;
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
          ctx.fillStyle = row === 0 ? "#ffffff" : (nearCursor ? colors.accent : colors.accent2);
          ctx.globalAlpha = ((1 - row / 10) * (nearCursor ? 0.45 : 0.20)) * a;
          ctx.fillText(ch, x, y);
        }
      }
    }

    _drawFireflies(t, now, colors, a) {
      const ctx = this.ctx;
      const w = this.width, h = this.height;
      ctx.globalCompositeOperation = colors.light ? "source-over" : "lighter";
      for (const f of this.fireflies) {
        f.ang += (Math.sin(t + f.phase) * 0.05);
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

        const glow = 0.35 + 0.65 * Math.abs(Math.sin(t * 1.8 + f.phase));
        const rad = f.r * (6 + glow * 6);
        const grad = ctx.createRadialGradient(f.x, f.y, 0.5, f.x, f.y, rad);
        grad.addColorStop(0, colors.accent);
        grad.addColorStop(1, "transparent");
        ctx.fillStyle = grad;
        ctx.globalAlpha = 0.45 * glow * a;
        ctx.beginPath();
        ctx.arc(f.x, f.y, rad, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    _drawOrbitalBlueprint(t, colors, a) {
      const ctx = this.ctx;
      const w = this.width, h = this.height;
      const mx = (this.pointer.x / Math.max(1, w) - 0.5) * 34;
      const my = (this.pointer.y / Math.max(1, h) - 0.5) * 34;
      const neutral = colors.light ? "#0f172a" : "#ffffff";

      // Twinkling stars
      for (let i = 0; i < 95; i++) {
        const s = this.stars[i % this.stars.length];
        const sx = (s.x * 0.45 + 0.5) * w + mx * s.z * 0.45;
        const sy = (s.y * 0.45 + 0.5) * h + my * s.z * 0.45;
        ctx.fillStyle = neutral;
        ctx.globalAlpha = (0.16 + 0.32 * Math.sin(t * 1.4 + i)) * a;
        ctx.beginPath();
        ctx.arc(sx, sy, 0.8 + s.z * 0.9, 0, Math.PI * 2);
        ctx.fill();
      }

      // Radial orbital glow
      const rad = ctx.createRadialGradient(w * 0.56 + mx, h * 0.5 + my, 20, w * 0.56, h * 0.5, Math.max(w, h) * 0.58);
      rad.addColorStop(0, colors.accent);
      rad.addColorStop(0.5, colors.accent2);
      rad.addColorStop(1, "transparent");
      ctx.fillStyle = rad;
      ctx.globalAlpha = 0.14 * a;
      ctx.fillRect(0, 0, w, h);

      // Subtle schematic grid
      const step = 64;
      ctx.strokeStyle = neutral;
      ctx.globalAlpha = 0.045 * a;
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let x = ((mx * 0.25) % step + step) % step; x < w; x += step) {
        ctx.moveTo(x, 0); ctx.lineTo(x, h);
      }
      for (let y = ((my * 0.25) % step + step) % step; y < h; y += step) {
        ctx.moveTo(0, y); ctx.lineTo(w, y);
      }
      ctx.stroke();

      // Rotating telemetry ellipses
      const cx = w * 0.56 + mx * 0.65;
      const cy = h * 0.52 + my * 0.65;
      const baseR = Math.min(w, h) * 0.34;
      ctx.save();
      ctx.translate(cx, cy);
      [0.65, 0.92, 1.22, 1.52].forEach((mult, idx) => {
        ctx.save();
        ctx.rotate(t * (idx % 2 === 0 ? 0.11 : -0.075) + idx);
        ctx.strokeStyle = idx % 2 === 0 ? colors.accent : colors.accent2;
        ctx.globalAlpha = (0.24 - idx * 0.03) * a;
        ctx.lineWidth = idx === 1 ? 1.3 : 0.85;
        ctx.setLineDash(idx % 2 === 0 ? [4, 10] : []);
        ctx.beginPath();
        ctx.ellipse(0, 0, baseR * mult, baseR * mult * (0.58 + idx * 0.08), -0.32, 0, Math.PI * 2);
        ctx.stroke();

        ctx.setLineDash([]);
        ctx.strokeStyle = colors.accent;
        ctx.globalAlpha = 0.48 * a;
        ctx.lineWidth = 2.1;
        ctx.beginPath();
        ctx.ellipse(0, 0, baseR * mult, baseR * mult * (0.58 + idx * 0.08), -0.32, 0.2, 0.72);
        ctx.stroke();
        ctx.restore();
      });
      ctx.restore();
    }

    _drawCyberHorizon(t, colors, a) {
      const ctx = this.ctx;
      const w = this.width, h = this.height;
      const mx = (this.pointer.x / Math.max(1, w) - 0.5) * 42;
      const my = (this.pointer.y / Math.max(1, h) - 0.5) * 28;
      const horizonY = h * 0.46 + my * 0.5;

      const glow = ctx.createRadialGradient(w * 0.5 + mx, horizonY, 10, w * 0.5, horizonY, w * 0.55);
      glow.addColorStop(0, colors.accent);
      glow.addColorStop(0.5, colors.accent2);
      glow.addColorStop(1, "transparent");
      ctx.fillStyle = glow;
      ctx.globalAlpha = 0.24 * a;
      ctx.fillRect(0, 0, w, h);

      ctx.strokeStyle = colors.accent;
      ctx.globalAlpha = 0.58 * a;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(0, horizonY); ctx.lineTo(w, horizonY);
      ctx.stroke();

      const vpX = w * 0.5 + mx * 1.5;
      ctx.strokeStyle = colors.accent2;
      ctx.globalAlpha = 0.24 * a;
      ctx.lineWidth = 1;
      for (let i = -14; i <= 14; i++) {
        ctx.beginPath();
        ctx.moveTo(vpX + i * 32, horizonY);
        ctx.lineTo(vpX + i * 240, h + 20);
        ctx.stroke();
      }

      const rows = 14;
      for (let r = 0; r < rows; r++) {
        const p = ((r / rows) + (t * 0.22) % (1 / rows)) % 1;
        const eased = p * p;
        const y = horizonY + eased * (h - horizonY + 20);
        ctx.strokeStyle = colors.accent;
        ctx.globalAlpha = (0.08 + eased * 0.36) * a;
        ctx.beginPath();
        ctx.moveTo(0, y); ctx.lineTo(w, y);
        ctx.stroke();
      }
    }

    _drawSwissDots(t, colors, a) {
      const ctx = this.ctx;
      const w = this.width, h = this.height;
      const spacing = 34;
      const px = this.pointer.x;
      const py = this.pointer.y;
      const neutral = colors.light ? "#0f172a" : "#ffffff";

      for (let x = spacing * 0.5; x < w; x += spacing) {
        for (let y = spacing * 0.5; y < h; y += spacing) {
          const dist = Math.hypot(x - px, y - py);
          const ripple = Math.sin(dist * 0.025 - t * 2.4) * 0.5 + 0.5;
          const near = Math.max(0, 1 - dist / 240);
          const radius = 0.9 + near * 1.9 + ripple * 0.35;
          if (near > 0.15) {
            ctx.fillStyle = colors.accent;
            ctx.globalAlpha = (0.22 + near * 0.65) * a;
          } else {
            ctx.fillStyle = neutral;
            ctx.globalAlpha = (colors.light ? 0.15 : 0.11) * a;
          }
          ctx.beginPath();
          ctx.arc(x, y, radius, 0, Math.PI * 2);
          ctx.fill();
        }
      }
    }

    _drawBrutalistGrid(t, colors, a) {
      const ctx = this.ctx;
      const w = this.width, h = this.height;
      const cell = 48;
      const neutral = colors.light ? "#0f172a" : "#ffffff";

      ctx.strokeStyle = neutral;
      ctx.globalAlpha = 0.085 * a;
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let x = 0; x < w; x += cell) {
        ctx.moveTo(x + 0.5, 0); ctx.lineTo(x + 0.5, h);
      }
      for (let y = 0; y < h; y += cell) {
        ctx.moveTo(0, y + 0.5); ctx.lineTo(w, y + 0.5);
      }
      ctx.stroke();

      ctx.strokeStyle = colors.accent;
      ctx.globalAlpha = 0.38 * a;
      for (let x = cell * 2; x < w; x += cell * 4) {
        for (let y = cell * 2; y < h; y += cell * 4) {
          ctx.beginPath();
          ctx.moveTo(x - 4, y); ctx.lineTo(x + 4, y);
          ctx.moveTo(x, y - 4); ctx.lineTo(x, y + 4);
          ctx.stroke();
        }
      }

      const scanY = ((t * 95) % (h + 160)) - 80;
      const scanGrad = ctx.createLinearGradient(0, scanY - 48, 0, scanY + 2);
      scanGrad.addColorStop(0, "transparent");
      scanGrad.addColorStop(1, colors.accent);
      ctx.fillStyle = scanGrad;
      ctx.globalAlpha = 0.16 * a;
      ctx.fillRect(0, scanY - 48, w, 50);
      ctx.fillStyle = colors.accent;
      ctx.globalAlpha = 0.58 * a;
      ctx.fillRect(0, scanY, w, 1.2);
    }

    _drawAuroraPlasma(t, colors, a) {
      const ctx = this.ctx;
      const w = this.width, h = this.height;
      const mx = (this.pointer.x / Math.max(1, w) - 0.5) * 44;
      const my = (this.pointer.y / Math.max(1, h) - 0.5) * 44;
      const orbs = [
        { x: 0.25 + Math.sin(t * 0.35) * 0.14, y: 0.28 + Math.cos(t * 0.28) * 0.12, r: 0.46, col: colors.accent },
        { x: 0.75 + Math.cos(t * 0.31) * 0.14, y: 0.68 + Math.sin(t * 0.26) * 0.14, r: 0.50, col: colors.accent2 },
        { x: 0.52 + Math.sin(t * 0.22 + 2) * 0.18, y: 0.52 + Math.cos(t * 0.19) * 0.12, r: 0.38, col: colors.accent },
      ];
      orbs.forEach((orb) => {
        const ox = orb.x * w + mx;
        const oy = orb.y * h + my;
        const radius = Math.max(w, h) * orb.r;
        const grad = ctx.createRadialGradient(ox, oy, 10, ox, oy, radius);
        grad.addColorStop(0, orb.col);
        grad.addColorStop(1, "transparent");
        ctx.fillStyle = grad;
        ctx.globalAlpha = 0.22 * a;
        ctx.fillRect(0, 0, w, h);
      });
    }
  }

  window.OROS_BACKGROUNDS = OROS_BACKGROUNDS;
  window.OrosBackgroundEngine = OrosBackgroundEngine;
})();
