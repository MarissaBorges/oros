/** Music — Harmonic Universe V1.2 (faithful to OROS_Music_Harmonic_V11.html, Orbit REMOVED). */

import { apiPost } from "../api-client.js";
import { safeMediaUrl } from "./news-editorial.js";

export const HARMONIC_MODES = Object.freeze(["hybrid", "resonance", "frequency", "spectrum"]);

const clamp = (x) => Math.max(0, Math.min(1, Number(x) || 0));
const ease = (x) => { const c = clamp(x); return c * c * (3 - 2 * c); };
const hex = (x) => Math.round(clamp(x) * 255).toString(16).padStart(2, "0");
const hash = (i) => { const n = Math.sin(i * 127.1 + 311.7) * 43758.5453; return n - Math.floor(n); };
const fmtTime = (sec) => `${Math.floor(Math.max(0, sec) / 60)}:${String(Math.floor(Math.max(0, sec) % 60)).padStart(2, "0")}`;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = String(text);
  return node;
}

export function mapMusicPayload(dataOrScene) {
  const data = dataOrScene?.data || dataOrScene || {};
  const available = Boolean(data.available && data.track);
  const track = data.track || {};
  const durationSec = Number.isFinite(Number(track.duration_us)) ? Number(track.duration_us) / 1_000_000 : 0;
  const positionSec = Number.isFinite(Number(track.position_us)) ? Number(track.position_us) / 1_000_000 : 0;
  return {
    available,
    state: data.state || (available ? "available" : "empty"),
    playerId: data.selected_player || track.player_id || null,
    players: Array.isArray(data.players) ? data.players : [],
    title: available ? String(track.title || "Sem título") : (data.state === "empty" ? "Nenhum player ativo" : "Mídia indisponível"),
    artist: available ? [track.artist, track.album].filter(Boolean).join(" · ") || "Artista não informado" : "Inicie a reprodução em um player MPRIS compatível.",
    artUrl: available ? safeMediaUrl(track.art_url) : "",
    durationSec: Math.max(0, durationSec),
    positionSec: Math.max(0, Math.min(durationSec || Infinity, positionSec)),
    playing: track.playback_status === "Playing",
    playbackStatus: track.playback_status || "Unknown",
    capabilities: data.capabilities || {},
    source: data.source || "mpris2",
  };
}

