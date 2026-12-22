/** Spector Opportunity Intelligence V2 — Radar Genesis (faithful to OROS_Spector_Opportunity_V2.html). */

const STAGE_LABELS = Object.freeze([
  "01 / Geographic Scan",
  "02 / Data Acquisition",
  "03 / Opportunity Classification",
  "04 / Decision Required",
]);

const fmtCount = (n) => (Number.isFinite(n) && n >= 0 ? String(Math.round(n)) : "—");
const toNumOrNull = (v) => (v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v)) ? Number(v) : null);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = String(text);
  return node;
}

export function mapSpectorPayload(dataOrScene) {
  const data = dataOrScene?.data || dataOrScene || {};
  const cats = (Array.isArray(data.categories) ? data.categories : [])
    .filter((c) => c && typeof c === "object" && (c.name || c.title))
    .map((c) => ({
      key: String(c.key || c.name || ""),
      name: String(c.name || c.title),
      count: toNumOrNull(c.count),
      unit: String(c.unit || "unique_companies"),
    }));
  const geo = data.geography && typeof data.geography === "object" ? data.geography : {};
  const attempt = data.latest_attempt && typeof data.latest_attempt === "object" ? data.latest_attempt : null;
  return {
    demo: Boolean(data.demo),
    readOnly: data.read_only !== false,
    availability: String(data.availability || "unknown"),
    region: data.region || geo.region || null,
    coverage: data.coverage || (geo.region ? "Região informada na última busca" : "Cobertura não informada"),
    mapNote: geo.map_note || (geo.has_geometry ? "Coordenadas registradas" : "Mapa esquemático · sem coordenadas reais"),
    hasGeometry: Boolean(geo.has_geometry),
    collected: toNumOrNull(data.collected),
    evaluatedCompanies: toNumOrNull(data.evaluated_companies),
    lastSearch: data.lastSearch || data.latest_completed?.updated_at || null,
    timezone: String(data.timezone || "America/Sao_Paulo"),
    pendingHighScore: toNumOrNull(data.pendingHighScore),
    scoreThreshold: toNumOrNull(data.score_threshold),
    latestAttemptStatus: attempt?.status || null,
    categories: cats,
    narration: Array.isArray(data.narration) ? data.narration : [],
  };
}

function formatSearchDate(raw, tz) {
  if (!raw) return "Não informada";
  const d = new Date(raw);
  if (Number.isNaN(d.getTime())) return "Não informada";
  try {
    return new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short", timeZone: tz || "America/Sao_Paulo" }).format(d);
  } catch {
    return new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" }).format(d);
  }
}

