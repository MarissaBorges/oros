/* O.R.O.S. Exact Core Engine : Canvas 2D High-FPS Renderer (Rede Sináptica 48 nós + Astrolábio 4 anéis/376 partículas + 18 Pontes Híbridas + Ondas de Ping + Ondas de Voz + 9 Estados Orgânicos) */

const ORGANIC_CORE_MODES = {
  idle: {
    primary: null, // usa --accent-hex do tema
    secondary: null, // usa --secondary-hex do tema
    ringSpeed: 0.45,
    synapseSpeed: 0.75,
    contraction: 1.0,
    audioAmp: 0.08,
    alignment: 0.0,
    bridgeSpawnRate: 0.04,
    pulseLimit: 12,
    baseFreq: 14.8,
  },
  attention: {
    primary: null,
    secondary: null,
    ringSpeed: 0.78,
    synapseSpeed: 1.15,
    contraction: 0.95,
    audioAmp: 0.16,
    alignment: 0.18,
    bridgeSpawnRate: 0.14,
    pulseLimit: 18,
    baseFreq: 22.4,
  },
  listening: {
    primary: "#00ffaa",
    secondary: "#00b894",
    ringSpeed: 0.35,
    synapseSpeed: 0.9,
    contraction: 0.84,
    audioAmp: 0.22,
    alignment: 0.12,
    bridgeSpawnRate: 0.14,
    pulseLimit: 20,
    baseFreq: 28.4,
    inbound: true,
  },
  thinking: {
    primary: "#ffaa00",
    secondary: "#ff5500",
    ringSpeed: 2.25,
    synapseSpeed: 2.35,
    contraction: 1.06,
    audioAmp: 0.32,
    alignment: 0.85,
    bridgeSpawnRate: 0.34,
    pulseLimit: 28,
    baseFreq: 96.2,
  },
  executing: {
    primary: "#38bdf8",
    secondary: "#00f0ff",
    ringSpeed: 1.7,
    synapseSpeed: 2.05,
    contraction: 1.03,
    audioAmp: 0.28,
    alignment: 0.58,
    bridgeSpawnRate: 0.28,
    pulseLimit: 26,
    baseFreq: 68.4,
  },
  communicating: {
    primary: "#b84dff",
    secondary: "#ff2a85",
    ringSpeed: 0.95,
    synapseSpeed: 1.45,
    contraction: 1.02,
    audioAmp: 1.0,
    alignment: 0.24,
    bridgeSpawnRate: 0.22,
    pulseLimit: 22,
    baseFreq: 52.6,
  },
  alert: {
    primary: "#ffaa00",
    secondary: "#ff4422",
    ringSpeed: 1.15,
    synapseSpeed: 1.3,
    contraction: 1.05,
    audioAmp: 0.35,
    alignment: 0.35,
    bridgeSpawnRate: 0.2,
    pulseLimit: 20,
    baseFreq: 41.0,
  },
  error: {
    primary: "#ff4d6d",
    secondary: "#991b1b",
    ringSpeed: 0.55,
    synapseSpeed: 0.4,
    contraction: 0.92,
    audioAmp: 0.12,
    alignment: 0.0,
    bridgeSpawnRate: 0.05,
    pulseLimit: 8,
    baseFreq: 8.4,
    tremor: true,
  },
  offline: {
    primary: "#64748b",
    secondary: "#334155",
    ringSpeed: 0.03,
    synapseSpeed: 0.04,
    contraction: 0.9,
    audioAmp: 0.0,
    alignment: 0.0,
    bridgeSpawnRate: 0.0,
    pulseLimit: 0,
    baseFreq: 0.0,
  },
};

