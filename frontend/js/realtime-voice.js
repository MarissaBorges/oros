/* O.R.O.S. v2 Realtime Full-Duplex Voice Controller & TTS Queue (F09 SSE + PipeWire) */

import { apiPost } from "./api-client.js";

export function initRealtimeVoiceController({ store, lifeState, shell } = {}) {
  const hud = document.getElementById("rt-voice-hud");
  const statePill = document.getElementById("rt-voice-state-pill");
  const micBadge = document.getElementById("rt-voice-mic-badge");
  const profileBtn = document.getElementById("rt-voice-profile-btn");
  const profileLabel = document.getElementById("rt-voice-profile-label");
  const fallbackBadge = document.getElementById("rt-voice-fallback-badge");
  const startBtn = document.getElementById("rt-voice-start-btn");
  const pauseBtn = document.getElementById("rt-voice-pause-btn");
  const interruptBtn = document.getElementById("rt-voice-interrupt-btn");
  const captionBar = document.getElementById("rt-voice-caption-bar");
  const captionPartial = document.getElementById("rt-voice-caption-partial");
  const captionFinal = document.getElementById("rt-voice-caption-final");
  const errorBanner = document.getElementById("rt-voice-error-banner");

  const profileSelect = document.getElementById("voice-profile-select");
  const langSelect = document.getElementById("voice-language-select");
  const sttSelect = document.getElementById("stt-model-select");
  const inputSelect = document.getElementById("voice-input-device");
  const outputSelect = document.getElementById("voice-output-device");

  let currentStatus = null;
  let eventSource = null;
  let currentAudio = null;
  const voiceQueue = [];
  let speakingNow = false;
  const captionListeners = new Set();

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
        const res = await fetch("/api/voice/speak", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            text: item.text,
            voice: item.voice || store?.state?.prefs?.ttsVoice || "en-AU-WilliamMultilingualNeural",
            rate: item.rate || store?.state?.prefs?.speechRate || 1.0,
          }),
        });
        if (!res.ok) continue;
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        await new Promise((resolve) => {
          const audio = new Audio(url);
          currentAudio = audio;
          audio.onended = () => {
            URL.revokeObjectURL(url);
            currentAudio = null;
            resolve();
          };
          audio.onerror = () => {
            URL.revokeObjectURL(url);
            currentAudio = null;
            resolve();
          };
          audio.play().catch(() => {
            URL.revokeObjectURL(url);
            currentAudio = null;
            resolve();
          });
        });
      } catch {
        // ignore audio playback error when offline
      }
    }

    speakingNow = false;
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
    if (!hud || !st) return;

    const rawState = String(st.state || (st.active ? "listening" : "idle")).toLowerCase();
    if (statePill) {
      statePill.dataset.state = rawState;
      statePill.textContent = rawState.toUpperCase();
    }
    if (micBadge) {
      const micActive = Boolean(st.active && !st.paused);
      micBadge.dataset.active = micActive ? "true" : "false";
      micBadge.textContent = micActive ? "MIC ATIVO" : st.paused ? "PAUSADO" : "MIC LIVRE";
    }
    if (startBtn) {
      startBtn.textContent = st.active ? "Parar" : "Voz";
      startBtn.classList.toggle("btn-primary", Boolean(st.active));
    }
    if (pauseBtn) {
      pauseBtn.disabled = !st.active;
      pauseBtn.textContent = st.paused ? "Retomar" : "Pausar";
    }
    if (interruptBtn) {
      interruptBtn.disabled = !st.active;
    }
    const activeProf = String(st.profile?.active_profile || "local").toLowerCase();
    if (profileLabel) {
      profileLabel.textContent = activeProf === "hybrid" ? "HÍBRIDO" : "LOCAL";
    }
    if (profileSelect && (profileSelect.value !== activeProf)) {
      profileSelect.value = activeProf;
    }
    if (fallbackBadge) {
      fallbackBadge.hidden = !st.profile?.fallback_active;
    }
    if (st.active && lifeState) {
      const mapped =
        rawState === "speaking" ? "speaking" : rawState === "thinking" ? "thinking" : "listening";
      lifeState.set(mapped, { source: "VOICE", reason: `Realtime ${rawState}` });
    }
    captionListeners.forEach((fn) => fn({ type: "status", status: st }));
  }

  async function postRealtime(url, body = {}) {
    try {
      const data = await apiPost(url, body);
      if (data?.status) renderRealtimeStatus(data.status);
      if (errorBanner) errorBanner.hidden = true;
      return data;
    } catch (err) {
      if (errorBanner && captionBar) {
        captionBar.hidden = false;
        errorBanner.hidden = false;
        errorBanner.textContent = err?.message || "Erro na sessão de voz.";
      }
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
        if (inputSelect) {
          inputSelect.innerHTML = '<option value="">Padrão do sistema</option>';
          devices
            .filter((d) => d.direction === "input")
            .forEach((d) => {
              const opt = document.createElement("option");
              opt.value = d.device_id;
              opt.textContent = `${d.name}${d.is_default ? " (padrão)" : ""}`;
              inputSelect.appendChild(opt);
            });
        }
        if (outputSelect) {
          outputSelect.innerHTML = '<option value="">Padrão do sistema</option>';
          devices
            .filter((d) => d.direction === "output")
            .forEach((d) => {
              const opt = document.createElement("option");
              opt.value = d.device_id;
              opt.textContent = `${d.name}${d.is_default ? " (padrão)" : ""}`;
              outputSelect.appendChild(opt);
            });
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
          if (msg.event_type === "voice.asr_partial" && captionBar) {
            captionBar.hidden = false;
            if (captionPartial) captionPartial.textContent = p.text || "";
            captionListeners.forEach((fn) => fn({ type: "asr_partial", text: p.text || "" }));
          } else if (msg.event_type === "voice.asr_final" && captionBar) {
            captionBar.hidden = false;
            if (captionFinal) captionFinal.textContent = p.text || "";
            if (captionPartial) captionPartial.textContent = "";
            captionListeners.forEach((fn) => fn({ type: "asr_final", text: p.text || "" }));
          } else if (msg.event_type === "voice.state_changed" && p.state && statePill) {
            const stLower = String(p.state).toLowerCase();
            statePill.dataset.state = stLower;
            statePill.textContent = stLower.toUpperCase();
            if (currentStatus?.active && lifeState) {
              const mapped =
                stLower === "speaking" ? "speaking" : stLower === "thinking" ? "thinking" : "listening";
              lifeState.set(mapped, { source: "VOICE", reason: `Realtime ${stLower}` });
            }
          } else if (msg.event_type === "voice.profile_changed" && p.current) {
            const cur = String(p.current).toLowerCase();
            if (profileLabel) profileLabel.textContent = cur === "hybrid" ? "HÍBRIDO" : "LOCAL";
            if (profileSelect) profileSelect.value = cur;
          } else if (msg.event_type === "voice.provider_fallback") {
            if (fallbackBadge) {
              fallbackBadge.hidden = false;
              fallbackBadge.title = p.reason || "";
            }
            if (errorBanner && captionBar) {
              captionBar.hidden = false;
              errorBanner.hidden = false;
              errorBanner.textContent = p.reason || msg.event_type;
            }
          } else if (msg.event_type === "voice.barge_in") {
            if (statePill) {
              statePill.dataset.state = "interrupted";
              statePill.textContent = "INTERRUPTED";
            }
            if (captionPartial) captionPartial.textContent = "";
            stopSpeech();
          } else if (msg.event_type === "voice.error") {
            if (errorBanner && captionBar) {
              captionBar.hidden = false;
              errorBanner.hidden = false;
              errorBanner.textContent = p.error || p.component || "voice.error";
            }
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

  startBtn?.addEventListener("click", async () => {
    if (currentStatus?.active) {
      await postRealtime("/api/voice/realtime/session/stop", {});
    } else {
      await postRealtime("/api/voice/realtime/session/start", {
        profile: profileSelect?.value || undefined,
        language: langSelect?.value || "auto",
        input_device: inputSelect?.value || null,
        output_device: outputSelect?.value || null,
      });
    }
  });

  pauseBtn?.addEventListener("click", async () => {
    if (currentStatus?.paused) {
      await postRealtime("/api/voice/realtime/session/resume", {});
    } else {
      await postRealtime("/api/voice/realtime/session/pause", {});
    }
  });

  interruptBtn?.addEventListener("click", async () => {
    stopSpeech();
    await postRealtime("/api/voice/realtime/session/interrupt", { reason: "ui_barge_in" });
  });

  profileBtn?.addEventListener("click", async () => {
    const activeProf = String(currentStatus?.profile?.active_profile || "local").toLowerCase();
    const target = activeProf === "hybrid" ? "local" : "hybrid";
    await postRealtime("/api/voice/realtime/profile", { profile: target, reason: "ui_toggle" });
  });

  profileSelect?.addEventListener("change", async () => {
    await postRealtime("/api/voice/realtime/profile", {
      profile: profileSelect.value,
      reason: "ui_settings_select",
    });
  });

  sttSelect?.addEventListener("change", async () => {
    const sttModel = sttSelect.value;
    store?.updatePrefs?.({ sttModel });
    await apiPost("/api/voice/config", { stt_model: sttModel }).catch(() => {});
  });

  // Warmup STT/TTS em segundo plano ao carregar
  fetch("/api/voice/warmup", { method: "POST" }).catch(() => {});
  loadRealtimeInitial();
  connectRealtimeEvents();

  return {
    getStatus: () => currentStatus,
    toggleSession: () => startBtn?.click(),
    interrupt: () => interruptBtn?.click(),
    enqueueSpeech,
    stopSpeech,
    onPrompt,
    voiceQueue,
    refreshDevices: loadRealtimeInitial,
    subscribe(fn) {
      captionListeners.add(fn);
      return () => captionListeners.delete(fn);
    },
    async saveVoiceConfig({ sttModel, ttsVoice, rate } = {}) {
      const payload = {};
      if (sttModel) payload.stt_model = sttModel;
      if (ttsVoice) payload.voice = ttsVoice;
      if (rate !== undefined) payload.rate = String(rate);
      return apiPost("/api/voice/config", payload);
    },
    destroy() {
      eventSource?.close();
      eventSource = null;
      stopSpeech();
    },
  };
}
