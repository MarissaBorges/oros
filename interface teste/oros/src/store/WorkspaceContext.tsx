import React, { createContext, useCallback, useContext, useMemo, useRef, useState } from 'react';
import { CognitiveState, ThemePackId } from '../libraries/themes/types';
import { soundEngine } from '../libraries/audio/soundEngine';

export type WorkspaceViewId = 'dashboard' | 'core' | 'missions' | 'knowledge' | 'studio';
export type SpaceId = 'mission' | 'cortex' | 'lab' | 'personal';

export interface SpaceDefinition {
  id: SpaceId;
  name: string;
  code: string;
  color: string;
  description: string;
}

export const WORKSPACE_SPACES: SpaceDefinition[] = [
  { id: 'mission', name: 'Mission Control', code: 'SPC-01', color: '#00f0ff', description: 'Operações e projetos críticos' },
  { id: 'cortex', name: 'Cortex Neural', code: 'SPC-02', color: '#a855f7', description: 'Segundo cérebro e pesquisa' },
  { id: 'lab', name: 'OROS Lab', code: 'SPC-03', color: '#f59e0b', description: 'Experimentos, agentes e automação' },
  { id: 'personal', name: 'Orbital Life', code: 'SPC-04', color: '#10b981', description: 'Rotina, foco e metas pessoais' },
];

export type TaskStatus = 'in-progress' | 'blocked' | 'planned' | 'done';
export type TaskPriority = 'critical' | 'high' | 'medium' | 'low';

export interface TaskCheckpoint {
  id: string;
  label: string;
  done: boolean;
}

export interface MissionTask {
  id: string;
  code: string;
  title: string;
  project: string;
  space: SpaceId;
  status: TaskStatus;
  priority: TaskPriority;
  progress: number;
  eta: string;
  efficiency: number;
  xpReward: number;
  rank: 'S' | 'A' | 'B';
  tags: string[];
  checkpoints: TaskCheckpoint[];
}

export interface KnowledgeNote {
  id: string;
  title: string;
  cluster: 'Arquitetura' | 'Agentes' | 'Design' | 'Pessoal';
  updatedAt: string;
  content: string;
  x: number;
  y: number;
}

export interface CoreMessage {
  id: string;
  role: 'user' | 'oros';
  text: string;
  timestamp: string;
  thoughtTrace?: string[];
  latencyMs?: number;
}

export interface XpBurst {
  id: string;
  amount: number;
  reason: string;
}

export interface GamificationProfile {
  xp: number;
  level: number;
  xpIntoLevel: number;
  xpForNextLevel: number;
  rankTitle: string;
  streakDays: number;
  comboCount: number;
  multiplier: number;
  levelUpEvent: { level: number; rank: string } | null;
}

const RANK_LADDER = [
  'Initiate Operator',
  'Synapse Runner',
  'Orbital Engineer',
  'Cortex Architect',
  'Neural Commander',
  'Singularity Prime',
];

function computeProgression(totalXp: number) {
  const xpPerLevel = 500;
  const level = Math.floor(totalXp / xpPerLevel) + 1;
  const xpIntoLevel = totalXp % xpPerLevel;
  const rankIdx = Math.min(RANK_LADDER.length - 1, Math.floor((level - 1) / 2));
  return {
    level,
    xpIntoLevel,
    xpForNextLevel: xpPerLevel,
    rankTitle: RANK_LADDER[rankIdx],
  };
}

