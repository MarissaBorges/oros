/* O.R.O.S. Pure Web Audio Synthesizer (Feedback Sonoro Tátil, Notificações, Boot & Boas-Vindas) */

let audioCtx = null;

function getAudioContext() {
  if (typeof window === "undefined") return null;
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null;
  if (!audioCtx) {
    try {
      audioCtx = new Ctx();
    } catch {
      return null;
    }
  }
  if (audioCtx.state === "suspended" && typeof audioCtx.resume === "function") {
    audioCtx.resume().catch(() => {});
  }
  return audioCtx;
}

function playTone(ctx, { freq = 660, freqEnd = null, dur = 0.08, delay = 0, gain = 0.08, type = "sine" }) {
  try {
    const start = ctx.currentTime + delay;
    const stop = start + dur;
    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, start);
    if (freqEnd && freqEnd !== freq) {
      osc.frequency.exponentialRampToValueAtTime(Math.max(40, freqEnd), stop);
    }
    g.gain.setValueAtTime(0.0001, start);
    g.gain.linearRampToValueAtTime(Math.max(0.001, gain), start + Math.min(0.014, dur * 0.25));
    g.gain.exponentialRampToValueAtTime(0.0001, stop);
    osc.connect(g);
    g.connect(ctx.destination);
    osc.start(start);
    osc.stop(stop + 0.01);
  } catch {
    // Ignore audio context edge errors in headless/sandbox environments
  }
}

function normalizedGain(prefs) {
  const vol = Number(prefs?.soundVolume ?? 55);
  return Math.max(0, Math.min(100, vol)) * 0.0016; // max 0.16
}

function triggerCue(type, maxGain) {
  const ctx = getAudioContext();
  if (!ctx || maxGain <= 0.0005) return false;

  switch (type) {
    case "click":
      playTone(ctx, { freq: 880, freqEnd: 1120, dur: 0.035, gain: maxGain * 0.6, type: "sine" });
      return true;
    case "nav":
      playTone(ctx, { freq: 520, freqEnd: 760, dur: 0.065, gain: maxGain * 0.55, type: "triangle" });
      return true;
    case "notif-info":
      playTone(ctx, { freq: 660, dur: 0.075, delay: 0, gain: maxGain * 0.75, type: "sine" });
      playTone(ctx, { freq: 990, dur: 0.095, delay: 0.065, gain: maxGain * 0.65, type: "sine" });
      return true;
    case "notif-success":
      playTone(ctx, { freq: 523.25, dur: 0.07, delay: 0, gain: maxGain * 0.7, type: "triangle" });
      playTone(ctx, { freq: 659.25, dur: 0.075, delay: 0.06, gain: maxGain * 0.75, type: "triangle" });
      playTone(ctx, { freq: 783.99, dur: 0.12, delay: 0.12, gain: maxGain * 0.85, type: "sine" });
      return true;
    case "notif-warning":
      playTone(ctx, { freq: 440, dur: 0.08, delay: 0, gain: maxGain * 0.85, type: "triangle" });
      playTone(ctx, { freq: 392, dur: 0.11, delay: 0.095, gain: maxGain * 0.85, type: "triangle" });
      return true;
    case "notif-danger":
      playTone(ctx, { freq: 330, dur: 0.1, delay: 0, gain: maxGain * 0.9, type: "sawtooth" });
      playTone(ctx, { freq: 247, dur: 0.15, delay: 0.11, gain: maxGain * 0.9, type: "sawtooth" });
      return true;
    case "boot":
      playTone(ctx, { freq: 110, freqEnd: 440, dur: 0.36, delay: 0, gain: maxGain * 0.75, type: "sine" });
      playTone(ctx, { freq: 587.33, dur: 0.14, delay: 0.24, gain: maxGain * 0.7, type: "triangle" });
      playTone(ctx, { freq: 880, dur: 0.18, delay: 0.34, gain: maxGain * 0.8, type: "sine" });
      return true;
    case "welcome":
      playTone(ctx, { freq: 523.25, dur: 0.18, delay: 0, gain: maxGain * 0.55, type: "sine" });
      playTone(ctx, { freq: 783.99, dur: 0.22, delay: 0.07, gain: maxGain * 0.6, type: "sine" });
      playTone(ctx, { freq: 1174.66, dur: 0.26, delay: 0.14, gain: maxGain * 0.5, type: "sine" });
      return true;
    default:
      playTone(ctx, { freq: 660, dur: 0.06, gain: maxGain * 0.6, type: "sine" });
      return true;
  }
}

export function playSoundCue(type, prefs) {
  if (!prefs?.soundFeedback) return false;
  return triggerCue(type, normalizedGain(prefs));
}

export function playTestSound(prefs, cue = "boot") {
  const g = Math.max(0.05, normalizedGain(prefs));
  return triggerCue(cue, g);
}
