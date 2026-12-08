/* O.R.O.S. v2 Kinetic Text Effects Engine (Typewriter, Erase/Retype Cycle, Scramble Decode & Numeric Count-Up) */

const SCRAMBLE_GLYPHS = "01ABCDEFGHIJKLMNOPQRSTUVWXYZ#/:._*";

export function isTextFxDisabled(store) {
  const p = store?.state?.prefs;
  if (p?.textEffects === false) return true;
  if (p?.reducedMotion || p?.animLevel === "off") return true;
  if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return true;
  }
  return false;
}

function setWithCursor(el, text, showCursor = true) {
  if (!el) return;
  if (typeof document === "undefined" || !showCursor) {
    el.textContent = text;
    return;
  }
  el.textContent = text;
  const caret = document.createElement("span");
  caret.className = "fx-cursor";
  caret.setAttribute("aria-hidden", "true");
  el.appendChild(caret);
}

/**
 * Digita `text` caractere por caractere uma vez e remove o cursor suavemente ao concluir.
 */
export function typewriteOnce(el, text, opts = {}) {
  if (!el) return () => {};
  const str = String(text ?? "");
  const { store = null, speedMs = 30, delayMs = 0, cursor = true, keepCursor = false, onDone = null } = opts;

  if (isTextFxDisabled(store) || !str) {
    el.textContent = str;
    onDone?.();
    return () => {};
  }

  let stopped = false;
  let timerId = null;
  let idx = 0;

  setWithCursor(el, "", cursor);

  const step = () => {
    if (stopped) return;
    idx += 1;
    if (idx <= str.length) {
      setWithCursor(el, str.slice(0, idx), cursor);
      timerId = setTimeout(step, speedMs);
    } else {
      if (!keepCursor) setWithCursor(el, str, false);
      onDone?.();
    }
  };

  timerId = setTimeout(step, Math.max(12, delayMs));

  return () => {
    stopped = true;
    clearTimeout(timerId);
  };
}

/**
 * Loop contínuo de digitar -> pausar -> apagar -> digitar próxima frase.
 */
export function typeCycle(el, phrases, opts = {}) {
  if (!el) return () => {};
  const list = Array.isArray(phrases) ? phrases.map((p) => String(p ?? "")).filter(Boolean) : [];
  if (!list.length) return () => {};

  const {
    store = null,
    typeMs = 36,
    deleteMs = 20,
    pauseMs = 2400,
    betweenMs = 340,
    startDelayMs = 220,
  } = opts;

  if (isTextFxDisabled(store) || list.length === 1) {
    el.textContent = list[0];
    return () => {};
  }

  let stopped = false;
  let timerId = null;
  let phraseIdx = 0;
  let charIdx = 0;
  let deleting = false;

  setWithCursor(el, "", true);

  const tick = () => {
    if (stopped) return;
    const target = list[phraseIdx];

    if (!deleting) {
      charIdx += 1;
      setWithCursor(el, target.slice(0, charIdx), true);
      if (charIdx >= target.length) {
        deleting = true;
        timerId = setTimeout(tick, pauseMs);
      } else {
        timerId = setTimeout(tick, typeMs);
      }
    } else {
      charIdx = Math.max(0, charIdx - 1);
      setWithCursor(el, target.slice(0, charIdx), true);
      if (charIdx === 0) {
        deleting = false;
        phraseIdx = (phraseIdx + 1) % list.length;
        timerId = setTimeout(tick, betweenMs);
      } else {
        timerId = setTimeout(tick, deleteMs);
      }
    }
  };

  timerId = setTimeout(tick, startDelayMs);

  return () => {
    stopped = true;
    clearTimeout(timerId);
  };
}

/**
 * Decodificação estilo console HUD convergindo caractere por caractere da esquerda para a direita.
 */
export function scrambleReveal(el, targetText, opts = {}) {
  if (!el) return () => {};
  const str = String(targetText ?? "");
  const { store = null, durationMs = 280 } = opts;

  if (isTextFxDisabled(store) || !str) {
    el.textContent = str;
    return () => {};
  }

  let stopped = false;
  const start = Date.now();
  const intervalMs = 26;
  const dur = Math.max(120, durationMs);

  const iv = setInterval(() => {
    if (stopped) return;
    const progress = Math.min(1, (Date.now() - start) / dur);
    const lockedCount = Math.floor(progress * str.length);
    let out = "";
    for (let i = 0; i < str.length; i++) {
      if (str[i] === " " || str[i] === "·" || str[i] === ":" || i < lockedCount) {
        out += str[i];
      } else {
        out += SCRAMBLE_GLYPHS[(i * 7 + Math.floor((Date.now() - start) / 24)) % SCRAMBLE_GLYPHS.length];
      }
    }
    el.textContent = out;
    if (progress >= 1) {
      clearInterval(iv);
      el.textContent = str;
    }
  }, intervalMs);

  return () => {
    stopped = true;
    clearInterval(iv);
  };
}

/**
 * Contagem numérica suave de 0 até targetNum.
 */
export function countUpNumber(el, targetNum, opts = {}) {
  if (!el) return () => {};
  const target = Number(targetNum);
  const { store = null, durationMs = 420, decimals = 0, suffix = "" } = opts;
  if (!Number.isFinite(target)) return () => {};

  const formatVal = (v) => `${v.toFixed(decimals)}${suffix}`;

  if (isTextFxDisabled(store)) {
    el.textContent = formatVal(target);
    return () => {};
  }

  let stopped = false;
  const start = Date.now();
  const dur = Math.max(120, durationMs);
  el.textContent = formatVal(0);

  const iv = setInterval(() => {
    if (stopped) return;
    const t = Math.min(1, (Date.now() - start) / dur);
    const ease = 1 - Math.pow(1 - t, 3);
    const current = target * ease;
    el.textContent = formatVal(t >= 1 ? target : current);
    if (t >= 1) {
      clearInterval(iv);
    }
  }, 18);

  return () => {
    stopped = true;
    clearInterval(iv);
  };
}
