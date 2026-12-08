/* O.R.O.S. Exact Core Engine : Port de nucleo_orbital_oros.html (Rede Sináptica 48 nós + Astrolábio 4 anéis/376 partículas + 18 Pontes Híbridas + Ondas de Ping + 9 Estados Orgânicos) */

const SVG_NS = "http://www.w3.org/2000/svg";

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

function svgElNode(tag, attrs = {}) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v !== "" && v != null) el.setAttribute(k, String(v));
  }
  return el;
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

export function mountOrosCore(svgEl, options = {}) {
  if (!svgEl) return { setState() {}, setPreset() {}, refreshColors() {}, ping() {}, burst() {}, destroy() {} };

  const uid = "oros_" + Math.random().toString(36).slice(2, 8);
  svgEl.setAttribute("viewBox", options.viewBox || "-315 -315 630 630");
  svgEl.setAttribute("preserveAspectRatio", "xMidYMid meet");
  svgEl.style.touchAction = "none";

  svgEl.innerHTML = `
    <defs>
      <filter id="${uid}_glow-soft" x="-150%" y="-150%" width="400%" height="400%">
        <feGaussianBlur stdDeviation="3.5" result="blur1" />
        <feMerge>
          <feMergeNode in="blur1" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>
      <filter id="${uid}_glow-intense" x="-70%" y="-70%" width="240%" height="240%">
        <feGaussianBlur stdDeviation="4" result="blur1" />
        <feGaussianBlur stdDeviation="14" result="blur2" />
        <feMerge>
          <feMergeNode in="blur2" />
          <feMergeNode in="blur1" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>
      <filter id="${uid}_glow-singularity" filterUnits="userSpaceOnUse" x="-120" y="-120" width="240" height="240">
        <feGaussianBlur stdDeviation="4" result="blur1" />
        <feGaussianBlur stdDeviation="14" result="blur2" />
        <feMerge>
          <feMergeNode in="blur2" />
          <feMergeNode in="blur1" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>
      <radialGradient id="${uid}_singularity-grad" cx="50%" cy="50%" r="50%">
        <stop id="${uid}_grad-core-1" offset="0%" stop-color="#ffffff" stop-opacity="0.95" />
        <stop id="${uid}_grad-core-2" offset="25%" stop-color="#00f0ff" stop-opacity="0.55" />
        <stop id="${uid}_grad-core-3" offset="65%" stop-color="#0077ff" stop-opacity="0.12" />
        <stop offset="100%" stop-color="#030508" stop-opacity="0" />
      </radialGradient>
    </defs>
    <g id="${uid}_space-reticle" opacity="0.18" stroke="#94a3b8" fill="none">
      <circle cx="0" cy="0" r="335" stroke-width="0.6" stroke-dasharray="2 10" />
      <circle cx="0" cy="0" r="415" stroke-width="0.5" stroke-dasharray="1 18" />
      <line x1="-455" y1="0" x2="-425" y2="0" stroke-width="0.8" />
      <line x1="425" y1="0" x2="455" y2="0" stroke-width="0.8" />
      <line x1="0" y1="-455" x2="0" y2="-425" stroke-width="0.8" />
      <line x1="0" y1="425" x2="0" y2="455" stroke-width="0.8" />
    </g>
    <g id="${uid}_layer-singularity">
      <circle id="${uid}_singularity-halo" cx="0" cy="0" r="145" fill="url(#${uid}_singularity-grad)" />
      <g id="${uid}_ping-waves-group" filter="url(#${uid}_glow-intense)"></g>
      <circle id="${uid}_singularity-core" cx="0" cy="0" r="9" fill="#ffffff" filter="url(#${uid}_glow-singularity)" />
    </g>
    <g id="${uid}_layer-astrolabe-guides"></g>
    <g id="${uid}_layer-synaptic-edges"></g>
    <g id="${uid}_layer-hybrid-bridges" filter="url(#${uid}_glow-intense)"></g>
    <g id="${uid}_layer-astrolabe-particles"></g>
    <g id="${uid}_layer-synaptic-nodes"></g>
    <g id="${uid}_layer-voice-waves" filter="url(#${uid}_glow-soft)"></g>
    <g id="${uid}_layer-synaptic-pulses" filter="url(#${uid}_glow-intense)"></g>
  `;

  const nodesGroup = svgEl.querySelector(`#${uid}_layer-synaptic-nodes`);
  const edgesGroup = svgEl.querySelector(`#${uid}_layer-synaptic-edges`);
  const pulsesGroup = svgEl.querySelector(`#${uid}_layer-synaptic-pulses`);
  const guidesGroup = svgEl.querySelector(`#${uid}_layer-astrolabe-guides`);
  const particlesGroup = svgEl.querySelector(`#${uid}_layer-astrolabe-particles`);
  const bridgesGroup = svgEl.querySelector(`#${uid}_layer-hybrid-bridges`);
  const voiceWavesGroup = svgEl.querySelector(`#${uid}_layer-voice-waves`);
  const pingsGroup = svgEl.querySelector(`#${uid}_ping-waves-group`);
  const gradCore2 = svgEl.querySelector(`#${uid}_grad-core-2`);
  const gradCore3 = svgEl.querySelector(`#${uid}_grad-core-3`);
  const singCore = svgEl.querySelector(`#${uid}_singularity-core`);
  const singHalo = svgEl.querySelector(`#${uid}_singularity-halo`);

  const initThemePrimary = readThemeHex("--accent-hex", "#00f0ff");
  const initThemeSecondary = readThemeHex("--secondary-hex", "#0077ff");

  const sim = {
    state: ORGANIC_CORE_MODES[options.initialState] ? options.initialState : "idle",
    preset: options.preset || "full",
    time: 0,
    lastTime: performance.now(),
    cur: {
      ringSpeed: 0.45,
      synapseSpeed: 0.75,
      contraction: 1.0,
      audioAmp: 0.08,
      alignment: 0.0,
      primaryRgb: hexToRgb(initThemePrimary),
      secondaryRgb: hexToRgb(initThemeSecondary),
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

    const el = svgElNode("circle", {
      r: isHub ? 4.4 : 2.5,
      filter: isHub ? `url(#${uid}_glow-soft)` : "",
    });
    const haloEl = isHub
      ? svgElNode("circle", { r: 9, fill: "none", "stroke-width": "0.8", "stroke-dasharray": "2 3" })
      : null;

    nodesGroup.appendChild(el);
    if (haloEl) nodesGroup.appendChild(haloEl);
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
      el,
      haloEl,
    });
  }

  for (let i = 0; i < NUM_NODES; i++) {
    for (let j = i + 1; j < NUM_NODES; j++) {
      const dist = Math.hypot(nodes[i].bx - nodes[j].bx, nodes[i].by - nodes[j].by, nodes[i].bz - nodes[j].bz);
      if (dist < CONNECTION_DIST) {
        const line = svgElNode("line", { "stroke-width": "0.85", "stroke-linecap": "round" });
        edgesGroup.appendChild(line);
        edges.push({ a: i, b: j, dist, el: line });
      }
    }
  }

  for (let i = 0; i < 28; i++) {
    const el = svgElNode("circle", { r: 2.3, fill: "#ffffff" });
    pulsesGroup.appendChild(el);
    pulses.push({
      edgeIdx: Math.floor((i * 17) % Math.max(1, edges.length)),
      progress: (i * 0.13) % 1,
      speed: 0.016 + ((i % 7) * 0.003),
      reverse: i % 2 === 0,
      el,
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
    const guidePath = svgElNode("path", {
      fill: "none",
      "stroke-width": "0.65",
      "stroke-dasharray": cfg.dashed ? "3 7" : "none",
      opacity: "0.32",
    });
    guidesGroup.appendChild(guidePath);

    const telemetryArc = svgElNode("path", {
      fill: "none",
      "stroke-width": "2.2",
      "stroke-linecap": "round",
      filter: `url(#${uid}_glow-soft)`,
      opacity: "0.75",
    });
    guidesGroup.appendChild(telemetryArc);

    const particles = [];
    for (let i = 0; i < cfg.count; i++) {
      const isMarker = i % 16 === 0;
      const el = svgElNode("circle", {
        r: isMarker ? cfg.pSize * 1.9 : cfg.pSize,
        filter: isMarker ? `url(#${uid}_glow-soft)` : "",
      });
      particlesGroup.appendChild(el);
      particles.push({
        baseAngle: (i / cfg.count) * Math.PI * 2,
        isMarker,
        charge: 0,
        x: 0,
        y: 0,
        z: 0,
        px: 0,
        py: 0,
        scale: 1,
        el,
      });
    }

    return {
      ...cfg,
      guidePath,
      telemetryArc,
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
    const lineEl = svgElNode("line", { "stroke-width": "1.2", "stroke-linecap": "round", opacity: "0" });
    const headEl = svgElNode("circle", { r: "2.8", fill: "#ffffff", opacity: "0" });
    bridgesGroup.appendChild(lineEl);
    bridgesGroup.appendChild(headEl);
    bridges.push({
      active: false,
      progress: 0,
      speed: 0.04,
      inbound: false,
      nodeRef: null,
      ringIdx: 0,
      particleIdx: 0,
      lineEl,
      headEl,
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
    const circle = svgElNode("circle", { cx: 0, cy: 0, r: 10, fill: "none", "stroke-width": "2.2", opacity: "0.95" });
    pingsGroup.appendChild(circle);
    waves.push({ r: 10, maxR: 380, alpha: 0.95, el: circle });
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
  const voiceWaves = voiceWaveConfigs.map((cfg) => {
    const el = svgElNode("path", {
      fill: "none",
      "stroke-width": cfg.baseWidth,
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
      opacity: "0.22",
    });
    voiceWavesGroup.appendChild(el);
    return {
      ...cfg,
      el,
      smoothedRadii: new Float32Array(VW_POINTS).fill(VW_BASE_RADIUS + cfg.radiusOffset),
      ptsX: new Float32Array(VW_POINTS),
      ptsY: new Float32Array(VW_POINTS),
    };
  });
  let speakFactor = 0;

  function updateVoiceWaves(audioWave, primaryColor, secondaryColor) {
    const t = sim.time;
    const targetSpeak = sim.state === "communicating" ? 1 : sim.state === "listening" ? 0.28 : 0;
    speakFactor = lerp(speakFactor, targetSpeak, 0.08);

    const cadence = Math.max(
      0,
      Math.sin(t * 6.4) * 0.45 + Math.sin(t * 13.7 + 1.2) * 0.35 + Math.cos(t * 3.1) * 0.25 + 0.15
    );
    const voiceEnergy = (0.32 + cadence * 0.98) * (0.45 + audioWave * 0.95);
    const rBase = VW_BASE_RADIUS * sim.cur.contraction;
    const offlineDim = sim.state === "offline" ? 0.25 : 1.0;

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

        const idleDisp = sim.state === "offline" ? 0 : Math.sin(a * h1 + t * 1.4 + wave.phaseOffset) * 1.8;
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
      let d = `M ${startMx.toFixed(1)} ${startMy.toFixed(1)}`;
      for (let i = 0; i < VW_POINTS; i++) {
        const nextIdx = (i + 1) % VW_POINTS;
        const mx = (wave.ptsX[i] + wave.ptsX[nextIdx]) * 0.5;
        const my = (wave.ptsY[i] + wave.ptsY[nextIdx]) * 0.5;
        d += ` Q ${wave.ptsX[i].toFixed(1)} ${wave.ptsY[i].toFixed(1)} ${mx.toFixed(1)} ${my.toFixed(1)}`;
      }
      d += " Z";
      wave.el.setAttribute("d", d);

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

      wave.el.setAttribute("stroke", strokeColor);
      wave.el.setAttribute("stroke-width", (wave.baseWidth + speakFactor * voiceEnergy * 0.75).toFixed(2));
      wave.el.setAttribute("opacity", lerp(baseOpacity, speakOpacity, speakFactor).toFixed(2));
    }
  }

  function targetColorsFor(stateId) {
    const cfg = ORGANIC_CORE_MODES[stateId] || ORGANIC_CORE_MODES.idle;
    const themePrim = readThemeHex("--accent-hex", "#00f0ff");
    const themeSec = readThemeHex("--secondary-hex", "#0077ff");
    return {
      primary: cfg.primary || themePrim,
      secondary: cfg.secondary || themeSec,
      cfg,
    };
  }

  let rafId = null;
  let destroyed = false;
  let frameTick = 0;

  function isReduced() {
    return (
      document.documentElement.getAttribute("data-reduced-motion") === "on" ||
      document.documentElement.getAttribute("data-anim-level") === "off" ||
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    );
  }

  function stepFrame(now) {
    if (destroyed) return;
    const dt = Math.min(0.05, Math.max(0.008, (now - sim.lastTime) / 1000));
    sim.lastTime = now;
    sim.time += dt;
    frameTick += 1;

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

    if (gradCore2) gradCore2.setAttribute("stop-color", primaryColor);
    if (gradCore3) gradCore3.setAttribute("stop-color", secondaryColor);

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
    const audioWave = Math.max(0, rawWave) * sim.cur.audioAmp;

    const coreR = (8.5 + Math.sin(sim.time * 2.5) * 1.2 + audioWave * 9.5) * sim.cur.contraction;
    if (singCore) singCore.setAttribute("r", coreR.toFixed(2));
    if (singHalo) singHalo.setAttribute("r", (coreR * 15.5).toFixed(1));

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

      const rFinal = (n.baseRadius + n.energy * 3.2 + (n.isHub ? audioWave * 2.2 : 0)) * n.scale;
      n.el.setAttribute("cx", n.px.toFixed(1));
      n.el.setAttribute("cy", n.py.toFixed(1));
      n.el.setAttribute("r", Math.max(1.1, rFinal).toFixed(2));
      n.el.setAttribute("fill", n.energy > 0.45 ? "#ffffff" : n.isHub || n.isPeripheral ? primaryColor : secondaryColor);
      n.el.setAttribute("opacity", Math.min(1, n.scale * (sim.state === "offline" ? 0.45 : 0.92)).toFixed(2));

      if (n.haloEl) {
        n.haloEl.setAttribute("cx", n.px.toFixed(1));
        n.haloEl.setAttribute("cy", n.py.toFixed(1));
        n.haloEl.setAttribute("r", (rFinal * 2.05).toFixed(1));
        n.haloEl.setAttribute("stroke", primaryColor);
        n.haloEl.setAttribute("opacity", (0.3 * n.scale + n.energy * 0.55).toFixed(2));
      }
    }

    // Update Edges
    for (let i = 0; i < edges.length; i++) {
      const e = edges[i];
      const nA = nodes[e.a];
      const nB = nodes[e.b];
      const avgScale = (nA.scale + nB.scale) * 0.5;
      const glowLevel = Math.max(nA.energy, nB.energy);
      e.el.setAttribute("x1", nA.px.toFixed(1));
      e.el.setAttribute("y1", nA.py.toFixed(1));
      e.el.setAttribute("x2", nB.px.toFixed(1));
      e.el.setAttribute("y2", nB.py.toFixed(1));
      e.el.setAttribute("stroke", glowLevel > 0.25 ? primaryColor : secondaryColor);
      e.el.setAttribute("stroke-opacity", Math.min(0.75, avgScale * 0.22 + glowLevel * 0.5).toFixed(2));
    }

    // Update Pulses
    const activeLimit = cfg.pulseLimit;
    let activeCount = 0;
    for (let i = 0; i < pulses.length; i++) {
      const p = pulses[i];
      if (i >= activeLimit || edges.length === 0) {
        p.el.setAttribute("opacity", "0");
        continue;
      }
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

      const edge = edges[p.edgeIdx];
      const startN = p.reverse ? nodes[edge.b] : nodes[edge.a];
      const endN = p.reverse ? nodes[edge.a] : nodes[edge.b];
      const px = lerp(startN.px, endN.px, p.progress);
      const py = lerp(startN.py, endN.py, p.progress);
      const pScale = lerp(startN.scale, endN.scale, p.progress);
      p.el.setAttribute("cx", px.toFixed(1));
      p.el.setAttribute("cy", py.toFixed(1));
      p.el.setAttribute("r", (2.4 * pScale).toFixed(2));
      p.el.setAttribute("opacity", Math.min(1, pScale * 0.95).toFixed(2));
    }

    // Update 4 Astrolabe Rings
    const ringMult = sim.cur.ringSpeed;
    const align = sim.cur.alignment;

    for (let idx = 0; idx < rings.length; idx++) {
      const ring = rings[idx];
      const waveOffset = audioWave * (14 - idx * 2.2);
      ring.curRadius = ring.radius * contraction + waveOffset;

      const freeTiltX = ring.tiltX + Math.sin(t * 0.55 + idx * 1.2) * 0.28;
      const freeTiltY = ring.tiltY + Math.cos(t * 0.48 + idx * 1.5) * 0.28;
      const alignedTiltX = 0.15 * Math.sin(t * 1.5);
      const alignedTiltY = 0.15 * Math.cos(t * 1.5);

      ring.curTiltX = lerp(freeTiltX, alignedTiltX, align);
      ring.curTiltY = lerp(freeTiltY, alignedTiltY, align);
      ring.curTiltZ = t * 0.18 * (idx % 2 === 0 ? 1 : -1);

      let guideD = "";
      const segs = 60;
      for (let s = 0; s <= segs; s++) {
        const a = (s / segs) * Math.PI * 2;
        const local = rotate3D(Math.cos(a) * ring.curRadius, Math.sin(a) * ring.curRadius, 0, ring.curTiltX, ring.curTiltY, ring.curTiltZ);
        const proj = project(local.x, local.y, local.z);
        guideD += (s === 0 ? "M " : " L ") + `${proj.x.toFixed(1)} ${proj.y.toFixed(1)}`;
      }
      ring.guidePath.setAttribute("d", guideD);
      ring.guidePath.setAttribute("stroke", idx % 2 === 0 ? primaryColor : secondaryColor);

      let arcD = "";
      const arcStart = t * ring.speed * ringMult * 0.8 + idx;
      const arcSpan = 0.75 + align * 0.6;
      const arcSteps = 14;
      for (let s = 0; s <= arcSteps; s++) {
        const a = arcStart + (s / arcSteps) * arcSpan;
        const local = rotate3D(Math.cos(a) * ring.curRadius, Math.sin(a) * ring.curRadius, 0, ring.curTiltX, ring.curTiltY, ring.curTiltZ);
        const proj = project(local.x, local.y, local.z);
        arcD += (s === 0 ? "M " : " L ") + `${proj.x.toFixed(1)} ${proj.y.toFixed(1)}`;
      }
      ring.telemetryArc.setAttribute("d", arcD);
      ring.telemetryArc.setAttribute("stroke", primaryColor);
      ring.telemetryArc.setAttribute("opacity", sim.state === "offline" ? "0.18" : "0.75");

      for (let i = 0; i < ring.particles.length; i++) {
        const p = ring.particles[i];
        const curAngle = p.baseAngle + t * ring.speed * ringMult * 0.45;
        const local = rotate3D(
          Math.cos(curAngle) * ring.curRadius,
          Math.sin(curAngle) * ring.curRadius,
          0,
          ring.curTiltX,
          ring.curTiltY,
          ring.curTiltZ
        );
        p.x = local.x;
        p.y = local.y;
        p.z = local.z;
        const proj = project(local.x, local.y, local.z);
        p.px = proj.x;
        p.py = proj.y;
        p.scale = proj.scale;
        p.charge = Math.max(0, p.charge - 0.032);
        const sizeBoost = p.charge * 2.4 + (p.isMarker ? audioWave * 1.4 : 0);
        const finalR = (ring.pSize * (p.isMarker ? 1.85 : 1.0) + sizeBoost) * proj.scale;
        p.el.setAttribute("cx", proj.x.toFixed(1));
        p.el.setAttribute("cy", proj.y.toFixed(1));
        p.el.setAttribute("r", Math.max(0.75, finalR).toFixed(2));
        p.el.setAttribute("fill", p.charge > 0.35 || p.isMarker ? "#ffffff" : idx % 2 === 0 ? primaryColor : secondaryColor);
        p.el.setAttribute("opacity", Math.min(1, proj.scale * ((sim.state === "offline" ? 0.25 : 0.65) + p.charge * 0.35)).toFixed(2));
      }
    }

    // Inbound bridges in listening state
    if (cfg.inbound && Math.random() < cfg.bridgeSpawnRate) {
      const randNode = peripheralNodes[Math.floor(Math.random() * peripheralNodes.length)];
      if (randNode) spawnBridge(randNode, true);
    }

    // Update Hybrid Bridges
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
        b.lineEl.setAttribute("opacity", "0");
        b.headEl.setAttribute("opacity", "0");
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
      const startX = b.inbound ? targetParticle.px : node.px;
      const startY = b.inbound ? targetParticle.py : node.py;
      const endX = b.inbound ? node.px : targetParticle.px;
      const endY = b.inbound ? node.py : targetParticle.py;
      const tailProg = Math.max(0, b.progress - 0.35);
      const x1 = lerp(startX, endX, tailProg);
      const y1 = lerp(startY, endY, tailProg);
      const x2 = lerp(startX, endX, b.progress);
      const y2 = lerp(startY, endY, b.progress);
      const alpha = Math.sin(b.progress * Math.PI) * 0.9;
      b.lineEl.setAttribute("x1", x1.toFixed(1));
      b.lineEl.setAttribute("y1", y1.toFixed(1));
      b.lineEl.setAttribute("x2", x2.toFixed(1));
      b.lineEl.setAttribute("y2", y2.toFixed(1));
      b.lineEl.setAttribute("stroke", primaryColor);
      b.lineEl.setAttribute("opacity", alpha.toFixed(2));
      b.headEl.setAttribute("cx", x2.toFixed(1));
      b.headEl.setAttribute("cy", y2.toFixed(1));
      b.headEl.setAttribute("r", (2.6 * lerp(node.scale, targetParticle.scale, b.progress)).toFixed(2));
      b.headEl.setAttribute("opacity", alpha.toFixed(2));
    }

    // Update Ping Waves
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
          ring.particles.forEach((p) => {
            p.charge = Math.max(p.charge, 0.95);
          });
        }
      });

      if (w.r >= w.maxR) {
        w.el.remove();
        waves.splice(i, 1);
      } else {
        w.el.setAttribute("r", w.r.toFixed(1));
        w.el.setAttribute("stroke", primaryColor);
        w.el.setAttribute("opacity", (w.alpha * 0.8).toFixed(2));
        w.el.setAttribute("stroke-width", (2.4 * w.alpha).toFixed(2));
      }
    }

    // 5. Ondas Sonoras Radiais ao redor do Núcleo Cerebral
    updateVoiceWaves(audioWave, primaryColor, secondaryColor);

    if (options.onTelemetry && frameTick % 6 === 0) {
      const synapses = Math.min(48, activeCount + activeBridges);
      const alignPct = Math.min(99.9, 32 + sim.cur.alignment * 67.8 + Math.sin(sim.time * 2) * 1.4).toFixed(1);
      const freqVal = sim.state === "offline" ? "0.0" : (cfg.baseFreq + audioWave * 24.5).toFixed(1);
      options.onTelemetry({ synapses, alignment: alignPct, freq: freqVal });
    }
  }

  function loop(now) {
    if (destroyed) return;
    stepFrame(now);
    if (!isReduced()) {
      rafId = requestAnimationFrame(loop);
    } else {
      rafId = null;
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

  svgEl.addEventListener("pointerdown", onPointerDown);
  window.addEventListener("pointermove", onPointerMove, { passive: true });
  window.addEventListener("pointerup", onPointerUp, { passive: true });

  rafId = requestAnimationFrame(loop);

  function applyPresetVisibility() {
    const p = sim.preset;
    edgesGroup.setAttribute("opacity", p === "astrolabe" || p === "minimal" ? "0.14" : "1");
    nodesGroup.setAttribute("opacity", p === "minimal" ? "0.28" : "1");
    bridgesGroup.setAttribute("opacity", p === "minimal" ? "0.18" : "1");
    rings.forEach((ring, idx) => {
      const hideRing = (p === "synaptic" && idx >= 2) || (p === "minimal" && idx >= 2);
      const op = hideRing ? "0.08" : "1";
      ring.guidePath.setAttribute("visibility", hideRing ? "hidden" : "visible");
      ring.telemetryArc.setAttribute("visibility", hideRing ? "hidden" : "visible");
      ring.particles.forEach((pt) => pt.el.setAttribute("visibility", hideRing ? "hidden" : "visible"));
      if (!hideRing && op === "1") {
        ring.guidePath.setAttribute("opacity", "0.32");
      }
    });
  }
  applyPresetVisibility();

  return {
    setState(next) {
      if (ORGANIC_CORE_MODES[next]) {
        sim.state = next;
        stepFrame(performance.now());
        if (!rafId && !isReduced()) rafId = requestAnimationFrame(loop);
      }
    },
    setPreset(presetId) {
      sim.preset = presetId || "full";
      applyPresetVisibility();
      stepFrame(performance.now());
    },
    refreshColors() {
      const { primary, secondary } = targetColorsFor(sim.state);
      sim.cur.primaryRgb = hexToRgb(primary);
      sim.cur.secondaryRgb = hexToRgb(secondary);
      stepFrame(performance.now());
      this.syncMotion();
    },
    syncMotion() {
      if (destroyed) return;
      if (isReduced()) {
        if (rafId) {
          cancelAnimationFrame(rafId);
          rafId = null;
        }
        stepFrame(performance.now());
      } else if (!rafId) {
        rafId = requestAnimationFrame(loop);
      }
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
      svgEl.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
    },
  };
}