const INITIAL_TASKS: MissionTask[] = [
  {
    id: 't1',
    code: 'ORS-101',
    title: 'Pipeline de Voz Neural Full-Duplex',
    project: 'Núcleo OROS v5',
    space: 'mission',
    status: 'in-progress',
    priority: 'critical',
    progress: 75,
    eta: '2 dias',
    efficiency: 94,
    xpReward: 320,
    rank: 'S',
    tags: ['audio', 'core', 'latency'],
    checkpoints: [
      { id: 'c1', label: 'Capturar espectro Web Audio 60Hz', done: true },
      { id: 'c2', label: 'Conectar contração gravitacional ao microfone', done: true },
      { id: 'c3', label: 'Sincronizar resposta vocal TTS', done: true },
      { id: 'c4', label: 'Otimizar streaming sub-180ms', done: false },
    ],
  },
  {
    id: 't2',
    code: 'ORS-104',
    title: 'Indexação Semântica do Segundo Cérebro',
    project: 'Cortex Vault',
    space: 'cortex',
    status: 'in-progress',
    priority: 'high',
    progress: 66,
    eta: '5 dias',
    efficiency: 86,
    xpReward: 240,
    rank: 'A',
    tags: ['rag', 'obsidian', 'graph'],
    checkpoints: [
      { id: 'c5', label: 'Parser automático de [[WikiLinks]]', done: true },
      { id: 'c6', label: 'Cálculo de maestria por nó (Seed → Singularity)', done: true },
      { id: 'c7', label: 'Sincronia semântica vetorial local', done: false },
    ],
  },
  {
    id: 't3',
    code: 'ORS-108',
    title: 'Boss Bottleneck: Sincronização do Daemon Autônomo',
    project: 'OROS Runtime',
    space: 'lab',
    status: 'blocked',
    priority: 'critical',
    progress: 33,
    eta: 'Gargalo ativo',
    efficiency: 28,
    xpReward: 450,
    rank: 'S',
    tags: ['daemon', 'boss', 'orchestrator'],
    checkpoints: [
      { id: 'c8', label: 'Mapear deadlocks da fila de eventos', done: true },
      { id: 'c9', label: 'Isolar workers paralelos em sandbox', done: false },
      { id: 'c10', label: 'Validar stress test 1000 req/s', done: false },
    ],
  },
  {
    id: 't4',
    code: 'ORS-112',
    title: 'Motor de Temas Modulares & Biblioteca Visual',
    project: 'Spatial UI',
    space: 'mission',
    status: 'done',
    priority: 'high',
    progress: 100,
    eta: 'Concluído',
    efficiency: 98,
    xpReward: 280,
    rank: 'A',
    tags: ['ui', 'themes', 'pixel-perfect'],
    checkpoints: [
      { id: 'c11', label: 'Criar 14 pacotes de temas (Mono, Catppuccin, HUD)', done: true },
      { id: 'c12', label: 'Biblioteca de 9 fundos animados Canvas', done: true },
    ],
  },
  {
    id: 't5',
    code: 'ORS-115',
    title: 'Protocolo de Briefing Matinal por Voz',
    project: 'Rotina Orbital',
    space: 'personal',
    status: 'planned',
    priority: 'medium',
    progress: 25,
    eta: 'Próx. sprint',
    efficiency: 75,
    xpReward: 160,
    rank: 'B',
    tags: ['briefing', 'tts'],
    checkpoints: [
      { id: 'c13', label: 'Definir roteiro de resumo diário', done: true },
      { id: 'c14', label: 'Integrar agenda & clima', done: false },
    ],
  },
  {
    id: 't6',
    code: 'ORS-119',
    title: 'Atalhos Globais Raycast & Quick Capture',
    project: 'Command Center',
    space: 'mission',
    status: 'in-progress',
    priority: 'high',
    progress: 80,
    eta: 'Hoje',
    efficiency: 91,
    xpReward: 210,
    rank: 'A',
    tags: ['shortcuts', 'ux'],
    checkpoints: [
      { id: 'c15', label: 'Modal Ctrl+K com navegação por teclado', done: true },
      { id: 'c16', label: 'Executar prompts diretos no núcleo', done: true },
      { id: 'c17', label: 'Macros personalizadas por Space', done: false },
    ],
  },
];

