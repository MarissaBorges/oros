import React, { useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Activity,
  ArrowRight,
  Cpu,
  FileText,
  Layers,
  LayoutDashboard,
  ListChecks,
  Network,
  Palette,
  Play,
  Search,
  Sparkles,
} from 'lucide-react';
import { useWorkspace, WorkspaceViewId } from '../../store/WorkspaceContext';
import { useCustomization } from '../../store/CustomizationContext';
import { THEME_PACK_LIST } from '../../libraries/themes/themePacks';
import { BACKGROUND_LIST } from '../../libraries/backgrounds/backgroundRegistry';
import { useNotifications } from '../../libraries/notifications/NotificationLayer';
import { soundEngine } from '../../libraries/audio/soundEngine';

interface CommandItem {
  id: string;
  group: string;
  title: string;
  subtitle: string;
  icon: React.ReactNode;
  badge?: string;
  action: () => void;
}

export const CommandPalette: React.FC = () => {
  const {
    commandOpen,
    setCommandOpen,
    setActiveView,
    setCognitiveState,
    fireCorePing,
    sendPromptToOros,
    tasks,
    notes,
    setSelectedNoteId,
  } = useWorkspace();
  const { config, applyThemePack, updateConfig, triggerBootPreview, resolvedAccentPrimary } = useCustomization();
  const { notify } = useNotifications();
  const [query, setQuery] = useState('');
  const [selectedIdx, setSelectedIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        soundEngine.playClick();
        setCommandOpen(!commandOpen);
      }
      if (e.key === 'Escape' && commandOpen) {
        setCommandOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [commandOpen, setCommandOpen]);

  useEffect(() => {
    if (commandOpen) {
      setQuery('');
      setSelectedIdx(0);
      window.setTimeout(() => inputRef.current?.focus(), 40);
    }
  }, [commandOpen]);

  const commands: CommandItem[] = useMemo(() => {
    const nav = (view: WorkspaceViewId) => () => {
      setActiveView(view);
      setCommandOpen(false);
      soundEngine.playClick();
    };

    const base: CommandItem[] = [
      {
        id: 'nav-dash',
        group: 'Navegação',
        title: 'Abrir Command Deck (Dashboard)',
        subtitle: 'Visão geral de telemetria, missões e mini-núcleo',
        icon: <LayoutDashboard className="w-4 h-4" />,
        badge: 'VIEW',
        action: nav('dashboard'),
      },
      {
        id: 'nav-core',
        group: 'Navegação',
        title: `Entrar na Câmara JARVIS (${config.identity.assistantName})`,
        subtitle: 'Tela imersiva exclusiva para interagir com o núcleo por voz e texto',
        icon: <Cpu className="w-4 h-4" />,
        badge: 'CORE',
        action: nav('core'),
      },
      {
        id: 'nav-missions',
        group: 'Navegação',
        title: 'Abrir Missões & Pipelines (Linear)',
        subtitle: `${tasks.length} missões ativas e simulação de cenários`,
        icon: <ListChecks className="w-4 h-4" />,
        badge: 'TASKS',
        action: nav('missions'),
      },
      {
        id: 'nav-cortex',
        group: 'Navegação',
        title: 'Abrir Cortex — Segundo Cérebro (Obsidian)',
        subtitle: `${notes.length} nós interconectados no grafo de conhecimento`,
        icon: <Network className="w-4 h-4" />,
        badge: 'GRAPH',
        action: nav('knowledge'),
      },
      {
        id: 'nav-studio',
        group: 'Navegação',
        title: 'Abrir Estúdio de Personalização',
        subtitle: 'Temas, fontes, fundos animados, loaders e notificações',
        icon: <Palette className="w-4 h-4" />,
        badge: 'THEMES',
        action: nav('studio'),
      },
      {
        id: 'core-ping',
        group: 'Ações do Núcleo',
        title: 'Disparar Ping Sináptico Global',
        subtitle: 'Envia onda de choque energética pelos anéis giroscópicos',
        icon: <Sparkles className="w-4 h-4" />,
        badge: 'PING',
        action: () => {
          fireCorePing();
          notify({
            title: 'Ping Sináptico Enviado',
            message: 'Impulso propagado pelos 4 anéis orbitais.',
            level: 'ai',
          });
          setCommandOpen(false);
        },
      },
      {
        id: 'core-listen',
        group: 'Ações do Núcleo',
        title: 'Estado Cognitivo: Ouvindo',
        subtitle: 'Contração gravitacional para captação de áudio',
        icon: <Activity className="w-4 h-4 text-emerald-400" />,
        badge: 'STATE',
        action: () => {
          setCognitiveState('listening');
          setActiveView('core');
          setCommandOpen(false);
        },
      },
      {
        id: 'core-process',
        group: 'Ações do Núcleo',
        title: 'Estado Cognitivo: Processando',
        subtitle: 'Alinhamento harmônico e cascata sináptica acelerada',
        icon: <Activity className="w-4 h-4 text-amber-400" />,
        badge: 'STATE',
        action: () => {
          setCognitiveState('processing');
          setActiveView('core');
          setCommandOpen(false);
        },
      },
      {
        id: 'boot-preview',
        group: 'Ações do Núcleo',
        title: 'Reproduzir Tela de Carregamento (Boot Preview)',
        subtitle: `Estilo atual: ${config.loader}`,
        icon: <Play className="w-4 h-4" />,
        badge: 'BOOT',
        action: () => {
          setCommandOpen(false);
          triggerBootPreview();
        },
      },
    ];

    const themeCmds: CommandItem[] = THEME_PACK_LIST.map((pack) => ({
      id: `theme-${pack.id}`,
      group: 'Pacotes de Tema',
      title: `Aplicar Tema: ${pack.name}`,
      subtitle: pack.tagline,
      icon: (
        <span
          className="w-3.5 h-3.5 rounded-full block border border-white/30"
          style={{ backgroundColor: pack.palette.accentPrimary }}
        />
      ),
      badge: pack.badge,
      action: () => {
        applyThemePack(pack.id);
        notify({
          title: `Tema ${pack.name} ativado`,
          message: `Fundo, tipografia e geometria sincronizados (${pack.inspiration}).`,
          level: 'success',
          code: 'THEME // SYNC',
        });
        setCommandOpen(false);
      },
    }));

    const bgCmds: CommandItem[] = BACKGROUND_LIST.map((bg) => ({
      id: `bg-${bg.id}`,
      group: 'Fundos Animados',
      title: `Fundo Animado: ${bg.name}`,
      subtitle: bg.description,
      icon: <Layers className="w-4 h-4" />,
      badge: bg.vibe,
      action: () => {
        updateConfig({ background: bg.id });
        soundEngine.playClick();
        setCommandOpen(false);
      },
    }));

    const noteCmds: CommandItem[] = notes.map((note) => ({
      id: `note-${note.id}`,
      group: 'Notas do Segundo Cérebro',
      title: note.title,
      subtitle: `Cluster ${note.cluster} · Atualizado ${note.updatedAt}`,
      icon: <FileText className="w-4 h-4" />,
      badge: 'NOTE',
      action: () => {
        setSelectedNoteId(note.id);
        setActiveView('knowledge');
        soundEngine.playClick();
        setCommandOpen(false);
      },
    }));

    return [...base, ...themeCmds, ...bgCmds, ...noteCmds];
  }, [
    config.identity.assistantName,
    config.loader,
    tasks.length,
    notes,
    applyThemePack,
    fireCorePing,
    notify,
    setActiveView,
    setCognitiveState,
    setCommandOpen,
    setSelectedNoteId,
    triggerBootPreview,
    updateConfig,
  ]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands.slice(0, 14);
    const matched = commands.filter(
      (c) =>
        c.title.toLowerCase().includes(q) ||
        c.subtitle.toLowerCase().includes(q) ||
        c.group.toLowerCase().includes(q)
    );
    return [
      {
        id: 'ask-oros-direct',
        group: `Perguntar ao ${config.identity.assistantName}`,
        title: `Enviar para o Núcleo: "${query.trim()}"`,
        subtitle: 'Abre a Câmara JARVIS e processa o comando com o assistente',
        icon: <Sparkles className="w-4 h-4" style={{ color: resolvedAccentPrimary }} />,
        badge: 'AI RUN',
        action: () => {
          setActiveView('core');
          setCommandOpen(false);
          sendPromptToOros(query.trim(), {
            onThemeRequest: applyThemePack,
            onNavigate: setActiveView,
          });
        },
      },
      ...matched.slice(0, 12),
    ];
  }, [
    query,
    commands,
    config.identity.assistantName,
    resolvedAccentPrimary,
    setActiveView,
    setCommandOpen,
    sendPromptToOros,
    applyThemePack,
  ]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setSelectedIdx((i) => (i + 1) % Math.max(1, filtered.length));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setSelectedIdx((i) => (i - 1 + filtered.length) % Math.max(1, filtered.length));
    } else if (e.key === 'Enter' && filtered[selectedIdx]) {
      e.preventDefault();
      filtered[selectedIdx].action();
    }
  };

  return (
    <AnimatePresence>
      {commandOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.16 }}
          onClick={() => setCommandOpen(false)}
          className="fixed inset-0 z-[70] bg-black/65 backdrop-blur-md flex items-start justify-center pt-[12vh] px-4"
        >
          <motion.div
            initial={{ opacity: 0, y: -16, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -12, scale: 0.97 }}
            transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-2xl oros-panel oros-ticks overflow-hidden shadow-[0_30px_90px_rgba(0,0,0,0.88)]"
            style={{ borderColor: `color-mix(in srgb, ${resolvedAccentPrimary} 42%, transparent)` }}
          >
            {/* Input Bar */}
            <div className="flex items-center gap-3 px-4 py-3.5 border-b border-white/10">
              <Search className="w-4 h-4 shrink-0" style={{ color: resolvedAccentPrimary }} />
              <input
                ref={inputRef}
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setSelectedIdx(0);
                }}
                onKeyDown={handleKeyDown}
                placeholder={`Comandar ${config.identity.assistantName}, trocar tema, buscar notas ou missões...`}
                className="flex-1 bg-transparent text-sm text-white placeholder:text-slate-500 focus:outline-none"
              />
              <kbd className="font-mono-tech text-[10px] px-1.5 py-0.5 rounded bg-white/5 border border-white/10 text-slate-400">
                ESC
              </kbd>
            </div>

            {/* Results List */}
            <div className="max-h-[54vh] overflow-y-auto p-2 space-y-1">
              {filtered.map((item, idx) => {
                const active = idx === selectedIdx;
                return (
                  <button
                    key={item.id}
                    onMouseEnter={() => setSelectedIdx(idx)}
                    onClick={item.action}
                    className={`w-full flex items-center justify-between gap-3 px-3 py-2.5 rounded-[var(--oros-radius-control)] text-left transition ${
                      active ? 'bg-white/[0.09] text-white' : 'text-slate-300 hover:bg-white/[0.04]'
                    }`}
                    style={
                      active
                        ? {
                            boxShadow: `inset 2px 0 0 ${resolvedAccentPrimary}`,
                          }
                        : undefined
                    }
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <div
                        className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0 border border-white/10 bg-black/35"
                        style={active ? { color: resolvedAccentPrimary, borderColor: `${resolvedAccentPrimary}66` } : undefined}
                      >
                        {item.icon}
                      </div>
                      <div className="min-w-0">
                        <div className="text-xs font-semibold truncate">{item.title}</div>
                        <div className="text-[11px] text-slate-400 truncate">{item.subtitle}</div>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      {item.badge && (
                        <span className="font-mono-tech text-[9px] px-1.5 py-0.5 rounded bg-white/[0.06] text-slate-400">
                          {item.badge}
                        </span>
                      )}
                      {active && <ArrowRight className="w-3.5 h-3.5" style={{ color: resolvedAccentPrimary }} />}
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Footer */}
            <div className="px-4 py-2 border-t border-white/10 flex items-center justify-between font-mono-tech text-[10px] text-slate-500 bg-black/30">
              <span>RAYCAST // OROS COMMAND ENGINE</span>
              <span>↑↓ NAVEGAR · ENTER EXECUTAR</span>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
