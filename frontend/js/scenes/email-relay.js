/** Faithful integration of OROS_DESIGN_SPEC/OROS_Email_Relay_V3.html (Spatial Unfold). */

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = String(text);
  return node;
}

function cleanSenderName(raw) {
  if (!raw) return "Remetente não informado";
  const text = String(raw).trim();
  const angle = text.indexOf("<");
  if (angle > 0) return text.slice(0, angle).replace(/^["']|["']$/g, "").trim() || text;
  return text;
}

function formatMessageDate(raw) {
  if (!raw) return "";
  const parsed = Date.parse(raw);
  if (!Number.isFinite(parsed)) return String(raw);
  try {
    return new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }).format(new Date(parsed));
  } catch {
    return String(raw);
  }
}

export function mapRelayPayload(scene) {
  const data = scene?.data || {};
  const availability = scene?.availability || data.state || "unavailable";
  const rawMessages = Array.isArray(data.messages) ? data.messages : [];
  const messages = rawMessages
    .filter((m) => m && typeof m === "object" && m.id)
    .map((m) => {
      const priority = m.priority === "important" ? "IMPORTANTE" : m.priority ? String(m.priority).toUpperCase() : "";
      return {
        id: String(m.id),
        threadId: m.thread_id ? String(m.thread_id) : null,
        sender: cleanSenderName(m.from),
        meta: formatMessageDate(m.date),
        title: String(m.subject || "Sem assunto"),
        summary: String(m.snippet || ""),
        priority,
        action: m.possible_action ? String(m.possible_action) : "",
        category: priority || "COMUNICAÇÃO",
        status: priority === "IMPORTANTE" ? "Prioridade sinalizada" : "Selecionada para leitura",
        trust: m.trust || "untrusted",
      };
    });
  const selectedCount = Number.isFinite(Number(data.selected_count)) ? Number(data.selected_count) : messages.length;
  const blocked = new Set(["not_configured", "unauthorized", "unavailable", "failed", "rate_limited"]).has(availability);
  return {
    available: !blocked && messages.length > 0,
    availability: blocked ? availability : messages.length ? "available" : "empty",
    messages,
    selectedCount,
    reason: data.reason || "",
  };
}

function emptyCopyFor(availability) {
  switch (availability) {
    case "not_configured":
      return { title: "Relay não configurado.", text: "Configure o Google Workspace em Config → Contas." };
    case "unauthorized":
      return { title: "Autorização necessária.", text: "Autorize o acesso de leitura ao Gmail em Config → Contas." };
    case "unavailable":
    case "failed":
    case "rate_limited":
      return { title: "Comunicações indisponíveis.", text: "Não foi possível consultar suas mensagens agora." };
    default:
      return { title: "Tudo em dia.", text: "Nenhuma comunicação selecionada para apresentação." };
  }
}

