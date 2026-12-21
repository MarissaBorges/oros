/* O.R.O.S. v2 Realtime Full-Duplex Voice Controller & TTS Queue (F09 SSE + PipeWire) */

import { apiPost } from "./api-client.js";

export function initRealtimeVoiceController({ store, lifeState, shell, hostSessionEnabled = true } = {}) {
  const getElement = (id) => document.getElementById(id);

  let currentStatus = null;
  let eventSource = null;
  let currentAudio = null;
  let sessionTogglePromise = null;
  const voiceQueue = [];
  let speakingNow = false;
  const captionListeners = new Set();
  let audioContext = null;

  function emitVoiceLevel(source, level, pitchHz = 0) {
    window.dispatchEvent(new CustomEvent("oros:voice-level", { detail: { source, level, pitchHz } }));
  }

  function estimatePitch(samples, sampleRate) {
    const lowLag = Math.floor(sampleRate / 450);
    const highLag = Math.min(samples.length - 1, Math.floor(sampleRate / 75));
    let bestLag = 0;
    let bestScore = 0;
    for (let lag = lowLag; lag <= highLag; lag++) {
      let cross = 0;
      let energy = 0;
      for (let i = 0; i < samples.length - lag; i++) {
        cross += samples[i] * samples[i + lag];
        energy += samples[i] * samples[i];
      }
      const score = cross / Math.max(energy, 1e-8);
      if (score > bestScore) { bestScore = score; bestLag = lag; }
    }
    return bestScore > 0.45 && bestLag ? sampleRate / bestLag : 0;
  }

  // Remove caracteres de controle, marcas de direção, zero-width e o caractere
  // de substituição (U+FFFD) que podem chegar corrompidos via SSE/API e causar
  // textos desconfigurados (ex.: "ɔ ɔ ɔ ... �") na interface.
  function sanitizeText(value) {
    if (value == null) return "";
    const s = String(value);
    return s
      // caracteres de controle (exceto espaço, tab, nova linha)
      .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f]/g, "")
      // marcas de direção / formatação bidi
      .replace(/[\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, "")
      // zero-width / BOM
      .replace(/[\u200b\u200c\u200d\ufeff]/g, "")
      // caractere de substituição UTF-8 inválido
      .replace(/\ufffd/g, "")
      // colapsa espaços em branco repetidos
      .replace(/\s+/g, " ")
      .trim();
  }

  function sanitizeStreamText(value) {
    if (value == null) return "";
    return String(value)
      .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f]/g, "")
      .replace(/[\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, "")
      .replace(/[\u200b\u200c\u200d\ufeff]/g, "")
      .replace(/\ufffd/g, "");
  }

  function notifyUiVoiceActive(active) {
    const body = JSON.stringify({ active: Boolean(active) });
    fetch("/api/voice/ui-state", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
    }).catch(() => {});
  }

  async function drainVoiceQueue() {
    if (speakingNow || voiceQueue.length === 0) return;
    speakingNow = true;
    notifyUiVoiceActive(true);
    lifeState?.set?.("communicating", { source: "VOICE", reason: "Síntese vocal O.R.O.S." });

    while (voiceQueue.length > 0) {
      const item = voiceQueue.shift();
      try {
        let blobUrl = null;
        let audioSrc = null;
        const canStreamGet = item.text && item.text.length <= 1200;
        if (canStreamGet) {
          audioSrc = `/api/voice/speak/stream?text=${encodeURIComponent(item.text)}`;
        } else {
          const res = await fetch("/api/voice/speak", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ text: item.text }),
          });
          if (!res.ok) continue;
          const blob = await res.blob();
          blobUrl = URL.createObjectURL(blob);
          audioSrc = blobUrl;
        }

        const playAudioSrc = (src, revokeOnDone) => new Promise((resolve) => {
          const audio = new Audio(src);
          currentAudio = audio;
          let levelTimer = null;
          let settled = false;
          let startedPlaying = false;
          try {
            const AudioContextType = window.AudioContext || window.webkitAudioContext;
            if (AudioContextType) {
              audioContext ||= new AudioContextType();
              const source = audioContext.createMediaElementSource(audio);
              const analyser = audioContext.createAnalyser();
              analyser.fftSize = 2048;
              source.connect(analyser);
              analyser.connect(audioContext.destination);
              const samples = new Float32Array(analyser.fftSize);
              levelTimer = setInterval(() => {
                analyser.getFloatTimeDomainData(samples);
                const rms = Math.sqrt(samples.reduce((sum, value) => sum + value * value, 0) / samples.length);
                emitVoiceLevel("output", Math.min(1, rms * 7), rms > 0.005 ? estimatePitch(samples, audioContext.sampleRate) : 0);
              }, 50);
            }
          } catch { /* Playback continues without a visual analyser. */ }
          const finish = (ok) => {
            if (settled) return;
            settled = true;
            if (levelTimer) clearInterval(levelTimer);
            emitVoiceLevel("output", 0);
            if (revokeOnDone) URL.revokeObjectURL(revokeOnDone);
            currentAudio = null;
            resolve(ok);
          };
          audio.onplaying = () => { startedPlaying = true; };
          audio.onended = () => finish(true);
          audio.onerror = () => finish(startedPlaying);
          audio.onpause = () => finish(true);
          audioContext?.resume?.().catch(() => {});
          audio.play().catch(() => finish(false));
        });

        const played = await playAudioSrc(audioSrc, blobUrl);
        if (!played && canStreamGet) {
          const res = await fetch("/api/voice/speak", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ text: item.text }),
          });
          if (res.ok) {
            const fallbackUrl = URL.createObjectURL(await res.blob());
            await playAudioSrc(fallbackUrl, fallbackUrl);
          }
        }
      } catch {
        // ignore audio playback error when offline
      }
    }

    speakingNow = false;
    emitVoiceLevel("output", 0);
    notifyUiVoiceActive(false);
    lifeState?.set?.("idle", { silentEvent: true });
  }

  function enqueueSpeech(text, opts = {}) {
    const clean = String(text || "").trim();
    if (!clean) return;
    voiceQueue.push({ text: clean, ...opts });
    drainVoiceQueue();
  }

  function stopSpeech() {
    voiceQueue.length = 0;
    if (currentAudio) {
      try {
        currentAudio.pause();
        currentAudio.currentTime = 0;
      } catch {
        // ignore
      }
      currentAudio = null;
    }
    speakingNow = false;
    emitVoiceLevel("output", 0);
    notifyUiVoiceActive(false);
  }

  function onPrompt(text, opts = {}) {
    stopSpeech();
    if (opts.speak && text) {
      enqueueSpeech(text, opts);
    }
  }

  function renderRealtimeStatus(st) {
    currentStatus = st || null;
    if (!st) return;

    const rawState = String(st.state || (st.active ? "listening" : "idle")).toLowerCase();
    captionListeners.forEach((fn) => fn({ type: "state", state: rawState, active: Boolean(st.active) }));
    const activeProf = String(st.profile?.active_profile || "local").toLowerCase();
    const profileSelect = getElement("voice-profile-select");
    if (profileSelect && (profileSelect.value !== activeProf)) {
      profileSelect.value = activeProf;
    }
    const activeAsrModel = String(st.profile?.asr_model || "").toLowerCase();
    const sttSelect = getElement("stt-model-select");
    if (sttSelect && [...sttSelect.options].some((option) => option.value === activeAsrModel)) {
      sttSelect.value = activeAsrModel;
    }
    if (st.active && !st.paused && lifeState) {
      const mapped =
        rawState === "speaking" ? "speaking"
          : rawState === "thinking" ? "thinking"
          : rawState === "error" ? "error"
          : "listening";
      lifeState.set(mapped, { source: "VOICE", reason: `Realtime ${rawState}` });
    } else if (lifeState && ["listening", "thinking", "speaking"].includes(lifeState.getState())) {
      lifeState.set("idle", { source: "VOICE", reason: st.paused ? "Escuta pausada" : "Sessão encerrada" });
    }
    captionListeners.forEach((fn) => fn({ type: "status", status: st }));
  }

  async function postRealtime(url, body = {}) {
    try {
      const data = await apiPost(url, body);
      if (data?.status) renderRealtimeStatus(data.status);
      return data;
    } catch (err) {
      captionListeners.forEach((fn) => fn({ type: "error", message: sanitizeText(err?.message || "Erro na sessão de voz.") }));
      return null;
    }
  }

  async function loadRealtimeInitial() {
    try {
      const [stRes, devRes] = await Promise.all([
        fetch("/api/voice/realtime/status", { cache: "no-store" }),
        fetch("/api/voice/realtime/devices", { cache: "no-store" }),
      ]);
      if (stRes.ok) {
        const stData = await stRes.json();
        if (stData?.status) renderRealtimeStatus(stData.status);
      }
      if (devRes.ok) {
        const devData = await devRes.json();
        const devices = Array.isArray(devData?.devices) ? devData.devices : [];
        const inputSelect = getElement("voice-input-device");
        const outputSelect = getElement("voice-output-device");
        if (inputSelect) {
          inputSelect.innerHTML = '<option value="">Padrão do sistema</option>';
          devices
            .filter((d) => d.direction === "input")
            .forEach((d) => {
              const opt = document.createElement("option");
              opt.value = d.device_id;
              opt.textContent = `${sanitizeText(d.name)}${d.is_default ? " (padrão)" : ""}`;
              inputSelect.appendChild(opt);
            });
          inputSelect.value = store?.state?.prefs?.voiceInputDevice || "";
        }
        if (outputSelect) {
          outputSelect.innerHTML = '<option value="">Padrão do sistema</option>';
          devices
            .filter((d) => d.direction === "output")
            .forEach((d) => {
              const opt = document.createElement("option");
              opt.value = d.device_id;
              opt.textContent = `${sanitizeText(d.name)}${d.is_default ? " (padrão)" : ""}`;
              outputSelect.appendChild(opt);
            });
          outputSelect.value = store?.state?.prefs?.voiceOutputDevice || "";
        }
      }
    } catch {
      // offline fallback
    }
  }

  function connectRealtimeEvents() {
    if (typeof EventSource === "undefined" || eventSource) return;
    try {
      eventSource = new EventSource("/api/voice/realtime/events");
      eventSource.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data || "{}");
          if (msg.event_type === "voice.snapshot" && msg.payload?.status) {
            renderRealtimeStatus(msg.payload.status);
            return;
          }
          const p = msg.payload || {};
          if (msg.event_type === "voice.audio_level") {
            const level = Number(p.level);
            if (Number.isFinite(level)) {
              const source = p.source === "output" ? "output" : "input";
              emitVoiceLevel(source, level, Number(p.pitch_hz) || 0);
              if (source === "input") captionListeners.forEach((fn) => fn({ type: "audio_level", level }));
            }
          } else if (msg.event_type === "voice.asr_partial") {
            const text = sanitizeText(p.text || "");
            captionListeners.forEach((fn) => fn({ type: "asr_partial", text }));
          } else if (msg.event_type === "voice.asr_final") {
            captionListeners.forEach((fn) => fn({ type: "asr_final", text: p.text || "" }));
          } else if (msg.event_type === "voice.llm_chunk") {
            captionListeners.forEach((fn) => fn({
              type: "llm_chunk",
              delta: sanitizeStreamText(p.delta || ""),
              done: Boolean(p.done),
              turnId: p.turn_id,
            }));
          } else if (msg.event_type === "voice.state_changed" && p.state) {
            const stLower = String(p.state).toLowerCase();
            captionListeners.forEach((fn) => fn({ type: "state", state: stLower, active: Boolean(currentStatus?.active) }));
            if (currentStatus?.active && !currentStatus?.paused && lifeState) {
              const mapped =
                stLower === "speaking" ? "speaking"
                  : stLower === "thinking" ? "thinking"
                  : stLower === "error" ? "error"
                  : "listening";
              lifeState.set(mapped, { source: "VOICE", reason: `Realtime ${stLower}` });
            }
          } else if (msg.event_type === "voice.profile_changed" && p.current) {
            const cur = String(p.current).toLowerCase();
            const profileSelect = getElement("voice-profile-select");
            if (profileSelect) profileSelect.value = cur;
          } else if (msg.event_type === "voice.provider_fallback") {
            captionListeners.forEach((fn) => fn({ type: "error", message: sanitizeText(p.reason || msg.event_type) }));
          } else if (msg.event_type === "voice.display") {
            window.dispatchEvent(new CustomEvent("oros:display", { detail: p }));
          } else if (msg.event_type === "voice.approval_required") {
            captionListeners.forEach((fn) => fn({
              type: "approval_required",
              approvals: Array.isArray(p.approvals) ? p.approvals : [],
              message: "Aprovação pendente no módulo Tasks.",
            }));
          } else if (msg.event_type === "voice.barge_in") {
            stopSpeech();
          } else if (msg.event_type === "voice.error") {
            const message = sanitizeText(p.error || p.component || "voice.error");
            captionListeners.forEach((fn) => fn({ type: "error", message }));
          } else if (
            msg.event_type === "voice.session_started" ||
            msg.event_type === "voice.session_stopped"
          ) {
            loadRealtimeInitial();
          }
        } catch {
          // ignore malformed SSE packet
        }
      };
    } catch {
      // ignore SSE error when offline
    }
  }

  async function toggleRealtimeSession() {
    if (sessionTogglePromise) return sessionTogglePromise;
    captionListeners.forEach((fn) => fn({ type: "session_pending", pending: true }));
    const pendingRequest = (async () => {
      if (!currentStatus) await loadRealtimeInitial();
      const isActive = Boolean(currentStatus?.active);
      const prefs = store?.state?.prefs || {};
      return postRealtime(
        isActive ? "/api/voice/realtime/session/stop" : "/api/voice/realtime/session/start",
        isActive
          ? {}
          : {
              profile: getElement("voice-profile-select")?.value || prefs.realtimeVoiceProfile || undefined,
              language: getElement("voice-language-select")?.value || prefs.realtimeVoiceLanguage || "auto",
              input_device: getElement("voice-input-device")?.value || prefs.voiceInputDevice || null,
              output_device: getElement("voice-output-device")?.value || prefs.voiceOutputDevice || null,
            }
      );
    })();
    sessionTogglePromise = pendingRequest;
    try {
      return await pendingRequest;
    } finally {
      if (sessionTogglePromise === pendingRequest) sessionTogglePromise = null;
      captionListeners.forEach((fn) => fn({ type: "session_pending", pending: false }));
    }
  }

  async function togglePause() {
    if (currentStatus?.paused) {
      await postRealtime("/api/voice/realtime/session/resume", {});
    } else if (currentStatus?.active) {
      await postRealtime("/api/voice/realtime/session/pause", {});
    }
  }

  async function interruptSession() {
    stopSpeech();
    await postRealtime("/api/voice/realtime/session/interrupt", { reason: "ui_barge_in" });
  }

  document.addEventListener("change", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLSelectElement)) return;
    if (target.id === "voice-profile-select") {
      store?.updatePrefs?.({ realtimeVoiceProfile: target.value });
      postRealtime("/api/voice/realtime/profile", { profile: target.value, reason: "ui_settings_select" });
    } else if (target.id === "voice-language-select") {
      store?.updatePrefs?.({ realtimeVoiceLanguage: target.value });
    } else if (target.id === "voice-input-device") {
      store?.updatePrefs?.({ voiceInputDevice: target.value });
    } else if (target.id === "voice-output-device") {
      store?.updatePrefs?.({ voiceOutputDevice: target.value });
    } else if (target.id === "asr-engine-select") {
      store?.updatePrefs?.({ asrEngine: target.value });
      apiPost("/api/voice/config", { asr_engine: target.value }).catch(() => {});
    } else if (target.id === "stt-model-select") {
      store?.updatePrefs?.({ sttModel: target.value });
      apiPost("/api/voice/config", { stt_model: target.value }).catch(() => {});
    }
  });

  // Warmup STT/TTS em segundo plano ao carregar; SSE sempre conectado para receber voice.display
  connectRealtimeEvents();
  if (hostSessionEnabled) {
    fetch("/api/voice/warmup", { method: "POST" }).catch(() => {});
    loadRealtimeInitial();
  }

  return {
    getStatus: () => currentStatus,
    get sessionPending() { return Boolean(sessionTogglePromise); },
    toggleSession: hostSessionEnabled ? toggleRealtimeSession : () => {},
    pause: hostSessionEnabled ? togglePause : () => {},
    interrupt: hostSessionEnabled ? interruptSession : () => {},
    enqueueSpeech,
    stopSpeech,
    onPrompt,
    voiceQueue,
    refreshDevices: hostSessionEnabled ? loadRealtimeInitial : () => {},
    subscribe(fn) {
      captionListeners.add(fn);
      return () => captionListeners.delete(fn);
    },
    async saveVoiceConfig({ sttModel, ttsVoice, rate } = {}) {
      const payload = {};
      if (sttModel) payload.stt_model = sttModel;
      if (ttsVoice) payload.voice = ttsVoice;
      if (rate !== undefined) {
        payload.rate = typeof rate === "number"
          ? `${Math.round((rate - 1) * 100) >= 0 ? "+" : ""}${Math.round((rate - 1) * 100)}%`
          : String(rate);
      }
      return apiPost("/api/voice/config", payload);
    },
    destroy() {
      eventSource?.close();
      eventSource = null;
      stopSpeech();
    },
  };
}
