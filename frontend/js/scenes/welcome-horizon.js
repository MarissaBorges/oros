/** Welcome — Horizon V1.1 scene adapter (faithful to OROS_DESIGN_SPEC/OROS_Welcome_Horizon.html). */

export function mapWelcomePayload(scene) {
  const data = scene?.data || {};
  const eventId = data.event_id || (scene?.id || "").replace(/^scene:/, "");
  const name = typeof data.operator_name === "string" && data.operator_name.trim()
    ? data.operator_name.trim().replace(/\.$/, "") + "."
    : "";
  const title = data.title || (eventId === "cheguei" ? "Bem-vindo de volta" : eventId === "bom_dia" ? "Bom dia" : "Olá");
  const greeting = data.greeting || title;
  const salutation = name ? `${greeting},` : `${greeting}.`;
  const context = eventId === "cheguei"
    ? "É BOM TER VOCÊ AQUI"
    : eventId === "bom_dia"
      ? "UM NOVO MOMENTO"
      : "OROS · PRESENÇA";
  const segText = Array.isArray(data.segments) && data.segments[1]?.text
    ? data.segments[1].text
    : Array.isArray(scene?.narration) && scene.narration[1]?.text
      ? scene.narration[1].text
      : eventId === "cheguei"
        ? "Seu briefing está preparado."
        : "Tudo pronto para começarmos.";
  return {
    salutation,
    person: name,
    context,
    message: segText,
    localDatetime: data.local_datetime || null,
  };
}

function rgba(color, a) {
  if (/^#[0-9a-f]{6}$/i.test(color)) {
    const rgb = [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)).join(",");
    return `rgba(${rgb},${a})`;
  }
  return `color-mix(in srgb, ${color} ${a * 100}%, transparent)`;
}

