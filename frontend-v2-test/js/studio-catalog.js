/* O.R.O.S. v2 Unified Studio Catalog (13 Temas/Pacotes OKLCH Curados, 9 Composições de Fontes, 8 Arquiteturas, 11 Notificações & Previews) */

export const UI_DESIGNS = [
  { id: "aerospace", name: "Nebula Cockpit", tag: "PADRÃO", desc: "Vidro translúcido escuro, brilho direcional sutil e cantoneiras HUD." },
  { id: "spatial-glass", name: "Spatial Edition", tag: "ESPACIAL", desc: "Painéis flutuantes 20px com vidro fosco intenso e borda especular no topo." },
  { id: "minimal-edition", name: "Minimal Edition", tag: "BRANDBOOK", desc: "Chassi fosco plano, bordas 1px ultra-nítidas e zero glow." },
  { id: "cyber-terminal", name: "Cyber Telemetry", tag: "HACKER HUD", desc: "Preto absoluto com bordas finas luminosas, títulos mono e filetes de acento." },
  { id: "crt-phosphor", name: "Phosphor CRT", tag: "RETRO HUD", desc: "Terminal fósforo com scanlines, cabeçalhos // e brilho fosforescente." },
  { id: "braun-rams", name: "Braun / Hardware", tag: "INSTRUMENTO", desc: "Chassi fosco sólido, LED indicador no título e botões chanfrados." },
  { id: "brutalist", name: "IND.GRID Brutal", tag: "ARQUITETURAL", desc: "Zero raio, bordas 2px e sombras deslocadas em cor secundária." },
  { id: "swiss-editorial", name: "Swiss Editorial", tag: "GRADE ABERTA", desc: "Sem caixas fechadas: régua estrutural no topo e respiro editorial." },
];

export const FONT_PAIRINGS = [
  {
    id: "space",
    name: "Space Grotesk + JetBrains Mono",
    tag: "Aerospace Precision",
    display: "'Space Grotesk', sans-serif",
    sans: "'Space Grotesk', sans-serif",
    mono: "'JetBrains Mono', monospace",
    sample: "SYNAPSE ORBITAL 01",
  },
  {
    id: "syne",
    name: "Syne + IBM Plex Mono",
    tag: "Monolith Editorial",
    display: "'Syne', sans-serif",
    sans: "'Plus Jakarta Sans', sans-serif",
    mono: "'IBM Plex Mono', monospace",
    sample: "WE SHAPE WHAT ENDURES",
  },
  {
    id: "chakra-fira",
    name: "Chakra Petch + Fira Code",
    tag: "Industrial Techno",
    display: "'Chakra Petch', sans-serif",
    sans: "'Chakra Petch', sans-serif",
    mono: "'Fira Code', monospace",
    sample: "STRUCTURE OVER CHAOS",
  },
  {
    id: "outfit",
    name: "Outfit + JetBrains Mono",
    tag: "Spatial Modern",
    display: "'Outfit', sans-serif",
    sans: "'Outfit', sans-serif",
    mono: "'JetBrains Mono', monospace",
    sample: "AETHER NEURAL SPACE",
  },
  {
    id: "jakarta",
    name: "Plus Jakarta + IBM Plex",
    tag: "Linear Minimal",
    display: "'Plus Jakarta Sans', sans-serif",
    sans: "'Plus Jakarta Sans', sans-serif",
    mono: "'IBM Plex Mono', monospace",
    sample: "Clarity & Focus",
  },
  {
    id: "dm",
    name: "DM Sans + Instrument Serif",
    tag: "Editorial Clássico",
    display: "'Instrument Serif', Georgia, serif",
    sans: "'DM Sans', 'Inter', sans-serif",
    mono: "'JetBrains Mono', monospace",
    sample: "OROS Command Deck",
  },
  {
    id: "mono",
    name: "JetBrains Mono Full",
    tag: "Engenharia Pura",
    display: "'JetBrains Mono', monospace",
    sans: "'JetBrains Mono', monospace",
    mono: "'JetBrains Mono', monospace",
    sample: "SYS_ONLINE // LOCAL",
  },
  {
    id: "inter",
    name: "Inter + JetBrains Mono",
    tag: "Workstation Clean",
    display: "'Inter', sans-serif",
    sans: "'Inter', sans-serif",
    mono: "'JetBrains Mono', monospace",
    sample: "Precision Workspace",
  },
  {
    id: "chakra",
    name: "Chakra Petch + Inter",
    tag: "Tactical Command",
    display: "'Chakra Petch', sans-serif",
    sans: "'Inter', sans-serif",
    mono: "'JetBrains Mono', monospace",
    sample: "TACTICAL COMMAND",
  },
];

