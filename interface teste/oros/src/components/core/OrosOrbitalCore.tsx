import React, { useEffect, useId, useRef } from 'react';
import { CognitiveState } from '../../libraries/themes/types';

export interface CoreTelemetry {
  synapses: number;
  alignment: number;
  frequency: number;
}

interface OrosOrbitalCoreProps {
  state: CognitiveState;
  pingSignal?: number;
  externalAudioLevel?: number; // 0..1 from real mic or voice synth
  themePrimary?: string;
  themeSecondary?: string;
  syncIdleToTheme?: boolean;
  mini?: boolean;
  interactive?: boolean;
  onCoreClick?: () => void;
  onTelemetry?: (t: CoreTelemetry) => void;
  className?: string;
}

const SVG_NS = 'http://www.w3.org/2000/svg';

const BASE_STATES: Record<
  CognitiveState,
  {
    primary: string;
    secondary: string;
    ringSpeed: number;
    synapseSpeed: number;
    contraction: number;
    audioAmp: number;
    bridgeSpawnRate: number;
    baseFreq: number;
  }
> = {
  idle: {
    primary: '#00f0ff',
    secondary: '#0077ff',
    ringSpeed: 0.48,
    synapseSpeed: 0.78,
    contraction: 1.0,
    audioAmp: 0.08,
    bridgeSpawnRate: 0.045,
    baseFreq: 14.8,
  },
  listening: {
    primary: '#00ffaa',
    secondary: '#00b894',
    ringSpeed: 0.36,
    synapseSpeed: 0.95,
    contraction: 0.84,
    audioAmp: 0.24,
    bridgeSpawnRate: 0.16,
    baseFreq: 28.4,
  },
  processing: {
    primary: '#ffaa00',
    secondary: '#ff5500',
    ringSpeed: 2.35,
    synapseSpeed: 2.4,
    contraction: 1.06,
    audioAmp: 0.34,
    bridgeSpawnRate: 0.36,
    baseFreq: 96.2,
  },
  speaking: {
    primary: '#b84dff',
    secondary: '#ff2a85',
    ringSpeed: 0.98,
    synapseSpeed: 1.48,
    contraction: 1.03,
    audioAmp: 1.0,
    bridgeSpawnRate: 0.24,
    baseFreq: 52.6,
  },
};

function hexToRgb(hex: string): [number, number, number] {
  const clean = hex.replace('#', '');
  if (clean.length !== 6) return [0, 240, 255];
  const num = parseInt(clean, 16);
  return [(num >> 16) & 255, (num >> 8) & 255, num & 255];
}

function rgbToHex(r: number, g: number, b: number): string {
  return (
    '#' +
    [r, g, b]
      .map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0'))
      .join('')
  );
}

function lerp(a: number, b: number, t: number) {
  return a + (b - a) * t;
}

function svgEl<K extends keyof SVGElementTagNameMap>(
  tag: K,
  attrs: Record<string, string | number> = {}
): SVGElementTagNameMap[K] {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    el.setAttribute(k, String(v));
  }
  return el;
}

function rotate3D(x: number, y: number, z: number, ax: number, ay: number, az = 0) {
  let x1 = x;
  let y1 = y;
  const z1 = z;
  if (az !== 0) {
    const cz = Math.cos(az);
    const sz = Math.sin(az);
    x1 = x * cz - y * sz;
    y1 = x * sz + y * cz;
  }
  const cx = Math.cos(ax);
  const sx = Math.sin(ax);
  const y2 = y1 * cx - z1 * sx;
  const z2 = y1 * sx + z1 * cx;

  const cy = Math.cos(ay);
  const sy = Math.sin(ay);
  const x3 = x1 * cy - z2 * sy;
  const z3 = x1 * sy + z2 * cy;

  return { x: x3, y: y2, z: z3 };
}