export function createMusicHarmonicScene() {
  let root = null;
  let canvas = null;
  let g = null;
  let phaseEl = null;
  let sourceEl = null;
  let titleEl = null;
  let artistEl = null;
  let artImg = null;
  let playBtn = null;
  let prevBtn = null;
  let nextBtn = null;
  let seekEl = null;
  let timeEl = null;
  let statusEl = null;
  let scope = null;

  let model = mapMusicPayload({});
  let style = "frequency";
  let t = 0;
  let last = 0;
  let raf = 0;
  let w = 1;
  let h = 1;
  let px = 0;
  let py = 0;
  let mx = 0;
  let my = 0;
  let paused = false;
  let accent = "#38bdf8";
  let secondary = "#a855f7";
  let sm = [0, 0, 0, 0, 0, 0];
  let spectrumBands = null;
  let spectrumAt = 0;
  let isolationLabel = "sem captura isolada";
  let weights = [0, 1, 0]; // [resonance, frequency, spectrum] — Orbit removed in V1.2
  let pulses = [];
  let beatAt = -1;
  let baseline = 0.1;

  const reduced = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function refreshTheme(css) {
    const s = css || (typeof getComputedStyle === "function" && typeof document !== "undefined" ? getComputedStyle(document.documentElement) : null);
    if (!s) return;
    accent = s.getPropertyValue?.("--accent-hex")?.trim() || "#38bdf8";
    secondary = s.getPropertyValue?.("--secondary-hex")?.trim() || "#a855f7";
  }

  function resize() {
    if (!canvas || !g) return;
    const cw = canvas.clientWidth;
    const ch = canvas.clientHeight;
    if (!cw || !ch) return;
    w = cw; h = ch;
    const d = Math.min(typeof devicePixelRatio === "number" ? devicePixelRatio : 1, 2);
    canvas.width = w * d; canvas.height = h * d;
    g.setTransform(d, 0, 0, d, 0, 0);
  }

  function glow(x, y, r, col) {
    if (r <= 0) return;
    const q = g.createRadialGradient(x, y, 0, x, y, r);
    q.addColorStop(0, col); q.addColorStop(1, `${col.slice(0, 7)}00`);
    g.fillStyle = q; g.fillRect(x - r, y - r, r * 2, r * 2);
  }

  function path(pts, col, lw) {
    g.beginPath(); pts.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
    g.strokeStyle = col; g.lineWidth = lw; g.stroke();
  }

  let lastTrackId = "";
  let lastArtUrl = "";

  function sampleBand(u) {
    const pos = clamp(u) * (sm.length - 1);
    const i0 = Math.floor(pos);
    const i1 = Math.min(sm.length - 1, i0 + 1);
    const f = pos - i0;
    const s = f * f * (3 - 2 * f);
    return sm[i0] + (sm[i1] - sm[i0]) * s;
  }

  function syncUI() {
    if (sourceEl) sourceEl.textContent = model.available ? `MPRIS2 · ${model.playerId || "PLAYER"} · ${model.playbackStatus.toUpperCase()}` : "MPRIS2 · AGUARDANDO";
    if (titleEl) titleEl.textContent = model.title;
    if (artistEl) artistEl.textContent = model.artist;
    if (artImg) {
      const trackKey = `${model.playerId || ""}:${model.title || ""}`;
      if (model.artUrl) {
        lastTrackId = trackKey;
        lastArtUrl = model.artUrl;
      } else if (trackKey !== lastTrackId) {
        lastTrackId = trackKey;
        lastArtUrl = "";
      }
      const nextArt = model.artUrl || lastArtUrl;
      if (nextArt) {
        if (artImg.getAttribute("src") !== nextArt) {
          artImg.hidden = true;
          artImg.src = nextArt;
        } else if (artImg.complete && artImg.naturalWidth > 0) {
          artImg.hidden = false;
        }
      } else {
        artImg.removeAttribute("src");
        artImg.hidden = true;
      }
    }
    if (playBtn) { playBtn.textContent = model.playing ? "Ⅱ" : "▶"; playBtn.disabled = !model.available || (!model.capabilities.can_pause && !model.capabilities.can_play); }
    if (prevBtn) prevBtn.disabled = !model.available || !model.capabilities.can_go_previous;
    if (nextBtn) nextBtn.disabled = !model.available || !model.capabilities.can_go_next;
    if (seekEl) {
      seekEl.max = String(model.durationSec || 1);
      seekEl.disabled = !model.available || !model.capabilities.can_seek;
      if (typeof document !== "undefined" && document.activeElement !== seekEl) {
        seekEl.value = String(model.positionSec);
      }
    }
    if (timeEl) timeEl.textContent = `${fmtTime(model.positionSec)} / ${fmtTime(model.durationSec)}`;
    if (statusEl) {
      const liveSpectrum = spectrumBands && (performance.now() - spectrumAt < 1500);
      statusEl.textContent = liveSpectrum
        ? "HARMONIC UNIVERSE V1.2 · ESPECTRO AO VIVO (PIPEWIRE)"
        : `HARMONIC UNIVERSE V1.2 · Espectro indisponível (${isolationLabel})`;
    }
  }

  async function sendControl(action, extra = {}) {
    if (!model.playerId) return;
    try {
      await apiPost("/api/events/music/control", { player_id: model.playerId, action, ...extra });
    } catch {
      // Gateway rejection is non-fatal; UI reflects real player state on next SSE tick.
    }
  }

  function frame(now) {
    raf = 0;
    const dt = last ? Math.min(0.05, (now - last) / 1000) : 0;
    last = now;
    if (!paused) {
      t += dt;
      if (model.playing && model.durationSec > 0) {
        model.positionSec = Math.min(model.durationSec, model.positionSec + dt);
      }
    }
    const isReduced = reduced();
    const T = isReduced ? 10 : t;
    const k = isReduced ? 1 : 1 - Math.exp(-dt * 5);

    // Never simulate fake spectrum when isolated PipeWire capture is unavailable.
    const hasLiveSpectrum = Boolean(spectrumBands && (performance.now() - spectrumAt < 1500));
    const liveBands = hasLiveSpectrum ? spectrumBands : [0, 0, 0, 0, 0, 0];
    // Smooth, musical envelope: responsive to beats without jarring spikes.
    const attack = isReduced ? 1 : 1 - Math.exp(-dt * 8);
    const release = isReduced ? 1 : 1 - Math.exp(-dt * 3.5);
    sm = sm.map((v, i) => v + (liveBands[i] - v) * (liveBands[i] > v ? attack : release));
    const lo = (sm[0] + sm[1]) / 2;
    const mi = (sm[2] + sm[3]) / 2;
    const hi = (sm[4] + sm[5]) / 2;
    baseline += (lo - baseline) * dt * 1.5;
    if (!isReduced && model.playing && lo > Math.max(0.25, baseline * 1.3) && t - beatAt > 0.35) {
      pulses.push({ age: 0, power: lo });
      beatAt = t;
    }
    pulses.forEach((p) => { p.age += model.playing ? dt : 0; });
    pulses = pulses.filter((p) => p.age < 2);

    px += (mx - px) * k; py += (my - py) * k;
    if (g && w && h) {
      const flight = !isReduced ? Math.sin(T * 0.16) : 0;
      const cx = w * (0.54 + flight * 0.035) + (isReduced ? 0 : px * 20);
      const cy = h * 0.42 + (isReduced ? 0 : py * 12);
      const S = Math.min(w / 640, h / 360);
      const intro = ease(T / 2.6);
      const target = style === "hybrid"
        ? [1, 0.35 + 0.65 * Math.sin(T * 0.09 + 1) ** 2, 0.25 + 0.65 * Math.sin(T * 0.08) ** 2]
        : ["resonance", "frequency", "spectrum"].map((v) => (v === style ? 1 : 0));
      weights = weights.map((v, i) => v + (target[i] - v) * k * 0.5);

      g.fillStyle = "#02040a"; g.fillRect(0, 0, w, h);
      glow(cx, cy, h * (0.6 + lo * 0.25), `${secondary}${hex(0.13 + mi * 0.13)}`);
      glow(w * 0.28, h * 0.4, h * 0.6, `${accent}${hex(0.08 + lo * 0.12)}`);
      for (let i = 0; i < 160; i++) {
        g.fillStyle = `#dceaff${hex(0.1 + hash(i + 90) * 0.3)}`;
        g.fillRect(hash(i) * w + px * (i % 4) * 8, hash(i + 160) * h + py * (i % 4) * 6, 1, 1);
      }

      const expansion = hasLiveSpectrum ? Math.max(0.85, ease((T - 0.3) / 1.4)) : ease((T - 1.2) / 3.2);
      // Spectrum rays (weights[2])
      if (weights[2] > 0.01) {
        g.globalCompositeOperation = "lighter";
        for (let j = 0; j < 13; j++) {
          const q = (j / 13) * Math.PI * 2 + T * 0.035;
          const spread = 0.04 + mi * 0.07;
          const R = Math.max(w, h);
          const gr = g.createLinearGradient(cx, cy, cx + Math.cos(q) * R, cy + Math.sin(q) * R);
          gr.addColorStop(0, `${j % 2 ? accent : secondary}${hex(0.13 * weights[2])}`);
          gr.addColorStop(1, `${j % 2 ? accent : secondary}00`);
          g.fillStyle = gr;
          g.beginPath(); g.moveTo(cx, cy);
          g.lineTo(cx + Math.cos(q - spread) * R, cy + Math.sin(q - spread) * R);
          g.lineTo(cx + Math.cos(q + spread) * R, cy + Math.sin(q + spread) * R);
          g.fill();
        }
        g.globalCompositeOperation = "source-over";
      }
      // Frequency field (weights[1])
      if (weights[1] > 0.01) {
        const rows = 28; const cols = 68;
        for (let z = rows; z >= 0; z--) {
          const dep = z / rows; const sc = 0.16 + dep * 1.1;
          for (let i = 0; i < cols; i++) {
            const bandEnergy = sampleBand(i / (cols - 1));
            const x = (i / (cols - 1) - 0.5) * w * 1.5 * sc + cx + flight * dep * 35;
            const y = h * 0.34 + dep * dep * h * 0.49 * expansion + Math.sin(i * 0.22 + z * 0.29 - T * 1.8) * Math.cos(z * 0.25 + T * 0.7) * h * (0.016 + lo * 0.08 + mi * 0.025 + bandEnergy * 0.055) * sc * expansion;
            g.fillStyle = `${i % 8 === 0 ? secondary : accent}${hex(weights[1] * expansion * (0.09 + dep * 0.45 + hi * 0.16 + bandEnergy * 0.18))}`;
            g.beginPath(); g.arc(x, y, (0.35 + dep * 1.15 + hi * 0.3 + bandEnergy * 0.45) * S, 0, Math.PI * 2); g.fill();
          }
        }
      }
      // Resonance waves (weights[0])
      if (weights[0] > 0.01) {
        g.globalCompositeOperation = "lighter";
        for (let j = 0; j < 34; j++) {
          const pts = [];
          for (let i = 0; i <= 120; i++) {
            const u = i / 120;
            const y = h * 0.44 + Math.sin(u * 9 + T * 0.65 + j * 0.12) * h * (0.045 + lo * 0.10) + Math.cos(u * 19 - T * 0.8 + j * 0.19) * h * (0.018 + mi * 0.05) + Math.sin(u * Math.PI) * (j - 17) * h * 0.007;
            pts.push([u * w, y]);
          }
          path(pts, `${j % 3 === 0 ? secondary : accent}${hex(weights[0] * (j % 6 === 0 ? 0.58 : 0.13 + hi * 0.08))}`, (j % 6 === 0 ? 1.5 : 0.65) * S);
        }
        g.globalCompositeOperation = "source-over";
      }
      g.globalAlpha = intro;
      for (const p of pulses) {
        const f = p.age / 2; const R = h * (0.06 + f * 1.1);
        g.beginPath(); g.ellipse(cx, cy, R, R * 0.45, 0, 0, Math.PI * 2);
        g.strokeStyle = `${accent}${hex((1 - f) ** 2 * p.power * 0.32)}`;
        g.lineWidth = 2 * S; g.stroke();
      }
      g.globalAlpha = 1;
      const shade = g.createLinearGradient(0, h * 0.45, 0, h);
      shade.addColorStop(0, "#02040a00"); shade.addColorStop(1, "#02040af5");
      g.fillStyle = shade; g.fillRect(0, h * 0.45, w, h * 0.55);
    }

    if (statusEl) {
      statusEl.textContent = hasLiveSpectrum
        ? "HARMONIC UNIVERSE V1.2 · ESPECTRO AO VIVO (PIPEWIRE)"
        : `HARMONIC UNIVERSE V1.2 · Espectro indisponível (${isolationLabel})`;
    }
    if (phaseEl) phaseEl.textContent = T < 3 ? "HARMONIC GENESIS" : T < 6 ? "FREQUENCY EXPANSION" : lo > 0.65 ? "CINEMATIC CRESCENDO" : "HARMONIC METAMORPHOSIS";
    if (seekEl && typeof document !== "undefined" && document.activeElement !== seekEl) seekEl.value = String(model.positionSec);
    if (timeEl) timeEl.textContent = `${fmtTime(model.positionSec)} / ${fmtTime(model.durationSec)}`;

    if (root && typeof document !== "undefined" && !document.hidden) {
      raf = requestAnimationFrame(frame);
      scope?.trackRaf(raf);
    }
  }

  function start() {
    if (!raf && typeof requestAnimationFrame === "function" && (typeof document === "undefined" || !document.hidden)) {
      last = 0;
      raf = requestAnimationFrame(frame);
      scope?.trackRaf(raf);
    }
  }

  return {
    mount(container, ctx = {}) {
      scope = ctx.scope || null;
      paused = false; t = 0; spectrumBands = null;
      model = mapMusicPayload(ctx.scene);
      refreshTheme(ctx.theme);

      root = el("section", "evt-music");
      canvas = el("canvas", "evt-music-canvas");
      g = canvas.getContext?.("2d") || null;
      scope?.trackCanvas(canvas);

      const header = el("header", "evt-music-head");
      header.appendChild(document.createTextNode("O.R.O.S. / MUSIC "));
      phaseEl = el("span", "", "HARMONIC GENESIS");
      header.appendChild(phaseEl);

      const main = el("div", "evt-music-main");
      artImg = document.createElement("img");
      artImg.className = "evt-music-art";
      artImg.alt = "";
      artImg.referrerPolicy = "no-referrer";
      artImg.decoding = "async";
      artImg.onload = () => { artImg.hidden = false; };
      artImg.onerror = () => { artImg.hidden = true; };
      artImg.hidden = true;
      const meta = el("div", "evt-music-meta");
      sourceEl = el("small", "", "");
      titleEl = el("h1", "", "");
      artistEl = el("p", "", "");
      const transport = el("div", "evt-music-transport");
      prevBtn = el("button", "", "⏮"); prevBtn.type = "button"; prevBtn.setAttribute("aria-label", "Faixa anterior"); prevBtn.onclick = () => sendControl("previous");
      playBtn = el("button", "", "▶"); playBtn.type = "button"; playBtn.setAttribute("aria-label", "Reproduzir ou pausar"); playBtn.onclick = () => sendControl("play_pause");
      nextBtn = el("button", "", "⏭"); nextBtn.type = "button"; nextBtn.setAttribute("aria-label", "Próxima faixa"); nextBtn.onclick = () => sendControl("next");
      seekEl = document.createElement("input"); seekEl.type = "range"; seekEl.min = "0"; seekEl.step = "0.5"; seekEl.className = "evt-music-seek"; seekEl.setAttribute("aria-label", "Posição");
      seekEl.onchange = (e) => sendControl("seek", { position_us: Math.round(Number(e.target.value) * 1_000_000) });
      timeEl = el("span", "evt-music-time", "0:00 / 0:00");
      const modeSel = document.createElement("select");
      modeSel.className = "evt-music-mode";
      modeSel.setAttribute("aria-label", "Modo visual");
      HARMONIC_MODES.forEach((m) => { const opt = el("option", "", m); opt.value = m; modeSel.appendChild(opt); });
      modeSel.value = style;
      modeSel.onchange = (e) => { if (HARMONIC_MODES.includes(e.target.value)) style = e.target.value; };
      transport.append(prevBtn, playBtn, nextBtn, seekEl, timeEl, modeSel);
      meta.append(sourceEl, titleEl, artistEl, transport);
      main.append(artImg, meta);

      const footer = el("footer", "evt-music-footer");
      statusEl = el("span", "", "HARMONIC UNIVERSE V1.2");
      footer.appendChild(statusEl);

      root.append(canvas, header, main, footer);
      container.replaceChildren(root);

      scope?.trackListener(root, "pointermove", (e) => {
        if (!w || !h) return;
        const r = root.getBoundingClientRect();
        mx = (e.clientX - r.left) / w - 0.5;
        my = (e.clientY - r.top) / h - 0.5;
      });
      if (typeof ResizeObserver === "function") {
        const ro = new ResizeObserver(resize);
        ro.observe(root);
        scope?.trackObserver(ro);
      }
      if (typeof EventSource === "function") {
        const es = new EventSource("/api/events/music/stream");
        es.onmessage = (ev) => {
          let msg;
          try { msg = JSON.parse(ev.data); } catch { return; }
          if (msg.type === "music.snapshot" && msg.music) {
            model = mapMusicPayload(msg.music);
            if (msg.isolation?.reason) isolationLabel = msg.isolation.reason;
            syncUI();
          } else if (msg.type === "music.metadata") {
            model = mapMusicPayload(msg);
            syncUI();
          } else if (msg.type === "music.spectrum" && msg.frame?.bands) {
            const b = msg.frame.bands;
            spectrumBands = ["sub_bass", "bass", "low_mid", "mid", "high_mid", "presence"].map((k) => clamp(b[k]));
            spectrumAt = performance.now();
            if (msg.isolation) isolationLabel = msg.isolation;
          }
        };
        scope?.trackSubscription(es);
      }
      resize();
      syncUI();
      start();
    },
    enter() {},
    update(scene, ctx = {}) {
      model = mapMusicPayload(scene);
      if (ctx.theme) refreshTheme(ctx.theme);
      syncUI();
    },
    setMode(m) { if (HARMONIC_MODES.includes(m)) style = m; },
    refreshTheme,
    updateTheme: refreshTheme,
    pause() { paused = true; },
    resume() { paused = false; start(); },
    // Closing the scene never stops external playback.
    exit() { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; },
    destroy() { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; paused = false; root = null; canvas = null; g = null; scope = null; },
  };
}
