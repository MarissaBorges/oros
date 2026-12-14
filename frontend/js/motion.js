/* O.R.O.S. Vanilla Motion Engine (Coreografia de Transição, 6 Entradas, Física 3D, Sidebar Glide, Aura & Flip Clock) */

const EASE_OUT_EXPO = "cubic-bezier(0.16, 1, 0.3, 1)";
const EASE_OUT_QUINT = "cubic-bezier(0.22, 1, 0.36, 1)";
const EASE_IN_FAST = "cubic-bezier(0.3, 0, 1, 1)";
const EASE_IN_EXIT = "cubic-bezier(0.32, 0, 0.67, 0)";

export const VIEW_ENTRANCE_STYLES = [
  { id: "orbital-wave", name: "Onda Orbital", desc: "Cascata diagonal suave com desfoque ótico inicial." },
  { id: "rise", name: "Elevação Limpa", desc: "Subida fluida padrão estilo Linear/Artemis." },
  { id: "zoom", name: "Zoom Focal", desc: "Escala decisiva partindo de 92% até o plano focal." },
  { id: "flip-3d", name: "Dobra 3D", desc: "Perspectiva cartesiana desdobrando no eixo horizontal." },
  { id: "slide-alt", name: "Deslize Alternado", desc: "Blocos pares e ímpares convergem das laterais." },
  { id: "blur-focus", name: "Foco Óptico", desc: "Aterrissagem com ajuste de lente e nitidez progressiva." },
  { id: "elastic-cascade", name: "Cascata Fluida", desc: "Aterrissagem escalonada com leve amortecimento cinético." },
  { id: "curtain-reveal", name: "Revelação Cortina", desc: "Recorte ótico diagonal revelando cada painel de cima a baixo." },
  { id: "none", name: "Instantâneo", desc: "Troca direta sem coreografia de entrada." },
];

export const CARD_HOVER_MODES = [
  { id: "tilt-3d", name: "Inclinação 3D + Luz", desc: "Perspectiva tátil suave com brilho radial no ponteiro." },
  { id: "holo-glare", name: "Brilho Holográfico", desc: "Reflexo especular direcional sem inclinar o card." },
  { id: "aurora-border", name: "Borda Aurora", desc: "Anel luminoso animado ao redor da borda em foco." },
  { id: "magnetic-float", name: "Flutuação Magnética", desc: "O painel acompanha sutilmente o vetor do ponteiro." },
  { id: "lift", name: "Elevação Sutil", desc: "Levitamento limpo de 3px ao passar o mouse." },
  { id: "glow", name: "Aura de Borda", desc: "Realce luminoso na borda com sombra primária." },
  { id: "none", name: "Estático", desc: "Apenas destaque discreto de borda." },
];

export const THEME_TRANSITION_MODES = [
  { id: "radial-wave", name: "Onda Radial", desc: "O novo tema se expande em círculo a partir do ponto do clique." },
  { id: "orbital-iris", name: "Íris Orbital", desc: "Abertura concêntrica a partir do centro exato da interface." },
  { id: "curtain-wipe", name: "Varredura Horizontal", desc: "Cortina luminosa varre a tela da esquerda para a direita." },
  { id: "shutter-split", name: "Fenda Óptica", desc: "Abertura de obturador central em duas abas simétricas." },
  { id: "prism-blur", name: "Prisma Suave", desc: "Dissolução fluida com transição de brilho entre tokens." },
  { id: "smooth-fade", name: "Fade Clássico", desc: "Transição limpa e discreta de cores entre superfícies." },
];

export const CURSOR_FX_MODES = [
  { id: "aura", name: "Aura Ambiental", desc: "Halo de luz suave seguindo o cursor com inércia orgânica." },
  { id: "comet-sparks", name: "Trilha Estelar", desc: "Partículas luminosas que cintilam atrás do movimento do ponteiro." },
  { id: "tactical-reticle", name: "Retículo Tático", desc: "Mira HUD que se ajusta automaticamente sobre botões e painéis." },
  { id: "none", name: "Padrão do Sistema", desc: "Sem camada visual adicional no ponteiro." },
];

export const AMBIENT_FX_MODES = [
  { id: "none", name: "Superfície Limpa", desc: "Nenhuma sobreposição atmosférica na janela." },
  { id: "vignette-cinema", name: "Vinheta Cinematográfica", desc: "Profundidade radial sutil nas bordas da interface." },
  { id: "holo-grid", name: "Malha Holográfica", desc: "Grade micro-tática translúcida de telemetria orbital." },
  { id: "breathing-border", name: "Moldura Viva", desc: "Borda luminosa respirando na cor do estado cognitivo atual." },
];

export const KINETIC_PRESETS = [
  {
    id: "jarvis-holodeck",
    name: "JARVIS Holodeck",
    tag: "SIGNATURE",
    desc: "Rolagem orbital, Halo JARVIS na imersão, onda radial e retículo tático.",
    patch: {
      brandKineticStyle: "orbital-roll",
      immersionFx: "holodeck-halo",
      bgMode: "orbital-blueprint",
      themeTransition: "radial-wave",
      viewEntrance: "orbital-wave",
      cardHoverFx: "tilt-3d",
      cursorFx: "tactical-reticle",
      ambientFx: "breathing-border",
      ambientCursorAura: true,
      animSpeed: 1.0,
    },
  },
  {
    id: "cyber-quantum",
    name: "Cyber Quantum",
    tag: "LASER",
    desc: "Varredura quântica, arcos sinápticos, tesseract 4D e trilha estelar.",
    patch: {
      brandKineticStyle: "quantum-assemble",
      immersionFx: "synaptic-lightning",
      bgMode: "hypercube-4d",
      themeTransition: "shutter-split",
      viewEntrance: "curtain-reveal",
      cardHoverFx: "aurora-border",
      cursorFx: "comet-sparks",
      ambientFx: "holo-grid",
      ambientCursorAura: true,
      animSpeed: 1.15,
    },
  },
  {
    id: "biolum-alive",
    name: "Organismo Biolum",
    tag: "ORGÂNICO",
    desc: "Coalescência supernova, poço gravitacional, ferrofluido e flutuação magnética.",
    patch: {
      brandKineticStyle: "supernova-coalesce",
      immersionFx: "gravity-well",
      bgMode: "ferrofluid",
      themeTransition: "orbital-iris",
      viewEntrance: "elastic-cascade",
      cardHoverFx: "magnetic-float",
      cursorFx: "aura",
      ambientFx: "vignette-cinema",
      ambientCursorAura: true,
      animSpeed: 0.95,
    },
  },
  {
    id: "precision-minimal",
    name: "Precisão Minimal",
    tag: "SERENO",
    desc: "Pêndulo magnético, respiração zen, relevo topográfico e fade limpo.",
    patch: {
      brandKineticStyle: "magnetic-pendulum",
      immersionFx: "zen-breath",
      bgMode: "topography",
      themeTransition: "smooth-fade",
      viewEntrance: "rise",
      cardHoverFx: "lift",
      cursorFx: "none",
      ambientFx: "none",
      ambientCursorAura: false,
      animSpeed: 1.2,
    },
  },
];