export const OrosOrbitalCore: React.FC<OrosOrbitalCoreProps> = ({
  state,
  pingSignal = 0,
  externalAudioLevel = 0,
  themePrimary = '#00f0ff',
  themeSecondary = '#0077ff',
  syncIdleToTheme = true,
  mini = false,
  interactive = true,
  onCoreClick,
  onTelemetry,
  className = '',
}) => {
  const uid = useId().replace(/:/g, '');
  const svgRef = useRef<SVGSVGElement | null>(null);
  const propsRef = useRef({
    state,
    externalAudioLevel,
    themePrimary,
    themeSecondary,
    syncIdleToTheme,
    interactive,
    onCoreClick,
    onTelemetry,
  });

  const firePingRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    propsRef.current = {
      state,
      externalAudioLevel,
      themePrimary,
      themeSecondary,
      syncIdleToTheme,
      interactive,
      onCoreClick,
      onTelemetry,
    };
  }, [
    state,
    externalAudioLevel,
    themePrimary,
    themeSecondary,
    syncIdleToTheme,
    interactive,
    onCoreClick,
    onTelemetry,
  ]);

  useEffect(() => {
    if (pingSignal > 0) {
      firePingRef.current?.();
    }
  }, [pingSignal]);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;

    const glowSoftId = `glow-soft-${uid}`;
    const glowIntenseId = `glow-intense-${uid}`;
    const singGradId = `singularity-grad-${uid}`;

    const gradCore2 = svg.querySelector(`#grad-core-2-${uid}`) as SVGStopElement | null;
    const gradCore3 = svg.querySelector(`#grad-core-3-${uid}`) as SVGStopElement | null;
    const singularityCore = svg.querySelector(`#singularity-core-${uid}`) as SVGCircleElement | null;
    const singularityHalo = svg.querySelector(`#singularity-halo-${uid}`) as SVGCircleElement | null;
    const pingWavesGroup = svg.querySelector(`#ping-waves-${uid}`) as SVGGElement | null;
    const guidesGroup = svg.querySelector(`#astrolabe-guides-${uid}`) as SVGGElement | null;
    const edgesGroup = svg.querySelector(`#synaptic-edges-${uid}`) as SVGGElement | null;
    const bridgesGroup = svg.querySelector(`#hybrid-bridges-${uid}`) as SVGGElement | null;
    const particlesGroup = svg.querySelector(`#astrolabe-particles-${uid}`) as SVGGElement | null;
    const nodesGroup = svg.querySelector(`#synaptic-nodes-${uid}`) as SVGGElement | null;
    const pulsesGroup = svg.querySelector(`#synaptic-pulses-${uid}`) as SVGGElement | null;

    if (
      !pingWavesGroup ||
      !guidesGroup ||
      !edgesGroup ||
      !bridgesGroup ||
      !particlesGroup ||
      !nodesGroup ||
      !pulsesGroup
    ) {
      return;
    }

    // Clear previous mounts (StrictMode safety)
    [pingWavesGroup, guidesGroup, edgesGroup, bridgesGroup, particlesGroup, nodesGroup, pulsesGroup].forEach(
      (g) => {
        while (g.firstChild) g.removeChild(g.firstChild);
      }
    );

    const sim = {
      time: 0,
      lastTime: performance.now(),
      frame: 0,
      cur: {
        ringSpeed: 0.48,
        synapseSpeed: 0.78,
        contraction: 1.0,
        audioAmp: 0.08,
        alignment: 0.0,
        primaryRgb: hexToRgb(propsRef.current.themePrimary),
        secondaryRgb: hexToRgb(propsRef.current.themeSecondary),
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

    const project = (x: number, y: number, z: number, fov = 720) => {
      const rotated = rotate3D(x, y, z, sim.cam.rotX, sim.cam.rotY, 0);
      const scale = fov / (fov + rotated.z + 320);
      return {
        x: rotated.x * scale,
        y: rotated.y * scale,
        scale: Math.max(0.15, scale),
      };
    };

    // 1. Synaptic Core Nodes
    const NUM_NODES = mini ? 28 : 48;
    const CONNECTION_DIST = mini ? 132 : 112;
    const nodes: Array<{
      id: number;
      bx: number;
      by: number;
      bz: number;
      x: number;
      y: number;
      z: number;
      px: number;
      py: number;
      scale: number;
      phase: number;
      isPeripheral: boolean;
      isHub: boolean;
      baseRadius: number;
      energy: number;
      el: SVGCircleElement;
      haloEl: SVGCircleElement | null;
    }> = [];

    const goldenAngle = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < NUM_NODES; i++) {
      const yNorm = 1 - (i / (NUM_NODES - 1)) * 2;
      const radiusAtY = Math.sqrt(1 - yNorm * yNorm);
      const theta = goldenAngle * i;
      const layerOffset = i % 3 === 0 ? 148 : i % 2 === 0 ? 115 : 82;
      const isPeripheral = layerOffset >= 145;
      const isHub = i % 6 === 0;

      const el = svgEl('circle', {
        r: isHub ? 4.4 : 2.5,
        ...(isHub ? { filter: `url(#${glowSoftId})` } : {}),
      });
      const haloEl = isHub
        ? svgEl('circle', {
            r: 9,
            fill: 'none',
            'stroke-width': '0.8',
            'stroke-dasharray': '2 3',
          })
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
        phase: Math.random() * Math.PI * 2,
        isPeripheral,
        isHub,
        baseRadius: isHub ? 4.4 : isPeripheral ? 3.2 : 2.3,
        energy: 0,
        el,
        haloEl,
      });
    }

    const edges: Array<{ a: number; b: number; el: SVGLineElement }> = [];
    for (let i = 0; i < NUM_NODES; i++) {
      for (let j = i + 1; j < NUM_NODES; j++) {
        const dist = Math.hypot(
          nodes[i].bx - nodes[j].bx,
          nodes[i].by - nodes[j].by,
          nodes[i].bz - nodes[j].bz
        );
        if (dist < CONNECTION_DIST) {
          const line = svgEl('line', {
            'stroke-width': mini ? '1.1' : '0.85',
            'stroke-linecap': 'round',
          });
          edgesGroup.appendChild(line);
          edges.push({ a: i, b: j, el: line });
        }
      }
    }

    const NUM_PULSES = mini ? 14 : 28;
    const pulses = Array.from({ length: NUM_PULSES }, () => {
      const el = svgEl('circle', { r: 2.3, fill: '#ffffff' });
      pulsesGroup.appendChild(el);
      return {
        edgeIdx: Math.floor(Math.random() * Math.max(1, edges.length)),
        progress: Math.random(),
        speed: 0.016 + Math.random() * 0.022,
        reverse: Math.random() > 0.5,
        el,
      };
    });

    // 2. Astrolabe Gyroscopic Rings
    const ringsConfig = mini
      ? [
          { id: 0, radius: 196, count: 32, tiltX: 0.68, tiltY: 0.25, speed: 0.95, pSize: 2.3, dashed: true },
          { id: 1, radius: 248, count: 44, tiltX: -0.52, tiltY: 0.72, speed: -0.72, pSize: 2.1, dashed: false },
          { id: 2, radius: 302, count: 52, tiltX: 0.85, tiltY: -0.45, speed: 0.52, pSize: 2.0, dashed: true },
        ]
      : [
          { id: 0, radius: 192, count: 64, tiltX: 0.68, tiltY: 0.25, speed: 0.95, pSize: 1.85, dashed: true },
          { id: 1, radius: 235, count: 84, tiltX: -0.52, tiltY: 0.72, speed: -0.72, pSize: 1.75, dashed: false },
          { id: 2, radius: 280, count: 104, tiltX: 0.85, tiltY: -0.45, speed: 0.52, pSize: 1.65, dashed: true },
          { id: 3, radius: 325, count: 124, tiltX: -0.28, tiltY: -0.65, speed: -0.36, pSize: 1.5, dashed: false },
        ];

    const rings = ringsConfig.map((cfg) => {
      const guidePath = svgEl('path', {
        fill: 'none',
        'stroke-width': mini ? '0.9' : '0.65',
        'stroke-dasharray': cfg.dashed ? '3 7' : 'none',
        opacity: '0.35',
      });
      guidesGroup.appendChild(guidePath);

      const telemetryArc = svgEl('path', {
        fill: 'none',
        'stroke-width': mini ? '2.8' : '2.2',
        'stroke-linecap': 'round',
        filter: `url(#${glowSoftId})`,
        opacity: '0.8',
      });
      guidesGroup.appendChild(telemetryArc);

      const particles = Array.from({ length: cfg.count }, (_, i) => {
        const isMarker = i % 16 === 0;
        const el = svgEl('circle', {
          r: isMarker ? cfg.pSize * 1.9 : cfg.pSize,
          ...(isMarker ? { filter: `url(#${glowSoftId})` } : {}),
        });
        particlesGroup.appendChild(el);
        return {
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
        };
      });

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

    // 3. Synaptic-Orbital Hybrid Bridges
    const MAX_BRIDGES = mini ? 10 : 18;
    const bridges = Array.from({ length: MAX_BRIDGES }, () => {
      const lineEl = svgEl('line', {
        'stroke-width': mini ? '1.6' : '1.2',
        'stroke-linecap': 'round',
        opacity: '0',
      });
      const headEl = svgEl('circle', { r: '2.8', fill: '#ffffff', opacity: '0' });
      bridgesGroup.appendChild(lineEl);
      bridgesGroup.appendChild(headEl);
      return {
        active: false,
        progress: 0,
        speed: 0.04,
        inbound: false,
        nodeRef: nodes[0],
        ringIdx: 0,
        particleIdx: 0,
        lineEl,
        headEl,
      };
    });

    const spawnBridge = (node: (typeof nodes)[number], inbound = false) => {
      const slot = bridges.find((b) => !b.active);
      if (!slot) return;
      const targetRingIdx = inbound
        ? Math.floor(Math.random() * rings.length)
        : Math.floor(Math.random() * Math.min(3, rings.length));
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
    };

    // 4. Interactive Ping Waves
    const waves: Array<{ r: number; maxR: number; alpha: number; el: SVGCircleElement }> = [];
    const peripheralNodes = nodes.filter((n) => n.isPeripheral);

    const firePing = () => {
      const circle = svgEl('circle', {
        cx: 0,
        cy: 0,
        r: 10,
        fill: 'none',
        'stroke-width': '2.4',
        opacity: '0.95',
      });
      pingWavesGroup.appendChild(circle);
      waves.push({ r: 10, maxR: 380, alpha: 0.95, el: circle });
      for (let i = 0; i < (mini ? 3 : 6); i++) {
        const randNode = peripheralNodes[Math.floor(Math.random() * peripheralNodes.length)];
        if (randNode) spawnBridge(randNode, false);
      }
    };
    firePingRef.current = firePing;

    // Pointer Interaction (3D Drag Rotation + Click Ping)
    const onPointerDown = (e: PointerEvent) => {
      if (!propsRef.current.interactive) return;
      sim.cam.isDragging = true;
      sim.cam.lastX = e.clientX;
      sim.cam.lastY = e.clientY;
      sim.cam.dragDistance = 0;
    };

    const onPointerMove = (e: PointerEvent) => {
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
    };

    const onPointerUp = () => {
      if (sim.cam.isDragging && sim.cam.dragDistance < 6) {
        firePing();
        propsRef.current.onCoreClick?.();
      }
      sim.cam.isDragging = false;
    };

    svg.addEventListener('pointerdown', onPointerDown);
    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);

    let rafId = 0;

    const animate = (now: number) => {
      const dt = Math.min(0.05, (now - sim.lastTime) / 1000);
      sim.lastTime = now;
      sim.time += dt;
      sim.frame++;

      const pState = propsRef.current;
      const targetCfg = BASE_STATES[pState.state];

      const targetPrimHex =
        pState.state === 'idle' && pState.syncIdleToTheme ? pState.themePrimary : targetCfg.primary;
      const targetSecHex =
        pState.state === 'idle' && pState.syncIdleToTheme ? pState.themeSecondary : targetCfg.secondary;

      const targetPrimRgb = hexToRgb(targetPrimHex);
      const targetSecRgb = hexToRgb(targetSecHex);

      sim.cur.ringSpeed = lerp(sim.cur.ringSpeed, targetCfg.ringSpeed, 0.055);
      sim.cur.synapseSpeed = lerp(sim.cur.synapseSpeed, targetCfg.synapseSpeed, 0.06);
      sim.cur.contraction = lerp(sim.cur.contraction, targetCfg.contraction, 0.06);
      sim.cur.audioAmp = lerp(sim.cur.audioAmp, targetCfg.audioAmp, 0.08);
      sim.cur.alignment = lerp(sim.cur.alignment, pState.state === 'processing' ? 0.85 : 0.0, 0.045);

      for (let c = 0; c < 3; c++) {
        sim.cur.primaryRgb[c] = lerp(sim.cur.primaryRgb[c], targetPrimRgb[c], 0.075);
        sim.cur.secondaryRgb[c] = lerp(sim.cur.secondaryRgb[c], targetSecRgb[c], 0.075);
      }

      const primaryColor = rgbToHex(...sim.cur.primaryRgb);
      const secondaryColor = rgbToHex(...sim.cur.secondaryRgb);

      gradCore2?.setAttribute('stop-color', primaryColor);
      gradCore3?.setAttribute('stop-color', secondaryColor);

      if (!sim.cam.isDragging) {
        sim.cam.rotY += sim.cam.velY;
        sim.cam.rotX += sim.cam.velX;
        sim.cam.velY = lerp(sim.cam.velY, 0.0024 * sim.cur.ringSpeed, 0.04);
        sim.cam.velX = lerp(sim.cam.velX, 0, 0.06);
      }

      // Procedural voice + optional live mic amplitude
      const rawWave =
        Math.sin(sim.time * 8.2) * 0.45 +
        Math.sin(sim.time * 15.4) * 0.35 +
        Math.cos(sim.time * 4.1) * 0.2;
      const audioWave = Math.min(
        1.25,
        Math.max(0, rawWave) * sim.cur.audioAmp + pState.externalAudioLevel * 0.95
      );

      // Singularity Core Pulse
      const coreR = (8.5 + Math.sin(sim.time * 2.5) * 1.2 + audioWave * 9.5) * sim.cur.contraction;
      singularityCore?.setAttribute('r', coreR.toFixed(2));
      singularityHalo?.setAttribute('r', (coreR * 15.5).toFixed(1));

      // Update Synaptic Nodes
      for (let i = 0; i < NUM_NODES; i++) {
        const n = nodes[i];
        const osc = Math.sin(sim.time * 1.6 + n.phase) * 5.5;
        const voiceExpand = 1 + audioWave * (n.isPeripheral ? 0.18 : 0.11);

        n.x = n.bx * sim.cur.contraction * voiceExpand + Math.cos(sim.time * 1.1 + n.phase) * 3.5;
        n.y = n.by * sim.cur.contraction * voiceExpand + osc;
        n.z = n.bz * sim.cur.contraction * voiceExpand;

        const proj = project(n.x, n.y, n.z);
        n.px = proj.x;
        n.py = proj.y;
        n.scale = proj.scale;
        n.energy = Math.max(0, n.energy - 0.028);

        const rFinal = (n.baseRadius + n.energy * 3.2 + (n.isHub ? audioWave * 2.2 : 0)) * n.scale;
        n.el.setAttribute('cx', n.px.toFixed(1));
        n.el.setAttribute('cy', n.py.toFixed(1));
        n.el.setAttribute('r', Math.max(1.1, rFinal).toFixed(2));
        n.el.setAttribute(
          'fill',
          n.energy > 0.45 ? '#ffffff' : n.isHub || n.isPeripheral ? primaryColor : secondaryColor
        );
        n.el.setAttribute('opacity', Math.min(1, n.scale * 0.92).toFixed(2));

        if (n.haloEl) {
          n.haloEl.setAttribute('cx', n.px.toFixed(1));
          n.haloEl.setAttribute('cy', n.py.toFixed(1));
          n.haloEl.setAttribute('r', (rFinal * 2.05).toFixed(1));
          n.haloEl.setAttribute('stroke', primaryColor);
          n.haloEl.setAttribute('opacity', (0.3 * n.scale + n.energy * 0.55).toFixed(2));
        }
      }

      // Update Edges
      for (let i = 0; i < edges.length; i++) {
        const e = edges[i];
        const nA = nodes[e.a];
        const nB = nodes[e.b];
        const avgScale = (nA.scale + nB.scale) * 0.5;
        const glowLevel = Math.max(nA.energy, nB.energy);
        e.el.setAttribute('x1', nA.px.toFixed(1));
        e.el.setAttribute('y1', nA.py.toFixed(1));
        e.el.setAttribute('x2', nB.px.toFixed(1));
        e.el.setAttribute('y2', nB.py.toFixed(1));
        e.el.setAttribute('stroke', glowLevel > 0.25 ? primaryColor : secondaryColor);
        e.el.setAttribute('stroke-opacity', Math.min(0.75, avgScale * 0.22 + glowLevel * 0.5).toFixed(2));
      }

      // Update Synaptic Pulses
      const activeLimit =
        pState.state === 'processing'
          ? pulses.length
          : pState.state === 'idle'
            ? Math.ceil(pulses.length * 0.45)
            : Math.ceil(pulses.length * 0.75);
      let activeCount = 0;

      for (let i = 0; i < pulses.length; i++) {
        const p = pulses[i];
        if (i >= activeLimit || edges.length === 0) {
          p.el.setAttribute('opacity', '0');
          continue;
        }
        activeCount++;
        p.progress += p.speed * sim.cur.synapseSpeed;
        if (p.progress >= 1) {
          p.progress = 0;
          const finishedEdge = edges[p.edgeIdx];
          const arrivedIdx = p.reverse ? finishedEdge.a : finishedEdge.b;
          const arrivedNode = nodes[arrivedIdx];
          arrivedNode.energy = 1.0;

          if (arrivedNode.isPeripheral && Math.random() < targetCfg.bridgeSpawnRate * 2.2) {
            spawnBridge(arrivedNode, false);
          }

          const nextEdges: number[] = [];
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
        p.el.setAttribute('cx', px.toFixed(1));
        p.el.setAttribute('cy', py.toFixed(1));
        p.el.setAttribute('r', (2.4 * pScale).toFixed(2));
        p.el.setAttribute('opacity', Math.min(1, pScale * 0.95).toFixed(2));
      }

      // Update Astrolabe Rings
      rings.forEach((ring, idx) => {
        const waveOffset = audioWave * (14 - idx * 2.2);
        ring.curRadius = ring.radius * sim.cur.contraction + waveOffset;

        const freeTiltX = ring.tiltX + Math.sin(sim.time * 0.55 + idx * 1.2) * 0.28;
        const freeTiltY = ring.tiltY + Math.cos(sim.time * 0.48 + idx * 1.5) * 0.28;
        const alignedTiltX = 0.15 * Math.sin(sim.time * 1.5);
        const alignedTiltY = 0.15 * Math.cos(sim.time * 1.5);

        ring.curTiltX = lerp(freeTiltX, alignedTiltX, sim.cur.alignment);
        ring.curTiltY = lerp(freeTiltY, alignedTiltY, sim.cur.alignment);
        ring.curTiltZ = sim.time * 0.18 * (idx % 2 === 0 ? 1 : -1);

        let guideD = '';
        const segs = mini ? 36 : 56;
        for (let s = 0; s <= segs; s++) {
          const a = (s / segs) * Math.PI * 2;
          const local = rotate3D(
            Math.cos(a) * ring.curRadius,
            Math.sin(a) * ring.curRadius,
            0,
            ring.curTiltX,
            ring.curTiltY,
            ring.curTiltZ
          );
          const proj = project(local.x, local.y, local.z);
          guideD += (s === 0 ? 'M ' : ' L ') + `${proj.x.toFixed(1)} ${proj.y.toFixed(1)}`;
        }
        ring.guidePath.setAttribute('d', guideD);
        ring.guidePath.setAttribute('stroke', idx % 2 === 0 ? primaryColor : secondaryColor);

        let arcD = '';
        const arcStart = sim.time * ring.speed * sim.cur.ringSpeed * 0.8 + idx;
        const arcSpan = 0.75 + sim.cur.alignment * 0.6;
        const arcSteps = 12;
        for (let s = 0; s <= arcSteps; s++) {
          const a = arcStart + (s / arcSteps) * arcSpan;
          const local = rotate3D(
            Math.cos(a) * ring.curRadius,
            Math.sin(a) * ring.curRadius,
            0,
            ring.curTiltX,
            ring.curTiltY,
            ring.curTiltZ
          );
          const proj = project(local.x, local.y, local.z);
          arcD += (s === 0 ? 'M ' : ' L ') + `${proj.x.toFixed(1)} ${proj.y.toFixed(1)}`;
        }
        ring.telemetryArc.setAttribute('d', arcD);
        ring.telemetryArc.setAttribute('stroke', primaryColor);

        for (let i = 0; i < ring.particles.length; i++) {
          const p = ring.particles[i];
          const curAngle = p.baseAngle + sim.time * ring.speed * sim.cur.ringSpeed * 0.45;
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
          p.el.setAttribute('cx', proj.x.toFixed(1));
          p.el.setAttribute('cy', proj.y.toFixed(1));
          p.el.setAttribute('r', Math.max(0.75, finalR).toFixed(2));
          p.el.setAttribute(
            'fill',
            p.charge > 0.35 || p.isMarker ? '#ffffff' : idx % 2 === 0 ? primaryColor : secondaryColor
          );
          p.el.setAttribute('opacity', Math.min(1, proj.scale * (0.65 + p.charge * 0.35)).toFixed(2));
        }
      });

      // Inbound bridges when listening
      if (pState.state === 'listening' && Math.random() < targetCfg.bridgeSpawnRate) {
        const randNode = peripheralNodes[Math.floor(Math.random() * peripheralNodes.length)];
        if (randNode) spawnBridge(randNode, true);
      }

      // Update Hybrid Bridges
      let activeBridges = 0;
      for (let i = 0; i < bridges.length; i++) {
        const b = bridges[i];
        if (!b.active) continue;
        b.progress += b.speed * sim.cur.synapseSpeed;
        const ring = rings[b.ringIdx];
        const targetParticle = ring.particles[b.particleIdx];
        const node = b.nodeRef;

        if (b.progress >= 1) {
          b.active = false;
          b.lineEl.setAttribute('opacity', '0');
          b.headEl.setAttribute('opacity', '0');
          if (b.inbound) {
            node.energy = 1.0;
          } else {
            for (let k = 0; k < ring.particles.length; k++) {
              const rp = ring.particles[k];
              const d = Math.hypot(rp.x - targetParticle.x, rp.y - targetParticle.y, rp.z - targetParticle.z);
              if (d < 75) rp.charge = Math.max(rp.charge, (1 - d / 75) * 1.2);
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

        b.lineEl.setAttribute('x1', x1.toFixed(1));
        b.lineEl.setAttribute('y1', y1.toFixed(1));
        b.lineEl.setAttribute('x2', x2.toFixed(1));
        b.lineEl.setAttribute('y2', y2.toFixed(1));
        b.lineEl.setAttribute('stroke', primaryColor);
        b.lineEl.setAttribute('opacity', alpha.toFixed(2));
        b.headEl.setAttribute('cx', x2.toFixed(1));
        b.headEl.setAttribute('cy', y2.toFixed(1));
        b.headEl.setAttribute('r', (2.6 * lerp(node.scale, targetParticle.scale, b.progress)).toFixed(2));
        b.headEl.setAttribute('opacity', alpha.toFixed(2));
      }

      // Update Ping Waves
      for (let i = waves.length - 1; i >= 0; i--) {
        const w = waves[i];
        w.r += 7.5;
        w.alpha = Math.max(0, 1 - w.r / w.maxR);

        for (let k = 0; k < nodes.length; k++) {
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
          pingWavesGroup.removeChild(w.el);
          waves.splice(i, 1);
        } else {
          w.el.setAttribute('r', w.r.toFixed(1));
          w.el.setAttribute('stroke', primaryColor);
          w.el.setAttribute('opacity', (w.alpha * 0.8).toFixed(2));
          w.el.setAttribute('stroke-width', (2.4 * w.alpha).toFixed(2));
        }
      }

      // Report telemetry every 8 frames (~7.5 Hz)
      if (pState.onTelemetry && sim.frame % 8 === 0) {
        pState.onTelemetry({
          synapses: Math.min(48, activeCount + activeBridges),
          alignment: Math.min(99.9, Number((32 + sim.cur.alignment * 67.8 + Math.sin(sim.time * 2) * 1.4).toFixed(1))),
          frequency: Number((targetCfg.baseFreq + audioWave * 24.5).toFixed(1)),
        });
      }

      rafId = requestAnimationFrame(animate);
    };

    rafId = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(rafId);
      svg.removeEventListener('pointerdown', onPointerDown);
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', onPointerUp);
    };
  }, [mini, uid]);

  const glowSoftId = `glow-soft-${uid}`;
  const glowIntenseId = `glow-intense-${uid}`;
  const singGradId = `singularity-grad-${uid}`;

  return (
    <svg
      ref={svgRef}
      viewBox={mini ? '-370 -370 740 740' : '-470 -470 940 940'}
      preserveAspectRatio="xMidYMid meet"
      className={`w-full h-full block select-none ${interactive ? 'cursor-grab active:cursor-grabbing' : ''} ${className}`}
      style={{ touchAction: 'none' }}
    >
      <defs>
        <filter id={glowSoftId} x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur stdDeviation="3.5" result="blur1" />
          <feMerge>
            <feMergeNode in="blur1" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
        <filter id={glowIntenseId} x="-70%" y="-70%" width="240%" height="240%">
          <feGaussianBlur stdDeviation="4" result="blur1" />
          <feGaussianBlur stdDeviation="13" result="blur2" />
          <feMerge>
            <feMergeNode in="blur2" />
            <feMergeNode in="blur1" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
        <radialGradient id={singGradId} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.95" />
          <stop id={`grad-core-2-${uid}`} offset="26%" stopColor={themePrimary} stopOpacity="0.55" />
          <stop id={`grad-core-3-${uid}`} offset="65%" stopColor={themeSecondary} stopOpacity="0.14" />
          <stop offset="100%" stopColor="#030508" stopOpacity="0" />
        </radialGradient>
      </defs>

      {!mini && (
        <g opacity="0.17" stroke="#94a3b8" fill="none">
          <circle cx="0" cy="0" r="340" strokeWidth="0.65" strokeDasharray="2 10" />
          <circle cx="0" cy="0" r="415" strokeWidth="0.5" strokeDasharray="1 18" />
          <line x1="-448" y1="0" x2="-418" y2="0" strokeWidth="0.85" />
          <line x1="418" y1="0" x2="448" y2="0" strokeWidth="0.85" />
          <line x1="0" y1="-448" x2="0" y2="-418" strokeWidth="0.85" />
          <line x1="0" y1="418" x2="0" y2="448" strokeWidth="0.85" />
        </g>
      )}

      <g>
        <circle id={`singularity-halo-${uid}`} cx="0" cy="0" r="145" fill={`url(#${singGradId})`} />
        <g id={`ping-waves-${uid}`} filter={`url(#${glowIntenseId})`} />
        <circle
          id={`singularity-core-${uid}`}
          cx="0"
          cy="0"
          r="9"
          fill="#ffffff"
          filter={`url(#${glowIntenseId})`}
        />
      </g>

      <g id={`astrolabe-guides-${uid}`} />
      <g id={`synaptic-edges-${uid}`} />
      <g id={`hybrid-bridges-${uid}`} filter={`url(#${glowIntenseId})`} />
      <g id={`astrolabe-particles-${uid}`} />
      <g id={`synaptic-nodes-${uid}`} />
      <g id={`synaptic-pulses-${uid}`} filter={`url(#${glowIntenseId})`} />
    </svg>
  );
};
