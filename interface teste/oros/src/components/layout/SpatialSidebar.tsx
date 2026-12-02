import React, { useState } from 'react';
import { motion } from 'framer-motion';
import {
  Activity,
  Command,
  PanelLeftClose,
  PanelLeftOpen,
} from 'lucide-react';
import {
  IconCommandDeck,
  IconCortexVault,
  IconFlameStreak,
  IconMissionsQuest,
  IconOrbitalCore,
  IconRankBadge,
  IconThemePrism,
} from '../icons/OrosIcons';
import { useWorkspace, WORKSPACE_SPACES, WorkspaceViewId } from '../../store/WorkspaceContext';
import { useCustomization } from '../../store/CustomizationContext';
import { soundEngine } from '../../libraries/audio/soundEngine';

const NAV_ITEMS: Array<{
  id: WorkspaceViewId;
  label: string;
  sub: string;
  icon: React.ReactNode;
}> = [
  {
    id: 'dashboard',
    label: 'Command Deck',
    sub: 'Dashboard Central',
    icon: <IconCommandDeck className="w-[18px] h-[18px]" />,
  },
  {
    id: 'core',
    label: 'Núcleo OROS',
    sub: 'Câmara JARVIS',
    icon: <IconOrbitalCore className="w-[18px] h-[18px]" />,
  },
  {
    id: 'missions',
    label: 'Missões & Quests',
    sub: 'Linear Gamificado',
    icon: <IconMissionsQuest className="w-[18px] h-[18px]" />,
  },
  {
    id: 'knowledge',
    label: 'Cortex Vault',
    sub: 'Segundo Cérebro',
    icon: <IconCortexVault className="w-[18px] h-[18px]" />,
  },
  {
    id: 'studio',
    label: 'Estúdio Visual',
    sub: '14 Temas & Libs',
    icon: <IconThemePrism className="w-[18px] h-[18px]" />,
  },
];

const STATE_COLOR = {
  idle: '#00f0ff',
  listening: '#00ffaa',
  processing: '#ffaa00',
  speaking: '#b84dff',
};

const STATE_LABEL = {
  idle: 'REPOUSO',
  listening: 'OUVINDO',
  processing: 'PROCESSANDO',
  speaking: 'FALANDO',
};

