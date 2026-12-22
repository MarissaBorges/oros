/** Faithful integration of OROS_DESIGN_SPEC/OROS_Weekly_Focus_Pathfinder_V11.html. */

const clamp = (v) => Math.max(0, Math.min(1, v));
const ease = (v) => { const c = clamp(v); return c * c * (3 - 2 * c); };
const mix = (a, b, t) => a + (b - a) * t;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = String(text);
  return node;
}

export function mapPathfinderPayload(scene) {
  const data = scene?.data || {};
  const availability = scene?.availability || (Array.isArray(data.objectives) && data.objectives.length ? "available" : "empty");
  const blockedStates = new Set(["unavailable", "failed", "not_configured", "unauthorized"]);
  const rawGoals = Array.isArray(data.objectives) ? data.objectives : [];
  const goals = rawGoals.slice(0, 8).map((o) => {
    const steps = (Array.isArray(o.milestones) ? o.milestones : []).slice(0, 12).map((s) => ({
      title: String(s.title || "Marco"),
      done: s.completed === true,
      notes: s.notes ? String(s.notes) : "",
    }));
    const progressKnown = Boolean(o.progress_known) && Number.isFinite(Number(o.progress_percent));
    const blockers = Array.isArray(o.blockers) ? o.blockers.map(String).filter(Boolean) : [];
    return {
      id: String(o.id || ""),
      title: String(o.description || "Objetivo"),
      category: String(o.project_name || "ESTRATÉGIA"),
      result: o.next_action ? `Próxima ação: ${o.next_action}` : "",
      blocker: blockers.join(" · "),
      progressKnown,
      progressPercent: progressKnown ? Number(o.progress_percent) : null,
      nextMilestone: o.next_milestone ? String(o.next_milestone) : null,
      steps,
    };
  });
  return {
    available: !blockedStates.has(availability) && goals.length > 0,
    availability: blockedStates.has(availability) ? availability : goals.length ? "available" : "empty",
    goals,
  };
}

