/* O.R.O.S. v2 Kinetic Brand Engine (Physics Rolling Orbital 'O', Gravitational Slingshot & Quantum Laser Sweep) */

import { isMotionDisabled, getSpeedFactor } from "./motion.js";

export const BRAND_KINETIC_STYLES = [
  {
    id: "orbital-roll",
    name: "Rolagem Orbital",
    tag: "FÍSICA",
    desc: "O núcleo 'O' entra rolando com física real, solta faíscas e derruba cada letra ao passar.",
  },
  {
    id: "slingshot-orbit",
    name: "Estilingue Gravitacional",
    tag: "ÓRBITA",
    desc: "O núcleo descreve uma curva de gravidade assistida e puxa as letras em órbita.",
  },
  {
    id: "quantum-assemble",
    name: "Varredura Quântica",
    tag: "LASER",
    desc: "Feixe de plasma varre a linha materializando cada glifo com decodificação óptica.",
  },
  {
    id: "magnetic-pendulum",
    name: "Pêndulo Magnético",
    tag: "CINÉTICO",
    desc: "Cada caractere balança como um pêndulo amortecido enquanto o 'O' trava em recuo magnético.",
  },
  {
    id: "type-decrypt",
    name: "Decodificação Hiperespacial",
    tag: "HUD",
    desc: "Glifos telemétricos giram em profundidade Z convergindo para O.R.O.S. com flash de plasma.",
  },
  {
    id: "supernova-coalesce",
    name: "Coalescência Supernova",
    tag: "CÓSMICO",
    desc: "As letras explodem de 360° e implodem simultaneamente com dupla onda de choque.",
  },
];

function escHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/**
 * Generates markup for the kinetic O.R.O.S. emblem with a living orbital SVG leading 'O',
 * sequential `.R.O.S.` glyphs, shockwave impact ring, synaptic bridge and spark container.
 */
export function createOrosBrandMarkup({ size = "md", interactive = true, subtitle = "" } = {}) {
  const sizeCls = size === "lg" ? "lg" : size === "sm" ? "sm" : "";
  const interactiveAttrs = interactive
    ? 'data-kinetic-brand="true" tabindex="0" title="Clique para reproduzir a coreografia O.R.O.S."'
    : 'data-kinetic-brand="true"';

  return `
    <div class="oros-brand-wrap">
      <div class="oros-brand-anim ${sizeCls}" role="img" aria-label="O.R.O.S." ${interactiveAttrs}>
        <span class="oba-o" aria-hidden="true">
          <svg class="oba-o-svg" viewBox="-28 -28 56 56">
            <circle class="oba-halo" cx="0" cy="0" r="24" />
            <circle class="oba-ring" cx="0" cy="0" r="17.5" />
            <circle class="oba-inner" cx="0" cy="0" r="10.5" />
            <circle class="oba-sat-a" cx="24" cy="0" r="2.4" />
            <circle class="oba-sat-b" cx="-17.5" cy="0" r="1.9" />
            <circle class="oba-nucleus" cx="0" cy="0" r="3.2" />
          </svg>
        </span>
        <span class="oba-rest" aria-hidden="true">
          <span class="oba-dot" style="--i:0">.</span><span class="oba-ch" style="--i:1">R</span><span class="oba-dot" style="--i:2">.</span><span class="oba-ch oba-second-o" style="--i:3">O</span><span class="oba-dot" style="--i:4">.</span><span class="oba-ch" style="--i:5">S</span><span class="oba-dot" style="--i:6">.</span>
        </span>
        <span class="oba-shockwave" aria-hidden="true"></span>
        <span class="oba-bridge" aria-hidden="true"></span>
        <span class="oba-scan-head" aria-hidden="true"></span>
        <span class="oba-sparks" aria-hidden="true"></span>
      </div>
      ${subtitle ? `<span class="oba-subtitle mono">${escHtml(subtitle)}</span>` : ""}
    </div>
  `;
}

function resolveSpeed(speed, store) {
  const base = Number.isFinite(Number(speed)) && Number(speed) > 0 ? Number(speed) : 1;
  if (store) return Math.max(0.45, Math.min(2.2, getSpeedFactor(store)));
  return Math.max(0.45, Math.min(2.2, base));
}

