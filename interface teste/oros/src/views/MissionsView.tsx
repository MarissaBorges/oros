import React, { useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertTriangle,
  Calendar,
  Check,
  CheckCircle2,
  ChevronDown,
  Circle,
  Flame,
  Plus,
  Rocket,
  ShieldAlert,
  Sparkles,
  Trophy,
  Zap,
} from 'lucide-react';
import { SpotlightCard } from '../components/ui/SpotlightCard';
import {
  IconFlameStreak,
  IconMissionsQuest,
  IconNeuralSpark,
  IconRankBadge,
} from '../components/icons/OrosIcons';
import {
  SpaceId,
  TaskPriority,
  TaskStatus,
  useWorkspace,
  WORKSPACE_SPACES,
} from '../store/WorkspaceContext';
import { useCustomization } from '../store/CustomizationContext';
import { useNotifications } from '../libraries/notifications/NotificationLayer';

const STATUS_META: Record<TaskStatus, { label: string; color: string }> = {
  'in-progress': { label: 'Em Execução', color: '#38bdf8' },
  blocked: { label: 'Boss Bottleneck', color: '#f43f5e' },
  planned: { label: 'Planejada', color: '#a855f7' },
  done: { label: 'Concluída', color: '#10b981' },
};

const RANK_STYLE: Record<'S' | 'A' | 'B', { bg: string; border: string; text: string }> = {
  S: { bg: 'rgba(245,158,11,0.16)', border: 'rgba(245,158,11,0.55)', text: '#fbbf24' },
  A: { bg: 'rgba(168,85,247,0.16)', border: 'rgba(168,85,247,0.5)', text: '#c084fc' },
  B: { bg: 'rgba(56,189,248,0.14)', border: 'rgba(56,189,248,0.45)', text: '#38bdf8' },
};

const SCENARIOS = [
  {
    id: 'baseline',
    name: 'BASELINE',
    conf: '75% conf',
    desc: 'Trajetória atual sem intervenção adicional no Boss ORS-108.',
    date: '2026-12-04',
    risks: '3 RISKS',
    riskColor: '#f59e0b',
  },
  {
    id: 'optimistic',
    name: 'OPTIMISTIC',
    conf: '89% conf',
    desc: 'Com agentes redirecionados e desbloqueio hoje (+450 XP).',
    date: '2026-11-26',
    risks: '1 RISK',
    riskColor: '#10b981',
  },
  {
    id: 'pessimistic',
    name: 'PESSIMISTIC',
    conf: '62% conf',
    desc: 'Se a latência do daemon persistir no próximo sprint.',
    date: '2026-12-18',
    risks: '6 RISKS',
    riskColor: '#f43f5e',
  },
];

