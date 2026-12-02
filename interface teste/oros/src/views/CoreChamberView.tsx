import React, { useCallback, useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Eye,
  EyeOff,
  Mic,
  MicOff,
  Send,
  Sparkles,
  Volume2,
  VolumeX,
  Waves,
  Zap,
} from 'lucide-react';
import { CoreTelemetry, OrosOrbitalCore } from '../components/core/OrosOrbitalCore';
import { useWorkspace } from '../store/WorkspaceContext';
import { useCustomization } from '../store/CustomizationContext';
import { useNotifications } from '../libraries/notifications/NotificationLayer';
import { CognitiveState } from '../libraries/themes/types';
import { soundEngine } from '../libraries/audio/soundEngine';

const STATE_META: Record<
  CognitiveState,
  { label: string; hudLabel: string; color: string; key: string }
> = {
  idle: { label: 'Repouso', hudLabel: 'ESTADO // REPOUSO_ESTÁVEL', color: '#00f0ff', key: '1' },
  listening: { label: 'Ouvindo', hudLabel: 'ESTADO // CAPTANDO_ENTRADA', color: '#00ffaa', key: '2' },
  processing: { label: 'Processando', hudLabel: 'ESTADO // SÍNTESE_QUÂNTICA', color: '#ffaa00', key: '3' },
  speaking: { label: 'Falando', hudLabel: 'ESTADO // MODULAÇÃO_VOCAL', color: '#b84dff', key: '4' },
};

const QUICK_PROMPTS = [
  'Briefing operacional do dia',
  'Simular riscos no pipeline',
  'Mudar tema para Monolith',
  'Mudar tema para Solaris JARVIS',
  'Criar tarefa: Calibrar voz neural',
];

