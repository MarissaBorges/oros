import React, { useState } from 'react';
import { motion } from 'framer-motion';
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Mic,
  Play,
  RefreshCw,
  Send,
  Zap,
} from 'lucide-react';
import { SpotlightCard } from '../components/ui/SpotlightCard';
import { TelemetryChart } from '../components/ui/TelemetryChart';
import { OrosOrbitalCore } from '../components/core/OrosOrbitalCore';
import {
  IconCortexVault,
  IconFlameStreak,
  IconNeuralSpark,
  IconOrbitalCore,
  IconRankBadge,
  IconThemePrism,
} from '../components/icons/OrosIcons';
import { useCustomization } from '../store/CustomizationContext';
import { useWorkspace } from '../store/WorkspaceContext';
import { useNotifications } from '../libraries/notifications/NotificationLayer';
import { soundEngine } from '../libraries/audio/soundEngine';

export const DashboardView: React.FC = () => {
  const { config, activePack, resolvedAccentPrimary, resolvedAccentSecondary, applyThemePack } =
    useCustomization();
  const {
    tasks,
    notes,
    cognitiveState,
    setCognitiveState,
    pingSignal,
    fireCorePing,
    setActiveView,
    toggleTaskDone,
    sendPromptToOros,
    gamification,
    awardXp,
  } = useWorkspace();
  const { notify } = useNotifications();

  const [quickPrompt, setQuickPrompt] = useState('');
  const [rightTab, setRightTab] = useState<'core' | 'status' | 'brief'>('core');
  const [refreshing, setRefreshing] = useState(false);

  const doneCount = tasks.filter((t) => t.status === 'done').length;
  const blockedTasks = tasks.filter((t) => t.status === 'blocked');
  const activeTasks = tasks.filter((t) => t.status === 'in-progress');
  const readinessPct = Math.round(
    tasks.reduce((acc, t) => acc + t.progress, 0) / Math.max(1, tasks.length)
  );
  const xpPct = Math.round((gamification.xpIntoLevel / gamification.xpForNextLevel) * 100);

  const handleRefresh = () => {
    soundEngine.playPing();
    setRefreshing(true);
    fireCorePing();
    awardXp(15, 'Sync de Telemetria');
    window.setTimeout(() => {
      setRefreshing(false);
      notify({
        title: 'Telemetria Sincronizada',
        message: `${tasks.length} quests e ${notes.length} nós neurais atualizados em tempo real.`,
        level: 'success',
        code: 'SYNC // OK',
      });
    }, 600);
  };

  const handleQuickSubmit = (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!quickPrompt.trim()) return;
    const text = quickPrompt.trim();
    setQuickPrompt('');
    setActiveView('core');
    sendPromptToOros(text, {
      onThemeRequest: applyThemePack,
      onNavigate: setActiveView,
    });
  };

  return (
    <div className="h-full overflow-y-auto px-4 pb-8 pt-2 space-y-4">
      {/* PIXEL-PERFECT GAMIFIED HERO WELCOME BANNER */}
      <SpotlightCard bloom="accent" className="p-5">
        <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4">
          <div className="space-y-1.5 min-w-0">
            <div className="flex flex-wrap items-center gap-2 font-mono-tech text-[10px] tracking-[0.2em] uppercase">
              <span style={{ color: resolvedAccentPrimary }}>
                {config.identity.assistantName} // COMMAND DECK
              </span>
              <span className="text-white/20">•</span>
              <span className="text-slate-400">
                LVL {gamification.level} {gamification.rankTitle.toUpperCase()}
              </span>
              <span className="text-white/20 hidden sm:inline">•</span>
              <span className="text-amber-400 hidden sm:inline-flex items-center gap-1">
                <IconFlameStreak className="w-3 h-3" /> {gamification.streakDays}D STREAK · {gamification.multiplier}x XP
              </span>
            </div>
            <h1 className="font-display text-xl md:text-2xl font-bold text-white tracking-tight">
              {config.identity.welcomeGreeting},{' '}
              <span style={{ color: resolvedAccentPrimary }}>{config.identity.userName}</span>.
            </h1>
            <p className="text-xs md:text-sm text-slate-300/80 max-w-2xl">
              {config.identity.welcomeManifesto}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <button
              onClick={() => {
                soundEngine.playPing();
                setActiveView('core');
              }}
              className="group relative overflow-hidden h-10 px-4 rounded-[var(--oros-radius-control)] font-semibold text-xs text-black flex items-center gap-2 transition hover:brightness-110"
              style={{
                background: `linear-gradient(135deg, ${resolvedAccentPrimary}, ${resolvedAccentSecondary})`,
                boxShadow: `0 0 28px color-mix(in srgb, ${resolvedAccentPrimary} 42%, transparent)`,
              }}
            >
              <IconOrbitalCore className="w-4 h-4" />
              <span>Câmara JARVIS ({config.identity.assistantName})</span>
              <ArrowUpRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 transition-transform" />
            </button>

            <button
              onClick={() => {
                soundEngine.playClick();
                setActiveView('studio');
              }}
              className="h-10 px-3.5 rounded-[var(--oros-radius-control)] text-xs font-medium text-slate-200 bg-white/[0.05] hover:bg-white/[0.1] border border-white/10 transition flex items-center gap-2"
            >
              <IconThemePrism className="w-4 h-4" style={{ color: resolvedAccentPrimary }} />
              <span>14 Temas</span>
            </button>
          </div>
        </div>

        {/* Integrated Compact XP Progress Strip */}
        <div className="mt-4 pt-3.5 border-t border-white/[0.07] flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-2 font-mono-tech text-[10px] text-white shrink-0">
            <IconRankBadge className="w-4 h-4" style={{ color: resolvedAccentPrimary }} />
            <span>PROGRESSÃO NEURAL</span>
          </div>
          <div className="flex-1 min-w-[160px] h-1.5 rounded-full bg-white/[0.08] overflow-hidden">
            <motion.div
              animate={{ width: `${xpPct}%` }}
              transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
              className="h-full rounded-full xp-bar-fill"
            />
          </div>
          <div className="font-mono-tech text-[10px] text-slate-400 shrink-0 tabular-nums">
            <span className="text-white font-bold">{gamification.xpIntoLevel}</span> / {gamification.xpForNextLevel} XP ·{' '}
            <span style={{ color: resolvedAccentPrimary }}>{activePack.badge}</span>
          </div>
        </div>
      </SpotlightCard>

      {/* MAIN 3-COLUMN PIXEL-PERFECT BENTO GRID */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        {/* LEFT COLUMN (4 cols): SYSTEM STATUS + QUEST PIPELINE */}
        <div className="xl:col-span-4 space-y-4">
          <SpotlightCard className="p-5">
            <div className="flex items-center justify-between mb-4">
              <div>
                <div className="font-mono-tech text-[10px] tracking-widest text-slate-400">
                  SYSTEM STATUS:{' '}
                  <span style={{ color: 'var(--oros-status-success)' }} className="font-bold">
                    NOMINAL
                  </span>
                </div>
                <div className="font-mono-tech text-[10px] text-slate-500 mt-0.5">
                  SINCRONIZAÇÃO NEURAL CONTÍNUA
                </div>
              </div>
              <span className="font-mono-tech text-[10px] px-2.5 py-0.5 rounded-full bg-white/[0.05] border border-white/10 text-slate-300">
                99.4% UP
              </span>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <SpotlightCard bloom="amber" ticks={false} className="p-4">
                <div className="flex items-center justify-between mb-3">
                  <span className="w-8 h-8 rounded-xl bg-amber-500/15 border border-amber-400/30 flex items-center justify-center text-amber-400">
                    <AlertTriangle className="w-4 h-4" />
                  </span>
                  <span className="font-mono-tech text-[10px] text-amber-300">
                    ▲ {blockedTasks.length} BOSS
                  </span>
                </div>
                <div className="font-display text-2xl font-bold text-white leading-none tabular-nums">
                  {blockedTasks.length + 2}
                </div>
                <div className="text-[11px] text-slate-300/80 mt-1.5">Alertas Ativos</div>
              </SpotlightCard>

              <SpotlightCard bloom="cyan" ticks={false} className="p-4 cursor-pointer" onClick={() => setActiveView('knowledge')}>
                <div className="flex items-center justify-between mb-3">
                  <span className="w-8 h-8 rounded-xl bg-cyan-500/15 border border-cyan-400/30 flex items-center justify-center text-cyan-300">
                    <IconCortexVault className="w-4 h-4" />
                  </span>
                  <span className="font-mono-tech text-[10px] text-emerald-400">VAULT</span>
                </div>
                <div className="font-display text-2xl font-bold text-white leading-none tabular-nums">
                  {notes.length}
                </div>
                <div className="text-[11px] text-slate-300/80 mt-1.5">Nós no Cortex</div>
              </SpotlightCard>

              <SpotlightCard ticks={false} className="p-4">
                <div className="flex items-center justify-between mb-3">
                  <span className="w-8 h-8 rounded-xl bg-white/[0.06] border border-white/10 flex items-center justify-center text-slate-300">
                    <Zap className="w-4 h-4" />
                  </span>
                  <span className="font-mono-tech text-[10px] text-emerald-400">▲ +3.2%</span>
                </div>
                <div className="font-display text-2xl font-bold text-white leading-none tabular-nums">94%</div>
                <div className="text-[11px] text-slate-400 mt-1.5">Saúde Neural</div>
              </SpotlightCard>

              <SpotlightCard ticks={false} className="p-4 cursor-pointer" onClick={() => setActiveView('missions')}>
                <div className="flex items-center justify-between mb-3">
                  <span className="w-8 h-8 rounded-xl bg-white/[0.06] border border-white/10 flex items-center justify-center text-emerald-400">
                    <CheckCircle2 className="w-4 h-4" />
                  </span>
                  <span className="font-mono-tech text-[10px] text-slate-400 tabular-nums">
                    {doneCount}/{tasks.length}
                  </span>
                </div>
                <div className="font-display text-2xl font-bold text-white leading-none tabular-nums">
                  {activeTasks.length}
                </div>
                <div className="text-[11px] text-slate-400 mt-1.5">Quests Ativas</div>
              </SpotlightCard>
            </div>
          </SpotlightCard>

          {/* PIPELINE AT RISK */}
          <SpotlightCard className="p-5 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 font-mono-tech text-[10px] uppercase tracking-widest text-amber-400">
                <AlertTriangle className="w-3.5 h-3.5" />
                <span>QUESTS EM MONITORAMENTO</span>
              </div>
              <button
                onClick={() => {
                  soundEngine.playClick();
                  setActiveView('missions');
                }}
                className="font-mono-tech text-[10px] text-slate-400 hover:text-white transition"
              >
                ABRIR QUESTS →
              </button>
            </div>

            {tasks.slice(0, 3).map((t) => {
              const isBlocked = t.status === 'blocked';
              const isDone = t.status === 'done';
              return (
                <div
                  key={t.id}
                  onClick={() => toggleTaskDone(t.id)}
                  className="p-3.5 rounded-[var(--oros-radius-control)] bg-white/[0.025] hover:bg-white/[0.06] border border-white/[0.07] transition cursor-pointer"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono-tech text-[10px] text-slate-500">{t.code}</span>
                        <span
                          className={`text-xs font-semibold truncate ${
                            isDone ? 'line-through text-slate-500' : 'text-white'
                          }`}
                        >
                          {t.title}
                        </span>
                      </div>
                      <div
                        className="text-[10px] mt-0.5 font-mono-tech"
                        style={{
                          color: isBlocked
                            ? 'var(--oros-status-danger)'
                            : isDone
                              ? 'var(--oros-status-success)'
                              : 'var(--oros-text-secondary)',
                        }}
                      >
                        {isBlocked ? 'Boss Bottleneck' : t.project} · +{t.xpReward} XP
                      </div>
                    </div>
                    <span
                      className="font-mono-tech text-[10px] shrink-0 font-bold tabular-nums"
                      style={{
                        color: isBlocked ? 'var(--oros-status-warning)' : 'var(--oros-status-success)',
                      }}
                    >
                      {t.efficiency}% EFF
                    </span>
                  </div>

                  <div className="mt-2.5 flex items-center gap-3">
                    <div className="flex-1 h-1.5 rounded-full bg-white/[0.08] overflow-hidden">
                      <motion.div
                        animate={{ width: `${t.progress}%` }}
                        transition={{ duration: 0.55 }}
                        className="h-full rounded-full"
                        style={{
                          backgroundColor: isBlocked
                            ? 'var(--oros-status-danger)'
                            : isDone
                              ? 'var(--oros-status-success)'
                              : resolvedAccentPrimary,
                        }}
                      />
                    </div>
                    <span className="font-mono-tech text-[10px] text-slate-400 w-8 text-right tabular-nums">
                      {t.progress}%
                    </span>
                  </div>
                </div>
              );
            })}

            <div className="pt-1 flex justify-center">
              <button
                onClick={handleRefresh}
                className="h-9 px-5 rounded-full font-mono-tech text-[10px] uppercase tracking-widest font-semibold text-amber-100 border border-amber-400/40 transition hover:brightness-115 flex items-center gap-2"
                style={{
                  background: 'linear-gradient(180deg, rgba(245,158,11,0.45), rgba(194,65,12,0.55))',
                  boxShadow: '0 0 26px rgba(245, 158, 11, 0.35)',
                }}
              >
                <RefreshCw className={`w-3 h-3 ${refreshing ? 'animate-spin' : ''}`} />
                <span>REFRESH TELEMETRY (+15 XP)</span>
              </button>
            </div>
          </SpotlightCard>
        </div>

        {/* CENTER COLUMN (4 cols): MISSION READINESS + TELEMETRY CHART + AI SUGGESTION */}
        <div className="xl:col-span-4 space-y-4">
          <SpotlightCard className="p-5">
            <div className="flex items-start justify-between">
              <div>
                <div className="font-mono-tech text-[10px] tracking-widest text-slate-400">
                  WORKSPACE STATUS:{' '}
                  <span style={{ color: resolvedAccentPrimary }} className="font-bold">
                    SINCRONIZADO
                  </span>
                </div>
                <h2 className="font-display text-2xl font-bold text-white tracking-wide mt-1">
                  OROS-PRIME
                </h2>
                <p className="text-xs text-slate-400">Missão Neural & Segundo Cérebro</p>
              </div>

              <div className="relative w-14 h-14 flex items-center justify-center shrink-0">
                <svg className="w-14 h-14 -rotate-90" viewBox="0 0 56 56">
                  <circle cx="28" cy="28" r="22" fill="none" stroke="rgba(255,255,255,0.09)" strokeWidth="4" />
                  <circle
                    cx="28"
                    cy="28"
                    r="22"
                    fill="none"
                    stroke={resolvedAccentPrimary}
                    strokeWidth="4"
                    strokeLinecap="round"
                    strokeDasharray={`${(readinessPct / 100) * 138.2} 138.2`}
                    style={{ filter: `drop-shadow(0 0 6px ${resolvedAccentPrimary})` }}
                  />
                </svg>
                <div className="absolute inset-0 flex flex-col items-center justify-center">
                  <span className="font-mono-tech text-xs font-bold text-white tabular-nums">{readinessPct}%</span>
                  <span className="font-mono-tech text-[7px] text-slate-400">READY</span>
                </div>
              </div>
            </div>

            <div className="mt-4 pb-4 border-b border-white/[0.07] flex items-baseline justify-between">
              <div>
                <div className="font-mono-tech text-[9px] uppercase tracking-widest text-slate-500">
                  Ciclo Orbital de Foco
                </div>
                <div className="font-mono-tech text-2xl font-bold tracking-wider mt-1 flex items-center gap-1.5 tabular-nums">
                  <span style={{ color: 'var(--oros-status-success)' }}>04</span>
                  <span className="text-slate-600">:</span>
                  <span className="text-white">28</span>
                  <span className="text-slate-600">:</span>
                  <span className="text-white">16</span>
                </div>
              </div>
              <div className="text-right font-mono-tech text-[10px] text-slate-400">
                <div>STREAK: {gamification.streakDays} DIAS</div>
                <div style={{ color: resolvedAccentPrimary }}>COMBO {gamification.multiplier}x</div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 my-4">
              <SpotlightCard bloom="rose" ticks={false} className="p-3.5">
                <div className="flex justify-between font-mono-tech text-[10px] text-rose-300/80">
                  <span>CORE</span>
                  <span>4/5</span>
                </div>
                <div className="font-display text-lg font-bold text-white mt-2 tabular-nums">82%</div>
                <div className="text-[11px] text-rose-100/80">Mission Control</div>
              </SpotlightCard>

              <SpotlightCard bloom="amber" ticks={false} className="p-3.5">
                <div className="flex justify-between font-mono-tech text-[10px] text-amber-300/80">
                  <span>SYNC</span>
                  <span>4/5</span>
                </div>
                <div className="font-display text-lg font-bold text-white mt-2 tabular-nums">76%</div>
                <div className="text-[11px] text-amber-100/80">Agentes Ativos</div>
              </SpotlightCard>

              <SpotlightCard bloom="cyan" ticks={false} className="p-3.5">
                <div className="flex justify-between font-mono-tech text-[10px] text-cyan-300/80">
                  <span>VAULT</span>
                  <span>5/5</span>
                </div>
                <div className="font-display text-lg font-bold text-white mt-2 tabular-nums">91%</div>
                <div className="text-[11px] text-cyan-100/80">Cortex Graph</div>
              </SpotlightCard>

              <SpotlightCard ticks={false} className="p-3.5">
                <div className="flex justify-between font-mono-tech text-[10px] text-emerald-300/80">
                  <span>VOICE</span>
                  <span>5/5</span>
                </div>
                <div className="font-display text-lg font-bold text-white mt-2 tabular-nums">96%</div>
                <div className="text-[11px] text-slate-300">Audio Matrix</div>
              </SpotlightCard>
            </div>

            <div className="pt-1">
              <div className="font-mono-tech text-[10px] uppercase tracking-widest text-slate-400 mb-2">
                TELEMETRIA COGNITIVA EM TEMPO REAL
              </div>
              <TelemetryChart />
            </div>
          </SpotlightCard>

          <SpotlightCard bloom="ai" className="p-4">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-start gap-3">
                <div className="w-9 h-9 rounded-xl bg-purple-500/20 border border-purple-400/40 flex items-center justify-center text-purple-300 shrink-0 shadow-[0_0_20px_rgba(168,85,247,0.4)]">
                  <IconNeuralSpark className="w-4 h-4" />
                </div>
                <div>
                  <div className="font-mono-tech text-[10px] uppercase tracking-widest text-purple-300 font-semibold">
                    AI SUGGESTION // PROATIVO
                  </div>
                  <div className="text-xs font-semibold text-white mt-0.5">
                    Desbloquear Boss ORS-108 (+450 XP)
                  </div>
                  <p className="text-[11px] text-slate-300/85 mt-0.5 leading-snug">
                    {config.identity.assistantName} mapeou 3 nós no Cortex Vault que aceleram essa entrega.
                  </p>
                </div>
              </div>
              <button
                onClick={() => {
                  setActiveView('core');
                  sendPromptToOros('Executar simulação preditiva dos gargalos atuais', {
                    onThemeRequest: applyThemePack,
                    onNavigate: setActiveView,
                  });
                }}
                className="shrink-0 h-8 px-3.5 rounded-full font-mono-tech text-[10px] font-semibold text-white bg-purple-500/35 hover:bg-purple-500/55 border border-purple-300/40 shadow-[0_0_20px_rgba(168,85,247,0.4)] transition"
              >
                SIMULAR
              </button>
            </div>
          </SpotlightCard>
        </div>

        {/* RIGHT COLUMN (4 cols): LIVE OROS MINI-CORE + QUICK AI PROMPT */}
        <div className="xl:col-span-4 space-y-4">
          <SpotlightCard className="p-5 flex flex-col">
            <div className="flex items-center justify-between mb-3">
              <span className="font-display font-semibold text-sm text-white">
                Núcleo {config.identity.assistantName}
              </span>
              <div className="flex items-center p-0.5 rounded-full bg-black/40 border border-white/10 font-mono-tech text-[9px]">
                {(['core', 'status', 'brief'] as const).map((tab) => (
                  <button
                    key={tab}
                    onClick={() => {
                      soundEngine.playClick();
                      setRightTab(tab);
                    }}
                    className={`px-2.5 py-1 rounded-full uppercase transition ${
                      rightTab === tab ? 'bg-white/15 text-white' : 'text-slate-400 hover:text-white'
                    }`}
                  >
                    {tab === 'core' ? 'Órbita' : tab === 'status' ? 'Estados' : 'Vault'}
                  </button>
                ))}
              </div>
            </div>

            {rightTab === 'core' && (
              <>
                <div className="relative h-[264px] rounded-[var(--oros-radius-control)] bg-black/45 border border-white/[0.06] overflow-hidden">
                  <OrosOrbitalCore
                    mini
                    state={cognitiveState}
                    pingSignal={pingSignal}
                    themePrimary={resolvedAccentPrimary}
                    themeSecondary={resolvedAccentSecondary}
                    syncIdleToTheme={config.syncCoreToTheme}
                    onCoreClick={() => {
                      fireCorePing();
                      awardXp(10, 'Ping Orbital');
                    }}
                  />
                  <div className="absolute top-2.5 left-3 font-mono-tech text-[9px] text-slate-400 pointer-events-none">
                    ARRASTE 3D · CLIQUE PARA PING (+10 XP)
                  </div>
                  <div className="absolute bottom-2.5 right-3 font-mono-tech text-[9px] px-2 py-0.5 rounded-full bg-black/60 border border-white/10 text-slate-300 pointer-events-none">
                    STATE // {cognitiveState.toUpperCase()}
                  </div>
                </div>

                <div className="grid grid-cols-4 gap-2 mt-3">
                  {(
                    [
                      { id: 'idle', label: 'Repouso', color: '#00f0ff' },
                      { id: 'listening', label: 'Ouvir', color: '#00ffaa' },
                      { id: 'processing', label: 'Pensar', color: '#ffaa00' },
                      { id: 'speaking', label: 'Falar', color: '#b84dff' },
                    ] as const
                  ).map((st) => (
                    <button
                      key={st.id}
                      onClick={() => setCognitiveState(st.id)}
                      className={`h-8 px-2 rounded-lg text-[10px] font-medium border transition flex items-center justify-center gap-1.5 ${
                        cognitiveState === st.id
                          ? 'bg-white/10 text-white'
                          : 'bg-white/[0.02] border-white/[0.07] text-slate-400 hover:text-white'
                      }`}
                      style={
                        cognitiveState === st.id
                          ? { borderColor: st.color, boxShadow: `0 0 14px ${st.color}33` }
                          : undefined
                      }
                    >
                      <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: st.color }} />
                      <span>{st.label}</span>
                    </button>
                  ))}
                </div>
              </>
            )}

            {rightTab === 'status' && (
              <div className="h-[308px] flex flex-col justify-between py-1 space-y-2">
                {[
                  { name: 'Rede Sináptica Central', spec: '48 Nós Fibonacci 3D', val: '100%' },
                  { name: 'Astrolábio Giroscópico', spec: '4 Anéis · 376 Partículas', val: 'ATIVO' },
                  { name: 'Pontes Sináptico-Orbitais', spec: '18 Canais Híbridos', val: '14.8 Hz' },
                  { name: 'Pacote de Tema Ativo', spec: activePack.name, val: 'SYNC' },
                ].map((row) => (
                  <div
                    key={row.name}
                    className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.07] flex items-center justify-between"
                  >
                    <div>
                      <div className="text-xs font-medium text-white">{row.name}</div>
                      <div className="text-[10px] text-slate-400 font-mono-tech">{row.spec}</div>
                    </div>
                    <span className="font-mono-tech text-[10px] font-bold" style={{ color: resolvedAccentPrimary }}>
                      {row.val}
                    </span>
                  </div>
                ))}
              </div>
            )}

            {rightTab === 'brief' && (
              <div className="h-[308px] overflow-y-auto space-y-2 py-1">
                {notes.slice(0, 4).map((note) => (
                  <button
                    key={note.id}
                    onClick={() => {
                      soundEngine.playClick();
                      setActiveView('knowledge');
                    }}
                    className="w-full text-left p-3 rounded-xl bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.07] transition"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-white">{note.title}</span>
                      <span className="font-mono-tech text-[9px] text-slate-500">{note.cluster}</span>
                    </div>
                    <p className="text-[11px] text-slate-400 line-clamp-2 mt-1">
                      {note.content.replace(/^#.*\n+/, '')}
                    </p>
                  </button>
                ))}
              </div>
            )}

            <button
              onClick={() => {
                soundEngine.playPing();
                setActiveView('core');
              }}
              className="mt-4 w-full h-10 rounded-full font-mono-tech text-[11px] tracking-widest uppercase font-semibold bg-white/[0.06] hover:bg-white/[0.12] border border-white/15 text-white transition flex items-center justify-center gap-2"
            >
              <IconOrbitalCore className="w-4 h-4" style={{ color: resolvedAccentPrimary }} />
              <span>EXPANDIR CÂMARA JARVIS</span>
            </button>
          </SpotlightCard>

          <SpotlightCard bloom="ai" className="p-4">
            <form onSubmit={handleQuickSubmit} className="space-y-3">
              <div className="rounded-[var(--oros-radius-control)] bg-black/45 border border-white/10 p-3 focus-within:border-purple-400/50 transition">
                <textarea
                  rows={2}
                  value={quickPrompt}
                  onChange={(e) => setQuickPrompt(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      handleQuickSubmit();
                    }
                  }}
                  placeholder={`Fale com ${config.identity.assistantName}... Ex: "Mudar tema para Catppuccin" ou "Resumo do dia"`}
                  className="w-full bg-transparent text-xs text-white placeholder:text-slate-500 resize-none focus:outline-none"
                />
                <div className="flex items-center justify-between mt-2 pt-2 border-t border-white/[0.06]">
                  <button
                    type="button"
                    onClick={() => {
                      setCognitiveState('listening');
                      setActiveView('core');
                    }}
                    className="w-8 h-8 rounded-full bg-white/[0.06] hover:bg-white/15 text-slate-300 hover:text-white flex items-center justify-center transition"
                    title="Abrir modo de voz"
                  >
                    <Mic className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="submit"
                    className="h-8 px-3.5 rounded-full text-[11px] font-semibold text-white bg-purple-500/80 hover:bg-purple-500 shadow-[0_0_18px_rgba(168,85,247,0.5)] transition flex items-center gap-1.5"
                  >
                    <Send className="w-3 h-3" />
                    <span>Enviar</span>
                  </button>
                </div>
              </div>

              <button
                type="button"
                onClick={() => {
                  setActiveView('core');
                  sendPromptToOros('Fazer resumo operacional do dia', {
                    onThemeRequest: applyThemePack,
                    onNavigate: setActiveView,
                  });
                }}
                className="w-full h-9 px-4 rounded-full bg-white/[0.05] hover:bg-white/[0.1] border border-white/10 font-mono-tech text-[10px] tracking-widest uppercase text-amber-300 font-semibold flex items-center justify-center gap-2 transition"
              >
                <Play className="w-3 h-3 fill-current" />
                <span>RUN BRIEFING SIMULATION</span>
              </button>
            </form>
          </SpotlightCard>
        </div>
      </div>
    </div>
  );
};
