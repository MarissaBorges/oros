import React, { useState } from 'react';
import { motion } from 'framer-motion';
import {
  Bell,
  Check,
  Download,
  Layers,
  Moon,
  Play,
  RotateCcw,
  Sliders,
  Sparkles,
  Sun,
  Type,
  Upload,
  User,
  Wand2,
} from 'lucide-react';
import { SpotlightCard } from '../components/ui/SpotlightCard';
import { IconThemePrism } from '../components/icons/OrosIcons';
import { useCustomization } from '../store/CustomizationContext';
import { GEOMETRY_RADIUS_MAP, THEME_PACK_LIST } from '../libraries/themes/themePacks';
import { FONT_PAIRING_LIST } from '../libraries/typography/fontLibrary';
import { BACKGROUND_LIST } from '../libraries/backgrounds/backgroundRegistry';
import { MOTION_PRESET_LIST } from '../libraries/animations/motionLibrary';
import { LOADER_LIST } from '../libraries/loaders/loaderRegistry';
import { NOTIFICATION_STYLE_LIST } from '../libraries/notifications/notificationRegistry';
import { NotificationPosition, SurfaceGeometry, ThemeCategory } from '../libraries/themes/types';
import { useNotifications } from '../libraries/notifications/NotificationLayer';
import { soundEngine } from '../libraries/audio/soundEngine';

type StudioTab = 'packs' | 'surface' | 'typography' | 'backgrounds' | 'experience';

const ACCENT_SWATCHES = [
  '#00f0ff',
  '#3b82f6',
  '#cba6f7',
  '#a855f7',
  '#ff4422',
  '#ff2222',
  '#f59e0b',
  '#00ffaa',
  '#81c8be',
  '#ff2e97',
  '#ffffff',
];

const CATEGORY_TABS: Array<{ id: 'all' | ThemeCategory; label: string }> = [
  { id: 'all', label: 'Todos (14)' },
  { id: 'futuristic', label: 'Futurista' },
  { id: 'modern', label: 'Moderno & Catppuccin' },
  { id: 'minimal', label: 'Minimalista' },
  { id: 'monochrome', label: 'Monocromático' },
];

