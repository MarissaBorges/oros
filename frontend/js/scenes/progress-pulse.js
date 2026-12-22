/** Faithful integration of OROS_DESIGN_SPEC/OROS_Progress_Pulse_V11.html (Temporal Elevation). */

const clamp = (x) => Math.max(0, Math.min(1, x));
const ease = (x) => { const c = clamp(x); return c * c * (3 - 2 * c); };
const out = (x) => 1 - (1 - clamp(x)) ** 3;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = String(text);
  return node;
}

function dateOffset(daysAgo) {
  const d = new Date();
  d.setHours(12, 0, 0, 0);
  d.setDate(d.getDate() - daysAgo);
  return d.toISOString().slice(0, 10);
}

export function mapPulsePayload(scene) {
  const data = scene?.data || {};
  const availability = scene?.availability || (data.activities_count > 0 || (data.tasks?.total || 0) > 0 ? "available" : "empty");
  const blockedStates = new Set(["unavailable", "failed", "not_configured", "unauthorized"]);
  const daily = Array.isArray(data.daily) ? data.daily : [];
  const byProject = new Map();

  for (const day of daily) {
    const items = Array.isArray(day.items) ? day.items : [];
    for (const item of items) {
      const pid = String(item.project_id || "geral");
      if (!byProject.has(pid)) {
        byProject.set(pid, { id: pid, name: pid === "geral" ? "Atividades gerais" : pid, events: [] });
      }
      byProject.get(pid).events.push({
        date: String(item.date || day.date || ""),
        count: 1,
        type: String(item.type || "activity"),
        summary: String(item.summary || ""),
      });
    }
  }

  const projects = [...byProject.values()];
  const tasks = data.tasks && typeof data.tasks === "object"
    ? { completed: Number(data.tasks.completed || 0), total: Number(data.tasks.total || 0) }
    : { completed: 0, total: 0 };

  return {
    available: !blockedStates.has(availability) && (projects.length > 0 || tasks.total > 0),
    availability: blockedStates.has(availability) ? availability : (projects.length > 0 || tasks.total > 0) ? "available" : "empty",
    timezone: String(data.timezone || "UTC"),
    windowDays: Number(data.window_days || 14),
    activitiesCount: Number(data.activities_count || 0),
    completeness: scene?.data_completeness || data.completeness || "complete",
    tasks,
    projects,
  };
}

