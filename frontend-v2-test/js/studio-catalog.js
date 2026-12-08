/* O.R.O.S. v2 Unified Studio Catalog (26 Temas/Pacotes OKLCH, 9 Composições de Fontes, 6 Arquiteturas, 9 Notificações & Previews) */

export const UI_DESIGNS = [
  { id: "aerospace", name: "Aerospace HUD", tag: "PADRÃO", desc: "Vidro translúcido Artemis-7 com brilho direcional e cantoneiras." },
  { id: "braun-rams", name: "Braun / Dieter Rams", tag: "INSTRUMENTO", desc: "Chassi fosco sólido, LED indicador no título e botões chanfrados." },
  { id: "teenage-op1", name: "Teenage Eng. OP-1", tag: "HARDWARE", desc: "Teclas pílula mecânicas, linhas tracejadas e tipografia tática." },
  { id: "brutalist", name: "IND.GRID Brutal", tag: "ARQUITETURAL", desc: "Zero raio, bordas 2px e sombras deslocadas em cor secundária." },
  { id: "swiss-editorial", name: "Swiss Editorial", tag: "GRADE ABERTA", desc: "Sem caixas fechadas: régua estrutural no topo e respiro editorial." },
  { id: "floating-dock", name: "Ilhas Flutuantes", tag: "ESPACIAL", desc: "Sidebar e header flutuantes arredondados com vidro fosco." },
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
  // Futurista (10)
  {
    id: "synaptic",
    name: "Sináptico-Orbital",
    cat: "Futurista",
    tag: "PADRÃO v2",
    desc: "Vazio cósmico escuro e ciano elétrico.",
    bg: "#090d14",
    surface: "#141b26",
    p: "#00f0ff",
    s: "#0077ff",
    t3: "#a855f7",
    mode: "dark",
    pack: { uiStyle: "aerospace", font: "space", bgMode: "grid", bootStyle: "jarvis-hud", notifStyle: "hud-telemetry", radius: "default", scanlines: false, cornerTicks: true, pointerLight: true },
  },
  {
    id: "artemis-void",
    name: "Artemis Void HUD",
    cat: "Futurista",
    tag: "ARTEMIS-7",
    desc: "HUD translúcido aeroespacial com esquemático orbital.",
    bg: "#05070b",
    surface: "#111723",
    p: "#00f0ff",
    s: "#3b82f6",
    t3: "#a855f7",
    mode: "dark",
    pack: { uiStyle: "aerospace", font: "space", bgMode: "orbital-blueprint", bootStyle: "artemis-telemetry", notifStyle: "hud-telemetry", radius: "soft", scanlines: false, cornerTicks: true, pointerLight: true },
  },
  {
    id: "quantum-mint",
    name: "Quantum Mint",
    cat: "Futurista",
    tag: "OROS MINT",
    desc: "Abismo oceânico e esmeralda neural.",
    bg: "#080b10",
    surface: "#141924",
    p: "#2effb2",
    s: "#4cc9ff",
    t3: "#a855f7",
    mode: "dark",
    pack: { uiStyle: "aerospace", font: "dm", bgMode: "constellation", bootStyle: "synaptic", notifStyle: "hud-telemetry", radius: "soft", scanlines: false, cornerTicks: true, pointerLight: true },
  },
  {
    id: "solaris-gold",
    name: "Solaris Mark-85",
    cat: "Futurista",
    tag: "JARVIS",
    desc: "Holograma dourado com azul orbital.",
    bg: "#070604",
    surface: "#1a150e",
    p: "#f59e0b",
    s: "#38bdf8",
    t3: "#fb7185",
    mode: "dark",
    pack: { uiStyle: "aerospace", font: "space", bgMode: "warp", bootStyle: "solaris", notifStyle: "jarvis-holo", radius: "soft", scanlines: true, cornerTicks: true, pointerLight: true },
  },
  {
    id: "aether-nebula",
    name: "Aether Nebula",
    cat: "Futurista",
    tag: "SPATIAL ARC",
    desc: "Aurora violeta e turquesa iridescente.",
    bg: "#060510",
    surface: "#151230",
    p: "#a855f7",
    s: "#2dd4bf",
    t3: "#ec4899",
    mode: "dark",
    pack: { uiStyle: "floating-dock", font: "outfit", bgMode: "aurora-plasma", bootStyle: "singularity", notifStyle: "dynamic-island", radius: "orbital", scanlines: false, cornerTicks: false, pointerLight: true },
  },
  {
    id: "synth-horizon",
    name: "Synth Horizon",
    cat: "Futurista",
    tag: "OUTRUN",
    desc: "Magenta laser e ciano quântico.",
    bg: "#090414",
    surface: "#1c0d36",
    p: "#ff2e97",
    s: "#00f5d4",
    t3: "#fee440",
    mode: "dark",
    pack: { uiStyle: "aerospace", font: "chakra-fira", bgMode: "cyber-horizon", bootStyle: "tesseract", notifStyle: "jarvis-holo", radius: "soft", scanlines: true, cornerTicks: true, pointerLight: true },
  },
  {
    id: "arch-abyss",
    name: "Arch Deep Abyss",
    cat: "Futurista",
    tag: "ARCH LINUX",
    desc: "Azul oficial Arch Linux e grafite cirúrgico.",
    bg: "#070b10",
    surface: "#111a26",
    p: "#2db2ff",
    s: "#5ce1e6",
    t3: "#818cf8",
    mode: "dark",
    pack: { uiStyle: "aerospace", font: "space", bgMode: "orbital-blueprint", bootStyle: "kernel", notifStyle: "hud-telemetry", radius: "default", scanlines: false, cornerTicks: true, pointerLight: true },
  },
  {
    id: "hyper-chrome",
    name: "Liquid Chrome Y3K",
    cat: "Futurista",
    tag: "VISION Y3K",
    desc: "Titânio líquido com reflexos prateados e laser glacial.",
    bg: "#07090d",
    surface: "#171d28",
    p: "#e2e8f0",
    s: "#38bdf8",
    t3: "#94a3b8",
    mode: "dark",
    pack: { uiStyle: "floating-dock", font: "syne", bgMode: "orbital-blueprint", bootStyle: "artemis-telemetry", notifStyle: "dynamic-island", radius: "orbital", scanlines: false, cornerTicks: true, pointerLight: true },
  },
  {
    id: "bio-matrix",
    name: "Bio-Synapse",
    cat: "Futurista",
    tag: "NEURAL BIO",
    desc: "Rede neural fosforescente em esmeralda e ciano.",
    bg: "#030806",
    surface: "#0c1d16",
    p: "#00ffaa",
    s: "#06b6d4",
    t3: "#a3e635",
    mode: "dark",
    pack: { uiStyle: "aerospace", font: "chakra-fira", bgMode: "biolum", bootStyle: "decrypt", notifStyle: "hud-telemetry", radius: "default", scanlines: true, cornerTicks: true, pointerLight: true },
  },
  {
    id: "quantum-cyan",
    name: "Quantum Cyan",
    cat: "Futurista",
    tag: "QUANTUM 02",
    desc: "Ciano holográfico e cobalto orbital profundo.",
    bg: "#050912",
    surface: "#0f192d",
    p: "#18e6ff",
    s: "#6c7bff",
    t3: "#a855f7",
    mode: "dark",
    pack: { uiStyle: "aerospace", font: "space", bgMode: "lorenz", bootStyle: "dyson", notifStyle: "jarvis-holo", radius: "soft", scanlines: false, cornerTicks: true, pointerLight: true },
  },

  // Moderno (6)
  {
    id: "tokyo-night",
    name: "Tokyo Cyber",
    cat: "Moderno",
    tag: "TOKYO",
    desc: "Índigo elétrico e violeta cristal.",
    bg: "#11121d",
    surface: "#1f2335",
    p: "#7aa2f7",
    s: "#bb9af7",
    t3: "#7dcfff",
    mode: "dark",
    pack: { uiStyle: "aerospace", font: "space", bgMode: "constellation", bootStyle: "synaptic", notifStyle: "jarvis-holo", radius: "soft", scanlines: false, cornerTicks: true, pointerLight: true },
  },
  {
    id: "catppuccin-mocha",
    name: "Catppuccin Mocha",
    cat: "Moderno",
    tag: "MOCHA",
    desc: "Pastel aconchegante com lavanda e safira.",
    bg: "#11111b",
    surface: "#1e1e2e",
    p: "#b4befe",
    s: "#89dceb",
    t3: "#f5c2e7",
    mode: "dark",
    pack: { uiStyle: "floating-dock", font: "outfit", bgMode: "aurora-plasma", bootStyle: "synaptic", notifStyle: "dynamic-island", radius: "soft", scanlines: false, cornerTicks: false, pointerLight: true },
  },
  {
    id: "catppuccin-frappe",
    name: "Catppuccin Frappé",
    cat: "Moderno",
    tag: "FRAPPÉ",
    desc: "Contraste suave em teal, lavanda e ardósia profunda.",
    bg: "#232634",
    surface: "#303446",
    p: "#81c8be",
    s: "#babbf1",
    t3: "#f4b8e4",
    mode: "dark",
    pack: { uiStyle: "aerospace", font: "jakarta", bgMode: "swiss-dots", bootStyle: "synaptic", notifStyle: "glass-modern", radius: "soft", scanlines: false, cornerTicks: false, pointerLight: true },
  },
  {
    id: "rose-pine",
    name: "Rosé Pine",
    cat: "Moderno",
    tag: "EDITORIAL",
    desc: "Berinjela fosca com ouro rosado e névoa.",
    bg: "#191724",
    surface: "#26233a",
    p: "#ebbcba",
    s: "#9ccfd8",
    t3: "#c4a7e7",
    mode: "dark",
    pack: { uiStyle: "floating-dock", font: "dm", bgMode: "fireflies", bootStyle: "synaptic-pulse", notifStyle: "glass-modern", radius: "soft", scanlines: false, cornerTicks: false, pointerLight: true },
  },
  {
    id: "nordic-frost",
    name: "Nordic Frost",
    cat: "Moderno",
    tag: "ÁRTICO",
    desc: "Ardósia nórdica silenciosa e gelo ciano.",
    bg: "#12161f",
    surface: "#202736",
    p: "#88c0d0",
    s: "#b48ead",
    t3: "#81a1c1",
    mode: "dark",
    pack: { uiStyle: "swiss-editorial", font: "jakarta", bgMode: "solid", bootStyle: "none", notifStyle: "glass-modern", radius: "default", scanlines: false, cornerTicks: false, pointerLight: true },
  },
  {
    id: "gruvbox-obsidian",
    name: "Gruvbox Obsidian",
    cat: "Moderno",
    tag: "RETRO",
    desc: "Âmbar quente e sálvia em carvão fosco.",
    bg: "#181512",
    surface: "#282420",
    p: "#fabd2f",
    s: "#8ec07c",
    t3: "#fe8019",
    mode: "dark",
    pack: { uiStyle: "braun-rams", font: "mono", bgMode: "topography", bootStyle: "waveform-lock", notifStyle: "braun-hardware", radius: "default", scanlines: false, cornerTicks: false, pointerLight: true },
  },

  // Industrial (7)
  {
    id: "ind-grid",
    name: "IND.GRID Brutal",
    cat: "Industrial",
    tag: "SECTOR_7",
    desc: "Preto cirúrgico, grade 1px e vermelho industrial puro.",
    bg: "#020202",
    surface: "#101010",
    p: "#ff2222",
    s: "#e5e5e5",
    t3: "#f97316",
    mode: "dark",
    pack: { uiStyle: "brutalist", font: "chakra-fira", bgMode: "brutalist-grid", bootStyle: "brutalist-bios", notifStyle: "brutalist-stamp", radius: "sharp", scanlines: true, cornerTicks: true, pointerLight: false },
  },
  {
    id: "crimson-tactical",
    name: "Crimson Tactical",
    cat: "Industrial",
    tag: "OPS HUD",
    desc: "Carbono escuro com rubi operacional e laranja tático.",
    bg: "#0c0709",
    surface: "#1e1116",
    p: "#ff5478",
    s: "#ff9e64",
    t3: "#c084fc",
    mode: "dark",
    pack: { uiStyle: "aerospace", font: "chakra-fira", bgMode: "radar", bootStyle: "radar", notifStyle: "hud-telemetry", radius: "default", scanlines: false, cornerTicks: true, pointerLight: true },
  },
  {
    id: "neural-cockpit",
    name: "Cockpit Neural",
    cat: "Industrial",
    tag: "CINÉTICO",
    desc: "Ardósia vulcânica, carmesim e ciano.",
    bg: "#0f0912",
    surface: "#1e1522",
    p: "#ff2e63",
    s: "#08d9d6",
    t3: "#f472b6",
    mode: "dark",
    pack: { uiStyle: "teenage-op1", font: "chakra", bgMode: "radar", bootStyle: "fission", notifStyle: "hud-telemetry", radius: "default", scanlines: false, cornerTicks: true, pointerLight: true },
  },
  {
    id: "monolith-ember",
    name: "Monolith Ember",
    cat: "Industrial",
    tag: "BRASA",
    desc: "Arquitetura basáltica com laranja solar.",
    bg: "#070606",
    surface: "#171212",
    p: "#ff5533",
    s: "#fb923c",
    t3: "#e11d48",
    mode: "dark",
    pack: { uiStyle: "aerospace", font: "syne", bgMode: "topography", bootStyle: "monolith-slice", notifStyle: "glass-modern", radius: "default", scanlines: false, cornerTicks: true, pointerLight: true },
  },
  {
    id: "phosphor-crt",
    name: "Phosphor CRT P31",
    cat: "Industrial",
    tag: "TERMINAL",
    desc: "Fósforo verde clássico de alto contraste.",
    bg: "#050a06",
    surface: "#0e1b11",
    p: "#4eff88",
    s: "#a6ff4d",
    t3: "#22d3ee",
    mode: "dark",
    pack: { uiStyle: "brutalist", font: "mono", bgMode: "matrix", bootStyle: "kernel", notifStyle: "terminal-log", radius: "sharp", scanlines: true, cornerTicks: true, pointerLight: false },
  },
  {
    id: "braun-carbon",
    name: "Braun Carbon",
    cat: "Industrial",
    tag: "RAMS",
    desc: "Grafite fosco com laranja segurança e azul.",
    bg: "#121211",
    surface: "#222220",
    p: "#ff6b1a",
    s: "#54a8e8",
    t3: "#e5e5e5",
    mode: "dark",
    pack: { uiStyle: "braun-rams", font: "inter", bgMode: "swiss-dots", bootStyle: "waveform-lock", notifStyle: "braun-hardware", radius: "default", scanlines: false, cornerTicks: false, pointerLight: true },
  },
  {
    id: "mono-obsidian",
    name: "Mono Obsidian",
    cat: "Industrial",
    tag: "MONO 01",
    desc: "Preto absoluto, branco óptico e prata editorial.",
    bg: "#040404",
    surface: "#121212",
    p: "#ffffff",
    s: "#a3a3a3",
    t3: "#d4d4d4",
    mode: "dark",
    pack: { uiStyle: "swiss-editorial", font: "jakarta", bgMode: "swiss-dots", bootStyle: "monolith-slice", notifStyle: "glass-modern", radius: "default", scanlines: false, cornerTicks: true, pointerLight: true },
  },

  // Claro (3)
  {
    id: "paper-ink",
    name: "Papel & Tinta",
    cat: "Claro",
    tag: "DIURNO",
    desc: "Alabastro quente com vermilion e petróleo.",
    bg: "#f5f3ee",
    surface: "#e9e6de",
    p: "#b82810",
    s: "#2a676c",
    t3: "#92400e",
    mode: "light",
    pack: { uiStyle: "swiss-editorial", font: "dm", bgMode: "zen", bootStyle: "monolith-slice", notifStyle: "glass-modern", radius: "default", scanlines: false, cornerTicks: false, pointerLight: true },
  },
  {
    id: "swiss-alabaster",
    name: "Swiss Alabaster",
    cat: "Claro",
    tag: "SUÍÇO",
    desc: "Papel fosco, tinta grafite e azul cobalto.",
    bg: "#f2f1ec",
    surface: "#ffffff",
    p: "#111827",
    s: "#2563eb",
    t3: "#6366f1",
    mode: "light",
    pack: { uiStyle: "braun-rams", font: "jakarta", bgMode: "swiss-dots", bootStyle: "monolith-slice", notifStyle: "braun-hardware", radius: "default", scanlines: false, cornerTicks: false, pointerLight: false },
  },
  {
    id: "warm-atelier",
    name: "Warm Paper Studio",
    cat: "Claro",
    tag: "ATELIER",
    desc: "Linho quente com oliva profundo e ocre.",
    bg: "#f2eee6",
    surface: "#faf7f1",
    p: "#2d6a4f",
    s: "#b07d3b",
    t3: "#7c3aed",
    mode: "light",
    pack: { uiStyle: "floating-dock", font: "dm", bgMode: "zen", bootStyle: "none", notifStyle: "glass-modern", radius: "soft", scanlines: false, cornerTicks: false, pointerLight: false },
  },

  // Profissional & Minimalista (12)
  {
    id: "notion-light",
    name: "Notion Paper (Claro)",
    cat: "Profissional",
    tag: "NOTION",
    desc: "Branco editorial limpo com areia quente e azul Notion.",
    bg: "#ffffff",
    surface: "#f7f6f3",
    p: "#2383e2",
    s: "#d9730d",
    t3: "#9065b0",
    mode: "light",
    pack: { uiStyle: "swiss-editorial", font: "inter", bgMode: "solid", bootStyle: "none", notifStyle: "glass-modern", radius: "default", scanlines: false, cornerTicks: false, pointerLight: false },
  },
  {
    id: "notion-dark",
    name: "Notion Charcoal",
    cat: "Profissional",
    tag: "NOTION",
    desc: "Carvão neutro silencioso (#191919) para leitura prolongada.",
    bg: "#191919",
    surface: "#242424",
    p: "#529cca",
    s: "#cb912f",
    t3: "#9a6dd7",
    mode: "dark",
    pack: { uiStyle: "braun-rams", font: "inter", bgMode: "solid", bootStyle: "none", notifStyle: "braun-hardware", radius: "default", scanlines: false, cornerTicks: false, pointerLight: false },
  },
  {
    id: "linear-dark",
    name: "Linear Precision",
    cat: "Profissional",
    tag: "LINEAR",
    desc: "Grafite ultra-preciso com índigo Linear e ciano cirúrgico.",
    bg: "#08090a",
    surface: "#141517",
    p: "#5e6ad2",
    s: "#26b5ce",
    t3: "#a78bfa",
    mode: "dark",
    pack: { uiStyle: "aerospace", font: "inter", bgMode: "swiss-dots", bootStyle: "monolith-slice", notifStyle: "glass-modern", radius: "default", scanlines: false, cornerTicks: false, pointerLight: true },
  },
  {
    id: "vercel-geist",
    name: "Vercel Geist Dark",
    cat: "Profissional",
    tag: "VERCEL",
    desc: "Preto puro, branco cirúrgico e azul elétrico Geist.",
    bg: "#000000",
    surface: "#0a0a0a",
    p: "#ffffff",
    s: "#0070f3",
    t3: "#7928ca",
    mode: "dark",
    pack: { uiStyle: "swiss-editorial", font: "inter", bgMode: "grid", bootStyle: "monolith-slice", notifStyle: "glass-modern", radius: "default", scanlines: false, cornerTicks: false, pointerLight: true },
  },
  {
    id: "vercel-light",
    name: "Geist Pure Light",
    cat: "Profissional",
    tag: "GEIST",
    desc: "Claro minimalista de engenharia em alto contraste.",
    bg: "#fafafa",
    surface: "#ffffff",
    p: "#111111",
    s: "#0070f3",
    t3: "#7928ca",
    mode: "light",
    pack: { uiStyle: "swiss-editorial", font: "inter", bgMode: "swiss-dots", bootStyle: "none", notifStyle: "glass-modern", radius: "default", scanlines: false, cornerTicks: false, pointerLight: false },
  },
  {
    id: "obsidian-minimal",
    name: "Obsidian Minimal Vault",
    cat: "Profissional",
    tag: "OBSIDIAN",
    desc: "Ambiente escuro focado em notas com violeta Obsidian.",
    bg: "#1e1e1e",
    surface: "#262626",
    p: "#8a5cf5",
    s: "#4ec9b0",
    t3: "#f472b6",
    mode: "dark",
    pack: { uiStyle: "braun-rams", font: "inter", bgMode: "solid", bootStyle: "synaptic-pulse", notifStyle: "glass-modern", radius: "default", scanlines: false, cornerTicks: false, pointerLight: true },
  },
  {
    id: "stripe-atlas",
    name: "Stripe Atlas Executive",
    cat: "Profissional",
    tag: "STRIPE",
    desc: "Alabastro financeiro e índigo executivo de precisão.",
    bg: "#f6f9fc",
    surface: "#ffffff",
    p: "#635bff",
    s: "#00a6d6",
    t3: "#0a2540",
    mode: "light",
    pack: { uiStyle: "floating-dock", font: "jakarta", bgMode: "swiss-dots", bootStyle: "none", notifStyle: "glass-modern", radius: "soft", scanlines: false, cornerTicks: false, pointerLight: false },
  },
  {
    id: "raycast-pro",
    name: "Raycast Obsidian Pro",
    cat: "Profissional",
    tag: "RAYCAST",
    desc: "Cinza zinco fosco com coral Raycast e âmbar discreto.",
    bg: "#111113",
    surface: "#18181b",
    p: "#ff6363",
    s: "#f59e0b",
    t3: "#a1a1aa",
    mode: "dark",
    pack: { uiStyle: "floating-dock", font: "inter", bgMode: "solid", bootStyle: "none", notifStyle: "dynamic-island", radius: "soft", scanlines: false, cornerTicks: false, pointerLight: true },
  },
  {
    id: "apple-graphite",
    name: "Cupertino Graphite",
    cat: "Profissional",
    tag: "SPATIAL",
    desc: "Grafite fosco macOS com azul sistema e névoa suave.",
    bg: "#1c1c1e",
    surface: "#242426",
    p: "#0a84ff",
    s: "#64d2ff",
    t3: "#bf5af2",
    mode: "dark",
    pack: { uiStyle: "floating-dock", font: "jakarta", bgMode: "aurora-mesh", bootStyle: "none", notifStyle: "glass-modern", radius: "soft", scanlines: false, cornerTicks: false, pointerLight: true },
  },
  {
    id: "apple-daylight",
    name: "Cupertino Daylight",
    cat: "Profissional",
    tag: "MACOS",
    desc: "Vidro claro macOS (#f5f5f7) com azul sistema.",
    bg: "#f5f5f7",
    surface: "#ffffff",
    p: "#0071e3",
    s: "#5856d6",
    t3: "#34c759",
    mode: "light",
    pack: { uiStyle: "floating-dock", font: "jakarta", bgMode: "solid", bootStyle: "none", notifStyle: "glass-modern", radius: "soft", scanlines: false, cornerTicks: false, pointerLight: false },
  },
  {
    id: "minimal-slate",
    name: "Minimal Zen Slate",
    cat: "Profissional",
    tag: "MINIMAL",
    desc: "Ardósia silenciosa sem distrações para código e foco.",
    bg: "#0d1117",
    surface: "#161b22",
    p: "#58a6ff",
    s: "#3fb950",
    t3: "#d2a8ff",
    mode: "dark",
    pack: { uiStyle: "swiss-editorial", font: "inter", bgMode: "solid", bootStyle: "none", notifStyle: "glass-modern", radius: "default", scanlines: false, cornerTicks: false, pointerLight: false },
  },
  {
    id: "bloomberg-exec",
    name: "Executive Carbon & Brass",
    cat: "Profissional",
    tag: "EXECUTIVE",
    desc: "Carbono editorial com latão dourado e azul aço.",
    bg: "#0e1013",
    surface: "#16191e",
    p: "#d4a359",
    s: "#5b8fb9",
    t3: "#94a3b8",
    mode: "dark",
    pack: { uiStyle: "braun-rams", font: "dm", bgMode: "topography", bootStyle: "monolith-slice", notifStyle: "braun-hardware", radius: "default", scanlines: false, cornerTicks: false, pointerLight: true },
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
    ...(t.pack || {}),
  };
}

