/* O.R.O.S. v2 Official Reactive Store + Live Django Backend Adapter */

const STORAGE_KEY = "oros_v2_state_v1";
const LEGACY_STORAGE_KEY = "oros_v2_test_state_v1";
const COVER_IMAGE_KEY = "oros_v2_cover_image";
export const WELCOME_SEEN_KEY = "oros_v2_welcome_seen_v1";

export const MODULES = [
  { id: "dashboard", label: "Dashboard", icon: "space_dashboard", subtitle: "VISÃO GERAL OPERACIONAL · O.R.O.S. RUNTIME" },
  { id: "immersion", label: "Immersion", icon: "orbit", subtitle: "CÂMARA DO NÚCLEO · VOZ FULL-DUPLEX" },
  { id: "projects", label: "Projects", icon: "folder_code", subtitle: "WORKSPACES /DEV · ANTIGRAVITY & GIT" },
  { id: "knowledge", label: "Knowledge", icon: "menu_book", subtitle: "VAULT OBSIDIAN · /home/borges/minha-mente" },
  { id: "research", label: "Research", icon: "science", subtitle: "KNOWLEDGE MODE · CHECKPOINTS SHA-256" },
  { id: "focus", label: "Focus", icon: "center_focus_strong", subtitle: "FOCO & COMPROMISSOS · ESCUDO COGNITIVO" },
  { id: "tasks", label: "Tasks", icon: "checklist", subtitle: "EXECUTION GATEWAY · GUARDIAN P0 A P4" },
  { id: "pulse", label: "Pulse", icon: "timeline", subtitle: "EVENT BUS 14.8 Hz · TELEMETRIA EM TEMPO REAL" },
  { id: "memory", label: "Memory", icon: "neurology", subtitle: "SQLITE FTS5 · MEMÓRIA DE TRABALHO E APRENDIZAGEM" },
  { id: "command", label: "Command", icon: "terminal", subtitle: "TERMINAL SANDBOX · ALLOWLIST EXECUTION GATEWAY" },
  { id: "automations", label: "Automations", icon: "account_tree", subtitle: "SPECTOR, MÓDULOS O.R.O.S. & FLUXOS LOCAIS" },
  { id: "chat", label: "Chat", icon: "forum", subtitle: "CONVERSAS · PERSONA O.R.O.S. (SENHOR)" },
  { id: "system", label: "System", icon: "monitoring", subtitle: "ARCH LINUX · HYPRLAND · GTX 1650 (4 GB VRAM)" },
  { id: "config", label: "Config", icon: "tune", subtitle: "OROS STUDIO · TEMAS, VOZ, IA & GUARDIAN" },
];

export const OrosBackendAdapterContract = {
  mode: "live-django",
  endpoints: {
    health: "/api/foundation/health",
    dashboard: "/api/dashboard/summary",
    chatStream: "/api/chat/stream",
    chatHistory: "/api/chat/history",
    voiceRealtime: "/api/voice/realtime/status",
    voiceEvents: "/api/voice/realtime/events",
    guardian: "/api/guardian",
    tasks: "/api/runtime/tasks",
    vault: "/api/vault/info",
    antigravity: "/api/code/agy",
    spector: "/api/spector/overview",
    preferences: "/api/user/preferences",
  },
};

