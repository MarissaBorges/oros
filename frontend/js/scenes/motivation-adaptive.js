/** Faithful integration of OROS_DESIGN_SPEC/OROS_Motivation_Adaptive_V1.html. */

const MODES = ["ascension", "beyond", "ignition", "serenity"];
const clamp = (x) => Math.max(0, Math.min(1, x));
const ease = (x) => { const c = clamp(x); return c * c * (3 - 2 * c); };
const hash = (i) => { const n = Math.sin(i * 127.1 + 311.7) * 43758.5453; return n - Math.floor(n); };

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = String(text);
  return node;
}

export function mapMotivationPayload(scene) {
  const data = scene?.data || {};
  const ctx = data.context || {};
  const env = MODES.includes(data.environment) ? data.environment : "beyond";
  const segments = Array.isArray(data.segments) && data.segments.length
    ? data.segments.map((s) => ({
        id: String(s.id || "motivation"),
        context: env.toUpperCase(),
        text: String(s.text || ""),
        subtitle: ctx.basis ? String(ctx.basis).replaceAll("_", " ") : "",
      }))
    : [];
  const checkpoint = ctx.last_checkpoint || null;
  const checkpointStatus = checkpoint?.status || "absent";
  return {
    environment: env,
    segments,
    nextStep: data.next_step ? String(data.next_step) : null,
    insufficientInformation: Boolean(ctx.insufficient_information),
    checkpointStatus,
    checkpointSummary: checkpoint?.summary ? String(checkpoint.summary) : "",
    blockers: Array.isArray(ctx.blockers) ? ctx.blockers : [],
    lastVerified: ctx.last_verified_progress || null,
  };
}

