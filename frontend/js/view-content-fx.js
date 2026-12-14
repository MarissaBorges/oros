/* Theme-aware title and metric entrances during the initial page load. */
import { getSpeedFactor, isMotionDisabled } from "./motion.js";
import { isTextFxDisabled, scrambleReveal, typewriteOnce } from "./text-fx.js";

const TITLE_SELECTOR = ".panel-title";
const NUMBER_SELECTOR = ".kpi-value, .oros-auto-kpi-value";
const ITEM_SELECTOR = ".panel-quiet";
const NUMBER_PATTERN = /[-+]?\d+(?:[.,]\d+)?/g;
const TERMINAL_STYLES = new Set(["cyber-terminal", "crt-phosphor"]);

function animateMetric(element, store, terminal) {
  const original = element.textContent;
  const matches = [...original.matchAll(NUMBER_PATTERN)];
  if (!matches.length || original.includes("—")) return () => {};

  const values = matches.map((match) => ({
    start: match.index,
    end: match.index + match[0].length,
    target: Number(match[0].replace(",", ".")),
    decimals: (match[0].split(/[.,]/)[1] || "").length,
    separator: match[0].includes(",") ? "," : ".",
  }));
  if (values.some((value) => !Number.isFinite(value.target))) return () => {};

  const duration = Math.round((terminal ? 480 : 620) / getSpeedFactor(store));
  const start = performance.now();
  let frame = 0;
  element.setAttribute("aria-label", original);

  function tick(now) {
    if (!element.isConnected || isTextFxDisabled(store)) {
      element.textContent = original;
      element.removeAttribute("aria-label");
      return;
    }
    const progress = Math.min(1, (now - start) / duration);
    const factor = terminal ? progress : 1 - Math.pow(1 - progress, 3);
    let output = "";
    let offset = 0;
    for (const value of values) {
      output += original.slice(offset, value.start);
      const current = progress === 1 ? value.target : value.target * factor;
      const formatted = (terminal && value.decimals === 0 ? Math.round(current) : current).toFixed(value.decimals);
      output += value.separator === "," ? formatted.replace(".", ",") : formatted;
      offset = value.end;
    }
    element.textContent = output + original.slice(offset);
    if (progress < 1) frame = requestAnimationFrame(tick);
    else {
      element.textContent = original;
      element.removeAttribute("aria-label");
    }
  }
  frame = requestAnimationFrame(tick);
  return () => {
    cancelAnimationFrame(frame);
    element.textContent = original;
    element.removeAttribute("aria-label");
  };
}

function animateTitle(element, store, style) {
  if (element.children.length || element.textContent.trim().length > 90) return () => {};
  const original = element.textContent;
  if (!original.trim()) return () => {};
  element.setAttribute("aria-label", original);
  if (TERMINAL_STYLES.has(style)) {
    const stop = typewriteOnce(element, original, {
      store, speedMs: Math.max(12, Math.round(22 / getSpeedFactor(store))),
      cursor: true, keepCursor: false,
      onDone: () => element.removeAttribute("aria-label"),
    });
    return () => {
      stop();
      element.textContent = original;
      element.removeAttribute("aria-label");
    };
  }
  if (style === "aerospace") {
    const stop = scrambleReveal(element, original, { store, durationMs: 300 / getSpeedFactor(store) });
    const timer = setTimeout(() => element.removeAttribute("aria-label"), 340 / getSpeedFactor(store));
    return () => {
      stop();
      clearTimeout(timer);
      element.textContent = original;
      element.removeAttribute("aria-label");
    };
  }
  const frames = style === "brutalist"
    ? [{ opacity: 0, transform: "translateX(-10px)" }, { opacity: 1, transform: "translateX(0)" }]
    : style === "spatial-glass"
      ? [{ opacity: 0, filter: "blur(6px)" }, { opacity: 1, filter: "blur(0)" }]
      : [{ opacity: 0, transform: "translateY(4px)" }, { opacity: 1, transform: "translateY(0)" }];
  const animation = element.animate?.(frames, {
    duration: Math.round((style === "minimal-edition" ? 200 : 320) / getSpeedFactor(store)),
    easing: "cubic-bezier(0.16, 1, 0.3, 1)",
  });
  element.removeAttribute("aria-label");
  return () => animation?.cancel();
}

function animateItem(element, store, style) {
  const frames = TERMINAL_STYLES.has(style)
    ? [{ opacity: 0, transform: "translateX(-8px)" }, { opacity: 1, transform: "translateX(0)" }]
    : style === "spatial-glass"
      ? [{ opacity: 0, filter: "blur(5px)", transform: "translateY(6px)" }, { opacity: 1, filter: "blur(0)", transform: "translateY(0)" }]
      : [{ opacity: 0, transform: "translateY(6px)" }, { opacity: 1, transform: "translateY(0)" }];
  const animation = element.animate?.(frames, {
    duration: Math.round(260 / getSpeedFactor(store)),
    easing: "cubic-bezier(0.16, 1, 0.3, 1)",
  });
  return () => animation?.cancel();
}

export function attachViewContentFx(container, store) {
  if (!container || typeof MutationObserver === "undefined") return () => {};
  const seen = new WeakSet();
  const active = new Map();
  let scheduled = false;
  let stopped = false;

  function scan() {
    scheduled = false;
    if (stopped) return;
    for (const [element, stop] of active) {
      if (!element.isConnected) {
        stop();
        active.delete(element);
      }
    }
    if (isMotionDisabled(store) || isTextFxDisabled(store)) return;
    const prefs = store.state.prefs;
    const style = prefs.theme === "terminal-zsh" ? "cyber-terminal" : prefs.uiStyle || "aerospace";
    for (const element of container.querySelectorAll(`${TITLE_SELECTOR}, ${NUMBER_SELECTOR}, ${ITEM_SELECTOR}`)) {
      if (seen.has(element)) continue;
      seen.add(element);
      const stop = element.matches(NUMBER_SELECTOR)
        ? animateMetric(element, store, TERMINAL_STYLES.has(style))
        : element.matches(TITLE_SELECTOR)
          ? animateTitle(element, store, style)
          : animateItem(element, store, style);
      active.set(element, stop);
    }
  }

  function schedule() {
    if (scheduled || stopped) return;
    scheduled = true;
    queueMicrotask(scan);
  }
  const observer = new MutationObserver((records) => {
    if (records.some((record) => {
      if (record.target.closest?.(".fx-typing-line")) return false;
      const animatedText = record.target.closest?.(`${TITLE_SELECTOR}, ${NUMBER_SELECTOR}`);
      return !animatedText || !seen.has(animatedText);
    })) schedule();
  });
  observer.observe(container, { childList: true, subtree: true });
  schedule();
  const stopAll = () => {
    if (stopped) return;
    stopped = true;
    clearTimeout(expiry);
    observer.disconnect();
    for (const stop of active.values()) stop();
    active.clear();
  };
  const expiry = setTimeout(stopAll, 3000);
  return stopAll;
}