export const FONT_GOOGLE_URLS = {
  syne: "https://fonts.googleapis.com/css2?family=Syne:wght@600;700;800&display=swap",
  outfit: "https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600;700&display=swap",
  "chakra-fira": "https://fonts.googleapis.com/css2?family=Fira+Code:wght@400;500;600&display=swap",
  dm: "https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Instrument+Serif:ital@0;1&display=swap",
};

export const THEMES = [
  // Espacial & HUD (5)
  {
    id: "synaptic",
    name: "O.R.O.S. Nebula",
    cat: "Espacial & HUD",
    tag: "NEBULA",
    desc: "Cockpit espacial escuro com ciano elétrico, violeta orbital e vidro translúcido.",
    bg: "#070a12",
    surface: "#0f1522",
    p: "#38bdf8",
    s: "#8b5cf6",
    t3: "#22d3ee",
    mode: "dark",
    pack: {
      uiStyle: "aerospace",
      font: "space",
      bgMode: "constellation",
      bootStyle: "orbital-kinetic",
      notifStyle: "cosmic-pill",
      radius: "soft",
      scanlines: false,
      cornerTicks: true,
      pointerLight: true,
      surfaceBlur: 14,
      surfaceOpacity: 78,
      surfaceSaturate: 145,
      blurTargets: "all",
      glowIntensity: 48,
      glowStyle: "dual",
    },
  },
  {
    id: "aurora-glass",
    name: "Aurora Horizon",
    cat: "Espacial & HUD",
    tag: "AURORA",
    desc: "Abismo azul-profundo com véus de aurora ciano-safira e vidro holográfico.",
    bg: "#060b18",
    surface: "#0e1730",
    p: "#22d3ee",
    s: "#3b82f6",
    t3: "#34d399",
    mode: "dark",
    pack: {
      uiStyle: "aerospace",
      font: "space",
      bgMode: "aurora",
      bootStyle: "artemis-telemetry",
      notifStyle: "jarvis-holo",
      radius: "soft",
      scanlines: false,
      cornerTicks: true,
      pointerLight: true,
      surfaceBlur: 18,
      surfaceOpacity: 70,
      surfaceSaturate: 165,
      blurTargets: "all",
      glowIntensity: 62,
      glowStyle: "dual",
    },
  },
  {
    id: "spatial-vision",
    name: "Spatial Edition",
    cat: "Espacial & HUD",
    tag: "SPATIAL",
    desc: "Ilhas flutuantes de vidro fosco com reflexo especular e aura etérea.",
    bg: "#070b14",
    surface: "#121a2e",
    p: "#38f0ff",
    s: "#a78bfa",
    t3: "#f472b6",
    mode: "dark",
    pack: {
      uiStyle: "spatial-glass",
      font: "outfit",
      bgMode: "aurora-plasma",
      bootStyle: "singularity",
      notifStyle: "spatial-glass",
      radius: "orbital",
      scanlines: false,
      cornerTicks: false,
      pointerLight: true,
      surfaceBlur: 24,
      surfaceOpacity: 56,
      surfaceSaturate: 185,
      blurTargets: "all",
      glowIntensity: 50,
      glowStyle: "ambient",
    },
  },
  {
    id: "eclipse-void",
    name: "Eclipse Void",
    cat: "Espacial & HUD",
    tag: "ECLIPSE",
    desc: "Vazio cósmico violeta e magenta com ilhas espaciais e campo estelar.",
    bg: "#05050d",
    surface: "#111026",
    p: "#a855f7",
    s: "#ec4899",
    t3: "#38bdf8",
    mode: "dark",
    pack: {
      uiStyle: "spatial-glass",
      font: "syne",
      bgMode: "starfield-warp",
      bootStyle: "neural-prism",
      notifStyle: "dynamic-island",
      radius: "orbital",
      scanlines: false,
      cornerTicks: false,
      pointerLight: true,
      surfaceBlur: 20,
      surfaceOpacity: 66,
      surfaceSaturate: 170,
      blurTargets: "all",
      glowIntensity: 58,
      glowStyle: "dual",
    },
  },
  {
    id: "solaris-gold",
    name: "Solaris Mark-85",
    cat: "Espacial & HUD",
    tag: "JARVIS",
    desc: "Holograma dourado âmbar com azul orbital e varredura tática.",
    bg: "#070604",
    surface: "#1a150e",
    p: "#f59e0b",
    s: "#38bdf8",
    t3: "#fb7185",
    mode: "dark",
    pack: {
      uiStyle: "aerospace",
      font: "space",
      bgMode: "jarvis-arcs",
      bootStyle: "solaris",
      notifStyle: "jarvis-holo",
      radius: "soft",
      scanlines: true,
      cornerTicks: true,
      pointerLight: true,
      surfaceBlur: 12,
      surfaceOpacity: 82,
      surfaceSaturate: 140,
      blurTargets: "all",
      glowIntensity: 60,
      glowStyle: "accent",
    },
  },

  // Minimal & Claro (3)
  {
    id: "minimal-edition",
    name: "Minimal Edition",
    cat: "Minimal & Claro",
    tag: "MINIMAL",
    desc: "Brandbook escuro fosco (#0b0d10), bordas 1px ultra-nítidas e zero glow.",
    bg: "#0b0d10",
    surface: "#14171c",
    p: "#00f0ff",
    s: "#94a3b8",
    t3: "#e6e9ed",
    mode: "dark",
    pack: {
      uiStyle: "minimal-edition",
      font: "space",
      bgMode: "solid",
      bootStyle: "monolith-slice",
      notifStyle: "minimal-dot",
      radius: "default",
      scanlines: false,
      cornerTicks: false,
      pointerLight: false,
      surfaceBlur: 0,
      surfaceOpacity: 100,
      surfaceSaturate: 100,
      blurTargets: "off",
      glowIntensity: 0,
      glowStyle: "off",
    },
  },
  {
    id: "minimal-light",
    name: "Minimal Claro",
    cat: "Minimal & Claro",
    tag: "CLARO",
    desc: "Superfície diurna neutra (#f7f8fa), contraste limpo e azul oceânico.",
    bg: "#f7f8fa",
    surface: "#ffffff",
    p: "#0284c7",
    s: "#475569",
    t3: "#0f172a",
    mode: "light",
    pack: {
      uiStyle: "minimal-edition",
      font: "space",
      bgMode: "solid",
      bootStyle: "none",
      notifStyle: "minimal-dot",
      radius: "default",
      scanlines: false,
      cornerTicks: false,
      pointerLight: false,
      surfaceBlur: 0,
      surfaceOpacity: 100,
      surfaceSaturate: 100,
      blurTargets: "off",
      glowIntensity: 0,
      glowStyle: "off",
    },
  },
  {
    id: "paper-ink",
    name: "Papel & Tinta",
    cat: "Minimal & Claro",
    tag: "EDITORIAL",
    desc: "Alabastro quente com vermilion, petróleo e grade editorial aberta.",
    bg: "#f5f3ee",
    surface: "#e9e6de",
    p: "#b82810",
    s: "#2a676c",
    t3: "#92400e",
    mode: "light",
    pack: {
      uiStyle: "swiss-editorial",
      font: "dm",
      bgMode: "zen",
      bootStyle: "none",
      notifStyle: "spatial-glass",
      radius: "default",
      scanlines: false,
      cornerTicks: false,
      pointerLight: false,
      surfaceBlur: 8,
      surfaceOpacity: 88,
      surfaceSaturate: 115,
      blurTargets: "chrome",
      glowIntensity: 0,
      glowStyle: "off",
    },
  },

  // Terminal & Industrial (5)
  {
    id: "terminal-zsh",
    name: "Terminal OS (zsh)",
    cat: "Terminal & Industrial",
    tag: "ZSH",
    desc: "Preto fosco de terminal com janelas zsh, prefixo ~/ nos widgets e cursor de bloco.",
    bg: "#090b0f",
    surface: "#0e1218",
    p: "#f0f4f8",
    s: "#38bdf8",
    t3: "#27c93f",
    mode: "dark",
    pack: {
      uiStyle: "minimal-edition",
      font: "mono",
      bgMode: "solid",
      bootStyle: "kernel",
      notifStyle: "terminal-log",
      radius: "default",
      scanlines: false,
      cornerTicks: false,
      pointerLight: false,
      surfaceBlur: 0,
      surfaceOpacity: 100,
      surfaceSaturate: 100,
      blurTargets: "off",
      glowIntensity: 0,
      glowStyle: "off",
    },
    dashboardPack: {
      welcomeStyle: "terminal-shell",
      blockStyle: "terminal",
    },
  },
  {
    id: "cyber-telemetry",
    name: "Cyber Telemetry",
    cat: "Terminal & Industrial",
    tag: "CYBER",
    desc: "Console tático preto absoluto com ciano laser, esmeralda e bordas neon.",
    bg: "#04070a",
    surface: "#0a1219",
    p: "#00e5ff",
    s: "#00ffaa",
    t3: "#a855f7",
    mode: "dark",
    pack: {
      uiStyle: "cyber-terminal",
      font: "chakra-fira",
      bgMode: "grid",
      bootStyle: "decrypt",
      notifStyle: "hud-telemetry",
      radius: "sharp",
      scanlines: false,
      cornerTicks: true,
      pointerLight: true,
      surfaceBlur: 6,
      surfaceOpacity: 88,
      surfaceSaturate: 135,
      blurTargets: "panels",
      glowIntensity: 68,
      glowStyle: "neon",
    },
  },
  {
    id: "phosphor-crt",
    name: "Phosphor CRT P31",
    cat: "Terminal & Industrial",
    tag: "CRT P31",
    desc: "Fósforo verde clássico com scanlines, cabeçalhos // e brilho retro.",
    bg: "#030a06",
    surface: "#091910",
    p: "#22ff88",
    s: "#a3ff4d",
    t3: "#2dd4bf",
    mode: "dark",
    pack: {
      uiStyle: "crt-phosphor",
      font: "mono",
      bgMode: "matrix",
      bootStyle: "kernel",
      notifStyle: "terminal-log",
      radius: "sharp",
      scanlines: true,
      cornerTicks: true,
      pointerLight: false,
      surfaceBlur: 0,
      surfaceOpacity: 96,
      surfaceSaturate: 110,
      blurTargets: "off",
      glowIntensity: 55,
      glowStyle: "neon",
    },
  },
  {
    id: "braun-carbon",
    name: "Braun Carbon",
    cat: "Terminal & Industrial",
    tag: "RAMS",
    desc: "Grafite fosco instrumental com laranja segurança e azul aço.",
    bg: "#121211",
    surface: "#222220",
    p: "#ff6b1a",
    s: "#54a8e8",
    t3: "#e5e5e5",
    mode: "dark",
    pack: {
      uiStyle: "braun-rams",
      font: "inter",
      bgMode: "swiss-dots",
      bootStyle: "waveform-lock",
      notifStyle: "braun-hardware",
      radius: "default",
      scanlines: false,
      cornerTicks: false,
      pointerLight: true,
      surfaceBlur: 0,
      surfaceOpacity: 100,
      surfaceSaturate: 100,
      blurTargets: "off",
      glowIntensity: 0,
      glowStyle: "off",
    },
  },
  {
    id: "ind-grid",
    name: "IND.GRID Brutal",
    cat: "Terminal & Industrial",
    tag: "SECTOR_7",
    desc: "Preto cirúrgico, cantos 0px, grade 1px e vermelho industrial puro.",
    bg: "#020202",
    surface: "#101010",
    p: "#ff2222",
    s: "#e5e5e5",
    t3: "#f97316",
    mode: "dark",
    pack: {
      uiStyle: "brutalist",
      font: "chakra-fira",
      bgMode: "brutalist-grid",
      bootStyle: "brutalist-bios",
      notifStyle: "brutalist-stamp",
      radius: "sharp",
      scanlines: true,
      cornerTicks: true,
      pointerLight: false,
      surfaceBlur: 0,
      surfaceOpacity: 100,
      surfaceSaturate: 100,
      blurTargets: "off",
      glowIntensity: 0,
      glowStyle: "off",
    },
  },
];