export const BLUR_TARGET_MODES = [
  { id: "all", name: "Todos os Elementos", desc: "Barra lateral, header, docks, modais e todos os painéis/cards." },
  { id: "chrome", name: "Barra, Header & Modais", desc: "Desfoque na navegação fixa, paleta e notificações; cards limpos." },
  { id: "panels", name: "Só Painéis & Cards", desc: "Desfoque nos cartões e módulos de conteúdo." },
  { id: "off", name: "Sem Desfoque", desc: "Desativa o desfoque de fundo em todas as superfícies." },
];

export const GLOW_STYLE_MODES = [
  { id: "dual", name: "Dual-Tone", desc: "Aura combinando a cor primária e a secundária nas bordas." },
  { id: "accent", name: "Cor Primária", desc: "Brilho focado na cor primária do tema ou cor personalizada." },
  { id: "ambient", name: "Halo Suave", desc: "Difusão ampla e etérea estilo vidro espacial." },
  { id: "neon", name: "Neon Intenso", desc: "Contorno luminoso interno + halo externo acentuado." },
  { id: "off", name: "Sem Glow", desc: "Remove o brilho luminoso dos elementos do sistema." },
];

export const OPTICS_PRESETS = [
  {
    id: "vision-glass",
    name: "Vidro Espacial",
    tag: "FROSTED",
    desc: "Desfoque intenso (22px), transparência fluida e halo suave.",
    patch: { surfaceBlur: 22, surfaceOpacity: 62, surfaceSaturate: 175, blurTargets: "all", glowIntensity: 45, glowStyle: "ambient" },
  },
  {
    id: "neon-holo",
    name: "Holo Neon",
    tag: "VÍVIDO",
    desc: "Vidro saturado com contorno e bloom neon intenso em todo o sistema.",
    patch: { surfaceBlur: 14, surfaceOpacity: 70, surfaceSaturate: 165, blurTargets: "all", glowIntensity: 90, glowStyle: "neon" },
  },
  {
    id: "aerospace-hud",
    name: "HUD Aeroespacial",
    tag: "PADRÃO",
    desc: "Equilíbrio telemétrico com desfoque 14px e glow dual-tone.",
    patch: { surfaceBlur: 14, surfaceOpacity: 78, surfaceSaturate: 145, blurTargets: "all", glowIntensity: 55, glowStyle: "dual" },
  },
  {
    id: "deep-smoke",
    name: "Fumê Profundo",
    tag: "DENSO",
    desc: "Vidro denso 30px de alto contraste com brilho discreto.",
    patch: { surfaceBlur: 30, surfaceOpacity: 54, surfaceSaturate: 130, blurTargets: "all", glowIntensity: 32, glowStyle: "accent" },
  },
  {
    id: "chrome-glass",
    name: "Vidro na Moldura",
    tag: "HÍBRIDO",
    desc: "Blur apenas na barra lateral, header e popovers mantendo cards nítidos.",
    patch: { surfaceBlur: 16, surfaceOpacity: 76, surfaceSaturate: 150, blurTargets: "chrome", glowIntensity: 40, glowStyle: "accent" },
  },
  {
    id: "solid-clean",
    name: "Sólido Técnico",
    tag: "PURO",
    desc: "Zero transparência, zero desfoque e zero glow para nitidez máxima.",
    patch: { surfaceBlur: 0, surfaceOpacity: 100, surfaceSaturate: 100, blurTargets: "off", glowIntensity: 0, glowStyle: "off" },
  },
];

let cachedOsReducedMotion = false;
if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
  const mql = window.matchMedia("(prefers-reduced-motion: reduce)");
  cachedOsReducedMotion = Boolean(mql.matches);
  const onMqlChange = (e) => {
    cachedOsReducedMotion = Boolean(e.matches);
  };
  if (typeof mql.addEventListener === "function") mql.addEventListener("change", onMqlChange);
  else if (typeof mql.addListener === "function") mql.addListener(onMqlChange);
}

export function isMotionDisabled(store) {
  const animLevel = store?.state?.prefs?.animLevel || "normal";
  const manualReduced = Boolean(store?.state?.prefs?.reducedMotion);
  return animLevel === "off" || manualReduced || cachedOsReducedMotion;
}

export function getSpeedFactor(store) {
  const lvl = store?.state?.prefs?.animLevel || "normal";
  const userSpd = Math.max(0.5, Math.min(2.0, Number(store?.state?.prefs?.animSpeed || 1)));
  const lvlMul = lvl === "subtle" ? 0.72 : lvl === "vivid" ? 1.25 : 1.0;
  return userSpd * lvlMul;
}

function durationScale(store) {
  return 1 / Math.max(0.45, getSpeedFactor(store));
}