export function createEmailRelayScene() {
  let root = null;
  let canvas = null;
  let g = null;
  let stage = null;
  let primary = null;
  let sat = null;
  let emptyBox = null;
  let emptyTitle = null;
  let emptyText = null;
  let intro = null;
  let metrics = null;
  let footer = null;
  let posEl = null;
  let prevBtn = null;
  let nextBtn = null;
  let life = null;
  let letters = null;
  let lifeTitle = null;
  let lifeLabel = null;
  let lifeStatus = null;
  let boxLabel = null;
  let mailCount = null;
  let scope = null;
  let onComplete = null;

  let model = { available: false, availability: "empty", messages: [], selectedCount: 0 };
  let index = 0;
  let phase = "idle";
  let paused = false;
  let switching = false;
  let forming = false;
  let w = 0;
  let h = 0;
  let t = 0;
  let age = 0;
  let clock = 0;
  let last = 0;
  let raf = 0;
  let targets = [];
  let queue = [];
  let seen = new Set();
  let animations = [];
  let accent = "#38bdf8";
  let secondary = "#8b5cf6";

  const reduced = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function refreshTheme(style) {
    const s = style || (typeof getComputedStyle === "function" && typeof document !== "undefined" ? getComputedStyle(document.documentElement) : null);
    if (!s) return;
    accent = s.getPropertyValue?.("--accent-hex")?.trim() || "#38bdf8";
    secondary = s.getPropertyValue?.("--secondary-hex")?.trim() || "#8b5cf6";
  }

  function later(seconds, fn) {
    queue.push({ at: clock + seconds, fn });
  }

  function cancelAnimations() {
    for (const anim of animations) {
      try { anim.cancel(); } catch {}
    }
    animations.length = 0;
  }

  function tick(dt) {
    if (paused) return;
    clock += dt;
    while (queue.length) {
      queue.sort((a, b) => a.at - b.at);
      if (queue[0].at > clock) break;
      const item = queue.shift();
      item.fn();
    }
  }

  function measure() {
    if (!stage || !root || stage.hidden) { targets = []; return; }
    const r = root.getBoundingClientRect();
    targets = [...stage.querySelectorAll(".evt-relay-glass")].map((n) => {
      const b = n.getBoundingClientRect();
      return { x: b.left - r.left, y: b.top - r.top, w: b.width, h: b.height };
    });
  }

  function resize() {
    if (!canvas || !g) return;
    const cw = canvas.clientWidth;
    const ch = canvas.clientHeight;
    if (!cw || !ch) return;
    w = cw;
    h = ch;
    const d = Math.min(typeof devicePixelRatio === "number" ? devicePixelRatio : 1, 2);
    canvas.width = w * d;
    canvas.height = h * d;
    g.setTransform(d, 0, 0, d, 0, 0);
    measure();
  }

  function hideBrief() {
    stage?.querySelector?.(".evt-relay-rail")?.remove();
    if (stage) stage.hidden = true;
    if (intro) intro.hidden = true;
    if (metrics) metrics.hidden = true;
    if (footer) footer.hidden = true;
    if (emptyBox) emptyBox.hidden = true;
  }

  function showLife(title, label, status) {
    hideBrief();
    if (life) life.hidden = false;
    if (lifeTitle) lifeTitle.textContent = title;
    if (lifeLabel) lifeLabel.textContent = label;
    if (lifeStatus) lifeStatus.textContent = status;
  }

  function makeLetters() {
    if (!letters) return;
    letters.replaceChildren();
    const list = model.messages;
    list.forEach((d, i) => {
      const n = el("div", "evt-relay-letter");
      n.appendChild(el("small", "", d.sender));
      n.appendChild(el("strong", "", d.title));
      const angle = Math.PI + (i + 0.5) / Math.max(1, list.length) * Math.PI;
      n.style.setProperty("--x", `${Math.cos(angle) * 115}%`);
      n.style.setProperty("--y", `${Math.sin(angle) * 62 - 8}%`);
      n.style.setProperty("--r", `${(i - (list.length - 1) / 2) * 7}deg`);
      letters.appendChild(n);
    });
  }

  function renderBrief(animate = false) {
    const messages = model.messages;
    const normal = model.available && messages.length > 0;
    if (stage) stage.hidden = !normal;
    if (emptyBox) emptyBox.hidden = normal;
    if (intro) intro.hidden = !normal;
    if (metrics) metrics.hidden = !normal;
    if (footer) footer.hidden = !normal;
    if (!normal) {
      const copy = emptyCopyFor(model.availability);
      if (emptyTitle) emptyTitle.textContent = copy.title;
      if (emptyText) emptyText.textContent = copy.text;
      targets = [];
      return;
    }

    metrics.replaceChildren();
    const metricWrap = el("div");
    metricWrap.appendChild(el("b", "", model.selectedCount));
    metricWrap.appendChild(el("small", "", "SELECIONADAS"));
    metrics.appendChild(metricWrap);

    const d = messages[index] || messages[0];
    const sender = el("div", "evt-relay-sender");
    const identity = el("div");
    identity.appendChild(el("strong", "", d.sender));
    if (d.meta) identity.appendChild(el("small", "", d.meta));
    sender.appendChild(el("div", "evt-relay-avatar", (d.sender || "?").slice(0, 1).toUpperCase()));
    sender.appendChild(identity);
    if (d.priority) sender.appendChild(el("span", "evt-relay-priority", d.priority));

    const children = [sender, el("h2", "", d.title)];
    if (d.summary) children.push(el("p", "evt-relay-summary", d.summary));
    if (d.action) children.push(el("div", "evt-relay-action", `↳ AÇÃO IDENTIFICADA · ${d.action}`));
    primary.replaceChildren(...children);

    stage.querySelector(".evt-relay-rail")?.remove();
    sat.replaceChildren();
    // Never duplicate messages to fill satellite cards.
    const satCount = Math.min(2, Math.max(0, messages.length - 1));
    for (let i = 1; i <= satCount; i++) {
      const k = (index + i) % messages.length;
      const e = messages[k];
      const b = el("button", "evt-relay-glass evt-relay-satellite");
      b.type = "button";
      b.appendChild(el("small", "", `${String(k + 1).padStart(2, "0")} / ${e.category}`));
      b.appendChild(el("h3", "", e.title));
      b.appendChild(el("p", "", e.status));
      b.onclick = () => select(k);
      sat.appendChild(b);
    }

    if (messages.length > 3) {
      const rail = el("div", "evt-relay-rail");
      stage.appendChild(rail);
      for (let j = 3; j < messages.length; j++) {
        const k = (index + j) % messages.length;
        const n = el("button", "evt-relay-glass evt-relay-rail-card", `${String(k + 1).padStart(2, "0")} · ${messages[k].sender}`);
        n.type = "button";
        n.onclick = () => select(k);
        rail.appendChild(n);
      }
    }

    if (posEl) posEl.textContent = `${String(index + 1).padStart(2, "0")} / ${String(messages.length).padStart(2, "0")} — COMUNICAÇÕES`;
    if (prevBtn) prevBtn.disabled = index === 0;
    if (nextBtn) {
      nextBtn.disabled = false;
      nextBtn.textContent = index === messages.length - 1 ? "✓" : "→";
    }
    if (animate && !reduced()) {
      primary.classList.remove("focus");
      void primary.offsetWidth;
      primary.classList.add("focus");
    }
    measure();
  }

  function unfold() {
    if (!root || !stage || !letters || !life || !lifeTitle || !intro) return;
    phase = "unfold";
    const bounds = root.getBoundingClientRect();
    const sources = [...letters.children];
    const starts = sources.map((n) => n.getBoundingClientRect());
    renderBrief(false);
    forming = false;
    stage.classList.remove("forming", "reveal");
    root.classList.add("unfolding");

    const title = intro.querySelector("h1");
    const oldRect = lifeTitle.getBoundingClientRect();
    const newRect = title?.getBoundingClientRect?.() || oldRect;
    const titleGhost = el("div", "evt-relay-flight evt-relay-title-flight", lifeTitle.textContent);
    root.appendChild(titleGhost);
    Object.assign(titleGhost.style, {
      left: `${oldRect.left - bounds.left}px`,
      top: `${oldRect.top - bounds.top}px`,
      width: `${oldRect.width}px`,
      height: `${oldRect.height}px`,
      fontSize: typeof getComputedStyle === "function" ? getComputedStyle(lifeTitle).fontSize : "",
    });
    lifeTitle.style.visibility = "hidden";

    const railCards = [...(stage.querySelector(".evt-relay-rail")?.children || [])];
    const destinations = [primary, ...sat.children, ...railCards];
    const flights = [];
    const isReduced = reduced();

    sources.forEach((n, i) => {
      const dest = destinations[i];
      if (!dest || typeof dest.animate !== "function") return;
      const from = starts[i];
      const to = dest.getBoundingClientRect();
      if (!to.width || !to.height) return;
      const card = dest.cloneNode(true);
      card.classList.add("evt-relay-flight");
      root.appendChild(card);
      Object.assign(card.style, {
        left: `${to.left - bounds.left}px`,
        top: `${to.top - bounds.top}px`,
        width: `${to.width}px`,
        height: `${to.height}px`,
        margin: "0",
        transformOrigin: "top left",
      });
      n.style.visibility = "hidden";
      const dx = from.left - to.left;
      const dy = from.top - to.top;
      const sx = from.width / to.width;
      const sy = from.height / to.height;
      const anim = card.animate(
        [
          { transform: `translate(${dx}px,${dy}px) scale(${sx},${sy})`, opacity: 1 },
          { transform: `translate(${dx * 0.45}px,${dy * 0.45 - 45}px) scale(${(1 + sx) / 2},${(1 + sy) / 2})`, opacity: 1, offset: 0.55 },
          { transform: "translate(0,0) scale(1)", opacity: 1 },
        ],
        { duration: isReduced ? 1 : 1250, delay: isReduced ? 0 : i * 85, easing: "cubic-bezier(.22,.8,.22,1)", fill: "both" },
      );
      animations.push(anim);
      flights.push(card);
    });

    if (typeof titleGhost.animate === "function") {
      animations.push(
        titleGhost.animate(
          [
            { transform: "translate(0,0)", opacity: 1, filter: "blur(0)" },
            { transform: `translate(${newRect.left - oldRect.left}px,${newRect.top - oldRect.top}px)`, opacity: 0, filter: "blur(9px)" },
          ],
          { duration: isReduced ? 1 : 850, fill: "both", easing: "ease-in-out" },
        ),
      );
    }
    life.classList.add("unfold-exit");
    later(isReduced ? 0.02 : 1.4 + sources.length * 0.085, () => {
      flights.forEach((n) => n.remove());
      titleGhost.remove();
      if (lifeTitle) lifeTitle.style.visibility = "";
      if (life) life.hidden = true;
      root?.classList.remove("unfolding");
      phase = "brief";
    });
  }

  function finish(confirmed = true) {
    if (!model.messages.length || phase === "archive" || phase === "complete") return;
    queue = [];
    phase = "archive";
    showLife(
      confirmed ? "Briefing apresentado." : "Briefing interrompido.",
      confirmed ? "COMUNICAÇÕES APRESENTADAS" : "APRESENTAÇÃO PARCIAL",
      confirmed ? "Retornando visualização ao envelope (sem alterar o Gmail)" : "Algumas mensagens não foram confirmadas",
    );
    if (life) life.className = "evt-relay-life open";
    if (boxLabel) boxLabel.textContent = confirmed ? "DISPATCH / APRESENTADAS" : "DISPATCH / PARCIAL";
    if (mailCount) mailCount.textContent = String(model.messages.length);
    makeLetters();
    const list = [...(letters?.children || [])];
    list.forEach((n) => n.classList.add("out"));
    list.forEach((n, i) => {
      later(0.7 + i * 0.45, () => {
        n.classList.remove("out");
        n.classList.add("stored");
        later(0.35, () => {
          if (mailCount) mailCount.textContent = String(Math.max(0, model.messages.length - i - 1));
        });
      });
    });
    later(1.2 + list.length * 0.45, () => {
      if (life) {
        life.classList.remove("open");
        if (confirmed) life.classList.add("complete");
      }
      if (mailCount) mailCount.textContent = confirmed ? "✓" : "!";
      if (lifeTitle) lifeTitle.textContent = confirmed ? "Tudo em dia." : "Apresentação encerrada.";
      if (lifeStatus) lifeStatus.textContent = confirmed ? "0 pendentes no briefing · Gmail inalterado" : "Itens não confirmados permanecem pendentes";
      phase = "complete";
      if (confirmed && typeof onComplete === "function") {
        onComplete({ module: "email", presented: model.messages.map((m) => m.id) });
      }
    });
  }

  function select(i) {
    if (phase !== "brief" || switching || !model.messages.length) return;
    if (i > index) seen.add(index);
    if (i >= model.messages.length) {
      if (seen.size < model.messages.length) {
        i = model.messages.findIndex((_, k) => !seen.has(k));
      } else {
        finish(true);
        return;
      }
    }
    if (i < 0 || i === index) return;
    queue = [];
    switching = true;
    primary?.classList.add("depart");
    later(reduced() ? 0 : 0.32, () => {
      primary?.classList.remove("depart");
      index = Math.max(0, Math.min(model.messages.length - 1, i));
      renderBrief(true);
      switching = false;
    });
  }

  function replay() {
    cancelAnimations();
    if (lifeTitle) lifeTitle.style.visibility = "";
    stage?.querySelector?.(".evt-relay-rail")?.remove();
    root?.querySelectorAll?.(".evt-relay-flight")?.forEach((n) => n.remove());
    root?.classList.remove("unfolding");
    queue = [];
    clock = 0;
    age = 0;
    seen.clear();
    switching = false;
    forming = false;
    stage?.classList.remove("forming", "reveal");
    primary?.classList.remove("depart");
    if (life) { life.className = "evt-relay-life"; life.hidden = true; }
    if (!model.available || !model.messages.length) {
      phase = "idle";
      renderBrief(false);
      return;
    }
    phase = "entry";
    index = 0;
    showLife("Você tem novas mensagens.", "COMUNICAÇÕES PRIORITÁRIAS", "Preparando seu briefing");
    if (boxLabel) boxLabel.textContent = "RELAY / SELECIONADAS";
    if (mailCount) mailCount.textContent = String(model.selectedCount);
    makeLetters();
    later(0.6, () => life?.classList.add("open"));
    [...(letters?.children || [])].forEach((n, i) => later(1.25 + i * 0.22, () => n.classList.add("out")));
    later(2.2 + model.messages.length * 0.22, unfold);
  }

  function frame(now) {
    raf = 0;
    const dt = last ? Math.min(0.05, (now - last) / 1000) : 0;
    last = now;
    if (!paused && !reduced()) { t += dt; age += dt; }
    tick(dt);
    if (g && w && h) {
      g.clearRect(0, 0, w, h);
      for (let j = 0; j < 22; j++) {
        g.beginPath();
        for (let i = 0; i <= 100; i++) {
          const u = i / 100;
          const x = u * w;
          const y = h * (0.58 + j * 0.018) + Math.sin(u * 7 + t * 0.3 + j * 0.12) * h * 0.045;
          if (i) g.lineTo(x, y);
          else g.moveTo(x, y);
        }
        g.strokeStyle = j % 3 ? accent : secondary;
        g.globalAlpha = 0.075;
        g.lineWidth = 0.8;
        g.stroke();
      }
      for (let i = 0; i < 110; i++) {
        const x = ((Math.sin(i * 43.1) * 0.5 + 0.5) * w + t * (i % 4 + 1) * 3) % w;
        const y = (Math.cos(i * 27.4) * 0.5 + 0.5) * h;
        g.globalAlpha = 0.12 + 0.25 * (1 + Math.sin(t + i)) / 2;
        g.fillStyle = i % 3 ? accent : secondary;
        g.fillRect(x, y, i % 9 ? 1 : 2.5, i % 9 ? 1 : 2.5);
      }
      g.globalAlpha = 1;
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
      paused = false;
      onComplete = ctx.onComplete || null;
      model = mapRelayPayload(ctx.scene);
      refreshTheme(ctx.theme);

      root = el("section", "evt-relay");
      canvas = el("canvas", "evt-relay-canvas");
      canvas.setAttribute("aria-hidden", "true");
      g = canvas.getContext?.("2d") || null;
      scope?.trackCanvas(canvas);

      const header = el("header", "evt-relay-head");
      const sig = el("span", "evt-relay-sig");
      sig.appendChild(el("i"));
      sig.appendChild(document.createTextNode(" O.R.O.S. / RELAY"));
      header.appendChild(sig);
      header.appendChild(el("span", "", "COMMUNICATION INTELLIGENCE"));

      life = el("div", "evt-relay-life");
      life.hidden = true;
      const lifeCopy = el("div", "evt-relay-life-copy");
      lifeLabel = el("p", "", "COMUNICAÇÕES PRIORITÁRIAS");
      lifeTitle = el("h2", "", "Você tem novas mensagens.");
      lifeCopy.appendChild(lifeLabel);
      lifeCopy.appendChild(lifeTitle);
      const mailSpace = el("div", "evt-relay-mail-space");
      const mailObj = el("div", "evt-relay-mail-object");
      mailObj.appendChild(el("div", "evt-relay-mail-back"));
      mailObj.appendChild(el("div", "evt-relay-mail-flap"));
      letters = el("div", "evt-relay-letters");
      mailObj.appendChild(letters);
      const mailFront = el("div", "evt-relay-mail-front");
      const svgNS = "http://www.w3.org/2000/svg";
      if (typeof document.createElementNS === "function") {
        const svg = document.createElementNS(svgNS, "svg");
        svg.setAttribute("viewBox", "0 0 300 180");
        const path = document.createElementNS(svgNS, "path");
        path.setAttribute("d", "M0 180L115 80M300 180L185 80M0 0L150 110L300 0");
        path.setAttribute("fill", "none");
        path.setAttribute("stroke", "currentColor");
        path.setAttribute("stroke-width", "1.5");
        svg.appendChild(path);
        mailFront.appendChild(svg);
      }
      boxLabel = el("span", "", "RELAY / SELECIONADAS");
      mailFront.appendChild(boxLabel);
      mailObj.appendChild(mailFront);
      mailCount = el("div", "evt-relay-mail-count", "0");
      mailCount.setAttribute("aria-live", "polite");
      mailObj.appendChild(mailCount);
      mailSpace.appendChild(mailObj);
      lifeStatus = el("p", "evt-relay-life-status", "");
      life.appendChild(lifeCopy);
      life.appendChild(mailSpace);
      life.appendChild(lifeStatus);

      intro = el("div", "evt-relay-intro");
      intro.appendChild(el("p", "evt-relay-eyebrow", "BRIEFING DE COMUNICAÇÕES"));
      intro.appendChild(el("h1", "", "Suas comunicações."));
      intro.appendChild(el("p", "evt-relay-intro-text", "O que merece sua atenção hoje."));

      metrics = el("div", "evt-relay-metrics");
      stage = el("div", "evt-relay-stage");
      primary = el("article", "evt-relay-glass evt-relay-primary");
      sat = el("div", "evt-relay-satellites");
      stage.appendChild(primary);
      stage.appendChild(sat);

      emptyBox = el("div", "evt-relay-empty");
      emptyBox.hidden = true;
      emptyTitle = el("h2", "", "Tudo em dia.");
      emptyText = el("p", "", "Nenhuma comunicação requer sua atenção.");
      emptyBox.appendChild(emptyTitle);
      emptyBox.appendChild(emptyText);

      footer = el("footer", "evt-relay-footer");
      posEl = el("span", "", "");
      const nav = el("div", "evt-relay-nav");
      prevBtn = el("button", "", "←");
      prevBtn.type = "button";
      prevBtn.setAttribute("aria-label", "Mensagem anterior");
      prevBtn.onclick = () => select(index - 1);
      nextBtn = el("button", "", "→");
      nextBtn.type = "button";
      nextBtn.setAttribute("aria-label", "Próxima mensagem");
      nextBtn.onclick = () => select(index + 1);
      nav.appendChild(prevBtn);
      nav.appendChild(nextBtn);
      footer.appendChild(posEl);
      footer.appendChild(nav);

      root.appendChild(canvas);
      root.appendChild(header);
      root.appendChild(life);
      root.appendChild(intro);
      root.appendChild(metrics);
      root.appendChild(stage);
      root.appendChild(emptyBox);
      root.appendChild(footer);
      container.replaceChildren(root);

      if (typeof ResizeObserver === "function") {
        const ro = new ResizeObserver(resize);
        ro.observe(root);
        scope?.trackObserver(ro);
      }
      if (typeof document !== "undefined") {
        scope?.trackListener(document, "visibilitychange", () => {
          if (document.hidden) {
            if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf);
            raf = 0;
          } else {
            start();
          }
        });
      }
      resize();
      replay();
      start();
    },
    enter() {
      if (root && model.available && phase === "idle") replay();
    },
    update(scene, ctx = {}) {
      const next = mapRelayPayload(scene);
      const changed = JSON.stringify(next.messages.map((m) => m.id)) !== JSON.stringify(model.messages.map((m) => m.id))
        || next.availability !== model.availability;
      model = next;
      if (ctx.theme) refreshTheme(ctx.theme);
      if (changed) replay();
    },
    refreshTheme,
    updateTheme: refreshTheme,
    select,
    advance() { select(index + 1); },
    finish,
    pause() { paused = true; root?.classList.add("paused"); },
    resume() { paused = false; root?.classList.remove("paused"); start(); },
    exit() {
      cancelAnimations();
      if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf);
      raf = 0;
    },
    destroy() {
      cancelAnimations();
      if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf);
      raf = 0;
      queue = [];
      seen.clear();
      paused = false;
      root = null;
      canvas = null;
      g = null;
      scope = null;
    },
  };
}