export const SpatialSidebar: React.FC = () => {
  const {
    activeView,
    setActiveView,
    activeSpace,
    setActiveSpace,
    setCommandOpen,
    cognitiveState,
    tasks,
    gamification,
  } = useWorkspace();
  const { config, activeMotion, resolvedAccentPrimary } = useCustomization();
  const [collapsed, setCollapsed] = useState(false);

  const pendingCount = tasks.filter((t) => t.status !== 'done').length;
  const xpPct = Math.round((gamification.xpIntoLevel / gamification.xpForNextLevel) * 100);

  return (
    <motion.aside
      animate={{ width: collapsed ? 80 : 264 }}
      transition={activeMotion.spring}
      className="relative z-20 h-full shrink-0 flex flex-col py-4 pl-4 pr-2 select-none"
    >
      <div className="oros-panel h-full flex flex-col justify-between p-3 overflow-hidden">
        {/* Top Section */}
        <div className="flex flex-col min-h-0">
          {/* Brand Row (Pixel-perfect 40px height) */}
          <div className={`flex items-center ${collapsed ? 'justify-center' : 'justify-between'} h-10 px-1 mb-4`}>
            <button
              onClick={() => {
                soundEngine.playClick();
                setActiveView('dashboard');
              }}
              className="flex items-center gap-3 group text-left min-w-0"
            >
              <div
                className="w-9 h-9 rounded-xl flex items-center justify-center border border-white/15 relative shrink-0"
                style={{
                  background: `radial-gradient(circle at 35% 30%, color-mix(in srgb, ${resolvedAccentPrimary} 28%, transparent), rgba(0,0,0,0.55))`,
                  boxShadow: `0 0 20px color-mix(in srgb, ${resolvedAccentPrimary} 22%, transparent)`,
                }}
              >
                <IconOrbitalCore className="w-5 h-5" style={{ color: resolvedAccentPrimary }} />
              </div>
              {!collapsed && (
                <div className="min-w-0">
                  <div className="font-display font-bold text-sm tracking-[0.22em] text-white leading-none truncate">
                    {config.identity.assistantName}
                  </div>
                  <div className="font-mono-tech text-[9px] text-slate-400 mt-1 truncate">
                    {config.identity.assistantTagline}
                  </div>
                </div>
              )}
            </button>

            {!collapsed && (
              <button
                onClick={() => {
                  soundEngine.playClick();
                  setCollapsed(true);
                }}
                title="Recolher barra espacial"
                className="w-8 h-8 rounded-lg flex items-center justify-center text-slate-400 hover:text-white hover:bg-white/[0.06] transition shrink-0"
              >
                <PanelLeftClose className="w-4 h-4" />
              </button>
            )}
          </div>

          {collapsed && (
            <button
              onClick={() => {
                soundEngine.playClick();
                setCollapsed(false);
              }}
              title="Expandir barra espacial"
              className="w-full h-8 flex items-center justify-center mb-3 rounded-lg text-slate-400 hover:text-white hover:bg-white/[0.06] transition"
            >
              <PanelLeftOpen className="w-4 h-4" />
            </button>
          )}

          {/* Raycast Command Center Trigger */}
          <button
            onClick={() => {
              soundEngine.playClick();
              setCommandOpen(true);
            }}
            className={`w-full h-9 flex items-center ${
              collapsed ? 'justify-center px-0' : 'justify-between px-3'
            } mb-4 rounded-[var(--oros-radius-control)] bg-white/[0.035] hover:bg-white/[0.08] border border-white/[0.08] hover:border-white/20 transition text-xs text-slate-400 hover:text-white`}
          >
            <span className="flex items-center gap-2">
              <Command className="w-3.5 h-3.5" style={{ color: resolvedAccentPrimary }} />
              {!collapsed && <span>Command Center</span>}
            </span>
            {!collapsed && (
              <kbd className="font-mono-tech text-[9px] px-1.5 py-0.5 rounded bg-black/45 border border-white/10 text-slate-400">
                Ctrl K
              </kbd>
            )}
          </button>

          {/* Primary Navigation */}
          <div className="space-y-1">
            {!collapsed && (
              <div className="px-2 pb-1.5 font-mono-tech text-[9px] uppercase tracking-[0.22em] text-slate-500">
                Workspace
              </div>
            )}
            {NAV_ITEMS.map((item) => {
              const isActive = activeView === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => {
                    soundEngine.playClick();
                    setActiveView(item.id);
                  }}
                  title={collapsed ? item.label : undefined}
                  className={`relative w-full h-11 flex items-center ${
                    collapsed ? 'justify-center px-0' : 'justify-between px-3'
                  } rounded-[var(--oros-radius-control)] transition group`}
                >
                  {isActive && (
                    <motion.div
                      layoutId="oros-nav-active-pill"
                      transition={activeMotion.spring}
                      className="absolute inset-0 rounded-[var(--oros-radius-control)] border"
                      style={{
                        background: `linear-gradient(90deg, color-mix(in srgb, ${resolvedAccentPrimary} 18%, transparent), rgba(255,255,255,0.03))`,
                        borderColor: `color-mix(in srgb, ${resolvedAccentPrimary} 45%, transparent)`,
                        boxShadow: `0 0 20px color-mix(in srgb, ${resolvedAccentPrimary} 14%, transparent)`,
                      }}
                    />
                  )}
                  <div className="relative z-10 flex items-center gap-3 min-w-0">
                    <span
                      style={{ color: isActive ? resolvedAccentPrimary : undefined }}
                      className={isActive ? '' : 'text-slate-400 group-hover:text-white transition'}
                    >
                      {item.icon}
                    </span>
                    {!collapsed && (
                      <div className="text-left min-w-0">
                        <div
                          className={`text-xs font-semibold leading-tight truncate ${
                            isActive ? 'text-white' : 'text-slate-300 group-hover:text-white'
                          }`}
                        >
                          {item.label}
                        </div>
                        <div className="text-[10px] text-slate-500 leading-tight mt-0.5 truncate">
                          {item.sub}
                        </div>
                      </div>
                    )}
                  </div>
                  {!collapsed && item.id === 'missions' && (
                    <span className="relative z-10 font-mono-tech text-[10px] px-2 py-0.5 rounded-full bg-white/[0.06] text-slate-300 border border-white/10">
                      {pendingCount}
                    </span>
                  )}
                  {!collapsed && item.id === 'core' && (
                    <span
                      className="relative z-10 w-2 h-2 rounded-full animate-pulse-orb"
                      style={{
                        backgroundColor: STATE_COLOR[cognitiveState],
                        boxShadow: `0 0 10px ${STATE_COLOR[cognitiveState]}`,
                      }}
                    />
                  )}
                </button>
              );
            })}
          </div>

          {/* Arc-Inspired Spaces Switcher */}
          <div className="mt-4 pt-4 border-t border-white/[0.07]">
            {!collapsed && (
              <div className="px-2 pb-2 flex items-center justify-between">
                <span className="font-mono-tech text-[9px] uppercase tracking-[0.22em] text-slate-500">
                  Arc Spaces
                </span>
                <span className="font-mono-tech text-[9px] text-slate-500">4 ATIVOS</span>
              </div>
            )}
            <div className={`grid ${collapsed ? 'grid-cols-1 gap-1.5' : 'grid-cols-2 gap-2'}`}>
              {WORKSPACE_SPACES.map((sp) => {
                const active = activeSpace === sp.id;
                return (
                  <button
                    key={sp.id}
                    onClick={() => {
                      soundEngine.playClick();
                      setActiveSpace(sp.id);
                    }}
                    title={`${sp.name} — ${sp.description}`}
                    className={`h-8 flex items-center ${
                      collapsed ? 'justify-center' : 'gap-2 px-2.5'
                    } rounded-[var(--oros-radius-control)] border text-left transition ${
                      active
                        ? 'bg-white/[0.09] border-white/25 text-white'
                        : 'bg-white/[0.02] border-white/[0.06] text-slate-400 hover:text-white hover:bg-white/[0.05]'
                    }`}
                  >
                    <span
                      className="w-2 h-2 rounded-full shrink-0"
                      style={{
                        backgroundColor: sp.color,
                        boxShadow: active ? `0 0 10px ${sp.color}` : undefined,
                      }}
                    />
                    {!collapsed && (
                      <span className="text-[11px] font-medium truncate">{sp.name.split(' ')[0]}</span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Bottom Gamified Operator Rank + Core Status */}
        <div className="space-y-2.5 pt-3 border-t border-white/[0.07]">
          {!collapsed ? (
            <div className="p-3 rounded-[var(--oros-radius-control)] bg-white/[0.03] border border-white/[0.08]">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <IconRankBadge className="w-4 h-4 shrink-0" style={{ color: resolvedAccentPrimary }} />
                  <span className="font-mono-tech text-[10px] font-bold text-white truncate">
                    LVL {gamification.level} · {gamification.rankTitle.split(' ')[0].toUpperCase()}
                  </span>
                </div>
                <span className="flex items-center gap-1 font-mono-tech text-[10px] text-amber-400 shrink-0">
                  <IconFlameStreak className="w-3.5 h-3.5" />
                  {gamification.streakDays}d
                </span>
              </div>
              <div className="h-1.5 rounded-full bg-white/[0.08] overflow-hidden mt-2">
                <motion.div
                  animate={{ width: `${xpPct}%` }}
                  transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
                  className="h-full rounded-full xp-bar-fill"
                />
              </div>
              <div className="flex items-center justify-between font-mono-tech text-[9px] text-slate-400 mt-1.5">
                <span>
                  {gamification.xpIntoLevel}/{gamification.xpForNextLevel} XP
                </span>
                <span style={{ color: resolvedAccentPrimary }}>COMBO {gamification.multiplier}x</span>
              </div>
            </div>
          ) : (
            <div
              title={`Nível ${gamification.level} · ${gamification.rankTitle} (${xpPct}%)`}
              className="flex flex-col items-center py-1.5 rounded-xl bg-white/[0.03] border border-white/[0.08]"
            >
              <IconRankBadge className="w-4 h-4" style={{ color: resolvedAccentPrimary }} />
              <span className="font-mono-tech text-[9px] font-bold text-white mt-0.5">
                L{gamification.level}
              </span>
            </div>
          )}

          <button
            onClick={() => {
              soundEngine.playPing();
              setActiveView('core');
            }}
            className={`w-full rounded-[var(--oros-radius-control)] border border-white/10 p-2.5 transition group hover:border-white/25 ${
              collapsed ? 'flex justify-center' : 'flex items-center justify-between'
            }`}
            style={{
              background: `radial-gradient(120% 100% at 0% 50%, color-mix(in srgb, ${STATE_COLOR[cognitiveState]} 16%, transparent), rgba(255,255,255,0.02))`,
            }}
          >
            <div className="flex items-center gap-2.5 min-w-0">
              <div
                className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0"
                style={{
                  backgroundColor: `color-mix(in srgb, ${STATE_COLOR[cognitiveState]} 15%, transparent)`,
                  color: STATE_COLOR[cognitiveState],
                }}
              >
                <Activity className="w-4 h-4" />
              </div>
              {!collapsed && (
                <div className="text-left min-w-0">
                  <div className="font-mono-tech text-[9px] text-slate-400 uppercase tracking-widest">
                    Núcleo Ativo
                  </div>
                  <div className="text-xs font-semibold text-white">{STATE_LABEL[cognitiveState]}</div>
                </div>
              )}
            </div>
            {!collapsed && (
              <span className="font-mono-tech text-[9px] px-2 py-0.5 rounded bg-white/[0.06] text-slate-300 group-hover:text-white">
                ABRIR
              </span>
            )}
          </button>
        </div>
      </div>
    </motion.aside>
  );
};
