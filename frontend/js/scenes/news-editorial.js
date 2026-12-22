/** News — Editorial scene adapter (faithful to OROS_DESIGN_SPEC/OROS_News_Editorial.html). */

export function safeMediaUrl(raw) {
  if (typeof raw !== "string" || !raw.trim()) return "";
  try {
    const parsed = new URL(raw.trim());
    return ["https:", "http:"].includes(parsed.protocol) ? parsed.href : "";
  } catch {
    return "";
  }
}

function neutralArt(type) {
  let s = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900"><defs><linearGradient id="g" x2="1" y2="1"><stop stop-color="#75634c"/><stop offset="1" stop-color="#101b29"/></linearGradient></defs><rect width="1600" height="900" fill="url(#g)"/>';
  for (let i = 0; i < 22; i++) {
    const x = i * 78;
    s += type === 0
      ? `<path d="M${x} 0V650" stroke="#c1a27b" stroke-opacity=".24" stroke-width="32"/><path d="M${x} 250Q800 ${400 + i * 14} 1600 ${200 + i * 25}" stroke="#151820" stroke-width="18" fill="none"/>`
      : type === 1
        ? `<rect x="${x}" y="${250 + Math.sin(i * 4) * 180}" width="65" height="700" fill="#172a38" stroke="#84949e" stroke-opacity=".3"/>`
        : type === 2
          ? `<path d="M${x} 900L${x + 220} 180L${x + 480} 900" fill="#263b40" stroke="#b2c2b5" stroke-opacity=".2"/>`
          : `<circle cx="${x}" cy="${450 + Math.sin(i) * 250}" r="120" fill="#7598a8" opacity=".12"/>`;
  }
  return `data:image/svg+xml,${encodeURIComponent(s + "</svg>")}`;
}

export function mapEditorialPayload(scene) {
  const data = scene?.data || {};
  const availability = scene?.availability || (data.available === false ? "unavailable" : "available");
  const rawItems = Array.isArray(data.items) ? data.items : [];
  const items = rawItems
    .filter((item) => item && typeof item === "object" && (item.title || item.headline))
    .map((item, idx) => {
      const provenance = Array.isArray(item.metadata?.provenance) ? item.metadata.provenance : [];
      const sources = provenance.map((p) => p?.source).filter(Boolean);
      const uniqueSources = [...new Set([item.source || item.feed, ...sources].filter(Boolean))];
      const published = item.published_at ? String(item.published_at).slice(0, 10) : null;
      return {
        id: String(item.id || item.message_id || item.url || `news-${idx}`),
        messageId: item.message_id || item.newsletter_id || null,
        category: String(item.category || "Notícias"),
        title: String(item.title || item.headline),
        summary: String(item.summary || item.description || item.snippet || ""),
        source: uniqueSources.join(" · ") || "Fonte não informada",
        author: item.author ? String(item.author) : null,
        publishedAt: published,
        url: safeMediaUrl(item.original_url || item.url),
        image: safeMediaUrl(item.image_url || item.image),
        fallbackArtIndex: idx % 4,
      };
    });
  if (!items.length) {
    const unavailable = ["not_configured", "unauthorized", "unavailable", "failed"].includes(availability) || data.available === false;
    return {
      available: false,
      availability: unavailable ? availability : "empty",
      reason: data.reason || (unavailable ? "Fonte de notícias indisponível." : "Nenhuma notícia disponível."),
      items: [],
    };
  }
  return { available: true, availability, stale: availability === "stale", reason: null, items };
}

