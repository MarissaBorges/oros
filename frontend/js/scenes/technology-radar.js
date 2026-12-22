/** Technology — Radar Nexus + Quantum scene adapter (faithful to OROS_DESIGN_SPEC/OROS_Technology_Radar_V1.html). */

import { safeMediaUrl } from "./news-editorial.js";

export function categoryEffectIndex(category) {
  const key = String(category || "").trim().casefold ? String(category).trim().toLowerCase() : String(category || "").trim().toLowerCase();
  const map = {
    ai: 0,
    ia: 0,
    "artificial intelligence": 0,
    research: 0,
    pesquisa: 0,
    software: 1,
    "open source": 1,
    hardware: 2,
    robotics: 3,
    "robótica": 3,
    cybersecurity: 4,
    security: 4,
    "segurança": 4,
  };
  return map[key] ?? 5;
}

export function mapRadarPayload(scene) {
  const data = scene?.data || {};
  const availability = scene?.availability || (data.available === false ? "unavailable" : "available");
  const rawItems = Array.isArray(data.items) ? data.items : [];
  const stories = rawItems
    .filter((item) => item && typeof item === "object" && item.title)
    .slice(0, 6)
    .map((item, idx) => ({
      id: String(item.id || item.message_id || item.url || `tech-${idx}`),
      messageId: item.message_id || item.newsletter_id || null,
      category: String(item.category || "Other"),
      title: String(item.title),
      summary: String(item.summary || item.description || ""),
      source: String(item.source || "Fonte não informada"),
      publishedAt: item.published_at ? String(item.published_at).slice(0, 10) : null,
      license: item.license ? String(item.license) : null,
      availabilityNote: item.technology_availability ? String(item.technology_availability) : null,
      impact: item.practical_impact ? String(item.practical_impact) : "Não informado pela fonte.",
      relevance: item.oros_applicability ? String(item.oros_applicability) : "Não informado pela fonte.",
      image: safeMediaUrl(item.image_url || item.image),
      url: safeMediaUrl(item.original_url || item.url),
      effectIndex: categoryEffectIndex(item.category),
    }));
  if (!stories.length) {
    const unavailable = ["not_configured", "unauthorized", "unavailable", "failed"].includes(availability) || data.available === false;
    return {
      available: false,
      availability: unavailable ? availability : "empty",
      reason: data.reason || (unavailable ? "Fonte tecnológica indisponível." : "Nenhuma atualização tecnológica disponível."),
      stories: [],
    };
  }
  return { available: true, availability, stale: availability === "stale", reason: null, stories };
}