function createSeedState() {
  return {
    lifeState: "idle",
    activeDockNoteId: "etapa-1-arquitetura",
    prefs: {
      theme: "synaptic",
      applyThemeAsPack: true,
      uiStyle: "aerospace",
      sidebarSide: "left",
      sidebarWidth: 244,
      vaultDockWidth: 380,
      accent: "",
      secondary: "",
      font: "space",
      radius: "default",
      density: "comfortable",
      uiScale: 100,
      bgMode: "grid",
      bgIntensity: 55,
      bgSpeed: 1.0,
      corePreset: "full",
      notifStyle: "cosmic-pill",
      notifPosition: "bottom-right",
      notifDurationMs: 5200,
      bootStyle: "orbital-kinetic",
      bootSpeed: "balanced",
      bootOnLoad: true,
      welcomeScreenEnabled: true,
      welcomeStyle: "jarvis-cockpit",
      animLevel: "normal",
      animSpeed: 1.0,
      viewEntrance: "orbital-wave",
      cardHoverFx: "tilt-3d",
      brandKineticStyle: "orbital-roll",
      themeTransition: "radial-wave",
      immersionFx: "holodeck-halo",
      cursorFx: "aura",
      ambientFx: "none",
      ambientCursorAura: true,
      surfaceBlur: 14,
      surfaceOpacity: 78,
      surfaceSaturate: 145,
      blurTargets: "all",
      glowIntensity: 55,
      glowStyle: "dual",
      glowColorOverride: "",
      textEffects: true,
      soundFeedback: false,
      soundVolume: 55,
      pointerLight: true,
      scanlines: false,
      reducedMotion: false,
      highContrast: false,
      reduceTransparency: false,
      enhancedFocus: false,
      readableTypography: false,
      largeTargets: false,
      colorblindMode: "none",
      cornerTicks: true,
      voiceProfile: "piper-faber",
      speechRate: 1.0,
      wakeWord: true,
      aiMode: "hybrid",
      aiProvider: "ollama-local",
      apiKey: "sk-proj-oros-sandbox-preview-0000",
      monthlyBudgetUsd: 10,
      pathVault: "/home/borges/minha-mente",
      pathDev: "/home/borges/dev",
      pathMemory: "data/learned-memory.sqlite3",
      pathLogs: "data/logs/oros-20261207.jsonl",
      autonomyLevel: "collaborator",
      confirmVaultWrite: true,
      knowledgeExplorerOpen: true,
      knowledgeInspectorOpen: false,
      knowledgeWidePage: false,
      knowledgeLastNotePath: "",
    },
    dashboardWidgets: {
      welcome: true,
      overview: true,
      telemetry_rings: true,
      weekly_goal: true,
      quick_actions: true,
      knowledge_vault: true,
      projects: true,
      health: true,
      pulse: true,
      suggestion: true,
      quick_terminal: false,
      recent_chats: false,
    },
    dashboardConfig: {
      layout: "cockpit",
      welcomeStyle: "jarvis-cockpit",
      blockStyle: "default",
      coverImage: "",
      coverHeight: 190,
      greetingMode: "auto",
      customGreeting: "Sistemas operacionais prontos",
      operatorName: "Senhor",
      subtitle: "Contexto operacional sincronizado · Todos os subsistemas nominais.",
      showCoreInWelcome: true,
      showClock: true,
      showBriefingStats: true,
      showQuickCommand: true,
      showQuickActions: true,
      showSystemBadges: true,
      animateEntrance: true,
      widgetOrder: [
        "welcome",
        "overview",
        "telemetry_rings",
        "weekly_goal",
        "quick_actions",
        "knowledge_vault",
        "projects",
        "health",
        "pulse",
        "suggestion",
        "quick_terminal",
        "recent_chats",
      ],
    },
    hardware: {
      os: "Arch Linux · Hyprland Wayland",
      cpuName: "Ryzen 5 · 8 threads",
      cpuPct: 24,
      ramUsedGb: 11.4,
      ramTotalGb: 32.0,
      gpuName: "NVIDIA GTX 1650 (sm_75)",
      vramUsedGb: 2.6,
      vramTotalGb: 4.0,
      diskPct: 58,
      tempC: 42,
      activeModel: "qwen2.5:3b (CUDA · num_ctx=4096)",
    },
    projects: [
      {
        id: "oros",
        name: "oros",
        path: "/home/borges/dev/oros",
        branch: "main",
        status: "active",
        statusLabel: "ATIVO",
        updated: "há 4 min",
        progress: 84,
        summary: "Assistente local-first para Arch Linux + Hyprland com OpenJarvis, Faster-Whisper, Piper TTS e delegação via Antigravity CLI.",
        checks: "pytest: 42 ok · F00-F29 validados",
        vaultNoteId: "etapa-1-arquitetura",
        milestones: [
          { label: "Etapa 1 Core + ExecutionGateway", done: true },
          { label: "Voice Runtime Full-Duplex (F00 a F10)", done: true },
          { label: "Validação UI v2 Desacoplada", done: false },
        ],
        files: ["backend/core/event_bus.py", "backend/speech/realtime/session.py", "frontend/index.html"],
      },
      {
        id: "spector-engine",
        name: "spector-engine",
        path: "/home/borges/dev/oros/backend/spector",
        branch: "feat/spector-f20",
        status: "review",
        statusLabel: "APROVAÇÃO",
        updated: "há 22 min",
        progress: 91,
        summary: "Módulo comercial governado com 12 registros tipados, qualificação, dossiê interativo e outbox com aprovação humana.",
        checks: "tests/spector: 20 módulos offline ok",
        vaultNoteId: "politica-guardian",
        milestones: [
          { label: "Dossiê e Estratégia (F10 a F12)", done: true },
          { label: "Políticas LGPD & RBAC (F17 a F19)", done: true },
          { label: "Validação externa WhatsApp Web", done: false },
        ],
        files: ["backend/spector/approvals.py", "backend/spector/dossier.py", "tests/spector/test_e2e_release_f20.py"],
      },
      {
        id: "minha-mente-vault",
        name: "minha-mente",
        path: "/home/borges/minha-mente",
        branch: "local-sync",
        status: "active",
        statusLabel: "INDEXADO",
        updated: "há 1h",
        progress: 76,
        summary: "Cofre Obsidian do Senhor com notas técnicas, registros diários e proteção de exclusão via pasta .trash.",
        checks: "128 notas · SQLite FTS5 ativo",
        vaultNoteId: "decisoes-adr",
        milestones: [
          { label: "Índice BM25 + FTS5 sincronizado", done: true },
          { label: "Revisão semanal de notas órfãs", done: false },
        ],
        files: ["arquitetura/Etapa-1-Arquitetura.md", "voz/Protocolo-Voz-Realtime.md", "diario/Daily-2026-12-07.md"],
      },
      {
        id: "hyprland-dotfiles",
        name: "hyprland-dotfiles",
        path: "/home/borges/dev/hyprland-dotfiles",
        branch: "main",
        status: "stable",
        statusLabel: "ESTÁVEL",
        updated: "ontem",
        progress: 100,
        summary: "Keybindings Wayland (Alt+V para câmara de voz), regras PipeWire e integração systemd --user para oros-wake.service.",
        checks: "hyprctl reload ok · 0 conflitos",
        vaultNoteId: "protocolo-voz",
        milestones: [
          { label: "Atalho global Alt+V / Wake Daemon", done: true },
          { label: "Regras War Room multi-janela", done: true },
        ],
        files: ["hypr/bindings.conf", "systemd/oros-wake.service"],
      },
    ],
    notes: [
      {
        id: "etapa-1-arquitetura",
        title: "Etapa-1-Arquitetura.md",
        folder: "arquitetura",
        status: "VALIDADO",
        projectId: "oros",
        tags: ["arquitetura", "event-bus"],
        updated: "há 18 min",
        links: ["decisoes-adr", "politica-guardian", "protocolo-voz"],
        content: `## Núcleo Desacoplado (Etapa 1 v2.0)

Todo evento publicado no barramento carrega \`correlationId\` e payload tipado em Pydantic v2.
\`backend/core/\` não importa \`sqlite3\` nem \`backend.infrastructure.*\`, usando injeção via Protocols.

### Regras Inegociáveis
- Nenhuma \`Task\` transita para \`completed\` sem ao menos um registro de \`Evidence\`.
- Decisões de política ficam fora do modelo (\`ExecutionGateway\`).

Veja também [[Decisoes-ADR.md]] e [[Politica-Guardian-P0-P4.md]].`,
      },
      {
        id: "protocolo-voz",
        title: "Protocolo-Voz-Realtime.md",
        folder: "voz",
        status: "ATIVO",
        projectId: "oros",
        tags: ["voz", "pipewire", "whisper"],
        updated: "há 42 min",
        links: ["etapa-1-arquitetura", "benchmark-gtx1650"],
        content: `## Pipeline Full-Duplex PipeWire

Captura contínua via PipeWire com calibração adaptativa de ruído, VAD Silero/PCM e Faster-Whisper em janela deslizante.

- TTS offline: \`pt_BR-faber-medium.onnx\`, \`jeff\` e \`cadu\` via Piper.
- Barge-in interrompe síntese imediatamente quando o Senhor fala.
- Núcleo SVG recebe níveis RMS + bandas \`low/mid/high\` a 60 FPS.

Relacionado: [[Benchmark-GTX1650-Qwen.md]].`,
      },
      {
        id: "decisoes-adr",
        title: "Decisoes-ADR.md",
        folder: "arquitetura",
        status: "ESTÁVEL",
        projectId: "minha-mente-vault",
        tags: ["adr", "decisoes"],
        updated: "há 3h",
        links: ["etapa-1-arquitetura", "benchmark-gtx1650"],
        content: `## Registro de Decisões Arquiteturais

1. **ADR-0001**: Evolução modular in-place dentro de \`backend/\`.
2. **ADR-0003**: \`qwen2.5:3b\` residente + \`qwen3:4b-instruct\` sob demanda em 4 GB VRAM.
3. **ADR-0004**: \`InferenceManager\` reentrante com prioridade e unload por ociosidade.
4. **ADR-0005**: Runtime de voz full-duplex agnóstico de provedor.`,
      },
      {
        id: "politica-guardian",
        title: "Politica-Guardian-P0-P4.md",
        folder: "seguranca",
        status: "REVISÃO PENDENTE",
        projectId: "spector-engine",
        tags: ["guardian", "seguranca"],
        updated: "há 1h",
        links: ["etapa-1-arquitetura"],
        content: `## Níveis de Permissão P0 a P4

- **P0 / P1**: Leitura local, status e consultas ao Vault sem efeito destrutivo.
- **P2**: Escrita controlada no Vault com backup em \`.trash\`.
- **P3 / P4**: Execução de shell ou envio externo; exige aprovação explícita de uso único do Senhor.

\`allow_model_self_grant = False\` é garantido fora do LLM.`,
      },
      {
        id: "benchmark-gtx1650",
        title: "Benchmark-GTX1650-Qwen.md",
        folder: "benchmarks",
        status: "VALIDADO",
        projectId: "oros",
        tags: ["cuda", "gtx1650"],
        updated: "ontem",
        links: ["decisoes-adr", "protocolo-voz"],
        content: `## Calibração GTX 1650 (4 GB VRAM · sm_75)

- Orquestrador residente: \`qwen2.5:3b\` via Ollama CUDA (\`num_ctx = 4096\`), uso típico 2.6 GB VRAM.
- Coexistência com Faster-Whisper exige coordenação de fila no \`InferenceManager\` para evitar OOM.
- \`llama.cpp\` compilado localmente com suporte \`sm_75\`.`,
      },
      {
        id: "daily-2026-12-07",
        title: "Daily-2026-12-07.md",
        folder: "diario",
        status: "HOJE",
        projectId: "minha-mente-vault",
        tags: ["diario", "foco"],
        updated: "agora",
        links: ["etapa-1-arquitetura", "politica-guardian"],
        content: `## Registro Diário : 07 Dez 2026

- Objetivo do Senhor: validar a nova interface O.R.O.S. v2 desacoplada do backend.
- Ordem dos 14 módulos alinhada na barra lateral.
- Pendências Guardian: revisar escrita no Vault e disparo de lote Spector.`,
      },
    ],
    canvasNodes: [
      { id: "cn1", x: 40, y: 40, tag: "CORE", title: "EventBus + Protocols", body: "Desacoplamento total de SQLite via contratos Pydantic v2.", noteId: "etapa-1-arquitetura" },
      { id: "cn2", x: 340, y: 60, tag: "GATEWAY", title: "Guardian P0-P4", body: "Aprovação humana obrigatória para ações P3/P4 e escrita sensível.", noteId: "politica-guardian" },
      { id: "cn3", x: 180, y: 250, tag: "VOZ", title: "PipeWire + Whisper + Piper", body: "Captura contínua com barge-in e FFT no Núcleo 3D.", noteId: "protocolo-voz" },
    ],
    canvasEdges: [
      { from: "cn1", to: "cn2" },
      { from: "cn1", to: "cn3" },
    ],
    researchReports: [
      {
        id: "res-1",
        mode: "Síntese Profunda",
        status: "CONCLUÍDA",
        time: "há 6 min",
        tokens: 1420,
        sha256: "8f3a19c4...e01b",
        projectId: "oros",
        title: "Coordenação CUDA LLM + Whisper em 4 GB VRAM",
        summary1: "Para manter respostas locais entre 1s e 3s na GTX 1650 sem OOM, o InferenceManager reentrante prioriza turnos de voz e descarrega modelos ociosos após a janela de retenção.",
        summary2: "A quantização Q8_0 do KV cache no llama.cpp reduz a pressão de memória em ~32%, permitindo coexistência segura com Faster-Whisper e Piper TTS.",
        sources: [
          { num: 1, title: "backend/core/inference_manager.py", kind: "CÓDIGO LOCAL", excerpt: "Prioridade reentrante impede deadlock entre ASR e síntese." },
          { num: 2, title: "docs/voice/LIMITATIONS_AND_PENDENCIES.md", kind: "DOC INTERNO", excerpt: "Perfil Local 4 GB sm_75 calibrado com num_ctx = 4096." },
          { num: 3, title: "minha-mente/Benchmark-GTX1650-Qwen.md", kind: "VAULT", excerpt: "qwen2.5:3b residente consome ~2.6 GB com margem segura." },
        ],
      },
      {
        id: "res-2",
        mode: "Apenas Vault Local",
        status: "CHECKPOINT OK",
        time: "há 2h",
        tokens: 890,
        sha256: "4b7d22a1...9c40",
        projectId: "minha-mente-vault",
        title: "Recuperação Seletiva FTS5 + HNSW para Contexto",
        summary1: "O índice híbrido FTS5 reduz tokens injetados no prompt mantendo citações verificáveis e proteção contra alterações via checksum SHA-256 nos arquivos de sessão.",
        summary2: "Notas marcadas com status obsoleto são revalidadas pelo VaultManager antes de entrarem na janela de contexto do orquestrador.",
        sources: [
          { num: 1, title: "backend/knowledge/retriever.py", kind: "CÓDIGO LOCAL", excerpt: "Recuperação seletiva com orçamento explícito de tokens." },
          { num: 2, title: "data/learned-memory.sqlite3", kind: "FTS5 DB", excerpt: "1.284 fragmentos indexados com latência de consulta < 8 ms." },
        ],
      },
    ],
    focus: {
      durationMin: 45,
      remainingSec: 45 * 60,
      running: false,
      timerMode: "classic",
      phase: "work",
      pomodoroCount: 0,
      timerFloating: false,
      ambient: "silent",
      shieldMuteNotifs: true,
      shieldPauseLowPriority: true,
      objectives: [
        { id: "obj-1", title: "Validar os 14 módulos da interface O.R.O.S. v2", project: "oros", minutes: 45, done: false },
        { id: "obj-2", title: "Revisar aprovações pendentes do Guardian (P2/P3)", project: "spector-engine", minutes: 20, done: false },
        { id: "obj-3", title: "Consolidar notas da Etapa 1 no Vault Obsidian", project: "minha-mente", minutes: 25, done: true },
      ],
    },
    tasks: [
      {
        id: "t1",
        title: "Validar 14 módulos na interface desacoplada",
        project: "oros",
        state: "running",
        priority: "CRÍTICA",
        due: "hoje, 21:00",
        estimate: "45m",
        permission: "P1",
        evidence: "Checklist de navegação e smoke test em andamento",
        vaultNoteId: "etapa-1-arquitetura",
        desc: "Confirmar ordem canônica da sidebar, troca instantânea de tema e zero acoplamento com frontend/.",
      },
      {
        id: "t2",
        title: "Autorizar escrita de índice semanal no Vault",
        project: "minha-mente",
        state: "awaiting_approval",
        priority: "ALTA",
        due: "aguardando Senhor",
        estimate: "5m",
        permission: "P2",
        evidence: "",
        vaultNoteId: "politica-guardian",
        desc: "Guardian reteve operação de escrita em /home/borges/minha-mente/diario/ para confirmação explícita.",
      },
      {
        id: "t3",
        title: "Liberar execução de limpeza em cache temporário",
        project: "spector-engine",
        state: "awaiting_approval",
        priority: "ALTA",
        due: "aguardando Senhor",
        estimate: "10m",
        permission: "P3",
        evidence: "",
        vaultNoteId: "politica-guardian",
        desc: "Ação P3 no ExecutionGateway exige aprovação de uso único antes de prosseguir.",
      },
      {
        id: "t4",
        title: "Rodar suíte pytest de voz offline (VOICE-F08)",
        project: "oros",
        state: "queued",
        priority: "MÉDIA",
        due: "amanhã, 09:30",
        estimate: "20m",
        permission: "P0",
        evidence: "",
        vaultNoteId: "protocolo-voz",
        desc: "Verificar contratos de sessão full-duplex e barge-in em tests/speech/.",
      },
      {
        id: "t5",
        title: "Calibrar KV cache Q8_0 na GTX 1650",
        project: "oros",
        state: "completed",
        priority: "MÉDIA",
        due: "concluída",
        estimate: "30m",
        permission: "P1",
        evidence: "Benchmark registrado em Benchmark-GTX1650-Qwen.md (2.6 GB VRAM)",
        vaultNoteId: "benchmark-gtx1650",
        desc: "Calibração concluída com margem estável para coexistência de Faster-Whisper.",
      },
    ],
    pulseEvents: [
      { id: "ev-1", time: "19:52:10", source: "CORE", name: "core.heartbeat", corr: "corr_9a4f1c", latencyMs: 1.4, payload: { freq_hz: 14.8, state: "idle", vram_gb: 2.6 } },
      { id: "ev-2", time: "19:50:44", source: "VAULT", name: "vault.fts5.sync", corr: "corr_3c18b2", latencyMs: 6.2, payload: { notes: 128, path: "/home/borges/minha-mente" } },
      { id: "ev-3", time: "19:48:19", source: "GUARDIAN", name: "approval.requested", corr: "corr_7d20e5", latencyMs: 2.1, payload: { task_id: "t2", level: "P2", target: "vault_write" } },
      { id: "ev-4", time: "19:44:03", source: "VOICE", name: "wake.daemon.ready", corr: "corr_1f88a9", latencyMs: 18.0, payload: { service: "oros-wake.service", backend: "pipewire" } },
      { id: "ev-5", time: "19:39:27", source: "PROJECTS", name: "agy.session.checked", corr: "corr_5b02d4", latencyMs: 11.3, payload: { cli: "agy 1.5.17", workspace: "/home/borges/dev/oros" } },
    ],
    memories: [
      { id: "m1", tier: "Semântica", kind: "PREFERÊNCIA", confidence: 99, title: "Tratamento formal como 'Senhor'", body: "O.R.O.S. dirige-se sempre ao operador como 'Senhor', em tom direto, competente e conciso (1 a 2 frases curtas no modo voz).", source: "PRODUCT.md · Persona", pinned: true },
      { id: "m2", tier: "Semântica", kind: "FATO TÉCNICO", confidence: 98, title: "Limite físico GTX 1650 (4 GB VRAM)", body: "Orquestrador residente qwen2.5:3b (num_ctx=4096) via Ollama CUDA; InferenceManager coordena fila com Faster-Whisper.", source: "ADR-0003 · Hardware", pinned: true },
      { id: "m3", tier: "Episódica", kind: "REGRA GUARDIAN", confidence: 100, title: "Conclusão de Task exige Evidence", body: "ExecutionPolicy proíbe autopermsissão do modelo e exige ao menos um registro de Evidence antes de concluir qualquer Task.", source: "etapa_1_oros.md §22", pinned: false },
      { id: "m4", tier: "Trabalho", kind: "CONTEXTO ATIVO", confidence: 94, title: "Frontend v2 Oficial Integrado", body: "Interface modular v2 promovida para frontend/ e conectada aos endpoints Django, Vault Bridge e Spector.", source: "Sessão atual", pinned: false },
    ],
    automations: [
      { id: "auto-vault", name: "Indexação Incremental FTS5", status: "active", trigger: "vault.file.saved", kind: "Watcher Local", lastRun: "há 18 min", desc: "Reindexa notas alteradas em /home/borges/minha-mente mantendo .trash protegido.", output: "128 notas verificadas em 6.2 ms. Zero inconsistências." },
      { id: "auto-briefing", name: "Briefing Matinal do Senhor", status: "active", trigger: "CRON 08:30", kind: "Síntese Diária", lastRun: "hoje, 08:30", desc: "Consolida alertas do Sentinel, aprovações Guardian e objetivos do Focus em nota diária.", output: "Briefing salvo em Daily-2026-12-07.md. 2 pendências destacadas." },
      { id: "auto-sentinel", name: "Sentinel Arch & GTX 1650", status: "active", trigger: "intervalo 60s", kind: "Telemetria", lastRun: "há 42s", desc: "Monitora disco raiz (/), temperatura GPU, VRAM e unidades systemd --user.", output: "Disco 58% · Temp 42°C · VRAM 2.6/4.0 GB · Serviços nominais." },
      { id: "auto-backup", name: "Snapshot SQLite WAL", status: "paused", trigger: "CRON domingo 22:00", kind: "Backup Local", lastRun: "há 7 dias", desc: "Executa checkpoint seguro de oros.sqlite3 e learned-memory.sqlite3.", output: "Último snapshot íntegro (SHA-256 verificado)." },
    ],
    threads: [
      {
        id: "c1",
        project: "oros",
        updated: "há 4 min",
        title: "Validação da interface v2 desacoplada",
        vaultNoteId: "etapa-1-arquitetura",
        messages: [
          { role: "user", time: "19:48", text: "OROS, qual o estado da interface de testes e dos subsistemas?" },
          { role: "oros", time: "19:48", text: "Às ordens, Senhor. Todos os 14 módulos estão alinhados na ordem exata da barra lateral, operando de forma desacoplada nesta pasta de teste. A GPU GTX 1650 está com 2.6 GB de 4.0 GB ocupados pelo qwen2.5:3b e há 2 aprovações aguardando sua decisão em Tasks." },
        ],
      },
      {
        id: "c2",
        project: "spector-engine",
        updated: "há 1h",
        title: "Pendências do Guardian P2/P3",
        vaultNoteId: "politica-guardian",
        messages: [
          { role: "user", time: "18:40", text: "Por que a limpeza de cache ficou retida?" },
          { role: "oros", time: "18:40", text: "Porque a ação exige permissão P3 no ExecutionGateway, Senhor. Por diretriz do sistema, não me autoconcedo privilégios; aguardo sua aprovação de uso único na aba Tasks." },
        ],
      },
      {
        id: "c3",
        project: "minha-mente",
        updated: "ontem",
        title: "Organização do Vault e Grafo Sináptico",
        vaultNoteId: "decisoes-adr",
        messages: [
          { role: "user", time: "ontem", text: "Resuma as conexões entre Etapa 1 e o pipeline de voz." },
          { role: "oros", time: "ontem", text: "O grafo vincula Etapa-1-Arquitetura.md diretamente a Protocolo-Voz-Realtime.md e Benchmark-GTX1650-Qwen.md, refletindo a coordenação entre Core e Whisper em 4 GB de VRAM, Senhor." },
        ],
      },
    ],
    services: [
      { id: "srv-django", name: "oros-server.service", detail: "Django REST + SSE · porta 8000", status: "online", latency: "3 ms" },
      { id: "srv-wake", name: "oros-wake.service", detail: "PipeWire wake-word daemon ('OROS')", status: "online", latency: "18 ms" },
      { id: "srv-ollama", name: "ollama.service", detail: "CUDA sm_75 · qwen2.5:3b residente", status: "online", latency: "1.2 s TTFT" },
      { id: "srv-voice", name: "voice-realtime-pipewire", detail: "Faster-Whisper + Piper PT-BR (faber)", status: "online", latency: "22 ms VAD" },
      { id: "srv-vault", name: "vault-fts5-indexer", detail: "/home/borges/minha-mente · 128 notas", status: "online", latency: "6 ms" },
    ],
    notifications: [
      { id: "n1", title: "2 aprovações Guardian aguardando", detail: "Permissão P2 (Vault) e P3 (Shell) em Tasks.", level: "warning", time: "agora", unread: true, route: "tasks" },
      { id: "n2", title: "Índice FTS5 sincronizado", detail: "128 notas verificadas em /home/borges/minha-mente.", level: "info", time: "há 18 min", unread: true, route: "knowledge" },
    ],
    commandHistory: [
      { cmd: "oros status --core", out: "✓ Core 14.8 Hz · GTX 1650 VRAM 2.6/4.0 GB (qwen2.5:3b) · 2 aprovações pendentes", ok: true, ts: "19:49:12" },
      { cmd: "vault sync --verify", out: "✓ /home/borges/minha-mente: 128 notas · 6 conexões de grafo · .trash íntegro", ok: true, ts: "19:50:44" },
    ],
  };
}