export const CustomizationStudioView: React.FC = () => {
  const {
    config,
    activePack,
    resolvedAccentPrimary,
    resolvedAccentSecondary,
    applyThemePack,
    updateConfig,
    updateIdentity,
    triggerBootPreview,
    resetCustomization,
    exportPresetJson,
    importPresetJson,
  } = useCustomization();
  const { notify } = useNotifications();

  const [tab, setTab] = useState<StudioTab>('packs');
  const [category, setCategory] = useState<'all' | ThemeCategory>('all');
  const [importText, setImportText] = useState('');
  const [showImport, setShowImport] = useState(false);

  const filteredPacks =
    category === 'all' ? THEME_PACK_LIST : THEME_PACK_LIST.filter((p) => p.category === category);

  const tabs: Array<{ id: StudioTab; label: string; icon: React.ReactNode }> = [
    { id: 'packs', label: 'Pacotes de Tema (14)', icon: <IconThemePrism className="w-4 h-4" /> },
    { id: 'surface', label: 'Cores & Vidro', icon: <Sliders className="w-4 h-4" /> },
    { id: 'typography', label: 'Fontes & Movimento', icon: <Type className="w-4 h-4" /> },
    { id: 'backgrounds', label: 'Fundos Animados (9)', icon: <Layers className="w-4 h-4" /> },
    { id: 'experience', label: 'Boot, Alertas & Perfil', icon: <User className="w-4 h-4" /> },
  ];

  const handleCopyExport = () => {
    const json = exportPresetJson();
    navigator.clipboard?.writeText(json).catch(() => {});
    notify({
      title: 'Preset JSON Exportado',
      message: 'Configuração completa copiada para a área de transferência.',
      level: 'success',
      code: 'PRESET // COPY',
    });
  };

  const handleImport = () => {
    const ok = importPresetJson(importText);
    if (ok) {
      setShowImport(false);
      setImportText('');
      notify({
        title: 'Preset Importado',
        message: 'Todas as bibliotecas visuais foram atualizadas.',
        level: 'success',
      });
    } else {
      notify({
        title: 'JSON Inválido',
        message: 'Verifique a sintaxe do preset antes de importar.',
        level: 'warning',
      });
    }
  };

  return (
    <div className="h-full overflow-y-auto px-4 pb-8 pt-2 space-y-4">
      {/* Studio Header */}
      <SpotlightCard bloom="accent" className="p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div
              className="w-11 h-11 rounded-2xl flex items-center justify-center shrink-0 border border-white/15"
              style={{
                background: `linear-gradient(135deg, color-mix(in srgb, ${resolvedAccentPrimary} 25%, transparent), rgba(0,0,0,0.45))`,
                color: resolvedAccentPrimary,
              }}
            >
              <IconThemePrism className="w-6 h-6" />
            </div>
            <div>
              <div
                className="font-mono-tech text-[10px] tracking-[0.24em] uppercase"
                style={{ color: resolvedAccentPrimary }}
              >
                OROS // PERSONALIZATION ENGINE & LIBRARIES
              </div>
              <h1 className="font-display text-xl md:text-2xl font-bold text-white mt-0.5">
                Estúdio de Temas & Personalização
              </h1>
              <p className="text-xs text-slate-300/80 mt-0.5">
                14 pacotes curados (Futurista, Catppuccin, Minimalista, Monocromático) + 9 fundos animados e bibliotecas independentes.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={handleCopyExport}
              className="h-9 px-3.5 rounded-[var(--oros-radius-control)] bg-white/[0.05] hover:bg-white/[0.12] border border-white/10 text-xs text-slate-200 flex items-center gap-1.5 transition"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Exportar JSON</span>
            </button>
            <button
              onClick={() => setShowImport((s) => !s)}
              className="h-9 px-3.5 rounded-[var(--oros-radius-control)] bg-white/[0.05] hover:bg-white/[0.12] border border-white/10 text-xs text-slate-200 flex items-center gap-1.5 transition"
            >
              <Upload className="w-3.5 h-3.5" />
              <span>Importar</span>
            </button>
            <button
              onClick={() => {
                resetCustomization();
                notify({
                  title: 'Personalização Restaurada',
                  message: 'O workspace voltou ao pacote padrão Artemis Void.',
                  level: 'info',
                });
              }}
              className="h-9 px-3.5 rounded-[var(--oros-radius-control)] bg-white/[0.04] hover:bg-rose-500/20 border border-white/10 hover:border-rose-400/40 text-xs text-slate-300 hover:text-rose-200 flex items-center gap-1.5 transition"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Reset</span>
            </button>
          </div>
        </div>

        {showImport && (
          <div className="mt-4 pt-4 border-t border-white/10 flex flex-col sm:flex-row gap-2">
            <textarea
              rows={2}
              value={importText}
              onChange={(e) => setImportText(e.target.value)}
              placeholder="Cole aqui o JSON exportado de um preset OROS..."
              className="flex-1 p-3 rounded-xl bg-black/50 border border-white/15 font-mono-tech text-[11px] text-slate-200 focus:outline-none"
            />
            <button
              onClick={handleImport}
              className="h-10 px-4 rounded-xl text-xs font-semibold text-black self-end"
              style={{ backgroundColor: resolvedAccentPrimary }}
            >
              Aplicar Preset
            </button>
          </div>
        )}

        {/* Primary Tabs */}
        <div className="flex flex-wrap gap-2 mt-4 pt-4 border-t border-white/[0.08]">
          {tabs.map((t) => {
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => {
                  soundEngine.playClick();
                  setTab(t.id);
                }}
                className={`h-9 px-3.5 rounded-[var(--oros-radius-control)] text-xs font-medium flex items-center gap-2 border transition ${
                  active
                    ? 'bg-white/12 text-white'
                    : 'bg-white/[0.025] border-white/[0.07] text-slate-400 hover:text-white hover:bg-white/[0.06]'
                }`}
                style={
                  active
                    ? {
                        borderColor: resolvedAccentPrimary,
                        boxShadow: `0 0 18px color-mix(in srgb, ${resolvedAccentPrimary} 26%, transparent)`,
                      }
                    : undefined
                }
              >
                <span style={active ? { color: resolvedAccentPrimary } : undefined}>{t.icon}</span>
                <span>{t.label}</span>
              </button>
            );
          })}
        </div>
      </SpotlightCard>

      {/* TAB 1: 14 THEME PACKS WITH CATEGORY FILTERING */}
      {tab === 'packs' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            {CATEGORY_TABS.map((cat) => {
              const active = category === cat.id;
              return (
                <button
                  key={cat.id}
                  onClick={() => {
                    soundEngine.playClick();
                    setCategory(cat.id);
                  }}
                  className={`h-8 px-3.5 rounded-full font-mono-tech text-[11px] border transition ${
                    active
                      ? 'bg-white/15 border-white/35 text-white'
                      : 'bg-white/[0.03] border-white/10 text-slate-400 hover:text-white'
                  }`}
                >
                  {cat.label}
                </button>
              );
            })}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {filteredPacks.map((pack, idx) => {
              const active = config.themePackId === pack.id;
              return (
                <motion.div
                  key={pack.id}
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.28, delay: Math.min(idx * 0.03, 0.25) }}
                >
                  <SpotlightCard
                    onClick={() => {
                      applyThemePack(pack.id);
                      notify({
                        title: `Pacote ${pack.name} ativado`,
                        message: pack.tagline,
                        level: 'ai',
                        code: pack.badge,
                      });
                    }}
                    className="p-4 cursor-pointer flex flex-col justify-between h-full"
                    style={{
                      borderColor: active ? pack.palette.accentPrimary : undefined,
                      boxShadow: active ? `0 0 32px ${pack.palette.accentPrimary}2a` : undefined,
                    }}
                  >
                    <div>
                      {/* Mini Interactive UI Preview */}
                      <div
                        className="h-28 rounded-xl mb-3.5 p-3 relative overflow-hidden border border-white/10 flex flex-col justify-between"
                        style={{
                          background: `radial-gradient(circle at 82% 24%, ${pack.palette.accentPrimary}36, transparent 58%), radial-gradient(circle at 18% 86%, ${pack.palette.accentSecondary}2b, transparent 60%), ${pack.palette.bgVoid}`,
                        }}
                      >
                        <div className="flex items-center justify-between font-mono-tech text-[9px]">
                          <span
                            className="flex items-center gap-1.5 font-semibold"
                            style={{ color: pack.palette.accentPrimary }}
                          >
                            {pack.mode === 'light' ? (
                              <Sun className="w-3 h-3" />
                            ) : (
                              <Moon className="w-3 h-3" />
                            )}
                            {pack.badge}
                          </span>
                          {active && (
                            <span
                              className="px-2 py-0.5 rounded-full font-bold flex items-center gap-1"
                              style={{
                                backgroundColor: pack.palette.accentPrimary,
                                color: pack.mode === 'light' ? '#ffffff' : '#000000',
                              }}
                            >
                              <Check className="w-3 h-3" /> ATIVO
                            </span>
                          )}
                        </div>

                        {/* Mini Mockup Bars + Palette Dots */}
                        <div className="flex items-end justify-between gap-2">
                          <div className="flex items-center gap-1.5">
                            {[
                              pack.palette.accentPrimary,
                              pack.palette.accentSecondary,
                              pack.palette.accentTertiary,
                              pack.palette.statusSuccess,
                              pack.palette.statusWarning,
                            ].map((hex, i) => (
                              <span
                                key={i}
                                className="w-5 h-5 rounded-full border border-white/25 shadow-sm"
                                style={{ backgroundColor: hex }}
                              />
                            ))}
                          </div>
                          <div
                            className="px-2 py-1 rounded text-[9px] font-mono-tech border"
                            style={{
                              backgroundColor: pack.palette.surfaceGlass,
                              borderColor: pack.palette.borderSubtle,
                              color: pack.palette.textPrimary,
                            }}
                          >
                            {pack.defaults.geometry.toUpperCase()}
                          </div>
                        </div>
                      </div>

                      <h3 className="font-display text-base font-bold text-white">{pack.name}</h3>
                      <p className="text-xs text-slate-300/85 mt-1 leading-relaxed">{pack.tagline}</p>
                    </div>

                    <div className="mt-4 pt-3 border-t border-white/[0.07] flex items-center justify-between font-mono-tech text-[10px] text-slate-400">
                      <span className="truncate">{pack.inspiration}</span>
                      <span style={{ color: pack.palette.accentPrimary }} className="shrink-0 ml-2">
                        APLICAR →
                      </span>
                    </div>
                  </SpotlightCard>
                </motion.div>
              );
            })}
          </div>
        </div>
      )}

      {/* TAB 2: COLORS, GLASS & GEOMETRY */}
      {tab === 'surface' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <SpotlightCard className="p-5 space-y-5">
            <div>
              <h3 className="font-display text-base font-bold text-white">Paleta de Acentos</h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Sobrescreva as cores do pacote {activePack.name} em tempo real.
              </p>
            </div>

            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-200">Cor Primária</span>
                <div className="flex items-center gap-2">
                  <input
                    type="color"
                    value={resolvedAccentPrimary}
                    onChange={(e) => updateConfig({ customAccentPrimary: e.target.value })}
                    className="w-7 h-7 rounded cursor-pointer bg-transparent border-0"
                  />
                  <span className="font-mono-tech text-xs text-slate-300">{resolvedAccentPrimary}</span>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                {ACCENT_SWATCHES.map((hex) => (
                  <button
                    key={hex}
                    onClick={() => {
                      soundEngine.playClick();
                      updateConfig({ customAccentPrimary: hex });
                    }}
                    className={`w-7 h-7 rounded-full border-2 transition hover:scale-110 ${
                      resolvedAccentPrimary.toLowerCase() === hex.toLowerCase()
                        ? 'border-white scale-110'
                        : 'border-white/20'
                    }`}
                    style={{ backgroundColor: hex }}
                  />
                ))}
              </div>
            </div>

            <div className="space-y-3 pt-3 border-t border-white/[0.07]">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-200">Cor Secundária</span>
                <div className="flex items-center gap-2">
                  <input
                    type="color"
                    value={resolvedAccentSecondary}
                    onChange={(e) => updateConfig({ customAccentSecondary: e.target.value })}
                    className="w-7 h-7 rounded cursor-pointer bg-transparent border-0"
                  />
                  <span className="font-mono-tech text-xs text-slate-300">{resolvedAccentSecondary}</span>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                {ACCENT_SWATCHES.map((hex) => (
                  <button
                    key={hex}
                    onClick={() => {
                      soundEngine.playClick();
                      updateConfig({ customAccentSecondary: hex });
                    }}
                    className={`w-7 h-7 rounded-full border-2 transition hover:scale-110 ${
                      resolvedAccentSecondary.toLowerCase() === hex.toLowerCase()
                        ? 'border-white scale-110'
                        : 'border-white/20'
                    }`}
                    style={{ backgroundColor: hex }}
                  />
                ))}
              </div>
            </div>

            <div className="pt-3 border-t border-white/[0.07] space-y-2.5">
              <div className="text-xs font-medium text-slate-200">Geometria das Bordas</div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {(Object.keys(GEOMETRY_RADIUS_MAP) as SurfaceGeometry[]).map((g) => (
                  <button
                    key={g}
                    onClick={() => {
                      soundEngine.playClick();
                      updateConfig({ geometry: g });
                    }}
                    className={`p-2.5 text-xs border transition text-center ${
                      config.geometry === g
                        ? 'bg-white/12 text-white border-white/40'
                        : 'bg-white/[0.02] text-slate-400 border-white/10 hover:text-white'
                    }`}
                    style={{ borderRadius: GEOMETRY_RADIUS_MAP[g].control }}
                  >
                    {GEOMETRY_RADIUS_MAP[g].label}
                  </button>
                ))}
              </div>
            </div>
          </SpotlightCard>

          <SpotlightCard className="p-5 space-y-5">
            <div>
              <h3 className="font-display text-base font-bold text-white">Materiais, Vidro & Efeitos HUD</h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Ajuste transparência, blur espacial, brilho interno e ornamentos técnicos.
              </p>
            </div>

            {[
              {
                label: 'Desfoque Glassmorphism (Blur)',
                val: `${config.glassBlur}px`,
                min: 0,
                max: 32,
                step: 1,
                current: config.glassBlur,
                onChange: (v: number) => updateConfig({ glassBlur: v }),
              },
              {
                label: 'Opacidade dos Painéis',
                val: `${Math.round(config.glassOpacity * 100)}%`,
                min: 0.35,
                max: 0.95,
                step: 0.02,
                current: config.glassOpacity,
                onChange: (v: number) => updateConfig({ glassOpacity: v }),
              },
              {
                label: 'Intensidade do Glow & Auras',
                val: `${Math.round(config.glowIntensity * 100)}%`,
                min: 0,
                max: 1.4,
                step: 0.05,
                current: config.glowIntensity,
                onChange: (v: number) => updateConfig({ glowIntensity: v }),
              },
            ].map((sl) => (
              <div key={sl.label} className="space-y-1.5">
                <div className="flex justify-between text-xs">
                  <span className="text-slate-200">{sl.label}</span>
                  <span className="font-mono-tech" style={{ color: resolvedAccentPrimary }}>
                    {sl.val}
                  </span>
                </div>
                <input
                  type="range"
                  min={sl.min}
                  max={sl.max}
                  step={sl.step}
                  value={sl.current}
                  onChange={(e) => sl.onChange(Number(e.target.value))}
                  className="w-full"
                />
              </div>
            ))}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-2">
              {[
                { key: 'cornerTicks', label: 'Cantoneiras Técnicas HUD' },
                { key: 'spotlightCards', label: 'Luz Spotlight no Mouse' },
                { key: 'scanlines', label: 'Linhas Scanline Retro-HUD' },
                { key: 'syncCoreToTheme', label: 'Sincronizar Núcleo ao Tema' },
              ].map((toggle) => {
                const on = Boolean(config[toggle.key as keyof typeof config]);
                return (
                  <button
                    key={toggle.key}
                    onClick={() => {
                      soundEngine.playClick();
                      updateConfig({ [toggle.key]: !on });
                    }}
                    className={`p-3 rounded-[var(--oros-radius-control)] border text-left flex items-center justify-between transition ${
                      on
                        ? 'bg-white/[0.08] border-white/25 text-white'
                        : 'bg-white/[0.02] border-white/[0.07] text-slate-400'
                    }`}
                  >
                    <span className="text-xs font-medium">{toggle.label}</span>
                    <span
                      className="w-8 h-4 rounded-full p-0.5 transition flex items-center"
                      style={{
                        backgroundColor: on ? resolvedAccentPrimary : 'rgba(255,255,255,0.14)',
                        justifyContent: on ? 'flex-end' : 'flex-start',
                      }}
                    >
                      <span className="w-3 h-3 rounded-full bg-black" />
                    </span>
                  </button>
                );
              })}
            </div>
          </SpotlightCard>
        </div>
      )}

      {/* TAB 3: TYPOGRAPHY & MOTION LIBRARY */}
      {tab === 'typography' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <SpotlightCard className="p-5 space-y-3">
            <div>
              <h3 className="font-display text-base font-bold text-white">Biblioteca Tipográfica</h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Pares de fontes Display, Interface e Monospace para cada estética.
              </p>
            </div>

            <div className="space-y-2.5">
              {FONT_PAIRING_LIST.map((fp) => {
                const active = config.fontPairing === fp.id;
                return (
                  <button
                    key={fp.id}
                    onClick={() => {
                      soundEngine.playClick();
                      updateConfig({ fontPairing: fp.id });
                    }}
                    className={`w-full text-left p-3.5 rounded-[var(--oros-radius-control)] border transition ${
                      active
                        ? 'bg-white/[0.1] border-white/35'
                        : 'bg-white/[0.025] hover:bg-white/[0.06] border-white/[0.07]'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-white">{fp.name}</span>
                      <span className="font-mono-tech text-[10px]" style={{ color: resolvedAccentPrimary }}>
                        {fp.styleTag}
                      </span>
                    </div>
                    <div
                      className="text-lg font-bold text-white/90 mt-1.5 tracking-wide"
                      style={{ fontFamily: fp.display }}
                    >
                      {fp.sampleHeading}
                    </div>
                    <div className="text-[11px] text-slate-400 mt-0.5" style={{ fontFamily: fp.mono }}>
                      0123456789 // SYNAPSE_FREQ: 14.8 Hz
                    </div>
                  </button>
                );
              })}
            </div>

            <div className="pt-3 border-t border-white/[0.08]">
              <div className="flex justify-between text-xs mb-1.5">
                <span className="text-slate-200">Escala Geral da Interface</span>
                <span className="font-mono-tech" style={{ color: resolvedAccentPrimary }}>
                  {Math.round(config.uiScale * 100)}%
                </span>
              </div>
              <input
                type="range"
                min={0.9}
                max={1.12}
                step={0.02}
                value={config.uiScale}
                onChange={(e) => updateConfig({ uiScale: Number(e.target.value) })}
                className="w-full"
              />
            </div>
          </SpotlightCard>

          <SpotlightCard className="p-5 space-y-4">
            <div>
              <h3 className="font-display text-base font-bold text-white">Biblioteca de Animações & Áudio</h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Física de transição, velocidade dos motores e micro-sons táteis Web Audio.
              </p>
            </div>

            <div className="space-y-2.5">
              {MOTION_PRESET_LIST.map((m) => {
                const active = config.motion === m.id;
                return (
                  <button
                    key={m.id}
                    onClick={() => {
                      soundEngine.playClick();
                      updateConfig({ motion: m.id });
                    }}
                    className={`w-full text-left p-3.5 rounded-[var(--oros-radius-control)] border transition ${
                      active
                        ? 'bg-white/[0.1] border-white/35'
                        : 'bg-white/[0.025] hover:bg-white/[0.06] border-white/[0.07]'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-white">{m.name}</span>
                      {active && <Wand2 className="w-3.5 h-3.5" style={{ color: resolvedAccentPrimary }} />}
                    </div>
                    <p className="text-[11px] text-slate-400 mt-1">{m.description}</p>
                  </button>
                );
              })}
            </div>

            <div className="pt-2 space-y-3 border-t border-white/[0.08]">
              <div>
                <div className="flex justify-between text-xs mb-1.5">
                  <span className="text-slate-200">Velocidade das Animações de Fundo</span>
                  <span className="font-mono-tech" style={{ color: resolvedAccentPrimary }}>
                    {config.animationSpeed.toFixed(1)}x
                  </span>
                </div>
                <input
                  type="range"
                  min={0.2}
                  max={2.4}
                  step={0.1}
                  value={config.animationSpeed}
                  onChange={(e) => updateConfig({ animationSpeed: Number(e.target.value) })}
                  className="w-full"
                />
              </div>

              <button
                onClick={() => {
                  const next = !config.soundEnabled;
                  updateConfig({ soundEnabled: next });
                  if (next) {
                    soundEngine.enabled = true;
                    soundEngine.playPing();
                  }
                }}
                className="w-full p-3 rounded-[var(--oros-radius-control)] border border-white/15 bg-white/[0.04] flex items-center justify-between text-xs"
              >
                <span className="text-white font-medium">Efeitos Sonoros Sci-Fi & XP (Web Audio)</span>
                <span className="font-mono-tech" style={{ color: config.soundEnabled ? '#10b981' : '#64748b' }}>
                  {config.soundEnabled ? 'ATIVADO' : 'SILENCIADO'}
                </span>
              </button>
            </div>
          </SpotlightCard>
        </div>
      )}

      {/* TAB 4: 9 ANIMATED BACKGROUNDS LIBRARY */}
      {tab === 'backgrounds' && (
        <div className="space-y-4">
          <SpotlightCard className="p-5 flex flex-wrap items-center justify-between gap-4">
            <div>
              <h3 className="font-display text-base font-bold text-white">9 Motores de Fundo Animado</h3>
              <p className="text-xs text-slate-400">
                Renderizados em tempo real a 60 FPS atrás dos painéis translúcidos, incluindo Cyber Horizon e Swiss Dots.
              </p>
            </div>
            <div className="w-64">
              <div className="flex justify-between text-xs mb-1">
                <span className="text-slate-300">Intensidade do Fundo</span>
                <span className="font-mono-tech" style={{ color: resolvedAccentPrimary }}>
                  {Math.round(config.backgroundIntensity * 100)}%
                </span>
              </div>
              <input
                type="range"
                min={0.2}
                max={1.3}
                step={0.05}
                value={config.backgroundIntensity}
                onChange={(e) => updateConfig({ backgroundIntensity: Number(e.target.value) })}
                className="w-full"
              />
            </div>
          </SpotlightCard>

          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {BACKGROUND_LIST.map((bg) => {
              const active = config.background === bg.id;
              return (
                <SpotlightCard
                  key={bg.id}
                  onClick={() => {
                    soundEngine.playClick();
                    updateConfig({ background: bg.id });
                  }}
                  className="p-4 cursor-pointer"
                  style={{
                    borderColor: active ? resolvedAccentPrimary : undefined,
                    boxShadow: active ? `0 0 26px ${resolvedAccentPrimary}2a` : undefined,
                  }}
                >
                  <div className="flex items-center justify-between mb-2">
                    <span className="font-mono-tech text-[10px]" style={{ color: resolvedAccentPrimary }}>
                      {bg.vibe}
                    </span>
                    {active && (
                      <span
                        className="font-mono-tech text-[9px] px-2 py-0.5 rounded-full text-black font-bold"
                        style={{ backgroundColor: resolvedAccentPrimary }}
                      >
                        ATIVO
                      </span>
                    )}
                  </div>
                  <h4 className="font-display text-base font-bold text-white">{bg.name}</h4>
                  <p className="text-xs text-slate-400 mt-1 leading-relaxed">{bg.description}</p>
                </SpotlightCard>
              );
            })}
          </div>
        </div>
      )}

      {/* TAB 5: BOOT SCREENS, NOTIFICATIONS & WELCOME IDENTITY */}
      {tab === 'experience' && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
          <SpotlightCard className="xl:col-span-4 p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-display text-base font-bold text-white">Telas de Carregamento</h3>
              <button
                onClick={triggerBootPreview}
                className="h-8 px-3 rounded-full text-[11px] font-semibold text-black flex items-center gap-1.5"
                style={{ backgroundColor: resolvedAccentPrimary }}
              >
                <Play className="w-3 h-3 fill-current" />
                <span>Preview</span>
              </button>
            </div>
            <div className="space-y-2">
              {LOADER_LIST.map((ld) => {
                const active = config.loader === ld.id;
                return (
                  <button
                    key={ld.id}
                    onClick={() => {
                      soundEngine.playClick();
                      updateConfig({ loader: ld.id });
                    }}
                    className={`w-full text-left p-3 rounded-[var(--oros-radius-control)] border transition ${
                      active
                        ? 'bg-white/[0.1] border-white/35'
                        : 'bg-white/[0.02] hover:bg-white/[0.06] border-white/[0.07]'
                    }`}
                  >
                    <div className="text-xs font-semibold text-white">{ld.name}</div>
                    <div className="text-[11px] text-slate-400 mt-0.5">{ld.description}</div>
                  </button>
                );
              })}
            </div>
          </SpotlightCard>

          <SpotlightCard className="xl:col-span-4 p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-display text-base font-bold text-white">Estilo de Notificações</h3>
              <button
                onClick={() =>
                  notify({
                    title: `${config.identity.assistantName} Neural Ping`,
                    message: 'Exemplo ao vivo do estilo de notificação escolhido!',
                    level: 'ai',
                    code: 'DEMO // LIVE',
                  })
                }
                className="h-8 px-3 rounded-full bg-white/10 hover:bg-white/20 border border-white/15 text-[11px] text-white flex items-center gap-1.5"
              >
                <Bell className="w-3 h-3" />
                <span>Testar</span>
              </button>
            </div>

            <div className="space-y-2">
              {NOTIFICATION_STYLE_LIST.map((ns) => {
                const active = config.notificationStyle === ns.id;
                return (
                  <button
                    key={ns.id}
                    onClick={() => {
                      updateConfig({ notificationStyle: ns.id });
                      window.setTimeout(() => {
                        notify({
                          title: `Estilo: ${ns.name}`,
                          message: ns.description,
                          level: 'info',
                          code: 'STYLE // OK',
                        });
                      }, 80);
                    }}
                    className={`w-full text-left p-3 rounded-[var(--oros-radius-control)] border transition ${
                      active
                        ? 'bg-white/[0.1] border-white/35'
                        : 'bg-white/[0.02] hover:bg-white/[0.06] border-white/[0.07]'
                    }`}
                  >
                    <div className="text-xs font-semibold text-white">{ns.name}</div>
                    <div className="text-[11px] text-slate-400 mt-0.5">{ns.description}</div>
                  </button>
                );
              })}
            </div>

            <div className="pt-2 border-t border-white/[0.08]">
              <div className="text-xs text-slate-300 mb-2">Posição na Tela</div>
              <div className="grid grid-cols-3 gap-1.5 font-mono-tech text-[10px]">
                {(
                  [
                    { id: 'top-right', label: 'Topo Dir.' },
                    { id: 'top-center', label: 'Centro Topo' },
                    { id: 'bottom-right', label: 'Base Dir.' },
                  ] as Array<{ id: NotificationPosition; label: string }>
                ).map((p) => (
                  <button
                    key={p.id}
                    onClick={() => updateConfig({ notificationPosition: p.id })}
                    className={`h-8 rounded-lg border transition ${
                      config.notificationPosition === p.id
                        ? 'bg-white/15 border-white/35 text-white'
                        : 'bg-white/[0.02] border-white/10 text-slate-400'
                    }`}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>
          </SpotlightCard>

          <SpotlightCard className="xl:col-span-4 p-5 space-y-3.5">
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4" style={{ color: resolvedAccentPrimary }} />
              <h3 className="font-display text-base font-bold text-white">Identidade & Boas-Vindas</h3>
            </div>

            {[
              { label: 'Nome do Assistente', key: 'assistantName', val: config.identity.assistantName },
              { label: 'Tagline / Versão', key: 'assistantTagline', val: config.identity.assistantTagline },
              { label: 'Seu Nome / Codinome', key: 'userName', val: config.identity.userName },
              { label: 'Mensagem de Boas-Vindas', key: 'welcomeGreeting', val: config.identity.welcomeGreeting },
            ].map((field) => (
              <div key={field.key}>
                <label className="block font-mono-tech text-[10px] uppercase tracking-wider text-slate-400 mb-1">
                  {field.label}
                </label>
                <input
                  value={field.val}
                  onChange={(e) => updateIdentity({ [field.key]: e.target.value })}
                  className="w-full h-9 px-3 rounded-[var(--oros-radius-control)] bg-black/45 border border-white/10 focus:border-white/30 text-xs text-white focus:outline-none"
                />
              </div>
            ))}

            <div>
              <label className="block font-mono-tech text-[10px] uppercase tracking-wider text-slate-400 mb-1">
                Manifesto / Subtítulo
              </label>
              <textarea
                rows={3}
                value={config.identity.welcomeManifesto}
                onChange={(e) => updateIdentity({ welcomeManifesto: e.target.value })}
                className="w-full p-3 rounded-[var(--oros-radius-control)] bg-black/45 border border-white/10 focus:border-white/30 text-xs text-white resize-none focus:outline-none"
              />
            </div>

            <button
              onClick={() => updateIdentity({ showBootOnLoad: !config.identity.showBootOnLoad })}
              className="w-full p-3 rounded-[var(--oros-radius-control)] border border-white/10 bg-white/[0.03] flex items-center justify-between text-xs"
            >
              <span className="text-slate-200">Exibir tela de carregamento ao abrir</span>
              <span
                className="font-mono-tech text-[10px]"
                style={{ color: config.identity.showBootOnLoad ? '#10b981' : '#64748b' }}
              >
                {config.identity.showBootOnLoad ? 'SIM' : 'NÃO'}
              </span>
            </button>
          </SpotlightCard>
        </div>
      )}
    </div>
  );
};
