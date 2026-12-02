import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';
import {
  BackgroundId,
  FontPairingId,
  IdentityConfig,
  LoaderStyleId,
  MotionPresetId,
  NotificationPosition,
  NotificationStyleId,
  OrosCustomizationState,
  SurfaceGeometry,
  ThemePack,
  ThemePackId,
} from '../libraries/themes/types';
import { GEOMETRY_RADIUS_MAP, THEME_PACKS } from '../libraries/themes/themePacks';
import { FONT_PAIRINGS } from '../libraries/typography/fontLibrary';
import { MOTION_PRESETS, MotionPreset } from '../libraries/animations/motionLibrary';
import { soundEngine } from '../libraries/audio/soundEngine';

const STORAGE_KEY = 'oros.workspace.customization.v2';

export const DEFAULT_IDENTITY: IdentityConfig = {
  assistantName: 'OROS',
  assistantTagline: 'SYNAPSE-ASTRO // v5.2',
  userName: 'Comandante',
  userRole: 'Arquiteto Principal',
  welcomeGreeting: 'Sistemas neurais alinhados. Bem-vindo de volta',
  welcomeManifesto: 'Estrutura sobre o caos. Cada ideia conectada, cada missão sob controle.',
  showBootOnLoad: true,
};

function buildStateFromPack(packId: ThemePackId, existingIdentity?: IdentityConfig): OrosCustomizationState {
  const pack = THEME_PACKS[packId];
  return {
    themePackId: packId,
    customAccentPrimary: null,
    customAccentSecondary: null,
    fontPairing: pack.defaults.fontPairing,
    uiScale: 1,
    background: pack.defaults.background,
    backgroundIntensity: 0.85,
    motion: pack.defaults.motion,
    animationSpeed: 1,
    loader: pack.defaults.loader,
    notificationStyle: pack.defaults.notificationStyle,
    notificationPosition: 'top-right',
    geometry: pack.defaults.geometry,
    glassBlur: pack.defaults.glassBlur,
    glassOpacity: pack.defaults.glassOpacity,
    glowIntensity: pack.defaults.glowIntensity,
    scanlines: pack.defaults.scanlines,
    cornerTicks: pack.defaults.cornerTicks,
    spotlightCards: pack.defaults.spotlightCards,
    soundEnabled: true,
    syncCoreToTheme: true,
    identity: existingIdentity ?? DEFAULT_IDENTITY,
  };
}

interface CustomizationContextValue {
  config: OrosCustomizationState;
  activePack: ThemePack;
  activeMotion: MotionPreset;
  resolvedAccentPrimary: string;
  resolvedAccentSecondary: string;
  bootPreviewVersion: number;
  applyThemePack: (packId: ThemePackId) => void;
  updateConfig: (patch: Partial<OrosCustomizationState>) => void;
  updateIdentity: (patch: Partial<IdentityConfig>) => void;
  triggerBootPreview: () => void;
  resetCustomization: () => void;
  exportPresetJson: () => string;
  importPresetJson: (raw: string) => boolean;
}

const CustomizationContext = createContext<CustomizationContextValue | null>(null);