const INITIAL_NOTES: KnowledgeNote[] = [
  {
    id: 'n-core',
    title: 'Núcleo Sináptico OROS',
    cluster: 'Arquitetura',
    updatedAt: 'Hoje, 12:40',
    x: 0.5,
    y: 0.48,
    content:
      '# Núcleo Sináptico OROS\n\nRepresentação viva da consciência do assistente. Combina [[Grafo de Memória]], [[Modulação Vocal]] e [[Anéis Giroscópicos]].\n\n- Estado `Repouso`: respiração orbital calma.\n- Estado `Ouvindo`: contração gravitacional captando ondas sonoras.\n- Estado `Processando`: alinhamento harmônico dos 4 anéis.\n- Estado `Falando`: expansão rítmica modulada por voz.',
  },
  {
    id: 'n-graph',
    title: 'Grafo de Memória',
    cluster: 'Arquitetura',
    updatedAt: 'Hoje, 11:15',
    x: 0.25,
    y: 0.28,
    content:
      '# Grafo de Memória\n\nBase de conhecimento conectada e gamificada inspirada no Obsidian. Cada nota sobe de tier conforme ganha profundidade e conexões com [[Núcleo Sináptico OROS]] e [[Agentes Contextuais]].\n\nPermite recuperação instantânea via [[Command Center]].',
  },
  {
    id: 'n-voice',
    title: 'Modulação Vocal',
    cluster: 'Agentes',
    updatedAt: 'Ontem, 22:08',
    x: 0.76,
    y: 0.3,
    content:
      '# Modulação Vocal\n\nPipeline de baixa latência para escuta ativa e síntese natural. Alimenta os pulsos visuais do [[Núcleo Sináptico OROS]] e o [[Protocolo JARVIS]].',
  },
  {
    id: 'n-rings',
    title: 'Anéis Giroscópicos',
    cluster: 'Design',
    updatedAt: 'Ontem, 19:50',
    x: 0.73,
    y: 0.74,
    content:
      '# Anéis Giroscópicos\n\nQuatro órbitas concêntricas com 376 micropartículas e pontes sinápticas. Se conectam diretamente ao [[Sistema de Temas]] e ao [[Núcleo Sináptico OROS]].',
  },
  {
    id: 'n-agents',
    title: 'Agentes Contextuais',
    cluster: 'Agentes',
    updatedAt: '18 Nov',
    x: 0.22,
    y: 0.72,
    content:
      '# Agentes Contextuais\n\nSub-rotinas proativas que monitoram riscos de cronograma, sintetizam notas do [[Grafo de Memória]] e executam macros via [[Command Center]].',
  },
  {
    id: 'n-cmd',
    title: 'Command Center',
    cluster: 'Design',
    updatedAt: '18 Nov',
    x: 0.49,
    y: 0.14,
    content:
      '# Command Center\n\nInteração instantânea inspirada no Raycast (Ctrl+K). Controla espaços, temas, missões e dispara comandos diretos para [[Agentes Contextuais]] e [[Protocolo JARVIS]].',
  },
  {
    id: 'n-themes',
    title: 'Sistema de Temas',
    cluster: 'Design',
    updatedAt: '17 Nov',
    x: 0.5,
    y: 0.86,
    content:
      '# Sistema de Temas\n\nArquitetura modular com 14 pacotes visuais: Artemis Void, Catppuccin Mocha/Frappé, Mono Obsidian, Swiss Alabaster, Nordic Frost, Tokyo Cyber, Liquid Chrome e mais. Sincroniza fundos, fontes, loaders e [[Anéis Giroscópicos]].',
  },
  {
    id: 'n-jarvis',
    title: 'Protocolo JARVIS',
    cluster: 'Pessoal',
    updatedAt: '16 Nov',
    x: 0.85,
    y: 0.52,
    content:
      '# Protocolo JARVIS\n\nCâmara imersiva de interação direta com o OROS. Reúne [[Modulação Vocal]], [[Núcleo Sináptico OROS]] e telemetria cognitiva em tela cheia.',
  },
];

const INITIAL_MESSAGES: CoreMessage[] = [
  {
    id: 'm-welcome',
    role: 'oros',
    text: 'Núcleo Sináptico-Orbital online. Sistema de progressão neural, Vault Cortex e campanhas de missões estão sincronizados. Pronto para elevar seu nível hoje?',
    timestamp: '14:20',
    thoughtTrace: [
      'Verificando integridade dos 4 anéis giroscópicos',
      '1 Boss Bottleneck detectado em ORS-108 (+450 XP de recompensa)',
      '8 nós de conhecimento sincronizados no Cortex Vault',
    ],
    latencyMs: 128,
  },
];