export function createNewsEditorialScene() {
  let root = null;
  let els = null;
  let scopeRef = null;
  let mapped = null;
  let current = 0;

  function makeButton(item, i, thumb) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = i === current ? "active" : "";
    if (thumb) {
      const im = document.createElement("img");
      im.src = item.image || neutralArt(item.fallbackArtIndex);
      im.alt = "";
      im.onerror = () => { im.src = neutralArt(item.fallbackArtIndex); };
      b.appendChild(im);
    }
    const text = document.createElement(thumb ? "span" : "strong");
    const small = document.createElement("small");
    small.textContent = item.category;
    text.appendChild(small);
    const titleEl = document.createElement("span");
    titleEl.textContent = item.title;
    text.appendChild(titleEl);
    b.appendChild(text);
    b.onclick = () => showItem(i);
    return b;
  }

  function showItem(index) {
    if (!root || !els || !mapped) return;
    if (!mapped.items.length) {
      els.category.textContent = mapped.availability === "empty" ? "EDITORIAL" : "INDISPONÍVEL";
      els.headline.textContent = mapped.reason;
      els.summary.textContent = "";
      els.source.textContent = "";
      els.related.replaceChildren();
      els.stories.replaceChildren();
      return;
    }
    current = ((index % mapped.items.length) + mapped.items.length) % mapped.items.length;
    const d = mapped.items[current];
    els.category.textContent = d.category.toUpperCase();
    els.headline.textContent = d.title;
    els.summary.textContent = d.summary;
    els.source.textContent = [d.source, d.author, d.publishedAt, mapped.stale ? "CACHE" : ""].filter(Boolean).join(" · ");

    if (els.hero.classList) {
      els.hero.classList.remove("enter");
      void els.hero.offsetWidth;
      els.hero.classList.add("enter");
    }

    const photoUrl = d.image || neutralArt(d.fallbackArtIndex);
    const p = document.createElement("div");
    p.className = "evt-ed-photo";
    p.style.backgroundImage = `url(${JSON.stringify(photoUrl)})`;
    p.style.opacity = "0";
    els.backdrop.appendChild(p);
    if (typeof requestAnimationFrame === "function") {
      const r1 = requestAnimationFrame(() => {
        const r2 = requestAnimationFrame(() => { p.style.opacity = "1"; });
        scopeRef?.trackRaf(r2);
      });
      scopeRef?.trackRaf(r1);
    } else {
      p.style.opacity = "1";
    }
    if (Array.isArray(els.backdrop.children) || els.backdrop.children?.length > 1) {
      const children = [...els.backdrop.children];
      for (const old of children.slice(0, -1)) {
        old.style.opacity = "0";
        const tm = setTimeout(() => old.remove?.(), 1300);
        tm?.unref?.();
        scopeRef?.trackTimer(tm);
      }
    }

    els.related.replaceChildren(...mapped.items.map((x, j) => (j === current ? null : makeButton(x, j, false))).filter(Boolean));
    els.stories.replaceChildren(...mapped.items.slice(0, 4).map((x, j) => makeButton(x, j, true)));
  }

  return {
    mount(container, context = {}) {
      scopeRef = context.scope;
      current = 0;
      root = document.createElement("section");
      root.className = "evt-editorial";
      root.setAttribute("aria-label", "Notícias");
      const backdrop = document.createElement("div");
      backdrop.className = "evt-ed-backdrop";
      const veil = document.createElement("div");
      veil.className = "evt-ed-veil";
      const header = document.createElement("header");
      header.className = "evt-ed-head";
      const brand = document.createElement("span");
      brand.appendChild(document.createTextNode("O.R.O.S. "));
      brand.appendChild(document.createElement("i"));
      brand.appendChild(document.createTextNode(" EDITORIAL"));
      const sub = document.createElement("span");
      sub.textContent = "BRIEFING DE NOTÍCIAS";
      header.appendChild(brand);
      header.appendChild(sub);

      const hero = document.createElement("section");
      hero.className = "evt-ed-hero";
      hero.setAttribute("aria-live", "polite");
      const category = document.createElement("small");
      const headline = document.createElement("h1");
      const summary = document.createElement("p");
      const source = document.createElement("div");
      source.className = "evt-ed-source";
      hero.appendChild(category);
      hero.appendChild(headline);
      hero.appendChild(summary);
      hero.appendChild(source);

      const aside = document.createElement("aside");
      aside.className = "evt-ed-aside";
      const asideTitle = document.createElement("h2");
      asideTitle.textContent = "EM DESTAQUE";
      const related = document.createElement("div");
      aside.appendChild(asideTitle);
      aside.appendChild(related);

      const stories = document.createElement("nav");
      stories.className = "evt-ed-stories";
      stories.setAttribute("aria-label", "Notícias");

      root.appendChild(backdrop);
      root.appendChild(veil);
      root.appendChild(header);
      root.appendChild(hero);
      root.appendChild(aside);
      root.appendChild(stories);
      els = { backdrop, hero, category, headline, summary, source, related, stories };
      container.replaceChildren(root);

      mapped = mapEditorialPayload(context.scene);
      showItem(0);
    },
    update(scene) {
      mapped = mapEditorialPayload(scene);
      showItem(Math.min(current, Math.max(0, mapped.items.length - 1)));
    },
    enter() { if (els?.hero?.classList) els.hero.classList.add("enter"); },
    pause() {},
    resume() {},
    refreshTheme() {},
    updateTheme() {},
    exit() {},
    destroy() { root = null; els = null; mapped = null; scopeRef = null; },
  };
}
