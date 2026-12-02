import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { useCustomization } from '../../store/CustomizationContext';
import { LOADER_REGISTRY } from './loaderRegistry';
import { soundEngine } from '../audio/soundEngine';

interface BootScreenProps {
  visible: boolean;
  onComplete: () => void;
}

const BOOT_LOGS = [
  'INIT // KERNEL SYNAPSE-ASTRO v5.2',
  'MOUNT // SPATIAL_WORKSPACE [ARC_ENGINE]',
  'SYNC  // CORTEX KNOWLEDGE GRAPH (8 NODES)',
  'CALIB // 4x GYROSCOPIC ORBITAL RINGS',
  'LINK  // VOCAL MODULATION & TELEMETRY HUD',
  'READY // NEURAL INTERFACE ONLINE',
];

export const BootScreen: React.FC<BootScreenProps> = ({ visible, onComplete }) => {
  const { config, resolvedAccentPrimary, resolvedAccentSecondary } = useCustomization();
  const [progress, setProgress] = useState(0);

  const style = config.loader;
  const meta = LOADER_REGISTRY[style] ?? LOADER_REGISTRY['synaptic-awakening'];

  useEffect(() => {
    if (!visible) return;
    if (style === 'none') {
      onComplete();
      return;
    }

    setProgress(0);
    const total = meta.durationMs;
    const start = performance.now();
    let raf = 0;
    let done = false;

    const tick = (now: number) => {
      const pct = Math.min(100, ((now - start) / total) * 100);
      setProgress(pct);
      if (pct >= 100 && !done) {
        done = true;
        soundEngine.playPing();
        window.setTimeout(onComplete, 260);
      } else if (!done) {
        raf = requestAnimationFrame(tick);
      }
    };

    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [visible, style, meta.durationMs, onComplete]);

  if (style === 'none') return null;

  const activeLogCount = Math.max(1, Math.ceil((progress / 100) * BOOT_LOGS.length));

  return (
    <AnimatePresence>
      {visible && (
        <motion.div
          key="oros-boot-screen"
          initial={{ opacity: 1 }}
          exit={{ opacity: 0, scale: 1.03, filter: 'blur(10px)' }}
          transition={{ duration: 0.55, ease: [0.16, 1, 0.3, 1] }}
          className="fixed inset-0 z-[100] flex flex-col items-center justify-center overflow-hidden select-none"
          style={{ backgroundColor: 'var(--oros-bg-void)' }}
        >
          {/* Ambient radial aura */}
          <div
            className="absolute inset-0 pointer-events-none"
            style={{
              background: `radial-gradient(circle at 50% 48%, color-mix(in srgb, ${resolvedAccentPrimary} 18%, transparent) 0%, transparent 62%)`,
            }}
          />

          {/* STYLE 1: SYNAPTIC AWAKENING */}
          {style === 'synaptic-awakening' && (
            <div className="relative z-10 flex flex-col items-center text-center px-6 max-w-xl">
              <div className="relative w-44 h-44 flex items-center justify-center mb-8">
                {[1, 2, 3].map((ring) => (
                  <motion.div
                    key={ring}
                    animate={{ rotate: ring % 2 === 0 ? -360 : 360 }}
                    transition={{
                      repeat: Infinity,
                      duration: 3.4 + ring * 1.4,
                      ease: 'linear',
                    }}
                    className="absolute rounded-full border"
                    style={{
                      width: `${76 + ring * 30}px`,
                      height: `${76 + ring * 30}px`,
                      borderColor:
                        ring === 1
                          ? resolvedAccentPrimary
                          : ring === 2
                            ? resolvedAccentSecondary
                            : 'rgba(255,255,255,0.16)',
                      borderStyle: ring === 2 ? 'dashed' : 'solid',
                      borderTopColor: 'transparent',
                      boxShadow: ring === 1 ? `0 0 28px ${resolvedAccentPrimary}44` : undefined,
                    }}
                  />
                ))}
                <motion.div
                  animate={{ scale: [0.92, 1.14, 0.92] }}
                  transition={{ repeat: Infinity, duration: 1.8, ease: 'easeInOut' }}
                  className="w-6 h-6 rounded-full bg-white"
                  style={{
                    boxShadow: `0 0 24px ${resolvedAccentPrimary}, 0 0 54px ${resolvedAccentPrimary}`,
                  }}
                />
              </div>

              <div className="font-mono-tech text-[11px] tracking-[0.35em] uppercase opacity-75 mb-2" style={{ color: resolvedAccentPrimary }}>
                {config.identity.assistantTagline}
              </div>
              <h1 className="font-display text-4xl md:text-5xl font-bold tracking-[0.28em] text-white">
                {config.identity.assistantName}
              </h1>
              <p className="text-sm text-slate-300/90 mt-3 max-w-md">
                {config.identity.welcomeGreeting}, <span className="text-white font-semibold">{config.identity.userName}</span>.
              </p>

              <div className="w-72 h-1 bg-white/10 rounded-full overflow-hidden mt-8">
                <div
                  className="h-full transition-all duration-75"
                  style={{
                    width: `${progress}%`,
                    background: `linear-gradient(90deg, ${resolvedAccentSecondary}, ${resolvedAccentPrimary})`,
                    boxShadow: `0 0 14px ${resolvedAccentPrimary}`,
                  }}
                />
              </div>
              <div className="font-mono-tech text-[10px] text-slate-400 mt-2.5 tracking-widest">
                {BOOT_LOGS[Math.min(BOOT_LOGS.length - 1, activeLogCount - 1)]} · {Math.round(progress)}%
              </div>
            </div>
          )}

          {/* STYLE 2: ARTEMIS LAUNCH TELEMETRY */}
          {style === 'artemis-telemetry' && (
            <div className="relative z-10 w-full max-w-lg px-6">
              <div className="oros-panel oros-ticks p-6">
                <div className="flex items-center justify-between font-mono-tech text-[10px] text-slate-400 mb-4">
                  <span style={{ color: resolvedAccentPrimary }}>SYSTEM STATUS // INITIALIZING</span>
                  <span>READINESS {Math.round(progress)}%</span>
                </div>
                <h1 className="font-display text-3xl font-bold tracking-[0.2em] text-white">
                  {config.identity.assistantName}
                </h1>
                <p className="text-xs text-slate-300 mt-1.5">
                  {config.identity.welcomeGreeting}, {config.identity.userName}.
                </p>

                <div className="grid grid-cols-2 gap-2.5 my-5">
                  {[
                    { label: 'SYNAPTIC CORE', val: Math.min(100, Math.round(progress * 1.15)) },
                    { label: 'CORTEX GRAPH', val: Math.min(100, Math.round(progress * 1.05)) },
                    { label: 'SPATIAL HUD', val: Math.min(100, Math.round(progress * 0.96)) },
                    { label: 'VOICE MATRIX', val: Math.min(100, Math.round(progress)) },
                  ].map((m) => (
                    <div key={m.label} className="p-2.5 rounded-lg bg-white/[0.03] border border-white/10">
                      <div className="flex justify-between font-mono-tech text-[10px]">
                        <span className="text-slate-400">{m.label}</span>
                        <span style={{ color: resolvedAccentPrimary }}>{m.val}%</span>
                      </div>
                      <div className="h-1 bg-white/10 rounded-full mt-2 overflow-hidden">
                        <div className="h-full" style={{ width: `${m.val}%`, backgroundColor: resolvedAccentPrimary }} />
                      </div>
                    </div>
                  ))}
                </div>

                <div className="font-mono-tech text-[10px] text-slate-400 flex justify-between">
                  <span>{BOOT_LOGS[Math.min(BOOT_LOGS.length - 1, activeLogCount - 1)]}</span>
                  <span>T-{Math.max(0, ((100 - progress) * 0.028)).toFixed(1)}s</span>
                </div>
              </div>
            </div>
          )}

          {/* STYLE 3: MONOLITH SLICE (Obsidian Studio inspired) */}
          {style === 'monolith-slice' && (
            <div className="relative z-10 flex flex-col items-start max-w-2xl w-full px-8">
              <div className="font-mono-tech text-[10px] tracking-[0.32em] uppercase mb-4" style={{ color: resolvedAccentPrimary }}>
                INITIATIVE // {config.identity.assistantTagline}
              </div>
              <motion.h1
                initial={{ opacity: 0, y: 24 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.65 }}
                className="font-display text-5xl md:text-7xl font-bold tracking-tight leading-[0.95] text-white"
              >
                {config.identity.assistantName}
                <span style={{ color: resolvedAccentPrimary }}>.</span>
              </motion.h1>
              <motion.p
                initial={{ opacity: 0 }}
                animate={{ opacity: 0.85 }}
                transition={{ delay: 0.25 }}
                className="text-base text-slate-300 mt-5 max-w-lg leading-relaxed"
              >
                {config.identity.welcomeManifesto}
              </motion.p>

              <div className="w-full h-[1px] bg-white/15 mt-10 relative overflow-hidden">
                <div
                  className="absolute inset-y-0 left-0"
                  style={{
                    width: `${progress}%`,
                    backgroundColor: resolvedAccentPrimary,
                    boxShadow: `0 0 18px ${resolvedAccentPrimary}`,
                  }}
                />
              </div>
              <div className="w-full flex items-center justify-between font-mono-tech text-[11px] text-slate-400 mt-3">
                <span>OPERATOR // {config.identity.userName.toUpperCase()}</span>
                <span>PHASE {String(activeLogCount).padStart(2, '0')} / 06 · {Math.round(progress)}%</span>
              </div>
            </div>
          )}

          {/* STYLE 4: IND.GRID BRUTALIST BIOS */}
          {style === 'brutalist-bios' && (
            <div className="relative z-10 w-full max-w-xl px-6 font-mono-tech">
              <div className="border border-white/25 bg-black/95">
                <div className="flex items-center justify-between px-4 py-2 border-b border-white/20 text-[10px]">
                  <span style={{ color: resolvedAccentPrimary }} className="font-bold">
                    ● SYS_BOOT // SECTOR_7
                  </span>
                  <span className="text-neutral-400">{config.identity.assistantName} BIOS v5.2</span>
                </div>
                <div className="p-5">
                  <div className="font-display text-3xl font-bold tracking-wider text-white mb-4">
                    STRUCTURE <span style={{ color: resolvedAccentPrimary }}>OVER</span> CHAOS
                  </div>
                  <div className="space-y-1.5 text-xs">
                    {BOOT_LOGS.slice(0, activeLogCount).map((line, i) => (
                      <div key={line} className="flex items-center gap-2">
                        <span style={{ color: resolvedAccentPrimary }}>[{String(i + 1).padStart(2, '0')}]</span>
                        <span className="text-neutral-200">{line}</span>
                      </div>
                    ))}
                  </div>
                  <div className="mt-5 pt-3 border-t border-white/15 flex items-center justify-between text-[11px]">
                    <span className="text-neutral-400">USER: {config.identity.userName.toUpperCase()}</span>
                    <span style={{ color: resolvedAccentPrimary }} className="font-bold">
                      [{Math.round(progress)}%]
                    </span>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Skip button */}
          <button
            onClick={onComplete}
            className="absolute bottom-7 right-7 z-20 font-mono-tech text-[10px] tracking-widest uppercase px-3 py-1.5 rounded-full border border-white/15 text-slate-400 hover:text-white hover:border-white/40 transition"
          >
            Pular [ESC]
          </button>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