class OrosStore {
  constructor() {
    this._saveTimer = null;
    this._lastSavedCoverImage = undefined;
    this.state = this._load();
    this._lastSavedCoverImage = this.state?.dashboardConfig?.coverImage || "";
    this.listeners = new Set();
    if (typeof window !== "undefined") {
      window.addEventListener("beforeunload", () => this.flushSave());
    }
  }

  _load() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY) || localStorage.getItem(LEGACY_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        const seed = createSeedState();
        const mergedPrefs = { ...seed.prefs, ...(parsed.prefs || {}) };
        const validThemes = new Set([
          "synaptic",
          "aurora-glass",
          "spatial-vision",
          "eclipse-void",
          "solaris-gold",
          "minimal-edition",
          "minimal-light",
          "paper-ink",
          "cyber-telemetry",
          "phosphor-crt",
          "braun-carbon",
          "ind-grid",
          "terminal-zsh",
        ]);
        const legacyLightThemes = new Set([
          "notion-light",
          "vercel-light",
          "swiss-alabaster",
          "warm-atelier",
          "stripe-atlas",
          "apple-daylight",
        ]);
        if (!validThemes.has(mergedPrefs.theme)) {
          mergedPrefs.theme = legacyLightThemes.has(mergedPrefs.theme) ? "minimal-light" : "synaptic";
        }
        if (mergedPrefs.uiStyle === "floating-dock") mergedPrefs.uiStyle = "spatial-glass";
        if (mergedPrefs.uiStyle === "teenage-op1") mergedPrefs.uiStyle = "braun-rams";
        if (mergedPrefs.notifStyle === "glass-modern") mergedPrefs.notifStyle = "spatial-glass";
        if (mergedPrefs.notifStyle === "toast-br") mergedPrefs.notifStyle = "hud-telemetry";
        if (mergedPrefs.notifStyle === "pill") mergedPrefs.notifStyle = "dynamic-island";

        const parsedDash = parsed.dashboardConfig || {};
        const defaultOrder = seed.dashboardConfig.widgetOrder;
        let order = Array.isArray(parsedDash.widgetOrder) ? [...parsedDash.widgetOrder] : [...defaultOrder];
        defaultOrder.forEach((k) => {
          if (!order.includes(k)) order.push(k);
        });
        order = order.filter((k) => defaultOrder.includes(k));

        let coverImg = parsedDash.coverImage || "";
        if (!coverImg) {
          try {
            coverImg = localStorage.getItem(COVER_IMAGE_KEY) || "";
          } catch {
            // ignore storage errors
          }
        }

        return {
          ...seed,
          ...parsed,
          prefs: mergedPrefs,
          dashboardWidgets: { ...seed.dashboardWidgets, ...(parsed.dashboardWidgets || {}) },
          dashboardConfig: { ...seed.dashboardConfig, ...parsedDash, coverImage: coverImg, widgetOrder: order },
          hardware: { ...seed.hardware, ...(parsed.hardware || {}) },
          focus: { ...seed.focus, ...(parsed.focus || {}) },
        };
      }
    } catch {
      // Fallback to fresh seed
    }
    return createSeedState();
  }

  flushSave() {
    clearTimeout(this._saveTimer);
    this._saveTimer = null;
    try {
      const dc = this.state?.dashboardConfig;
      const coverImg = dc?.coverImage || "";
      if (this._lastSavedCoverImage !== coverImg) {
        if (coverImg) localStorage.setItem(COVER_IMAGE_KEY, coverImg);
        else localStorage.removeItem(COVER_IMAGE_KEY);
        this._lastSavedCoverImage = coverImg;
      }
      const payload = dc && "coverImage" in dc
        ? { ...this.state, dashboardConfig: { ...dc, coverImage: "" } }
        : this.state;
      localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
    } catch {
      // Ignore storage quota errors in sandbox
    }
  }

  save() {
    clearTimeout(this._saveTimer);
    this._saveTimer = setTimeout(() => {
      this._saveTimer = null;
      this.flushSave();
    }, 250);
  }

  subscribe(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  notify(topic = "all") {
    this.save();
    this.listeners.forEach((fn) => {
      try {
        fn(this.state, topic);
      } catch (err) {
        console.error("[OrosStore listener error]", err);
      }
    });
  }

  resetAll() {
    this.state = createSeedState();
    this.notify("reset");
    this.flushSave();
  }

  updatePrefs(patch) {
    this.state.prefs = { ...this.state.prefs, ...patch };
    this.notify("prefs");
    this._schedulePrefsSync();
  }

  _buildBackendPrefsPayload() {
    const p = this.state.prefs || {};
    return {
      theme: p.theme,
      uiScale: Number(p.uiScale) || 100,
      cornerTicks: Boolean(p.cornerTicks),
      scanlines: Boolean(p.scanlines),
      bootOnLoad: Boolean(p.bootOnLoad),
      sttModel: p.sttModel || "base",
      voice: p.ttsVoice || "en-AU-WilliamMultilingualNeural",
    };
  }

  _schedulePrefsSync() {
    if (typeof fetch === "undefined") return;
    clearTimeout(this._prefsSyncTimer);
    this._prefsSyncTimer = setTimeout(() => {
      fetch("/api/user/preferences", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(this._buildBackendPrefsPayload()),
      }).catch(() => {});
    }, 350);
  }

  async hydratePreferencesFromBackend() {
    const boot = typeof window !== "undefined" ? window.__OROS_USER_PREFS__ : null;
    if (boot && typeof boot === "object") {
      this._mergeBackendPrefs(boot);
    }
    try {
      const res = await fetch("/api/user/preferences", { cache: "no-store" });
      if (res.ok) {
        const data = await res.json();
        const remote = data?.preferences || data;
        if (remote && typeof remote === "object") {
          this._mergeBackendPrefs(remote);
        }
      }
    } catch {
      // keep local prefs when offline
    }
  }

  _mergeBackendPrefs(remote) {
    const validThemes = new Set([
      "synaptic", "aurora-glass", "spatial-vision", "eclipse-void", "solaris-gold",
      "minimal-edition", "minimal-light", "paper-ink", "cyber-telemetry",
      "phosphor-crt", "braun-carbon", "ind-grid", "terminal-zsh",
    ]);
    const patch = {};
    if (remote.theme && validThemes.has(remote.theme)) patch.theme = remote.theme;
    if (typeof remote.uiScale === "number") patch.uiScale = remote.uiScale;
    if (typeof remote.cornerTicks === "boolean") patch.cornerTicks = remote.cornerTicks;
    if (typeof remote.scanlines === "boolean") patch.scanlines = remote.scanlines;
    if (typeof remote.sttModel === "string") patch.sttModel = remote.sttModel;
    if (typeof remote.voice === "string") patch.ttsVoice = remote.voice;
    if (Object.keys(patch).length > 0) {
      this.state.prefs = { ...this.state.prefs, ...patch };
      this.notify("prefs");
    }
  }

  updateDashboardConfig(patch) {
    this.state.dashboardConfig = { ...this.state.dashboardConfig, ...patch };
    this.notify("dashboard");
  }

  resetPrefs() {
    const seed = createSeedState();
    this.state.prefs = seed.prefs;
    this.state.dashboardConfig = seed.dashboardConfig;
    this.state.dashboardWidgets = seed.dashboardWidgets;
    this.notify("prefs");
    this.notify("dashboard");
  }

  emitEvent(source, name, payload = {}, latencyMs = 2.0) {
    const now = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    const time = `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
    const corr = "corr_" + Math.random().toString(16).slice(2, 8);
    const ev = {
      id: "ev-" + Date.now() + "-" + Math.random().toString(16).slice(2, 5),
      time,
      source,
      name,
      corr,
      latencyMs: Number(latencyMs.toFixed(1)),
      payload,
    };
    this.state.pulseEvents = [ev, ...this.state.pulseEvents].slice(0, 40);
    this.notify("pulse");
    return ev;
  }

  pushNotification({ title, detail, level = "info", route = "dashboard", module = "OROS", statusLabel = "Atualização", actions = [] }) {
    const item = {
      id: "n-" + Date.now(),
      title,
      detail,
      level,
      route,
      module,
      statusLabel,
      actions,
      time: "agora",
      unread: true,
    };
    this.state.notifications = [item, ...this.state.notifications].slice(0, 12);
    this.notify("notifications");
    return item;
  }

  markAllNotificationsRead() {
    this.state.notifications = this.state.notifications.map((n) => ({ ...n, unread: false }));
    this.notify("notifications");
  }

  getPendingTasksCount() {
    return this.state.tasks.filter((t) => t.state === "awaiting_approval" || t.state === "running").length;
  }
}

export const store = new OrosStore();