function keyframesForEntrance(mode, idx) {
  switch (mode) {
    case "rise":
      return [
        { opacity: 0, transform: "translateY(14px)" },
        { opacity: 1, transform: "translateY(0px)" },
      ];
    case "zoom":
      return [
        { opacity: 0, transform: "scale(0.92)" },
        { opacity: 1, transform: "scale(1)" },
      ];
    case "flip-3d":
      return [
        { opacity: 0, transform: "perspective(900px) rotateX(-34deg) translateY(12px)" },
        { opacity: 1, transform: "perspective(900px) rotateX(0deg) translateY(0px)" },
      ];
    case "slide-alt": {
      const dir = idx % 2 === 1 ? 34 : -34;
      return [
        { opacity: 0, transform: `translateX(${dir}px)` },
        { opacity: 1, transform: "translateX(0px)" },
      ];
    }
    case "blur-focus":
      return [
        { opacity: 0, filter: "blur(10px)", transform: "scale(1.03)" },
        { opacity: 1, filter: "blur(0px)", transform: "scale(1)" },
      ];
    case "elastic-cascade":
      return [
        { opacity: 0, transform: "translateY(20px) scale(0.94)" },
        { opacity: 1, transform: "translateY(-2px) scale(1.012)", offset: 0.72 },
        { opacity: 1, transform: "translateY(0px) scale(1)" },
      ];
    case "curtain-reveal":
      return [
        { opacity: 0.15, clipPath: "inset(0 0 100% 0)", transform: "translateY(8px)" },
        { opacity: 1, clipPath: "inset(0 0 0% 0)", transform: "translateY(0px)" },
      ];
    case "orbital-wave":
    default:
      return [
        { opacity: 0, transform: "translateY(16px) translateX(-8px) scale(0.975)", filter: "blur(3px)" },
        { opacity: 1, transform: "translateY(0px) translateX(0px) scale(1)", filter: "blur(0px)" },
      ];
  }
}

/**
 * Transição coreografada entre módulos:
 * saída suave -> troca de DOM/cleanup -> entrada + stagger escalonado + meter bar growth.
 */
export function transitionView(container, swapFn, store, options = {}) {
  if (!container) return;
  const disabled = isMotionDisabled(store);
  const direction = options?.direction === -1 ? -1 : 1;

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
    animateViewEntrance(container, inDur, scale, store, direction);
    return;
  }

  const outAnim = container.animate(
    [
      { opacity: 1, transform: "translateY(0px) scale(1)" },
      { opacity: 0, transform: `translateY(${direction * -8}px) scale(0.992)` },
    ],
    { duration: outDur, easing: EASE_IN_EXIT, fill: "forwards" }
  );

  outAnim.onfinish = () => {
    outAnim.cancel();
    swapFn();
    animateViewEntrance(container, inDur, scale, store, direction);
  };
}

let activeScrollObserver = null;

export function animateViewEntrance(container, inDur = 250, scale = 1, store = null, direction = 1) {
  if (!container || typeof container.animate !== "function") return;
  if (store && isMotionDisabled(store)) return;

  const mode = store?.state?.prefs?.viewEntrance || "orbital-wave";
  if (mode === "none") return;

  const s = store ? durationScale(store) : scale;
  const dir = direction === -1 ? -1 : 1;

  container.animate(
    [
      { opacity: 0, transform: `translateY(${dir * 10}px) scale(0.994)` },
      { opacity: 1, transform: "translateY(0px) scale(1)" },
    ],
    { duration: Math.round(inDur), easing: EASE_OUT_EXPO }
  );

  const targets = Array.from(
    container.querySelectorAll(
      ".panel, .oros-auto-card, .oros-auto-section, .oros-auto-kpi-card, .kpi-tile, .studio-card, .spector-company-card, .terminal-shell, .chat-stage, .vault-explorer, .vault-stage, .immersion-core-frame, .kanban-col"
    )
  );

  const animateCard = (el, idx) => {
    const delay = Math.min(220, idx * Math.round(32 * s));
    const anim = el.animate(keyframesForEntrance(mode, idx), {
      duration: Math.round(310 * s),
      delay,
      easing: EASE_OUT_EXPO,
      fill: "backwards",
    });
    anim.onfinish = () => {
      el.style.transform = "";
      el.style.filter = "";
    };
  };

  if (activeScrollObserver) {
    activeScrollObserver.disconnect();
    activeScrollObserver = null;
  }

  const immediate = targets.slice(0, 8);
  const deferred = targets.slice(8);

  immediate.forEach((el, idx) => animateCard(el, idx));

  if (deferred.length && typeof IntersectionObserver === "function") {
    activeScrollObserver = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          activeScrollObserver?.unobserve(entry.target);
          animateCard(entry.target, 1);
        });
      },
      { threshold: 0.08 }
    );
    deferred.forEach((el) => activeScrollObserver.observe(el));
  } else {
    deferred.forEach((el, idx) => animateCard(el, idx + 8));
  }

  // Animate progress meter bars cleanly on entrance
  container.querySelectorAll(".meter-fill, .spector-bar-fill").forEach((bar, idx) => {
    bar.style.transformOrigin = "left center";
    bar.animate(
      [
        { transform: "scaleX(0)" },
        { transform: "scaleX(1)" },
      ],
      {
        duration: Math.round(480 * s),
        delay: Math.min(180, idx * 35),
        easing: EASE_OUT_EXPO,
        fill: "backwards",
      }
    );
  });
}

export function captureFlipRects(container, selector) {
  const rects = new Map();
  if (!container) return rects;
  Array.from(container.querySelectorAll(selector)).forEach((el, idx) => {
    const key = el.getAttribute("data-flip-id") || el.getAttribute("data-auto-id") || el.id || String(idx);
    rects.set(key, el.getBoundingClientRect());
  });
  return rects;
}

export function playFlip(container, selector, firstRects, store, { duration = 310 } = {}) {
  if (!container || !firstRects || !firstRects.size || isMotionDisabled(store)) return;
  const s = durationScale(store);
  const dur = Math.round(duration * s);

  Array.from(container.querySelectorAll(selector)).forEach((el, idx) => {
    if (typeof el.animate !== "function") return;
    const key = el.getAttribute("data-flip-id") || el.getAttribute("data-auto-id") || el.id || String(idx);
    const first = firstRects.get(key);
    if (!first) return;
    const last = el.getBoundingClientRect();
    if (!last.width || !last.height) return;

    const dx = first.left - last.left;
    const dy = first.top - last.top;
    const sx = first.width / last.width;
    const sy = first.height / last.height;
    if (Math.abs(dx) < 0.5 && Math.abs(dy) < 0.5 && Math.abs(1 - sx) < 0.005 && Math.abs(1 - sy) < 0.005) {
      return;
    }

    el.style.transformOrigin = "top left";
    const anim = el.animate(
      [
        { transform: `translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0) scale(${sx.toFixed(4)}, ${sy.toFixed(4)})` },
        { transform: "translate3d(0px, 0px, 0) scale(1, 1)" },
      ],
      { duration: dur, easing: EASE_OUT_EXPO }
    );
    anim.onfinish = () => {
      el.style.transformOrigin = "";
    };
  });
}