export function createMotivationAdaptiveScene() {
  let root = null;
  let canvas = null;
  let g = null;
  let envLabel = null;
  let contextEl = null;
  let messageEl = null;
  let subEl = null;
  let scope = null;

  let model = { environment: "beyond", segments: [], nextStep: null, insufficientInformation: true, checkpointStatus: "absent", blockers: [] };
  let env = "beyond";
  let target = "beyond";
  let fade = 1;
  let t = 0;
  let last = 0;
  let w = 1;
  let h = 1;
  let px = 0;
  let py = 0;
  let mx = 0;
  let my = 0;
  let paused = false;
  let segmentIndex = 0;
  let raf = 0;
  let accent = "#38bdf8";
  let secondary = "#6366f1";

  const reduced = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function refreshTheme(style) {
    const s = style || (typeof getComputedStyle === "function" && typeof document !== "undefined" ? getComputedStyle(document.documentElement) : null);
    if (!s) return;
    accent = s.getPropertyValue?.("--accent-hex")?.trim() || "#38bdf8";
    secondary = s.getPropertyValue?.("--secondary-hex")?.trim() || "#6366f1";
  }

  function resize() {
    if (!canvas || !g) return;
    const cw = canvas.clientWidth;
    const ch = canvas.clientHeight;
    if (!cw || !ch) return;
    w = cw; h = ch;
    const d = Math.min(typeof devicePixelRatio === "number" ? devicePixelRatio : 1, 2);
    canvas.width = w * d; canvas.height = h * d;
    g.setTransform(d, 0, 0, d, 0, 0);
  }

  function glow(x, y, r, col) {
    const q = g.createRadialGradient(x, y, 0, x, y, r);
    q.addColorStop(0, col); q.addColorStop(1, `${col.slice(0, 7)}00`);
    g.fillStyle = q; g.fillRect(x - r, y - r, r * 2, r * 2);
  }
  function sky(top, bottom) {
    const q = g.createLinearGradient(0, 0, 0, h);
    q.addColorStop(0, top); q.addColorStop(1, bottom);
    g.fillStyle = q; g.fillRect(0, 0, w, h);
  }

  function ascension(s) {
    sky("#030b1d", "#8c7075");
    const hy = h * (0.40 + 0.18 * ease(s / 18));
    const x = w * 0.68 + px * 15;
    glow(x, hy, h * 0.65, `${accent}55`);
    glow(x, hy, h * 0.30, "#ffd6a080");
    g.fillStyle = "#fff0d4"; g.beginPath(); g.arc(x, hy, h * 0.027, 0, Math.PI * 2); g.fill();
    for (let l = 0; l < 7; l++) {
      g.beginPath(); g.moveTo(-20, h);
      for (let i = -20; i < w + 25; i += 6) {
        const q = (i / w) * 10 + l * 3 + s * 0.012 * (l + 1) + px * 0.25 * l;
        const v = Math.sin(q) * 0.3 + Math.sin(q * 2.4) * 0.16 + Math.cos(q * 0.57) * 0.38 + Math.sin(q * 5.4) * 0.07;
        g.lineTo(i, h * (0.49 + l * 0.076) + v * h * (0.24 + l * 0.025) + py * l * 5 + ease(s / 18) * h * 0.10);
      }
      g.lineTo(w + 25, h);
      g.fillStyle = ["#68788b", "#536477", "#35495e", "#263b50", "#172b40", "#0b1a2b", "#050d19"][l];
      g.fill();
    }
    for (let i = 0; i < 36; i++) {
      g.save();
      g.translate((((hash(i + 9) * 1.4 + s * 0.006 * (1 + (i % 3))) % 1.4) - 0.2) * w, hy + hash(i + 70) * h * 0.42);
      g.scale(2.8, 0.24);
      glow(0, 0, h * (0.12 + hash(i + 40) * 0.16), "#d4e7f329");
      g.restore();
    }
  }

  function beyond(s) {
    sky("#02030e", "#090d24");
    glow(w * 0.72 + px * 15, h * 0.36, h * 0.7, `${secondary}55`);
    glow(w * 0.35, h * 0.68, h * 0.65, `${accent}35`);
    for (let i = 0; i < 360; i++) {
      const z = 1 - ((hash(i + 200) + s * 0.025) % 1);
      const x = (hash(i) * 2 - 1) * w * 0.46;
      const y = (hash(i + 90) * 2 - 1) * h * 0.46;
      const f = 1 / (0.28 + z);
      const X = w * 0.5 + x * f + px * 20;
      const Y = h * 0.5 + y * f + py * 20;
      g.strokeStyle = i % 7 === 0 ? `${accent}aa` : "#dceaff90";
      g.lineWidth = Math.min(2, f * 0.55);
      g.beginPath(); g.moveTo(X, Y); g.lineTo(X + x * 0.012 * f, Y + y * 0.012 * f); g.stroke();
    }
    glow(w * 0.5, h * 0.5, h * 0.24, "#f2eaff40");
  }

  function ignition(s) {
    sky("#020409", "#0b1420");
    const x = w * 0.5 + px * 16; const y = h * 0.49 + py * 10;
    glow(x, y, h * 0.55, `${accent}50`);
    glow(x, y, h * 0.17, "#f2f8ffcc");
    for (let i = 0; i < 22; i++) {
      const z = ((i / 22) + s * 0.075) % 1;
      const k = z ** 2.5;
      const rw = w * (0.04 + k * 0.65); const rh = h * (0.06 + k * 0.75);
      g.strokeStyle = `${i % 3 === 0 ? accent : secondary}${Math.round(15 + k * 90).toString(16).padStart(2, "0")}`;
      g.lineWidth = 0.7 + k * 1.5;
      g.beginPath();
      for (let j = 0; j <= 8; j++) {
        const q = (j * Math.PI) / 4 + Math.PI / 8;
        const X = x + Math.cos(q) * rw; const Y = y + Math.sin(q) * rh;
        if (j) g.lineTo(X, Y); else g.moveTo(X, Y);
      }
      g.stroke();
    }
  }

  function serenity(s) {
    sky("#020919", "#223b54");
    const hy = h * 0.48; const x = w * 0.7 + px * 8;
    glow(x, h * 0.22, h * 0.32, `${secondary}45`);
    g.fillStyle = "#dceaff"; g.beginPath(); g.arc(x, h * 0.22, h * 0.033, 0, Math.PI * 2); g.fill();
    for (let i = 0; i < 150; i++) {
      g.fillStyle = "#d8e7ff77"; g.fillRect(hash(i) * w, hash(i + 40) * hy * 0.86, 1, 1);
    }
    g.fillStyle = "#071523"; g.fillRect(0, hy, w, h - hy);
    for (let j = 0; j < 70; j++) {
      const p = j / 70; const y = hy + p * p * (h - hy); const amp = 1 + p * 7;
      g.beginPath();
      for (let X = 0; X <= w; X += 8) {
        const Y = y + Math.sin(X / (22 + p * 70) + s * 0.6 + j * 0.3) * amp * 0.4 + Math.cos(X * 0.025 - s * 0.4) * amp * 0.3;
        if (X) g.lineTo(X, Y); else g.moveTo(X, Y);
      }
      g.strokeStyle = `${j % 4 === 0 ? accent : "#6d9cb9"}${Math.round(15 + p * 40).toString(16).padStart(2, "0")}`;
      g.stroke();
    }
  }

  function updateWords() {
    if (envLabel) envLabel.textContent = env.toUpperCase();
    const seg = model.segments[Math.min(segmentIndex, Math.max(0, model.segments.length - 1))];
    if (contextEl) contextEl.textContent = seg?.context || env.toUpperCase();
    if (messageEl) {
      messageEl.textContent = seg?.text || (model.insufficientInformation ? "Contexto insuficiente para recomendar um próximo passo." : "Sem mensagem registrada.");
    }
    if (subEl) {
      const parts = [];
      if (model.nextStep) parts.push(`Próximo passo elegível: ${model.nextStep}`);
      if (model.checkpointStatus && model.checkpointStatus !== "absent") {
        parts.push(`Checkpoint: ${model.checkpointStatus}`);
      }
      subEl.textContent = parts.join(" · ");
    }
  }

  function frame(now) {
    raf = 0;
    const dt = last ? Math.min(0.05, (now - last) / 1000) : 0;
    last = now;
    const isReduced = reduced();
    if (!paused) {
      t += dt;
      if (target !== env) {
        fade = Math.max(0, fade - dt * 0.8);
        if (fade === 0) { env = target; t = 0; updateWords(); }
      } else {
        fade = Math.min(1, fade + dt * 0.8);
      }
    }
    if (isReduced) { px = py = 0; fade = 1; env = target; }
    else { px += (mx - px) * 0.04; py += (my - py) * 0.04; }

    if (g && w && h) {
      const s = isReduced ? 10 : t;
      ({ ascension, beyond, ignition, serenity }[env])(s);
      const v = g.createRadialGradient(w * 0.5, h * 0.5, h * 0.1, w * 0.5, h * 0.5, w * 0.65);
      v.addColorStop(0, "#00000018"); v.addColorStop(1, "#01040cbb");
      g.fillStyle = v; g.fillRect(0, 0, w, h);
      g.fillStyle = `rgba(2,4,10,${1 - fade})`;
      g.fillRect(0, 0, w, h);
    }

    if (root && typeof document !== "undefined" && !document.hidden) {
      raf = requestAnimationFrame(frame);
      scope?.trackRaf(raf);
    }
  }

  function start() {
    if (!raf && typeof requestAnimationFrame === "function" && (typeof document === "undefined" || !document.hidden)) {
      last = 0;
      raf = requestAnimationFrame(frame);
      scope?.trackRaf(raf);
    }
  }

  return {
    mount(container, ctx = {}) {
      scope = ctx.scope || null;
      paused = false; t = 0; segmentIndex = 0;
      model = mapMotivationPayload(ctx.scene);
      env = target = model.environment;
      fade = 1;
      refreshTheme(ctx.theme);

      root = el("section", "evt-motivation");
      canvas = el("canvas", "evt-mot-canvas");
      g = canvas.getContext?.("2d") || null;
      scope?.trackCanvas(canvas);

      const header = el("header", "evt-mot-head");
      header.appendChild(document.createTextNode("O.R.O.S. / MOTIVATION "));
      envLabel = el("span", "", env.toUpperCase());
      header.appendChild(envLabel);

      const words = el("section", "evt-mot-words");
      contextEl = el("small", "", "");
      messageEl = el("h1", "", "");
      subEl = el("p", "", "");
      words.append(contextEl, messageEl, subEl);

      root.append(canvas, header, words);
      container.replaceChildren(root);

      scope?.trackListener(root, "pointermove", (e) => {
        if (!w || !h) return;
        const r = root.getBoundingClientRect();
        mx = (e.clientX - r.left) / w - 0.5;
        my = (e.clientY - r.top) / h - 0.5;
      });
      if (typeof ResizeObserver === "function") {
        const ro = new ResizeObserver(resize);
        ro.observe(root);
        scope?.trackObserver(ro);
      }
      if (typeof document !== "undefined") {
        scope?.trackListener(document, "visibilitychange", () => {
          if (document.hidden) { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; }
          else start();
        });
      }
      resize();
      updateWords();
      start();
    },
    enter() {},
    update(scene, ctx = {}) {
      model = mapMotivationPayload(scene);
      target = model.environment;
      if (ctx.theme) refreshTheme(ctx.theme);
      updateWords();
    },
    onTTSSegment(i) {
      segmentIndex = Math.max(0, Math.floor(Number(i) || 0));
      updateWords();
    },
    refreshTheme,
    updateTheme: refreshTheme,
    pause() { paused = true; },
    resume() { paused = false; start(); },
    exit() { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; },
    destroy() { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; paused = false; root = null; canvas = null; g = null; scope = null; },
  };
}