export const MissionsView: React.FC = () => {
  const {
    tasks,
    activeSpace,
    addTask,
    toggleTaskDone,
    toggleTaskCheckpoint,
    boostTaskProgress,
    updateTaskStatus,
    gamification,
  } = useWorkspace();
  const { resolvedAccentPrimary, resolvedAccentSecondary } = useCustomization();
  const { notify } = useNotifications();

  const [filterSpace, setFilterSpace] = useState<'all' | SpaceId>('all');
  const [filterStatus, setFilterStatus] = useState<'all' | TaskStatus>('all');
  const [expandedTaskId, setExpandedTaskId] = useState<string>(tasks[0]?.id ?? '');
  const [selectedScenario, setSelectedScenario] = useState<string>('optimistic');
  const [newTitle, setNewTitle] = useState('');
  const [newPriority, setNewPriority] = useState<TaskPriority>('high');

  const filtered = tasks.filter((t) => {
    if (filterSpace !== 'all' && t.space !== filterSpace) return false;
    if (filterStatus !== 'all' && t.status !== filterStatus) return false;
    return true;
  });

  const bossCount = tasks.filter((t) => t.status === 'blocked').length;
  const activeCount = tasks.filter((t) => t.status === 'in-progress').length;
  const doneCount = tasks.filter((t) => t.status === 'done').length;
  const availableXp = tasks
    .filter((t) => t.status !== 'done')
    .reduce((acc, t) => acc + t.xpReward, 0);

  const xpPct = Math.round((gamification.xpIntoLevel / gamification.xpForNextLevel) * 100);

  // Campaign breakdown by Space
  const campaigns = useMemo(() => {
    return WORKSPACE_SPACES.map((sp) => {
      const spTasks = tasks.filter((t) => t.space === sp.id);
      const avg = spTasks.length
        ? Math.round(spTasks.reduce((a, b) => a + b.progress, 0) / spTasks.length)
        : 0;
      const done = spTasks.filter((t) => t.status === 'done').length;
      return { ...sp, total: spTasks.length, done, progress: avg };
    });
  }, [tasks]);

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    addTask(newTitle.trim(), filterSpace === 'all' ? activeSpace : filterSpace, newPriority);
    notify({
      title: 'Nova Quest Forjada',
      message: `"${newTitle.trim()}" entrou no pipeline com checkpoints prontos.`,
      level: 'success',
      code: 'QUEST // NEW',
    });
    setNewTitle('');
  };

  return (
    <div className="h-full overflow-y-auto px-4 pb-8 pt-2 space-y-4">
      {/* GAMIFIED CAMPAIGN & PROGRESSION HEADER */}
      <SpotlightCard bloom="accent" className="p-5">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-4 border-b border-white/[0.08]">
          <div className="flex items-start gap-3.5">
            <div
              className="w-11 h-11 rounded-2xl flex items-center justify-center shrink-0 border border-white/15"
              style={{
                background: `linear-gradient(135deg, color-mix(in srgb, ${resolvedAccentPrimary} 25%, transparent), rgba(0,0,0,0.45))`,
                color: resolvedAccentPrimary,
              }}
            >
              <IconMissionsQuest className="w-6 h-6" />
            </div>
            <div>
              <div className="flex items-center gap-2 font-mono-tech text-[10px] tracking-[0.22em] uppercase">
                <span style={{ color: resolvedAccentPrimary }}>CAMPAIGN ENGINE // LINEAR QUESTS</span>
                <span className="text-white/20">•</span>
                <span className="text-amber-400 flex items-center gap-1">
                  <IconFlameStreak className="w-3 h-3" /> {gamification.streakDays} DIAS STREAK
                </span>
              </div>
              <h1 className="font-display text-xl font-bold text-white mt-0.5">
                Missões, Projetos & Progressão Neural
              </h1>
            </div>
          </div>

          {/* Live Operator XP & Combo Multiplier Panel */}
          <div className="flex items-center gap-4 px-4 py-2.5 rounded-2xl bg-black/35 border border-white/10 min-w-[290px]">
            <div
              className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0"
              style={{
                background: `linear-gradient(135deg, ${resolvedAccentPrimary}, ${resolvedAccentSecondary})`,
                color: '#000',
              }}
            >
              <IconRankBadge className="w-5 h-5" />
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center justify-between gap-2 font-mono-tech text-[10px]">
                <span className="text-white font-bold">
                  LVL {gamification.level} · {gamification.rankTitle.toUpperCase()}
                </span>
                <span style={{ color: resolvedAccentPrimary }} className="font-bold">
                  {gamification.multiplier}x COMBO
                </span>
              </div>
              <div className="h-2 rounded-full bg-white/10 overflow-hidden mt-1.5">
                <motion.div
                  animate={{ width: `${xpPct}%` }}
                  transition={{ duration: 0.55, ease: [0.16, 1, 0.3, 1] }}
                  className="h-full rounded-full xp-bar-fill"
                />
              </div>
              <div className="flex justify-between font-mono-tech text-[9px] text-slate-400 mt-1">
                <span>{gamification.xp.toLocaleString('pt-BR')} XP TOTAL</span>
                <span>
                  {gamification.xpIntoLevel} / {gamification.xpForNextLevel} PRÓX. NÍVEL
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* 4 Pixel-Perfect KPI Tiles */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 pt-4">
          <SpotlightCard bloom="rose" ticks={false} className="p-4">
            <div className="flex items-center justify-between font-mono-tech text-[10px] text-rose-300">
              <ShieldAlert className="w-4 h-4" />
              <span>BOSS ALERT</span>
            </div>
            <div className="font-display text-3xl font-bold text-white mt-2.5 tabular-nums">{bossCount}</div>
            <div className="text-[11px] text-rose-100/75 mt-0.5">Gargalos Críticos</div>
          </SpotlightCard>

          <SpotlightCard bloom="cyan" ticks={false} className="p-4">
            <div className="flex items-center justify-between font-mono-tech text-[10px] text-cyan-300">
              <Rocket className="w-4 h-4" />
              <span>IN FLIGHT</span>
            </div>
            <div className="font-display text-3xl font-bold text-white mt-2.5 tabular-nums">{activeCount}</div>
            <div className="text-[11px] text-cyan-100/75 mt-0.5">Quests Ativas</div>
          </SpotlightCard>

          <SpotlightCard bloom="amber" ticks={false} className="p-4">
            <div className="flex items-center justify-between font-mono-tech text-[10px] text-amber-300">
              <Zap className="w-4 h-4" />
              <span>BOUNTY POOL</span>
            </div>
            <div className="font-display text-3xl font-bold text-white mt-2.5 tabular-nums">
              +{availableXp}
            </div>
            <div className="text-[11px] text-amber-100/75 mt-0.5">XP Disponível no Pipeline</div>
          </SpotlightCard>

          <SpotlightCard bloom="ai" ticks={false} className="p-4">
            <div className="flex items-center justify-between font-mono-tech text-[10px] text-purple-300">
              <Trophy className="w-4 h-4" />
              <span>VICTORIES</span>
            </div>
            <div className="font-display text-3xl font-bold text-white mt-2.5 tabular-nums">
              {doneCount}/{tasks.length}
            </div>
            <div className="text-[11px] text-purple-100/75 mt-0.5">Missões Concluídas</div>
          </SpotlightCard>
        </div>
      </SpotlightCard>

      {/* MAIN GRID: QUEST PIPELINE (8 cols) + CAMPAIGN RINGS & SIMULATION (4 cols) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        {/* LEFT: GAMIFIED LINEAR QUEST BOARD */}
        <SpotlightCard className="xl:col-span-8 p-5 space-y-4">
          {/* Filters Row */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-1.5 font-mono-tech text-[10px]">
              <button
                onClick={() => setFilterSpace('all')}
                className={`h-7 px-3 rounded-full border transition ${
                  filterSpace === 'all'
                    ? 'bg-white/15 border-white/30 text-white'
                    : 'bg-white/[0.03] border-white/10 text-slate-400 hover:text-white'
                }`}
              >
                TODOS SPACES
              </button>
              {WORKSPACE_SPACES.map((sp) => (
                <button
                  key={sp.id}
                  onClick={() => setFilterSpace(sp.id)}
                  className={`h-7 px-3 rounded-full border transition inline-flex items-center gap-1.5 ${
                    filterSpace === sp.id
                      ? 'bg-white/15 border-white/30 text-white'
                      : 'bg-white/[0.03] border-white/10 text-slate-400 hover:text-white'
                  }`}
                >
                  <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: sp.color }} />
                  {sp.name.split(' ')[0]}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-1 font-mono-tech text-[10px]">
              {(['all', 'in-progress', 'blocked', 'planned', 'done'] as const).map((st) => (
                <button
                  key={st}
                  onClick={() => setFilterStatus(st)}
                  className={`h-7 px-2.5 rounded-full border transition ${
                    filterStatus === st
                      ? 'bg-white/15 border-white/30 text-white'
                      : 'border-white/10 text-slate-400 hover:text-white'
                  }`}
                >
                  {st === 'all' ? 'Todas' : STATUS_META[st].label}
                </button>
              ))}
            </div>
          </div>

          {/* Quick Forge Quest Form */}
          <form onSubmit={handleCreate} className="flex flex-wrap sm:flex-nowrap items-center gap-2">
            <input
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="Forjar nova quest / missão (Enter para criar e ganhar +35 XP)..."
              className="flex-1 h-10 min-w-[220px] px-3.5 rounded-[var(--oros-radius-control)] bg-black/45 border border-white/10 focus:border-white/30 text-xs text-white placeholder:text-slate-500 focus:outline-none"
            />
            <select
              value={newPriority}
              onChange={(e) => setNewPriority(e.target.value as TaskPriority)}
              className="h-10 px-3 rounded-[var(--oros-radius-control)] bg-black/55 border border-white/10 text-xs text-slate-200 focus:outline-none"
            >
              <option value="critical">Rank S · Crítica (+350 XP)</option>
              <option value="high">Rank A · Alta (+220 XP)</option>
              <option value="medium">Rank B · Média (+140 XP)</option>
            </select>
            <button
              type="submit"
              className="h-10 px-4 rounded-[var(--oros-radius-control)] text-xs font-semibold text-black flex items-center gap-1.5 transition hover:brightness-110 shrink-0"
              style={{
                backgroundColor: resolvedAccentPrimary,
                boxShadow: `0 0 22px color-mix(in srgb, ${resolvedAccentPrimary} 40%, transparent)`,
              }}
            >
              <Plus className="w-4 h-4" />
              <span>Forjar Quest</span>
            </button>
          </form>

          {/* Expandable Gamified Quest Rows */}
          <div className="space-y-2.5">
            {filtered.map((task) => {
              const isExpanded = expandedTaskId === task.id;
              const statusInfo = STATUS_META[task.status];
              const rankMeta = RANK_STYLE[task.rank];
              const isBoss = task.status === 'blocked';
              const isDone = task.status === 'done';

              return (
                <motion.div
                  layout
                  key={task.id}
                  className={`rounded-[var(--oros-radius-control)] border transition overflow-hidden ${
                    isExpanded
                      ? 'bg-white/[0.08] border-white/25 shadow-[0_12px_36px_rgba(0,0,0,0.45)]'
                      : 'bg-white/[0.025] hover:bg-white/[0.055] border-white/[0.08]'
                  }`}
                  style={
                    isBoss
                      ? {
                          borderColor: 'rgba(244,63,94,0.42)',
                          background:
                            'linear-gradient(90deg, rgba(244,63,94,0.12), rgba(255,255,255,0.03) 50%)',
                        }
                      : undefined
                  }
                >
                  {/* Row Header */}
                  <div
                    onClick={() => setExpandedTaskId(isExpanded ? '' : task.id)}
                    className="p-4 flex flex-wrap items-center justify-between gap-3 cursor-pointer"
                  >
                    <div className="flex items-center gap-3 min-w-0 flex-1">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleTaskDone(task.id);
                        }}
                        className="w-7 h-7 rounded-lg flex items-center justify-center shrink-0 bg-white/[0.05] hover:bg-emerald-500/20 border border-white/10 transition"
                        title={isDone ? 'Reabrir missão' : `Completar missão (+${task.xpReward} XP)`}
                      >
                        {isDone ? (
                          <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                        ) : (
                          <Circle className="w-4 h-4 text-slate-400" />
                        )}
                      </button>

                      {/* Rank Badge */}
                      <span
                        className="w-7 h-7 rounded-lg font-mono-tech text-xs font-extrabold flex items-center justify-center shrink-0 border"
                        style={{
                          backgroundColor: rankMeta.bg,
                          borderColor: rankMeta.border,
                          color: rankMeta.text,
                        }}
                      >
                        {task.rank}
                      </span>

                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-mono-tech text-[10px] text-slate-400">{task.code}</span>
                          {isBoss && (
                            <span className="font-mono-tech text-[9px] px-1.5 py-0.5 rounded bg-rose-500/25 border border-rose-400/50 text-rose-200 font-bold flex items-center gap-1">
                              <Flame className="w-2.5 h-2.5" /> BOSS
                            </span>
                          )}
                          <span
                            className={`text-sm font-semibold truncate ${
                              isDone ? 'line-through text-slate-500' : 'text-white'
                            }`}
                          >
                            {task.title}
                          </span>
                        </div>

                        {/* Progress Bar + Project Meta */}
                        <div className="flex items-center gap-3 mt-2">
                          <div className="w-36 sm:w-48 h-1.5 rounded-full bg-white/[0.08] overflow-hidden">
                            <motion.div
                              animate={{ width: `${task.progress}%` }}
                              transition={{ duration: 0.45 }}
                              className="h-full rounded-full"
                              style={{
                                backgroundColor: isBoss
                                  ? '#f43f5e'
                                  : isDone
                                    ? '#10b981'
                                    : resolvedAccentPrimary,
                              }}
                            />
                          </div>
                          <span className="font-mono-tech text-[10px] text-white font-bold tabular-nums">
                            {task.progress}%
                          </span>
                          <span className="font-mono-tech text-[10px] text-slate-400 hidden sm:inline">
                            {task.project} · {task.eta}
                          </span>
                        </div>
                      </div>
                    </div>

                    {/* Right Bounty + Quick Boost + Expand */}
                    <div className="flex items-center gap-2 shrink-0">
                      <span
                        className="h-7 px-2.5 rounded-full font-mono-tech text-[10px] font-bold flex items-center gap-1 border"
                        style={{
                          color: isDone ? '#10b981' : resolvedAccentPrimary,
                          backgroundColor: isDone
                            ? 'rgba(16,185,129,0.12)'
                            : `color-mix(in srgb, ${resolvedAccentPrimary} 12%, transparent)`,
                          borderColor: isDone
                            ? 'rgba(16,185,129,0.35)'
                            : `color-mix(in srgb, ${resolvedAccentPrimary} 35%, transparent)`,
                        }}
                      >
                        <IconNeuralSpark className="w-3 h-3" />
                        {isDone ? 'COLETADO' : `+${task.xpReward} XP`}
                      </span>

                      {!isDone && (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            boostTaskProgress(task.id, 25);
                          }}
                          title="Impulsionar progresso +25% (+30 XP)"
                          className="h-7 px-2.5 rounded-full bg-white/[0.06] hover:bg-white/[0.15] border border-white/15 font-mono-tech text-[10px] text-white transition"
                        >
                          +25%
                        </button>
                      )}

                      <ChevronDown
                        className={`w-4 h-4 text-slate-400 transition-transform ${
                          isExpanded ? 'rotate-180 text-white' : ''
                        }`}
                      />
                    </div>
                  </div>

                  {/* Expanded Interactive Checkpoints & Controls */}
                  <AnimatePresence initial={false}>
                    {isExpanded && (
                      <motion.div
                        initial={{ height: 0, opacity: 0 }}
                        animate={{ height: 'auto', opacity: 1 }}
                        exit={{ height: 0, opacity: 0 }}
                        transition={{ duration: 0.22 }}
                        className="overflow-hidden border-t border-white/[0.08] bg-black/25"
                      >
                        <div className="p-4 space-y-3">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-mono-tech text-[10px] uppercase tracking-widest text-slate-400">
                              CHECKPOINTS DA QUEST (+45 XP CADA)
                            </span>
                            <select
                              value={task.status}
                              onChange={(e) => updateTaskStatus(task.id, e.target.value as TaskStatus)}
                              className="h-7 px-2.5 rounded-full bg-black/55 border border-white/15 font-mono-tech text-[10px] focus:outline-none"
                              style={{ color: statusInfo.color }}
                            >
                              <option value="in-progress">Em Execução</option>
                              <option value="blocked">Boss Bottleneck</option>
                              <option value="planned">Planejada</option>
                              <option value="done">Concluída</option>
                            </select>
                          </div>

                          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                            {task.checkpoints.map((cp) => (
                              <button
                                key={cp.id}
                                type="button"
                                onClick={() => toggleTaskCheckpoint(task.id, cp.id)}
                                className={`p-2.5 rounded-xl border text-left flex items-center gap-2.5 transition ${
                                  cp.done
                                    ? 'bg-emerald-500/10 border-emerald-400/30 text-slate-300'
                                    : 'bg-white/[0.03] hover:bg-white/[0.07] border-white/10 text-white'
                                }`}
                              >
                                <span
                                  className={`w-4 h-4 rounded flex items-center justify-center shrink-0 border ${
                                    cp.done
                                      ? 'bg-emerald-400 border-emerald-300 text-black'
                                      : 'border-white/25'
                                  }`}
                                >
                                  {cp.done && <Check className="w-3 h-3 stroke-[3]" />}
                                </span>
                                <span className={`text-xs ${cp.done ? 'line-through opacity-70' : ''}`}>
                                  {cp.label}
                                </span>
                              </button>
                            ))}
                          </div>
                        </div>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </motion.div>
              );
            })}
          </div>
        </SpotlightCard>

        {/* RIGHT: PROJECT CAMPAIGN RINGS + TIMELINE SIMULATION */}
        <div className="xl:col-span-4 space-y-4">
          {/* Campaign Mastery Rings */}
          <SpotlightCard className="p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <div className="font-mono-tech text-[10px] uppercase tracking-widest text-slate-400">
                  CAMPANHAS POR SPACE
                </div>
                <div className="font-display text-sm font-bold text-white mt-0.5">
                  Progresso de Projetos
                </div>
              </div>
              <Sparkles className="w-4 h-4" style={{ color: resolvedAccentPrimary }} />
            </div>

            <div className="grid grid-cols-2 gap-3">
              {campaigns.map((camp) => (
                <button
                  key={camp.id}
                  onClick={() => setFilterSpace(filterSpace === camp.id ? 'all' : camp.id)}
                  className={`p-3 rounded-xl border text-left transition flex items-center gap-3 ${
                    filterSpace === camp.id
                      ? 'bg-white/[0.1] border-white/30'
                      : 'bg-white/[0.025] hover:bg-white/[0.06] border-white/[0.08]'
                  }`}
                >
                  <div className="relative w-11 h-11 shrink-0 flex items-center justify-center">
                    <svg className="w-11 h-11 -rotate-90" viewBox="0 0 44 44">
                      <circle cx="22" cy="22" r="17" fill="none" stroke="rgba(255,255,255,0.09)" strokeWidth="3.5" />
                      <circle
                        cx="22"
                        cy="22"
                        r="17"
                        fill="none"
                        stroke={camp.color}
                        strokeWidth="3.5"
                        strokeLinecap="round"
                        strokeDasharray={`${(camp.progress / 100) * 106.8} 106.8`}
                      />
                    </svg>
                    <span className="absolute font-mono-tech text-[10px] font-bold text-white tabular-nums">
                      {camp.progress}%
                    </span>
                  </div>
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-white truncate">
                      {camp.name.split(' ')[0]}
                    </div>
                    <div className="font-mono-tech text-[9px] text-slate-400 mt-0.5">
                      {camp.done}/{camp.total} QUESTS
                    </div>
                  </div>
                </button>
              ))}
            </div>
          </SpotlightCard>

          {/* Timeline Impact Simulation */}
          <SpotlightCard className="p-5 space-y-3">
            <div>
              <div className="font-mono-tech text-[10px] uppercase tracking-widest text-slate-400">
                TIMELINE IMPACT SIMULATION
              </div>
              <div className="font-display text-sm font-bold mt-0.5" style={{ color: resolvedAccentPrimary }}>
                PROJEÇÃO OROS-PRIME
              </div>
            </div>

            <div className="space-y-2.5">
              {SCENARIOS.map((sc) => {
                const active = selectedScenario === sc.id;
                return (
                  <button
                    key={sc.id}
                    onClick={() => {
                      setSelectedScenario(sc.id);
                      notify({
                        title: `Cenário ${sc.name} selecionado`,
                        message: `Entrega estimada em ${sc.date} (${sc.conf}).`,
                        level: sc.id === 'optimistic' ? 'success' : sc.id === 'pessimistic' ? 'warning' : 'info',
                        code: 'SIM // PROJ',
                      });
                    }}
                    className={`w-full text-left p-3.5 rounded-[var(--oros-radius-control)] border transition ${
                      active
                        ? 'bg-white/[0.11] border-white/30'
                        : 'bg-white/[0.025] hover:bg-white/[0.06] border-white/[0.08]'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono-tech text-xs font-bold tracking-wider text-white">
                        {sc.name}
                      </span>
                      <span className="font-mono-tech text-[10px]" style={{ color: sc.riskColor }}>
                        {sc.conf}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-300/80 mt-1.5 leading-relaxed">{sc.desc}</p>
                    <div className="flex items-center justify-between mt-3 pt-2.5 border-t border-white/[0.08] font-mono-tech text-[11px]">
                      <span className="flex items-center gap-1.5 text-white">
                        <Calendar className="w-3.5 h-3.5 text-slate-400" />
                        {sc.date}
                      </span>
                      <span style={{ color: sc.riskColor }} className="font-bold flex items-center gap-1">
                        <AlertTriangle className="w-3 h-3" /> {sc.risks}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          </SpotlightCard>
        </div>
      </div>
    </div>
  );
};