export const CoreChamberView: React.FC = () => {
  const {
    cognitiveState,
    setCognitiveState,
    pingSignal,
    fireCorePing,
    messages,
    sendPromptToOros,
    isSimulatingResponse,
    setActiveView,
  } = useWorkspace();
  const { config, resolvedAccentPrimary, resolvedAccentSecondary, applyThemePack } = useCustomization();
  const { notify } = useNotifications();

  const [input, setInput] = useState('');
  const [zenMode, setZenMode] = useState(false);
  const [voiceSpeak, setVoiceSpeak] = useState(true);
  const [micActive, setMicActive] = useState(false);
  const [micLevel, setMicLevel] = useState(0);
  const [liveTranscript, setLiveTranscript] = useState('');
  const [telemetry, setTelemetry] = useState<CoreTelemetry>({
    synapses: 14,
    alignment: 34.2,
    frequency: 14.8,
  });

  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const micCleanupRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // Keyboard shortcuts 1-4 + Space for Ping (when not typing in an input)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA')) return;
      if (e.key === '1') setCognitiveState('idle');
      if (e.key === '2') setCognitiveState('listening');
      if (e.key === '3') setCognitiveState('processing');
      if (e.key === '4') setCognitiveState('speaking');
      if (e.code === 'Space') {
        e.preventDefault();
        fireCorePing();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [setCognitiveState, fireCorePing]);

  const stopMic = useCallback(() => {
    micCleanupRef.current?.();
    micCleanupRef.current = null;
    setMicActive(false);
    setMicLevel(0);
  }, []);

  useEffect(() => () => stopMic(), [stopMic]);

  const toggleMic = async () => {
    if (micActive) {
      stopMic();
      if (liveTranscript.trim()) {
        const spoken = liveTranscript.trim();
        setLiveTranscript('');
        sendPromptToOros(spoken, {
          speak: voiceSpeak,
          onThemeRequest: applyThemePack,
          onNavigate: setActiveView,
        });
      } else {
        setCognitiveState('idle');
      }
      return;
    }

    setCognitiveState('listening');
    setMicActive(true);
    setLiveTranscript('');

    let stream: MediaStream | null = null;
    let audioCtx: AudioContext | null = null;
    let rafId = 0;
    let recognition: { stop: () => void } | null = null;

    // 1. Optional Real Microphone Amplitude for reactive 3D Core pulsing
    try {
      if (navigator.mediaDevices?.getUserMedia) {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        audioCtx = new AudioCtx();
        const source = audioCtx.createMediaStreamSource(stream);
        const analyser = audioCtx.createAnalyser();
        analyser.fftSize = 256;
        source.connect(analyser);
        const data = new Uint8Array(analyser.frequencyBinCount);

        const sample = () => {
          analyser.getByteFrequencyData(data);
          let sum = 0;
          for (let i = 0; i < data.length; i++) sum += data[i];
          const avg = sum / data.length / 128;
          setMicLevel(Math.min(1, avg * 1.4));
          rafId = requestAnimationFrame(sample);
        };
        rafId = requestAnimationFrame(sample);
      }
    } catch {
      // Fallback: simulated ambient mic wave if no mic permissions
      const fakeStart = performance.now();
      const fakeLoop = (now: number) => {
        const t = (now - fakeStart) / 1000;
        setMicLevel(0.22 + Math.abs(Math.sin(t * 5.2)) * 0.45);
        rafId = requestAnimationFrame(fakeLoop);
      };
      rafId = requestAnimationFrame(fakeLoop);
      notify({
        title: 'Escuta Simulada Ativa',
        message: 'Sem microfone detectado — o núcleo está em modo de captação neural simulada. Digite ou clique em um comando.',
        level: 'info',
        code: 'AUDIO // SIM',
      });
    }

    // 2. Optional Web Speech Recognition
    const SpeechRec =
      (window as unknown as { SpeechRecognition?: new () => Record<string, unknown>; webkitSpeechRecognition?: new () => Record<string, unknown> })
        .SpeechRecognition ||
      (window as unknown as { webkitSpeechRecognition?: new () => Record<string, unknown> })
        .webkitSpeechRecognition;

    if (SpeechRec) {
      try {
        const rec = new SpeechRec();
        rec.lang = 'pt-BR';
        rec.interimResults = true;
        rec.continuous = false;
        rec.onresult = (event: { results: ArrayLike<{ 0: { transcript: string }; isFinal: boolean }> }) => {
          let full = '';
          let isFinal = false;
          for (let i = 0; i < event.results.length; i++) {
            full += event.results[i][0].transcript;
            if (event.results[i].isFinal) isFinal = true;
          }
          setLiveTranscript(full);
          if (isFinal && full.trim()) {
            stopMic();
            setLiveTranscript('');
            sendPromptToOros(full.trim(), {
              speak: voiceSpeak,
              onThemeRequest: applyThemePack,
              onNavigate: setActiveView,
            });
          }
        };
        rec.onerror = () => {};
        (rec.start as () => void)();
        recognition = rec as unknown as { stop: () => void };
      } catch {
        // ignore speech recognition errors
      }
    }

    micCleanupRef.current = () => {
      cancelAnimationFrame(rafId);
      stream?.getTracks().forEach((tr) => tr.stop());
      audioCtx?.close().catch(() => {});
      try {
        recognition?.stop();
      } catch {
        // ignore
      }
    };
  };

  const handleSend = (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!input.trim()) return;
    const text = input.trim();
    setInput('');
    if (micActive) stopMic();
    sendPromptToOros(text, {
      speak: voiceSpeak,
      onThemeRequest: applyThemePack,
      onNavigate: setActiveView,
    });
  };

  const activeStateMeta = STATE_META[cognitiveState];
  const latestOros = [...messages].reverse().find((m) => m.role === 'oros');

  return (
    <div className="relative h-full w-full overflow-hidden flex flex-col justify-between p-4">
      {/* FULL-STAGE 3D OROS SYNAPTIC-ORBITAL CORE */}
      <div className="absolute inset-0 z-0 flex items-center justify-center">
        <div className={`w-full h-full transition-all duration-500 ${zenMode ? 'scale-105' : 'lg:pr-[340px]'}`}>
          <OrosOrbitalCore
            state={cognitiveState}
            pingSignal={pingSignal}
            externalAudioLevel={micActive ? micLevel : 0}
            themePrimary={resolvedAccentPrimary}
            themeSecondary={resolvedAccentSecondary}
            syncIdleToTheme={config.syncCoreToTheme}
            onCoreClick={() => fireCorePing()}
            onTelemetry={setTelemetry}
          />
        </div>
      </div>

      {/* TOP FLOATING JARVIS HUD */}
      <div className="relative z-10 flex flex-wrap items-start justify-between gap-3 pointer-events-none">
        {/* Identity Badge */}
        <div className="oros-panel oros-ticks px-4 py-3 flex items-center gap-3.5 pointer-events-auto">
          <div className="w-9 h-9 rounded-full border border-white/15 bg-black/60 flex items-center justify-center">
            <span
              className="w-2.5 h-2.5 rounded-full animate-pulse-orb"
              style={{
                backgroundColor: activeStateMeta.color,
                boxShadow: `0 0 14px ${activeStateMeta.color}`,
              }}
            />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="font-display font-bold tracking-[0.26em] text-base text-white leading-none">
                {config.identity.assistantName}
              </h1>
              <span className="font-mono-tech text-[9px] px-1.5 py-0.5 rounded bg-white/[0.06] text-slate-300 border border-white/10">
                CÂMARA JARVIS
              </span>
            </div>
            <div className="font-mono-tech text-[10px] text-slate-400 mt-1 tracking-wider">
              {activeStateMeta.hudLabel}
            </div>
          </div>
        </div>

        {/* Live Telemetry Counters + Zen/Voice Controls */}
        <div className="flex items-center gap-2 pointer-events-auto">
          <div className="oros-panel px-4 py-2.5 font-mono-tech text-[11px] text-slate-400 hidden sm:flex items-center gap-5">
            <div>
              <div className="text-[8px] text-slate-500 uppercase tracking-widest">Sinapses</div>
              <div className="text-white font-bold text-xs mt-0.5">
                {String(telemetry.synapses).padStart(2, '0')} / 48
              </div>
            </div>
            <div className="h-6 w-px bg-white/10" />
            <div>
              <div className="text-[8px] text-slate-500 uppercase tracking-widest">Alinhamento</div>
              <div className="text-white font-bold text-xs mt-0.5">{telemetry.alignment.toFixed(1)}%</div>
            </div>
            <div className="h-6 w-px bg-white/10" />
            <div>
              <div className="text-[8px] text-slate-500 uppercase tracking-widest">Ressonância</div>
              <div className="text-white font-bold text-xs mt-0.5">{telemetry.frequency.toFixed(1)} Hz</div>
            </div>
          </div>

          <button
            onClick={() => {
              soundEngine.playClick();
              setVoiceSpeak((v) => !v);
            }}
            title={voiceSpeak ? 'Voz sintética ativada' : 'Voz sintética desativada'}
            className="oros-panel oros-panel-interactive p-2.5 text-slate-300 hover:text-white"
          >
            {voiceSpeak ? <Volume2 className="w-4 h-4" style={{ color: resolvedAccentPrimary }} /> : <VolumeX className="w-4 h-4 text-slate-500" />}
          </button>

          <button
            onClick={() => {
              soundEngine.playClick();
              setZenMode((z) => !z);
            }}
            title={zenMode ? 'Mostrar painel neural' : 'Modo Zen (Núcleo Puro)'}
            className="oros-panel oros-panel-interactive px-3 py-2.5 flex items-center gap-1.5 font-mono-tech text-[10px] text-slate-300 hover:text-white"
          >
            {zenMode ? <Eye className="w-3.5 h-3.5" /> : <EyeOff className="w-3.5 h-3.5" />}
            <span className="hidden md:inline">{zenMode ? 'MOSTRAR HUD' : 'MODO ZEN'}</span>
          </button>
        </div>
      </div>

      {/* LIVE SUBTITLE CAPTION OVERLAY WHEN SPEAKING OR LISTENING IN ZEN MODE */}
      <AnimatePresence>
        {(micActive || (zenMode && latestOros)) && (
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 8 }}
            className="relative z-10 mx-auto max-w-xl text-center pointer-events-none"
          >
            <div className="inline-block oros-panel px-5 py-3 backdrop-blur-2xl">
              {micActive ? (
                <div className="flex items-center gap-2.5 text-xs text-emerald-300 font-mono-tech">
                  <Waves className="w-4 h-4 animate-pulse" />
                  <span>{liveTranscript || 'Ouvindo sua voz... fale naturalmente ou clique no microfone para enviar'}</span>
                </div>
              ) : (
                <p className="text-xs md:text-sm text-slate-100 leading-relaxed">{latestOros?.text}</p>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* RIGHT FLOATING NEURAL DIALOG DRAWER */}
      <AnimatePresence>
        {!zenMode && (
          <motion.div
            initial={{ opacity: 0, x: 30 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: 30 }}
            transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
            className="hidden lg:flex fixed right-5 top-[128px] bottom-[96px] w-[350px] z-10 flex-col oros-panel oros-ticks overflow-hidden"
          >
            <div className="px-4 py-3 border-b border-white/[0.08] flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Sparkles className="w-3.5 h-3.5" style={{ color: resolvedAccentPrimary }} />
                <span className="font-mono-tech text-[10px] uppercase tracking-widest text-white font-semibold">
                  STREAM NEURAL
                </span>
              </div>
              <span className="font-mono-tech text-[9px] text-slate-400">
                {messages.length} MENSAGENS
              </span>
            </div>

            <div className="flex-1 overflow-y-auto p-3.5 space-y-3">
              {messages.map((m) => (
                <div
                  key={m.id}
                  className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}
                >
                  <div
                    className={`max-w-[92%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed border ${
                      m.role === 'user'
                        ? 'bg-white/[0.08] border-white/15 text-white'
                        : 'bg-black/45 border-white/10 text-slate-200'
                    }`}
                    style={
                      m.role === 'oros'
                        ? { borderColor: `color-mix(in srgb, ${resolvedAccentPrimary} 26%, transparent)` }
                        : undefined
                    }
                  >
                    <p>{m.text}</p>
                    {m.thoughtTrace && (
                      <div className="mt-2 pt-2 border-t border-white/[0.07] space-y-1">
                        {m.thoughtTrace.map((step, i) => (
                          <div key={i} className="font-mono-tech text-[9px] text-slate-400 flex items-center gap-1.5">
                            <span style={{ color: resolvedAccentPrimary }}>›</span>
                            <span>{step}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="font-mono-tech text-[9px] text-slate-500 mt-1 px-1">
                    {m.role === 'user' ? config.identity.userName : config.identity.assistantName} · {m.timestamp}
                    {m.latencyMs ? ` · ${m.latencyMs}ms` : ''}
                  </div>
                </div>
              ))}
              {isSimulatingResponse && (
                <div className="flex items-center gap-2 font-mono-tech text-[10px] text-amber-300 px-2">
                  <Zap className="w-3.5 h-3.5 animate-pulse" />
                  <span>Sincronizando sinapses e formulando resposta...</span>
                </div>
              )}
              <div ref={chatEndRef} />
            </div>

            {/* Quick Suggestion Chips */}
            <div className="px-3 py-2.5 border-t border-white/[0.07] bg-black/25 flex flex-wrap gap-1.5">
              {QUICK_PROMPTS.slice(0, 3).map((q) => (
                <button
                  key={q}
                  onClick={() =>
                    sendPromptToOros(q, {
                      speak: voiceSpeak,
                      onThemeRequest: applyThemePack,
                      onNavigate: setActiveView,
                    })
                  }
                  className="text-[10px] px-2.5 py-1 rounded-full bg-white/[0.05] hover:bg-white/[0.12] border border-white/10 text-slate-300 hover:text-white transition truncate max-w-full"
                >
                  {q}
                </button>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* BOTTOM FLOATING INTERACTION & COGNITIVE STATE DOCK */}
      <div className="relative z-10 flex flex-col lg:flex-row items-center justify-between gap-3 pointer-events-none">
        {/* Cognitive States Bar */}
        <div className="oros-panel p-1.5 flex items-center gap-1 pointer-events-auto">
          {(['idle', 'listening', 'processing', 'speaking'] as CognitiveState[]).map((st) => {
            const meta = STATE_META[st];
            const active = cognitiveState === st;
            return (
              <button
                key={st}
                onClick={() => setCognitiveState(st)}
                className={`px-3 py-2 rounded-[var(--oros-radius-control)] text-xs font-medium flex items-center gap-2 border transition ${
                  active
                    ? 'bg-white/10 text-white'
                    : 'bg-transparent border-transparent text-slate-400 hover:text-white hover:bg-white/[0.04]'
                }`}
                style={
                  active
                    ? { borderColor: meta.color, boxShadow: `0 0 20px ${meta.color}40` }
                    : undefined
                }
              >
                <span
                  className="w-2 h-2 rounded-full"
                  style={{ backgroundColor: meta.color, boxShadow: `0 0 8px ${meta.color}` }}
                />
                <span className="hidden sm:inline">{meta.label}</span>
                <span className="font-mono-tech text-[9px] text-slate-500">{meta.key}</span>
              </button>
            );
          })}
        </div>

        {/* Voice + Prompt Command Bar */}
        <form
          onSubmit={handleSend}
          className="oros-panel p-1.5 pl-3 flex items-center gap-2 w-full max-w-xl pointer-events-auto"
          style={{
            borderColor: micActive ? '#00ffaa88' : undefined,
            boxShadow: micActive ? '0 0 32px rgba(0, 255, 170, 0.25)' : undefined,
          }}
        >
          <button
            type="button"
            onClick={toggleMic}
            className={`w-10 h-10 rounded-full flex items-center justify-center shrink-0 transition border ${
              micActive
                ? 'bg-emerald-400 text-black border-emerald-200 shadow-[0_0_24px_#00ffaa]'
                : 'bg-white/[0.06] text-slate-200 border-white/15 hover:bg-white/15'
            }`}
            title={micActive ? 'Parar escuta e enviar' : 'Ativar escuta por voz'}
          >
            {micActive ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
          </button>

          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={
              micActive
                ? 'Escutando... fale ou digite aqui'
                : `Converse com ${config.identity.assistantName} ou pressione Espaço para Ping...`
            }
            className="flex-1 bg-transparent text-xs md:text-sm text-white placeholder:text-slate-500 focus:outline-none px-1"
          />

          <button
            type="button"
            onClick={() => fireCorePing()}
            className="hidden sm:flex px-3 py-2 rounded-[var(--oros-radius-control)] font-mono-tech text-[10px] text-slate-300 hover:text-white bg-white/[0.04] hover:bg-white/[0.1] border border-white/10 transition"
          >
            PING
          </button>

          <button
            type="submit"
            className="w-10 h-10 rounded-full flex items-center justify-center shrink-0 text-black font-bold transition hover:brightness-110"
            style={{
              background: `linear-gradient(135deg, ${resolvedAccentPrimary}, ${resolvedAccentSecondary})`,
              boxShadow: `0 0 22px color-mix(in srgb, ${resolvedAccentPrimary} 45%, transparent)`,
            }}
          >
            <Send className="w-4 h-4" />
          </button>
        </form>
      </div>
    </div>
  );
};
