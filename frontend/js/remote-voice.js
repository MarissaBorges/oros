/* Browser microphone and speaker for an authenticated remote OROS session. */

export function isRemoteOrigin() {
  return !["localhost", "127.0.0.1", "::1", "[::1]"].includes(location.hostname.toLowerCase());
}

export function initRemoteVoiceController({ lifeState } = {}) {
  const listeners = new Set();
  let sessionId = null;
  let conversationId = null;
  let recorder = null;
  let stream = null;
  let audio = null;
  let audioUrl = null;
  let phase = "idle";
  let recordTimer = null;
  let levelFrame = null;
  let audioContext = null;
  let sourceNode = null;
  let analyser = null;
  let heardSpeech = false;
  let lastSpeechAt = 0;
  let recordStartedAt = 0;
  let generation = 0;

  const status = () => ({ phase, sessionId, conversationId });
  const emit = (event) => listeners.forEach((listener) => listener(event));
  const setPhase = (next) => {
    phase = next;
    const state = { recording: "listening", processing: "thinking", speaking: "communicating" }[next] || "idle";
    lifeState?.set(state, { source: "REMOTE_VOICE", reason: `Voz remota: ${next}` });
    emit({ type: "status", status: status() });
  };
  const readError = async (response) => {
    let detail = null;
    try { detail = await response.json(); } catch { /* invalid response body */ }
    throw new Error(detail?.error || `Falha na conexão (${response.status}).`);
  };
  const postJson = async (url, payload, method = "POST") => {
    const response = await fetch(url, {
      method, headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload), credentials: "same-origin",
    });
    if (!response.ok) return readError(response);
    return response.json();
  };
  const releaseMic = () => {
    clearTimeout(recordTimer);
    if (levelFrame) cancelAnimationFrame(levelFrame);
    levelFrame = null;
    sourceNode?.disconnect();
    analyser?.disconnect();
    sourceNode = null;
    analyser = null;
    if (audioContext) void audioContext.close().catch(() => {});
    audioContext = null;
    window.dispatchEvent(new CustomEvent("oros:voice-level", { detail: { source: "input", level: 0 } }));
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    recorder = null;
  };
  const monitorMic = () => {
    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    if (!AudioContextClass) return;
    try {
      audioContext = new AudioContextClass();
      if (audioContext.state === "suspended") void audioContext.resume().catch(() => {});
      sourceNode = audioContext.createMediaStreamSource(stream);
      analyser = audioContext.createAnalyser();
      analyser.fftSize = 1024;
      sourceNode.connect(analyser);
      const samples = new Uint8Array(analyser.fftSize);
      const sample = () => {
        if (phase !== "recording" || !analyser) return;
        analyser.getByteTimeDomainData(samples);
        let energy = 0;
        for (const value of samples) energy += ((value - 128) / 128) ** 2;
        const rms = Math.sqrt(energy / samples.length);
        const level = Math.min(1, Math.max(0, (rms - 0.012) * 6));
        window.dispatchEvent(new CustomEvent("oros:voice-level", { detail: { source: "input", level } }));
        emit({ type: "audio_level", level });
        const now = performance.now();
        if (rms > 0.035) { heardSpeech = true; lastSpeechAt = now; }
        if (heardSpeech && now - recordStartedAt > 800 && now - lastSpeechAt > 900) { stop(); return; }
        levelFrame = requestAnimationFrame(sample);
      };
      levelFrame = requestAnimationFrame(sample);
    } catch { /* Recording remains available without a level meter. */ }
  };
  const fetchWithTimeout = async (url, options, timeoutMs) => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try { return await fetch(url, { ...options, signal: controller.signal }); }
    finally { clearTimeout(timer); }
  };
  const stopAudio = () => {
    if (audio) { audio.pause(); audio.src = ""; audio = null; }
    if (audioUrl) { URL.revokeObjectURL(audioUrl); audioUrl = null; }
  };
  const fail = (error) => {
    releaseMic();
    stopAudio();
    setPhase("idle");
    emit({ type: "error", message: error?.message || String(error) });
  };

  async function start() {
    if (phase !== "idle") return;
    const startGeneration = generation;
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      fail(new Error(window.isSecureContext === false
        ? "O microfone exige uma conexão HTTPS no dispositivo Tailscale."
        : "Este navegador não disponibilizou o microfone."));
      return;
    }
    setPhase("starting");
    try {
      // Obtain permission while this call still belongs to the user's click.
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (startGeneration !== generation) { releaseMic(); return; }
      if (!sessionId) {
        const created = await postJson("/api/voice/remote/session", {});
        sessionId = created.session_id;
        conversationId = created.conversation_id;
        if (startGeneration !== generation) { await end(); return; }
        emit({ type: "session", status: status() });
      }
      const mimeType = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4"]
        .find((type) => MediaRecorder.isTypeSupported?.(type));
      recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      const chunks = [];
      recorder.ondataavailable = (event) => { if (event.data?.size) chunks.push(event.data); };
      recorder.onerror = () => fail(new Error("Falha ao gravar o microfone."));
      const turnGeneration = generation;
      recorder.onstop = () => { void submitTurn(chunks, recorder?.mimeType || mimeType || "audio/webm", turnGeneration); };
      recorder.start();
      setPhase("recording");
      heardSpeech = false;
      recordStartedAt = performance.now();
      lastSpeechAt = recordStartedAt;
      monitorMic();
      recordTimer = setTimeout(() => { if (phase === "recording") stop(); }, 30000);
    } catch (error) { if (startGeneration === generation) fail(error); }
  }

  function stop() {
    if (phase !== "recording" || !recorder) return;
    clearTimeout(recordTimer);
    setPhase("processing");
    recorder.stop();
  }

  async function submitTurn(chunks, mimeType, turnGeneration) {
    releaseMic();
    try {
      const blob = new Blob(chunks, { type: mimeType });
      const form = new FormData();
      form.append("session_id", sessionId);
      form.append("audio", blob, `fala.${mimeType.includes("ogg") ? "ogg" : mimeType.includes("mp4") ? "mp4" : "webm"}`);
      const response = await fetchWithTimeout("/api/voice/remote/turn", { method: "POST", body: form, credentials: "same-origin" }, 120000);
      if (!response.ok) return readError(response);
      const result = await response.json();
      if (turnGeneration !== generation) return;
      emit({ type: "reply", transcript: result.transcript, answer: result.answer, conversationId });
      if (!result.answer) { setPhase("idle"); return; }
      const answerText = result.answer.slice(0, 2500);
      if (answerText.length <= 1200) {
        stopAudio();
        const streamAudio = new Audio(`/api/voice/speak/stream?text=${encodeURIComponent(answerText)}`);
        audio = streamAudio;
        let startedPlaying = false;
        let streamFailed = false;
        const streamDone = await new Promise((resolve) => {
          streamAudio.onplaying = () => { startedPlaying = true; setPhase("speaking"); };
          streamAudio.onended = () => { stopAudio(); setPhase("idle"); resolve(true); };
          streamAudio.onerror = () => { streamFailed = !startedPlaying; resolve(startedPlaying); };
          streamAudio.play().catch(() => { streamFailed = !startedPlaying; resolve(startedPlaying); });
        });
        if (streamDone) return;
        stopAudio();
        if (!streamFailed || turnGeneration !== generation) return;
      }
      const spoken = await fetchWithTimeout("/api/voice/remote/speak", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: answerText }), credentials: "same-origin",
      }, 45000);
      if (!spoken.ok) return readError(spoken);
      if (turnGeneration !== generation) return;
      stopAudio();
      audioUrl = URL.createObjectURL(await spoken.blob());
      audio = new Audio(audioUrl);
      audio.onended = () => { stopAudio(); setPhase("idle"); };
      audio.onerror = () => fail(new Error("Falha ao reproduzir o áudio neste dispositivo."));
      setPhase("speaking");
      await audio.play();
    } catch (error) { if (turnGeneration === generation) fail(error?.name === "AbortError" ? new Error("O processamento da fala demorou demais. Tente novamente.") : error); }
  }

  async function end() {
    generation += 1;
    if (phase === "recording") { recorder.onstop = null; recorder.stop(); }
    releaseMic();
    stopAudio();
    const previous = sessionId;
    sessionId = null;
    conversationId = null;
    setPhase("idle");
    if (previous) {
      try { await postJson("/api/voice/remote/session", { session_id: previous }, "DELETE"); }
      catch (error) { emit({ type: "error", message: error.message }); }
    }
  }

  return {
    start, stop, end,
    toggle: () => { if (phase === "recording") stop(); else if (phase === "idle") void start(); },
    getStatus: status,
    subscribe(listener) { listeners.add(listener); return () => listeners.delete(listener); },
  };
}