function spawnSpark(sparksLayer, xPx, yPx, idx) {
  if (!sparksLayer || typeof document === "undefined") return null;
  const spark = document.createElement("span");
  spark.className = "oba-spark";
  const angle = -Math.PI * (0.2 + ((idx * 37) % 60) / 100);
  const dist = 16 + ((idx * 19) % 24);
  spark.style.left = `${xPx.toFixed(1)}px`;
  spark.style.top = `${yPx.toFixed(1)}px`;
  spark.style.setProperty("--sx", `${(Math.cos(angle) * dist).toFixed(1)}px`);
  spark.style.setProperty("--sy", `${(Math.sin(angle) * dist - 6).toFixed(1)}px`);
  sparksLayer.appendChild(spark);
  spark.addEventListener("animationend", () => spark.remove(), { once: true });
  return spark;
}

function triggerImpactAndBridge(root, oEl, secondO, bridgeEl) {
  root.classList.add("oba-impact");
  if (bridgeEl && oEl && secondO) {
    const rRoot = root.getBoundingClientRect();
    const r1 = oEl.getBoundingClientRect();
    const r2 = secondO.getBoundingClientRect();
    if (rRoot.width > 0 && r2.left > r1.left) {
      const left = r1.left + r1.width * 0.5 - rRoot.left;
      const width = r2.left + r2.width * 0.5 - (r1.left + r1.width * 0.5);
      bridgeEl.style.left = `${left.toFixed(1)}px`;
      bridgeEl.style.width = `${Math.max(12, width).toFixed(1)}px`;
    }
  }
}

/**
 * Executes the O.R.O.S. kinetic brand choreography on a `.oros-brand-anim` element.
 * Returns `{ durationMs, cancel }` so overlays can cleanly abort timers if skipped.
 */