export function animateDrawerEnter(drawerEl, store, { side = "right" } = {}) {
  if (!drawerEl || isMotionDisabled(store) || typeof drawerEl.animate !== "function") return;
  const s = durationScale(store);
  const offset = side === "left" ? -28 : 28;
  const clipStart = side === "left" ? "inset(0 12% 0 0 round 12px)" : "inset(0 0 0 12% round 12px)";

  drawerEl.animate(
    [
      { opacity: 0, transform: `translate3d(${offset}px, 0, 0) scale(0.985)`, clipPath: clipStart },
      { opacity: 1, transform: "translate3d(0px, 0, 0) scale(1)", clipPath: "inset(0 0 0 0 round 12px)" },
    ],
    { duration: Math.round(310 * s), easing: EASE_OUT_EXPO }
  );

  const children = Array.from(drawerEl.querySelectorAll(".oros-auto-section, .oros-auto-drawer-body > *")).slice(0, 5);
  children.forEach((child, idx) => {
    if (typeof child.animate !== "function") return;
    child.animate(
      [
        { opacity: 0, transform: `translate3d(${side === "left" ? -10 : 10}px, 4px, 0)` },
        { opacity: 1, transform: "translate3d(0px, 0px, 0)" },
      ],
      {
        duration: Math.round(230 * s),
        delay: 40 + idx * Math.round(28 * s),
        easing: EASE_OUT_EXPO,
        fill: "backwards",
      }
    );
  });
}

export function animateDrawerExit(drawerEl, store, onDone, { side = "right" } = {}) {
  if (!drawerEl || isMotionDisabled(store) || typeof drawerEl.animate !== "function") {
    onDone?.();
    return;
  }
  const s = durationScale(store);
  const offset = side === "left" ? -22 : 22;
  const anim = drawerEl.animate(
    [
      { opacity: 1, transform: "translate3d(0px, 0, 0) scale(1)" },
      { opacity: 0, transform: `translate3d(${offset}px, 0, 0) scale(0.985)` },
    ],
    { duration: Math.round(190 * s), easing: EASE_IN_EXIT, fill: "forwards" }
  );
  anim.onfinish = () => onDone?.();
}

export function animateStagger(container, selector, store, { stepMs = 26, maxItems = 10, duration = 250, y = 10 } = {}) {
  if (!container || isMotionDisabled(store)) return;
  const s = durationScale(store);
  const items = Array.from(container.querySelectorAll(selector)).slice(0, maxItems);
  items.forEach((el, idx) => {
    if (typeof el.animate !== "function") return;
    el.animate(
      [
        { opacity: 0, transform: `translate3d(0px, ${y}px, 0)` },
        { opacity: 1, transform: "translate3d(0px, 0px, 0)" },
      ],
      {
        duration: Math.round(duration * s),
        delay: idx * Math.round(stepMs * s),
        easing: EASE_OUT_EXPO,
        fill: "backwards",
      }
    );
  });
}

export function animateInlineReveal(el, store, { y = 8, duration = 220 } = {}) {
  if (!el || isMotionDisabled(store) || typeof el.animate !== "function") return;
  const s = durationScale(store);
  el.animate(
    [
      { opacity: 0, transform: `translate3d(0px, ${y}px, 0)` },
      { opacity: 1, transform: "translate3d(0px, 0px, 0)" },
    ],
    { duration: Math.round(duration * s), easing: EASE_OUT_EXPO }
  );
}

export function animateDrillTransition(container, { direction = "in", originRect = null, swapFn, store } = {}) {
  if (!container) return;
  if (isMotionDisabled(store) || typeof container.animate !== "function") {
    swapFn?.();
    return;
  }
  const s = durationScale(store);
  const isIn = direction !== "out";
  const outDur = Math.round((isIn ? 140 : 145) * s);

  const outAnim = container.animate(
    [
      { opacity: 1, transform: "scale(1) translate3d(0, 0, 0)" },
      { opacity: 0, transform: isIn ? "scale(0.978) translate3d(0, 6px, 0)" : "scale(0.976) translate3d(0, 10px, 0)" },
    ],
    { duration: outDur, easing: EASE_IN_EXIT, fill: "forwards" }
  );

  outAnim.onfinish = () => {
    outAnim.cancel();
    swapFn?.();

    if (isIn) {
      const topbar = container.querySelector(".oros-auto-topbar");
      if (topbar && typeof topbar.animate === "function") {
        topbar.animate(
          [
            { opacity: 0, transform: "translate3d(0, -10px, 0)" },
            { opacity: 1, transform: "translate3d(0, 0, 0)" },
          ],
          { duration: Math.round(230 * s), easing: EASE_OUT_EXPO }
        );
      }

      const mainEl = container.querySelector(".oros-auto-workspace-main") || container.firstElementChild;
      if (mainEl && typeof mainEl.animate === "function") {
        if (originRect) {
          const hostRect = container.getBoundingClientRect();
          if (hostRect.width > 0 && hostRect.height > 0) {
            const ox = Math.max(20, Math.min(80, ((originRect.left + originRect.width / 2 - hostRect.left) / hostRect.width) * 100));
            const oy = Math.max(20, Math.min(80, ((originRect.top + originRect.height / 2 - hostRect.top) / hostRect.height) * 100));
            mainEl.style.transformOrigin = `${ox.toFixed(1)}% ${oy.toFixed(1)}%`;
          }
        }
        const mainAnim = mainEl.animate(
          [
            { opacity: 0, transform: "scale(0.965) translate3d(0, 14px, 0)", filter: "blur(4px)" },
            { opacity: 1, transform: "scale(1) translate3d(0, 0, 0)", filter: "blur(0px)" },
          ],
          { duration: Math.round(330 * s), easing: EASE_OUT_EXPO }
        );
        mainAnim.onfinish = () => {
          mainEl.style.transformOrigin = "";
          mainEl.style.filter = "";
        };
      }
      animateStagger(container, ".oros-auto-section, .oros-auto-kpi-card", store, { stepMs: 30, maxItems: 6, duration: 260 });
    } else {
      const grid = container.querySelector(".oros-auto-cards-grid") || container;
      if (typeof grid.animate === "function") {
        grid.animate(
          [
            { opacity: 0, transform: "scale(1.016)" },
            { opacity: 1, transform: "scale(1)" },
          ],
          { duration: Math.round(260 * s), easing: EASE_OUT_EXPO }
        );
      }
      animateStagger(container, ".oros-auto-card", store, { stepMs: 24, maxItems: 10, duration: 260 });
    }
  };
}

