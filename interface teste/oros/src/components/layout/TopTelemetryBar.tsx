import React, { useEffect, useState } from 'react';
import { Bell, Command, Volume2, VolumeX } from 'lucide-react';
import { IconFlameStreak, IconNeuralSpark, IconRankBadge, IconThemePrism } from '../icons/OrosIcons';
import { useCustomization } from '../../store/CustomizationContext';
import { useWorkspace, WORKSPACE_SPACES } from '../../store/WorkspaceContext';
import { useNotifications } from '../../libraries/notifications/NotificationLayer';
import { soundEngine } from '../../libraries/audio/soundEngine';

export const TopTelemetryBar: React.FC = () => {
  const { config, activePack, resolvedAccentPrimary, updateConfig } = useCustomization();
  const { activeSpace, setCommandOpen, setActiveView, fireCorePing, gamification, awardXp } =
    useWorkspace();
  const { notify } = useNotifications();
  const [clock, setClock] = useState(() =>
    new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  );

  useEffect(() => {
    const id = window.setInterval(() => {
      setClock(
        new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
      );
    }, 1000);
    return () => window.clearInterval(id);
  }, []);

  const currentSpace = WORKSPACE_SPACES.find((s) => s.id === activeSpace) ?? WORKSPACE_SPACES[0];

  return (
    <header className="relative z-20 px-4 pt-4 pb-2 flex items-center justify-between gap-3 shrink-0 h-[64px]">
      {/* Left Aerospace / IND.GRID Status Strip */}
      <div className="oros-panel h-10 px-4 flex items-center gap-3 text-[11px] font-mono-tech">
        <div className="flex items-center gap-2">
          <span
            className="w-2 h-2 rounded-full animate-pulse-orb"
            style={{
              backgroundColor: 'var(--oros-status-success)',
              boxShadow: '0 0 10px var(--oros-status-success)',
            }}
          />
          <span className="text-white font-semibold tracking-wider">SYS_ONLINE</span>
        </div>
        <span className="text-white/15">|</span>
        <div className="hidden sm:flex items-center gap-1.5 text-slate-400">
          <span>SPACE:</span>
          <span className="font-semibold" style={{ color: currentSpace.color }}>
            {currentSpace.code}
          </span>
        </div>
        <span className="text-white/15 hidden lg:inline">|</span>
        <div className="hidden lg:flex items-center gap-1.5 text-slate-400">
          <span>TEMA:</span>
          <span style={{ color: resolvedAccentPrimary }}>{activePack.name.toUpperCase()}</span>
        </div>
      </div>

      {/* Right Interactive Controls + Gamification Pill */}
      <div className="flex items-center gap-2">
        {/* Live Level / Streak / Combo Pill */}
        <button
          onClick={() => {
            soundEngine.playClick();
            setActiveView('missions');
          }}
          className="hidden xl:flex oros-panel oros-panel-interactive h-10 px-3.5 items-center gap-3 font-mono-tech text-[11px]"
          title="Ver progresso de Quests e XP"
        >
          <span className="flex items-center gap-1.5 text-white font-bold">
            <IconRankBadge className="w-4 h-4" style={{ color: resolvedAccentPrimary }} />
            LVL {gamification.level}
          </span>
          <span className="text-white/15">|</span>
          <span className="flex items-center gap-1 text-amber-400 font-semibold">
            <IconFlameStreak className="w-3.5 h-3.5" />
            {gamification.streakDays}d
          </span>
          <span className="text-white/15">|</span>
          <span style={{ color: resolvedAccentPrimary }} className="font-semibold">
            {gamification.multiplier}x XP
          </span>
        </button>

        <button
          onClick={() => {
            soundEngine.playClick();
            setCommandOpen(true);
          }}
          className="oros-panel oros-panel-interactive h-10 px-3.5 flex items-center gap-2 text-xs text-slate-300 hover:text-white"
        >
          <Command className="w-3.5 h-3.5" style={{ color: resolvedAccentPrimary }} />
          <span className="hidden md:inline">Comando...</span>
          <kbd className="font-mono-tech text-[9px] px-1.5 py-0.5 rounded bg-white/[0.06] border border-white/10 text-slate-400">
            Ctrl+K
          </kbd>
        </button>

        <button
          onClick={() => {
            fireCorePing();
            awardXp(15, 'Ping Sináptico');
            notify({
              title: `${config.identity.assistantName} Ping Sináptico`,
              message: 'Ressonância orbital calibrada. Todos os agentes respondendo em baixa latência.',
              level: 'ai',
              code: 'PING // 14.8Hz',
            });
          }}
          title="Disparar Ping Sináptico (+15 XP)"
          className="oros-panel oros-panel-interactive w-10 h-10 flex items-center justify-center text-slate-300 hover:text-white"
        >
          <IconNeuralSpark className="w-4 h-4" style={{ color: resolvedAccentPrimary }} />
        </button>

        <button
          onClick={() => {
            const next = !config.soundEnabled;
            updateConfig({ soundEnabled: next });
            if (next) {
              soundEngine.enabled = true;
              soundEngine.playClick();
            }
          }}
          title={config.soundEnabled ? 'Silenciar efeitos sonoros' : 'Ativar efeitos sonoros'}
          className="oros-panel oros-panel-interactive w-10 h-10 flex items-center justify-center text-slate-300 hover:text-white"
        >
          {config.soundEnabled ? <Volume2 className="w-4 h-4" /> : <VolumeX className="w-4 h-4 text-slate-500" />}
        </button>

        <button
          onClick={() => {
            notify({
              title: 'Boss Bottleneck Detectado',
              message: 'Missão ORS-108 oferece +450 XP de recompensa ao resolver o gargalo.',
              level: 'warning',
              code: 'QUEST // +450 XP',
            });
          }}
          title="Testar Notificação"
          className="oros-panel oros-panel-interactive w-10 h-10 flex items-center justify-center text-slate-300 hover:text-white"
        >
          <Bell className="w-4 h-4" />
        </button>

        <button
          onClick={() => {
            soundEngine.playClick();
            setActiveView('studio');
          }}
          title="Estúdio de Personalização"
          className="oros-panel oros-panel-interactive h-10 px-3 flex items-center gap-2 text-xs text-slate-300 hover:text-white"
        >
          <IconThemePrism className="w-4 h-4" style={{ color: resolvedAccentPrimary }} />
          <span className="hidden 2xl:inline font-mono-tech text-[10px]">ESTÚDIO</span>
        </button>

        <div className="oros-panel h-10 px-3.5 font-mono-tech text-xs text-white hidden sm:flex items-center tracking-wider tabular-nums">
          {clock}
        </div>
      </div>
    </header>
  );
};