export function runOrosBrand(root, opts = {}) {
  if (!root) return { durationMs: 0, cancel: () => {} };
  const { style = "orbital-roll", speed = 1.0, force = false, store = null } = opts;

  const oEl = root.querySelector(".oba-o");
  const letters = Array.from(root.querySelectorAll(".oba-rest span"));
  const secondO = root.querySelector(".oba-second-o");
  const bridgeEl = root.querySelector(".oba-bridge");
  const scanHead = root.querySelector(".oba-scan-head");
  const sparksLayer = root.querySelector(".oba-sparks");

  const timers = [];
  const activeAnims = [];
  let cancelled = false;

  const cleanupState = () => {
    timers.forEach((id) => clearTimeout(id));
    timers.length = 0;
    activeAnims.forEach((anim) => {
      try {
        anim.cancel();
      } catch {
        // Ignore already finished Web Animations
      }
    });
    activeAnims.length = 0;
    if (sparksLayer) sparksLayer.innerHTML = "";
    root.classList.remove("oba-js", "oba-impact", "oba-scan-mode");
  };

  const finish = () => {
    if (cancelled) return;
    root.classList.remove("oba-js", "oba-scan-mode");
    root.classList.add("oba-done");
    letters.forEach((el) => el.classList.add("oba-pop"));
  };

  const reduced = Boolean(store?.state?.prefs?.reducedMotion) ||
    (typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const skip = !oEl || typeof oEl.animate !== "function" || reduced || (!force && isMotionDisabled(store));

  if (skip) {
    finish();
    return { durationMs: 0, cancel: cleanupState };
  }

  cleanupState();
  const spd = resolveSpeed(speed, store);
  const scaleFactor = 1 / spd; // higher speed => shorter duration (e.g. 2x => half time)
  root.classList.remove("oba-done");
  root.classList.add("oba-js");
  letters.forEach((l) => {
    l.classList.remove("oba-pop");
    l.style.clipPath = "";
    l.style.opacity = "";
  });

  const nr = oEl.getBoundingClientRect();
  const rootRect = root.getBoundingClientRect();
  const oCenter = nr.left + nr.width / 2;
  const viewW = typeof window !== "undefined" ? window.innerWidth || 1280 : 1280;

  if (style === "quantum-assemble") {
    const duration = Math.round(1350 * scaleFactor);
    root.classList.add("oba-scan-mode");

    if (scanHead) {
      const scanAnim = scanHead.animate(
        [
          { left: "-6%", opacity: 0 },
          { left: "4%", opacity: 1, offset: 0.08 },
          { left: "98%", opacity: 1, offset: 0.9 },
          { left: "106%", opacity: 0 },
        ],
        { duration, easing: "cubic-bezier(0.22, 1, 0.36, 1)", fill: "forwards" }
      );
      activeAnims.push(scanAnim);
    }

    const oAnim = oEl.animate(
      [
        { opacity: 0, transform: "scale(0.55) rotate(-90deg)", filter: "blur(6px)" },
        { opacity: 1, transform: "scale(1.1) rotate(12deg)", filter: "blur(0px)", offset: 0.35 },
        { opacity: 1, transform: "scale(1) rotate(0deg)", filter: "blur(0px)" },
      ],
      { duration: Math.round(620 * scaleFactor), easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "backwards" }
    );
    activeAnims.push(oAnim);

    letters.forEach((l, idx) => {
      const delay = Math.round((120 + idx * 95) * scaleFactor);
      timers.push(
        setTimeout(() => {
          if (cancelled) return;
          l.classList.add("oba-pop");
          const chAnim = l.animate(
            [
              { opacity: 0, clipPath: "inset(0 100% 0 0)", transform: "translateX(-6px)" },
              { opacity: 1, clipPath: "inset(0 0% 0 0)", transform: "translateX(0px)" },
            ],
            { duration: Math.round(260 * scaleFactor), easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "forwards" }
          );
          activeAnims.push(chAnim);
          if (sparksLayer && rootRect.width > 0) {
            const lr = l.getBoundingClientRect();
            spawnSpark(sparksLayer, lr.left + lr.width * 0.5 - rootRect.left, lr.top + lr.height * 0.5 - rootRect.top, idx);
          }
        }, delay)
      );
    });

    timers.push(
      setTimeout(() => {
        if (cancelled) return;
        triggerImpactAndBridge(root, oEl, secondO, bridgeEl);
        finish();
      }, duration)
    );

    return {
      durationMs: duration + 250,
      cancel: () => {
        cancelled = true;
        cleanupState();
      },
    };
  }

  if (style === "slingshot-orbit") {
    const duration = Math.round(1750 * scaleFactor);
    const startX = Math.max(viewW - nr.left + nr.width * 1.1, 420);
    const frames = [];
    for (let i = 0; i <= 60; i++) {
      const t = i / 60;
      const p = 1 - Math.pow(1 - t, 2.4);
      const x = startX * (1 - p) - Math.sin(p * Math.PI) * 56;
      const y = -Math.sin(p * Math.PI * 1.15) * Math.max(46, nr.height * 1.1) * (1 - t);
      const rot = -720 * p;
      const sc = 0.65 + 0.35 * p;
      frames.push({
        transform: `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) rotate(${rot.toFixed(1)}deg) scale(${sc.toFixed(3)})`,
        offset: t,
      });
    }
    activeAnims.push(oEl.animate(frames, { duration, easing: "linear", fill: "backwards" }));

    letters.forEach((l, idx) => {
      const delay = Math.round((duration * 0.28 + idx * 85 * scaleFactor));
      timers.push(
        setTimeout(() => {
          if (cancelled) return;
          l.classList.add("oba-pop");
          const orbIn = l.animate(
            [
              { opacity: 0, transform: "translate(22px, -18px) rotate(-18deg) scale(0.55)" },
              { opacity: 1, transform: "translate(0px, 0px) rotate(0deg) scale(1)" },
            ],
            { duration: Math.round(420 * scaleFactor), easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "forwards" }
          );
          activeAnims.push(orbIn);
        }, delay)
      );
    });

    timers.push(
      setTimeout(() => {
        if (cancelled) return;
        triggerImpactAndBridge(root, oEl, secondO, bridgeEl);
        activeAnims.push(
          oEl.animate(
            [
              { transform: "scale(1.16, 0.84)" },
              { transform: "scale(0.95, 1.05)" },
              { transform: "none" },
            ],
            { duration: Math.round(480 * scaleFactor), easing: "cubic-bezier(0.16, 1, 0.3, 1)" }
          )
        );
        finish();
      }, duration)
    );

    return {
      durationMs: duration + Math.round(520 * scaleFactor),
      cancel: () => {
        cancelled = true;
        cleanupState();
      },
    };
  }

  if (style === "magnetic-pendulum") {
    const duration = Math.round(1500 * scaleFactor);
    root.classList.add("oba-scan-mode");
    activeAnims.push(
      oEl.animate(
        [
          { transform: "translateX(-48px) rotate(-55deg) scale(0.8)", opacity: 0 },
          { transform: "translateX(14px) rotate(22deg) scale(1.08)", opacity: 1, offset: 0.48 },
          { transform: "translateX(-6px) rotate(-9deg) scale(0.97)", opacity: 1, offset: 0.74 },
          { transform: "translateX(0px) rotate(0deg) scale(1)", opacity: 1 },
        ],
        { duration: Math.round(duration * 0.75), easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "backwards" }
      )
    );

    letters.forEach((l, idx) => {
      const delay = Math.round(90 * idx * scaleFactor);
      timers.push(
        setTimeout(() => {
          if (cancelled) return;
          l.classList.add("oba-pop");
          activeAnims.push(
            l.animate(
              [
                { opacity: 0, transform: "translateY(-26px) rotate(-26deg)", transformOrigin: "50% -20px" },
                { opacity: 1, transform: "translateY(4px) rotate(14deg)", offset: 0.45 },
                { opacity: 1, transform: "translateY(-1px) rotate(-6deg)", offset: 0.75 },
                { opacity: 1, transform: "none" },
              ],
              { duration: Math.round(680 * scaleFactor), easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "forwards" }
            )
          );
        }, delay)
      );
    });

    timers.push(
      setTimeout(() => {
        if (cancelled) return;
        triggerImpactAndBridge(root, oEl, secondO, bridgeEl);
        finish();
      }, duration)
    );

    return {
      durationMs: duration + 240,
      cancel: () => {
        cancelled = true;
        cleanupState();
      },
    };
  }

  if (style === "type-decrypt") {
    const duration = Math.round(1380 * scaleFactor);
    root.classList.add("oba-scan-mode");
    activeAnims.push(
      oEl.animate(
        [
          { opacity: 0, transform: "perspective(500px) translateZ(120px) rotateY(-120deg)", filter: "blur(5px)" },
          { opacity: 1, transform: "perspective(500px) translateZ(0px) rotateY(0deg)", filter: "blur(0px)" },
        ],
        { duration: Math.round(640 * scaleFactor), easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "backwards" }
      )
    );

    letters.forEach((l, idx) => {
      const delay = Math.round((70 + idx * 80) * scaleFactor);
      timers.push(
        setTimeout(() => {
          if (cancelled) return;
          l.classList.add("oba-pop");
          activeAnims.push(
            l.animate(
              [
                { opacity: 0, transform: "perspective(400px) translateZ(90px) rotateX(65deg)", filter: "blur(4px)" },
                { opacity: 1, transform: "perspective(400px) translateZ(0px) rotateX(0deg)", filter: "blur(0px)" },
              ],
              { duration: Math.round(420 * scaleFactor), easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "forwards" }
            )
          );
        }, delay)
      );
    });

    timers.push(
      setTimeout(() => {
        if (cancelled) return;
        triggerImpactAndBridge(root, oEl, secondO, bridgeEl);
        finish();
      }, duration)
    );

    return {
      durationMs: duration + 220,
      cancel: () => {
        cancelled = true;
        cleanupState();
      },
    };
  }

  if (style === "supernova-coalesce") {
    const duration = Math.round(1620 * scaleFactor);
    root.classList.add("oba-scan-mode");
    activeAnims.push(
      oEl.animate(
        [
          { opacity: 0, transform: "scale(2.4) rotate(180deg)", filter: "blur(8px)" },
          { opacity: 1, transform: "scale(0.88) rotate(-14deg)", filter: "blur(0px)", offset: 0.72 },
          { opacity: 1, transform: "scale(1) rotate(0deg)", filter: "blur(0px)" },
        ],
        { duration: Math.round(920 * scaleFactor), easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "backwards" }
      )
    );

    letters.forEach((l, idx) => {
      const ang = (idx / Math.max(1, letters.length)) * Math.PI * 2 + 0.6;
      const sx = Math.cos(ang) * 140;
      const sy = Math.sin(ang) * 90;
      timers.push(
        setTimeout(() => {
          if (cancelled) return;
          l.classList.add("oba-pop");
          activeAnims.push(
            l.animate(
              [
                { opacity: 0, transform: `translate(${sx.toFixed(1)}px, ${sy.toFixed(1)}px) scale(0.3) rotate(${(idx * 45).toFixed(0)}deg)` },
                { opacity: 1, transform: "translate(0px, 0px) scale(1.06) rotate(0deg)", offset: 0.8 },
                { opacity: 1, transform: "none" },
              ],
              { duration: Math.round(760 * scaleFactor), easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "forwards" }
            )
          );
          if (sparksLayer && rootRect.width > 0) {
            const lr = l.getBoundingClientRect();
            spawnSpark(sparksLayer, lr.left + lr.width * 0.5 - rootRect.left, lr.top + lr.height * 0.5 - rootRect.top, idx + 3);
          }
        }, Math.round(idx * 55 * scaleFactor))
      );
    });

    timers.push(
      setTimeout(() => {
        if (cancelled) return;
        triggerImpactAndBridge(root, oEl, secondO, bridgeEl);
        finish();
      }, duration)
    );

    return {
      durationMs: duration + 260,
      cancel: () => {
        cancelled = true;
        cleanupState();
      },
    };
  }

  // Default: "orbital-roll" (elevated near.html rolling physics + sparks + squash-stretch + synaptic bridge)
  const duration = Math.round(1950 * scaleFactor);
  const ease = (t) => 1 - Math.pow(1 - t, 2.2);
  const invEase = (p) => 1 - Math.pow(1 - Math.min(1, Math.max(0, p)), 1 / 2.2);

  const startX = Math.max(viewW - nr.left + nr.width * 1.4, 460);
  const radius = Math.max(18, nr.height * 0.44);
  const turns = Math.max(2, Math.round(startX / (2 * Math.PI * radius)));
  const frames = [];

  for (let i = 0; i <= 64; i++) {
    const t = i / 64;
    const p = ease(t);
    const x = startX * (1 - p);
    const hop = Math.abs(Math.sin(p * turns * Math.PI)) * nr.height * 0.08 * (1 - p);
    const rot = -turns * 360 * p;
    frames.push({
      transform: `translate(${x.toFixed(1)}px, ${(-hop).toFixed(1)}px) rotate(${rot.toFixed(1)}deg)`,
      offset: t,
    });
  }

  activeAnims.push(oEl.animate(frames, { duration, easing: "linear", fill: "backwards" }));

  // Drop each glyph at the exact instant the rolling orbital O crosses its center
  letters.forEach((l) => {
    const r = l.getBoundingClientRect();
    const d = r.left + r.width / 2 - oCenter;
    const p = Math.min(1, Math.max(0, 1 - d / startX));
    const triggerAt = invEase(p) * duration + 30;
    timers.push(
      setTimeout(() => {
        if (cancelled) return;
        l.classList.add("oba-pop");
      }, triggerAt)
    );
  });

  // Trail sparks along the rolling contact floor
  if (sparksLayer && rootRect.width > 0) {
    for (let s = 0; s < 10; s++) {
      const pSpark = 0.15 + s * 0.085;
      const tSpark = invEase(pSpark) * duration;
      timers.push(
        setTimeout(() => {
          if (cancelled) return;
          const xRel = oCenter - rootRect.left + startX * (1 - pSpark);
          if (xRel >= -40 && xRel <= rootRect.width + 180) {
            spawnSpark(sparksLayer, Math.max(0, Math.min(rootRect.width + 60, xRel)), rootRect.height * 0.78, s);
          }
        }, tSpark)
      );
    }
  }

  timers.push(
    setTimeout(() => {
      if (cancelled) return;
      triggerImpactAndBridge(root, oEl, secondO, bridgeEl);
      activeAnims.push(
        oEl.animate(
          [
            { transform: "scale(1.22, 0.78)" },
            { transform: "scale(0.92, 1.08)" },
            { transform: "scale(1.03, 0.97)" },
            { transform: "none" },
          ],
          { duration: Math.round(620 * scaleFactor), easing: "cubic-bezier(0.16, 1, 0.3, 1)" }
        )
      );
      finish();
    }, duration)
  );

  return {
    durationMs: duration + Math.round(680 * scaleFactor),
    cancel: () => {
      cancelled = true;
      cleanupState();
    },
  };
}

if (typeof window !== "undefined") {
  window.OrosBrand = {
    run: runOrosBrand,
    createMarkup: createOrosBrandMarkup,
    styles: BRAND_KINETIC_STYLES,
  };
}