export function getThemeById(id) {
  return THEMES.find((t) => t.id === id) || THEMES[0];
}

export function getThemePackPatch(themeId) {
  const t = getThemeById(themeId);
  return {
    theme: t.id,
    accent: "",
    secondary: "",
    glowColorOverride: "",
    ...(t.pack || {}),
  };
}

export function getThemeDashboardPatch(themeId) {
  const t = getThemeById(themeId);
  return t.dashboardPack ? { ...t.dashboardPack } : null;
}

export const NOTIF_STYLES = [
  { id: "cosmic-pill", name: "Cosmic Badge", tag: "NEBULA", desc: "Cartão translúcido com badge colorido à esquerda e chevron de ação." },
  { id: "spatial-glass", name: "Spatial Frosted", tag: "SPATIAL", desc: "Cápsula de vidro fosco 20px com reflexo especular superior." },
  { id: "minimal-dot", name: "Minimal Indicator", tag: "MINIMAL", desc: "Cartão plano fosco com ponto indicador colorido e zero glow." },
  { id: "hud-telemetry", name: "HUD Telemetry", tag: "TÁTICO", desc: "Cantoneira de mira, badge de estado e barra regressiva." },
  { id: "jarvis-holo", name: "JARVIS Hologram", tag: "HOLOGRÁFICO", desc: "Projeção luminosa translúcida com aura radial." },
  { id: "dynamic-island", name: "Dynamic Island", tag: "CÁPSULA", desc: "Pílula orgânica arredondada de alto contraste." },
  { id: "braun-hardware", name: "Braun Hardware", tag: "TÁTIL", desc: "Cartão instrumental sóbrio com iluminação superior." },
  { id: "brutalist-stamp", name: "Brutalist Stamp", tag: "FORTE", desc: "Cantos secos 0px, borda 2px e sombra deslocada." },
  { id: "terminal-log", name: "Terminal Syslog", tag: "CRT / DEV", desc: "Formato de registro monoespaçado [O.R.O.S.://MODULO]." },
  { id: "banner", name: "Banner Superior", tag: "CONTEXTUAL", desc: "Faixa horizontal fixada abaixo do header global." },
  { id: "silent", name: "Silencioso", tag: "FOCO", desc: "Registra apenas no sino do header sem pop-ups." },
];

