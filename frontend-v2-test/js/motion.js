/* O.R.O.S. Vanilla Motion Engine (Coreografia de Transição de Telas, Stagger, Scroll Observer & Luz Orgânica) */

export function isMotionDisabled(store) {
  const animLevel = store?.state?.prefs?.animLevel || "normal";
  const manualReduced = Boolean(store?.state?.prefs?.reducedMotion);
  const osReduced =
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return animLevel === "off" || manualReduced || osReduced;
}

function durationScale(store) {
  const lvl = store?.state?.prefs?.animLevel || "normal";
  if (lvl === "subtle") return 0.68;
  if (lvl === "vivid") return 1.3;
  return 1.0;
}

/**
 * Transição coreografada entre módulos:
 * saída suave -> troca de DOM/cleanup -> entrada + stagger escalonado dos cards.
 */
export function transitionView(container, swapFn, store) {
  if (!container) return;
  const disabled = isMotionDisabled(store);

  if (disabled || typeof container.animate !== "function") {
    swapFn();
    return;
  }

  const scale = durationScale(store);
  const outDur = Math.round(115 * scale);
  const inDur = Math.round(250 * scale);

  const hasContent = container.childElementCount > 0;
  if (!hasContent) {
    swapFn();
    animateViewEntrance(container, inDur, scale);
    return;
  }

  const outAnim = container.animate(
    [
      { opacity: 1, transform: "translateY(0px)" },
      { opacity: 0, transform: "translateY(6px)" },
    ],
    { duration: outDur, easing: "cubic-bezier(0.3, 0, 1, 1)", fill: "forwards" }
  );

  outAnim.onfinish = () => {
    outAnim.cancel();
    swapFn();
    animateViewEntrance(container, inDur, scale);
  };
}

export function animateViewEntrance(container, inDur = 250, scale = 1) {
  if (!container || typeof container.animate !== "function") return;
  container.animate(
    [
      { opacity: 0, transform: "translateY(8px)" },
      { opacity: 1, transform: "translateY(0px)" },
    ],
    { duration: inDur, easing: "cubic-bezier(0.16, 1, 0.3, 1)" }
  );

  const targets = Array.from(
    container.querySelectorAll(".panel, .terminal-shell, .chat-stage, .vault-explorer, .vault-stage, .immersion-core-frame")
  );
  targets.slice(0, 12).forEach((el, idx) => {
    const delay = Math.min(180, idx * Math.round(28 * scale));
    el.animate(
      [
        { opacity: 0, transform: "translateY(10px) scale(0.99)" },
        { opacity: 1, transform: "translateY(0px) scale(1)" },
      ],
      {
        duration: Math.round(260 * scale),
        delay,
        easing: "cubic-bezier(0.16, 1, 0.3, 1)",
        fill: "backwards",
      }
    );
  });
}

export function animateElementPop(el, store) {
  if (!el || isMotionDisabled(store) || typeof el.animate !== "function") return;
  const s = durationScale(store);
  el.animate(
    [
      { opacity: 0, transform: "translateY(8px) scale(0.985)" },
      { opacity: 1, transform: "translateY(0px) scale(1)" },
    ],
    { duration: Math.round(220 * s), easing: "cubic-bezier(0.16, 1, 0.3, 1)" }
  );
}

export function animateToastExit(el, store, onDone) {
  if (!el || isMotionDisabled(store) || typeof el.animate !== "function") {
    onDone?.();
    return;
  }
  const anim = el.animate(
    [
      { opacity: 1, transform: "translateX(0px)" },
      { opacity: 0, transform: "translateX(18px)" },
    ],
    { duration: 160, easing: "cubic-bezier(0.3, 0, 1, 1)", fill: "forwards" }
  );
  anim.onfinish = () => onDone?.();
}

export function attachSubtlePointerLight(rootEl, store) {
  if (!rootEl || typeof rootEl.addEventListener !== "function") return () => {};
  const onMove = (e) => {
    if (isMotionDisabled(store) || store?.state?.prefs?.pointerLight === false) return;
    const panel = e.target?.closest?.(".panel");
    if (!panel) return;
    const rect = panel.getBoundingClientRect();
    const scale = Math.max(0.5, Number(store?.state?.prefs?.uiScale || 100) / 100);
    panel.style.setProperty("--mx", `${((e.clientX - rect.left) / scale).toFixed(0)}px`);
    panel.style.setProperty("--my", `${((e.clientY - rect.top) / scale).toFixed(0)}px`);
  };
  rootEl.addEventListener("pointermove", onMove, { passive: true });
  return () => rootEl.removeEventListener("pointermove", onMove);
}