export function createWeeklyFocusPathfinderScene() {
  let root = null;
  let canvas = null;
  let g = null;
  let overviewEl = null;
  let summaryEl = null;
  let detailEl = null;
  let categoryEl = null;
  let goalEl = null;
  let resultEl = null;
  let percentEl = null;
  let progressBar = null;
  let milestonesEl = null;
  let nextEl = null;
  let warningEl = null;
  let endingEl = null;
  let scope = null;

  let model = { available: false, availability: "empty", goals: [] };
  let index = 0;
  let phase = "overview";
  let elapsed = 0;
  let clock = 0;
  let last = 0;
  let paused = false;
  let w = 1;
  let h = 1;
  let cam = { x: 0, z: 0, f: 0 };
  let mx = 0;
  let my = 0;
  let px = 0;
  let py = 0;
  let raf = 0;
  let accent = "#38bdf8";
  let secondary = "#6366f1";

  const reduced = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const gx = (i) => (i - (model.goals.length - 1) / 2) * 4;
  const route = (i, z) => gx(i) + Math.sin(z * 0.29 + gx(i) * 0.2) * 0.85 + Math.sin(z * 0.12) * 0.6;
  const terrain = (x, z) => 0.32 * Math.sin(x * 0.8 + z * 0.32) + 0.3 * Math.cos(z * 0.5 - x * 0.7) + 0.13 * Math.sin(x * 2.1 + z * 0.8) + 0.75 * Math.exp(-(((Math.abs(x) - 10) / 3.4) ** 2)) * (1 + 0.6 * Math.sin(z * 0.23));
  const doneCount = (o) => o.steps.filter((s) => s.done).length;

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

  function updateUI() {
    const goals = model.goals;
    const o = goals[index];
    const total = goals.reduce((s, x) => s + x.steps.length, 0);
    const completed = goals.reduce((s, x) => s + doneCount(x), 0);
    if (summaryEl) {
      summaryEl.textContent = !model.available
        ? model.availability === "empty"
          ? "Nenhum objetivo registrado para esta semana."
          : "Dados estratégicos indisponíveis."
        : `${goals.length} OBJETIVO(S)${total ? `  /  ${completed} DE ${total} MARCOS CONCLUÍDOS` : ""}`;
    }
    overviewEl?.classList.toggle("visible", phase === "overview" || phase === "special");
    detailEl?.classList.toggle("visible", phase === "focus" && Boolean(o));
    endingEl?.classList.toggle("visible", phase === "ending" || phase === "ended");
    if (o) {
      if (categoryEl) categoryEl.textContent = `OBJETIVO / ${String(index + 1).padStart(2, "0")} — ${o.category}`;
      if (goalEl) goalEl.textContent = o.title;
      if (resultEl) resultEl.textContent = o.result;
      if (percentEl) percentEl.textContent = o.progressKnown ? `${Math.round(o.progressPercent)}%` : "—";
      if (progressBar) progressBar.style.width = o.progressKnown ? `${o.progressPercent}%` : "0%";
      if (milestonesEl) milestonesEl.textContent = o.steps.length ? `${doneCount(o)} de ${o.steps.length} marcos concluídos` : "Progresso não mensurado (sem marcos formais).";
      if (nextEl) nextEl.textContent = o.nextMilestone ? `PRÓXIMO MARCO / ${o.nextMilestone}` : o.steps.length ? "OBJETIVO ALCANÇADO" : "SEM MARCOS DEFINIDOS";
      if (warningEl) warningEl.textContent = o.blocker ? `ATENÇÃO / ${o.blocker}` : "";
    }
  }

  function setPhase(p) { phase = p; elapsed = 0; updateUI(); }
  function focus(i) { if (!model.goals.length) return; index = (i + model.goals.length) % model.goals.length; setPhase("focus"); }
  function advance() {
    if (phase === "focus" && index < model.goals.length - 1) focus(index + 1);
    else if (phase === "overview") focus(0);
    else setPhase("ending");
  }
  function finish() { if (phase !== "ended") setPhase("ending"); }

  function stroke(pts, col, lw = 1, dash = []) {
    if (!pts.length) return;
    g.beginPath(); pts.forEach((p, i) => (i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])));
    g.strokeStyle = col; g.lineWidth = lw; g.setLineDash(dash); g.stroke(); g.setLineDash([]);
  }
  function text(v, x, y, size, col, align = "center") {
    g.font = `${size}px monospace`; g.textAlign = align; g.fillStyle = col; g.fillText(v, x, y);
  }

  function frame(now) {
    raf = 0;
    const dt = last ? Math.min(0.05, (now - last) / 1000) : 0;
    last = now;
    if (!paused) { elapsed += dt; clock += dt; }
    const isReduced = reduced();
    const f = phase === "focus" ? 1 : 0;
    const k = isReduced ? 1 : 1 - Math.exp(-dt * 2.3);
    const end = phase === "ended" ? 1 : phase === "ending" ? ease(elapsed / 5) : 0;
    cam.f = mix(cam.f, f, k);
    cam.x = mix(cam.x, f && model.goals.length ? gx(index) : 0, k);
    cam.z = mix(cam.z, f ? 2.3 : -end * 2, k);
    px = mix(px, mx, k); py = mix(py, my, k);

    if (g && w && h) {
      const S = Math.min(w / 1000, h / 560);
      const form = isReduced ? 1 : ease(clock / 3.2);
      const P = (x, z, y = 0) => {
        const d = z + 5.8 - cam.z;
        const s = (h * 1.03) / d;
        return [
          w * (0.5 - 0.19 * cam.f) + (x - cam.x + (isReduced ? 0 : Math.sin(clock * 0.22) * 0.12)) * s + (isReduced ? 0 : (px * 30) / d),
          h * (0.30 - 0.06 * cam.f) + (2.15 - terrain(x, z) * form - y) * s + (isReduced ? 0 : (py * 20) / d),
        ];
      };
      g.fillStyle = "#02060c"; g.fillRect(0, 0, w, h);
      const halo = g.createRadialGradient(w * 0.5, h * 0.29, 0, w * 0.5, h * 0.29, w * 0.55);
      halo.addColorStop(0, `${accent}30`); halo.addColorStop(0.3, `${secondary}18`); halo.addColorStop(1, "#02060c00");
      g.fillStyle = halo; g.fillRect(0, 0, w, h);
      for (let j = 0; j < 110; j++) {
        g.globalAlpha = 0.2 + 0.25 * Math.sin(j + (isReduced ? 0 : clock * 0.4)) ** 2;
        g.fillStyle = "#d8efff";
        g.fillRect(((j * 137.51) % 1000) / 1000 * w + px * (j % 5) * 3, ((j * 71.37) % 1000) / 1000 * h * 0.35, Math.max(0.6, S), Math.max(0.6, S));
      }
      g.globalAlpha = 1;
      for (let l = 0; l < 3; l++) {
        g.beginPath(); g.moveTo(0, h * 0.47);
        for (let x = 0; x <= w + 8; x += 8) {
          const u = (x / w) * 14 + l * 2 + cam.x * 0.07 * (l + 1);
          g.lineTo(x, h * (0.30 + l * 0.026) - h * (0.05 + l * 0.013) * (Math.sin(u) * 0.55 + Math.sin(u * 2.3) * 0.25 + Math.cos(u * 0.6) * 0.7));
        }
        g.lineTo(w, h * 0.47); g.closePath();
        g.fillStyle = ["#0a1525", "#071320", "#050d16"][l]; g.fill();
        g.strokeStyle = `${secondary}30`; g.stroke();
      }
      g.globalAlpha = form * (1 - end * 0.8);
      const extent = Math.max(16, model.goals.length * 2.5);
      for (let z = 30; z >= 0; z -= 0.65) {
        const pts = []; for (let x = -extent; x <= extent; x += 0.4) pts.push(P(x, z));
        stroke(pts, `${accent}30`, 0.65);
      }
      for (let x = -extent; x <= extent; x += 0.8) {
        const pts = []; for (let z = 0; z <= 30; z += 0.4) pts.push(P(x, z));
        stroke(pts, `${accent}22`, 0.65);
      }
      model.goals.forEach((o, i) => {
        const col = i === index ? accent : secondary;
        const opacity = i === index ? 1 : 1 - cam.f * 0.78;
        const L = isReduced ? 23 : 23 * ease((clock - 1.2 - i * 0.2) / 3.0);
        g.globalAlpha = form * opacity * (1 - end * 0.6);
        const count = Math.max(1, o.steps.length);
        const first = o.steps.findIndex((s) => !s.done);
        const path = (from, to) => {
          const pts = [];
          for (let z = from; z <= to + 0.001; z += 0.13) pts.push(P(route(i, z), z, 0.09));
          return pts;
        };
        stroke(path(0, L), `${col}70`, 1, [4, 5]);
        o.steps.forEach((s, j) => {
          const z = ((j + 1) * 23) / count;
          const from = (j * 23) / count;
          if (s.done && L > from) stroke(path(from, Math.min(z, L)), col, 2 * S);
          if (z > L) return;
          const p = P(route(i, z), z, 0.12);
          const mc = s.done ? "#34d399" : o.blocker && j === first ? "#fbbf24" : col;
          g.strokeStyle = mc; g.beginPath(); g.ellipse(p[0], p[1], 10 * S, 4 * S, 0, 0, Math.PI * 2); g.stroke();
          g.fillStyle = mc; g.beginPath(); g.arc(p[0], p[1], 3 * S, 0, Math.PI * 2); g.fill();
        });
        const ep = P(route(i, 23), 23, 0.1);
        const tp = P(route(i, 23), 23, 2.1);
        stroke([ep, tp], `${col}80`);
        g.fillStyle = col; g.beginPath(); g.arc(tp[0], tp[1], 4 * S, 0, Math.PI * 2); g.fill();
        if (cam.f < 0.3) text(o.category, tp[0], tp[1] - 12 * S, Math.max(8, 10 * S), "#c6d8e5");
      });
      g.globalAlpha = 1;
      const mist = g.createLinearGradient(0, h * 0.24, 0, h * 0.7);
      mist.addColorStop(0, "#02060c00"); mist.addColorStop(0.25, `${secondary}18`); mist.addColorStop(1, "#02060c00");
      g.fillStyle = mist; g.fillRect(0, h * 0.24, w, h * 0.46);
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
      paused = false; clock = 0; elapsed = 0; index = 0;
      cam = { x: 0, z: 0, f: 0 };
      model = mapPathfinderPayload(ctx.scene);
      refreshTheme(ctx.theme);

      root = el("section", "evt-pathfinder");
      canvas = el("canvas", "evt-pf-canvas");
      g = canvas.getContext?.("2d") || null;
      scope?.trackCanvas(canvas);

      const header = el("header", "evt-pf-head");
      header.appendChild(el("span", "", "O.R.O.S. / PATHFINDER"));
      header.appendChild(el("span", "", "BEYOND THE HORIZON"));

      overviewEl = el("section", "evt-pf-overview");
      overviewEl.appendChild(el("small", "", "WEEKLY FOCUS / STRATEGIC INTELLIGENCE"));
      overviewEl.appendChild(el("h1", "", "Onde queremos chegar."));
      summaryEl = el("p", "", "");
      overviewEl.appendChild(summaryEl);

      detailEl = el("section", "evt-pf-detail");
      categoryEl = el("small", "", "");
      goalEl = el("h2", "", "");
      resultEl = el("p", "", "");
      percentEl = el("strong", "evt-pf-percent", "");
      const track = el("div", "evt-pf-track");
      progressBar = el("i");
      track.appendChild(progressBar);
      milestonesEl = el("p", "", "");
      nextEl = el("div", "evt-pf-next", "");
      warningEl = el("div", "evt-pf-warning", "");
      detailEl.append(categoryEl, goalEl, resultEl, percentEl, track, milestonesEl, nextEl, warningEl);

      endingEl = el("section", "evt-pf-ending");
      endingEl.appendChild(el("small", "", "WEEKLY FOCUS / BRIEFING CONCLUÍDO"));
      endingEl.appendChild(el("h1", "", "Mantenha o horizonte."));
      endingEl.appendChild(el("p", "", "Cada avanço aproxima você do seu objetivo."));

      const nav = el("div", "evt-pf-nav");
      const prevBtn = el("button", "", "←"); prevBtn.type = "button"; prevBtn.onclick = () => focus(index - 1);
      const nextBtn = el("button", "", "→"); nextBtn.type = "button"; nextBtn.onclick = advance;
      nav.appendChild(prevBtn); nav.appendChild(nextBtn);

      root.append(canvas, header, overviewEl, detailEl, endingEl, nav);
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
      setPhase(model.available ? "overview" : "special");
      start();
    },
    enter() {},
    update(scene, ctx = {}) {
      model = mapPathfinderPayload(scene);
      if (ctx.theme) refreshTheme(ctx.theme);
      index = Math.min(index, Math.max(0, model.goals.length - 1));
      setPhase(model.available ? "overview" : "special");
    },
    refreshTheme,
    updateTheme: refreshTheme,
    focus,
    advance,
    finish,
    pause() { paused = true; },
    resume() { paused = false; start(); },
    exit() { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; },
    destroy() { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; paused = false; root = null; canvas = null; g = null; scope = null; },
  };
}