export function createSpectorOpportunityScene() {
  let root = null;
  let canvas = null;
  let ctx = null;
  let demoEl = null;
  let statusEl = null;
  let countEl = null;
  let dateEl = null;
  let coverageEl = null;
  let stageEl = null;
  let regionEl = null;
  let mapnoteEl = null;
  let narrativeEl = null;
  let centerEl = null;
  let barsEl = null;
  let pendingEl = null;
  let collectionPanel = null;
  let categoriesPanel = null;
  let approvalPanel = null;
  let stepsEl = null;
  let playBtn = null;
  let scope = null;

  let data = mapSpectorPayload({});
  let step = 0;
  let playing = true;
  let raf = 0;
  let w = 1;
  let h = 1;
  let dpr = 1;
  let clock = 0;
  let lastFrame = 0;
  let formation = 0;
  let accent = "#ad8aff";
  let secondary = "#68c9cf";

  const reduced = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function refreshTheme(css) {
    const s = css || (typeof getComputedStyle === "function" && typeof document !== "undefined" ? getComputedStyle(document.documentElement) : null);
    if (!s) return;
    accent = s.getPropertyValue?.("--accent-hex")?.trim() || "#ad8aff";
    secondary = s.getPropertyValue?.("--secondary-hex")?.trim() || "#68c9cf";
  }

  function resize() {
    if (!canvas || !ctx) return;
    const cw = canvas.clientWidth;
    const ch = canvas.clientHeight;
    if (!cw || !ch) return;
    dpr = Math.min(2, typeof devicePixelRatio === "number" ? devicePixelRatio : 1);
    w = cw;
    h = ch;
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function buildNarrationText(idx) {
    const seg = data.narration.find((n) => n && (n.stage === idx || n.id === `spector_0${idx + 1}`));
    if (seg?.text) return String(seg.text);
    const when = formatSearchDate(data.lastSearch, data.timezone);
    const fallback = [
      `Última região explorada: ${data.region || "não informada"}.`,
      `Última busca: ${when}. Empresas coletadas: ${fmtCount(data.collected)}.`,
      data.categories.length
        ? `Principais objetivos comerciais: ${data.categories.slice(0, 3).map((c) => `${c.name} (${fmtCount(c.count)})`).join(" · ")}`
        : "Classificação comercial não disponível.",
      `Abordagens de alto score aguardando aprovação: ${fmtCount(data.pendingHighScore)}.`,
    ];
    return fallback[idx] || "";
  }

  function renderUI() {
    if (!root) return;
    if (demoEl) demoEl.hidden = !data.demo;
    if (statusEl) {
      statusEl.textContent = data.availability === "available"
        ? "BRIEFING COMERCIAL"
        : `ESTADO · ${data.availability.toUpperCase()}`;
    }
    if (countEl) countEl.textContent = fmtCount(data.collected);
    if (pendingEl) pendingEl.textContent = fmtCount(data.pendingHighScore);
    if (dateEl) dateEl.textContent = formatSearchDate(data.lastSearch, data.timezone);
    if (coverageEl) {
      const attemptWarn = data.latestAttemptStatus && ["failed", "error", "interrupted"].includes(data.latestAttemptStatus)
        ? " · tentativa recente falhou"
        : "";
      coverageEl.textContent = `${data.coverage}${attemptWarn}`;
    }
    if (regionEl) regionEl.textContent = data.region || "Região não informada";
    if (mapnoteEl) mapnoteEl.textContent = data.mapNote;
    if (stageEl) stageEl.textContent = STAGE_LABELS[step] || STAGE_LABELS[0];
    if (narrativeEl) narrativeEl.textContent = buildNarrationText(step);

    if (barsEl) {
      barsEl.replaceChildren();
      const cats = data.categories;
      if (!cats.length) {
        barsEl.appendChild(el("p", "evt-spector-muted", "Classificação não disponível."));
      } else {
        const max = Math.max(1, ...cats.map((c) => (Number.isFinite(c.count) ? c.count : 0)));
        cats.slice(0, 5).forEach((c) => {
          const row = el("div", "evt-spector-category");
          row.append(el("span", "", c.name), el("span", "", fmtCount(c.count)));
          const bar = el("div", "evt-spector-bar");
          const fill = el("i", "");
          fill.style.width = `${Number.isFinite(c.count) ? Math.max(0, (c.count / max) * 100) : 0}%`;
          bar.appendChild(fill);
          barsEl.append(row, bar);
        });
      }
    }

    [[collectionPanel, 1], [categoriesPanel, 2], [approvalPanel, 3]].forEach(([panel, s]) => {
      if (!panel) return;
      panel.classList.toggle("active", step === s);
      panel.classList.toggle("revealed", step >= s);
    });
    if (stepsEl) {
      Array.from(stepsEl.children).forEach((b, i) => {
        b.classList.toggle("on", i === step);
        b.setAttribute("aria-current", i === step ? "step" : "false");
      });
    }
    if (playBtn) playBtn.textContent = playing ? "Pausar" : "Retomar";
  }

  function select(i) {
    step = Math.max(0, Math.min(3, Number(i) || 0));
    if (step === 0) formation = 0;
    renderUI();
    if (centerEl) {
      centerEl.classList.remove("reveal");
      void centerEl.offsetWidth;
      centerEl.classList.add("reveal");
    }
  }

  function draw(now) {
    raf = 0;
    if (!root || (typeof document !== "undefined" && document.hidden)) return;
    const dt = lastFrame ? Math.min(50, now - lastFrame) : 0;
    lastFrame = now;
    if (playing) {
      clock += dt;
      formation += dt;
    }
    const t = clock / 1000;
    const f = reduced() ? 1 : Math.min(1, formation / 4200);
    const ease = (x) => 1 - Math.pow(1 - Math.max(0, Math.min(1, x)), 3);
    const phase = (a, b) => ease((f - a) / (b - a));

    if (ctx && w && h) {
      ctx.clearRect(0, 0, w, h);
      const cx = w * 0.49;
      const cy = h * 0.43;
      const R = Math.min(w * 0.22, h * 0.32);
      const tau = Math.PI * 2;
      ctx.save();
      ctx.translate(cx, cy);

      // Singular Ignition glow
      const glow = ctx.createRadialGradient(0, 0, 0, 0, 0, R * 1.65);
      glow.addColorStop(0, `${accent}25`);
      glow.addColorStop(1, "#090a1100");
      ctx.globalAlpha = phase(0, 0.3);
      ctx.fillStyle = glow;
      ctx.fillRect(-R * 2, -R * 2, R * 4, R * 4);
      ctx.globalAlpha = 1;

      const arc = (r, p, alpha, width = 1, start = -Math.PI / 2) => {
        if (p <= 0) return;
        ctx.globalAlpha = alpha;
        ctx.strokeStyle = accent;
        ctx.lineWidth = width;
        ctx.beginPath();
        ctx.arc(0, 0, r, start, start + tau * p);
        ctx.stroke();
        if (p < 1) {
          const a = start + tau * p;
          ctx.fillStyle = "#f4eaff";
          ctx.shadowColor = accent;
          ctx.shadowBlur = 14;
          ctx.beginPath();
          ctx.arc(Math.cos(a) * r, Math.sin(a) * r, 2.5, 0, tau);
          ctx.fill();
          ctx.shadowBlur = 0;
        }
        ctx.globalAlpha = 1;
      };

      // Radar Genesis: concentric rings traced individually (~4.2s total)
      arc(R + 20, phase(0, 0.35), 0.4);
      arc(R, phase(0.08, 0.43), 0.9, 1.7);
      for (let i = 1; i <= 4; i++) {
        arc((R * i) / 4, phase(0.13 + i * 0.055, 0.45 + i * 0.055), 0.38, 1, -Math.PI / 2 + i * 0.4);
      }
      // 120 staggered radial tick marks
      for (let i = 0; i < 120; i++) {
        const p = phase(0.25 + (i / 120) * 0.22, 0.32 + (i / 120) * 0.22);
        if (!p) continue;
        const a = (i * tau) / 120 - Math.PI / 2;
        const r = R + 8;
        ctx.globalAlpha = p * (i % 10 === 0 ? 0.8 : 0.28);
        ctx.strokeStyle = accent;
        ctx.beginPath();
        ctx.moveTo(Math.cos(a) * r, Math.sin(a) * r);
        ctx.lineTo(Math.cos(a) * (r + (i % 10 === 0 ? 10 : 4) * p), Math.sin(a) * (r + (i % 10 === 0 ? 10 : 4) * p));
        ctx.stroke();
      }
      ctx.globalAlpha = 1;

      // Geographic Formation: clipped wavy schematic mesh + sweep
      ctx.save();
      ctx.beginPath();
      ctx.arc(0, 0, R, 0, tau);
      ctx.clip();
      ctx.globalAlpha = phase(0.2, 0.6) * 0.8;
      ctx.fillStyle = "#111321";
      ctx.fillRect(-R, -R, R * 2, R * 2);
      ctx.strokeStyle = accent;
      ctx.lineWidth = 0.65;
      for (let i = -12; i <= 12; i++) {
        const p = phase(0.28 + ((i + 12) / 24) * 0.23, 0.58 + ((i + 12) / 24) * 0.23);
        ctx.globalAlpha = 0.22 * p;
        for (let axis = 0; axis < 2; axis++) {
          ctx.beginPath();
          for (let j = 0; j <= Math.floor(32 * p); j++) {
            const q = j - 16;
            const x = (q * R) / 12;
            const y = (i * R) / 10 + Math.sin(q * 0.65 + i * 0.45) * R * 0.055;
            const X = axis ? y : x;
            const Y = axis ? x : y;
            if (j) ctx.lineTo(X, Y);
            else ctx.moveTo(X, Y);
          }
          ctx.stroke();
        }
      }
      ctx.globalAlpha = 1;
      for (let i = 1; i <= 4; i++) arc((R * i) / 4, phase(0.2 + i * 0.05, 0.5 + i * 0.05), 0.27);

      // Signal Acquisition: rotating conic sweep
      const a = t * 0.8 - Math.PI / 2;
      ctx.globalAlpha = phase(0.65, 0.95);
      if (typeof ctx.createConicGradient === "function") {
        const sweep = ctx.createConicGradient(a, 0, 0);
        sweep.addColorStop(0, `${accent}00`);
        sweep.addColorStop(0.78, `${accent}00`);
        sweep.addColorStop(1, `${accent}66`);
        ctx.fillStyle = sweep;
        ctx.fillRect(-R, -R, R * 2, R * 2);
      }
      ctx.strokeStyle = accent;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(Math.cos(a) * R, Math.sin(a) * R);
      ctx.stroke();
      ctx.globalAlpha = 1;

      // Decorative dots appear ONLY in explicit demo mode (never pretended to be real companies).
      if (data.demo) {
        for (let i = 0; i < 42; i++) {
          const p = phase(0.58 + (i / 42) * 0.24, 0.72 + (i / 42) * 0.28);
          if (!p) continue;
          const ang = i * 2.39996;
          const rad = R * 0.88 * Math.sqrt((i + 0.5) / 42);
          const x = Math.cos(ang) * rad;
          const y = Math.sin(ang) * rad;
          ctx.globalAlpha = p * (0.5 + 0.5 * Math.pow(Math.max(0, Math.cos(a - ang)), 8));
          ctx.fillStyle = step >= 2 && i % 3 === 1 ? secondary : accent;
          ctx.shadowColor = ctx.fillStyle;
          ctx.shadowBlur = 8;
          ctx.beginPath();
          ctx.arc(x, y, 2.4 * p, 0, tau);
          ctx.fill();
          ctx.shadowBlur = 0;
          ctx.strokeStyle = ctx.fillStyle;
          ctx.globalAlpha = 0.2 * p;
          ctx.beginPath();
          ctx.arc(x, y, 4 + ((t * 8 + i) % 12), 0, tau);
          ctx.stroke();
        }
      }
      ctx.restore();

      ctx.globalAlpha = 1;
      arc(R, phase(0.08, 0.43), 0.85, 1.5);
      // Origin crosshair
      ctx.globalAlpha = phase(0.05, 0.3);
      ctx.fillStyle = accent;
      ctx.beginPath();
      ctx.arc(0, 0, 3, 0, tau);
      ctx.fill();
      ctx.strokeStyle = accent;
      ctx.beginPath();
      ctx.moveTo(-12, 0);
      ctx.lineTo(12, 0);
      ctx.moveTo(0, -12);
      ctx.lineTo(0, 12);
      ctx.stroke();
      ctx.restore();
    }

    if (root && typeof requestAnimationFrame === "function") {
      raf = requestAnimationFrame(draw);
      scope?.trackRaf(raf);
    }
  }

  function start() {
    if (!raf && typeof requestAnimationFrame === "function" && (typeof document === "undefined" || !document.hidden)) {
      lastFrame = 0;
      raf = requestAnimationFrame(draw);
      scope?.trackRaf(raf);
    }
  }

  return {
    mount(container, mountCtx = {}) {
      scope = mountCtx.scope || null;
      data = mapSpectorPayload(mountCtx.scene);
      step = 0;
      playing = true;
      clock = 0;
      formation = 0;
      lastFrame = 0;
      refreshTheme(mountCtx.theme);

      root = el("section", "evt-spector");
      canvas = el("canvas", "evt-spector-canvas");
      canvas.setAttribute("aria-hidden", "true");
      ctx = canvas.getContext?.("2d") || null;
      scope?.trackCanvas(canvas);

      const main = el("div", "evt-spector-main");
      const header = el("header", "evt-spector-header");
      const hLeft = el("div", "");
      hLeft.append(el("div", "evt-spector-eyebrow", "OROS / SPECTOR"), el("h1", "", "Opportunity Intelligence"));
      const hRight = el("div", "");
      demoEl = el("div", "evt-spector-demo", "DEMONSTRAÇÃO · DADOS FICTÍCIOS");
      demoEl.hidden = !data.demo;
      statusEl = el("small", "", "BRIEFING COMERCIAL");
      hRight.append(demoEl, statusEl);
      header.append(hLeft, hRight);

      const layout = el("div", "evt-spector-layout");
      collectionPanel = el("section", "evt-spector-panel");
      countEl = el("div", "evt-spector-num", "—");
      dateEl = el("div", "evt-spector-time", "—");
      coverageEl = el("div", "evt-spector-muted", "");
      collectionPanel.append(
        el("div", "evt-spector-eyebrow", "Última prospecção"),
        countEl,
        el("div", "", "Empresas coletadas"),
        el("div", "evt-spector-divider", ""),
        el("small", "", "Última busca"),
        dateEl,
        coverageEl,
      );

      centerEl = el("section", "evt-spector-center reveal");
      stageEl = el("div", "evt-spector-stage", STAGE_LABELS[0]);
      regionEl = el("h2", "", "");
      mapnoteEl = el("div", "evt-spector-muted", "");
      narrativeEl = el("p", "evt-spector-narrative", "");
      narrativeEl.setAttribute("aria-live", "polite");
      centerEl.append(stageEl, regionEl, mapnoteEl, narrativeEl);

      const rightCol = el("section", "");
      categoriesPanel = el("div", "evt-spector-panel");
      barsEl = el("div", "");
      categoriesPanel.append(
        el("div", "evt-spector-eyebrow", "Objetivos comerciais"),
        el("h2", "", "Oportunidades"),
        barsEl,
        el("small", "", "Uma empresa pode ter várias oportunidades"),
      );
      approvalPanel = el("div", "evt-spector-panel approval");
      approvalPanel.style.marginTop = "16px";
      pendingEl = el("div", "evt-spector-num", "—");
      approvalPanel.append(
        el("div", "evt-spector-eyebrow", "Decisão necessária"),
        pendingEl,
        el("div", "", "Abordagens de alto score"),
        el("p", "evt-spector-muted", "Aguardando aprovação para iniciar o primeiro contato."),
        el("small", "", "Fila atual · não apenas a última busca"),
      );
      rightCol.append(categoriesPanel, approvalPanel);
      layout.append(collectionPanel, centerEl, rightCol);

      const footer = el("footer", "evt-spector-footer");
      const controls = el("div", "evt-spector-controls");
      const prevBtn = el("button", "", "←"); prevBtn.type = "button"; prevBtn.setAttribute("aria-label", "Etapa anterior"); prevBtn.onclick = () => select(step - 1);
      playBtn = el("button", "", "Pausar"); playBtn.type = "button"; playBtn.onclick = () => { playing = !playing; renderUI(); };
      const nextBtn = el("button", "", "→"); nextBtn.type = "button"; nextBtn.setAttribute("aria-label", "Próxima etapa"); nextBtn.onclick = () => select(step + 1);
      stepsEl = el("div", "evt-spector-steps");
      STAGE_LABELS.forEach((lbl, i) => {
        const b = el("button", "", "");
        b.type = "button";
        b.setAttribute("aria-label", lbl);
        b.onclick = () => select(i);
        stepsEl.appendChild(b);
      });
      controls.append(prevBtn, playBtn, nextBtn, stepsEl);
      footer.append(controls);

      main.append(header, layout, footer);
      root.append(canvas, main);
      container.replaceChildren(root);

      scope?.trackListener(root, "keydown", (e) => {
        if (e.target?.tagName === "BUTTON") return;
        if (e.key === "ArrowRight") select(step + 1);
        if (e.key === "ArrowLeft") select(step - 1);
      });
      if (typeof ResizeObserver === "function") {
        const ro = new ResizeObserver(resize);
        ro.observe(root);
        scope?.trackObserver(ro);
      }

      resize();
      renderUI();
      start();
    },
    enter() {},
    update(scene, updateCtx = {}) {
      data = mapSpectorPayload(scene);
      if (updateCtx.theme) refreshTheme(updateCtx.theme);
      renderUI();
    },
    select,
    onTTSSegment(segOrIndex) {
      if (typeof segOrIndex === "number") { select(segOrIndex); return; }
      const id = String(segOrIndex?.id || "");
      const m = /^spector_0([1-4])$/.exec(id);
      if (m) select(Number(m[1]) - 1);
    },
    setPlaying(v) { playing = Boolean(v); renderUI(); },
    replay() { select(0); },
    refreshTheme,
    updateTheme: refreshTheme,
    pause() { playing = false; renderUI(); },
    resume() { playing = true; renderUI(); start(); },
    exit() { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; },
    destroy() { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; playing = false; root = null; canvas = null; ctx = null; scope = null; },
  };
}