interface WorkspaceContextValue {
  activeView: WorkspaceViewId;
  setActiveView: (v: WorkspaceViewId) => void;
  activeSpace: SpaceId;
  setActiveSpace: (s: SpaceId) => void;
  commandOpen: boolean;
  setCommandOpen: (open: boolean) => void;
  cognitiveState: CognitiveState;
  setCognitiveState: (state: CognitiveState) => void;
  pingSignal: number;
  fireCorePing: () => void;
  tasks: MissionTask[];
  addTask: (title: string, space?: SpaceId, priority?: TaskPriority) => void;
  toggleTaskDone: (id: string) => void;
  toggleTaskCheckpoint: (taskId: string, checkpointId: string) => void;
  boostTaskProgress: (taskId: string, delta: number) => void;
  updateTaskStatus: (id: string, status: TaskStatus) => void;
  notes: KnowledgeNote[];
  selectedNoteId: string;
  setSelectedNoteId: (id: string) => void;
  updateNoteContent: (id: string, content: string) => void;
  addNote: (title: string, cluster: KnowledgeNote['cluster']) => void;
  messages: CoreMessage[];
  sendPromptToOros: (
    prompt: string,
    opts?: {
      speak?: boolean;
      onThemeRequest?: (packId: ThemePackId) => void;
      onNavigate?: (view: WorkspaceViewId) => void;
    }
  ) => void;
  isSimulatingResponse: boolean;
  gamification: GamificationProfile;
  xpBursts: XpBurst[];
  awardXp: (amount: number, reason: string) => void;
  dismissLevelUp: () => void;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

function nowTime() {
  return new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
}

export const WorkspaceProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [activeView, setActiveView] = useState<WorkspaceViewId>('dashboard');
  const [activeSpace, setActiveSpace] = useState<SpaceId>('mission');
  const [commandOpen, setCommandOpen] = useState(false);
  const [cognitiveState, setCognitiveStateRaw] = useState<CognitiveState>('idle');
  const [pingSignal, setPingSignal] = useState(0);
  const [tasks, setTasks] = useState<MissionTask[]>(INITIAL_TASKS);
  const [notes, setNotes] = useState<KnowledgeNote[]>(INITIAL_NOTES);
  const [selectedNoteId, setSelectedNoteId] = useState<string>(INITIAL_NOTES[0].id);
  const [messages, setMessages] = useState<CoreMessage[]>(INITIAL_MESSAGES);
  const [isSimulatingResponse, setIsSimulatingResponse] = useState(false);

  // Gamification state
  const [xp, setXp] = useState<number>(() => {
    try {
      const saved = localStorage.getItem('oros.gamification.xp');
      return saved ? Math.max(0, Number(saved)) : 3820;
    } catch {
      return 3820;
    }
  });
  const [comboCount, setComboCount] = useState(3);
  const [streakDays] = useState(14);
  const [xpBursts, setXpBursts] = useState<XpBurst[]>([]);
  const [levelUpEvent, setLevelUpEvent] = useState<{ level: number; rank: string } | null>(null);

  const timersRef = useRef<number[]>([]);
  const linkCountRef = useRef<Record<string, number>>({});

  const multiplier = Number((1 + Math.min(0.8, comboCount * 0.1)).toFixed(1));

