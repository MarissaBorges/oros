import { mountOrosLoader, mountOrosHorizontalLoader } from "./event-motion-reference.js";
import { mountLuminousOrb } from "./luminous-orb.js";

const variants = new Set(["stream", "lattice", "flux", "harmonic"]);

export function mountEventIntro(host, prefs = {}, onReveal = () => {}, canReveal = () => true, preview = false) {
  const reduced = prefs.reducedMotion || (typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches);
  const wrap = document.createElement("div");
  wrap.className = `evt-intro${preview ? " evt-intro-preview" : ""}`;
  wrap.setAttribute("aria-label", "Preparando apresentação");
  const core = wrap.appendChild(document.createElement("canvas"));
  core.className = "evt-intro-core";
  if (typeof core.getContext !== "function") return { reveal() {}, destroy() { wrap.remove(); } };
  const frame = wrap.appendChild(document.createElement("div"));
  frame.className = "evt-original-frame";
  const svg = frame.appendChild(document.createElementNS("http://www.w3.org/2000/svg", "svg"));
  const bar = wrap.appendChild(document.createElement("canvas"));
  bar.className = "evt-intro-bar";
  bar.hidden = prefs.eventLoaderVersion !== "horizontal";
  const label = wrap.appendChild(document.createElement("p"));
  label.textContent = "Preparando apresentação…";
  for (let index = 0; index < 48; index++) {
    const particle = wrap.appendChild(document.createElement("i"));
    particle.className = "evt-intro-particle";
    particle.style.setProperty("--angle", `${index * 7.5}deg`);
    particle.style.setProperty("--travel", `${42 + index % 5 * 13}vmax`);
    particle.style.setProperty("--delay", `${index % 8 * 18}ms`);
  }
  host.prepend(wrap);
  const originalCore = reduced ? null : mountLuminousOrb(svg, { initialState: "idle", preset: prefs.corePreset });
  const variant = variants.has(prefs.eventLoaderIndicator) ? prefs.eventLoaderIndicator : "stream";
  const loader = reduced ? null : mountOrosLoader(core, { mode: "boot", autoAdvance: true, onIgnition() {
    wrap.classList.add("evt-intro-ignited");
    igniteTimer = setTimeout(() => { ready = true; reveal(); }, 700);
  } });
  const indicator = reduced || bar.hidden ? null : mountOrosHorizontalLoader(bar, variant, { width: 260, height: 28 });
  const themeObserver = new MutationObserver(() => { loader?.refreshColors(); indicator?.refreshColors(); });
  themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "style"] });
  let ready = false;
  let finished = false;
  let timer = null;
  let igniteTimer = null;
  timer = setTimeout(() => { ready = true; reveal(); }, reduced ? 0 : 12000);

  function reveal() {
    if (!ready || finished || !canReveal()) return;
    finished = true;
    if (reduced) { destroy(); onReveal(); return; }
    wrap.classList.add("evt-intro-reveal");
    timer = setTimeout(() => { destroy(); onReveal(); }, 950);
  }
  function destroy() {
    clearTimeout(timer);
    clearTimeout(igniteTimer);
    loader?.destroy();
    originalCore?.destroy();
    indicator?.destroy();
    themeObserver.disconnect();
    wrap.remove();
  }
  return { reveal, destroy };
}