export function createWelcomeHorizonScene() {
  let root = null;
  let els = null;
  let canvas = null;
  let ctx = null;
  let scopeRef = null;
  let w = 0;
  let h = 0;
  let t = 0;
  let last = 0;
  let raf = 0;
  let paused = false;
  let colors = ["#38bdf8", "#8b5cf6", "#030509"];
  const reduced = typeof matchMedia === "function" ? matchMedia("(prefers-reduced-motion: reduce)") : { matches: false };

  function readColors() {
    if (typeof getComputedStyle !== "function" || typeof document === "undefined" || !document.documentElement) return;
    const s = getComputedStyle(document.documentElement);
    colors = [
      s.getPropertyValue("--accent-hex").trim() || "#38bdf8",
      s.getPropertyValue("--secondary-hex").trim() || "#8b5cf6",
      s.getPropertyValue("--oros-bg").trim() || "#030509",
    ];
  }

  function glow(x, y, r, color, a) {
    if (!ctx) return;
    const q = ctx.createRadialGradient(x, y, 0, x, y, r);
    q.addColorStop(0, rgba(color, a));
    q.addColorStop(1, rgba(color, 0));
    ctx.fillStyle = q;
    ctx.fillRect(0, 0, w, h);
  }

  function draw() {
    if (!ctx || !w || !h) return;
    const [a, b, bg] = colors;
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);
    glow(w * 0.48, h * 1.08, w * 0.72, a, 0.23);
    glow(w * 0.86, h * 0.83, w * 0.48, b, 0.13);
    glow(w * 0.12, h * 0.95, w * 0.4, b, 0.06);
    for (let j = 0; j < 30; j++) {
      ctx.beginPath();
      for (let i = 0; i <= 150; i++) {
        const u = i / 150;
        const x = u * w;
        const y = h * (0.79 + j * 0.006)
          + Math.sin(u * 6 + t * 0.24 + j * 0.12) * h * 0.055
          + Math.cos(u * 10 - t * 0.15 + j * 0.1) * h * 0.018;
        if (i) ctx.lineTo(x, y);
        else ctx.moveTo(x, y);
      }
      ctx.strokeStyle = rgba(j % 3 === 0 ? b : a, 0.035 + (30 - j) * 0.005);
      ctx.lineWidth = Math.max(0.65, w / 1900);
      ctx.stroke();
    }
    for (let i = 0; i < 100; i++) {
      const x = (((Math.sin(i * 43.7) * 0.5 + 0.5) * w) + t * ((i % 3) + 1) * 1.5) % w;
      const y = h * (0.1 + (Math.cos(i * 17.9) * 0.5 + 0.5) * 0.86);
      ctx.fillStyle = rgba(i % 4 ? a : b, 0.035 + 0.19 * (Math.sin(i + t * 0.6) + 1) / 2);
      ctx.beginPath();
      ctx.arc(x, y, i % 11 === 0 ? 1.5 : 0.65, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  function resize() {
    if (!canvas || !ctx) return;
    const cw = canvas.clientWidth;
    const ch = canvas.clientHeight;
    if (!cw || !ch) return;
    const d = Math.min((typeof devicePixelRatio === "number" ? devicePixelRatio : 1) || 1, 1.5);
    w = cw;
    h = ch;
    canvas.width = Math.round(w * d);
    canvas.height = Math.round(h * d);
    ctx.setTransform(d, 0, 0, d, 0, 0);
    draw();
  }

  function frame(now) {
    raf = 0;
    if (!root || paused || (typeof document !== "undefined" && document.hidden) || reduced.matches) return;
    if (!w || !h) resize();
    t += Math.min(0.05, Math.max(0, (now - last) / 1000));
    last = now;
    draw();
    if (typeof requestAnimationFrame === "function" && scopeRef) {
      raf = scopeRef.trackRaf(requestAnimationFrame(frame));
    }
  }

  function syncLoop() {
    if (typeof cancelAnimationFrame === "function" && raf) cancelAnimationFrame(raf);
    raf = 0;
    if (root && !paused && !(typeof document !== "undefined" && document.hidden) && !reduced.matches && typeof requestAnimationFrame === "function" && scopeRef) {
      last = performance.now();
      raf = scopeRef.trackRaf(requestAnimationFrame(frame));
    } else {
      draw();
    }
  }

  function updateClock(clockEl, dateEl, isoOverride) {
    const parsed = isoOverride ? new Date(isoOverride) : new Date();
    const now = Number.isNaN(parsed.getTime()) ? new Date() : parsed;
    clockEl.textContent = new Intl.DateTimeFormat("pt-BR", { hour: "2-digit", minute: "2-digit" }).format(now);
    clockEl.dateTime = now.toISOString();
    dateEl.textContent = new Intl.DateTimeFormat("pt-BR", { weekday: "long", day: "numeric", month: "long" }).format(now);
  }

  function applyContent(scene) {
    if (!root || !els) return;
    const mapped = mapWelcomePayload(scene);
    els.context.textContent = mapped.context;
    els.salutation.textContent = mapped.salutation;
    els.person.textContent = mapped.person;
    els.message.textContent = mapped.message;
    updateClock(els.clock, els.date, mapped.localDatetime);
  }

  return {
    mount(container, context = {}) {
      paused = false;
      t = 0;
      w = 0;
      h = 0;
      scopeRef = context.scope;
      root = document.createElement("section");
      root.className = "evt-horizon";
      root.setAttribute("aria-label", "Boas-vindas");
      canvas = document.createElement("canvas");
      canvas.className = "evt-horizon-canvas";
      canvas.setAttribute("aria-hidden", "true");
      const header = document.createElement("header");
      header.className = "evt-horizon-signature";
      const signal = document.createElement("span");
      signal.className = "evt-horizon-signal";
      const brand = document.createElement("span");
      brand.textContent = "O.R.O.S.";
      const desc = document.createElement("span");
      desc.className = "evt-horizon-descriptor";
      desc.textContent = "PERSONAL INTELLIGENCE";
      const addNodes = (p, ...nodes) => nodes.forEach((n) => p.appendChild(n));
      addNodes(header, signal, brand, desc);
      const copy = document.createElement("div");
      copy.className = "evt-horizon-copy";
      const contextEl = document.createElement("p");
      contextEl.className = "evt-horizon-context";
      const h1 = document.createElement("h1");
      const salutationEl = document.createElement("span");
      const personEl = document.createElement("strong");
      addNodes(h1, salutationEl, personEl);
      const messageEl = document.createElement("p");
      messageEl.className = "evt-horizon-message";
      addNodes(copy, contextEl, h1, messageEl);
      const temporal = document.createElement("div");
      temporal.className = "evt-horizon-temporal";
      const clockEl = document.createElement("time");
      clockEl.textContent = "--:--";
      const dateEl = document.createElement("span");
      addNodes(temporal, clockEl, dateEl);
      addNodes(root, canvas, header, copy, temporal);
      els = { context: contextEl, salutation: salutationEl, person: personEl, message: messageEl, clock: clockEl, date: dateEl };
      container.replaceChildren(root);
      ctx = typeof canvas?.getContext === "function" ? canvas.getContext("2d") : null;
      if (canvas) scopeRef?.trackCanvas(canvas);
      applyContent(context.scene);
      readColors();
      resize();
      if (typeof ResizeObserver === "function" && canvas) {
        const ro = new ResizeObserver(resize);
        ro.observe(canvas);
        scopeRef?.trackObserver(ro);
      }
      if (typeof document !== "undefined") {
        scopeRef?.trackListener(document, "visibilitychange", syncLoop);
      }
      const clockTimer = setInterval(() => {
        if (els) updateClock(els.clock, els.date);
      }, 1000);
      clockTimer?.unref?.();
      scopeRef?.trackTimer(clockTimer);
      syncLoop();
    },
    update(scene) { applyContent(scene); },
    enter() {
      if (!root) return;
      root.classList?.remove("enter");
      void root.offsetWidth;
      root.classList?.add("enter");
      syncLoop();
    },
    pause() { paused = true; root?.classList?.add("paused"); syncLoop(); },
    resume() { paused = false; root?.classList?.remove("paused"); syncLoop(); },
    refreshTheme() { readColors(); draw(); },
    updateTheme() { readColors(); draw(); },
    exit() { paused = true; syncLoop(); },
    destroy() { paused = false; root = null; els = null; canvas = null; ctx = null; scopeRef = null; },
  };
}