export function animateTabSwap(hostEl, { direction = 1, swapFn, store } = {}) {
  if (!hostEl) return;
  if (isMotionDisabled(store) || typeof hostEl.animate !== "function") {
    swapFn?.();
    return;
  }
  const s = durationScale(store);
  const dir = direction === -1 ? -1 : 1;

  const outAnim = hostEl.animate(
    [
      { opacity: 1, transform: "translate3d(0px, 0px, 0)" },
      { opacity: 0, transform: `translate3d(${dir * -12}px, 0px, 0)` },
    ],
    { duration: Math.round(110 * s), easing: EASE_IN_EXIT, fill: "forwards" }
  );

  outAnim.onfinish = () => {
    outAnim.cancel();
    swapFn?.();
    hostEl.animate(
      [
        { opacity: 0, transform: `translate3d(${dir * 18}px, 0px, 0)` },
        { opacity: 1, transform: "translate3d(0px, 0px, 0)" },
      ],
      { duration: Math.round(220 * s), easing: EASE_OUT_QUINT }
    );
  };
}

export function syncSlidingTabPill(navEl, activeBtnSelector, store) {
  if (!navEl) return;
  const activeBtn = navEl.querySelector(activeBtnSelector);
  let pill = navEl.querySelector(":scope > .oros-tab-glide-pill");
  if (!activeBtn) {
    if (pill) pill.style.opacity = "0";
    return;
  }
  if (!pill) {
    pill = document.createElement("span");
    pill.className = "oros-tab-glide-pill";
    pill.setAttribute("aria-hidden", "true");
    navEl.insertBefore(pill, navEl.firstChild);
  }
  if (isMotionDisabled(store)) {
    pill.style.transition = "none";
  } else {
    pill.style.transition = "";
  }
  pill.style.width = `${activeBtn.offsetWidth}px`;
  pill.style.height = `${activeBtn.offsetHeight}px`;
  pill.style.transform = `translate3d(${activeBtn.offsetLeft}px, ${activeBtn.offsetTop}px, 0)`;
  pill.style.opacity = "1";
}

export function animateElementPop(el, store) {
  if (!el || isMotionDisabled(store) || typeof el.animate !== "function") return;
  const s = durationScale(store);
  el.animate(
    [
      { opacity: 0, transform: "translateY(8px) scale(0.985)" },
      { opacity: 1, transform: "translateY(0px) scale(1)" },
    ],
    { duration: Math.round(220 * s), easing: EASE_OUT_EXPO }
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
      { opacity: 0, transform: "translateX(20px) scale(0.96)" },
    ],
    { duration: 170, easing: EASE_IN_FAST, fill: "forwards" }
  );
  anim.onfinish = () => onDone?.();
}

/**
 * Attaches radial pointer light (`--mx`, `--my`) plus optional 3D perspective tilt
 * and holographic glare to panels, studio cards, KPI tiles and welcome tiles.
 * Never hijacks interactive 3D core, canvas/graph stages, or focused form inputs.
 */
