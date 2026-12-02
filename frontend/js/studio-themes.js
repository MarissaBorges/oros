/* OROS Unified Theme Packs (20), Font Pairings (7), Geometry, Motion & Notification Presets */
(function () {
  function hexToRgb(hex) {
    const clean = String(hex || "").replace("#", "").trim();
    if (clean.length === 3) {
      const r = parseInt(clean[0] + clean[0], 16);
      const g = parseInt(clean[1] + clean[1], 16);
      const b = parseInt(clean[2] + clean[2], 16);
      return `${r}, ${g}, ${b}`;
    }
    if (clean.length !== 6) return "0, 240, 255";
    const num = parseInt(clean, 16);
    if (Number.isNaN(num)) return "0, 240, 255";
    return `${(num >> 16) & 255}, ${(num >> 8) & 255}, ${num & 255}`;
  }

  function makeTheme(cfg) {
    const p = cfg.palette;
    const isLight = cfg.mode === "light";
    return {
      id: cfg.id,
      name: cfg.name,
      subtitle: cfg.subtitle,
      inspiration: cfg.inspiration || "OROS Studio",
      badge: cfg.badge || (isLight ? "LIGHT // STUDIO" : "DARK // HUD"),
      category: cfg.category || "futuristic",
      mode: cfg.mode || "dark",
      defaults: cfg.defaults || {},
      vars: {
        "--bg": p.bg,
        "--bg-elevated": p.elevated,
        "--surface": p.surface,
        "--surface-2": p.surface2 || p.elevated,
        "--surface-hover": p.hover,
        "--surface-glass": p.glass || p.surface,
        "--text": p.text,
        "--text-soft": p.textSoft,
        "--text-muted": p.textMuted,
        "--border": p.border,
        "--border-strong": p.borderStrong,
        "--accent": p.accent,
        "--accent-2": p.accent2,
        "--accent-3": p.accent3 || p.accent2,
        "--accent-rgb": hexToRgb(p.accent),
        "--accent-2-rgb": hexToRgb(p.accent2),
        "--status-success": p.success || "#10b981",
        "--status-warning": p.warning || "#f59e0b",
        "--status-danger": p.danger || "#f43f5e",
        "--status-ai": p.ai || "#a855f7",
        "--shadow": isLight ? "rgba(15, 23, 42, .12)" : "rgba(0, 0, 0, .52)",
      },
    };
  }

  const OROS_THEMES = [
    makeTheme({
      id: "artemis-void",
      name: "Artemis Void",
      subtitle: "Aerospace HUD Translúcido com Auras de Telemetria",
      inspiration: "Artemis-7 Mission Control + Linear",
      badge: "DEFAULT // HUD",
      category: "futuristic",
      mode: "dark",
      palette: {
        bg: "#05070b", elevated: "#0b0f17", surface: "#111723", surface2: "#161f2f", hover: "#1b263a",
        glass: "rgba(13, 17, 25, 0.68)",
        border: "rgba(255, 255, 255, 0.085)", borderStrong: "rgba(0, 240, 255, 0.36)",
        text: "#f1f5f9", textSoft: "#94a3b8", textMuted: "#64748b",
        accent: "#00f0ff", accent2: "#3b82f6", accent3: "#a855f7",
        success: "#10b981", warning: "#f59e0b", danger: "#f43f5e", ai: "#a855f7",
      },
      defaults: {
        font: "space-jetbrains", bgMode: "orbital-blueprint", motion: "fluid-spring",
        bootMode: "synaptic", notificationStyle: "aerospace-alert", radius: "spatial",
        glassBlur: 18, glassOpacity: 68, glowIntensity: 85, scanlines: false, cornerTicks: true, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "midnight",
      name: "Quantum Mint",
      subtitle: "Obsidiana Profunda + Esmeralda Neural",
      inspiration: "OROS Core Original",
      badge: "OROS // MINT",
      category: "futuristic",
      mode: "dark",
      palette: {
        bg: "#080b10", elevated: "#0e121a", surface: "#141924", surface2: "#1a2130", hover: "#212a3d",
        glass: "rgba(14, 18, 26, 0.72)",
        border: "rgba(180, 220, 255, 0.085)", borderStrong: "rgba(123, 244, 199, 0.32)",
        text: "#f1f5f9", textSoft: "#a4b1c6", textMuted: "#6c7a92",
        accent: "#7bf4c7", accent2: "#67b8ff", accent3: "#a855f7",
      },
      defaults: {
        font: "dm", bgMode: "constellation", motion: "fluid-spring",
        bootMode: "synaptic", notificationStyle: "aerospace-alert", radius: "spatial",
        glassBlur: 16, glassOpacity: 72, glowIntensity: 80, scanlines: false, cornerTicks: true, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "monolith-ember",
      name: "Monolith Ember",
      subtitle: "Arquitetura Basáltica com Luz Volumétrica Vermelhão",
      inspiration: "Obsidian Studio Monolith",
      badge: "EDITORIAL // LUX",
      category: "modern",
      mode: "dark",
      palette: {
        bg: "#070606", elevated: "#110e0e", surface: "#171212", surface2: "#211919", hover: "#2a1f1f",
        glass: "rgba(18, 14, 14, 0.74)",
        border: "rgba(255, 255, 255, 0.08)", borderStrong: "rgba(255, 68, 34, 0.44)",
        text: "#f5f2ef", textSoft: "#a8a29e", textMuted: "#78716c",
        accent: "#ff4422", accent2: "#fb923c", accent3: "#e11d48",
        success: "#34d399", warning: "#f59e0b", danger: "#ef4444", ai: "#ff5533",
      },
      defaults: {
        font: "syne-ibm", bgMode: "topography", motion: "cinematic-orbital",
        bootMode: "monolith-slice", notificationStyle: "minimal-glass", radius: "tech",
        glassBlur: 16, glassOpacity: 74, glowIntensity: 90, scanlines: false, cornerTicks: true, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "ind-grid",
      name: "IND.GRID Brutal",
      subtitle: "Precisão Industrial, Grade 1px e Contraste Cirúrgico",
      inspiration: "IND.GRID Techno-Brutalism",
      badge: "SECTOR_7 // RAW",
      category: "monochrome",
      mode: "dark",
      palette: {
        bg: "#020202", elevated: "#0a0a0a", surface: "#101010", surface2: "#171717", hover: "#1e1e1e",
        glass: "rgba(8, 8, 8, 0.86)",
        border: "rgba(255, 255, 255, 0.15)", borderStrong: "rgba(255, 34, 34, 0.65)",
        text: "#ffffff", textSoft: "#b4b4b4", textMuted: "#737373",
        accent: "#ff2222", accent2: "#e5e5e5", accent3: "#f97316",
        success: "#22c55e", warning: "#eab308", danger: "#ff2222", ai: "#ff2222",
      },
      defaults: {
        font: "chakra-fira", bgMode: "brutalist-grid", motion: "snappy-linear",
        bootMode: "brutalist-bios", notificationStyle: "brutalist-strip", radius: "sharp",
        glassBlur: 8, glassOpacity: 86, glowIntensity: 45, scanlines: true, cornerTicks: true, spotlightCards: false,
      },
    }),
    makeTheme({
      id: "solaris-gold",
      name: "Solaris Mark-85",
      subtitle: "Interface Holográfica Dourada Inspirada em J.A.R.V.I.S.",
      inspiration: "Stark Telemetry & Orbital Gold",
      badge: "JARVIS // MK85",
      category: "futuristic",
      mode: "dark",
      palette: {
        bg: "#070604", elevated: "#12100b", surface: "#1a150e", surface2: "#241d13", hover: "#2e2418",
        glass: "rgba(20, 17, 11, 0.72)",
        border: "rgba(251, 191, 36, 0.13)", borderStrong: "rgba(245, 158, 11, 0.48)",
        text: "#fef9ef", textSoft: "#d6c7a9", textMuted: "#8f8166",
        accent: "#f59e0b", accent2: "#38bdf8", accent3: "#fb7185",
        success: "#10b981", warning: "#f59e0b", danger: "#f43f5e", ai: "#fbbf24",
      },
      defaults: {
        font: "space-jetbrains", bgMode: "warp", motion: "fluid-spring",
        bootMode: "artemis-telemetry", notificationStyle: "hologram-pill", radius: "spatial",
        glassBlur: 18, glassOpacity: 72, glowIntensity: 92, scanlines: true, cornerTicks: true, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "catppuccin-mocha",
      name: "Catppuccin Mocha",
      subtitle: "Paleta Pastel Aconchegante com Mauve, Sapphire e Peach",
      inspiration: "Catppuccin Official Mocha",
      badge: "PASTEL // MOCHA",
      category: "modern",
      mode: "dark",
      palette: {
        bg: "#11111b", elevated: "#181825", surface: "#1e1e2e", surface2: "#28283d", hover: "#313244",
        glass: "rgba(30, 30, 46, 0.74)",
        border: "rgba(205, 214, 244, 0.11)", borderStrong: "rgba(203, 166, 247, 0.45)",
        text: "#cdd6f4", textSoft: "#bac2de", textMuted: "#7f849c",
        accent: "#cba6f7", accent2: "#89b4fa", accent3: "#f5c2e7",
        success: "#a6e3a1", warning: "#f9e2af", danger: "#f38ba8", ai: "#cba6f7",
      },
      defaults: {
        font: "outfit-jetbrains", bgMode: "aurora-plasma", motion: "fluid-spring",
        bootMode: "synaptic", notificationStyle: "dynamic-island", radius: "spatial",
        glassBlur: 20, glassOpacity: 74, glowIntensity: 78, scanlines: false, cornerTicks: false, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "catppuccin-frappe",
      name: "Catppuccin Frappé",
      subtitle: "Contraste Suave em Lavanda, Teal e Ardósia Profunda",
      inspiration: "Catppuccin Official Frappé",
      badge: "PASTEL // FRAPPÉ",
      category: "modern",
      mode: "dark",
      palette: {
        bg: "#232634", elevated: "#292c3c", surface: "#303446", surface2: "#3b3f54", hover: "#414559",
        glass: "rgba(48, 52, 70, 0.76)",
        border: "rgba(198, 208, 245, 0.13)", borderStrong: "rgba(129, 200, 190, 0.48)",
        text: "#c6d0f5", textSoft: "#b5bfe2", textMuted: "#838ba7",
        accent: "#81c8be", accent2: "#babbf1", accent3: "#f4b8e4",
        success: "#a6d189", warning: "#e5c890", danger: "#e78284", ai: "#ca9ee6",
      },
      defaults: {
        font: "jakarta-inter", bgMode: "swiss-dots", motion: "fluid-spring",
        bootMode: "synaptic", notificationStyle: "minimal-glass", radius: "spatial",
        glassBlur: 18, glassOpacity: 76, glowIntensity: 65, scanlines: false, cornerTicks: false, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "aether-nebula",
      name: "Aether Nebula",
      subtitle: "Espaço Líquido Arc com Aurora Violeta & Ciano Iridescente",
      inspiration: "Arc Spatial + Cosmic Glass",
      badge: "SPATIAL // ARC",
      category: "modern",
      mode: "dark",
      palette: {
        bg: "#060510", elevated: "#0e0c1f", surface: "#151230", surface2: "#1e1942", hover: "#262052",
        glass: "rgba(18, 15, 38, 0.64)",
        border: "rgba(216, 180, 254, 0.13)", borderStrong: "rgba(168, 85, 247, 0.48)",
        text: "#f8fafc", textSoft: "#c4b5fd", textMuted: "#7c74a8",
        accent: "#a855f7", accent2: "#2dd4bf", accent3: "#ec4899",
        success: "#2dd4bf", warning: "#fbbf24", danger: "#fb7185", ai: "#c084fc",
      },
      defaults: {
        font: "outfit-jetbrains", bgMode: "aurora-plasma", motion: "fluid-spring",
        bootMode: "singularity", notificationStyle: "dynamic-island", radius: "orbital",
        glassBlur: 24, glassOpacity: 64, glowIntensity: 100, scanlines: false, cornerTicks: false, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "tokyo-night",
      name: "Tokyo Cyber",
      subtitle: "Noite Neon de Tóquio em Índigo Elétrico e Violeta Cristal",
      inspiration: "Tokyo Night + Cyber Modern",
      badge: "MODERN // TOKYO",
      category: "modern",
      mode: "dark",
      palette: {
        bg: "#11121d", elevated: "#1a1b26", surface: "#1f2335", surface2: "#292e42", hover: "#333952",
        glass: "rgba(26, 27, 38, 0.74)",
        border: "rgba(122, 162, 247, 0.14)", borderStrong: "rgba(122, 162, 247, 0.46)",
        text: "#c0caf5", textSoft: "#9aa5ce", textMuted: "#565f89",
        accent: "#7aa2f7", accent2: "#bb9af7", accent3: "#7dcfff",
        success: "#9ece6a", warning: "#e0af68", danger: "#f7768e", ai: "#bb9af7",
      },
      defaults: {
        font: "space-jetbrains", bgMode: "constellation", motion: "fluid-spring",
        bootMode: "synaptic", notificationStyle: "hologram-pill", radius: "spatial",
        glassBlur: 18, glassOpacity: 74, glowIntensity: 86, scanlines: false, cornerTicks: true, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "hyper-chrome",
      name: "Liquid Chrome",
      subtitle: "Titânio Líquido Y3K com Reflexos Metálicos e Laser Glacial",
      inspiration: "Y3K Chrome + VisionOS",
      badge: "FUTURE // Y3K",
      category: "futuristic",
      mode: "dark",
      palette: {
        bg: "#07090d", elevated: "#10141c", surface: "#171d28", surface2: "#212938", hover: "#2a3446",
        glass: "rgba(22, 27, 37, 0.66)",
        border: "rgba(226, 232, 240, 0.15)", borderStrong: "rgba(148, 197, 255, 0.50)",
        text: "#f8fafc", textSoft: "#cbd5e1", textMuted: "#64748b",
        accent: "#e2e8f0", accent2: "#38bdf8", accent3: "#94a3b8",
        success: "#34d399", warning: "#fbbf24", danger: "#fb7185", ai: "#38bdf8",
      },
      defaults: {
        font: "syne-ibm", bgMode: "orbital-blueprint", motion: "cinematic-orbital",
        bootMode: "artemis-telemetry", notificationStyle: "dynamic-island", radius: "orbital",
        glassBlur: 24, glassOpacity: 66, glowIntensity: 82, scanlines: false, cornerTicks: true, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "vapor-horizon",
      name: "Synth Horizon",
      subtitle: "Horizonte Retro-Futurista em Magenta Laser & Ciano Quântico",
      inspiration: "Outrun Grid + Blade Runner",
      badge: "FUTURE // SYNTH",
      category: "futuristic",
      mode: "dark",
      palette: {
        bg: "#090414", elevated: "#140826", surface: "#1c0d36", surface2: "#28134a", hover: "#33195e",
        glass: "rgba(22, 10, 42, 0.68)",
        border: "rgba(255, 46, 151, 0.18)", borderStrong: "rgba(255, 46, 151, 0.52)",
        text: "#fdf4ff", textSoft: "#e9d5ff", textMuted: "#9d7cc4",
        accent: "#ff2e97", accent2: "#00f5d4", accent3: "#fee440",
        success: "#00f5d4", warning: "#fee440", danger: "#ff2e97", ai: "#ff2e97",
      },
      defaults: {
        font: "chakra-fira", bgMode: "cyber-horizon", motion: "fluid-spring",
        bootMode: "tesseract", notificationStyle: "hologram-pill", radius: "spatial",
        glassBlur: 18, glassOpacity: 68, glowIntensity: 105, scanlines: true, cornerTicks: true, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "bio-matrix",
      name: "Bio-Synapse",
      subtitle: "Rede Neural Fosforescente em Esmeralda & Obsidiana",
      inspiration: "Cybernetic Cortex",
      badge: "NEURAL // BIO",
      category: "futuristic",
      mode: "dark",
      palette: {
        bg: "#030806", elevated: "#08130f", surface: "#0c1d16", surface2: "#122920", hover: "#17352a",
        glass: "rgba(9, 22, 17, 0.72)",
        border: "rgba(16, 185, 129, 0.15)", borderStrong: "rgba(0, 255, 170, 0.45)",
        text: "#ecfdf5", textSoft: "#86efac", textMuted: "#4d7c6b",
        accent: "#00ffaa", accent2: "#06b6d4", accent3: "#a3e635",
        success: "#00ffaa", warning: "#facc15", danger: "#fb7185", ai: "#34d399",
      },
      defaults: {
        font: "chakra-fira", bgMode: "biolum", motion: "snappy-linear",
        bootMode: "decrypt", notificationStyle: "aerospace-alert", radius: "tech",
        glassBlur: 14, glassOpacity: 72, glowIntensity: 88, scanlines: true, cornerTicks: true, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "mono-obsidian",
      name: "Mono Obsidian",
      subtitle: "Monocromático Puro em Preto Absoluto, Branco Óptico e Prata",
      inspiration: "Nothing OS + Leica Minimal",
      badge: "MONO // 01",
      category: "monochrome",
      mode: "dark",
      palette: {
        bg: "#040404", elevated: "#0c0c0c", surface: "#121212", surface2: "#1b1b1b", hover: "#242424",
        glass: "rgba(15, 15, 15, 0.78)",
        border: "rgba(255, 255, 255, 0.11)", borderStrong: "rgba(255, 255, 255, 0.42)",
        text: "#fafafa", textSoft: "#a3a3a3", textMuted: "#666666",
        accent: "#ffffff", accent2: "#a3a3a3", accent3: "#d4d4d4",
        success: "#e5e5e5", warning: "#d4d4d4", danger: "#a3a3a3", ai: "#ffffff",
      },
      defaults: {
        font: "jakarta-inter", bgMode: "swiss-dots", motion: "snappy-linear",
        bootMode: "monolith-slice", notificationStyle: "minimal-glass", radius: "tech",
        glassBlur: 16, glassOpacity: 78, glowIntensity: 35, scanlines: false, cornerTicks: true, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "nordic-minimal",
      name: "Nordic Frost",
      subtitle: "Foco Silencioso em Ardósia Ártica e Gelo Ciano",
      inspiration: "Nord + Linear Minimal",
      badge: "MINIMAL // NORD",
      category: "minimal",
      mode: "dark",
      palette: {
        bg: "#12161f", elevated: "#1a202c", surface: "#202736", surface2: "#283142", hover: "#303b4f",
        glass: "rgba(28, 34, 46, 0.76)",
        border: "rgba(216, 222, 233, 0.10)", borderStrong: "rgba(136, 192, 208, 0.42)",
        text: "#eceff4", textSoft: "#b8c2d1", textMuted: "#7b88a1",
        accent: "#88c0d0", accent2: "#81a1c1", accent3: "#b48ead",
        success: "#a3be8c", warning: "#ebcb8b", danger: "#bf616a", ai: "#b48ead",
      },
      defaults: {
        font: "jakarta-inter", bgMode: "none", motion: "snappy-linear",
        bootMode: "none", notificationStyle: "minimal-glass", radius: "tech",
        glassBlur: 16, glassOpacity: 76, glowIntensity: 42, scanlines: false, cornerTicks: false, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "arch-abyss",
      name: "Arch Deep Abyss",
      subtitle: "Azul Arch Linux Oficial + Grafite Cirúrgico",
      inspiration: "Arch Linux + Hyprland",
      badge: "ARCH // LINUX",
      category: "futuristic",
      mode: "dark",
      palette: {
        bg: "#070b10", elevated: "#0c121b", surface: "#111a26", surface2: "#172333", hover: "#1e2e42",
        glass: "rgba(12, 18, 27, 0.74)",
        border: "rgba(23, 147, 209, 0.15)", borderStrong: "rgba(45, 178, 255, 0.42)",
        text: "#edf4fb", textSoft: "#9bb0c8", textMuted: "#627890",
        accent: "#2db2ff", accent2: "#5ce1e6", accent3: "#818cf8",
      },
      defaults: {
        font: "space-jetbrains", bgMode: "orbital-blueprint", motion: "snappy-linear",
        bootMode: "kernel", notificationStyle: "aerospace-alert", radius: "tech",
        glassBlur: 16, glassOpacity: 74, glowIntensity: 78, scanlines: false, cornerTicks: true, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "phosphor",
      name: "Phosphor CRT P31",
      subtitle: "Terminal Clássico + Fósforo Verde de Alto Contraste",
      inspiration: "Retro Terminal P31",
      badge: "CRT // P31",
      category: "futuristic",
      mode: "dark",
      palette: {
        bg: "#050a06", elevated: "#09120b", surface: "#0e1b11", surface2: "#132618", hover: "#1a3320",
        glass: "rgba(9, 18, 11, 0.80)",
        border: "rgba(74, 255, 128, 0.14)", borderStrong: "rgba(78, 255, 136, 0.44)",
        text: "#e7ffec", textSoft: "#96c7a0", textMuted: "#588362",
        accent: "#4eff88", accent2: "#a6ff4d", accent3: "#22d3ee",
      },
      defaults: {
        font: "mono", bgMode: "matrix", motion: "snappy-linear",
        bootMode: "kernel", notificationStyle: "brutalist-strip", radius: "sharp",
        glassBlur: 10, glassOpacity: 80, glowIntensity: 70, scanlines: true, cornerTicks: true, spotlightCards: false,
      },
    }),
    makeTheme({
      id: "crimson",
      name: "Crimson Tactical",
      subtitle: "Carbono + Rubi de Precisão Operacional",
      inspiration: "Tactical OPS HUD",
      badge: "TACTICAL // OPS",
      category: "modern",
      mode: "dark",
      palette: {
        bg: "#0c0709", elevated: "#150c10", surface: "#1e1116", surface2: "#28171e", hover: "#351e27",
        glass: "rgba(21, 12, 16, 0.74)",
        border: "rgba(255, 92, 128, 0.14)", borderStrong: "rgba(255, 84, 120, 0.44)",
        text: "#fff1f4", textSoft: "#caa7b2", textMuted: "#8a6873",
        accent: "#ff5478", accent2: "#ff9e64", accent3: "#c084fc",
      },
      defaults: {
        font: "chakra-fira", bgMode: "radar", motion: "snappy-linear",
        bootMode: "radar", notificationStyle: "aerospace-alert", radius: "tech",
        glassBlur: 16, glassOpacity: 74, glowIntensity: 82, scanlines: false, cornerTicks: true, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "quantum",
      name: "Quantum Cyan",
      subtitle: "Ciano Holográfico + Cobalto Profundo",
      inspiration: "Quantum Interface",
      badge: "QUANTUM // 02",
      category: "futuristic",
      mode: "dark",
      palette: {
        bg: "#050912", elevated: "#0a1120", surface: "#0f192d", surface2: "#15233d", hover: "#1c2e4f",
        glass: "rgba(10, 17, 32, 0.70)",
        border: "rgba(0, 232, 255, 0.12)", borderStrong: "rgba(24, 230, 255, 0.42)",
        text: "#eaf6ff", textSoft: "#99b4d4", textMuted: "#5d7698",
        accent: "#18e6ff", accent2: "#6c7bff", accent3: "#a855f7",
      },
      defaults: {
        font: "space-jetbrains", bgMode: "lorenz", motion: "fluid-spring",
        bootMode: "dyson", notificationStyle: "hologram-pill", radius: "spatial",
        glassBlur: 18, glassOpacity: 70, glowIntensity: 88, scanlines: false, cornerTicks: true, spotlightCards: true,
      },
    }),
    makeTheme({
      id: "mono-paper",
      name: "Swiss Alabaster",
      subtitle: "Minimalismo Suíço Claro em Papel Fosco e Tinta Grafite",
      inspiration: "Dieter Rams + Swiss Editorial",
      badge: "MINIMAL // LIGHT",
      category: "minimal",
      mode: "light",
      palette: {
        bg: "#f2f1ec", elevated: "#e8e6df", surface: "#ffffff", surface2: "#eceae2", hover: "#e2dfd5",
        glass: "rgba(255, 255, 255, 0.80)",
        border: "rgba(15, 23, 42, 0.10)", borderStrong: "rgba(15, 23, 42, 0.32)",
        text: "#0f172a", textSoft: "#475569", textMuted: "#64748b",
        accent: "#111827", accent2: "#3b82f6", accent3: "#6366f1",
        success: "#059669", warning: "#d97706", danger: "#dc2626", ai: "#4f46e5",
      },
      defaults: {
        font: "jakarta-inter", bgMode: "swiss-dots", motion: "snappy-linear",
        bootMode: "monolith-slice", notificationStyle: "minimal-glass", radius: "tech",
        glassBlur: 18, glassOpacity: 82, glowIntensity: 28, scanlines: false, cornerTicks: false, spotlightCards: false,
      },
    }),
    makeTheme({
      id: "paper",
      name: "Warm Paper Studio",
      subtitle: "Editorial Claro em Linho Quente + Oliva",
      inspiration: "Editorial Atelier",
      badge: "EDITORIAL // LIGHT",
      category: "minimal",
      mode: "light",
      palette: {
        bg: "#f2eee6", elevated: "#faf7f1", surface: "#ffffff", surface2: "#eae4d8", hover: "#e2dacb",
        glass: "rgba(255, 253, 248, 0.82)",
        border: "rgba(38, 34, 24, 0.11)", borderStrong: "rgba(38, 34, 24, 0.24)",
        text: "#1e1c16", textSoft: "#575247", textMuted: "#847e71",
        accent: "#2d6a4f", accent2: "#b07d3b", accent3: "#7c3aed",
      },
      defaults: {
        font: "dm", bgMode: "zen", motion: "fluid-spring",
        bootMode: "none", notificationStyle: "minimal-glass", radius: "spatial",
        glassBlur: 16, glassOpacity: 82, glowIntensity: 32, scanlines: false, cornerTicks: false, spotlightCards: false,
      },
    }),
  ];

  const OROS_FONT_PAIRINGS = [
    {
      id: "space-jetbrains",
      name: "Space Grotesk + JetBrains Mono",
      tag: "Aerospace Precision",
      display: "'Space Grotesk', sans-serif",
      sans: "'Inter', 'Space Grotesk', sans-serif",
      serif: "'Space Grotesk', sans-serif",
      mono: "'JetBrains Mono', monospace",
      sample: "SYNAPSE ORBITAL 01",
    },
    {
      id: "syne-ibm",
      name: "Syne + IBM Plex Mono",
      tag: "Monolith Editorial",
      display: "'Syne', sans-serif",
      sans: "'Plus Jakarta Sans', sans-serif",
      serif: "'Syne', sans-serif",
      mono: "'IBM Plex Mono', monospace",
      sample: "WE SHAPE WHAT ENDURES",
    },
    {
      id: "chakra-fira",
      name: "Chakra Petch + Fira Code",
      tag: "Industrial Techno",
      display: "'Chakra Petch', sans-serif",
      sans: "'Chakra Petch', sans-serif",
      serif: "'Chakra Petch', sans-serif",
      mono: "'Fira Code', monospace",
      sample: "STRUCTURE OVER CHAOS",
    },
    {
      id: "outfit-jetbrains",
      name: "Outfit + JetBrains Mono",
      tag: "Spatial Modern",
      display: "'Outfit', sans-serif",
      sans: "'Outfit', sans-serif",
      serif: "'Outfit', sans-serif",
      mono: "'JetBrains Mono', monospace",
      sample: "AETHER NEURAL SPACE",
    },
    {
      id: "jakarta-inter",
      name: "Plus Jakarta + Inter",
      tag: "Linear Minimal",
      display: "'Plus Jakarta Sans', sans-serif",
      sans: "'Inter', sans-serif",
      serif: "'Plus Jakarta Sans', sans-serif",
      mono: "'JetBrains Mono', monospace",
      sample: "Clarity & Focus",
    },
    {
      id: "dm",
      name: "DM Sans + Instrument Serif",
      tag: "Editorial Clássico",
      display: "'Instrument Serif', Georgia, serif",
      sans: "'DM Sans', 'Inter', sans-serif",
      serif: "'Instrument Serif', Georgia, serif",
      mono: "'JetBrains Mono', monospace",
      sample: "OROS Command Deck",
    },
    {
      id: "mono",
      name: "JetBrains Mono Full",
      tag: "Engenharia Pura",
      display: "'JetBrains Mono', monospace",
      sans: "'JetBrains Mono', monospace",
      serif: "'JetBrains Mono', monospace",
      mono: "'JetBrains Mono', monospace",
      sample: "SYS_ONLINE // LOCAL",
    },
  ];

  const OROS_GEOMETRIES = [
    { id: "sharp", label: "Brutal (2px)", card: "2px", control: "2px", pill: "2px" },
    { id: "tech", label: "Tech (10px)", card: "10px", control: "8px", pill: "8px" },
    { id: "spatial", label: "Spatial (16px)", card: "16px", control: "12px", pill: "999px" },
    { id: "orbital", label: "Orbital (24px)", card: "24px", control: "16px", pill: "999px" },
  ];

  const OROS_MOTIONS = [
    { id: "fluid-spring", name: "Fluid Spring", desc: "Molas orgânicas estilo Arc & VisionOS com resposta elástica suave.", duration: "340ms", ease: "cubic-bezier(0.16, 1, 0.3, 1)", lift: "-2px" },
    { id: "snappy-linear", name: "Snappy Linear", desc: "Transições ultrarrápidas e cirúrgicas estilo Linear & Raycast.", duration: "160ms", ease: "cubic-bezier(0.22, 1, 0.36, 1)", lift: "-1px" },
    { id: "cinematic-orbital", name: "Cinematic Orbital", desc: "Desaceleração dramática e entrada cinematográfica de painéis.", duration: "540ms", ease: "cubic-bezier(0.19, 1, 0.22, 1)", lift: "-3px" },
    { id: "reduced-focus", name: "Focus Minimal", desc: "Animações mínimas e instantâneas para foco absoluto.", duration: "60ms", ease: "linear", lift: "0px" },
  ];

  const OROS_NOTIFICATION_STYLES = [
    { id: "aerospace-alert", name: "Aerospace HUD", desc: "Cartão translúcido com brilho de status, código técnico e barra de decaimento." },
    { id: "hologram-pill", name: "Hologram Pill", desc: "Cápsula flutuante luminosa com aura neon e pulso lateral." },
    { id: "dynamic-island", name: "Dynamic Island", desc: "Ilha expansível ultra-suave com contraste profundo e ícone em destaque." },
    { id: "brutalist-strip", name: "IND.GRID Strip", desc: "Faixa industrial de borda seca, índice técnico e marcação lateral." },
    { id: "minimal-glass", name: "Monolith Glass", desc: "Vidro fumê editorial limpo com fio luminoso lateral." },
  ];

  const OROS_ACCENT_SWATCHES = [
    "#00f0ff", "#7bf4c7", "#3b82f6", "#cba6f7", "#a855f7",
    "#ff4422", "#ff2222", "#f59e0b", "#00ffaa", "#81c8be", "#ff2e97", "#ffffff",
  ];

  const LEGACY_THEME_MAP = {
    solaris: "solaris-gold",
    singularity: "aether-nebula",
    tokyo: "tokyo-night",
    nordic: "nordic-minimal",
    alabaster: "mono-paper",
    aurora: "midnight",
  };

  function getThemeById(id) {
    const mapped = LEGACY_THEME_MAP[id] || id;
    return OROS_THEMES.find((t) => t.id === mapped) || OROS_THEMES[0];
  }

  const FONT_GOOGLE_URLS = {
    "syne-ibm": "https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700&family=Syne:wght@500;600;700;800&display=swap",
    "chakra-fira": "https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@400;500;600;700&family=Fira+Code:wght@400;500;600&display=swap",
    "outfit-jetbrains": "https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600;700&display=swap",
    "jakarta-inter": "https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap",
    dm: "https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Instrument+Serif:ital@0;1&display=swap",
  };
  const loadedFonts = new Set(["space-jetbrains", "mono"]);

  function ensureFontLoaded(fontId) {
    if (!fontId || loadedFonts.has(fontId)) return;
    const href = FONT_GOOGLE_URLS[fontId];
    loadedFonts.add(fontId);
    if (!href || typeof document === "undefined") return;
    if (document.querySelector(`link[data-oros-font="${fontId}"]`)) return;
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = href;
    link.dataset.orosFont = fontId;
    document.head.appendChild(link);
  }

  function applyThemePack(themeId, opts = {}) {
    const theme = getThemeById(themeId);
    const root = document.documentElement;
    root.dataset.theme = theme.id;
    root.dataset.colorMode = theme.mode;

    Object.entries(theme.vars).forEach(([k, v]) => root.style.setProperty(k, v));

    if (opts.accentOverride) {
      root.style.setProperty("--accent", opts.accentOverride);
      root.style.setProperty("--accent-rgb", hexToRgb(opts.accentOverride));
    }
    if (opts.accent2Override) {
      root.style.setProperty("--accent-2", opts.accent2Override);
      root.style.setProperty("--accent-2-rgb", hexToRgb(opts.accent2Override));
    }

    const accentRgb = root.style.getPropertyValue("--accent-rgb") || "0, 240, 255";
    root.style.setProperty("--accent-glow", `rgba(${accentRgb}, .28)`);

    // Glass blur, opacity, glow intensity & UI scale
    const blur = Number.isFinite(opts.glassBlur) ? opts.glassBlur : (theme.defaults.glassBlur ?? 18);
    const opacity = Number.isFinite(opts.glassOpacity) ? opts.glassOpacity : (theme.defaults.glassOpacity ?? 72);
    const glow = Number.isFinite(opts.glowIntensity) ? opts.glowIntensity : (theme.defaults.glowIntensity ?? 85);
    const uiScale = Number.isFinite(opts.uiScale) ? opts.uiScale : 100;

    root.style.setProperty("--glass-blur", `${blur}px`);
    root.style.setProperty("--glass-opacity", `${Math.max(0.35, Math.min(0.96, opacity / 100)).toFixed(2)}`);
    root.style.setProperty("--glow-intensity", `${Math.max(0, Math.min(1.4, glow / 100)).toFixed(2)}`);
    root.style.setProperty("--ui-scale", `${Math.max(0.9, Math.min(1.12, uiScale / 100)).toFixed(2)}`);

    // Geometry radius
    const geoMap = { balanced: "spatial", soft: "orbital" };
    const geoId = geoMap[opts.radius] || opts.radius || theme.defaults.radius || "spatial";
    const geo = OROS_GEOMETRIES.find((g) => g.id === geoId) || OROS_GEOMETRIES[2];
    root.style.setProperty("--ui-radius", geo.card);
    root.style.setProperty("--ui-radius-control", geo.control);
    root.style.setProperty("--ui-radius-pill", geo.pill);

    // Typography pairing
    const fontLegacy = { inter: "jakarta-inter", system: "jakarta-inter" };
    const fontId = fontLegacy[opts.font] || opts.font || theme.defaults.font || "space-jetbrains";
    ensureFontLoaded(fontId);
    const fp = OROS_FONT_PAIRINGS.find((f) => f.id === fontId) || OROS_FONT_PAIRINGS[0];
    root.style.setProperty("--font-display", fp.display);
    root.style.setProperty("--sans", fp.sans);
    root.style.setProperty("--serif", fp.serif);
    root.style.setProperty("--mono", fp.mono);

    // Motion preset
    const motion = OROS_MOTIONS.find((m) => m.id === opts.motion) || OROS_MOTIONS[0];
    root.style.setProperty("--motion-duration", motion.duration);
    root.style.setProperty("--motion-ease", motion.ease);
    root.style.setProperty("--motion-lift", motion.lift);
    root.dataset.motion = motion.id;

    // HUD effect flags on body/root
    root.dataset.cornerTicks = opts.cornerTicks !== false ? "on" : "off";
    root.dataset.spotlight = opts.spotlightCards !== false ? "on" : "off";
    root.dataset.scanlines = opts.scanlines ? "on" : "off";

    window.orosBgRefreshColors?.();
    return theme;
  }

  window.OROS_THEMES = OROS_THEMES;
  window.OROS_FONT_PAIRINGS = OROS_FONT_PAIRINGS;
  window.OROS_GEOMETRIES = OROS_GEOMETRIES;
  window.OROS_MOTIONS = OROS_MOTIONS;
  window.OROS_NOTIFICATION_STYLES = OROS_NOTIFICATION_STYLES;
  window.OROS_ACCENT_SWATCHES = OROS_ACCENT_SWATCHES;
  window.getOrosThemeById = getThemeById;
  window.applyOrosTheme = applyThemePack;
  window.orosHexToRgb = hexToRgb;
})();