export function createProgressPulseScene() {
  let root = null;
  let canvas = null;
  let g = null;
  let phaseEl = null;
  let titleEl = null;
  let subEl = null;
  let detailEl = null;
  let scope = null;

  let model = { available: false, availability: "empty", projects: [], tasks: { completed: 0, total: 0 }, activitiesCount: 0, windowDays: 14 };
  let focus = "all";
  let mode = "overview";
  let selectedDate = null;
  let weeks = 12;
  let t = 0;
  let last = 0;
  let w = 0;
  let h = 0;
  let zoom = 0;
  let cam = 0;
  let px = 0;
  let py = 0;
  let mx = 0;
  let my = 0;
  let paused = false;
  let raf = 0;
  let hits = [];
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

  function poly(p, fill, stroke) {
    g.beginPath(); p.forEach((v, i) => (i ? g.lineTo(v[0], v[1]) : g.moveTo(v[0], v[1])));
    g.closePath(); g.fillStyle = fill; g.fill();
    if (stroke) { g.strokeStyle = stroke; g.lineWidth = 0.6; g.stroke(); }
  }
  function line(p, q, col) {
    g.strokeStyle = col; g.beginPath(); g.moveTo(p[0], p[1]); g.lineTo(q[0], q[1]); g.stroke();
  }
  function text(s, x, y, size, col = "#eaf3ff") {
    g.fillStyle = col; g.font = `${size}px system-ui, sans-serif`; g.fillText(s, x, y);
  }

  function renderPanel() {
    if (!detailEl) return;
    detailEl.replaceChildren();
    detailEl.hidden = mode !== "day";
    if (titleEl) {
      titleEl.textContent = !model.available
        ? model.availability === "empty"
          ? "Nenhuma atividade registrada."
          : "Histórico indisponível."
        : "Cada avanço deixa sua marca.";
    }
    if (subEl) {
      if (!model.available) {
        subEl.textContent = model.availability === "empty"
          ? `Nenhum registro nos últimos ${model.windowDays} dias.`
          : "Não foi possível consultar o histórico de atividades.";
      } else {
        subEl.textContent = `${model.activitiesCount} atividade(s) verificável(eis) · ${model.tasks.completed}/${model.tasks.total} tarefa(s) concluída(s)${model.completeness === "partial" ? " · cobertura parcial" : ""}`;
      }
    }
    if (mode === "day" && selectedDate) {
      const p = model.projects.find((x) => x.id === focus);
      detailEl.appendChild(el("h2", "", selectedDate));
      const events = (p?.events || []).filter((e) => e.date === selectedDate);
      if (!events.length) {
        detailEl.appendChild(el("p", "", "Dia sem atividade registrada."));
      } else {
        events.slice(0, 12).forEach((e) => detailEl.appendChild(el("p", "", `${e.type} · ${e.summary}`)));
      }
      const closeBtn = el("button", "", "Voltar"); closeBtn.type = "button";
      closeBtn.onclick = () => { mode = "overview"; focus = "all"; renderPanel(); };
      detailEl.appendChild(closeBtn);
    }
  }

  function frame(now) {
    raf = 0;
    const dt = last ? Math.min(0.05, (now - last) / 1000) : 0;
    last = now;
    if (!paused) t += dt;
    const isReduced = reduced();
    const T = isReduced ? 12 : t;
    const k = isReduced ? 1 : 1 - Math.exp(-dt * 3);
    const idx = model.projects.findIndex((p) => p.id === focus);
    const close = mode !== "overview" && idx >= 0;
    zoom += ((close ? 1 : 0) - zoom) * k;
    cam += ((close ? idx : 0) - cam) * k;
    px += (mx - px) * k; py += (my - py) * k;

    if (g && w && h) {
      const birth = ease((T - 0.5) / 2.2);
      const fill = ease((T - 1.8) / 2.8);
      const lift = ease((T - 4.5) / 3.0);
      const angle = lift * (0.25 + px * 0.12);
      const pitch = 1 - lift * 0.38;

      g.fillStyle = "#03070d"; g.fillRect(0, 0, w, h);
      const halo = g.createRadialGradient(w * 0.6, h * 0.45, 0, w * 0.6, h * 0.45, w * 0.75);
      halo.addColorStop(0, `${secondary}30`); halo.addColorStop(1, "#03070d00");
      g.fillStyle = halo; g.fillRect(0, 0, w, h);
      for (let i = 0; i < 140; i++) {
        g.fillStyle = `${accent}35`;
        g.fillRect(((i * 137.51) % 1000) / 1000 * w + px * (i % 5) * 12, ((i * 73.19) % 1000) / 1000 * h + py * (i % 4) * 9, i % 9 === 0 ? 1.5 : 0.7, 0.8);
      }

      hits = [];
      const list = model.projects;
      const spacing = list.length === 1 ? h * 0.34 : Math.min(h * 0.24, (h * 0.5) / Math.max(1, list.length));
      const cell = Math.min((w * 0.62) / weeks, spacing / 7.2) * (1 + zoom * 0.25);
      const d = cell * 0.79;

      list.forEach((p, pi) => {
        const opacity = close && pi !== idx ? 1 - zoom * 0.94 : 1;
        const col = pi % 2 ? secondary : accent;
        const left = w * (0.31 - 0.14 * zoom);
        const top = h * (list.length === 1 ? 0.52 : 0.44) + pi * spacing - cam * spacing * zoom + zoom * h * 0.05;
        const counts = new Map();
        p.events.forEach((e) => counts.set(e.date, (counts.get(e.date) || 0) + e.count));
        const P = (x, y, z) => [left + x + y * angle + px * lift * 12, top + y * pitch + x * angle * 0.15 - z + py * lift * 8];
        g.globalAlpha = opacity * birth;
        text(p.name, w * 0.06, top + cell * 2, Math.max(11, Math.min(20, w * 0.014)));
        text(`${p.events.length} registro(s)`, w * 0.06, top + cell * 2 + 19, 11, "#91a5ba");
        for (let i = 0; i < weeks; i++) {
          for (let j = 0; j < 7; j++) {
            const date = dateOffset((weeks - 1 - i) * 7 + (6 - j));
            const v = counts.get(date) || 0;
            const delay = (i / weeks) * 0.78 + j * 0.016;
            const appear = clamp((birth - delay) * 5);
            const light = clamp((fill - delay) * 5);
            const elev = out(clamp((lift - delay * 0.85) * 4));
            const height = Math.min(v, 5) * cell * 0.32 * elev;
            const x = i * cell; const y = j * cell;
            if (!appear) continue;
            const B = [P(x, y, 0), P(x + d, y, 0), P(x + d, y + d, 0), P(x, y + d, 0)];
            const Q = [P(x, y, height), P(x + d, y, height), P(x + d, y + d, height), P(x, y + d, height)];
            g.globalAlpha = opacity * appear;
            poly(B, "#15212d", "#ffffff0b");
            if (v && light) {
              g.globalAlpha *= light;
              if (height > 0.1) {
                poly([B[1], B[2], Q[2], Q[1]], `${col}35`);
                poly([B[2], B[3], Q[3], Q[2]], `${col}65`);
              }
              const alpha = Math.round(Math.min(1, 0.22 + v * 0.18) * 255).toString(16).padStart(2, "0");
              poly(Q, `${col}${alpha}`, `${col}60`);
            }
            if (opacity > 0.5) hits.push({ p, date, q: Q });
          }
        }
        const scan = (T - 1.8) / 2.8;
        if (scan > 0 && scan < 1 && !isReduced) {
          g.globalAlpha = opacity;
          line(P(scan * weeks * cell, -cell, 0), P(scan * weeks * cell, 8 * cell, 0), col);
        }
        g.globalAlpha = 1;
      });
    }

    if (phaseEl && mode === "overview") {
      phaseEl.textContent = T < 2.2 ? "GRID GENESIS" : T < 4.5 ? "TEMPORAL SCAN" : T < 7.5 ? "TEMPORAL ELEVATION" : "ACTIVITY INTELLIGENCE";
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
      paused = false; t = 0; mode = "overview"; focus = "all"; selectedDate = null;
      model = mapPulsePayload(ctx.scene);
      refreshTheme(ctx.theme);

      root = el("section", "evt-pulse");
      canvas = el("canvas", "evt-pulse-canvas");
      g = canvas.getContext?.("2d") || null;
      scope?.trackCanvas(canvas);

      const header = el("header", "evt-pulse-head");
      header.appendChild(document.createTextNode("O.R.O.S. / PULSE "));
      header.appendChild(el("span", "", "TEMPORAL ELEVATION"));

      const main = el("div", "evt-pulse-main");
      phaseEl = el("small", "", "CONTINUITY INTELLIGENCE");
      titleEl = el("h1", "", "Cada avanço deixa sua marca.");
      subEl = el("p", "", "");
      main.append(phaseEl, titleEl, subEl);

      detailEl = el("aside", "evt-pulse-detail");
      detailEl.hidden = true;

      const footer = el("footer", "evt-pulse-footer");
      const legend = el("span", "evt-pulse-legend");
      legend.appendChild(document.createTextNode("Menos "));
      for (let i = 0; i < 5; i++) legend.appendChild(el("i"));
      legend.appendChild(document.createTextNode(" Mais (contagem observada)"));
      footer.appendChild(legend);

      root.append(canvas, header, main, detailEl, footer);
      container.replaceChildren(root);

      scope?.trackListener(root, "pointermove", (e) => {
        if (!w || !h) return;
        const r = root.getBoundingClientRect();
        mx = (e.clientX - r.left) / w - 0.5;
        my = (e.clientY - r.top) / h - 0.5;
      });
      scope?.trackListener(canvas, "click", (e) => {
        const b = canvas.getBoundingClientRect();
        const x = e.clientX - b.left; const y = e.clientY - b.top;
        const hit = [...hits].reverse().find((o) => {
          const xs = o.q.map((v) => v[0]); const ys = o.q.map((v) => v[1]);
          return x >= Math.min(...xs) && x <= Math.max(...xs) && y >= Math.min(...ys) && y <= Math.max(...ys);
        });
        if (hit) { focus = hit.p.id; selectedDate = hit.date; mode = "day"; renderPanel(); }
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
      renderPanel();
      start();
    },
    enter() {},
    update(scene, ctx = {}) {
      model = mapPulsePayload(scene);
      if (ctx.theme) refreshTheme(ctx.theme);
      renderPanel();
    },
    refreshTheme,
    updateTheme: refreshTheme,
    pause() { paused = true; },
    resume() { paused = false; start(); },
    exit() { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; },
    destroy() { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; paused = false; hits = []; root = null; canvas = null; g = null; scope = null; },
  };
}