export function attachCardPhysics(rootEl, store) {
  if (!rootEl || typeof rootEl.addEventListener !== "function") return () => {};
  let activeCard = null;
  let activeRect = null;
  let activeBlocked = false;
  let moveRaf = null;
  let pendingClientX = 0;
  let pendingClientY = 0;
  let pendingTarget = null;

  const resetTilt = (card) => {
    if (!card) return;
    card.classList.remove("is-tilting", "is-magnetic");
    card.style.removeProperty("--rx");
    card.style.removeProperty("--ry");
    card.style.removeProperty("--tz");
    card.style.removeProperty("--tx");
    card.style.removeProperty("--ty");
  };

  const canPhysics = (card) => {
    const hoverMode = store?.state?.prefs?.cardHoverFx || "tilt-3d";
    if ((hoverMode !== "tilt-3d" && hoverMode !== "magnetic-float") || isMotionDisabled(store)) return false;
    if (card.classList.contains("no-tilt") || activeBlocked) return false;
    const activeTag = document.activeElement?.tagName;
    if ((activeTag === "INPUT" || activeTag === "TEXTAREA" || activeTag === "SELECT") && card.contains(document.activeElement)) {
      return false;
    }
    return hoverMode;
  };

  const invalidateRect = () => {
    activeRect = null;
  };

  const flushMove = () => {
    moveRaf = null;
    if (isMotionDisabled(store)) return;
    const card = pendingTarget?.closest?.(".panel, .studio-card, .kpi-tile, .welcome-stat-tile, .oros-auto-card");
    if (!card) {
      if (activeCard) {
        resetTilt(activeCard);
        activeCard = null;
        activeRect = null;
      }
      return;
    }
    if (activeCard !== card) {
      if (activeCard) resetTilt(activeCard);
      activeCard = card;
      activeRect = card.getBoundingClientRect();
      activeBlocked = Boolean(card.querySelector(".mini-core-frame, .immersion-core-frame, .canvas-board, .graph-stage"));
    } else if (!activeRect) {
      activeRect = card.getBoundingClientRect();
    }

    const rect = activeRect;
    if (!rect || !rect.width || !rect.height) return;
    const scale = Math.max(0.5, Number(store?.state?.prefs?.uiScale || 100) / 100);
    const pointerLightOn = store?.state?.prefs?.pointerLight !== false;

    if (pointerLightOn) {
      card.style.setProperty("--mx", `${((pendingClientX - rect.left) / scale).toFixed(0)}px`);
      card.style.setProperty("--my", `${((pendingClientY - rect.top) / scale).toFixed(0)}px`);
    }

    const physMode = canPhysics(card);
    if (physMode === "tilt-3d") {
      const nx = ((pendingClientX - rect.left) / rect.width - 0.5) * 2;
      const ny = ((pendingClientY - rect.top) / rect.height - 0.5) * 2;
      const maxDeg = card.classList.contains("studio-card") || card.classList.contains("kpi-tile") || card.classList.contains("welcome-stat-tile")
        ? 5.5
        : 3.2;
      const rx = (-ny * maxDeg).toFixed(2);
      const ry = (nx * maxDeg).toFixed(2);
      card.style.setProperty("--rx", `${rx}deg`);
      card.style.setProperty("--ry", `${ry}deg`);
      card.style.setProperty("--tz", "3px");
      card.classList.add("is-tilting");
      card.classList.remove("is-magnetic");
    } else if (physMode === "magnetic-float") {
      const nx = ((pendingClientX - rect.left) / rect.width - 0.5) * 2;
      const ny = ((pendingClientY - rect.top) / rect.height - 0.5) * 2;
      card.style.setProperty("--tx", `${(nx * 4).toFixed(1)}px`);
      card.style.setProperty("--ty", `${(ny * 4).toFixed(1)}px`);
      card.classList.add("is-magnetic");
      card.classList.remove("is-tilting");
    } else if (card.classList.contains("is-tilting") || card.classList.contains("is-magnetic")) {
      resetTilt(card);
    }
  };

  const onMove = (e) => {
    if (isMotionDisabled(store)) return;
    pendingClientX = e.clientX;
    pendingClientY = e.clientY;
    pendingTarget = e.target;
    if (!moveRaf) moveRaf = requestAnimationFrame(flushMove);
  };

  const onLeave = () => {
    if (moveRaf) {
      cancelAnimationFrame(moveRaf);
      moveRaf = null;
    }
    if (activeCard) {
      resetTilt(activeCard);
      activeCard = null;
      activeRect = null;
    }
  };

  rootEl.addEventListener("pointermove", onMove, { passive: true });
  rootEl.addEventListener("pointerleave", onLeave, { passive: true });
  window.addEventListener("scroll", invalidateRect, { capture: true, passive: true });
  window.addEventListener("resize", invalidateRect, { passive: true });
  return () => {
    if (moveRaf) cancelAnimationFrame(moveRaf);
    rootEl.removeEventListener("pointermove", onMove);
    rootEl.removeEventListener("pointerleave", onLeave);
    window.removeEventListener("scroll", invalidateRect, { capture: true });
    window.removeEventListener("resize", invalidateRect);
    if (activeCard) resetTilt(activeCard);
  };
}

export function attachSubtlePointerLight(rootEl, store) {
  return attachCardPhysics(rootEl, store);
}

/**
 * Multi-mode Cursor FX controller:
 * - "aura": soft radial cursor bloom with smooth inertia
 * - "comet-sparks": self-pausing Canvas 2D stardust ribbon
 * - "tactical-reticle": snapping HUD crosshair ring over interactive targets
 * - "none": disabled
 */