function hexToRgba(hex: string, alpha: number): string {
  const clean = hex.replace('#', '');
  if (clean.length !== 6) return `rgba(0, 240, 255, ${alpha})`;
  const num = parseInt(clean, 16);
  const r = (num >> 16) & 255;
  const g = (num >> 8) & 255;
  const b = num & 255;
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function adjustGlassRgba(rgba: string, opacity: number): string {
  const match = rgba.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
  if (!match) return rgba;
  return `rgba(${match[1]}, ${match[2]}, ${match[3]}, ${opacity.toFixed(2)})`;
}

export const CustomizationProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [config, setConfig] = useState<OrosCustomizationState>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved) as Partial<OrosCustomizationState>;
        const packId: ThemePackId =
          parsed.themePackId && THEME_PACKS[parsed.themePackId]
            ? parsed.themePackId
            : 'artemis-void';
        const base = buildStateFromPack(packId);
        return {
          ...base,
          ...parsed,
          identity: { ...DEFAULT_IDENTITY, ...(parsed.identity ?? {}) },
        };
      }
    } catch {
      // ignore invalid storage
    }
    return buildStateFromPack('artemis-void');
  });

  const [bootPreviewVersion, setBootPreviewVersion] = useState(0);

  const activePack = THEME_PACKS[config.themePackId] ?? THEME_PACKS['artemis-void'];
  const activeMotion = MOTION_PRESETS[config.motion] ?? MOTION_PRESETS['fluid-spring'];
  const resolvedAccentPrimary = config.customAccentPrimary ?? activePack.palette.accentPrimary;
  const resolvedAccentSecondary = config.customAccentSecondary ?? activePack.palette.accentSecondary;

  // Sync audio engine
  useEffect(() => {
    soundEngine.enabled = config.soundEnabled;
  }, [config.soundEnabled]);

  // Persist to localStorage
  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(config));
    } catch {
      // ignore storage quota errors
    }
  }, [config]);

  // Inject dynamic CSS custom properties onto :root
  useEffect(() => {
    const root = document.documentElement;
    const p = activePack.palette;
    const fonts = FONT_PAIRINGS[config.fontPairing] ?? FONT_PAIRINGS['space-jetbrains'];
    const geom = GEOMETRY_RADIUS_MAP[config.geometry] ?? GEOMETRY_RADIUS_MAP.spatial;

    root.setAttribute('data-theme-mode', activePack.mode);

    root.style.setProperty('--oros-bg-void', p.bgVoid);
    root.style.setProperty('--oros-bg-elevated', p.bgElevated);
    root.style.setProperty('--oros-surface-glass', adjustGlassRgba(p.surfaceGlass, config.glassOpacity));
    root.style.setProperty(
      '--oros-surface-hover',
      adjustGlassRgba(p.surfaceHover, Math.min(0.96, config.glassOpacity + 0.1))
    );
    root.style.setProperty('--oros-border-subtle', p.borderSubtle);
    root.style.setProperty('--oros-border-strong', hexToRgba(resolvedAccentPrimary, 0.42));
    root.style.setProperty('--oros-text-primary', p.textPrimary);
    root.style.setProperty('--oros-text-secondary', p.textSecondary);
    root.style.setProperty('--oros-text-muted', p.textMuted);
    root.style.setProperty('--oros-accent-primary', resolvedAccentPrimary);
    root.style.setProperty('--oros-accent-secondary', resolvedAccentSecondary);
    root.style.setProperty('--oros-accent-tertiary', p.accentTertiary);
    root.style.setProperty('--oros-status-success', p.statusSuccess);
    root.style.setProperty('--oros-status-warning', p.statusWarning);
    root.style.setProperty('--oros-status-danger', p.statusDanger);
    root.style.setProperty('--oros-status-ai', p.statusAi);

    root.style.setProperty('--oros-font-display', fonts.display);
    root.style.setProperty('--oros-font-sans', fonts.sans);
    root.style.setProperty('--oros-font-mono', fonts.mono);

    root.style.setProperty('--oros-radius-card', geom.card);
    root.style.setProperty('--oros-radius-control', geom.control);
    root.style.setProperty('--oros-radius-pill', geom.pill);
    root.style.setProperty('--oros-glass-blur', `${config.glassBlur}px`);
    root.style.setProperty('--oros-glow-intensity', String(config.glowIntensity));
    root.style.setProperty('--oros-ui-scale', String(config.uiScale));
    root.style.fontSize = `${Math.round(config.uiScale * 16)}px`;
  }, [activePack, config, resolvedAccentPrimary, resolvedAccentSecondary]);

  const applyThemePack = (packId: ThemePackId) => {
    soundEngine.playClick();
    setConfig((prev) => ({
      ...buildStateFromPack(packId, prev.identity),
      soundEnabled: prev.soundEnabled,
      notificationPosition: prev.notificationPosition,
      uiScale: prev.uiScale,
    }));
  };

  const updateConfig = (patch: Partial<OrosCustomizationState>) => {
    setConfig((prev) => ({ ...prev, ...patch }));
  };

  const updateIdentity = (patch: Partial<IdentityConfig>) => {
    setConfig((prev) => ({
      ...prev,
      identity: { ...prev.identity, ...patch },
    }));
  };

  const triggerBootPreview = () => {
    soundEngine.playPing();
    setBootPreviewVersion((v) => v + 1);
  };

  const resetCustomization = () => {
    soundEngine.playClick();
    setConfig(buildStateFromPack('artemis-void', DEFAULT_IDENTITY));
  };

  const exportPresetJson = () => JSON.stringify(config, null, 2);

  const importPresetJson = (raw: string): boolean => {
    try {
      const parsed = JSON.parse(raw) as Partial<OrosCustomizationState>;
      const packId: ThemePackId =
        parsed.themePackId && THEME_PACKS[parsed.themePackId]
          ? parsed.themePackId
          : config.themePackId;
      setConfig((prev) => ({
        ...buildStateFromPack(packId, prev.identity),
        ...parsed,
        identity: { ...prev.identity, ...(parsed.identity ?? {}) },
      }));
      soundEngine.playNotify('success');
      return true;
    } catch {
      return false;
    }
  };

  const value = useMemo(
    () => ({
      config,
      activePack,
      activeMotion,
      resolvedAccentPrimary,
      resolvedAccentSecondary,
      bootPreviewVersion,
      applyThemePack,
      updateConfig,
      updateIdentity,
      triggerBootPreview,
      resetCustomization,
      exportPresetJson,
      importPresetJson,
    }),
    [config, activePack, activeMotion, resolvedAccentPrimary, resolvedAccentSecondary, bootPreviewVersion]
  );

  return <CustomizationContext.Provider value={value}>{children}</CustomizationContext.Provider>;
};

export function useCustomization() {
  const ctx = useContext(CustomizationContext);
  if (!ctx) throw new Error('useCustomization must be used within CustomizationProvider');
  return ctx;
}