export function wireframeForUiStyle(id) {
  if (id === "spatial-glass") {
    return `<svg viewBox="0 0 120 44" style="width:100%;height:42px;"><rect x="3" y="4" width="22" height="36" rx="8" fill="var(--surface-high)" stroke="var(--accent)" stroke-width="1"/><rect x="30" y="4" width="87" height="10" rx="5" fill="var(--surface-high)" stroke="var(--secondary)" stroke-width="1"/><rect x="30" y="18" width="42" height="22" rx="7" fill="var(--surface-high)" stroke="var(--border-strong)"/><rect x="76" y="18" width="41" height="22" rx="7" fill="var(--surface-high)" stroke="var(--border-strong)"/><line x1="36" y1="20" x2="66" y2="20" stroke="var(--text)" opacity="0.45" stroke-width="1"/></svg>`;
  }
  if (id === "minimal-edition") {
    return `<svg viewBox="0 0 120 44" style="width:100%;height:42px;"><rect x="4" y="4" width="24" height="36" rx="3" fill="var(--surface-lowest)" stroke="var(--border)"/><line x1="8" y1="14" x2="24" y2="14" stroke="var(--accent)" stroke-width="2"/><rect x="33" y="4" width="83" height="16" rx="3" fill="var(--surface-lowest)" stroke="var(--border)"/><rect x="33" y="24" width="40" height="16" rx="3" fill="var(--surface-lowest)" stroke="var(--border)"/><rect x="76" y="24" width="40" height="16" rx="3" fill="var(--surface-lowest)" stroke="var(--border)"/></svg>`;
  }
  if (id === "cyber-terminal") {
    return `<svg viewBox="0 0 120 44" style="width:100%;height:42px;"><rect x="4" y="4" width="112" height="36" rx="2" fill="var(--surface-lowest)" stroke="var(--accent)" stroke-width="1"/><line x1="4" y1="13" x2="116" y2="13" stroke="var(--border-strong)"/><rect x="10" y="18" width="46" height="16" rx="1" fill="var(--surface)" stroke="var(--secondary)" stroke-width="1"/><line x1="10" y1="18" x2="10" y2="34" stroke="var(--accent)" stroke-width="2.5"/><rect x="62" y="18" width="48" height="16" rx="1" fill="var(--surface)" stroke="var(--border-strong)"/></svg>`;
  }
  if (id === "crt-phosphor") {
    return `<svg viewBox="0 0 120 44" style="width:100%;height:42px;"><rect x="4" y="4" width="112" height="36" rx="2" fill="var(--surface-lowest)" stroke="var(--accent)" stroke-width="1.2"/><line x1="10" y1="12" x2="48" y2="12" stroke="var(--accent)" stroke-width="1.6"/><line x1="10" y1="20" x2="110" y2="20" stroke="var(--accent)" opacity="0.25" stroke-dasharray="2 2"/><rect x="10" y="24" width="32" height="10" fill="none" stroke="var(--accent)" stroke-width="1"/><rect x="48" y="24" width="62" height="10" fill="none" stroke="var(--secondary)" stroke-width="1"/></svg>`;
  }
  if (id === "swiss-editorial") {
    return `<svg viewBox="0 0 120 44" style="width:100%;height:42px;"><line x1="4" y1="6" x2="116" y2="6" stroke="var(--accent)" stroke-width="2"/><line x1="4" y1="20" x2="56" y2="20" stroke="var(--secondary)" stroke-width="1.5"/><line x1="64" y1="20" x2="116" y2="20" stroke="var(--border-strong)" stroke-width="1.5"/><rect x="4" y="26" width="32" height="11" fill="none" stroke="var(--border)" stroke-width="1"/></svg>`;
  }
  if (id === "brutalist") {
    return `<svg viewBox="0 0 120 44" style="width:100%;height:42px;"><rect x="8" y="8" width="48" height="30" fill="var(--border-strong)"/><rect x="4" y="4" width="48" height="30" fill="var(--surface-high)" stroke="var(--accent)" stroke-width="2"/><rect x="66" y="8" width="50" height="30" fill="var(--secondary)"/><rect x="62" y="4" width="50" height="30" fill="var(--surface-high)" stroke="var(--text)" stroke-width="2"/></svg>`;
  }
  if (id === "braun-rams") {
    return `<svg viewBox="0 0 120 44" style="width:100%;height:42px;"><rect x="4" y="4" width="112" height="36" rx="4" fill="var(--surface-lowest)" stroke="var(--border-strong)"/><circle cx="16" cy="14" r="3" fill="var(--accent)"/><rect x="24" y="12" width="36" height="4" rx="1" fill="var(--text-soft)"/><rect x="12" y="25" width="44" height="8" rx="2" fill="var(--surface-high)" stroke="var(--border-strong)"/><rect x="64" y="25" width="44" height="8" rx="2" fill="var(--secondary)"/></svg>`;
  }
  return `<svg viewBox="0 0 120 44" style="width:100%;height:42px;"><rect x="4" y="4" width="112" height="36" rx="5" fill="var(--surface-high)" stroke="var(--border)"/><path d="M4 11 V4 H11" fill="none" stroke="var(--accent)" stroke-width="1.8"/><path d="M116 33 V40 H109" fill="none" stroke="var(--secondary)" stroke-width="1.8"/><rect x="14" y="14" width="52" height="6" rx="2" fill="var(--accent)"/><rect x="14" y="25" width="76" height="5" rx="2" fill="var(--secondary)"/></svg>`;
}