export function attachCursorFx({ auraEl = null, canvasEl = null, reticleEl = null, store = null } = {}) {
  if (typeof window === "undefined") return () => {};
  let tx = window.innerWidth * 0.5;
  let ty = window.innerHeight * 0.4;
  let cx = tx;
  let cy = ty;
  let rafId = null;
  let lastSpawnX = tx;
  let lastSpawnY = ty;
  const sparks = [];
  const ctx = canvasEl?.getContext?.("2d") || null;

  const getMode = () => {
    if (isMotionDisabled(store)) return "none";
    const m = store?.state?.prefs?.cursorFx || "aura";
    if (m === "aura" && store?.state?.prefs?.ambientCursorAura === false) return "none";
    return m;
  };

  let canvasSized = false;
  const resizeCanvas = () => {
    if (!canvasEl || !ctx) return;
    if (getMode() !== "comet-sparks") {
      if (canvasSized || canvasEl.width !== 0 || canvasEl.height !== 0) {
        canvasEl.width = 0;
        canvasEl.height = 0;
        canvasSized = false;
      }
      return;
    }
    const ratio = Math.min(window.devicePixelRatio || 1, 1.5);
    canvasEl.width = Math.floor((window.innerWidth || 1280) * ratio);
    canvasEl.height = Math.floor((window.innerHeight || 720) * ratio);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    canvasSized = true;
  };

  const readColors = () => {
    try {
      const cs = getComputedStyle(document.documentElement);
      return {
        accent: cs.getPropertyValue("--accent-hex").trim() || "#00f0ff",
        secondary: cs.getPropertyValue("--secondary-hex").trim() || "#0077ff",
      };
    } catch {
      return { accent: "#00f0ff", secondary: "#0077ff" };
    }
  };

  let cachedColors = readColors();
  const unsubColors = store?.subscribe?.((_st, topic) => {
    if (topic === "prefs" || topic === "reset") {
      cachedColors = readColors();
      resizeCanvas();
    }
  });

  const clearLayers = () => {
    auraEl?.classList.remove("on");
    reticleEl?.classList.remove("on", "snapped");
    if (ctx && canvasEl && canvasSized) ctx.clearRect(0, 0, window.innerWidth || 1280, window.innerHeight || 720);
  };

  const step = () => {
    rafId = null;
    const mode = getMode();
    if (mode === "none") {
      clearLayers();
      sparks.length = 0;
      return;
    }

    cx += (tx - cx) * 0.2;
    cy += (ty - cy) * 0.2;

    if (mode === "aura" && auraEl) {
      auraEl.style.transform = `translate3d(${(cx - 280).toFixed(1)}px, ${(cy - 280).toFixed(1)}px, 0)`;
    }

    if (mode === "tactical-reticle" && reticleEl) {
      reticleEl.style.transform = `translate3d(${cx.toFixed(1)}px, ${cy.toFixed(1)}px, 0)`;
    }

    if (mode === "comet-sparks" && ctx) {
      if (!canvasSized) resizeCanvas();
      const w = window.innerWidth || 1280;
      const h = window.innerHeight || 720;
      ctx.clearRect(0, 0, w, h);
      const { accent, secondary } = cachedColors;
      for (let i = sparks.length - 1; i >= 0; i--) {
        const sp = sparks[i];
        sp.x += sp.vx;
        sp.y += sp.vy;
        sp.life -= 0.036;
        if (sp.life <= 0) {
          sparks.splice(i, 1);
          continue;
        }
        ctx.fillStyle = sp.sec ? secondary : accent;
        ctx.globalAlpha = sp.life * 0.85;
        ctx.beginPath();
        ctx.arc(sp.x, sp.y, sp.r * sp.life, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    }

    const moving = Math.abs(tx - cx) > 0.5 || Math.abs(ty - cy) > 0.5;
    if (moving || sparks.length > 0) {
      rafId = requestAnimationFrame(step);
    }
  };

  const onMove = (e) => {
    const mode = getMode();
    if (mode === "none") {
      clearLayers();
      return;
    }
    tx = e.clientX;
    ty = e.clientY;

    if (mode === "aura") {
      auraEl?.classList.add("on");
      reticleEl?.classList.remove("on");
    } else if (mode === "tactical-reticle") {
      auraEl?.classList.remove("on");
      if (reticleEl) {
        reticleEl.classList.add("on");
        const interactive = e.target?.closest?.(".btn, .nav-item, .chip, .panel-selectable, a, button");
        reticleEl.classList.toggle("snapped", Boolean(interactive));
      }
    } else if (mode === "comet-sparks") {
      auraEl?.classList.remove("on");
      reticleEl?.classList.remove("on");
      if (Math.hypot(tx - lastSpawnX, ty - lastSpawnY) > 6 && sparks.length < 48) {
        lastSpawnX = tx;
        lastSpawnY = ty;
        for (let k = 0; k < 2; k++) {
          sparks.push({
            x: tx + (Math.random() - 0.5) * 6,
            y: ty + (Math.random() - 0.5) * 6,
            vx: (Math.random() - 0.5) * 1.4,
            vy: (Math.random() - 0.5) * 1.4 - 0.3,
            r: 1.8 + Math.random() * 2.2,
            life: 1.0,
            sec: Math.random() > 0.55,
          });
        }
      }
    }

    if (!rafId) rafId = requestAnimationFrame(step);
  };

  const onLeave = () => {
    clearLayers();
  };

  resizeCanvas();
  window.addEventListener("resize", resizeCanvas);
  window.addEventListener("pointermove", onMove, { passive: true });
  document.addEventListener("pointerleave", onLeave, { passive: true });

  return () => {
    unsubColors?.();
    window.removeEventListener("resize", resizeCanvas);
    window.removeEventListener("pointermove", onMove);
    document.removeEventListener("pointerleave", onLeave);
    if (rafId) cancelAnimationFrame(rafId);
  };
}

export function attachCursorAura(auraEl, store) {
  return attachCursorFx({ auraEl, store });
}

/**
 * Sliding hover pill, morphing active vertical beacon, and directional floating tooltips
 * when the sidebar is collapsed. Uses offsetTop/offsetHeight inside #global-nav so zoom never drifts.
 */
export function attachSidebarChoreography(navEl, sidebarEl, store) {
  if (!navEl || !sidebarEl) return { syncActiveBar: () => {}, destroy: () => {} };

  const hoverPill = navEl.querySelector("#sb-hover-pill");
  const activeBar = navEl.querySelector("#sb-active-bar");
  let tipEl = null;
  let hoverActive = false;

  const hideTip = () => {
    if (tipEl) {
      tipEl.remove();
      tipEl = null;
    }
  };

  const showTipFor = (item) => {
    hideTip();
    if (!sidebarEl.classList.contains("compact")) return;
    const labelEl = item.querySelector(".sidebar-hide-compact");
    const text = labelEl?.textContent?.trim();
    if (!text) return;

    const r = item.getBoundingClientRect();
    const isRight = store?.state?.prefs?.sidebarSide === "right";
    tipEl = document.createElement("div");
    tipEl.className = isRight ? "sb-tip sb-tip-right" : "sb-tip";
    tipEl.textContent = text;
    tipEl.style.top = `${(r.top + r.height / 2).toFixed(1)}px`;
    if (isRight) {
      tipEl.style.right = `${(window.innerWidth - r.left + 10).toFixed(1)}px`;
    } else {
      tipEl.style.left = `${(r.right + 10).toFixed(1)}px`;
    }
    document.body.appendChild(tipEl);
  };

  const moveHoverPill = (item) => {
    if (!hoverPill || !item) return;
    if (!hoverActive) {
      hoverPill.classList.add("jump");
    }
    hoverPill.style.width = `${item.offsetWidth}px`;
    hoverPill.style.height = `${item.offsetHeight}px`;
    hoverPill.style.transform = `translate3d(${item.offsetLeft}px, ${item.offsetTop}px, 0)`;
    hoverPill.classList.add("on");
    if (!hoverActive) {
      hoverActive = true;
      requestAnimationFrame(() => hoverPill.classList.remove("jump"));
    }
  };

  const syncActiveBar = () => {
    if (!activeBar) return;
    const current = navEl.querySelector('.nav-item[aria-current="page"]');
    if (!current) {
      activeBar.classList.remove("on");
      return;
    }
    const barH = Math.max(14, current.offsetHeight - 12);
    const barTop = current.offsetTop + (current.offsetHeight - barH) / 2;
    activeBar.style.height = `${barH}px`;
    activeBar.style.transform = `translate3d(0, ${barTop}px, 0)`;
    activeBar.classList.add("on");
  };

  const onOver = (e) => {
    const item = e.target?.closest?.(".nav-item");
    if (!item || !navEl.contains(item)) return;
    moveHoverPill(item);
    showTipFor(item);
  };

  const onLeaveNav = () => {
    hoverActive = false;
    hoverPill?.classList.remove("on");
    hideTip();
  };

  const onFocusIn = (e) => {
    const item = e.target?.closest?.(".nav-item");
    if (!item || !navEl.contains(item)) return;
    showTipFor(item);
  };

  navEl.addEventListener("pointerover", onOver);
  navEl.addEventListener("pointerleave", onLeaveNav);
  navEl.addEventListener("focusin", onFocusIn);
  navEl.addEventListener("focusout", hideTip);
  navEl.addEventListener("click", hideTip);

  requestAnimationFrame(syncActiveBar);

  return {
    syncActiveBar,
    destroy: () => {
      navEl.removeEventListener("pointerover", onOver);
      navEl.removeEventListener("pointerleave", onLeaveNav);
      navEl.removeEventListener("focusin", onFocusIn);
      navEl.removeEventListener("focusout", hideTip);
      navEl.removeEventListener("click", hideTip);
      hideTip();
    },
  };
}

/**
 * Delegated button ripple shockwave and subtle magnetic pull on primary buttons & mini-core slot.
 */
export function attachInteractiveMicroFx(rootEl, store) {
  if (!rootEl || typeof rootEl.addEventListener !== "function") return () => {};
  let magTarget = null;
  let magRect = null;
  let moveRaf = null;
  let pendingX = 0;
  let pendingY = 0;
  let pendingTarget = null;

  const onPointerDown = (e) => {
    if (isMotionDisabled(store)) return;
    const btn = e.target?.closest?.(".btn, .kv-pill-btn, .studio-subtab");
    if (!btn || btn.disabled) return;
    const rect = btn.getBoundingClientRect();
    if (!rect.width || !rect.height) return;

    const size = Math.max(rect.width, rect.height) * 1.45;
    const ripple = document.createElement("span");
    ripple.className = "oros-ripple";
    ripple.style.width = `${size.toFixed(0)}px`;
    ripple.style.height = `${size.toFixed(0)}px`;
    ripple.style.left = `${(e.clientX - rect.left - size / 2).toFixed(1)}px`;
    ripple.style.top = `${(e.clientY - rect.top - size / 2).toFixed(1)}px`;
    btn.appendChild(ripple);
    ripple.addEventListener("animationend", () => ripple.remove(), { once: true });
  };

  const resetMag = (el) => {
    if (!el) return;
    el.style.removeProperty("--mag-x");
    el.style.removeProperty("--mag-y");
  };

  const invalidateMagRect = () => {
    magRect = null;
  };

  const flushMagMove = () => {
    moveRaf = null;
    if (isMotionDisabled(store)) return;
    const target = pendingTarget?.closest?.(".btn-primary, .brand-core-slot");
    if (!target || target.disabled) {
      if (magTarget) {
        resetMag(magTarget);
        magTarget = null;
        magRect = null;
      }
      return;
    }
    if (magTarget !== target) {
      if (magTarget) resetMag(magTarget);
      magTarget = target;
      magRect = target.getBoundingClientRect();
    } else if (!magRect) {
      magRect = target.getBoundingClientRect();
    }
    const r = magRect;
    if (!r || !r.width || !r.height) return;
    const dx = ((pendingX - (r.left + r.width / 2)) / (r.width / 2)) * 3.2;
    const dy = ((pendingY - (r.top + r.height / 2)) / (r.height / 2)) * 2.6;
    target.style.setProperty("--mag-x", `${dx.toFixed(1)}px`);
    target.style.setProperty("--mag-y", `${dy.toFixed(1)}px`);
  };

  const onPointerMove = (e) => {
    if (isMotionDisabled(store)) return;
    pendingX = e.clientX;
    pendingY = e.clientY;
    pendingTarget = e.target;
    if (!moveRaf) moveRaf = requestAnimationFrame(flushMagMove);
  };

  rootEl.addEventListener("pointerdown", onPointerDown, { passive: true });
  rootEl.addEventListener("pointermove", onPointerMove, { passive: true });
  window.addEventListener("scroll", invalidateMagRect, { capture: true, passive: true });
  window.addEventListener("resize", invalidateMagRect, { passive: true });
  return () => {
    if (moveRaf) cancelAnimationFrame(moveRaf);
    rootEl.removeEventListener("pointerdown", onPointerDown);
    rootEl.removeEventListener("pointermove", onPointerMove);
    window.removeEventListener("scroll", invalidateMagRect, { capture: true });
    window.removeEventListener("resize", invalidateMagRect);
    if (magTarget) resetMag(magTarget);
  };
}

let routeBarTimers = [];

export function triggerRouteBar(barEl, store) {
  if (!barEl || isMotionDisabled(store)) return;
  routeBarTimers.forEach((id) => clearTimeout(id));
  routeBarTimers = [];

  barEl.classList.remove("run", "done");
  void barEl.offsetWidth;
  barEl.classList.add("run");

  routeBarTimers.push(
    setTimeout(() => {
      barEl.classList.remove("run");
      barEl.classList.add("done");
      routeBarTimers.push(
        setTimeout(() => {
          barEl.classList.remove("done");
        }, 420)
      );
    }, 190)
  );
}

export function triggerShake(el, store) {
  if (!el) return;
  if (isMotionDisabled(store)) return;
  el.classList.remove("oros-shake");
  void el.offsetWidth;
  el.classList.add("oros-shake");
  el.addEventListener("animationend", () => el.classList.remove("oros-shake"), { once: true });
}

/**
 * Updates a clock container with individual 3D-flipping digits when values change.
 */
export function updateFlipClock(el, timeStr, store) {
  if (!el) return;
  const str = String(timeStr ?? "");
  if (isMotionDisabled(store)) {
    el.textContent = str;
    return;
  }

  const prev = el.dataset.prevTime || "";
  if (prev === str && el.childElementCount === str.length) return;
  el.dataset.prevTime = str;

  if (el.childElementCount !== str.length) {
    el.innerHTML = "";
    for (let i = 0; i < str.length; i++) {
      const span = document.createElement("span");
      span.className = str[i] === ":" ? "flip-sep" : "flip-digit";
      span.textContent = str[i];
      el.appendChild(span);
    }
    return;
  }

  const children = el.children;
  for (let i = 0; i < str.length; i++) {
    const ch = str[i];
    const cell = children[i];
    if (!cell) continue;
    if (cell.textContent !== ch) {
      cell.textContent = ch;
      if (ch !== ":") {
        cell.classList.remove("flip-tick");
        void cell.offsetWidth;
        cell.classList.add("flip-tick");
      }
    }
  }
}