  const awardXp = useCallback(
    (baseAmount: number, reason: string) => {
      const gained = Math.round(baseAmount * multiplier);
      setComboCount((c) => Math.min(8, c + 1));

      setXp((prev) => {
        const before = computeProgression(prev);
        const nextTotal = prev + gained;
        const after = computeProgression(nextTotal);
        try {
          localStorage.setItem('oros.gamification.xp', String(nextTotal));
        } catch {
          // ignore
        }
        if (after.level > before.level) {
          soundEngine.playLevelUp();
          setLevelUpEvent({ level: after.level, rank: after.rankTitle });
          window.setTimeout(() => setLevelUpEvent(null), 4200);
        } else {
          soundEngine.playXpGain();
        }
        return nextTotal;
      });

      const burstId = `xp-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
      setXpBursts((prev) => [...prev, { id: burstId, amount: gained, reason }].slice(-4));
      window.setTimeout(() => {
        setXpBursts((prev) => prev.filter((b) => b.id !== burstId));
      }, 2100);
    },
    [multiplier]
  );

  const dismissLevelUp = useCallback(() => setLevelUpEvent(null), []);

  const setCognitiveState = (state: CognitiveState) => {
    setCognitiveStateRaw(state);
    soundEngine.playStateChange(state);
  };

  const fireCorePing = () => {
    soundEngine.playPing();
    setPingSignal((n) => n + 1);
  };

  const addTask = (title: string, space: SpaceId = activeSpace, priority: TaskPriority = 'high') => {
    const nextNum = 120 + tasks.length + 1;
    const reward = priority === 'critical' ? 350 : priority === 'high' ? 220 : 140;
    const newTask: MissionTask = {
      id: `t-${Date.now()}`,
      code: `ORS-${nextNum}`,
      title,
      project: WORKSPACE_SPACES.find((s) => s.id === space)?.name ?? 'Mission Control',
      space,
      status: 'in-progress',
      priority,
      progress: 10,
      eta: 'Recém-criada',
      efficiency: 92,
      xpReward: reward,
      rank: priority === 'critical' ? 'S' : priority === 'high' ? 'A' : 'B',
      tags: ['oros', 'quest'],
      checkpoints: [
        { id: `cp-${Date.now()}-1`, label: 'Definir arquitetura e escopo', done: false },
        { id: `cp-${Date.now()}-2`, label: 'Implementar e validar entrega', done: false },
      ],
    };
    setTasks((prev) => [newTask, ...prev]);
    awardXp(35, 'Nova Quest Iniciada');
  };

  const toggleTaskDone = (id: string) => {
    const found = tasks.find((t) => t.id === id);
    if (!found) return;
    const becomingDone = found.status !== 'done';

    setTasks((prev) =>
      prev.map((t) =>
        t.id === id
          ? {
              ...t,
              status: becomingDone ? 'done' : 'in-progress',
              progress: becomingDone ? 100 : 65,
              eta: becomingDone ? 'Concluído' : 'Retomada',
              checkpoints: t.checkpoints.map((c) => (becomingDone ? { ...c, done: true } : c)),
            }
          : t
      )
    );

    if (becomingDone) {
      awardXp(found.xpReward, `Missão ${found.code} Concluída`);
    } else {
      soundEngine.playClick();
    }
  };

  const toggleTaskCheckpoint = (taskId: string, checkpointId: string) => {
    const task = tasks.find((t) => t.id === taskId);
    if (!task) return;
    const cp = task.checkpoints.find((c) => c.id === checkpointId);
    if (!cp) return;
    const becomingDone = !cp.done;

    setTasks((prev) =>
      prev.map((t) => {
        if (t.id !== taskId) return t;
        const nextCps = t.checkpoints.map((c) =>
          c.id === checkpointId ? { ...c, done: becomingDone } : c
        );
        const doneCps = nextCps.filter((c) => c.done).length;
        const pct = Math.round((doneCps / Math.max(1, nextCps.length)) * 100);
        return {
          ...t,
          checkpoints: nextCps,
          progress: pct,
          status: pct === 100 ? 'done' : t.status === 'done' ? 'in-progress' : t.status,
          eta: pct === 100 ? 'Concluído' : t.eta,
        };
      })
    );

    if (becomingDone) {
      awardXp(45, `Checkpoint ${task.code}`);
    } else {
      soundEngine.playClick();
    }
  };

  const boostTaskProgress = (taskId: string, delta: number) => {
    const task = tasks.find((t) => t.id === taskId);
    if (!task) return;
    const nextPct = Math.max(0, Math.min(100, task.progress + delta));
    const finishedNow = task.progress < 100 && nextPct === 100;

    setTasks((prev) =>
      prev.map((t) =>
        t.id === taskId
          ? {
              ...t,
              progress: nextPct,
              status: nextPct === 100 ? 'done' : t.status === 'blocked' && delta > 0 ? 'in-progress' : t.status,
              efficiency: Math.min(99, t.efficiency + (delta > 0 ? 8 : 0)),
              eta: nextPct === 100 ? 'Concluído' : t.eta,
            }
          : t
      )
    );

    if (finishedNow) {
      awardXp(task.xpReward, `Quest ${task.code} 100%`);
    } else if (delta > 0) {
      awardXp(30, `Avanço +${delta}% em ${task.code}`);
    }
  };

  const updateTaskStatus = (id: string, status: TaskStatus) => {
    const task = tasks.find((t) => t.id === id);
    const becomingDone = task && task.status !== 'done' && status === 'done';
    setTasks((prev) =>
      prev.map((t) =>
        t.id === id
          ? {
              ...t,
              status,
              progress: status === 'done' ? 100 : status === 'planned' ? 15 : t.progress,
            }
          : t
      )
    );
    if (becomingDone && task) {
      awardXp(task.xpReward, `Missão ${task.code} Concluída`);
    } else {
      soundEngine.playClick();
    }
  };

  const updateNoteContent = (id: string, content: string) => {
    const linksNow = (content.match(/\[\[([^\]]+)\]\]/g) ?? []).length;
    const prevLinks = linkCountRef.current[id] ?? linksNow;
    linkCountRef.current[id] = linksNow;

    setNotes((prev) =>
      prev.map((n) => (n.id === id ? { ...n, content, updatedAt: 'Agora' } : n))
    );

    if (linksNow > prevLinks) {
      awardXp(55, 'Nova Sinapse [[WikiLink]]');
    }
  };

  const addNote = (title: string, cluster: KnowledgeNote['cluster']) => {
    const id = `n-${Date.now()}`;
    const note: KnowledgeNote = {
      id,
      title,
      cluster,
      updatedAt: 'Agora',
      x: 0.22 + Math.random() * 0.56,
      y: 0.22 + Math.random() * 0.56,
      content: `# ${title}\n\nNova memória conectada ao [[Núcleo Sináptico OROS]].\n\nAdicione links entre colchetes duplos como [[Grafo de Memória]] para evoluir o tier deste nó e ganhar XP.`,
    };
    linkCountRef.current[id] = 2;
    setNotes((prev) => [note, ...prev]);
    setSelectedNoteId(id);
    awardXp(80, `Nó "${title}" Forjado`);
  };