export const NOTIF_STYLES = [
  { id: "hud-telemetry", name: "HUD Telemetry", tag: "PADRÃO", desc: "Cantoneira de mira, badge de estado e barra regressiva." },
  { id: "jarvis-holo", name: "JARVIS Hologram", tag: "HOLOGRÁFICO", desc: "Projeção luminosa translúcida com aura radial." },
  { id: "dynamic-island", name: "Dynamic Island", tag: "CÁPSULA", desc: "Pílula orgânica arredondada de alto contraste." },
  { id: "glass-modern", name: "Glass Frosted", tag: "ESPACIAL", desc: "Vidro fosco difuso estilo workstation moderna." },
  { id: "braun-hardware", name: "Braun Hardware", tag: "TÁTIL", desc: "Cartão instrumental sóbrio com iluminação superior." },
  { id: "brutalist-stamp", name: "Brutalist Stamp", tag: "FORTE", desc: "Cantos secos 0px, borda 2px e sombra deslocada." },
  { id: "terminal-log", name: "Terminal Syslog", tag: "DEV", desc: "Formato de registro monoespaçado [O.R.O.S.://MODULO]." },
  { id: "banner", name: "Banner Superior", tag: "CONTEXTUAL", desc: "Faixa horizontal fixada abaixo do header global." },
  { id: "silent", name: "Silencioso", tag: "FOCO", desc: "Registra apenas no sino do header sem pop-ups." },
];

