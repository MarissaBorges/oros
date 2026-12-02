export type ThemePackId =
  | 'artemis-void'
  | 'monolith-ember'
  | 'ind-grid'
  | 'aether-nebula'
  | 'solaris-gold'
  | 'bio-matrix'
  | 'catppuccin-mocha'
  | 'catppuccin-frappe'
  | 'mono-obsidian'
  | 'mono-paper'
  | 'nordic-minimal'
  | 'tokyo-night'
  | 'hyper-chrome'
  | 'vapor-horizon';

export type ThemeCategory = 'futuristic' | 'minimal' | 'monochrome' | 'modern';

export type BackgroundId =
  | 'orbital-blueprint'
  | 'starfield-warp'
  | 'neural-mesh'
  | 'topographic-flow'
  | 'aurora-plasma'
  | 'brutalist-grid'
  | 'cyber-horizon'
  | 'swiss-dots'
  | 'void-minimal';

export type FontPairingId =
  | 'space-jetbrains'
  | 'syne-ibm'
  | 'chakra-fira'
  | 'outfit-jetbrains'
  | 'jakarta-inter';

export type MotionPresetId =
  | 'fluid-spring'
  | 'snappy-linear'
  | 'cinematic-orbital'
  | 'reduced-focus';

export type LoaderStyleId =
  | 'synaptic-awakening'
  | 'artemis-telemetry'
  | 'monolith-slice'
  | 'brutalist-bios'
  | 'none';

export type NotificationStyleId =
  | 'hologram-pill'
  | 'aerospace-alert'
  | 'brutalist-strip'
  | 'dynamic-island'
  | 'minimal-glass';

export type NotificationPosition = 'top-right' | 'top-center' | 'bottom-right';

export type SurfaceGeometry = 'sharp' | 'tech' | 'spatial' | 'orbital';

export type CognitiveState = 'idle' | 'listening' | 'processing' | 'speaking';

export interface ThemePalette {
  bgVoid: string;
  bgElevated: string;
  surfaceGlass: string;
  surfaceHover: string;
  borderSubtle: string;
  borderStrong: string;
  textPrimary: string;
  textSecondary: string;
  textMuted: string;
  accentPrimary: string;
  accentSecondary: string;
  accentTertiary: string;
  statusSuccess: string;
  statusWarning: string;
  statusDanger: string;
  statusAi: string;
}

export interface ThemePack {
  id: ThemePackId;
  name: string;
  tagline: string;
  inspiration: string;
  badge: string;
  category: ThemeCategory;
  mode: 'dark' | 'light';
  palette: ThemePalette;
  defaults: {
    fontPairing: FontPairingId;
    background: BackgroundId;
    motion: MotionPresetId;
    loader: LoaderStyleId;
    notificationStyle: NotificationStyleId;
    geometry: SurfaceGeometry;
    glassBlur: number;
    glassOpacity: number;
    glowIntensity: number;
    scanlines: boolean;
    cornerTicks: boolean;
    spotlightCards: boolean;
  };
  coreIdleOverride?: {
    primary: string;
    secondary: string;
  };
}

export interface IdentityConfig {
  assistantName: string;
  assistantTagline: string;
  userName: string;
  userRole: string;
  welcomeGreeting: string;
  welcomeManifesto: string;
  showBootOnLoad: boolean;
}

export interface OrosCustomizationState {
  themePackId: ThemePackId;
  customAccentPrimary: string | null;
  customAccentSecondary: string | null;
  fontPairing: FontPairingId;
  uiScale: number;
  background: BackgroundId;
  backgroundIntensity: number;
  motion: MotionPresetId;
  animationSpeed: number;
  loader: LoaderStyleId;
  notificationStyle: NotificationStyleId;
  notificationPosition: NotificationPosition;
  geometry: SurfaceGeometry;
  glassBlur: number;
  glassOpacity: number;
  glowIntensity: number;
  scanlines: boolean;
  cornerTicks: boolean;
  spotlightCards: boolean;
  soundEnabled: boolean;
  syncCoreToTheme: boolean;
  identity: IdentityConfig;
}