  const sendPromptToOros: WorkspaceContextValue['sendPromptToOros'] = (prompt, opts) => {
    const trimmed = prompt.trim();
    if (!trimmed) return;

    timersRef.current.forEach((id) => window.clearTimeout(id));
    timersRef.current = [];

    const userMsg: CoreMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      text: trimmed,
      timestamp: nowTime(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setIsSimulatingResponse(true);
    setCognitiveState('processing');
    fireCorePing();
    awardXp(25, 'Sincronização Neural');

    const lower = trimmed.toLowerCase();
    let reply = '';
    let trace: string[] = [
      'Consultando Cortex Vault (8 nós)',
      'Correlacionando telemetria de quests ativas',
      'Sintetizando resposta contextual',
    ];

    if (lower.includes('resumo') || lower.includes('briefing') || lower.includes('status')) {
      const done = tasks.filter((t) => t.status === 'done').length;
      const blocked = tasks.filter((t) => t.status === 'blocked');
      reply = `Briefing pronto: ${done} de ${tasks.length} missões concluídas. Boss Bottleneck detectado em ${
        blocked[0]?.code ?? 'ORS-108'
      } (+${blocked[0]?.xpReward ?? 450} XP ao resolver). Seu multiplicador de combo está em ${multiplier}x.`;
      trace = [
        `Analisando ${tasks.length} quests no pipeline`,
        'Detectado Boss Bottleneck em ORS-108',
        'Calculando recompensa XP otimizada',
      ];
    } else if (
      lower.includes('tema') ||
      lower.includes('catppuccin') ||
      lower.includes('mono') ||
      lower.includes('brutal') ||
      lower.includes('monolith') ||
      lower.includes('jarvis') ||
      lower.includes('tokyo') ||
      lower.includes('chrome') ||
      lower.includes('nord')
    ) {
      let targetPack: ThemePackId = 'catppuccin-mocha';
      if (lower.includes('frappe')) targetPack = 'catppuccin-frappe';
      else if (lower.includes('catppuccin') || lower.includes('mocha')) targetPack = 'catppuccin-mocha';
      else if (lower.includes('paper') || lower.includes('light') || lower.includes('branco')) targetPack = 'mono-paper';
      else if (lower.includes('mono')) targetPack = 'mono-obsidian';
      else if (lower.includes('nord')) targetPack = 'nordic-minimal';
      else if (lower.includes('tokyo')) targetPack = 'tokyo-night';
      else if (lower.includes('chrome')) targetPack = 'hyper-chrome';
      else if (lower.includes('synth') || lower.includes('vapor')) targetPack = 'vapor-horizon';
      else if (lower.includes('brutal') || lower.includes('grid')) targetPack = 'ind-grid';
      else if (lower.includes('monolith') || lower.includes('vermelho')) targetPack = 'monolith-ember';
      else if (lower.includes('jarvis') || lower.includes('solaris')) targetPack = 'solaris-gold';
      else if (lower.includes('artemis')) targetPack = 'artemis-void';

      opts?.onThemeRequest?.(targetPack);
      reply = `Pacote visual ${targetPack.toUpperCase()} ativado. Paleta, tipografia, fundo animado e ressonância do núcleo sincronizados.`;
      trace = ['Carregando pacote de tema', 'Injetando tokens CSS pixel-perfect', 'Sincronizando espectro do núcleo'];
    } else if (lower.includes('tarefa') || lower.includes('missão') || lower.includes('quest') || lower.includes('criar')) {
      const title = trimmed.replace(/^(criar|nova)\s*(tarefa|missão|quest)\s*:?\s*/i, '').trim() || 'Exploração Neural OROS';
      addTask(title, activeSpace, 'high');
      reply = `Quest "${title}" adicionada ao pipeline (+220 XP ao completar). Já está ativa no Command Deck e em Missões.`;
      trace = ['Extraindo intenção de criação', `Alocando no espaço ${activeSpace.toUpperCase()}`, 'Atribuindo recompensa XP'];
    } else if (lower.includes('grafo') || lower.includes('vault') || lower.includes('nota') || lower.includes('cérebro')) {
      opts?.onNavigate?.('knowledge');
      reply = `Abrindo o Cortex Vault. Atualmente mapeio ${notes.length} nós interconectados com níveis de maestria em evolução.`;
      trace = ['Mapeando arestas bidirecionais', 'Calculando tier de maestria dos nós', 'Navegando para Cortex Vault'];
    } else {
      reply = `Comando recebido: "${trimmed}". Alinhei os anéis sinápticos para processar esse contexto. Posso criar uma quest, forjar uma nota no Cortex Vault ou alternar entre nossos 14 pacotes de temas.`;
    }

    const t1 = window.setTimeout(() => {
      setCognitiveState('speaking');
      const orosMsg: CoreMessage = {
        id: `o-${Date.now()}`,
        role: 'oros',
        text: reply,
        timestamp: nowTime(),
        thoughtTrace: trace,
        latencyMs: 112 + Math.floor(Math.random() * 82),
      };
      setMessages((prev) => [...prev, orosMsg]);

      if (opts?.speak && typeof window !== 'undefined' && 'speechSynthesis' in window) {
        try {
          window.speechSynthesis.cancel();
          const utter = new SpeechSynthesisUtterance(reply);
          utter.lang = 'pt-BR';
          utter.rate = 1.06;
          utter.pitch = 0.94;
          utter.onend = () => {
            setCognitiveStateRaw('idle');
            setIsSimulatingResponse(false);
          };
          window.speechSynthesis.speak(utter);
          const tFallback = window.setTimeout(() => {
            setCognitiveStateRaw('idle');
            setIsSimulatingResponse(false);
          }, Math.max(4200, reply.length * 60));
          timersRef.current.push(tFallback);
          return;
        } catch {
          // fallback
        }
      }

      const speakDuration = Math.min(5400, Math.max(2500, reply.length * 34));
      const t2 = window.setTimeout(() => {
        setCognitiveStateRaw('idle');
        setIsSimulatingResponse(false);
      }, speakDuration);
      timersRef.current.push(t2);
    }, 1250);

    timersRef.current.push(t1);
  };

  const prog = computeProgression(xp);
  const gamification: GamificationProfile = {
    xp,
    level: prog.level,
    xpIntoLevel: prog.xpIntoLevel,
    xpForNextLevel: prog.xpForNextLevel,
    rankTitle: prog.rankTitle,
    streakDays,
    comboCount,
    multiplier,
    levelUpEvent,
  };

  const value = useMemo(
    () => ({
      activeView,
      setActiveView,
      activeSpace,
      setActiveSpace,
      commandOpen,
      setCommandOpen,
      cognitiveState,
      setCognitiveState,
      pingSignal,
      fireCorePing,
      tasks,
      addTask,
      toggleTaskDone,
      toggleTaskCheckpoint,
      boostTaskProgress,
      updateTaskStatus,
      notes,
      selectedNoteId,
      setSelectedNoteId,
      updateNoteContent,
      addNote,
      messages,
      sendPromptToOros,
      isSimulatingResponse,
      gamification,
      xpBursts,
      awardXp,
      dismissLevelUp,
    }),
    [
      activeView,
      activeSpace,
      commandOpen,
      cognitiveState,
      pingSignal,
      tasks,
      notes,
      selectedNoteId,
      messages,
      isSimulatingResponse,
      gamification,
      xpBursts,
      awardXp,
      dismissLevelUp,
    ]
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
};

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error('useWorkspace must be used within WorkspaceProvider');
  return ctx;
}
