import React, { useMemo, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import {
  BookOpen,
  Code2,
  Compass,
  Link2,
  Maximize2,
  Plus,
  Search,
  Sparkles,
  Zap,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { SpotlightCard } from '../components/ui/SpotlightCard';
import { IconCortexVault, IconNeuralSpark, IconVaultNode } from '../components/icons/OrosIcons';
import { KnowledgeNote, useWorkspace } from '../store/WorkspaceContext';
import { useCustomization } from '../store/CustomizationContext';
import { useNotifications } from '../libraries/notifications/NotificationLayer';
import { soundEngine } from '../libraries/audio/soundEngine';

const CLUSTER_COLORS: Record<KnowledgeNote['cluster'], string> = {
  Arquitetura: '#00f0ff',
  Agentes: '#a855f7',
  Design: '#f59e0b',
  Pessoal: '#10b981',
};

type MasteryTier = {
  name: 'Seed' | 'Synapse' | 'Conduit' | 'Nexus' | 'Singularity';
  level: number;
  pct: number;
  score: number;
};

function extractWikiLinks(content: string): string[] {
  const matches = content.match(/\[\[([^\]]+)\]\]/g) ?? [];
  return matches.map((m) => m.slice(2, -2).trim());
}

function computeNodeMastery(note: KnowledgeNote, connCount: number): MasteryTier {
  const words = note.content.trim().split(/\s+/).filter(Boolean).length;
  const score = Math.min(100, connCount * 16 + Math.min(48, Math.round(words * 0.9)));
  if (score >= 85) return { name: 'Singularity', level: 5, pct: 100, score };
  if (score >= 66) return { name: 'Nexus', level: 4, pct: Math.round(((score - 66) / 19) * 100), score };
  if (score >= 46) return { name: 'Conduit', level: 3, pct: Math.round(((score - 46) / 20) * 100), score };
  if (score >= 26) return { name: 'Synapse', level: 2, pct: Math.round(((score - 26) / 20) * 100), score };
  return { name: 'Seed', level: 1, pct: Math.round((score / 26) * 100), score };
}

export const KnowledgeGraphView: React.FC = () => {
  const { notes, selectedNoteId, setSelectedNoteId, updateNoteContent, addNote, awardXp } =
    useWorkspace();
  const { resolvedAccentPrimary } = useCustomization();
  const { notify } = useNotifications();

  const [search, setSearch] = useState('');
  const [newTitle, setNewTitle] = useState('');
  const [newCluster, setNewCluster] = useState<KnowledgeNote['cluster']>('Arquitetura');
  const [editorMode, setEditorMode] = useState<'edit' | 'preview'>('preview');
  const [zoom, setZoom] = useState(1);
  const [pulseWave, setPulseWave] = useState(0);
  const [nodeOverrides, setNodeOverrides] = useState<Record<string, { x: number; y: number }>>({});
  const draggingRef = useRef<string | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);

  const selectedNote = notes.find((n) => n.id === selectedNoteId) ?? notes[0];

  const { positionedNodes, edges, backlinks, masteryMap, clusterStats, vaultScore } = useMemo(() => {
    const byTitle = new Map(notes.map((n) => [n.title.toLowerCase(), n]));
    const posNodes = notes.map((n) => ({
      ...n,
      px: (nodeOverrides[n.id]?.x ?? n.x) * 700,
      py: (nodeOverrides[n.id]?.y ?? n.y) * 460,
    }));

    const edgeList: Array<{ from: string; to: string }> = [];
    const backlinkMap: Record<string, KnowledgeNote[]> = {};

    notes.forEach((n) => {
      const links = extractWikiLinks(n.content);
      links.forEach((targetTitle) => {
        const target = byTitle.get(targetTitle.toLowerCase());
        if (target && target.id !== n.id) {
          edgeList.push({ from: n.id, to: target.id });
          if (!backlinkMap[target.id]) backlinkMap[target.id] = [];
          if (!backlinkMap[target.id].some((x) => x.id === n.id)) {
            backlinkMap[target.id].push(n);
          }
        }
      });
    });

    const mMap: Record<string, MasteryTier> = {};
    notes.forEach((n) => {
      const conn = edgeList.filter((e) => e.from === n.id || e.to === n.id).length;
      mMap[n.id] = computeNodeMastery(n, conn);
    });

    const clusters = (Object.keys(CLUSTER_COLORS) as KnowledgeNote['cluster'][]).map((cl) => {
      const clNotes = notes.filter((n) => n.cluster === cl);
      const avg = clNotes.length
        ? Math.round(clNotes.reduce((acc, n) => acc + mMap[n.id].score, 0) / clNotes.length)
        : 0;
      return { name: cl, count: clNotes.length, mastery: avg, color: CLUSTER_COLORS[cl] };
    });

    const totalVault = Math.round(
      notes.reduce((acc, n) => acc + mMap[n.id].score, 0) / Math.max(1, notes.length)
    );

    return {
      positionedNodes: posNodes,
      edges: edgeList,
      backlinks: backlinkMap,
      masteryMap: mMap,
      clusterStats: clusters,
      vaultScore: totalVault,
    };
  }, [notes, nodeOverrides]);

  const handleSvgPointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!draggingRef.current || !svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const nx = Math.max(0.08, Math.min(0.92, (e.clientX - rect.left) / rect.width));
    const ny = Math.max(0.08, Math.min(0.92, (e.clientY - rect.top) / rect.height));
    setNodeOverrides((prev) => ({ ...prev, [draggingRef.current!]: { x: nx, y: ny } }));
  };

  const handleCreateNote = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    addNote(newTitle.trim(), newCluster);
    setEditorMode('edit');
    notify({
      title: 'Sinapse Forjada no Cortex Vault',
      message: `Nó "${newTitle.trim()}" conectado ao Núcleo (+80 XP).`,
      level: 'ai',
      code: 'VAULT // +80 XP',
    });
    setNewTitle('');
  };

  const triggerSynapsePulse = () => {
    setPulseWave((w) => w + 1);
    awardXp(20, 'Pulso de Ressonância no Vault');
    soundEngine.playPing();
  };

  const outgoingTitles = selectedNote ? extractWikiLinks(selectedNote.content) : [];
  const incomingNotes = selectedNote ? backlinks[selectedNote.id] ?? [] : [];
  const selectedMastery = selectedNote ? masteryMap[selectedNote.id] : null;

  // Render Markdown preview with clickable [[WikiLinks]]
  const renderRichPreview = (content: string) => {
    const lines = content.split('\n');
    return lines.map((line, idx) => {
      if (line.startsWith('# ')) {
        return (
          <h3 key={idx} className="font-display text-base font-bold text-white mb-2">
            {line.slice(2)}
          </h3>
        );
      }
      if (!line.trim()) return <div key={idx} className="h-2" />;

      const parts = line.split(/(\[\[[^\]]+\]\])/g);
      return (
        <p key={idx} className="text-xs text-slate-300 leading-relaxed mb-1.5">
          {parts.map((part, pIdx) => {
            if (part.startsWith('[[') && part.endsWith(']]')) {
              const title = part.slice(2, -2).trim();
              const target = notes.find((n) => n.title.toLowerCase() === title.toLowerCase());
              return (
                <button
                  key={pIdx}
                  onClick={() => {
                    if (target) {
                      soundEngine.playClick();
                      setSelectedNoteId(target.id);
                    }
                  }}
                  className="inline-flex items-center gap-1 mx-0.5 px-2 py-0.5 rounded-full font-mono-tech text-[10px] font-semibold border transition hover:brightness-125"
                  style={{
                    color: resolvedAccentPrimary,
                    backgroundColor: `color-mix(in srgb, ${resolvedAccentPrimary} 14%, transparent)`,
                    borderColor: `color-mix(in srgb, ${resolvedAccentPrimary} 40%, transparent)`,
                  }}
                >
                  <Link2 className="w-2.5 h-2.5" />
                  {title}
                </button>
              );
            }
            return <span key={pIdx}>{part}</span>;
          })}
        </p>
      );
    });
  };

  return (
    <div className="h-full overflow-y-auto px-4 pb-8 pt-2 space-y-4">
      {/* GAMIFIED VAULT SKILL-TREE HEADER */}
      <SpotlightCard bloom="accent" className="p-4 md:p-5">
        <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div
              className="w-11 h-11 rounded-2xl flex items-center justify-center shrink-0 border border-white/15"
              style={{
                background: `linear-gradient(135deg, color-mix(in srgb, ${resolvedAccentPrimary} 25%, transparent), rgba(0,0,0,0.45))`,
                color: resolvedAccentPrimary,
              }}
            >
              <IconCortexVault className="w-6 h-6" />
            </div>
            <div>
              <div className="font-mono-tech text-[10px] tracking-[0.22em] uppercase" style={{ color: resolvedAccentPrimary }}>
                OBSIDIAN CORTEX VAULT // SKILL CONSTELLATION
              </div>
              <h1 className="font-display text-xl font-bold text-white mt-0.5">
                Segundo Cérebro Gamificado
              </h1>
              <p className="text-xs text-slate-400 mt-0.5">
                Conecte ideias com <code className="text-white/90">[[WikiLinks]]</code> para evoluir nós de{' '}
                <span className="text-slate-300">Seed</span> até{' '}
                <span style={{ color: resolvedAccentPrimary }}>Singularity</span> e ganhar XP.
              </p>
            </div>
          </div>

          {/* Cluster Skill Tree Bars */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 flex-1 max-w-2xl">
            {clusterStats.map((cl) => (
              <div
                key={cl.name}
                className="p-2.5 rounded-xl bg-black/35 border border-white/[0.08]"
              >
                <div className="flex items-center justify-between font-mono-tech text-[9px]">
                  <span style={{ color: cl.color }} className="font-bold uppercase">
                    {cl.name}
                  </span>
                  <span className="text-white tabular-nums">{cl.mastery}%</span>
                </div>
                <div className="h-1.5 rounded-full bg-white/10 overflow-hidden mt-1.5">
                  <motion.div
                    animate={{ width: `${cl.mastery}%` }}
                    transition={{ duration: 0.6 }}
                    className="h-full rounded-full"
                    style={{ backgroundColor: cl.color, boxShadow: `0 0 10px ${cl.color}` }}
                  />
                </div>
                <div className="font-mono-tech text-[9px] text-slate-500 mt-1">
                  {cl.count} NÓS · TIER {Math.max(1, Math.ceil(cl.mastery / 20))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </SpotlightCard>

      {/* MAIN SPLIT: CONSTELLATION GRAPH (7 cols) + VAULT INSPECTOR & EDITOR (5 cols) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 min-h-[560px]">
        {/* LEFT: CONSTELLATION SKILL GRAPH */}
        <SpotlightCard className="xl:col-span-7 p-4 flex flex-col">
          {/* Toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div className="flex items-center gap-2 font-mono-tech text-[10px] text-slate-300">
              <span className="px-2.5 py-1 rounded-full bg-white/[0.06] border border-white/10">
                SINAPSES: <strong className="text-white">{edges.length}</strong>
              </span>
              <span className="px-2.5 py-1 rounded-full bg-white/[0.06] border border-white/10">
                MAESTRIA VAULT: <strong style={{ color: resolvedAccentPrimary }}>{vaultScore}%</strong>
              </span>
            </div>

            <div className="flex items-center gap-1.5">
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Filtrar nós..."
                  className="h-8 pl-8 pr-3 rounded-full bg-black/45 border border-white/10 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-white/30 w-40"
                />
              </div>

              <button
                onClick={triggerSynapsePulse}
                title="Pulsar rede sináptica (+20 XP)"
                className="h-8 px-2.5 rounded-full bg-white/[0.06] hover:bg-white/[0.14] border border-white/10 font-mono-tech text-[10px] text-white flex items-center gap-1 transition"
              >
                <Zap className="w-3 h-3" style={{ color: resolvedAccentPrimary }} />
                <span>Pulsar</span>
              </button>

              <button
                onClick={() => setZoom((z) => Math.min(1.4, Number((z + 0.15).toFixed(2))))}
                className="w-8 h-8 rounded-full bg-white/[0.05] hover:bg-white/[0.12] border border-white/10 flex items-center justify-center text-slate-300"
              >
                <ZoomIn className="w-3.5 h-3.5" />
              </button>
              <button
                onClick={() => setZoom((z) => Math.max(0.7, Number((z - 0.15).toFixed(2))))}
                className="w-8 h-8 rounded-full bg-white/[0.05] hover:bg-white/[0.12] border border-white/10 flex items-center justify-center text-slate-300"
              >
                <ZoomOut className="w-3.5 h-3.5" />
              </button>
              <button
                onClick={() => setZoom(1)}
                className="w-8 h-8 rounded-full bg-white/[0.05] hover:bg-white/[0.12] border border-white/10 flex items-center justify-center text-slate-300"
                title="Resetar Zoom"
              >
                <Maximize2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          {/* Interactive Constellation SVG */}
          <div className="relative flex-1 min-h-[380px] rounded-[var(--oros-radius-control)] bg-black/45 border border-white/[0.07] overflow-hidden">
            <svg
              ref={svgRef}
              viewBox="0 0 700 460"
              className="w-full h-full select-none"
              onPointerMove={handleSvgPointerMove}
              onPointerUp={() => {
                draggingRef.current = null;
              }}
              onPointerLeave={() => {
                draggingRef.current = null;
              }}
            >
              <defs>
                <filter id="vault-node-glow" x="-60%" y="-60%" width="220%" height="220%">
                  <feGaussianBlur stdDeviation="4.5" result="blur" />
                  <feMerge>
                    <feMergeNode in="blur" />
                    <feMergeNode in="SourceGraphic" />
                  </feMerge>
                </filter>
              </defs>

              <g transform={`translate(${350 * (1 - zoom)}, ${230 * (1 - zoom)}) scale(${zoom})`}>
                {/* Subtle orbital constellation guide rings */}
                <circle cx="350" cy="230" r="115" fill="none" stroke="rgba(255,255,255,0.04)" strokeDasharray="3 8" />
                <circle cx="350" cy="230" r="205" fill="none" stroke="rgba(255,255,255,0.035)" strokeDasharray="2 10" />

                {/* Shockwave pulse when user clicks Pulsar */}
                {pulseWave > 0 && (
                  <motion.circle
                    key={pulseWave}
                    cx="350"
                    cy="230"
                    fill="none"
                    stroke={resolvedAccentPrimary}
                    strokeWidth="2"
                    initial={{ r: 16, opacity: 0.9 }}
                    animate={{ r: 320, opacity: 0 }}
                    transition={{ duration: 1.1, ease: 'easeOut' }}
                  />
                )}

                {/* Synaptic Edges + Animated Traveling Energy Pulses */}
                {edges.map((e, i) => {
                  const a = positionedNodes.find((n) => n.id === e.from);
                  const b = positionedNodes.find((n) => n.id === e.to);
                  if (!a || !b) return null;
                  const highlight = a.id === selectedNote?.id || b.id === selectedNote?.id;
                  const pathId = `edge-path-${i}`;
                  return (
                    <g key={`${e.from}-${e.to}-${i}`}>
                      <path
                        id={pathId}
                        d={`M ${a.px} ${a.py} L ${b.px} ${b.py}`}
                        stroke={highlight ? resolvedAccentPrimary : 'rgba(255,255,255,0.2)'}
                        strokeWidth={highlight ? 1.8 : 0.95}
                        strokeOpacity={highlight ? 0.85 : 0.32}
                        fill="none"
                      />
                      {/* Animated traveling synapse spark */}
                      <circle r={highlight ? 2.6 : 1.7} fill={highlight ? '#ffffff' : resolvedAccentPrimary} opacity={highlight ? 0.95 : 0.55}>
                        <animateMotion
                          dur={`${2.4 + (i % 4) * 0.65}s`}
                          repeatCount="indefinite"
                          path={`M ${a.px} ${a.py} L ${b.px} ${b.py}`}
                        />
                      </circle>
                    </g>
                  );
                })}

                {/* Skill-Tree Constellation Nodes */}
                {positionedNodes.map((n) => {
                  const isSelected = n.id === selectedNote?.id;
                  const matchSearch =
                    !search.trim() ||
                    n.title.toLowerCase().includes(search.toLowerCase()) ||
                    n.cluster.toLowerCase().includes(search.toLowerCase());
                  const color = CLUSTER_COLORS[n.cluster];
                  const m = masteryMap[n.id];
                  const radius = 8 + m.level * 2.1;

                  return (
                    <g
                      key={n.id}
                      transform={`translate(${n.px}, ${n.py})`}
                      opacity={matchSearch ? 1 : 0.2}
                      className="cursor-grab active:cursor-grabbing"
                      onPointerDown={(ev) => {
                        ev.stopPropagation();
                        draggingRef.current = n.id;
                        setSelectedNoteId(n.id);
                        soundEngine.playClick();
                      }}
                    >
                      {/* Mastery Orbital Ring for Nexus / Singularity nodes */}
                      {(m.level >= 4 || isSelected) && (
                        <circle
                          r={radius + 8}
                          fill="none"
                          stroke={color}
                          strokeWidth={isSelected ? '1.5' : '0.95'}
                          strokeDasharray={m.level === 5 ? 'none' : '4 4'}
                          opacity={isSelected ? 0.9 : 0.48}
                        />
                      )}
                      <circle
                        r={radius}
                        fill={isSelected ? '#ffffff' : color}
                        stroke={color}
                        strokeWidth={isSelected ? 3 : 1.6}
                        filter="url(#vault-node-glow)"
                      />
                      {/* Tier Number inside node */}
                      <text
                        y="3"
                        textAnchor="middle"
                        fill="#05070b"
                        fontSize="8.5"
                        fontWeight="800"
                        fontFamily="var(--oros-font-mono)"
                      >
                        T{m.level}
                      </text>
                      <text
                        y={radius + 16}
                        textAnchor="middle"
                        fill={isSelected ? '#ffffff' : '#cbd5e1'}
                        fontSize={isSelected ? '11.5' : '10'}
                        fontWeight={isSelected ? '700' : '500'}
                        fontFamily="var(--oros-font-sans)"
                      >
                        {n.title}
                      </text>
                    </g>
                  );
                })}
              </g>
            </svg>

            <div className="absolute bottom-2.5 left-3 font-mono-tech text-[9px] text-slate-400 pointer-events-none">
              ARRASTE QUALQUER NÓ · T1 SEED → T5 SINGULARITY
            </div>
          </div>

          {/* Forge New Knowledge Node Bar */}
          <form onSubmit={handleCreateNote} className="mt-3 flex flex-wrap sm:flex-nowrap gap-2">
            <input
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="Forjar novo nó de conhecimento (+80 XP)..."
              className="flex-1 h-10 px-3.5 rounded-[var(--oros-radius-control)] bg-black/45 border border-white/10 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-white/30"
            />
            <select
              value={newCluster}
              onChange={(e) => setNewCluster(e.target.value as KnowledgeNote['cluster'])}
              className="h-10 px-3 rounded-[var(--oros-radius-control)] bg-black/55 border border-white/10 text-xs text-slate-200 focus:outline-none"
            >
              <option value="Arquitetura">Arquitetura</option>
              <option value="Agentes">Agentes</option>
              <option value="Design">Design</option>
              <option value="Pessoal">Pessoal</option>
            </select>
            <button
              type="submit"
              className="h-10 px-4 rounded-[var(--oros-radius-control)] text-xs font-semibold text-black flex items-center gap-1.5 shrink-0"
              style={{ backgroundColor: resolvedAccentPrimary }}
            >
              <Plus className="w-4 h-4" />
              <span>Forjar Nó</span>
            </button>
          </form>
        </SpotlightCard>

        {/* RIGHT: GAMIFIED NODE INSPECTOR & MARKDOWN VAULT */}
        <SpotlightCard className="xl:col-span-5 p-5 flex flex-col">
          {selectedNote && selectedMastery && (
            <>
              {/* Node Header + Mastery Tier */}
              <div className="pb-4 border-b border-white/[0.08] space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2 font-mono-tech text-[10px]">
                      <span
                        className="px-2 py-0.5 rounded-full font-bold"
                        style={{
                          color: CLUSTER_COLORS[selectedNote.cluster],
                          backgroundColor: `${CLUSTER_COLORS[selectedNote.cluster]}22`,
                        }}
                      >
                        {selectedNote.cluster.toUpperCase()}
                      </span>
                      <span className="text-slate-500">EDITADO: {selectedNote.updatedAt}</span>
                    </div>
                    <h2 className="font-display text-lg font-bold text-white mt-1.5 flex items-center gap-2">
                      <IconVaultNode
                        className="w-5 h-5 shrink-0"
                        style={{ color: CLUSTER_COLORS[selectedNote.cluster] }}
                      />
                      <span>{selectedNote.title}</span>
                    </h2>
                  </div>

                  {/* Mode Switcher Edit / Preview */}
                  <div className="flex items-center p-0.5 rounded-full bg-black/45 border border-white/10 font-mono-tech text-[10px] shrink-0">
                    <button
                      onClick={() => setEditorMode('preview')}
                      className={`px-2.5 py-1 rounded-full flex items-center gap-1 transition ${
                        editorMode === 'preview' ? 'bg-white/15 text-white' : 'text-slate-400'
                      }`}
                    >
                      <BookOpen className="w-3 h-3" /> Ler
                    </button>
                    <button
                      onClick={() => setEditorMode('edit')}
                      className={`px-2.5 py-1 rounded-full flex items-center gap-1 transition ${
                        editorMode === 'edit' ? 'bg-white/15 text-white' : 'text-slate-400'
                      }`}
                    >
                      <Code2 className="w-3 h-3" /> Editar
                    </button>
                  </div>
                </div>

                {/* Node Mastery Progression Bar */}
                <div className="p-3 rounded-xl bg-black/35 border border-white/[0.08]">
                  <div className="flex items-center justify-between font-mono-tech text-[10px]">
                    <span className="flex items-center gap-1.5 text-white font-bold">
                      <IconNeuralSpark className="w-3.5 h-3.5" style={{ color: resolvedAccentPrimary }} />
                      TIER {selectedMastery.level} · {selectedMastery.name.toUpperCase()}
                    </span>
                    <span style={{ color: resolvedAccentPrimary }} className="font-bold tabular-nums">
                      SCORE {selectedMastery.score}/100
                    </span>
                  </div>
                  <div className="h-1.5 rounded-full bg-white/10 overflow-hidden mt-2">
                    <motion.div
                      animate={{ width: `${selectedMastery.score}%` }}
                      transition={{ duration: 0.45 }}
                      className="h-full rounded-full xp-bar-fill"
                    />
                  </div>
                  <div className="font-mono-tech text-[9px] text-slate-400 mt-1.5">
                    Dica: adicione novos links <span className="text-white">[[Nota]]</span> para ganhar +55 XP e subir o tier deste nó.
                  </div>
                </div>
              </div>

              {/* Body: Rich Preview OR Live Markdown Editor */}
              <div className="flex-1 my-4 flex flex-col min-h-[210px]">
                {editorMode === 'preview' ? (
                  <div className="flex-1 p-4 rounded-[var(--oros-radius-control)] bg-black/35 border border-white/[0.08] overflow-y-auto">
                    {renderRichPreview(selectedNote.content)}
                  </div>
                ) : (
                  <textarea
                    value={selectedNote.content}
                    onChange={(e) => updateNoteContent(selectedNote.id, e.target.value)}
                    className="flex-1 min-h-[210px] w-full p-4 rounded-[var(--oros-radius-control)] bg-black/45 border border-white/15 focus:border-white/35 text-xs leading-relaxed font-mono-tech text-slate-200 resize-none focus:outline-none"
                  />
                )}
              </div>

              {/* Synaptic Links & Backlinks */}
              <div className="space-y-3 pt-3 border-t border-white/[0.08]">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <div className="font-mono-tech text-[9px] uppercase tracking-widest text-slate-400 flex items-center gap-1.5 mb-2">
                      <Compass className="w-3 h-3" style={{ color: resolvedAccentPrimary }} />
                      <span>SAÍDA ({outgoingTitles.length})</span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {outgoingTitles.length === 0 ? (
                        <span className="text-[11px] text-slate-500">Sem links [[...]]</span>
                      ) : (
                        outgoingTitles.map((title) => {
                          const target = notes.find((n) => n.title.toLowerCase() === title.toLowerCase());
                          return (
                            <button
                              key={title}
                              onClick={() => target && setSelectedNoteId(target.id)}
                              className="text-[10px] px-2.5 py-1 rounded-full bg-white/[0.06] hover:bg-white/[0.14] border border-white/10 text-slate-200 transition"
                            >
                              → {title}
                            </button>
                          );
                        })
                      )}
                    </div>
                  </div>

                  <div>
                    <div className="font-mono-tech text-[9px] uppercase tracking-widest text-slate-400 flex items-center gap-1.5 mb-2">
                      <Sparkles className="w-3 h-3 text-purple-400" />
                      <span>BACKLINKS ({incomingNotes.length})</span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {incomingNotes.length === 0 ? (
                        <span className="text-[11px] text-slate-500">Nenhum backlink ainda</span>
                      ) : (
                        incomingNotes.map((bn) => (
                          <button
                            key={bn.id}
                            onClick={() => setSelectedNoteId(bn.id)}
                            className="text-[10px] px-2.5 py-1 rounded-full bg-purple-500/15 hover:bg-purple-500/30 border border-purple-400/30 text-purple-200 transition"
                          >
                            ← {bn.title}
                          </button>
                        ))
                      )}
                    </div>
                  </div>
                </div>
              </div>
            </>
          )}
        </SpotlightCard>
      </div>
    </div>
  );
};
