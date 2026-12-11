/* O.R.O.S. on-screen presentations: story cards that overlay the whole app. */

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safeUrl = (u) => (/^https?:\/\//i.test(String(u || "")) ? String(u) : "");

function inline(text) {
  return esc(text)
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
}

export function renderMarkdownSafe(md) {
  const out = [];
  let list = null;
  const close = () => { if (list) { out.push(`</${list}>`); list = null; } };
  for (const raw of String(md || "").split(/\r?\n/)) {
    const line = raw.trimEnd();
    let m;
    if (!line.trim()) { close(); continue; }
    if ((m = /^(#{1,3})\s+(.*)$/.exec(line))) { close(); out.push(`<h4>${inline(m[2])}</h4>`); continue; }
    if ((m = /^\s*[-*•]\s+(.*)$/.exec(line))) { if (list !== "ul") { close(); out.push("<ul>"); list = "ul"; } out.push(`<li>${inline(m[1])}</li>`); continue; }
    if ((m = /^\s*\d+[.)]\s+(.*)$/.exec(line))) { if (list !== "ol") { close(); out.push("<ol>"); list = "ol"; } out.push(`<li>${inline(m[1])}</li>`); continue; }
    if ((m = /^>\s?(.*)$/.exec(line))) { close(); out.push(`<blockquote>${inline(m[1])}</blockquote>`); continue; }
    close();
    out.push(`<p>${inline(line)}</p>`);
  }
  close();
  return out.join("");
}

function cardHtml(slide) {
  const img = safeUrl(slide.image_url);
  const src = slide.source ? `<span class="pres-source">${esc(slide.source)}</span>` : "";
  const link = safeUrl(slide.url) ? `<a class="pres-link" href="${esc(safeUrl(slide.url))}" target="_blank" rel="noopener noreferrer">abrir fonte ↗</a>` : "";
  return `
    <article class="pres-card pres-${esc(slide.kind || "card")}">
      ${img ? `<img class="pres-img" src="${esc(img)}" alt="" referrerpolicy="no-referrer" loading="lazy">` : ""}
      <div class="pres-body">
        <span class="pres-kind">${esc(slide.kind || "card")}</span>
        ${slide.title ? `<h3 class="pres-title">${esc(slide.title)}</h3>` : ""}
        ${slide.subtitle ? `<p class="pres-subtitle">${esc(slide.subtitle)}</p>` : ""}
        <div class="pres-text">${renderMarkdownSafe(slide.body)}</div>
        <footer class="pres-foot">${src}${link}</footer>
      </div>
    </article>`;
}

export function mountPresentationOverlay() {
  const root = document.createElement("div");
  root.className = "pres-overlay hidden";
  root.setAttribute("role", "dialog");
  root.setAttribute("aria-label", "Apresentação do O.R.O.S.");
  document.body.appendChild(root);

  let pres = null;
  let index = 0;
  let timer = null;
  let started = 0;
  let remaining = 0;
  let paused = false;

  const dur = (i) => Math.max(3, Number(pres.slides[i]?.duration_s) || 8) * 1000;

  function clearTimer() { if (timer) { clearTimeout(timer); timer = null; } }
  function schedule(ms) {
    clearTimer();
    remaining = ms;
    started = performance.now();
    const bar = root.querySelector(`.pres-seg[data-i="${index}"] i`);
    if (bar) { bar.style.transition = "none"; bar.style.width = "0%"; void bar.offsetWidth; bar.style.transition = `width ${ms}ms linear`; bar.style.width = "100%"; }
    timer = setTimeout(next, ms);
  }
  function close() {
    clearTimer();
    pres = null;
    root.classList.remove("is-open");
    setTimeout(() => { if (!pres) { root.classList.add("hidden"); root.innerHTML = ""; } }, 320);
  }
  function groupSlides() {
    // side_by_side: show up to 3 cards at once; each "step" is a group
    return pres.layout === "side_by_side" ? 3 : 1;
  }
  function stepCount() { return Math.ceil(pres.slides.length / groupSlides()); }
  function next() { if (!pres) return; if (index + 1 >= stepCount()) close(); else { index += 1; draw(); } }
  function prev() { if (!pres) return; index = Math.max(0, index - 1); draw(); }

  function draw() {
    const g = groupSlides();
    const slides = pres.slides.slice(index * g, index * g + g);
    const bars = Array.from({ length: stepCount() }, (_, i) =>
      `<span class="pres-seg" data-i="${i}"><i style="width:${i < index ? 100 : 0}%"></i></span>`).join("");
    root.innerHTML = `
      <div class="pres-backdrop"></div>
      <div class="pres-stage pres-layout-${esc(pres.layout)}">
        <div class="pres-progress">${bars}</div>
        <button type="button" class="pres-close" aria-label="Fechar">✕</button>
        <div class="pres-cards" key="${index}">${slides.map(cardHtml).join("")}</div>
        <button type="button" class="pres-nav pres-prev" aria-label="Anterior"></button>
        <button type="button" class="pres-nav pres-next" aria-label="Próximo"></button>
      </div>`;
    root.classList.remove("hidden");
    requestAnimationFrame(() => root.classList.add("is-open"));
    root.querySelector(".pres-close").onclick = close;
    root.querySelector(".pres-prev").onclick = prev;
    root.querySelector(".pres-next").onclick = next;
    const stage = root.querySelector(".pres-stage");
    stage.onpointerenter = () => { paused = true; clearTimer(); remaining -= performance.now() - started; const b = root.querySelector(`.pres-seg[data-i="${index}"] i`); if (b) { b.style.width = getComputedStyle(b).width; b.style.transition = "none"; } };
    stage.onpointerleave = () => { paused = false; const b = root.querySelector(`.pres-seg[data-i="${index}"] i`); if (b) { b.style.transition = `width ${Math.max(300, remaining)}ms linear`; b.style.width = "100%"; } started = performance.now(); timer = setTimeout(next, Math.max(300, remaining)); };
    const ms = Math.max(...slides.map((s) => (Number(s.duration_s) || 8) * 1000));
    schedule(ms);
  }

  function show(payload) {
    if (!payload || payload.action === "close") { if (pres) close(); return; }
    if (!Array.isArray(payload.slides) || !payload.slides.length) return;
    clearTimer();
    pres = { layout: payload.layout === "side_by_side" ? "side_by_side" : "story", slides: payload.slides };
    index = 0;
    draw();
  }

  const onDisplay = (ev) => show(ev.detail);
  const onKey = (e) => {
    if (!pres) return;
    if (e.key === "Escape") close();
    else if (e.key === "ArrowRight") next();
    else if (e.key === "ArrowLeft") prev();
  };
  window.addEventListener("oros:display", onDisplay);
  window.addEventListener("keydown", onKey);
  return { show, close, destroy() { clearTimer(); window.removeEventListener("oros:display", onDisplay); window.removeEventListener("keydown", onKey); root.remove(); } };
}