export function previewForBg(id) {
  let cls = "bg-mini-grid";
  let inner = "";
  switch (id) {
    case "orbital-blueprint":
      cls = "bg-mini-orbital";
      inner = `<svg viewBox="0 0 120 42"><ellipse cx="60" cy="21" rx="34" ry="13" fill="none" stroke="var(--accent)" stroke-dasharray="4 4"/><ellipse cx="60" cy="21" rx="22" ry="9" fill="none" stroke="var(--secondary)"/></svg>`;
      break;
    case "brutalist-grid":
      cls = "bg-mini-scan";
      inner = `<svg viewBox="0 0 120 42"><line x1="20" y1="22" x2="100" y2="22" stroke="var(--accent)" stroke-width="2"/><line x1="40" y1="8" x2="40" y2="34" stroke="var(--border-strong)"/><line x1="80" y1="8" x2="80" y2="34" stroke="var(--border-strong)"/></svg>`;
      break;
    case "aurora-plasma":
    case "aurora-mesh":
    case "aurora":
      cls = "bg-mini-aurora";
      inner = `<svg viewBox="0 0 120 42"><ellipse cx="42" cy="21" rx="28" ry="13" fill="var(--accent)" opacity="0.28"/><ellipse cx="78" cy="23" rx="26" ry="12" fill="var(--secondary)" opacity="0.32"/></svg>`;
      break;
    case "warp":
    case "starfield-warp":
      cls = id === "warp" ? "bg-mini-warp" : "bg-mini-stars";
      inner = `<svg viewBox="0 0 120 42"><line x1="60" y1="21" x2="18" y2="8" stroke="var(--accent)"/><line x1="60" y1="21" x2="102" y2="9" stroke="var(--secondary)"/><line x1="60" y1="21" x2="22" y2="35" stroke="var(--secondary)"/><line x1="60" y1="21" x2="98" y2="34" stroke="var(--accent)"/></svg>`;
      break;
    case "lorenz":
      cls = "bg-mini-lorenz";
      inner = `<svg viewBox="0 0 120 42"><ellipse cx="44" cy="21" rx="18" ry="12" fill="none" stroke="var(--accent)" stroke-width="1.3"/><ellipse cx="76" cy="21" rx="18" ry="12" fill="none" stroke="var(--secondary)" stroke-width="1.3"/></svg>`;
      break;
    case "biolum":
    case "fireflies":
      cls = "bg-mini-particles";
      inner = `<svg viewBox="0 0 120 42"><circle cx="32" cy="20" r="9" fill="var(--accent)" opacity="0.26"/><circle cx="72" cy="24" r="11" fill="var(--secondary)" opacity="0.26"/><circle cx="32" cy="20" r="2.2" fill="var(--accent)"/><circle cx="72" cy="24" r="2.2" fill="var(--secondary)"/></svg>`;
      break;
    case "matrix":
    case "neural-matrix":
      cls = "bg-mini-matrix";
      inner = `<svg viewBox="0 0 120 42"><line x1="22" y1="4" x2="22" y2="34" stroke="var(--accent)" stroke-width="1.6"/><line x1="46" y1="10" x2="46" y2="38" stroke="var(--secondary)" stroke-width="1.6"/><line x1="72" y1="6" x2="72" y2="28" stroke="var(--accent)" stroke-width="1.6"/><line x1="96" y1="12" x2="96" y2="38" stroke="var(--secondary)" stroke-width="1.6"/></svg>`;
      break;
    case "caustics":
    case "zen":
      cls = "bg-mini-zen";
      inner = `<svg viewBox="0 0 120 42"><path d="M4 16 Q35 6 65 16 T116 16" fill="none" stroke="var(--accent)" stroke-width="1.2"/><circle cx="84" cy="24" r="10" fill="none" stroke="var(--secondary)"/></svg>`;
      break;
    case "jarvis-arcs":
      cls = "bg-mini-orbital";
      inner = `<svg viewBox="0 0 120 42"><circle cx="60" cy="21" r="16" fill="none" stroke="var(--accent)" stroke-width="1.4" stroke-dasharray="14 6"/><circle cx="60" cy="21" r="10" fill="none" stroke="var(--secondary)" stroke-width="1.2" stroke-dasharray="8 4"/></svg>`;
      break;
    case "hex-hive":
      cls = "bg-mini-particles";
      inner = `<svg viewBox="0 0 120 42"><polygon points="36,8 46,14 46,26 36,32 26,26 26,14" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.2"/><polygon points="58,8 68,14 68,26 58,32 48,26 48,14" fill="none" stroke="var(--secondary)" stroke-width="1"/><polygon points="80,8 90,14 90,26 80,32 70,26 70,14" fill="none" stroke="var(--border-strong)" stroke-width="1"/></svg>`;
      break;
    case "radar":
      cls = "bg-mini-radar";
      inner = `<svg viewBox="0 0 120 42"><circle cx="60" cy="21" r="16" fill="none" stroke="var(--secondary)" stroke-width="1"/><circle cx="60" cy="21" r="9" fill="none" stroke="var(--secondary)" stroke-width="0.8"/><line x1="60" y1="21" x2="74" y2="11" stroke="var(--accent)" stroke-width="1.6"/></svg>`;
      break;
    case "cyber-horizon":
      cls = "bg-mini-grid";
      inner = `<svg viewBox="0 0 120 42"><line x1="6" y1="20" x2="114" y2="20" stroke="var(--accent)" stroke-width="1.3"/><line x1="60" y1="20" x2="14" y2="40" stroke="var(--secondary)"/><line x1="60" y1="20" x2="60" y2="40" stroke="var(--secondary)"/><line x1="60" y1="20" x2="106" y2="40" stroke="var(--secondary)"/></svg>`;
      break;
    case "topography":
      cls = "bg-mini-topography";
      inner = `<svg viewBox="0 0 120 42"><path d="M4 14 Q35 4 65 14 T116 14" fill="none" stroke="var(--accent)" stroke-width="1.2"/><path d="M4 26 Q35 16 65 26 T116 26" fill="none" stroke="var(--secondary)" stroke-width="1.2"/></svg>`;
      break;
    case "swiss-dots":
      cls = "bg-mini-stars";
      inner = `<svg viewBox="0 0 120 42"><circle cx="24" cy="14" r="2" fill="var(--secondary)"/><circle cx="48" cy="14" r="2.8" fill="var(--accent)"/><circle cx="72" cy="14" r="2" fill="var(--secondary)"/><circle cx="96" cy="14" r="2" fill="var(--secondary)"/><circle cx="48" cy="28" r="2" fill="var(--secondary)"/><circle cx="72" cy="28" r="2.6" fill="var(--accent)"/></svg>`;
      break;
    case "constellation":
    case "particles":
      cls = "bg-mini-particles";
      inner = `<svg viewBox="0 0 120 42">${id === "constellation" ? `<line x1="25" y1="28" x2="56" y2="12" stroke="var(--accent)" opacity="0.5"/><line x1="56" y1="12" x2="92" y2="26" stroke="var(--secondary)" opacity="0.5"/>` : ""}<circle cx="25" cy="28" r="3" fill="var(--accent)"/><circle cx="56" cy="12" r="3" fill="var(--secondary)"/><circle cx="92" cy="26" r="3" fill="var(--accent)"/></svg>`;
      break;
    case "solid":
      cls = "bg-mini-solid";
      inner = `<svg viewBox="0 0 120 42"><rect x="10" y="8" width="100" height="26" rx="4" fill="var(--surface)" stroke="var(--border)"/></svg>`;
      break;
    case "flow-field":
      cls = "bg-mini-flow";
      inner = `<svg viewBox="0 0 120 42"><path d="M8 26 Q35 8 62 24 T112 18" fill="none" stroke="var(--accent)" stroke-width="1.6"/><path d="M12 34 Q42 16 70 30 T114 26" fill="none" stroke="var(--secondary)" stroke-width="1.3"/></svg>`;
      break;
    case "ferrofluid":
      cls = "bg-mini-ferro";
      inner = `<svg viewBox="0 0 120 42"><path d="M36 21 L44 10 L52 17 L60 7 L68 17 L76 10 L84 21 L76 32 L68 25 L60 35 L52 25 L44 32 Z" fill="none" stroke="var(--accent)" stroke-width="1.5"/></svg>`;
      break;
    case "gravity-orbits":
      cls = "bg-mini-gravity";
      inner = `<svg viewBox="0 0 120 42"><ellipse cx="60" cy="21" rx="40" ry="12" fill="none" stroke="var(--secondary)" stroke-width="1"/><ellipse cx="60" cy="21" rx="24" ry="8" fill="none" stroke="var(--accent)" stroke-width="1.2"/><circle cx="84" cy="21" r="2.6" fill="var(--accent)"/><circle cx="28" cy="14" r="2.2" fill="var(--secondary)"/></svg>`;
      break;
    case "boids-flock":
      cls = "bg-mini-boids";
      inner = `<svg viewBox="0 0 120 42"><polygon points="34,16 24,12 27,20" fill="var(--accent)"/><polygon points="62,12 52,8 55,16" fill="var(--secondary)"/><polygon points="88,24 78,20 81,28" fill="var(--accent)"/></svg>`;
      break;
    case "metaballs":
      cls = "bg-mini-meta";
      inner = `<svg viewBox="0 0 120 42"><circle cx="44" cy="21" r="13" fill="var(--accent)" opacity="0.35"/><circle cx="70" cy="21" r="14" fill="var(--secondary)" opacity="0.35"/></svg>`;
      break;
    case "hypercube-4d":
      cls = "bg-mini-hyper";
      inner = `<svg viewBox="0 0 120 42"><rect x="42" y="9" width="36" height="24" fill="none" stroke="var(--accent)" stroke-width="1.2"/><rect x="50" y="14" width="20" height="14" fill="none" stroke="var(--secondary)" stroke-width="1.1"/><line x1="42" y1="9" x2="50" y2="14" stroke="var(--accent)" opacity="0.6"/><line x1="78" y1="9" x2="70" y2="14" stroke="var(--accent)" opacity="0.6"/></svg>`;
      break;
    case "cymatic-grid":
      cls = "bg-mini-cymatic";
      inner = `<svg viewBox="0 0 120 42"><circle cx="46" cy="21" r="14" fill="none" stroke="var(--accent)" stroke-dasharray="2 3"/><circle cx="74" cy="21" r="14" fill="none" stroke="var(--secondary)" stroke-dasharray="2 3"/></svg>`;
      break;
    case "sakura-embers":
      cls = "bg-mini-embers";
      inner = `<svg viewBox="0 0 120 42"><ellipse cx="28" cy="14" rx="4" ry="2" fill="var(--accent)" transform="rotate(-25 28 14)"/><ellipse cx="64" cy="26" rx="4.5" ry="2.2" fill="var(--secondary)" transform="rotate(20 64 26)"/><ellipse cx="92" cy="16" rx="3.5" ry="1.8" fill="var(--accent)" transform="rotate(-15 92 16)"/></svg>`;
      break;
    default:
      cls = "bg-mini-grid";
      inner = `<svg viewBox="0 0 120 42"><line x1="30" y1="4" x2="30" y2="38" stroke="var(--accent)" opacity="0.4"/><line x1="60" y1="4" x2="60" y2="38" stroke="var(--accent)" opacity="0.4"/><line x1="90" y1="4" x2="90" y2="38" stroke="var(--accent)" opacity="0.4"/><line x1="8" y1="21" x2="112" y2="21" stroke="var(--secondary)" opacity="0.5"/></svg>`;
      break;
  }
  return `<div class="bg-mini-stage ${cls}">${inner}</div>`;
}

export function themePreviewFxClass(theme) {
  const bg = theme?.pack?.bgMode || "";
  if (bg === "orbital-blueprint" || bg === "jarvis-arcs" || bg === "gravity-orbits") return "tc-fx-orbital";
  if (bg === "aurora" || bg === "aurora-mesh" || bg === "aurora-plasma" || bg === "metaballs") return "tc-fx-aurora";
  if (bg === "matrix" || bg === "neural-matrix" || bg === "flow-field") return "tc-fx-matrix";
  if (bg === "warp" || bg === "starfield-warp" || bg === "sakura-embers") return "tc-fx-stars";
  if (bg === "brutalist-grid" || bg === "radar" || bg === "hypercube-4d") return "tc-fx-scan";
  return "tc-fx-grid";
}