export function createTechnologyRadarScene() {
  let root = null;
  let els = null;
  let canvas = null;
  let ctx = null;
  let scopeRef = null;
  let mapped = null;
  let idx = 0;
  let layer = 0;
  let serial = 0;
  let paused = false;
  let w = 0;
  let h = 0;
  let t = 0;
  let last = 0;
  let raf = 0;
  const reduced = typeof matchMedia === "function" ? matchMedia("(prefers-reduced-motion: reduce)") : { matches: false };

  function resize() {
    if (!canvas || !ctx) return;
    const cw = canvas.clientWidth;
    const ch = canvas.clientHeight;
    if (!cw || !ch) return;
    const d = Math.min((typeof devicePixelRatio === "number" ? devicePixelRatio : 1) || 1, 2);
    w = cw;
    h = ch;
    canvas.width = Math.round(w * d);
    canvas.height = Math.round(h * d);
    ctx.setTransform(d, 0, 0, d, 0, 0);
  }

  function line(x, y, X, Y, color, width = 1) {
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(X, Y);
    ctx.stroke();
  }

  function draw() {
    if (!ctx || !w || !h) return;
    const css = typeof getComputedStyle === "function" && typeof document !== "undefined" && document.documentElement
      ? getComputedStyle(document.documentElement)
      : null;
    const a = css?.getPropertyValue("--accent-hex").trim() || "#38bdf8";
    const b = css?.getPropertyValue("--secondary-hex").trim() || "#8b5cf6";
    const x = w * 0.68;
    const y = h * 0.43;
    const s = Math.min(w, h) * 0.23;
    const mode = mapped?.stories[idx]?.effectIndex ?? 0;

    ctx.clearRect(0, 0, w, h);
    const glow = ctx.createRadialGradient(x, y, 0, x, y, s * 2.7);
    glow.addColorStop(0, a + "35");
    glow.addColorStop(1, a + "00");
    ctx.fillStyle = glow;
    ctx.fillRect(0, 0, w, h);

    ctx.save();
    ctx.translate(x, y);
    if (mode === 0 || mode === 5) {
      const p = Array.from({ length: 45 }, (_, j) => {
        const z = j * 2.399 + t * 0.08;
        return [Math.cos(z) * s * (0.3 + j / 32), Math.sin(z) * s * (0.3 + j / 32)];
      });
      p.forEach((v, i) => {
        p.slice(i + 1).forEach((q) => {
          if (Math.hypot(v[0] - q[0], v[1] - q[1]) < s * 0.52) line(v[0], v[1], q[0], q[1], a + "35");
        });
        ctx.fillStyle = i % 3 ? a : b;
        ctx.beginPath();
        ctx.arc(v[0], v[1], 1.5 + Math.sin(t + i) * 0.7, 0, Math.PI * 2);
        ctx.fill();
      });
    } else if (mode === 1) {
      ctx.font = `${Math.max(10, s * 0.065)}px monospace`;
      const lines = ["const model = local;", "async function infer()", "context.route(request)", "return result;"];
      for (let j = 0; j < 16; j++) {
        ctx.fillStyle = j % 3 ? a + "55" : b + "55";
        ctx.fillText(lines[j % 4], -s * 1.1 + (j % 3) * s * 0.25, ((j * s * 0.16 + t * 10) % (s * 2.6)) - s * 1.3);
      }
    } else if (mode === 2) {
      ctx.scale(1, 0.65);
      ctx.rotate(-0.2);
      for (let j = 0; j < 4; j++) {
        ctx.strokeStyle = a + "65";
        const z = s * (0.5 + j * 0.24);
        ctx.strokeRect(-z, -z, z * 2, z * 2);
      }
      for (let k = 0; k < 4; k++) {
        ctx.save();
        ctx.rotate((k * Math.PI) / 2);
        for (let j = 0; j < 13; j++) {
          const p = (j - 6) * s * 0.08;
          ctx.beginPath();
          ctx.moveTo(s * 0.5, p);
          ctx.lineTo(s, p);
          ctx.lineTo(s * 1.5, p * 2);
          ctx.lineTo(s * 2.4, p * 2);
          ctx.strokeStyle = a + "65";
          ctx.stroke();
          ctx.fillStyle = b;
          ctx.fillRect(s * (1.5 + ((t * 0.4 + j * 0.13) % 1) * 0.9), p * 2, 4, 2);
        }
        ctx.restore();
      }
    } else if (mode === 3) {
      for (let j = 0; j < 4; j++) {
        ctx.save();
        ctx.rotate(t * 0.3 + j * 0.8);
        ctx.strokeStyle = a + "60";
        ctx.strokeRect(-s * 0.12, -s * 0.8, s * 0.24, s * 1.6);
        ctx.beginPath();
        ctx.arc(0, s * 0.8, s * 0.12, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
      }
    } else {
      for (let j = 0; j < 5; j++) {
        ctx.strokeStyle = a + "50";
        ctx.beginPath();
        ctx.arc(0, 0, s * (0.3 + j * 0.25), t * 0.3 + j, t * 0.3 + j + 4.6);
        ctx.stroke();
      }
      line(0, 0, Math.cos(t) * s * 1.5, Math.sin(t) * s * 1.5, b + "aa", 2);
    }
    ctx.restore();
    for (let j = 0; j < 65; j++) {
      ctx.fillStyle = a + "35";
      ctx.fillRect(((Math.sin(j * 42.1) * 0.5 + 0.5) * w + t * ((j % 4) + 1)) % w, (Math.cos(j * 31.2) * 0.5 + 0.5) * h, 1.5, 1.5);
    }
  }

  function frame(now) {
    raf = 0;
    if (!root || paused || (typeof document !== "undefined" && document.hidden) || reduced.matches) return;
    if (!w || !h) resize();
    const dt = last ? Math.min(0.05, Math.max(0, (now - last) / 1000)) : 0;
    last = now;
    t += dt;
    draw();
    if (typeof requestAnimationFrame === "function" && scopeRef) {
      raf = scopeRef.trackRaf(requestAnimationFrame(frame));
    }
  }

  function syncLoop() {
    if (typeof cancelAnimationFrame === "function" && raf) cancelAnimationFrame(raf);
    raf = 0;
    if (root && !paused && !(typeof document !== "undefined" && document.hidden) && !reduced.matches && typeof requestAnimationFrame === "function" && scopeRef) {
      last = 0;
      raf = scopeRef.trackRaf(requestAnimationFrame(frame));
    } else {
      draw();
    }
  }

  function buildRail() {
    if (!els?.rail || !mapped) return;
    els.rail.replaceChildren();
    mapped.stories.forEach((s, i) => {
      const btn = document.createElement("button");
      btn.type = "button";
      const thumb = document.createElement("span");
      thumb.className = "evt-radar-thumb";
      if (s.image) thumb.style.backgroundImage = `url(${JSON.stringify(s.image)})`;
      const copy = document.createElement("span");
      copy.className = "evt-radar-railtext";
      const tag = document.createElement("small");
      tag.textContent = s.category;
      const title = document.createElement("strong");
      title.textContent = s.title;
      copy.appendChild(tag);
      copy.appendChild(title);
      btn.appendChild(thumb);
      btn.appendChild(copy);
      btn.onclick = () => showStory(i);
      els.rail.appendChild(btn);
    });
  }

  function showStory(index) {
    if (!root || !els || !mapped) return;
    if (!mapped.stories.length) {
      els.category.textContent = mapped.availability === "empty" ? "RADAR" : "INDISPONÍVEL";
      els.headline.textContent = mapped.reason;
      els.summary.textContent = "";
      els.source.textContent = "";
      els.impact.textContent = "";
      els.relevance.textContent = "";
      els.counter.textContent = "00 / 00";
      els.rail.replaceChildren();
      return;
    }
    idx = ((index % mapped.stories.length) + mapped.stories.length) % mapped.stories.length;
    const s = mapped.stories[idx];
    const token = ++serial;
    els.category.textContent = s.category.toUpperCase();
    els.headline.textContent = s.title;
    els.summary.textContent = s.summary;
    els.source.textContent = [s.source, s.publishedAt, s.license, s.availabilityNote, mapped.stale ? "CACHE" : ""].filter(Boolean).join(" · ");
    els.impact.textContent = s.impact;
    els.relevance.textContent = s.relevance;
    els.counter.textContent = `${String(idx + 1).padStart(2, "0")} / ${String(mapped.stories.length).padStart(2, "0")}`;
    [...(els.rail.children || [])].forEach((b, j) => {
      b.classList?.toggle("active", j === idx);
      b.setAttribute?.("aria-current", j === idx ? "true" : "false");
    });

    const commit = (ok) => {
      if (token !== serial || !els) return;
      const old = els.photos[layer];
      layer = 1 - layer;
      const next = els.photos[layer];
      next.style.backgroundImage = ok && s.image ? `url(${JSON.stringify(s.image)})` : "";
      next.classList?.add("visible");
      old.classList?.remove("visible");
    };
    if (s.image && typeof Image === "function") {
      const im = new Image();
      im.onload = () => commit(true);
      im.onerror = () => commit(false);
      im.src = s.image;
    } else {
      commit(false);
    }

    if (root.classList) {
      root.classList.remove("enter");
      void root.offsetWidth;
      root.classList.add("enter");
    }
    draw();
  }

  return {
    mount(container, context = {}) {
      paused = false;
      idx = 0;
      w = 0;
      h = 0;
      t = 0;
      scopeRef = context.scope;

      root = document.createElement("section");
      root.className = "evt-radar";
      root.setAttribute("aria-label", "Technology Radar");
      const photosWrap = document.createElement("div");
      photosWrap.className = "evt-radar-photos";
      const photo0 = document.createElement("div"); photo0.className = "evt-radar-photo";
      const photo1 = document.createElement("div"); photo1.className = "evt-radar-photo";
      photosWrap.appendChild(photo0);
      photosWrap.appendChild(photo1);
      canvas = document.createElement("canvas");
      canvas.className = "evt-radar-ambient";
      canvas.setAttribute("aria-hidden", "true");
      const shade = document.createElement("div");
      shade.className = "evt-radar-shade";

      const header = document.createElement("header");
      header.className = "evt-radar-head";
      const brand = document.createElement("span");
      brand.textContent = "O.R.O.S. / TECHNOLOGY RADAR";
      const status = document.createElement("span");
      status.textContent = "NEXUS + QUANTUM";
      header.appendChild(brand);
      header.appendChild(status);

      const hero = document.createElement("div");
      hero.className = "evt-radar-hero";
      const category = document.createElement("div"); category.className = "evt-radar-category";
      const headline = document.createElement("h1");
      const summary = document.createElement("p"); summary.className = "evt-radar-summary";
      const source = document.createElement("div"); source.className = "evt-radar-source";
      hero.appendChild(category); hero.appendChild(headline); hero.appendChild(summary); hero.appendChild(source);

      const aside = document.createElement("aside");
      aside.className = "evt-radar-aside";
      const g1 = document.createElement("div"); g1.className = "evt-radar-glass";
      const g1s = document.createElement("small"); g1s.textContent = "01 / IMPACTO PRÁTICO";
      const impact = document.createElement("h2");
      g1.appendChild(g1s); g1.appendChild(impact);
      const g2 = document.createElement("div"); g2.className = "evt-radar-glass";
      const g2s = document.createElement("small"); g2s.textContent = "02 / RELEVÂNCIA PARA O OROS";
      const relevance = document.createElement("h2");
      g2.appendChild(g2s); g2.appendChild(relevance);
      aside.appendChild(g1); aside.appendChild(g2);

      const rail = document.createElement("nav");
      rail.className = "evt-radar-rail";
      rail.setAttribute("aria-label", "Notícias");

      const footer = document.createElement("div");
      footer.className = "evt-radar-footer";
      const counter = document.createElement("span");
      const prevBtn = document.createElement("button"); prevBtn.type = "button"; prevBtn.textContent = "←"; prevBtn.setAttribute("aria-label", "Notícia anterior"); prevBtn.onclick = () => showStory(idx - 1);
      const nextBtn = document.createElement("button"); nextBtn.type = "button"; nextBtn.textContent = "→"; nextBtn.setAttribute("aria-label", "Próxima notícia"); nextBtn.onclick = () => showStory(idx + 1);
      footer.appendChild(counter); footer.appendChild(prevBtn); footer.appendChild(nextBtn);

      root.appendChild(photosWrap);
      root.appendChild(canvas);
      root.appendChild(shade);
      root.appendChild(header);
      root.appendChild(hero);
      root.appendChild(aside);
      root.appendChild(rail);
      root.appendChild(footer);
      els = { photos: [photo0, photo1], category, headline, summary, source, impact, relevance, rail, counter };
      container.replaceChildren(root);

      ctx = typeof canvas?.getContext === "function" ? canvas.getContext("2d") : null;
      if (canvas) scopeRef?.trackCanvas(canvas);
      mapped = mapRadarPayload(context.scene);
      buildRail();
      showStory(0);
      resize();
      if (typeof ResizeObserver === "function" && canvas) {
        const ro = new ResizeObserver(resize);
        ro.observe(canvas);
        scopeRef?.trackObserver(ro);
      }
      if (typeof document !== "undefined") {
        scopeRef?.trackListener(document, "visibilitychange", syncLoop);
      }
      syncLoop();
    },
    update(scene) {
      mapped = mapRadarPayload(scene);
      buildRail();
      showStory(Math.min(idx, Math.max(0, mapped.stories.length - 1)));
    },
    enter() { root?.classList?.add("enter"); syncLoop(); },
    pause() { paused = true; root?.classList?.add("paused"); syncLoop(); },
    resume() { paused = false; root?.classList?.remove("paused"); syncLoop(); },
    refreshTheme() { draw(); },
    updateTheme() { draw(); },
    exit() { paused = true; syncLoop(); },
    destroy() { paused = false; root = null; els = null; canvas = null; ctx = null; mapped = null; scopeRef = null; },
  };
}