export function wireframeForUiStyle(id) {
  if (id === "floating-dock") {
    return `<svg viewBox="0 0 120 44" style="width:100%;height:42px;"><rect x="3" y="4" width="22" height="36" rx="6" fill="var(--surface-high)" stroke="var(--accent)" stroke-width="1"/><rect x="30" y="4" width="87" height="10" rx="5" fill="var(--surface-high)" stroke="var(--secondary)" stroke-width="1"/><rect x="30" y="18" width="42" height="22" rx="6" fill="var(--surface-high)" stroke="var(--border-strong)"/><rect x="76" y="18" width="41" height="22" rx="6" fill="var(--surface-high)" stroke="var(--border-strong)"/></svg>`;
  }
  if (id === "swiss-editorial") {
    return `<svg viewBox="0 0 120 44" style="width:100%;height:42px;"><line x1="4" y1="6" x2="116" y2="6" stroke="var(--accent)" stroke-width="2"/><line x1="4" y1="20" x2="56" y2="20" stroke="var(--secondary)" stroke-width="1.5"/><line x1="64" y1="20" x2="116" y2="20" stroke="var(--border-strong)" stroke-width="1.5"/><rect x="4" y="26" width="32" height="11" fill="none" stroke="var(--border)" stroke-width="1"/></svg>`;
  }
  if (id === "brutalist") {
    return `<svg viewBox="0 0 120 44" style="width:100%;height:42px;"><rect x="8" y="8" width="48" height="30" fill="var(--border-strong)"/><rect x="4" y="4" width="48" height="30" fill="var(--surface-high)" stroke="var(--accent)" stroke-width="2"/><rect x="66" y="8" width="50" height="30" fill="var(--secondary)"/><rect x="62" y="4" width="50" height="30" fill="var(--surface-high)" stroke="var(--text)" stroke-width="2"/></svg>`;
  }
  if (id === "teenage-op1") {
    return `<svg viewBox="0 0 120 44" style="width:100%;height:42px;"><rect x="4" y="4" width="112" height="36" rx="5" fill="var(--surface-high)" stroke="var(--border-strong)" stroke-width="1.5"/><line x1="8" y1="15" x2="112" y2="15" stroke="var(--border-strong)" stroke-dasharray="3 2"/><rect x="10" y="23" width="30" height="10" rx="5" fill="var(--accent)"/><rect x="45" y="23" width="30" height="10" rx="5" fill="var(--surface)" stroke="var(--border-strong)"/><rect x="80" y="23" width="30" height="10" rx="5" fill="var(--secondary)"/></svg>`;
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