function readThemeHex(varName, fallback) {
  try {
    const v = getComputedStyle(document.documentElement).getPropertyValue(varName).trim();
    if (/^#[0-9a-f]{6}$/i.test(v)) return v;
    if (/^#[0-9a-f]{3}$/i.test(v)) {
      return "#" + v[1] + v[1] + v[2] + v[2] + v[3] + v[3];
    }
  } catch {
    // ignore
  }
  return fallback;
}

function hexToRgb(hex) {
  const clean = String(hex || "#00f0ff").replace("#", "");
  const num = parseInt(clean, 16);
  if (Number.isNaN(num)) return [0, 240, 255];
  return [(num >> 16) & 255, (num >> 8) & 255, num & 255];
}

function rgbToHex(r, g, b) {
  return (
    "#" +
    [r, g, b]
      .map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0"))
      .join("")
  );
}

function lerp(a, b, t) {
  return a + (b - a) * t;
}

function rotate3D(x, y, z, ax, ay, az = 0) {
  let x1 = x;
  let y1 = y;
  if (az !== 0) {
    const cz = Math.cos(az);
    const sz = Math.sin(az);
    x1 = x * cz - y * sz;
    y1 = x * sz + y * cz;
  }
  const cx = Math.cos(ax);
  const sx = Math.sin(ax);
  const y2 = y1 * cx - z * sx;
  const z2 = y1 * sx + z * cx;

  const cy = Math.cos(ay);
  const sy = Math.sin(ay);
  const x3 = x1 * cy - z2 * sy;
  const z3 = x1 * sy + z2 * cy;
  return { x: x3, y: y2, z: z3 };
}

function parseViewBox(vbStr) {
  const parts = String(vbStr || "-315 -315 630 630")
    .trim()
    .split(/[\s,]+/)
    .map(Number);
  if (parts.length === 4 && parts.every(Number.isFinite) && parts[2] > 0 && parts[3] > 0) {
    return { minX: parts[0], minY: parts[1], vbW: parts[2], vbH: parts[3] };
  }
  return { minX: -315, minY: -315, vbW: 630, vbH: 630 };
}

function createNoopController() {
  return { setState() {}, setAudioLevel() {}, setPreset() {}, refreshColors() {}, syncMotion() {}, resize() {}, ping() {}, burst() {}, destroy() {} };
}

function isMicCaptureState(state) {
  return state === "listening" || state === "recognizing";
}

export function mountOrosCore(svgEl, options = {}) {
  if (!svgEl) return createNoopController();

  const vb = parseViewBox(options.viewBox);
  const isCanvasInput = svgEl.tagName?.toLowerCase() === "canvas";
  let canvas = svgEl;
  let prevDisplay = "";
  let createdCanvas = false;

  if (!isCanvasInput) {
    canvas = document.createElement("canvas");
    canvas.className = "oros-core-canvas";
    const role = svgEl.getAttribute("role");
    const ariaLabel = svgEl.getAttribute("aria-label");
    if (role) canvas.setAttribute("role", role);
    if (ariaLabel) canvas.setAttribute("aria-label", ariaLabel);
    canvas.style.cssText = "width:100%;height:100%;display:block;touch-action:none;position:relative;z-index:2;";
    prevDisplay = svgEl.style.display;
    svgEl.style.display = "none";
    svgEl.innerHTML = "";
    svgEl.parentNode?.insertBefore(canvas, svgEl.nextSibling);
    createdCanvas = true;
  } else {
    canvas.style.touchAction = "none";
  }

  const ctx = canvas.getContext("2d");
  if (!ctx) {
    if (createdCanvas) {
      canvas.remove();
      svgEl.style.display = prevDisplay;
    }
    return createNoopController();
  }

  let cssW = 320;
  let cssH = 320;
  let dpr = 1;
  const updateCanvasSize = () => {
    const rect = canvas.getBoundingClientRect();
    cssW = Math.max(80, rect.width || canvas.clientWidth || 320);
    cssH = Math.max(80, rect.height || canvas.clientHeight || 320);
    dpr = Math.min(typeof window !== "undefined" ? window.devicePixelRatio || 1 : 1, 1.5);
    const pw = Math.round(cssW * dpr);
    const ph = Math.round(cssH * dpr);
    if (canvas.width !== pw || canvas.height !== ph) {
      canvas.width = pw;
      canvas.height = ph;
    }
  };
  updateCanvasSize();

  // Cached theme colors & OS reduced motion (zero getComputedStyle/matchMedia inside loop)
  let cachedThemePrimary = readThemeHex("--accent-hex", "#00f0ff");
  let cachedThemeSecondary = readThemeHex("--secondary-hex", "#0077ff");
  let osReducedMotion = false;
  let mql = null;
  const onMqlChange = (e) => {
    osReducedMotion = Boolean(e.matches);
    syncMotion();
  };
  if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
    mql = window.matchMedia("(prefers-reduced-motion: reduce)");
    osReducedMotion = Boolean(mql.matches);
    if (typeof mql.addEventListener === "function") mql.addEventListener("change", onMqlChange);
    else if (typeof mql.addListener === "function") mql.addListener(onMqlChange);
  }

  // Offscreen radial glow sprite cache (quantized to reduce churn during color lerps)
  const glowSprites = new Map();
  function getGlowSprite(hexColor) {
    let spr = glowSprites.get(hexColor);
    if (spr) return spr;
    if (glowSprites.size >= 16) {
      const oldest = glowSprites.keys().next().value;
      glowSprites.delete(oldest);
    }
    const c = document.createElement("canvas");
    c.width = 64;
    c.height = 64;
    const gctx = c.getContext("2d");
    const g = gctx.createRadialGradient(32, 32, 1, 32, 32, 32);
    g.addColorStop(0, "#ffffff");
    g.addColorStop(0.24, hexColor);
    g.addColorStop(0.6, hexColor);
    g.addColorStop(1, "transparent");
    gctx.fillStyle = g;
    gctx.fillRect(0, 0, 64, 64);
    glowSprites.set(hexColor, c);
    return c;
  }

  function quantizeHex(r, g, b) {
    const q = (v) => Math.max(0, Math.min(255, Math.round(v / 8) * 8));
    return rgbToHex(q(r), q(g), q(b));
  }

  const sim = {
    state: ORGANIC_CORE_MODES[options.initialState] ? options.initialState : "idle",
    preset: options.preset || "full",
    time: 0,
    lastTime: performance.now(),
    audioLevel: 0,
    targetAudioLevel: 0,
    cur: {
      ringSpeed: 0.45,
      synapseSpeed: 0.75,
      contraction: 1.0,
      audioAmp: 0.08,
      alignment: 0.0,
      primaryRgb: hexToRgb(cachedThemePrimary),
      secondaryRgb: hexToRgb(cachedThemeSecondary),
    },
    cam: {
      rotX: 0.28,
      rotY: 0.0,
      velX: 0.0,
      velY: 0.0025,
      isDragging: false,
      lastX: 0,
      lastY: 0,
      dragDistance: 0,
    },
  };

  function project(x, y, z, fov = 720) {
    const r = rotate3D(x, y, z, sim.cam.rotX, sim.cam.rotY, 0);
    const scale = fov / (fov + r.z + 320);
    return {
      wx: r.x,
      wy: r.y,
      wz: r.z,
      x: r.x * scale,
      y: r.y * scale,
      scale: Math.max(0.15, scale),
    };
  }

  // 1. SynapticCore (48 nós Fibonacci + 28 pulsos)
  const NUM_NODES = 48;
  const CONNECTION_DIST = 112;
  const nodes = [];
  const edges = [];
  const pulses = [];
  const goldenAngle = Math.PI * (3 - Math.sqrt(5));

  for (let i = 0; i < NUM_NODES; i++) {
    const yNorm = 1 - (i / (NUM_NODES - 1)) * 2;
    const radiusAtY = Math.sqrt(1 - yNorm * yNorm);
    const theta = goldenAngle * i;
    const layerOffset = i % 3 === 0 ? 148 : i % 2 === 0 ? 115 : 82;
    const isPeripheral = layerOffset >= 145;
    const isHub = i % 6 === 0;

    nodes.push({
      id: i,
      bx: Math.cos(theta) * radiusAtY * layerOffset,
      by: yNorm * layerOffset,
      bz: Math.sin(theta) * radiusAtY * layerOffset,
      x: 0,
      y: 0,
      z: 0,
      px: 0,
      py: 0,
      scale: 1,
      phase: (i * 0.73) % (Math.PI * 2),
      isPeripheral,
      isHub,
      baseRadius: isHub ? 4.4 : isPeripheral ? 3.2 : 2.3,
      energy: 0,
    });
  }

  for (let i = 0; i < NUM_NODES; i++) {
    for (let j = i + 1; j < NUM_NODES; j++) {
      const dist = Math.hypot(nodes[i].bx - nodes[j].bx, nodes[i].by - nodes[j].by, nodes[i].bz - nodes[j].bz);
      if (dist < CONNECTION_DIST) {
        edges.push({ a: i, b: j, dist });
      }
    }
  }

  for (let i = 0; i < 28; i++) {
    pulses.push({
      edgeIdx: Math.floor((i * 17) % Math.max(1, edges.length)),
      progress: (i * 0.13) % 1,
      speed: 0.016 + ((i % 7) * 0.003),
      reverse: i % 2 === 0,
    });
  }

  // 2. AstrolabeRings (4 anéis concêntricos, 376 partículas)
  const ringsConfig = [
    { id: 0, radius: 192, count: 64, tiltX: 0.68, tiltY: 0.25, speed: 0.95, pSize: 1.85, dashed: true },
    { id: 1, radius: 235, count: 84, tiltX: -0.52, tiltY: 0.72, speed: -0.72, pSize: 1.75, dashed: false },
    { id: 2, radius: 280, count: 104, tiltX: 0.85, tiltY: -0.45, speed: 0.52, pSize: 1.65, dashed: true },
    { id: 3, radius: 325, count: 124, tiltX: -0.28, tiltY: -0.65, speed: -0.36, pSize: 1.5, dashed: false },
  ];

  const rings = ringsConfig.map((cfg) => {
    const particles = [];
    for (let i = 0; i < cfg.count; i++) {
      particles.push({
        baseAngle: (i / cfg.count) * Math.PI * 2,
        isMarker: i % 16 === 0,
        charge: 0,
        x: 0,
        y: 0,
        z: 0,
        px: 0,
        py: 0,
        scale: 1,
      });
    }
    return {
      ...cfg,
      particles,
      curTiltX: cfg.tiltX,
      curTiltY: cfg.tiltY,
      curTiltZ: 0,
      curRadius: cfg.radius,
    };
  });

  // 3. HybridBridges (pool de 18 pontes sináptico-orbitais)
  const MAX_BRIDGES = 18;
  const bridges = [];
  for (let i = 0; i < MAX_BRIDGES; i++) {
    bridges.push({
      active: false,
      progress: 0,
      speed: 0.04,
      inbound: false,
      nodeRef: null,
      ringIdx: 0,
      particleIdx: 0,
    });
  }

  function spawnBridge(node, inbound = false) {
    const slot = bridges.find((b) => !b.active);
    if (!slot || !node) return;
    const targetRingIdx = inbound ? Math.floor(Math.random() * rings.length) : Math.floor(Math.random() * 3);
    const ring = rings[targetRingIdx];
    let bestIdx = 0;
    let minDist = Infinity;
    for (let i = 0; i < ring.particles.length; i += 2) {
      const p = ring.particles[i];
      const d = Math.hypot(p.x - node.x, p.y - node.y, p.z - node.z);
      if (d < minDist) {
        minDist = d;
        bestIdx = i;
      }
    }
    slot.active = true;
    slot.progress = 0;
    slot.speed = 0.032 + Math.random() * 0.025;
    slot.inbound = inbound;
    slot.nodeRef = node;
    slot.ringIdx = targetRingIdx;
    slot.particleIdx = bestIdx;
  }

  // 4. PingSystem
  const waves = [];
  const peripheralNodes = nodes.filter((n) => n.isPeripheral);

  function firePing() {
    waves.push({ r: 10, maxR: 380, alpha: 0.95 });
    for (let i = 0; i < 6; i++) {
      const randNode = peripheralNodes[Math.floor(Math.random() * peripheralNodes.length)];
      if (randNode) spawnBridge(randNode, false);
    }
  }

  // 5. VoiceWaveform (3 camadas de ondas sonoras contínuas ao redor do Núcleo Cerebral)
  const VW_POINTS = 120;
  const VW_BASE_RADIUS = 128;
  const unitCircle = [];
  for (let i = 0; i < VW_POINTS; i++) {
    const angle = (i / VW_POINTS) * Math.PI * 2;
    unitCircle.push({ angle, cos: Math.cos(angle), sin: Math.sin(angle) });
  }
  const voiceWaveConfigs = [
    { radiusOffset: 0, baseWidth: 1.75, ampMult: 1.0, harmonics: [3, 7, 13, 19], speeds: [7.5, -11.8, 16.4, -21.0], phaseOffset: 0, role: "primary" },
    { radiusOffset: 4, baseWidth: 1.35, ampMult: 0.82, harmonics: [4, 9, 15, 22], speeds: [-6.8, 12.6, -15.2, 19.5], phaseOffset: 2.1, role: "secondary" },
    { radiusOffset: -3, baseWidth: 1.0, ampMult: 0.62, harmonics: [2, 6, 11, 17], speeds: [9.2, -8.4, 14.0, -17.6], phaseOffset: 4.3, role: "highlight" },
  ];
  const voiceWaves = voiceWaveConfigs.map((cfg) => ({
    ...cfg,
    smoothedRadii: new Float32Array(VW_POINTS).fill(VW_BASE_RADIUS + cfg.radiusOffset),
    ptsX: new Float32Array(VW_POINTS),
    ptsY: new Float32Array(VW_POINTS),
  }));
  let speakFactor = 0;

  function drawVoiceWaves(audioWave, primaryColor, secondaryColor, spriteHex) {
    const t = sim.time;
    const micLevel = isMicCaptureState(sim.state) ? sim.audioLevel : 0;
    const targetSpeak = sim.state === "communicating" ? 1 : micLevel;
    const speakEase = targetSpeak > speakFactor ? 0.42 : 0.18;
    speakFactor = lerp(speakFactor, targetSpeak, speakEase);

    const cadence = Math.max(
      0,
      Math.sin(t * 6.4) * 0.45 + Math.sin(t * 13.7 + 1.2) * 0.35 + Math.cos(t * 3.1) * 0.25 + 0.15
    );
    const voiceEnergy = isMicCaptureState(sim.state)
      ? micLevel
      : (0.32 + cadence * 0.98) * (0.45 + audioWave * 0.95);
    const rBase = VW_BASE_RADIUS * sim.cur.contraction;
    const offlineDim = sim.state === "offline" ? 0.25 : 1.0;

    ctx.lineCap = "round";
    ctx.lineJoin = "round";

    for (let w = 0; w < voiceWaves.length; w++) {
      const wave = voiceWaves[w];
      const [h1, h2, h3, h4] = wave.harmonics;
      const [s1, s2, s3, s4] = wave.speeds;

      for (let i = 0; i < VW_POINTS; i++) {
        const u = unitCircle[i];
        const a = u.angle;
        const spatialEnv = 0.58 + 0.42 * Math.sin(a * 2 + t * 2.4 + wave.phaseOffset);
        const waveSignal =
          Math.sin(a * h1 + t * s1 + wave.phaseOffset) * 0.42 +
          Math.sin(a * h2 + t * s2) * 0.3 +
          Math.cos(a * h3 + t * s3 + wave.phaseOffset) * 0.18 +
          Math.sin(a * h4 + t * s4) * 0.1;

        const idleDisp = sim.state === "offline" || isMicCaptureState(sim.state)
          ? 0
          : Math.sin(a * h1 + t * 1.4 + wave.phaseOffset) * 1.8;
        const speakDisp = waveSignal * spatialEnv * 39 * wave.ampMult * voiceEnergy;
        const targetR = rBase + wave.radiusOffset + lerp(idleDisp, speakDisp, speakFactor);

        const nextR = lerp(wave.smoothedRadii[i], targetR, 0.36);
        wave.smoothedRadii[i] = nextR;
        wave.ptsX[i] = u.cos * nextR;
        wave.ptsY[i] = u.sin * nextR;
      }

      const lastIdx = VW_POINTS - 1;
      const startMx = (wave.ptsX[lastIdx] + wave.ptsX[0]) * 0.5;
      const startMy = (wave.ptsY[lastIdx] + wave.ptsY[0]) * 0.5;

      ctx.beginPath();
      ctx.moveTo(startMx, startMy);
      for (let i = 0; i < VW_POINTS; i++) {
        const nextIdx = (i + 1) % VW_POINTS;
        const mx = (wave.ptsX[i] + wave.ptsX[nextIdx]) * 0.5;
        const my = (wave.ptsY[i] + wave.ptsY[nextIdx]) * 0.5;
        ctx.quadraticCurveTo(wave.ptsX[i], wave.ptsY[i], mx, my);
      }
      ctx.closePath();

      const strokeColor =
        wave.role === "highlight"
          ? speakFactor > 0.35 && voiceEnergy > 0.72
            ? "#ffffff"
            : primaryColor
          : wave.role === "primary"
            ? primaryColor
            : secondaryColor;
      const baseOpacity = (wave.role === "primary" ? 0.26 : wave.role === "secondary" ? 0.18 : 0.12) * offlineDim;
      const speakOpacity =
        wave.role === "primary" ? 0.85 : wave.role === "secondary" ? 0.62 : 0.45 + Math.min(0.4, voiceEnergy * 0.35);
      const op = lerp(baseOpacity, speakOpacity, speakFactor);
      const lw = wave.baseWidth + speakFactor * voiceEnergy * 0.75;

      // Soft bloom underlay stroke
      ctx.strokeStyle = strokeColor === "#ffffff" ? spriteHex : strokeColor;
      ctx.globalAlpha = op * 0.32;
      ctx.lineWidth = lw + 4.5;
      ctx.stroke();

      // Crisp inner waveform stroke
      ctx.strokeStyle = strokeColor;
      ctx.globalAlpha = op;
      ctx.lineWidth = lw;
      ctx.stroke();
    }
  }

  function targetColorsFor(stateId) {
    const cfg = ORGANIC_CORE_MODES[stateId] || ORGANIC_CORE_MODES.idle;
    return {
      primary: cfg.primary || cachedThemePrimary,
      secondary: cfg.secondary || cachedThemeSecondary,
      cfg,
    };
  }

  let rafId = null;
  let destroyed = false;
  let frameTick = 0;
  let inView = true;
  let lastDrawMs = 0;

  function isReduced() {
    return (
      document.documentElement.getAttribute("data-reduced-motion") === "on" ||
      document.documentElement.getAttribute("data-anim-level") === "off" ||
      osReducedMotion
    );
  }

  function stepFrame(now) {
    if (destroyed) return;
    const dt = Math.min(0.05, Math.max(0.008, (now - sim.lastTime) / 1000));
    sim.lastTime = now;
    sim.time += dt;
    frameTick += 1;
    if (!isMicCaptureState(sim.state)) sim.targetAudioLevel = 0;
    const levelEase = sim.targetAudioLevel > sim.audioLevel ? 0.55 : 0.20;
    sim.audioLevel = lerp(sim.audioLevel, sim.targetAudioLevel, levelEase);

    const { primary, secondary, cfg } = targetColorsFor(sim.state);
    const targetPrimRgb = hexToRgb(primary);
    const targetSecRgb = hexToRgb(secondary);

    sim.cur.ringSpeed = lerp(sim.cur.ringSpeed, cfg.ringSpeed, 0.08);
    sim.cur.synapseSpeed = lerp(sim.cur.synapseSpeed, cfg.synapseSpeed, 0.09);
    sim.cur.contraction = lerp(sim.cur.contraction, cfg.contraction, 0.08);
    sim.cur.audioAmp = lerp(sim.cur.audioAmp, cfg.audioAmp, 0.1);
    sim.cur.alignment = lerp(sim.cur.alignment, cfg.alignment, 0.06);

    for (let c = 0; c < 3; c++) {
      sim.cur.primaryRgb[c] = lerp(sim.cur.primaryRgb[c], targetPrimRgb[c], 0.12);
      sim.cur.secondaryRgb[c] = lerp(sim.cur.secondaryRgb[c], targetSecRgb[c], 0.12);
    }

    const primaryColor = rgbToHex(...sim.cur.primaryRgb);
    const secondaryColor = rgbToHex(...sim.cur.secondaryRgb);
    const primarySpriteHex = quantizeHex(...sim.cur.primaryRgb);
    const glowSprite = getGlowSprite(primarySpriteHex);

    if (!sim.cam.isDragging) {
      const tremorX = cfg.tremor ? Math.sin(sim.time * 24) * 0.01 : 0;
      const tremorY = cfg.tremor ? Math.cos(sim.time * 19) * 0.01 : 0;
      sim.cam.rotY += sim.cam.velY + tremorY;
      sim.cam.rotX += sim.cam.velX + tremorX;
      sim.cam.velY = lerp(sim.cam.velY, 0.0022 * sim.cur.ringSpeed, 0.05);
      sim.cam.velX = lerp(sim.cam.velX, 0, 0.06);
    }

    const rawWave =
      Math.sin(sim.time * 8.2) * 0.45 +
      Math.sin(sim.time * 15.4) * 0.35 +
      Math.cos(sim.time * 4.1) * 0.2;
    const audioWave = isMicCaptureState(sim.state)
      ? sim.audioLevel
      : Math.max(0, rawWave) * sim.cur.audioAmp;
    const coreR = (8.5 + Math.sin(sim.time * 2.5) * 1.2 + audioWave * 9.5) * sim.cur.contraction;
    const haloR = coreR * 15.5;

    // Update Synaptic Nodes
    const t = sim.time;
    const contraction = sim.cur.contraction;
    const speedMult = sim.cur.synapseSpeed;

    for (let i = 0; i < NUM_NODES; i++) {
      const n = nodes[i];
      const osc = Math.sin(t * 1.6 + n.phase) * 5.5;
      const voiceExpand = 1 + audioWave * (n.isPeripheral ? 0.18 : 0.11);

      n.x = n.bx * contraction * voiceExpand + Math.cos(t * 1.1 + n.phase) * 3.5;
      n.y = n.by * contraction * voiceExpand + osc;
      n.z = n.bz * contraction * voiceExpand;

      const proj = project(n.x, n.y, n.z);
      n.px = proj.x;
      n.py = proj.y;
      n.scale = proj.scale;
      n.energy = Math.max(0, n.energy - 0.028);
    }

    // Update Pulses state
    const activeLimit = cfg.pulseLimit;
    let activeCount = 0;
    for (let i = 0; i < pulses.length; i++) {
      const p = pulses[i];
      if (i >= activeLimit || edges.length === 0) continue;
      activeCount++;
      p.progress += p.speed * speedMult;
      if (p.progress >= 1) {
        p.progress = 0;
        const finishedEdge = edges[p.edgeIdx];
        const arrivedIdx = p.reverse ? finishedEdge.a : finishedEdge.b;
        const arrivedNode = nodes[arrivedIdx];
        arrivedNode.energy = 1.0;

        if (arrivedNode.isPeripheral && Math.random() < cfg.bridgeSpawnRate * 2.2) {
          spawnBridge(arrivedNode, false);
        }

        const nextEdges = [];
        for (let k = 0; k < edges.length; k++) {
          if (edges[k].a === arrivedIdx || edges[k].b === arrivedIdx) nextEdges.push(k);
        }
        if (nextEdges.length > 0) {
          const chosen = nextEdges[Math.floor(Math.random() * nextEdges.length)];
          p.edgeIdx = chosen;
          p.reverse = edges[chosen].b === arrivedIdx;
        }
      }
    }

    // Update 4 Astrolabe Rings state
    const ringMult = sim.cur.ringSpeed;
    const align = sim.cur.alignment;
    const preset = sim.preset;

    for (let idx = 0; idx < rings.length; idx++) {
      const ring = rings[idx];
      const hideRing = (preset === "synaptic" && idx >= 2) || (preset === "minimal" && idx >= 2);
      if (hideRing) continue;
      const waveOffset = audioWave * (14 - idx * 2.2);
      ring.curRadius = ring.radius * contraction + waveOffset;

      const freeTiltX = ring.tiltX + Math.sin(t * 0.55 + idx * 1.2) * 0.28;
      const freeTiltY = ring.tiltY + Math.cos(t * 0.48 + idx * 1.5) * 0.28;
      const alignedTiltX = 0.15 * Math.sin(t * 1.5);
      const alignedTiltY = 0.15 * Math.cos(t * 1.5);

      ring.curTiltX = lerp(freeTiltX, alignedTiltX, align);
      ring.curTiltY = lerp(freeTiltY, alignedTiltY, align);
      ring.curTiltZ = t * 0.18 * (idx % 2 === 0 ? 1 : -1);

      for (let i = 0; i < ring.particles.length; i++) {
        const pt = ring.particles[i];
        const curAngle = pt.baseAngle + t * ring.speed * ringMult * 0.45;
        const local = rotate3D(
          Math.cos(curAngle) * ring.curRadius,
          Math.sin(curAngle) * ring.curRadius,
          0,
          ring.curTiltX,
          ring.curTiltY,
          ring.curTiltZ
        );
        pt.x = local.x;
        pt.y = local.y;
        pt.z = local.z;
        const proj = project(local.x, local.y, local.z);
        pt.px = proj.x;
        pt.py = proj.y;
        pt.scale = proj.scale;
        pt.charge = Math.max(0, pt.charge - 0.032);
      }
    }

    // Inbound bridges in listening state
    if (cfg.inbound && Math.random() < cfg.bridgeSpawnRate) {
      const randNode = peripheralNodes[Math.floor(Math.random() * peripheralNodes.length)];
      if (randNode) spawnBridge(randNode, true);
    }

    // Update Hybrid Bridges state
    let activeBridges = 0;
    for (let i = 0; i < MAX_BRIDGES; i++) {
      const b = bridges[i];
      if (!b.active) continue;
      b.progress += b.speed * speedMult;
      const ring = rings[b.ringIdx];
      const targetParticle = ring.particles[b.particleIdx];
      const node = b.nodeRef;
      if (!targetParticle || !node || b.progress >= 1) {
        b.active = false;
        if (b.progress >= 1 && targetParticle && node) {
          if (b.inbound) {
            node.energy = 1.0;
          } else {
            for (let k = 0; k < ring.particles.length; k++) {
              const rp = ring.particles[k];
              const d = Math.hypot(rp.x - targetParticle.x, rp.y - targetParticle.y, rp.z - targetParticle.z);
              if (d < 75) rp.charge = Math.max(rp.charge, (1 - d / 75) * 1.2);
            }
          }
        }
        continue;
      }
      activeBridges++;
    }

    // Update Ping Waves state
    for (let i = waves.length - 1; i >= 0; i--) {
      const w = waves[i];
      w.r += 7.5;
      w.alpha = Math.max(0, 1 - w.r / w.maxR);

      for (let k = 0; k < NUM_NODES; k++) {
        const n = nodes[k];
        if (Math.abs(Math.hypot(n.x, n.y, n.z) - w.r) < 28) n.energy = Math.max(n.energy, 1.0);
      }
      rings.forEach((ring) => {
        if (Math.abs(ring.curRadius - w.r) < 32) {
          ring.particles.forEach((pt) => {
            pt.charge = Math.max(pt.charge, 0.95);
          });
        }
      });

      if (w.r >= w.maxR) waves.splice(i, 1);
    }

    // ==================== RENDER TO CANVAS 2D ====================
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cssW, cssH);

    const worldScale = Math.min(cssW / vb.vbW, cssH / vb.vbH);
    const originX = cssW * 0.5 - (vb.minX + vb.vbW * 0.5) * worldScale;
    const originY = cssH * 0.5 - (vb.minY + vb.vbH * 0.5) * worldScale;

    ctx.save();
    ctx.translate(originX, originY);
    ctx.scale(worldScale, worldScale);

    // Layer 0: Space Reticle
    ctx.save();
    ctx.globalAlpha = 0.18;
    ctx.strokeStyle = "#94a3b8";
    ctx.lineWidth = 0.6;
    ctx.setLineDash([2, 10]);
    ctx.beginPath();
    ctx.arc(0, 0, 335, 0, Math.PI * 2);
    ctx.stroke();
    ctx.lineWidth = 0.5;
    ctx.setLineDash([1, 18]);
    ctx.beginPath();
    ctx.arc(0, 0, 415, 0, Math.PI * 2);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.lineWidth = 0.8;
    ctx.beginPath();
    ctx.moveTo(-455, 0); ctx.lineTo(-425, 0);
    ctx.moveTo(425, 0); ctx.lineTo(455, 0);
    ctx.moveTo(0, -455); ctx.lineTo(0, -425);
    ctx.moveTo(0, 425); ctx.lineTo(0, 455);
    ctx.stroke();
    ctx.restore();

    // Layer 1: Singularity Halo + Ping Waves + Singularity Core
    ctx.globalAlpha = 0.58;
    ctx.drawImage(glowSprite, -haloR, -haloR, haloR * 2, haloR * 2);

    for (let i = 0; i < waves.length; i++) {
      const w = waves[i];
      ctx.strokeStyle = primaryColor;
      ctx.globalAlpha = w.alpha * 0.32;
      ctx.lineWidth = 7 * w.alpha;
      ctx.beginPath();
      ctx.arc(0, 0, w.r, 0, Math.PI * 2);
      ctx.stroke();

      ctx.globalAlpha = w.alpha * 0.85;
      ctx.lineWidth = 2.4 * w.alpha;
      ctx.stroke();
    }

    const coreGlowR = coreR * 3.4;
    ctx.globalAlpha = 0.88;
    ctx.drawImage(glowSprite, -coreGlowR, -coreGlowR, coreGlowR * 2, coreGlowR * 2);
    ctx.fillStyle = "#ffffff";
    ctx.globalAlpha = 0.98;
    ctx.beginPath();
    ctx.arc(0, 0, coreR, 0, Math.PI * 2);
    ctx.fill();

    // Layer 2: Astrolabe Guide Rings + Telemetry Arcs
    for (let idx = 0; idx < rings.length; idx++) {
      const ring = rings[idx];
      const hideRing = (preset === "synaptic" && idx >= 2) || (preset === "minimal" && idx >= 2);
      if (hideRing) continue;

      ctx.strokeStyle = idx % 2 === 0 ? primaryColor : secondaryColor;
      ctx.globalAlpha = 0.32;
      ctx.lineWidth = 0.65;
      ctx.setLineDash(ring.dashed ? [3, 7] : []);
      ctx.beginPath();
      const segs = 60;
      for (let s = 0; s <= segs; s++) {
        const a = (s / segs) * Math.PI * 2;
        const local = rotate3D(Math.cos(a) * ring.curRadius, Math.sin(a) * ring.curRadius, 0, ring.curTiltX, ring.curTiltY, ring.curTiltZ);
        const proj = project(local.x, local.y, local.z);
        if (s === 0) ctx.moveTo(proj.x, proj.y);
        else ctx.lineTo(proj.x, proj.y);
      }
      ctx.stroke();
      ctx.setLineDash([]);

      const arcStart = t * ring.speed * ringMult * 0.8 + idx;
      const arcSpan = 0.75 + align * 0.6;
      const arcSteps = 14;
      ctx.beginPath();
      for (let s = 0; s <= arcSteps; s++) {
        const a = arcStart + (s / arcSteps) * arcSpan;
        const local = rotate3D(Math.cos(a) * ring.curRadius, Math.sin(a) * ring.curRadius, 0, ring.curTiltX, ring.curTiltY, ring.curTiltZ);
        const proj = project(local.x, local.y, local.z);
        if (s === 0) ctx.moveTo(proj.x, proj.y);
        else ctx.lineTo(proj.x, proj.y);
      }
      const arcOp = sim.state === "offline" ? 0.18 : 0.75;
      ctx.lineCap = "round";
      ctx.strokeStyle = primaryColor;
      ctx.globalAlpha = arcOp * 0.3;
      ctx.lineWidth = 5.4;
      ctx.stroke();
      ctx.globalAlpha = arcOp;
      ctx.lineWidth = 2.2;
      ctx.stroke();
    }

    // Layer 3: Synaptic Edges (batched into energized vs ambient paths)
    const edgesOpacityMult = preset === "astrolabe" || preset === "minimal" ? 0.14 : 1;
    if (edgesOpacityMult > 0) {
      ctx.lineWidth = 0.85;
      ctx.lineCap = "round";

      ctx.strokeStyle = secondaryColor;
      ctx.globalAlpha = 0.2 * edgesOpacityMult;
      ctx.beginPath();
      const hotEdges = [];
      for (let i = 0; i < edges.length; i++) {
        const e = edges[i];
        const nA = nodes[e.a];
        const nB = nodes[e.b];
        if (Math.max(nA.energy, nB.energy) > 0.25) {
          hotEdges.push(e);
        } else {
          ctx.moveTo(nA.px, nA.py);
          ctx.lineTo(nB.px, nB.py);
        }
      }
      ctx.stroke();

      if (hotEdges.length) {
        ctx.strokeStyle = primaryColor;
        ctx.globalAlpha = 0.55 * edgesOpacityMult;
        ctx.beginPath();
        for (let i = 0; i < hotEdges.length; i++) {
          const e = hotEdges[i];
          const nA = nodes[e.a];
          const nB = nodes[e.b];
          ctx.moveTo(nA.px, nA.py);
          ctx.lineTo(nB.px, nB.py);
        }
        ctx.stroke();
      }
    }

    // Layer 4: Hybrid Bridges
    const bridgeAlphaMult = preset === "minimal" ? 0.18 : 1;
    for (let i = 0; i < MAX_BRIDGES; i++) {
      const b = bridges[i];
      if (!b.active) continue;
      const ring = rings[b.ringIdx];
      const targetParticle = ring.particles[b.particleIdx];
      const node = b.nodeRef;
      const startX = b.inbound ? targetParticle.px : node.px;
      const startY = b.inbound ? targetParticle.py : node.py;
      const endX = b.inbound ? node.px : targetParticle.px;
      const endY = b.inbound ? node.py : targetParticle.py;
      const tailProg = Math.max(0, b.progress - 0.35);
      const x1 = lerp(startX, endX, tailProg);
      const y1 = lerp(startY, endY, tailProg);
      const x2 = lerp(startX, endX, b.progress);
      const y2 = lerp(startY, endY, b.progress);
      const alpha = Math.sin(b.progress * Math.PI) * 0.9 * bridgeAlphaMult;

      ctx.strokeStyle = primaryColor;
      ctx.lineCap = "round";
      ctx.globalAlpha = alpha * 0.34;
      ctx.lineWidth = 4.2;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();

      ctx.globalAlpha = alpha;
      ctx.lineWidth = 1.2;
      ctx.stroke();

      const headR = 2.6 * lerp(node.scale, targetParticle.scale, b.progress);
      ctx.globalAlpha = alpha * 0.65;
      ctx.drawImage(glowSprite, x2 - headR * 2.5, y2 - headR * 2.5, headR * 5, headR * 5);
      ctx.fillStyle = "#ffffff";
      ctx.globalAlpha = alpha;
      ctx.beginPath();
      ctx.arc(x2, y2, headR, 0, Math.PI * 2);
      ctx.fill();
    }

    // Layer 5: Astrolabe Ring Particles (batched per ring color + individual charged/marker sprites)
    const basePartOp = sim.state === "offline" ? 0.25 : 0.65;
    for (let idx = 0; idx < rings.length; idx++) {
      const ring = rings[idx];
      const hideRing = (preset === "synaptic" && idx >= 2) || (preset === "minimal" && idx >= 2);
      if (hideRing) continue;
      const ringColor = idx % 2 === 0 ? primaryColor : secondaryColor;

      ctx.fillStyle = ringColor;
      ctx.globalAlpha = basePartOp * 0.88;
      ctx.beginPath();
      const brightParts = [];
      for (let i = 0; i < ring.particles.length; i++) {
        const pt = ring.particles[i];
        const sizeBoost = pt.charge * 2.4 + (pt.isMarker ? audioWave * 1.4 : 0);
        const finalR = Math.max(0.75, (ring.pSize * (pt.isMarker ? 1.85 : 1.0) + sizeBoost) * pt.scale);
        if (pt.charge > 0.35 || pt.isMarker) {
          brightParts.push({ pt, finalR });
        } else {
          ctx.moveTo(pt.px + finalR, pt.py);
          ctx.arc(pt.px, pt.py, finalR, 0, Math.PI * 2);
        }
      }
      ctx.fill();

      for (let i = 0; i < brightParts.length; i++) {
        const { pt, finalR } = brightParts[i];
        const op = Math.min(1, pt.scale * (basePartOp + pt.charge * 0.35));
        if (pt.isMarker) {
          ctx.globalAlpha = op * 0.6;
          ctx.drawImage(glowSprite, pt.px - finalR * 2.6, pt.py - finalR * 2.6, finalR * 5.2, finalR * 5.2);
        }
        ctx.fillStyle = "#ffffff";
        ctx.globalAlpha = op;
        ctx.beginPath();
        ctx.arc(pt.px, pt.py, finalR, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // Layer 6: Synaptic Nodes
    const nodesAlphaMult = preset === "minimal" ? 0.28 : 1;
    const baseNodeAlpha = (sim.state === "offline" ? 0.45 : 0.92) * nodesAlphaMult;
    for (let i = 0; i < NUM_NODES; i++) {
      const n = nodes[i];
      const rFinal = Math.max(1.1, (n.baseRadius + n.energy * 3.2 + (n.isHub ? audioWave * 2.2 : 0)) * n.scale);
      const op = Math.min(1, n.scale * baseNodeAlpha);

      if (n.isHub) {
        ctx.globalAlpha = op * 0.55;
        ctx.drawImage(glowSprite, n.px - rFinal * 2.5, n.py - rFinal * 2.5, rFinal * 5, rFinal * 5);

        ctx.strokeStyle = primaryColor;
        ctx.globalAlpha = (0.3 * n.scale + n.energy * 0.55) * nodesAlphaMult;
        ctx.lineWidth = 0.8;
        ctx.setLineDash([2, 3]);
        ctx.beginPath();
        ctx.arc(n.px, n.py, rFinal * 2.05, 0, Math.PI * 2);
        ctx.stroke();
        ctx.setLineDash([]);
      }

      ctx.fillStyle = n.energy > 0.45 ? "#ffffff" : n.isHub || n.isPeripheral ? primaryColor : secondaryColor;
      ctx.globalAlpha = op;
      ctx.beginPath();
      ctx.arc(n.px, n.py, rFinal, 0, Math.PI * 2);
      ctx.fill();
    }

    // Layer 7: Voice Waveforms
    drawVoiceWaves(audioWave, primaryColor, secondaryColor, primarySpriteHex);

    // Layer 8: Synaptic Pulses
    for (let i = 0; i < pulses.length; i++) {
      const p = pulses[i];
      if (i >= activeLimit || edges.length === 0) continue;
      const edge = edges[p.edgeIdx];
      const startN = p.reverse ? nodes[edge.b] : nodes[edge.a];
      const endN = p.reverse ? nodes[edge.a] : nodes[edge.b];
      const px = lerp(startN.px, endN.px, p.progress);
      const py = lerp(startN.py, endN.py, p.progress);
      const pScale = lerp(startN.scale, endN.scale, p.progress);
      const pr = 2.4 * pScale;
      const op = Math.min(1, pScale * 0.95);

      ctx.globalAlpha = op * 0.65;
      ctx.drawImage(glowSprite, px - pr * 2.6, py - pr * 2.6, pr * 5.2, pr * 5.2);
      ctx.fillStyle = "#ffffff";
      ctx.globalAlpha = op;
      ctx.beginPath();
      ctx.arc(px, py, pr, 0, Math.PI * 2);
      ctx.fill();
    }

    ctx.restore();

    if (options.onTelemetry && frameTick % 6 === 0) {
      const synapses = Math.min(48, activeCount + activeBridges);
      const alignPct = Math.min(99.9, 32 + sim.cur.alignment * 67.8 + Math.sin(sim.time * 2) * 1.4).toFixed(1);
      const freqVal = sim.state === "offline" ? "0.0" : (cfg.baseFreq + audioWave * 24.5).toFixed(1);
      options.onTelemetry({ synapses, alignment: alignPct, freq: freqVal });
    }
  }

  function needsHighFps() {
    if (sim.cam.isDragging || waves.length > 0) return true;
    if (["listening", "thinking", "executing", "communicating", "alert"].includes(sim.state)) return true;
    const baseVel = 0.0022 * sim.cur.ringSpeed;
    return Math.abs(sim.cam.velX) > 0.004 || Math.abs(sim.cam.velY - baseVel) > 0.004;
  }

  function loop(now) {
    if (destroyed || !inView || document.hidden || isReduced()) {
      rafId = null;
      return;
    }
    const interval = needsHighFps() ? 0 : 22; // ~60fps active, ~45fps calm idle
    if (interval === 0 || now - lastDrawMs >= interval) {
      lastDrawMs = now;
      stepFrame(now);
    }
    rafId = requestAnimationFrame(loop);
  }

  function syncMotion() {
    if (destroyed) return;
    if (isReduced() || !inView || document.hidden) {
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
      if (isReduced() && inView && !document.hidden) {
        stepFrame(performance.now());
      }
    } else if (!rafId) {
      sim.lastTime = performance.now();
      rafId = requestAnimationFrame(loop);
    }
  }

  // 3D drag with inertia + click ping
  function onPointerDown(e) {
    sim.cam.isDragging = true;
    sim.cam.lastX = e.clientX;
    sim.cam.lastY = e.clientY;
    sim.cam.dragDistance = 0;
  }

  function onPointerMove(e) {
    if (!sim.cam.isDragging) return;
    const dx = e.clientX - sim.cam.lastX;
    const dy = e.clientY - sim.cam.lastY;
    sim.cam.dragDistance += Math.hypot(dx, dy);
    sim.cam.velY = dx * 0.0045;
    sim.cam.velX = dy * 0.0045;
    sim.cam.rotY += sim.cam.velY;
    sim.cam.rotX += sim.cam.velX;
    sim.cam.lastX = e.clientX;
    sim.cam.lastY = e.clientY;
  }

  function onPointerUp() {
    if (sim.cam.isDragging && sim.cam.dragDistance < 6) {
      firePing();
      options.onClick?.();
    }
    sim.cam.isDragging = false;
  }

  const onVis = () => syncMotion();

  let ro = null;
  if (typeof ResizeObserver === "function") {
    ro = new ResizeObserver(() => {
      updateCanvasSize();
      stepFrame(performance.now());
    });
    ro.observe(canvas);
  }

  let io = null;
  if (typeof IntersectionObserver === "function") {
    io = new IntersectionObserver(
      (entries) => {
        const entry = entries[0];
        if (!entry) return;
        inView = entry.isIntersecting;
        syncMotion();
      },
      { threshold: 0.02 }
    );
    io.observe(canvas);
  }

  canvas.addEventListener("pointerdown", onPointerDown);
  window.addEventListener("pointermove", onPointerMove, { passive: true });
  window.addEventListener("pointerup", onPointerUp, { passive: true });
  document.addEventListener("visibilitychange", onVis);

  stepFrame(performance.now());
  if (!isReduced() && !document.hidden) {
    rafId = requestAnimationFrame(loop);
  }

  return {
    setState(next) {
      if (ORGANIC_CORE_MODES[next]) {
        sim.state = next;
        if (!isMicCaptureState(next)) sim.targetAudioLevel = 0;
        stepFrame(performance.now());
        syncMotion();
      }
    },
    setAudioLevel(level) {
      sim.targetAudioLevel = isMicCaptureState(sim.state)
        ? Math.max(0, Math.min(1, Number(level) || 0))
        : 0;
    },
    setPreset(presetId) {
      sim.preset = presetId || "full";
      stepFrame(performance.now());
    },
    refreshColors() {
      cachedThemePrimary = readThemeHex("--accent-hex", "#00f0ff");
      cachedThemeSecondary = readThemeHex("--secondary-hex", "#0077ff");
      const { primary, secondary } = targetColorsFor(sim.state);
      sim.cur.primaryRgb = hexToRgb(primary);
      sim.cur.secondaryRgb = hexToRgb(secondary);
      stepFrame(performance.now());
      syncMotion();
    },
    syncMotion,
    resize() {
      updateCanvasSize();
      stepFrame(performance.now());
    },
    ping() {
      firePing();
      stepFrame(performance.now());
    },
    burst(intensity = 1) {
      if (destroyed) return;
      const power = Math.max(0.4, Math.min(2.0, Number(intensity || 1)));
      sim.cam.velY += 0.045 * power;
      sim.cam.velX += 0.015 * power;
      firePing();
      stepFrame(performance.now());
      this._burstTimers = this._burstTimers || [];
      [120, 240].forEach((ms) => {
        const id = setTimeout(() => {
          if (destroyed) return;
          firePing();
          stepFrame(performance.now());
        }, ms);
        this._burstTimers.push(id);
      });
    },
    destroy() {
      destroyed = true;
      if (rafId) cancelAnimationFrame(rafId);
      if (Array.isArray(this._burstTimers)) {
        this._burstTimers.forEach((id) => clearTimeout(id));
        this._burstTimers = [];
      }
      ro?.disconnect();
      io?.disconnect();
      if (mql) {
        if (typeof mql.removeEventListener === "function") mql.removeEventListener("change", onMqlChange);
        else if (typeof mql.removeListener === "function") mql.removeListener(onMqlChange);
      }
      canvas.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
      document.removeEventListener("visibilitychange", onVis);
      if (createdCanvas) {
        canvas.remove();
        svgEl.style.display = prevDisplay;
      }
    },
  };
}
