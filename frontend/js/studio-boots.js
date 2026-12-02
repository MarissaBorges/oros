/* OROS Boot Animation Library (10 Creative Interactive Startup Sequences) */
(function () {
  const OROS_BOOTS = [
    { id: "synaptic", name: "Sincronização Sináptica", tag: "Neural", desc: "Filamentos neurais disparam e convergem para acender o núcleo OROS." },
    { id: "artemis-telemetry", name: "Artemis Launch Sequence", tag: "Aerospace", desc: "Checklist de telemetria aeroespacial, leitura de módulos e barra de prontidão." },
    { id: "monolith-slice", name: "Monolith Reveal", tag: "Editorial", desc: "Corte arquitetônico minimalista com feixe de brasa e assinatura monumental." },
    { id: "brutalist-bios", name: "IND.GRID Terminal BIOS", tag: "Brutalist", desc: "Log de inicialização em grade brutalista com protocolo SECTOR_7." },
    { id: "singularity", name: "Colapso de Singularidade", tag: "Cósmico", desc: "Disco de acreção gravitacional espirala até o horizonte de eventos." },
    { id: "dyson", name: "Esfera de Dyson 3D", tag: "Orbital", desc: "Anéis giroscópicos tridimensionais se alinham e travam em órbita." },
    { id: "tesseract", name: "Tesseract 4D", tag: "Geometria", desc: "Projeção real de um hipercubo 4D rotacionando nos planos XW e YZ." },
    { id: "radar", name: "Radar Sintético (SAR)", tag: "Tático", desc: "Feixe polar varre o espaço revelando alvos e telemetria ativa." },
    { id: "kernel", name: "Kernel Arch / OROS", tag: "Terminal", desc: "Sequência de boot real: OpenJarvis, Ollama CUDA, Whisper e PipeWire." },
    { id: "decrypt", name: "Decriptação Quântica", tag: "Matrix", desc: "Glifos cifrados convergem linha a linha para a assinatura OROS." },
    { id: "lidar", name: "Varredura LIDAR 3D", tag: "Scan", desc: "Laser volumétrico reconstrói a malha topográfica do núcleo." },
    { id: "fission", name: "Fissão em Cadeia", tag: "Energia", desc: "Cascata de partículas com arcos energéticos em expansão controlada." },
    { id: "solaris", name: "Pulso Solaris LXXXV", tag: "Stark", desc: "Anéis concêntricos de reator carregando radialmente em alta precisão." },
    { id: "none", name: "Instantâneo (Sem Boot)", tag: "Rápido", desc: "Abre a área de trabalho imediatamente sem sequência visual." },
  ];

  class OrosBootPlayer {
    constructor(overlayEl, canvasEl, captionEl, skipBtn) {
      this.overlay = overlayEl;
      this.canvas = canvasEl;
      this.caption = captionEl;
      this.skipBtn = skipBtn;
      this.ctx = canvasEl ? canvasEl.getContext("2d") : null;
      this.rafId = null;
      this.active = false;
      this.resolveFn = null;

      this.skipBtn?.addEventListener("click", () => this.finish());
      this.overlay?.addEventListener("click", (e) => {
        if (e.target === this.overlay || e.target === this.canvas) this.finish();
      });
    }

    _resize() {
      if (!this.canvas) return { w: 600, h: 400 };
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      const w = window.innerWidth;
      const h = window.innerHeight;
      this.canvas.width = Math.floor(w * ratio);
      this.canvas.height = Math.floor(h * ratio);
      this.canvas.style.width = `${w}px`;
      this.canvas.style.height = `${h}px`;
      this.ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      return { w, h };
    }

    finish() {
      if (!this.active) return;
      this.active = false;
      if (this.rafId) cancelAnimationFrame(this.rafId);
      this.rafId = null;
      this.overlay?.classList.add("done");
      if (this.resolveFn) {
        const fn = this.resolveFn;
        this.resolveFn = null;
        fn();
      }
    }

    play(bootId = "synaptic", durationMs = 1750) {
      if (!this.overlay || !this.ctx || bootId === "none") {
        this.overlay?.classList.add("done");
        return Promise.resolve();
      }
      if (this.rafId) cancelAnimationFrame(this.rafId);
      this.active = true;
      this.overlay.classList.remove("done");
      const { w, h } = this._resize();
      const s = getComputedStyle(document.documentElement);
      const accent = s.getPropertyValue("--accent").trim() || "#7bf4c7";
      const accent2 = s.getPropertyValue("--accent-2").trim() || "#67b8ff";
      const textCol = s.getPropertyValue("--text").trim() || "#f1f5f9";
      const start = performance.now();

      const bootMeta = OROS_BOOTS.find((b) => b.id === bootId) || OROS_BOOTS[0];
      if (this.caption) this.caption.textContent = `OROS // ${bootMeta.name.toUpperCase()}`;

      // Pre-seed deterministic particles for the animation
      const seeds = Array.from({ length: 84 }, (_, i) => ({
        a: (i / 84) * Math.PI * 2 + (i % 7) * 0.2,
        r: 90 + (i * 37) % 260,
        spd: 0.6 + (i % 5) * 0.25,
        sz: 1.4 + (i % 3) * 1.1,
      }));

      return new Promise((resolve) => {
        this.resolveFn = resolve;

        const frame = (now) => {
          if (!this.active) return;
          const p = Math.min(1, (now - start) / durationMs);
          const ease = 1 - Math.pow(1 - p, 3);
          const ctx = this.ctx;
          ctx.clearRect(0, 0, w, h);
          const cx = w / 2, cy = h / 2;

          if (bootId === "singularity") {
            for (const pt of seeds) {
              const radius = pt.r * (1 - ease * 0.88) + 14;
              const angle = pt.a + p * 6.5 * pt.spd;
              const x = cx + Math.cos(angle) * radius;
              const y = cy + Math.sin(angle) * radius * 0.62;
              ctx.beginPath();
              ctx.fillStyle = pt.sz > 2 ? accent : accent2;
              ctx.globalAlpha = 0.25 + p * 0.75;
              ctx.arc(x, y, pt.sz, 0, Math.PI * 2);
              ctx.fill();
            }
            const flash = p > 0.78 ? (p - 0.78) / 0.22 : 0;
            const g = ctx.createRadialGradient(cx, cy, 2, cx, cy, 42 + flash * 180);
            g.addColorStop(0, "#ffffff");
            g.addColorStop(0.3, accent);
            g.addColorStop(1, "transparent");
            ctx.fillStyle = g;
            ctx.globalAlpha = 0.85;
            ctx.beginPath();
            ctx.arc(cx, cy, 42 + flash * 180, 0, Math.PI * 2);
            ctx.fill();
          } else if (bootId === "dyson") {
            for (let i = 0; i < 6; i++) {
              ctx.save();
              ctx.translate(cx, cy);
              ctx.rotate(p * (i % 2 ? 2.4 : -2.4) + i * 0.45);
              ctx.beginPath();
              ctx.setLineDash([14 + i * 6, 10]);
              ctx.strokeStyle = i % 2 ? accent : accent2;
              ctx.globalAlpha = 0.35 + ease * 0.55;
              ctx.lineWidth = i === 0 ? 2.4 : 1.3;
              const rad = (52 + i * 26) * (0.45 + ease * 0.55);
              ctx.ellipse(0, 0, rad, rad * (0.42 + (i % 3) * 0.18), 0, 0, Math.PI * 2);
              ctx.stroke();
              ctx.restore();
            }
            ctx.beginPath();
            ctx.fillStyle = accent;
            ctx.globalAlpha = 0.9;
            ctx.arc(cx, cy, 10 + Math.sin(p * Math.PI) * 8, 0, Math.PI * 2);
            ctx.fill();
          } else if (bootId === "tesseract") {
            const verts = [];
            for (let i = 0; i < 16; i++) {
              verts.push([i & 1 ? 1 : -1, i & 2 ? 1 : -1, i & 4 ? 1 : -1, i & 8 ? 1 : -1]);
            }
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
          } else if (bootId === "radar") {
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
          } else if (bootId === "kernel") {
            const lines = [
              "[ OK ] Mounted Arch Linux / Hyprland Context",
              "[ OK ] Started OpenJarvis Agent Orchestrator",
              "[ OK ] Loaded Ollama CUDA Engine (qwen2.5:3b · 100% GPU)",
              "[ OK ] Attached Obsidian Vault (/home/borges/minha-mente)",
              "[ OK ] Initialized Faster-Whisper Local STT",
              "[ OK ] Armed PipeWire Always-On Wake Daemon (OROS)",
              "[ OK ] Connected Antigravity CLI Coding Agent",
              "[READY] OROS Neural Workspace Online.",
            ];
            const visible = Math.max(1, Math.ceil(p * lines.length));
            ctx.font = "13px JetBrains Mono, monospace";
            const startX = Math.max(36, cx - 260);
            const startY = cy - (lines.length * 24) / 2;
            for (let i = 0; i < visible; i++) {
              const line = lines[i];
              ctx.fillStyle = line.startsWith("[READY]") ? accent : textCol;
              ctx.globalAlpha = i === visible - 1 ? 1 : 0.78;
              ctx.fillText(line, startX, startY + i * 26);
            }
          } else if (bootId === "decrypt") {
            const target = "O R O S   N E U R A L   C O R E";
            const chars = "01#$%@&*∆ΩΣλ";
            let out = "";
            for (let i = 0; i < target.length; i++) {
              if (target[i] === " ") out += " ";
              else if (p > (i / target.length) * 0.82) out += target[i];
              else out += chars[(i * 7 + Math.floor(now / 45)) % chars.length];
            }
            ctx.font = "600 24px JetBrains Mono, monospace";
            ctx.textAlign = "center";
            ctx.fillStyle = accent;
            ctx.globalAlpha = 0.95;
            ctx.fillText(out, cx, cy);
            ctx.fillStyle = accent2;
            ctx.globalAlpha = 0.35;
            ctx.fillRect(cx - 180, cy + 22, 360 * ease, 2);
            ctx.textAlign = "start";
          } else if (bootId === "lidar") {
            const scanY = cy - 150 + ease * 300;
            for (let row = -6; row <= 6; row++) {
              const ry = cy + row * 22;
              if (ry > scanY) continue;
              ctx.beginPath();
              for (let col = -9; col <= 9; col++) {
                const x = cx + col * 24;
                const dist = Math.hypot(col * 24, row * 22);
                const dome = Math.max(0, 1 - dist / 180) * -48;
                const y = ry + dome;
                if (col === -9) ctx.moveTo(x, y);
                else ctx.lineTo(x, y);
              }
              ctx.strokeStyle = accent;
              ctx.globalAlpha = 0.45;
              ctx.lineWidth = 1.2;
              ctx.stroke();
            }
            ctx.strokeStyle = accent2;
            ctx.globalAlpha = 0.9;
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.moveTo(cx - 240, scanY);
            ctx.lineTo(cx + 240, scanY);
            ctx.stroke();
          } else if (bootId === "fission") {
            for (const pt of seeds) {
              const r = ease * pt.r * 1.1;
              const x = cx + Math.cos(pt.a) * r;
              const y = cy + Math.sin(pt.a) * r;
              ctx.beginPath();
              ctx.moveTo(cx, cy);
              ctx.lineTo(x, y);
              ctx.strokeStyle = pt.sz > 2 ? accent : accent2;
              ctx.globalAlpha = (1 - p * 0.5) * 0.22;
              ctx.stroke();
              ctx.beginPath();
              ctx.fillStyle = accent;
              ctx.globalAlpha = 0.9;
              ctx.arc(x, y, pt.sz * 1.2, 0, Math.PI * 2);
              ctx.fill();
            }
          } else if (bootId === "artemis-telemetry") {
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
            ctx.setLineDash([4, 8]);
            ctx.beginPath();
            ctx.arc(cx, cy - 28, 92, p * 2, p * 2 + Math.PI * 1.6);
            ctx.stroke();
            ctx.setLineDash([]);

            ctx.textAlign = "center";
            ctx.font = "700 22px JetBrains Mono, monospace";
            ctx.fillStyle = textCol;
            ctx.globalAlpha = 0.95;
            ctx.fillText(`${pct}%`, cx, cy - 22);
            ctx.font = "600 10px JetBrains Mono, monospace";
            ctx.fillStyle = accent;
            ctx.fillText("ARTEMIS LAUNCH TELEMETRY // OROS-PRIME", cx, cy + 72);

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
              ctx.fillText(line, cx, cy + 100 + idx * 18);
            });
            ctx.textAlign = "start";
          } else if (bootId === "monolith-slice") {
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
            ctx.fillText("O R O S", cx, cy - 22);
            ctx.font = "500 11px JetBrains Mono, monospace";
            ctx.fillStyle = accent;
            ctx.globalAlpha = 0.85;
            ctx.fillText("MONOLITH NEURAL ARCHITECTURE", cx, cy + 28);
            ctx.textAlign = "start";
          } else if (bootId === "brutalist-bios") {
            const cell = 40;
            ctx.strokeStyle = textCol;
            ctx.globalAlpha = 0.06;
            ctx.lineWidth = 1;
            ctx.beginPath();
            for (let x = 0; x < w; x += cell) { ctx.moveTo(x, 0); ctx.lineTo(x, h); }
            for (let y = 0; y < h; y += cell) { ctx.moveTo(0, y); ctx.lineTo(w, y); }
            ctx.stroke();

            const bx = Math.max(40, cx - 230);
            const by = cy - 95;
            ctx.strokeStyle = accent;
            ctx.globalAlpha = 0.85;
            ctx.lineWidth = 1.5;
            ctx.strokeRect(bx, by, 460, 190);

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
              ctx.fillText(ln, bx + 18, by + 32 + idx * 24);
            });
          } else if (bootId === "solaris") {
            for (let ring = 0; ring < 5; ring++) {
              const rad = 46 + ring * 26;
              ctx.beginPath();
              ctx.strokeStyle = ring % 2 === 0 ? accent : accent2;
              ctx.lineWidth = ring === 1 ? 4 : 1.6;
              ctx.globalAlpha = 0.85 - ring * 0.1;
              ctx.arc(cx, cy, rad, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * Math.min(1, ease * (1.25 - ring * 0.08)));
              ctx.stroke();
            }
            ctx.font = "600 13px JetBrains Mono, monospace";
            ctx.textAlign = "center";
            ctx.fillStyle = accent;
            ctx.globalAlpha = 0.95;
            ctx.fillText(`${Math.round(ease * 100)}%`, cx, cy + 5);
            ctx.textAlign = "start";
          } else {
            // Default: synaptic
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
            ctx.fillStyle = "#ffffff";
            ctx.globalAlpha = 0.9;
            ctx.arc(cx, cy, 8 + ease * 10, 0, Math.PI * 2);
            ctx.fill();
          }

          ctx.globalAlpha = 1;
          if (p >= 1) {
            this.finish();
            return;
          }
          this.rafId = requestAnimationFrame(frame);
        };
        this.rafId = requestAnimationFrame(frame);
      });
    }
  }

  window.OROS_BOOTS = OROS_BOOTS;
  window.OrosBootPlayer = OrosBootPlayer;
})();
