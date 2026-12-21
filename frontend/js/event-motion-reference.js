// Motion functions extracted from approved OROS_DESIGN_SPEC HTML.
export function mountOrosLoader(canvas, options = {}) {
            if (!canvas) {
                return {
                    setProgress() {},
                    setMode() {},
                    replay() {},
                    refreshColors() {},
                    ping() {},
                    destroy() {}
                };
            }

            const ctx = canvas.getContext('2d');
            if (!ctx) return { destroy() {} };

            // Utilitários matemáticos
            const clamp = (v, min, max) => Math.max(min, Math.min(max, v));
            const lerp = (a, b, t) => a + (b - a) * t;
            const easeOutCubic = (t) => 1 - Math.pow(1 - clamp(t, 0, 1), 3);
            const easeInOutQuart = (t) => {
                const x = clamp(t, 0, 1);
                return x < 0.5 ? 8 * x * x * x * x : 1 - Math.pow(-2 * x + 2, 4) / 2;
            };
            const easeOutExpo = (t) => (t >= 1 ? 1 : 1 - Math.pow(2, -10 * clamp(t, 0, 1)));

            // Leitura fiel das variáveis CSS --accent-hex e --secondary-hex do O.R.O.S.
            function themeRgb(name, fallback) {
                const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
                const match = /^#([0-9a-f]{6})$/i.exec(value);
                const hex = match ? match[1] : fallback;
                return [0, 2, 4].map((offset) => parseInt(hex.slice(offset, offset + 2), 16));
            }

            let targetAccent = themeRgb('--accent-hex', '38bdf8');
            let targetSecondary = themeRgb('--secondary-hex', '8b5cf6');
            let curAccent = targetAccent.slice();
            let curSecondary = targetSecondary.slice();

            const rgba = (rgb, alpha) =>
                `rgba(${Math.round(rgb[0])},${Math.round(rgb[1])},${Math.round(rgb[2])},${clamp(alpha, 0, 1).toFixed(3)})`;

            // Os 16 filamentos primários originais do núcleo do O.R.O.S.
            const STRANDS = [
                { isLoop: true,  radiusOffset: -4,  freqA: 3, freqB: 2, freqC: 5, speedA: 0.34,  speedB: -0.44, speedC: 0.64,  phaseA: 0.3, phaseB: 2.1, ampA: 18.5, ampB: 10.5, ampC: 3.6, tilt: 0.25, squash: 0.94, width: 0.72, alpha: 1.18 },
                { isLoop: true,  radiusOffset: 6,   freqA: 2, freqB: 4, freqC: 3, speedA: -0.36, speedB: 0.50,  speedC: -0.58, phaseA: 1.8, phaseB: 3.9, ampA: 17.0, ampB: 9.8,  ampC: 3.4, tilt: 1.35, squash: 0.93, width: 0.66, alpha: 0.76 },
                { isLoop: true,  radiusOffset: -11, freqA: 4, freqB: 2, freqC: 5, speedA: 0.30,  speedB: -0.52, speedC: 0.48,  phaseA: 4.1, phaseB: 0.7, ampA: 15.5, ampB: 9.2,  ampC: 3.0, tilt: 2.25, squash: 0.96, width: 0.58, alpha: 0.36 },
                { isLoop: true,  radiusOffset: 12,  freqA: 3, freqB: 5, freqC: 2, speedA: -0.28, speedB: 0.42,  speedC: -0.46, phaseA: 5.2, phaseB: 2.4, ampA: 14.0, ampB: 8.2,  ampC: 2.8, tilt: 0.82, squash: 0.95, width: 0.54, alpha: 0.22 },
                { isLoop: true,  radiusOffset: 0,   freqA: 2, freqB: 3, freqC: 4, speedA: 0.24,  speedB: -0.34, speedC: 0.54,  phaseA: 2.9, phaseB: 5.1, ampA: 19.5, ampB: 8.0,  ampC: 2.6, tilt: 1.90, squash: 0.92, width: 0.52, alpha: 0.50 },
                { isLoop: false, radiusOffset: 3,   freqA: 3, freqB: 5, freqC: 2, speedA: 0.40,  speedB: -0.58, speedC: 0.46,  phaseA: 1.2, phaseB: 4.0, ampA: 16.5, ampB: 8.5,  ampC: 3.4, tilt: 0.55, squash: 0.95, width: 0.70, alpha: 1.02 },
                { isLoop: false, radiusOffset: -7,  freqA: 2, freqB: 4, freqC: 5, speedA: -0.34, speedB: 0.54,  speedC: -0.66, phaseA: 3.3, phaseB: 1.6, ampA: 16.0, ampB: 8.8,  ampC: 3.0, tilt: 1.75, squash: 0.94, width: 0.62, alpha: 0.62 },
                { isLoop: false, radiusOffset: 10,  freqA: 4, freqB: 2, freqC: 3, speedA: 0.44,  speedB: -0.42, speedC: 0.60,  phaseA: 2.6, phaseB: 4.9, ampA: 14.5, ampB: 9.0,  ampC: 2.8, tilt: 2.65, squash: 0.96, width: 0.58, alpha: 0.30 },
                { isLoop: false, radiusOffset: -12, freqA: 3, freqB: 4, freqC: 5, speedA: -0.42, speedB: 0.60,  speedC: -0.50, phaseA: 0.8, phaseB: 2.8, ampA: 13.5, ampB: 7.5,  ampC: 3.0, tilt: 1.10, squash: 0.95, width: 0.54, alpha: 0.18 },
                { isLoop: true,  radiusOffset: -15, freqA: 3, freqB: 4, freqC: 2, speedA: 0.29,  speedB: -0.46, speedC: 0.52,  phaseA: 0.9, phaseB: 3.4, ampA: 15.0, ampB: 8.6,  ampC: 2.9, tilt: 0.42, squash: 0.95, width: 0.56, alpha: 0.44 },
                { isLoop: true,  radiusOffset: 15,  freqA: 2, freqB: 5, freqC: 3, speedA: -0.32, speedB: 0.48,  speedC: -0.56, phaseA: 2.4, phaseB: 5.3, ampA: 16.2, ampB: 8.4,  ampC: 3.1, tilt: 2.05, squash: 0.93, width: 0.52, alpha: 0.28 },
                { isLoop: true,  radiusOffset: -2,  freqA: 4, freqB: 3, freqC: 5, speedA: 0.38,  speedB: -0.40, speedC: 0.62,  phaseA: 4.7, phaseB: 1.2, ampA: 17.8, ampB: 9.4,  ampC: 3.2, tilt: 1.52, squash: 0.94, width: 0.64, alpha: 0.86 },
                { isLoop: true,  radiusOffset: 8,   freqA: 3, freqB: 2, freqC: 4, speedA: -0.26, speedB: 0.38,  speedC: -0.48, phaseA: 5.8, phaseB: 2.9, ampA: 18.2, ampB: 7.8,  ampC: 2.7, tilt: 2.88, squash: 0.92, width: 0.60, alpha: 0.68 },
                { isLoop: true,  radiusOffset: -9,  freqA: 2, freqB: 3, freqC: 5, speedA: 0.42,  speedB: -0.54, speedC: 0.44,  phaseA: 1.5, phaseB: 4.4, ampA: 14.8, ampB: 9.5,  ampC: 2.9, tilt: 0.95, squash: 0.96, width: 0.50, alpha: 0.34 },
                { isLoop: true,  radiusOffset: 13,  freqA: 4, freqB: 5, freqC: 2, speedA: -0.35, speedB: 0.45,  speedC: -0.52, phaseA: 3.8, phaseB: 0.4, ampA: 13.8, ampB: 8.0,  ampC: 2.5, tilt: 1.22, squash: 0.95, width: 0.48, alpha: 0.20 },
                { isLoop: true,  radiusOffset: 1,   freqA: 3, freqB: 4, freqC: 3, speedA: 0.31,  speedB: -0.37, speedC: 0.58,  phaseA: 2.1, phaseB: 3.7, ampA: 16.8, ampB: 9.0,  ampC: 3.3, tilt: 2.48, squash: 0.94, width: 0.68, alpha: 0.94 }
            ];

            // Os 14 filamentos extras determinísticos idênticos ao núcleo original
            (function addExtraStrands() {
                let seed = 7;
                const rnd = () => {
                    seed = (seed * 16807) % 2147483647;
                    return seed / 2147483647;
                };
                for (let i = 0; i < 14; i++) {
                    const dir = rnd() > 0.5 ? 1 : -1;
                    STRANDS.push({
                        isLoop: true,
                        radiusOffset: (rnd() - 0.5) * 32,
                        freqA: 2 + Math.floor(rnd() * 3),
                        freqB: 2 + Math.floor(rnd() * 4),
                        freqC: 2 + Math.floor(rnd() * 4),
                        speedA: dir * (0.24 + rnd() * 0.2),
                        speedB: -dir * (0.34 + rnd() * 0.22),
                        speedC: dir * (0.44 + rnd() * 0.24),
                        phaseA: rnd() * 6.28,
                        phaseB: rnd() * 6.28,
                        ampA: 13 + rnd() * 7,
                        ampB: 7 + rnd() * 3.5,
                        ampC: 2.4 + rnd() * 1.2,
                        tilt: rnd() * 3.14,
                        squash: 0.92 + rnd() * 0.05,
                        width: 0.46 + rnd() * 0.2,
                        alpha: 0.18 + rnd() * 0.5
                    });
                }
            })();

            // Metadados de gênese (quando cada filamento desperta e em que ângulo nasce)
            const STRAND_GENESIS = STRANDS.map((s, idx) => {
                // Os mais brilhantes despertam um pouco antes para guiar o olhar
                const orderFactor = idx / (STRANDS.length - 1);
                return {
                    startP: 0.08 + orderFactor * 0.34,
                    durationP: 0.19 + (idx % 4) * 0.025,
                    birthAngle: (idx * 2.399963) % (Math.PI * 2), // Ângulo áureo para simetria orgânica
                    spinDir: idx % 2 === 0 ? 1 : -1
                };
            });

            // Partículas de convergência (espiralam do vazio cósmico para alimentar o núcleo)
            const INFLOW_PARTICLES = Array.from({ length: 58 }, (_, i) => ({
                angle: (i / 58) * Math.PI * 2 + Math.random() * 0.4,
                dist: 0.25 + Math.random() * 1.45,
                speed: 0.28 + Math.random() * 0.42,
                swirl: (0.85 + Math.random() * 0.9) * (i % 2 === 0 ? 1 : -1),
                size: 0.8 + Math.random() * 1.7,
                phase: Math.random() * Math.PI * 2
            }));

            // Faíscas residentes que correm pelos filamentos já formados
            const SPARKS = Array.from({ length: 76 }, () => ({
                strand: Math.floor(Math.random() * STRANDS.length),
                theta: Math.random() * Math.PI * 2,
                speed: (0.28 + Math.random() * 0.62) * (Math.random() > 0.5 ? 1 : -1),
                size: 0.85 + Math.random() * 1.75,
                phase: Math.random() * 6.28,
                rate: 1.8 + Math.random() * 5.2
            }));

            // Estado da simulação
            const sim = {
                width: 0,
                height: 0,
                dpr: Math.min(window.devicePixelRatio || 1, 2),
                baseRadius: 170,
                scaleFactor: 1,
                time: 0,
                waveTime: 0,
                meshWaveTime: 0,
                lastTime: performance.now(),
                speed: Number(options.speed) || 1,
                mode: options.mode || 'boot', // 'boot' (0 -> 100%) | 'indeterminate' (loop infinito)
                autoAdvance: options.autoAdvance !== false,
                bootClock: 0,
                progress: 0,
                displayProgress: 0,
                ignitionTriggered: false,
                ignitionBurst: 0,
                clickPulse: 0,
                paused: false,
                pointer: { x: 0, y: 0, active: false }
            };

            let rafId = null;
            let destroyed = false;
            let resizeObserver = null;

            function resize() {
                const rect = canvas.getBoundingClientRect();
                sim.width = rect.width || window.innerWidth;
                sim.height = rect.height || window.innerHeight;
                sim.dpr = Math.min(window.devicePixelRatio || 1, 2);
                canvas.width = Math.floor(sim.width * sim.dpr);
                canvas.height = Math.floor(sim.height * sim.dpr);
                ctx.setTransform(sim.dpr, 0, 0, sim.dpr, 0, 0);

                // Mantém proporção agradável tanto em celulares verticais quanto em monitores widescreen
                const minDim = Math.min(sim.width, sim.height);
                sim.baseRadius = clamp(minDim * 0.27, 92, 225);
                sim.scaleFactor = sim.baseRadius / 185;
            }

            /**
             * Curva orgânica de boot: simula sub-rotinas reais com pequenas acelerações
             * e respirações naturais em ~6.4 segundos.
             */
            function evaluateBootTimeline(elapsedSec) {
                const total = 6.4;
                const u = clamp(elapsedSec / total, 0, 1);
                if (u >= 1) return 1;

                // Combinação suave de easing + micro cadência cognitiva
                const base = easeInOutQuart(u);
                const cadence =
                    Math.sin(u * Math.PI * 3) * 0.014 * (1 - u) +
                    Math.sin(u * Math.PI * 7) * 0.004 * (1 - u);
                return clamp(base + cadence, 0, 1);
            }

            /**
             * Calcula um ponto (x, y) de um filamento com suporte a:
             * - Expansão de gênese (do centro para a órbita final)
             * - Estabilização harmônica (turbulência inicial que se acalma)
             * - Atração suave pelo ponteiro (assinatura interativa do O.R.O.S.)
             */
            function sampleStrand(w, theta, cx, cy, wt, radialScale, waveAmp, genesisEased, spinOffset) {
                const ampScale = waveAmp * (1 + sim.clickPulse * 0.26 + (1 - genesisEased) * 0.95);
                const sf = sim.scaleFactor;

                const wA = Math.sin(theta * w.freqA + wt * w.speedA + w.phaseA) * w.ampA * sf;
                const wB = Math.cos(theta * w.freqB + wt * w.speedB + w.phaseB) * w.ampB * sf;
                const wC = Math.sin(theta * w.freqC + wt * w.speedC) * w.ampC * sf * 0.6;

                // Raio desabrocha de 16% até 100% da órbita real conforme o filamento se tece
                const orbitExpand = lerp(0.16, 1.0, genesisEased);
                const r =
                    sim.baseRadius * radialScale * orbitExpand +
                    w.radiusOffset * sf * genesisEased +
                    (wA + wB + wC) * ampScale;

                const angle = theta + spinOffset;
                const cosRel = Math.cos(angle - w.tilt);
                const sinRel = Math.sin(angle - w.tilt);
                const lx = cosRel * r;
                const ly = sinRel * r * w.squash;

                const cosT = Math.cos(w.tilt);
                const sinT = Math.sin(w.tilt);
                let x = cx + (lx * cosT - ly * sinT);
                let y = cy + (lx * sinT + ly * cosT);

                // Influência gravitacional do cursor/toque
                if (sim.pointer.active) {
                    const dx = sim.pointer.x - x;
                    const dy = sim.pointer.y - y;
                    const dist = Math.hypot(dx, dy);
                    const reach = 155 * Math.max(0.75, sf);
                    if (dist < reach) {
                        const pull = (1 - dist / reach) * 13 * Math.max(0.7, sf);
                        x += (dx / (dist || 1)) * pull;
                        y += (dy / (dist || 1)) * pull;
                    }
                }

                return { x, y };
            }

            /**
             * Desenha o halo da singularidade inicial e as guias orbitais de calibração.
             * Desaparece graciosamente quando o núcleo se estabiliza por completo.
             */
            function drawSingularityAndGuides(cx, cy, p, t, isIndeterminate) {
                // Singularidade central mais intensa no início da ignição (0 -> 0.35)
                const singPresence = isIndeterminate
                    ? 0.22 + 0.08 * Math.sin(t * 2.2)
                    : clamp(1 - Math.max(0, p - 0.18) / 0.42, 0.06, 1);

                const corePulse = 1 + Math.sin(t * 4.5) * 0.12 + sim.clickPulse * 0.25;
                const haloRadius = sim.baseRadius * (0.28 + singPresence * 0.34) * corePulse;

                const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, haloRadius);
                g.addColorStop(0, rgba([255, 255, 255], 0.36 * singPresence));
                g.addColorStop(0.18, rgba(curAccent, 0.28 * singPresence));
                g.addColorStop(0.55, rgba(curSecondary, 0.10 * singPresence));
                g.addColorStop(1, rgba(curSecondary, 0));
                ctx.fillStyle = g;
                ctx.beginPath();
                ctx.arc(cx, cy, haloRadius, 0, Math.PI * 2);
                ctx.fill();

                // Anel de calibração interior (marcações angulares ultra-finas)
                const guideAlpha = isIndeterminate
                    ? 0.22
                    : clamp(p * 3.5, 0, 1) * lerp(0.28, 0.12, clamp((p - 0.85) / 0.15, 0, 1));

                if (guideAlpha > 0.01) {
                    const innerR = sim.baseRadius * 0.68;
                    const rot = t * 0.14;

                    // Arco sutil indicando progresso angular sem parecer barra genérica
                    ctx.beginPath();
                    const arcSpan = isIndeterminate ? Math.PI * 0.65 : Math.PI * 2 * easeOutCubic(p);
                    const startAng = isIndeterminate ? t * 1.45 - Math.PI / 2 : -Math.PI / 2;
                    ctx.arc(cx, cy, innerR, startAng, startAng + arcSpan);
                    ctx.strokeStyle = rgba(curAccent, guideAlpha * 0.95);
                    ctx.lineWidth = 0.8;
                    ctx.stroke();

                    // Segundo arco contrarrotativo no modo indeterminado
                    if (isIndeterminate) {
                        ctx.beginPath();
                        ctx.arc(cx, cy, innerR * 0.94, -t * 1.1, -t * 1.1 + Math.PI * 0.45);
                        ctx.strokeStyle = rgba(curSecondary, guideAlpha * 0.8);
                        ctx.lineWidth = 0.7;
                        ctx.stroke();
                    }

                    // 36 micro-marcações de fase ao redor do olho do núcleo
                    const TICKS = 36;
                    ctx.beginPath();
                    for (let i = 0; i < TICKS; i++) {
                        const frac = i / TICKS;
                        const active = isIndeterminate || frac <= p;
                        if (!active) continue;
                        const ang = frac * Math.PI * 2 - Math.PI / 2 + rot * 0.25;
                        const len = i % 3 === 0 ? 5.5 : 2.6;
                        const r0 = innerR - len;
                        const r1 = innerR;
                        ctx.moveTo(cx + Math.cos(ang) * r0, cy + Math.sin(ang) * r0);
                        ctx.lineTo(cx + Math.cos(ang) * r1, cy + Math.sin(ang) * r1);
                    }
                    ctx.strokeStyle = rgba(curAccent, guideAlpha * 0.65);
                    ctx.lineWidth = 0.75;
                    ctx.stroke();
                }
            }

            /**
             * Partículas cósmicas que espiralam para dentro alimentando a construção do núcleo.
             */
            function drawInflowParticles(dt, cx, cy, p, t, isIndeterminate) {
                // Mais forte durante carregamento ativo; suaviza quando o núcleo atinge 100%
                const activity = isIndeterminate
                    ? 0.75
                    : clamp(1.15 - Math.max(0, p - 0.78) / 0.22, 0.08, 1);

                const targetRingNorm = isIndeterminate ? 0.98 : lerp(0.12, 1.0, easeOutCubic(clamp(p * 1.6, 0, 1)));

                for (const pt of INFLOW_PARTICLES) {
                    const prevAngle = pt.angle;
                    const prevDist = pt.dist;

                    const pullSpeed = pt.speed * (0.45 + activity * 1.25);
                    pt.dist -= pullSpeed * dt;
                    pt.angle += pt.swirl * dt * (0.4 + (1.2 / Math.max(0.25, pt.dist)) * 0.45);

                    if (pt.dist < targetRingNorm * 0.82) {
                        pt.dist = 1.45 + Math.random() * 0.95;
                        pt.angle = Math.random() * Math.PI * 2;
                        continue;
                    }

                    const rCur = pt.dist * sim.baseRadius;
                    const rPrev = prevDist * sim.baseRadius;
                    const x = cx + Math.cos(pt.angle) * rCur;
                    const y = cy + Math.sin(pt.angle) * rCur;
                    const px = cx + Math.cos(prevAngle) * rPrev;
                    const py = cy + Math.sin(prevAngle) * rPrev;

                    // Fade nas extremidades distante e próxima
                    const edgeFade = clamp((2.3 - pt.dist) * 0.9, 0, 1) * clamp((pt.dist - targetRingNorm * 0.78) * 3.5, 0, 1);
                    const twinkle = 0.45 + 0.55 * Math.sin(t * 3.6 + pt.phase);
                    const alpha = activity * edgeFade * twinkle * 0.72;

                    if (alpha <= 0.015) continue;

                    // Rastro luminoso sutil
                    ctx.beginPath();
                    ctx.moveTo(px, py);
                    ctx.lineTo(x, y);
                    ctx.strokeStyle = rgba(curAccent, alpha * 0.65);
                    ctx.lineWidth = pt.size * 0.75;
                    ctx.stroke();

                    // Cabeça da partícula
                    const rad = pt.size * 2.8;
                    const g = ctx.createRadialGradient(x, y, 0, x, y, rad);
                    g.addColorStop(0, rgba([255, 255, 255], alpha));
                    g.addColorStop(0.35, rgba(curSecondary, alpha * 0.75));
                    g.addColorStop(1, rgba(curSecondary, 0));
                    ctx.fillStyle = g;
                    ctx.beginPath();
                    ctx.arc(x, y, rad, 0, Math.PI * 2);
                    ctx.fill();
                }
            }

            /**
             * Desenha um filamento parcial ou completo (com ponta tecelã brilhante durante crescimento).
             */
            function drawStrandProgressive(w, pts, drawFraction, t, glowIntensity, isClosed) {
                const total = pts.length;
                const count = isClosed ? total : Math.max(2, Math.floor(total * drawFraction));
                if (count < 2) return;

                const pulse = 0.92 + 0.08 * Math.sin(t * 0.9 + w.phaseA);
                const level = Math.max(0.48, w.alpha) * glowIntensity * pulse * clamp(drawFraction * 2.2, 0, 1);
                const coreLevel = Math.pow(Math.min(1.3, level), 1.45);

                ctx.lineCap = 'round';
                ctx.lineJoin = 'round';
                ctx.beginPath();

                if (isClosed) {
                    const firstMidX = (pts[total - 1].x + pts[0].x) * 0.5;
                    const firstMidY = (pts[total - 1].y + pts[0].y) * 0.5;
                    ctx.moveTo(firstMidX, firstMidY);
                    for (let i = 0; i < total; i++) {
                        const p = pts[i];
                        const next = pts[(i + 1) % total];
                        ctx.quadraticCurveTo(p.x, p.y, (p.x + next.x) * 0.5, (p.y + next.y) * 0.5);
                    }
                    ctx.closePath();
                } else {
                    ctx.moveTo(pts[0].x, pts[0].y);
                    for (let i = 1; i < count - 1; i++) {
                        const p = pts[i];
                        const next = pts[i + 1];
                        ctx.quadraticCurveTo(p.x, p.y, (p.x + next.x) * 0.5, (p.y + next.y) * 0.5);
                    }
                    const tip = pts[count - 1];
                    ctx.lineTo(tip.x, tip.y);
                }

                // Três passagens idênticas à estética do O.R.O.S. (halo violeta, corpo ciano, núcleo ultrafino)
                ctx.strokeStyle = rgba(curSecondary, Math.min(0.34, 0.19 * level));
                ctx.lineWidth = (3.4 + level * 1.2) * w.width;
                ctx.stroke();

                ctx.strokeStyle = rgba(curAccent, Math.min(0.88, 0.64 * level));
                ctx.lineWidth = (1.1 + level * 0.30) * w.width;
                ctx.stroke();

                ctx.strokeStyle = rgba(curAccent, Math.min(1, 0.96 * coreLevel));
                ctx.lineWidth = 0.52 * w.width;
                ctx.stroke();

                // Faísca tecelã brilhante na ponta do filamento enquanto ele ainda está sendo desenhado
                if (!isClosed && drawFraction > 0.03 && drawFraction < 0.985) {
                    const tip = pts[count - 1];
                    const tipGlow = Math.sin(drawFraction * Math.PI);
                    const rad = (5.5 + w.width * 6) * (0.65 + 0.55 * tipGlow);
                    const g = ctx.createRadialGradient(tip.x, tip.y, 0, tip.x, tip.y, rad);
                    g.addColorStop(0, rgba([255, 255, 255], 0.95 * tipGlow));
                    g.addColorStop(0.3, rgba(curAccent, 0.78 * tipGlow));
                    g.addColorStop(1, rgba(curAccent, 0));
                    ctx.fillStyle = g;
                    ctx.beginPath();
                    ctx.arc(tip.x, tip.y, rad, 0, Math.PI * 2);
                    ctx.fill();
                }
            }

            /**
             * Malha quadriculada confinada do O.R.O.S. com cristalização progressiva simétrica!
             * Durante o carregamento, duas frentes de solda sináptica percorrem o anel conectando
             * o filamento mais interno ao mais externo coluna por coluna.
             */
            function drawCrystallizingGridMesh(allPts, cx, cy, t, glowMult, meshReveal, procIntensity, meshWaveTime) {
                if (meshReveal <= 0.005 || allPts.length === 0) return;

                const SAMPLES = allPts[0].length;
                const STEP = 3;
                const COLS = Math.floor(SAMPLES / STEP);
                const SUB_RINGS = [0.2, 0.4, 0.6, 0.8];
                const TWO_PI = Math.PI * 2;

                // Encontra os limites interno e externo dos filamentos em cada coluna radial
                const columns = new Array(COLS);
                for (let c = 0; c < COLS; c++) {
                    const idx = c * STEP;
                    let inner = allPts[0][idx];
                    let outer = allPts[0][idx];
                    let minD2 = Infinity;
                    let maxD2 = -1;

                    for (let s = 0; s < allPts.length; s++) {
                        const p = allPts[s][idx];
                        const dx = p.x - cx;
                        const dy = p.y - cy;
                        const d2 = dx * dx + dy * dy;
                        if (d2 < minD2) { minD2 = d2; inner = p; }
                        if (d2 > maxD2) { maxD2 = d2; outer = p; }
                    }

                    // Distância angular simétrica a partir do topo (-PI/2) para cristalização bilateral
                    const theta = (c / COLS) * TWO_PI;
                    const rel = Math.abs(Math.atan2(Math.sin(theta + Math.PI / 2), Math.cos(theta + Math.PI / 2))) / Math.PI;
                    const colProgress = clamp((meshReveal * 1.18 - rel) / 0.18, 0, 1);

                    columns[c] = { inner, outer, reveal: colProgress, theta };
                }

                const pulse = 0.9 + 0.1 * Math.sin(t * 1.3);
                const alphaBase = Math.min(0.48, 0.31 * glowMult * pulse);

                ctx.lineCap = 'round';
                ctx.lineJoin = 'round';

                // 1) Estrutura cristalizada da malha
                ctx.beginPath();
                for (let c = 0; c < COLS; c++) {
                    const col = columns[c];
                    if (col.reveal <= 0.02) continue;

                    // Haste radial cresce da borda interna para a externa
                    const tipX = lerp(col.inner.x, col.outer.x, easeOutCubic(col.reveal));
                    const tipY = lerp(col.inner.y, col.outer.y, easeOutCubic(col.reveal));
                    ctx.moveTo(col.inner.x, col.inner.y);
                    ctx.lineTo(tipX, tipY);

                    // Conexões concêntricas para a próxima coluna se ambas já tiverem nascido
                    const nextCol = columns[(c + 1) % COLS];
                    if (nextCol.reveal > 0.25 && col.reveal > 0.25) {
                        for (let r = 0; r < SUB_RINGS.length; r++) {
                            const frac = SUB_RINGS[r];
                            if (col.reveal < frac * 0.95) continue;
                            const x1 = lerp(col.inner.x, col.outer.x, frac);
                            const y1 = lerp(col.inner.y, col.outer.y, frac);
                            const x2 = lerp(nextCol.inner.x, nextCol.outer.x, frac);
                            const y2 = lerp(nextCol.inner.y, nextCol.outer.y, frac);
                            ctx.moveTo(x1, y1);
                            ctx.lineTo(x2, y2);
                        }
                    }
                }

                ctx.strokeStyle = rgba(curSecondary, alphaBase * 0.36);
                ctx.lineWidth = 2.2;
                ctx.stroke();

                ctx.strokeStyle = rgba(curAccent, alphaBase);
                ctx.lineWidth = 0.65;
                ctx.stroke();

                // 2) Brilho da frente de solda (colunas recém-cristalizadas) + onda de processamento do O.R.O.S.
                const primaryAngle = ((meshWaveTime % TWO_PI) + TWO_PI) % TWO_PI;
                const secondaryAngle = (primaryAngle + Math.PI) % TWO_PI;

                const waveStrengthAt = (theta, headAngle) => {
                    const behind = ((headAngle - theta) % TWO_PI + TWO_PI) % TWO_PI;
                    const ahead = TWO_PI - behind;
                    if (ahead < 0.30) return Math.pow(1 - ahead / 0.30, 1.8);
                    if (behind < 1.55) return Math.pow(1 - behind / 1.55, 2.1);
                    return 0;
                };

                for (let c = 0; c < COLS; c++) {
                    const col = columns[c];
                    if (col.reveal <= 0.02) continue;

                    // Flash energético no exato instante em que a coluna se cristaliza
                    const weldFlash = col.reveal < 0.98 ? Math.sin(col.reveal * Math.PI) * 0.95 : 0;

                    // Onda dupla de processamento do núcleo original
                    let procWave = 0;
                    if (procIntensity > 0.004) {
                        const w1 = waveStrengthAt(col.theta, primaryAngle);
                        const w2 = waveStrengthAt(col.theta, secondaryAngle) * 0.62;
                        procWave = Math.min(1, Math.max(w1, w2)) * procIntensity * col.reveal;
                    }

                    const energy = Math.min(1, Math.max(weldFlash, procWave));
                    if (energy <= 0.025) continue;

                    const nextCol = columns[(c + 1) % COLS];

                    ctx.beginPath();
                    ctx.moveTo(col.inner.x, col.inner.y);
                    ctx.lineTo(
                        lerp(col.inner.x, col.outer.x, easeOutCubic(col.reveal)),
                        lerp(col.inner.y, col.outer.y, easeOutCubic(col.reveal))
                    );

                    if (nextCol.reveal > 0.25) {
                        for (let r = 0; r < SUB_RINGS.length; r++) {
                            const frac = SUB_RINGS[r];
                            if (col.reveal < frac) continue;
                            const x1 = lerp(col.inner.x, col.outer.x, frac);
                            const y1 = lerp(col.inner.y, col.outer.y, frac);
                            const x2 = lerp(nextCol.inner.x, nextCol.outer.x, frac);
                            const y2 = lerp(nextCol.inner.y, nextCol.outer.y, frac);
                            ctx.moveTo(x1, y1);
                            ctx.lineTo(x2, y2);
                        }
                    }

                    ctx.strokeStyle = rgba(curSecondary, energy * 0.44 * glowMult);
                    ctx.lineWidth = 2.6 + energy * 2.5;
                    ctx.stroke();

                    ctx.strokeStyle = rgba(curAccent, Math.min(1, energy * 1.15 * glowMult));
                    ctx.lineWidth = 1.1 + energy * 1.25;
                    ctx.stroke();
                }
            }

            /**
             * Faíscas luminosas percorrendo os filamentos já formados.
             */
            function drawOrbitalSparks(dt, t, radialScale, waveAmp, procIntensity, p, cx, cy, isIndeterminate) {
                const sparkVisibility = isIndeterminate ? 1 : clamp((p - 0.16) / 0.35, 0, 1);
                if (sparkVisibility <= 0.01) return;

                const boost = 1 + procIntensity * 6.2;

                for (const sp of SPARKS) {
                    const gen = STRAND_GENESIS[sp.strand];
                    const localP = isIndeterminate
                        ? 1
                        : clamp((p - gen.startP) / gen.durationP, 0, 1);
                    if (localP < 0.72) continue;

                    sp.theta = (sp.theta + sp.speed * dt * boost + Math.PI * 2) % (Math.PI * 2);
                    const gEase = easeOutCubic(localP);
                    const point = sampleStrand(
                        STRANDS[sp.strand],
                        sp.theta,
                        cx,
                        cy,
                        sim.waveTime,
                        radialScale,
                        waveAmp,
                        gEase,
                        0
                    );

                    const tw = Math.pow(0.5 + 0.5 * Math.sin(t * sp.rate + sp.phase), 2.2);
                    const a = (0.25 + 0.75 * tw) * sparkVisibility * Math.min(1.3, 1.15 + procIntensity * 0.25);
                    const rad = sp.size * (1 + procIntensity * 0.48) * 3.1;

                    const g = ctx.createRadialGradient(point.x, point.y, 0, point.x, point.y, rad);
                    g.addColorStop(0, rgba([255, 255, 255], a));
                    g.addColorStop(0.28, rgba(curAccent, a * 0.85));
                    g.addColorStop(1, rgba(curAccent, 0));
                    ctx.fillStyle = g;
                    ctx.beginPath();
                    ctx.arc(point.x, point.y, rad, 0, Math.PI * 2);
                    ctx.fill();
                }
            }

            /**
             * Onda de choque harmônica disparada ao atingir 100% (Ignição Completa).
             */
            function drawIgnitionBloom(cx, cy) {
                if (sim.ignitionBurst <= 0.004) return;

                const inv = 1 - sim.ignitionBurst;
                const expand = easeOutExpo(inv);
                const ringR = sim.baseRadius * (0.94 + expand * 0.92);
                const alpha = Math.pow(sim.ignitionBurst, 1.5);

                // Anel expansivo brilhante
                ctx.beginPath();
                ctx.arc(cx, cy, ringR, 0, Math.PI * 2);
                ctx.strokeStyle = rgba(curSecondary, alpha * 0.45);
                ctx.lineWidth = 10 * alpha + 1;
                ctx.stroke();

                ctx.beginPath();
                ctx.arc(cx, cy, ringR, 0, Math.PI * 2);
                ctx.strokeStyle = rgba([255, 255, 255], alpha * 0.85);
                ctx.lineWidth = 1.6;
                ctx.stroke();

                // Clarão radial atmosférico
                const bloomR = sim.baseRadius * (1.25 + expand * 0.85);
                const g = ctx.createRadialGradient(cx, cy, sim.baseRadius * 0.35, cx, cy, bloomR);
                g.addColorStop(0, rgba(curAccent, alpha * 0.26));
                g.addColorStop(0.55, rgba(curSecondary, alpha * 0.14));
                g.addColorStop(1, rgba(curSecondary, 0));
                ctx.fillStyle = g;
                ctx.beginPath();
                ctx.arc(cx, cy, bloomR, 0, Math.PI * 2);
                ctx.fill();
            }

            // Loop principal de animação (60fps contínuo com amortecimento exponencial)
            function animate(now) {
                const dt = Math.min(0.05, Math.max(0, (now - sim.lastTime) / 1000)) * sim.speed;
                sim.lastTime = now;
                sim.time += dt;

                const isIndeterminate = sim.mode === 'indeterminate';

                // Avanço automático da sequência de boot
                if (!isIndeterminate && sim.autoAdvance) {
                    sim.bootClock += dt;
                    sim.progress = evaluateBootTimeline(sim.bootClock);
                }

                // Interpolação suave do progresso visual
                const smoothP = 1 - Math.exp(-8.5 * dt);
                sim.displayProgress = lerp(sim.displayProgress, sim.progress, smoothP);
                const p = isIndeterminate ? 0.78 : sim.displayProgress;

                // Dispara a onda de ignição uma única vez ao concluir 100%
                if (!isIndeterminate && sim.progress >= 0.996 && !sim.ignitionTriggered) {
                    sim.ignitionTriggered = true;
                    sim.ignitionBurst = 1.0;
                    sim.clickPulse = 1.15;
                    options.onIgnition?.();
                }
                if (sim.progress < 0.92) {
                    sim.ignitionTriggered = false;
                }

                // Decaimento suave dos pulsos
                sim.ignitionBurst = Math.max(0, sim.ignitionBurst - dt * 0.78);
                sim.clickPulse = Math.max(0, sim.clickPulse - dt * 1.45);

                // Interpolação suave de cores ao trocar tema
                const kc = 1 - Math.exp(-3.4 * dt);
                for (let i = 0; i < 3; i++) {
                    curAccent[i] = lerp(curAccent[i], targetAccent[i], kc);
                    curSecondary[i] = lerp(curSecondary[i], targetSecondary[i], kc);
                }

                // Dinâmica inspirada nos estados `processing` -> `idle` do O.R.O.S.
                const isCharging = !isIndeterminate && p > 0.84 && p < 0.992;
                const isOnline = !isIndeterminate && p >= 0.992;

                const procIntensity = isIndeterminate
                    ? 0.85 + 0.15 * Math.sin(sim.time * 1.8)
                    : isOnline
                        ? Math.max(0, sim.ignitionBurst * 1.15)
                        : clamp((p - 0.32) / 0.45, 0.15, 1.0);

                const speed = isIndeterminate
                    ? 1.28
                    : lerp(1.48, 0.45, isOnline ? 1 - sim.ignitionBurst : 0);

                const waveAmp = isIndeterminate ? 0.94 : lerp(0.95, 0.78, isOnline ? 1 - sim.ignitionBurst : 0);
                const glowIntensity = isIndeterminate
                    ? 1.35
                    : lerp(1.15, 1.48, procIntensity) + sim.ignitionBurst * 0.35;

                sim.waveTime += dt * speed;
                sim.meshWaveTime += dt * (2.6 + procIntensity * 3.4);

                // Respiração orgânica + compressão sutil antes da ignição aos 96%
                const breath = 1 + Math.sin(sim.time * 1.45) * 0.013;
                const chargePinch = isCharging
                    ? -Math.sin(clamp((p - 0.84) / 0.15, 0, 1) * Math.PI) * 0.065
                    : 0;
                const burstBounce = sim.ignitionBurst * 0.055;
                const radialScale = 0.98 * breath + chargePinch + burstBounce + sim.clickPulse * 0.025;

                const cx = sim.width * 0.5;
                const cy = sim.height * 0.5;

                ctx.clearRect(0, 0, sim.width, sim.height);

                // Quantidade adaptativa de amostras para 60fps fluídos em qualquer tela
                const SAMPLES = sim.width < 520 ? 132 : 180;
                const allFullPts = [];
                let activeStrandsCount = 0;

                ctx.save();
                ctx.globalCompositeOperation = 'lighter';

                // Camada 1: Singularidade e guias orbitais
                drawSingularityAndGuides(cx, cy, p, sim.time, isIndeterminate);

                // Camada 2: Fluxo de partículas cósmicas convergindo para o núcleo
                drawInflowParticles(dt, cx, cy, p, sim.time, isIndeterminate);

                // Camada 3: Amostragem dos 30 filamentos do O.R.O.S.
                const strandRenderQueue = [];
                for (let s = 0; s < STRANDS.length; s++) {
                    const w = STRANDS[s];
                    const gen = STRAND_GENESIS[s];

                    let localP = 1;
                    if (!isIndeterminate) {
                        localP = clamp((p - gen.startP) / gen.durationP, 0, 1);
                    }

                    if (localP <= 0.005) continue;
                    if (localP >= 0.85) activeStrandsCount++;

                    const gEase = easeOutCubic(localP);
                    const isClosed = isIndeterminate || localP >= 0.995;
                    const spinOffset = isClosed ? 0 : (1 - gEase) * 1.35 * gen.spinDir;

                    const pts = new Array(SAMPLES);
                    for (let i = 0; i < SAMPLES; i++) {
                        // Começa a desenhar a partir do ângulo de nascimento único de cada filamento
                        const theta = gen.birthAngle + (i / SAMPLES) * Math.PI * 2;
                        pts[i] = sampleStrand(w, theta, cx, cy, sim.waveTime, radialScale, waveAmp, gEase, spinOffset);
                    }

                    // Para a malha quadriculada, usamos coordenadas alinhadas no mesmo referencial angular (0..2PI)
                    if (isIndeterminate || p > 0.44) {
                        const alignedPts = new Array(SAMPLES);
                        for (let i = 0; i < SAMPLES; i++) {
                            const theta = (i / SAMPLES) * Math.PI * 2;
                            alignedPts[i] = sampleStrand(w, theta, cx, cy, sim.waveTime, radialScale, waveAmp, gEase, 0);
                        }
                        allFullPts.push(alignedPts);
                    }

                    strandRenderQueue.push({ w, pts, drawFraction: gEase, isClosed });
                }

                // Camada 4: Malha quadriculada confinada com cristalização bilateral
                const meshReveal = isIndeterminate
                    ? 1.0
                    : clamp((p - 0.46) / 0.44, 0, 1);

                drawCrystallizingGridMesh(
                    allFullPts,
                    cx,
                    cy,
                    sim.time,
                    glowIntensity,
                    meshReveal,
                    procIntensity,
                    sim.meshWaveTime
                );

                // Camada 5: Os 30 filamentos ultrafinos luminosos
                for (let i = 0; i < strandRenderQueue.length; i++) {
                    const item = strandRenderQueue[i];
                    drawStrandProgressive(
                        item.w,
                        item.pts,
                        item.drawFraction,
                        sim.time,
                        glowIntensity,
                        item.isClosed
                    );
                }

                // Camada 6: Faíscas aceleradas percorrendo os filamentos
                drawOrbitalSparks(dt, sim.time, radialScale, waveAmp, procIntensity, p, cx, cy, isIndeterminate);

                // Camada 7: Onda de choque da ignição final aos 100%
                drawIgnitionBloom(cx, cy);

                ctx.restore();

                // Notifica callback externo de telemetria (HUD)
                options.onFrame?.({
                    progress: isIndeterminate ? null : p,
                    rawProgress: sim.progress,
                    mode: sim.mode,
                    activeStrands: isIndeterminate ? STRANDS.length : activeStrandsCount,
                    totalStrands: STRANDS.length,
                    meshPercent: Math.round(meshReveal * 100),
                    isComplete: isOnline
                });

                rafId = null;
                if (!destroyed && !document.hidden && !sim.paused) {
                    rafId = requestAnimationFrame(animate);
                }
            }

            // Interação de ponteiro e visibilidade
            function onPointerMove(e) {
                const rect = canvas.getBoundingClientRect();
                sim.pointer.x = e.clientX - rect.left;
                sim.pointer.y = e.clientY - rect.top;
                sim.pointer.active = true;
            }
            function onPointerLeave() {
                sim.pointer.active = false;
            }
            function onPointerDown(e) {
                onPointerMove(e);
                sim.clickPulse = 1.0;
                options.onPulse?.(0.55);
            }
            function onVisibility() {
                if (document.hidden) {
                    cancelAnimationFrame(rafId);
                    rafId = null;
                } else {
                    start();
                }
            }

            function start() {
                if (destroyed || rafId !== null || document.hidden || sim.paused) return;
                sim.lastTime = performance.now();
                rafId = requestAnimationFrame(animate);
            }

            canvas.addEventListener('pointermove', onPointerMove);
            canvas.addEventListener('pointerdown', onPointerDown);
            canvas.addEventListener('pointerleave', onPointerLeave);
            document.addEventListener('visibilitychange', onVisibility);

            if (typeof ResizeObserver === 'function') {
                resizeObserver = new ResizeObserver(resize);
                resizeObserver.observe(canvas);
            } else {
                window.addEventListener('resize', resize);
            }

            resize();
            start();

            return {
                setProgress(value, disableAuto = true) {
                    if (disableAuto) sim.autoAdvance = false;
                    sim.progress = clamp(Number(value) || 0, 0, 1);
                },
                setMode(mode) {
                    sim.mode = mode === 'indeterminate' ? 'indeterminate' : 'boot';
                    if (sim.mode === 'boot') {
                        sim.clickPulse = 0.65;
                    }
                },
                replay() {
                    sim.mode = 'boot';
                    sim.autoAdvance = true;
                    sim.bootClock = 0;
                    sim.progress = 0;
                    sim.displayProgress = 0;
                    sim.ignitionTriggered = false;
                    sim.ignitionBurst = 0;
                    sim.clickPulse = 0.55;
                },
                setSpeed(speed) {
                    sim.speed = Math.max(0.5, Math.min(2, Number(speed) || 1));
                },
                setPaused(paused) {
                    sim.paused = Boolean(paused);
                    if (sim.paused) { cancelAnimationFrame(rafId); rafId = null; }
                    else start();
                },
                refreshColors() {
                    targetAccent = themeRgb('--accent-hex', '38bdf8');
                    targetSecondary = themeRgb('--secondary-hex', '8b5cf6');
                },
                ping() {
                    sim.clickPulse = 1.0;
                },
                destroy() {
                    destroyed = true;
                    cancelAnimationFrame(rafId);
                    resizeObserver?.disconnect();
                    window.removeEventListener('resize', resize);
                    canvas.removeEventListener('pointermove', onPointerMove);
                    canvas.removeEventListener('pointerdown', onPointerDown);
                    canvas.removeEventListener('pointerleave', onPointerLeave);
                    document.removeEventListener('visibilitychange', onVisibility);
                }
            };
        }
export function mountOrosHorizontalLoader(canvas, variant = 'stream', options = {}) {
            if (!canvas) {
                return { setSize() {}, setSpeed() {}, setPaused() {}, refreshColors() {}, destroy() {} };
            }

            const ctx = canvas.getContext('2d');
            if (!ctx) return { destroy() {} };

            const clamp = (v, min, max) => Math.max(min, Math.min(max, v));
            const lerp = (a, b, t) => a + (b - a) * t;

            function readThemeRgb(name, fallback) {
                const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
                const match = /^#([0-9a-f]{6})$/i.exec(value);
                const hex = match ? match[1] : fallback;
                return [0, 2, 4].map((offset) => parseInt(hex.slice(offset, offset + 2), 16));
            }

            let targetAccent = readThemeRgb('--accent-hex', '38bdf8');
            let targetSecondary = readThemeRgb('--secondary-hex', '8b5cf6');
            let curAccent = targetAccent.slice();
            let curSecondary = targetSecondary.slice();

            const rgba = (rgb, alpha) =>
                `rgba(${Math.round(rgb[0])},${Math.round(rgb[1])},${Math.round(rgb[2])},${clamp(alpha, 0, 1).toFixed(3)})`;

            const sim = {
                width: Number(options.width) || 220,
                height: Number(options.height) || 24,
                dpr: Math.min(window.devicePixelRatio || 1, 2),
                speed: Number(options.speed) || 1.0,
                paused: Boolean(options.paused),
                time: Math.random() * 10,
                lastTime: performance.now()
            };

            // Filamentos horizontais (para 'stream' e 'harmonic')
            const HORIZONTAL_STRANDS = [
                { freqA: 2.0, freqB: 3.5, speedA: 2.3,  speedB: -3.1, phase: 0.4, amp: 0.34, width: 0.92, alpha: 1.05 },
                { freqA: 3.0, freqB: 2.0, speedA: -2.6, speedB: 3.4,  phase: 1.9, amp: 0.30, width: 0.78, alpha: 0.80 },
                { freqA: 2.5, freqB: 4.5, speedA: 1.9,  speedB: -2.4, phase: 3.2, amp: 0.28, width: 0.68, alpha: 0.64 },
                { freqA: 4.0, freqB: 2.5, speedA: -2.1, speedB: 2.9,  phase: 4.6, amp: 0.25, width: 0.60, alpha: 0.52 },
                { freqA: 1.5, freqB: 3.0, speedA: 2.8,  speedB: -1.9, phase: 5.5, amp: 0.36, width: 0.85, alpha: 0.90 },
                { freqA: 3.5, freqB: 5.0, speedA: -3.0, speedB: 2.2,  phase: 2.5, amp: 0.22, width: 0.54, alpha: 0.44 }
            ];

            // Faíscas para 'stream'
            const STREAM_SPARKS = Array.from({ length: 16 }, (_, i) => ({
                strand: i % HORIZONTAL_STRANDS.length,
                u: Math.random(),
                speed: (0.24 + Math.random() * 0.36) * (i % 2 === 0 ? 1 : -1),
                size: 0.85 + Math.random() * 1.1,
                phase: Math.random() * Math.PI * 2
            }));

            // Partículas quânticas para 'flux'
            const FLUX_PARTICLES = Array.from({ length: 42 }, (_, i) => ({
                u: Math.random(),
                lane: (Math.random() - 0.5) * 2,
                speed: 0.18 + Math.random() * 0.42,
                dir: i % 5 === 0 ? -1 : 1,
                freq: 1.4 + Math.random() * 2.2,
                phase: Math.random() * Math.PI * 2,
                size: 0.7 + Math.random() * 1.45,
                accentBias: Math.random() > 0.38
            }));

            let rafId = null;
            let destroyed = false;

            function applySize(w, h) {
                sim.width = clamp(Number(w) || 220, 80, 640);
                sim.height = clamp(Number(h) || 24, 12, 120);
                sim.dpr = Math.min(window.devicePixelRatio || 1, 2);
                canvas.style.width = `${sim.width}px`;
                canvas.style.height = `${sim.height}px`;
                canvas.width = Math.floor(sim.width * sim.dpr);
                canvas.height = Math.floor(sim.height * sim.dpr);
                ctx.setTransform(sim.dpr, 0, 0, sim.dpr, 0, 0);
            }

            // Envelope suave que zera amplitude e brilho nas pontas horizontais
            function edgeEnvelope(u) {
                return Math.pow(Math.sin(clamp(u, 0, 1) * Math.PI), 1.35);
            }

            // =================================================================
            // VARIANTE 01: FLUXO DE FILAMENTOS (stream)
            // =================================================================
            function renderStream(dt, t, W, H) {
                const cy = H * 0.5;
                const padX = Math.min(12, W * 0.05);
                const usableW = Math.max(20, W - padX * 2);
                const SAMPLES = Math.max(48, Math.floor(usableW / 3));

                const evalStrandY = (s, u) => {
                    const env = edgeEnvelope(u);
                    const yWave =
                        Math.sin(u * Math.PI * 2 * s.freqA - t * s.speedA + s.phase) * 0.65 +
                        Math.cos(u * Math.PI * 2 * s.freqB - t * s.speedB + s.phase * 1.3) * 0.35;
                    return cy + yWave * (H * s.amp) * env;
                };

                ctx.lineCap = 'round';
                ctx.lineJoin = 'round';

                // Desenha os 6 filamentos em 3 passagens (halo secondary, corpo accent, núcleo fino)
                for (let idx = 0; idx < HORIZONTAL_STRANDS.length; idx++) {
                    const s = HORIZONTAL_STRANDS[idx];
                    const pulse = 0.88 + 0.12 * Math.sin(t * 2.1 + s.phase);
                    const lvl = s.alpha * pulse;

                    const gradSec = ctx.createLinearGradient(padX, 0, padX + usableW, 0);
                    gradSec.addColorStop(0, rgba(curSecondary, 0));
                    gradSec.addColorStop(0.18, rgba(curSecondary, 0.24 * lvl));
                    gradSec.addColorStop(0.5, rgba(curSecondary, 0.34 * lvl));
                    gradSec.addColorStop(0.82, rgba(curSecondary, 0.24 * lvl));
                    gradSec.addColorStop(1, rgba(curSecondary, 0));

                    const gradAcc = ctx.createLinearGradient(padX, 0, padX + usableW, 0);
                    gradAcc.addColorStop(0, rgba(curAccent, 0));
                    gradAcc.addColorStop(0.16, rgba(curAccent, 0.68 * lvl));
                    gradAcc.addColorStop(0.5, rgba([255, 255, 255], Math.min(0.92, 0.55 * lvl)));
                    gradAcc.addColorStop(0.84, rgba(curAccent, 0.68 * lvl));
                    gradAcc.addColorStop(1, rgba(curAccent, 0));

                    ctx.beginPath();
                    for (let i = 0; i <= SAMPLES; i++) {
                        const u = i / SAMPLES;
                        const x = padX + u * usableW;
                        const y = evalStrandY(s, u);
                        if (i === 0) ctx.moveTo(x, y);
                        else ctx.lineTo(x, y);
                    }

                    ctx.strokeStyle = gradSec;
                    ctx.lineWidth = 3.2 * s.width;
                    ctx.stroke();

                    ctx.strokeStyle = gradAcc;
                    ctx.lineWidth = 1.05 * s.width;
                    ctx.stroke();
                }

                // Faíscas luminosas percorrendo os filamentos
                for (const sp of STREAM_SPARKS) {
                    if (!sim.paused) {
                        sp.u = (sp.u + sp.speed * dt + 1) % 1;
                    }
                    const env = edgeEnvelope(sp.u);
                    if (env < 0.08) continue;

                    const x = padX + sp.u * usableW;
                    const y = evalStrandY(HORIZONTAL_STRANDS[sp.strand], sp.u);
                    const tw = 0.45 + 0.55 * Math.sin(t * 5.2 + sp.phase);
                    const alpha = env * tw * 0.95;
                    const rad = sp.size * (2.6 + H * 0.045);

                    const g = ctx.createRadialGradient(x, y, 0, x, y, rad);
                    g.addColorStop(0, rgba([255, 255, 255], alpha));
                    g.addColorStop(0.32, rgba(curAccent, alpha * 0.8));
                    g.addColorStop(1, rgba(curAccent, 0));
                    ctx.fillStyle = g;
                    ctx.beginPath();
                    ctx.arc(x, y, rad, 0, Math.PI * 2);
                    ctx.fill();
                }
            }

            // =================================================================
            // VARIANTE 02: MALHA SINÁPTICA HORIZONTAL (lattice)
            // =================================================================
            function renderLattice(dt, t, W, H) {
                const cy = H * 0.5;
                const padX = Math.min(10, W * 0.045);
                const usableW = Math.max(24, W - padX * 2);
                const COLS = Math.max(28, Math.floor(usableW / 6.5));
                const SUB_LINES = [0.25, 0.5, 0.75];

                const cols = new Array(COLS + 1);
                for (let c = 0; c <= COLS; c++) {
                    const u = c / COLS;
                    const env = edgeEnvelope(u);
                    const x = padX + u * usableW;

                    const drift = Math.sin(u * Math.PI * 3 - t * 2.0) * (H * 0.14) * env;
                    const spread = (H * 0.24 + Math.cos(u * Math.PI * 4 + t * 2.6) * (H * 0.10)) * env;

                    cols[c] = {
                        u,
                        x,
                        env,
                        topY: cy + drift - spread,
                        botY: cy + drift + spread
                    };
                }

                ctx.lineCap = 'round';
                ctx.lineJoin = 'round';

                // Base da malha confinada
                ctx.beginPath();
                for (let c = 0; c <= COLS; c++) {
                    const col = cols[c];
                    if (col.env < 0.04) continue;
                    ctx.moveTo(col.x, col.topY);
                    ctx.lineTo(col.x, col.botY);
                }

                // Bordas superior/inferior e sub-linhas longitudinais
                const rails = [0, ...SUB_LINES, 1];
                for (const frac of rails) {
                    for (let c = 0; c <= COLS; c++) {
                        const col = cols[c];
                        const y = lerp(col.topY, col.botY, frac);
                        if (c === 0) ctx.moveTo(col.x, y);
                        else ctx.lineTo(col.x, y);
                    }
                }

                const baseGradSec = ctx.createLinearGradient(padX, 0, padX + usableW, 0);
                baseGradSec.addColorStop(0, rgba(curSecondary, 0));
                baseGradSec.addColorStop(0.2, rgba(curSecondary, 0.22));
                baseGradSec.addColorStop(0.8, rgba(curSecondary, 0.22));
                baseGradSec.addColorStop(1, rgba(curSecondary, 0));

                ctx.strokeStyle = baseGradSec;
                ctx.lineWidth = 2.0;
                ctx.stroke();

                const baseGradAcc = ctx.createLinearGradient(padX, 0, padX + usableW, 0);
                baseGradAcc.addColorStop(0, rgba(curAccent, 0));
                baseGradAcc.addColorStop(0.18, rgba(curAccent, 0.34));
                baseGradAcc.addColorStop(0.82, rgba(curAccent, 0.34));
                baseGradAcc.addColorStop(1, rgba(curAccent, 0));

                ctx.strokeStyle = baseGradAcc;
                ctx.lineWidth = 0.65;
                ctx.stroke();

                // Ondas de processamento gêmeas varrendo a malha (assinatura do O.R.O.S.)
                const waveHead1 = (t * 0.58) % 1;
                const waveHead2 = (1 - ((t * 0.42 + 0.5) % 1));

                const pulseAt = (u, head, dir) => {
                    let d = dir > 0 ? head - u : u - head;
                    if (d < -0.5) d += 1;
                    if (d > 0.5) d -= 1;
                    if (d < 0 && d > -0.07) return Math.pow(1 - (-d / 0.07), 1.8);
                    if (d >= 0 && d < 0.24) return Math.pow(1 - (d / 0.24), 2.1);
                    return 0;
                };

                for (let c = 0; c < COLS; c++) {
                    const col = cols[c];
                    const next = cols[c + 1];
                    const e1 = pulseAt(col.u, waveHead1, 1);
                    const e2 = pulseAt(col.u, waveHead2, -1) * 0.65;
                    const energy = Math.min(1, Math.max(e1, e2)) * col.env;
                    if (energy <= 0.03) continue;

                    ctx.beginPath();
                    ctx.moveTo(col.x, col.topY);
                    ctx.lineTo(col.x, col.botY);
                    for (const frac of rails) {
                        ctx.moveTo(col.x, lerp(col.topY, col.botY, frac));
                        ctx.lineTo(next.x, lerp(next.topY, next.botY, frac));
                    }

                    ctx.strokeStyle = rgba(curSecondary, energy * 0.48);
                    ctx.lineWidth = 2.4 + energy * 1.8;
                    ctx.stroke();

                    ctx.strokeStyle = rgba(curAccent, Math.min(1, energy * 1.05));
                    ctx.lineWidth = 0.95 + energy * 0.85;
                    ctx.stroke();
                }
            }

            // =================================================================
            // VARIANTE 03: CORRENTE QUÂNTICA (flux)
            // =================================================================
            function renderFlux(dt, t, W, H) {
                const cy = H * 0.5;
                const padX = Math.min(10, W * 0.04);
                const usableW = Math.max(20, W - padX * 2);

                // Fio-guia magnético ultrassutil ao centro
                const axisGrad = ctx.createLinearGradient(padX, 0, padX + usableW, 0);
                axisGrad.addColorStop(0, rgba(curSecondary, 0));
                axisGrad.addColorStop(0.28, rgba(curSecondary, 0.16));
                axisGrad.addColorStop(0.5, rgba(curAccent, 0.28));
                axisGrad.addColorStop(0.72, rgba(curSecondary, 0.16));
                axisGrad.addColorStop(1, rgba(curSecondary, 0));

                ctx.beginPath();
                ctx.moveTo(padX, cy);
                ctx.lineTo(padX + usableW, cy);
                ctx.strokeStyle = axisGrad;
                ctx.lineWidth = 1.0;
                ctx.stroke();

                // Núcleo condensado de luz viajante
                const sweepU = 0.5 + Math.sin(t * 1.65) * 0.34;
                const sweepX = padX + sweepU * usableW;
                const aura = ctx.createRadialGradient(sweepX, cy, 0, sweepX, cy, Math.max(H * 1.1, usableW * 0.22));
                aura.addColorStop(0, rgba(curAccent, 0.28));
                aura.addColorStop(0.5, rgba(curSecondary, 0.10));
                aura.addColorStop(1, rgba(curSecondary, 0));
                ctx.fillStyle = aura;
                ctx.beginPath();
                ctx.ellipse(sweepX, cy, usableW * 0.24, H * 0.44, 0, 0, Math.PI * 2);
                ctx.fill();

                // Partículas em fluxo contínuo com caudas luminosas
                ctx.lineCap = 'round';
                for (const pt of FLUX_PARTICLES) {
                    if (!sim.paused) {
                        pt.u = (pt.u + pt.speed * pt.dir * dt + 1) % 1;
                    }
                    const env = edgeEnvelope(pt.u);
                    if (env < 0.05) continue;

                    const x = padX + pt.u * usableW;
                    const osc = Math.sin(pt.u * Math.PI * 2 * pt.freq - t * 2.8 + pt.phase);
                    const y = cy + (pt.lane * 0.26 + osc * 0.16) * H * env;

                    // Distância até o foco viajante amplifica brilho organicamente
                    const focusBoost = Math.exp(-Math.pow((pt.u - sweepU) / 0.16, 2));
                    const alpha = clamp(env * (0.35 + focusBoost * 0.65), 0, 1);

                    // Rastro
                    const trailLen = (8 + pt.speed * 22) * env * pt.dir;
                    const tx = x - trailLen;
                    const trailGrad = ctx.createLinearGradient(x, y, tx, y);
                    const baseRgb = pt.accentBias ? curAccent : curSecondary;
                    trailGrad.addColorStop(0, rgba(baseRgb, alpha * 0.85));
                    trailGrad.addColorStop(1, rgba(baseRgb, 0));

                    ctx.beginPath();
                    ctx.moveTo(x, y);
                    ctx.lineTo(tx, y);
                    ctx.strokeStyle = trailGrad;
                    ctx.lineWidth = pt.size * (0.75 + focusBoost * 0.4);
                    ctx.stroke();

                    // Cabeça luminosa
                    const rad = pt.size * (2.2 + focusBoost * 2.1);
                    const g = ctx.createRadialGradient(x, y, 0, x, y, rad);
                    g.addColorStop(0, rgba([255, 255, 255], alpha));
                    g.addColorStop(0.35, rgba(baseRgb, alpha * 0.78));
                    g.addColorStop(1, rgba(baseRgb, 0));
                    ctx.fillStyle = g;
                    ctx.beginPath();
                    ctx.arc(x, y, rad, 0, Math.PI * 2);
                    ctx.fill();
                }
            }

            // =================================================================
            // VARIANTE 04: RESSONÂNCIA HARMÔNICA (harmonic)
            // =================================================================
            function renderHarmonic(dt, t, W, H) {
                const cy = H * 0.5;
                const padX = Math.min(12, W * 0.05);
                const usableW = Math.max(20, W - padX * 2);
                const SAMPLES = Math.max(54, Math.floor(usableW / 2.8));

                ctx.lineCap = 'round';
                ctx.lineJoin = 'round';

                // 4 harmônicos simétricos irradiando do centro (respiração de fase)
                const harmonics = [
                    { k: 1.5, phase: 0.0, speed: 3.2, amp: 0.38, width: 1.0,  useSec: false },
                    { k: 2.5, phase: 1.2, speed: -2.7, amp: 0.30, width: 0.75, useSec: true  },
                    { k: 3.5, phase: 2.4, speed: 3.9, amp: 0.22, width: 0.62, useSec: false },
                    { k: 1.0, phase: 0.6, speed: -2.0, amp: 0.34, width: 0.85, useSec: true  }
                ];

                for (const h of harmonics) {
                    const breathe = 0.55 + 0.45 * Math.sin(t * 2.4 + h.phase);

                    const gStroke = ctx.createLinearGradient(padX, 0, padX + usableW, 0);
                    const rgb = h.useSec ? curSecondary : curAccent;
                    gStroke.addColorStop(0, rgba(rgb, 0));
                    gStroke.addColorStop(0.18, rgba(rgb, 0.75));
                    gStroke.addColorStop(0.5, rgba([255, 255, 255], h.useSec ? 0.55 : 0.9));
                    gStroke.addColorStop(0.82, rgba(rgb, 0.75));
                    gStroke.addColorStop(1, rgba(rgb, 0));

                    ctx.beginPath();
                    for (let i = 0; i <= SAMPLES; i++) {
                        const u = i / SAMPLES;
                        const centered = (u - 0.5) * 2; // -1..1
                        const env = Math.pow(Math.cos(centered * Math.PI * 0.5), 1.5);
                        const distCenter = Math.abs(centered);
                        const y = cy + Math.sin(distCenter * Math.PI * 2 * h.k - t * h.speed + h.phase) * (H * h.amp * breathe) * env;
                        const x = padX + u * usableW;
                        if (i === 0) ctx.moveTo(x, y);
                        else ctx.lineTo(x, y);
                    }

                    ctx.strokeStyle = rgba(curSecondary, 0.22);
                    ctx.lineWidth = 3.2 * h.width;
                    ctx.stroke();

                    ctx.strokeStyle = gStroke;
                    ctx.lineWidth = 1.1 * h.width;
                    ctx.stroke();
                }

                // Pulsos bilaterais irradiando suavemente do centro até desaparecerem nas pontas
                for (let p = 0; p < 3; p++) {
                    const travel = ((t * 0.48 + p / 3) % 1);
                    const alpha = Math.sin(travel * Math.PI) * 0.92;
                    const offset = travel * (usableW * 0.48);

                    [0.5 - offset / usableW, 0.5 + offset / usableW].forEach((uPos) => {
                        const px = padX + uPos * usableW;
                        const rad = (2.8 + H * 0.14) * (1 - travel * 0.35);
                        const g = ctx.createRadialGradient(px, cy, 0, px, cy, rad);
                        g.addColorStop(0, rgba([255, 255, 255], alpha));
                        g.addColorStop(0.35, rgba(curAccent, alpha * 0.75));
                        g.addColorStop(1, rgba(curAccent, 0));
                        ctx.fillStyle = g;
                        ctx.beginPath();
                        ctx.arc(px, cy, rad, 0, Math.PI * 2);
                        ctx.fill();
                    });
                }
            }

            function animate(now) {
                const rawDt = Math.min(0.05, Math.max(0, (now - sim.lastTime) / 1000));
                sim.lastTime = now;

                const dt = sim.paused ? 0 : rawDt * sim.speed;
                sim.time += dt;

                // Interpolação suave de cores mesmo quando pausado!
                const kc = 1 - Math.exp(-5.0 * rawDt);
                for (let i = 0; i < 3; i++) {
                    curAccent[i] = lerp(curAccent[i], targetAccent[i], kc);
                    curSecondary[i] = lerp(curSecondary[i], targetSecondary[i], kc);
                }

                ctx.clearRect(0, 0, sim.width, sim.height);
                ctx.save();
                ctx.globalCompositeOperation = 'lighter';

                if (variant === 'stream') renderStream(dt, sim.time, sim.width, sim.height);
                else if (variant === 'lattice') renderLattice(dt, sim.time, sim.width, sim.height);
                else if (variant === 'flux') renderFlux(dt, sim.time, sim.width, sim.height);
                else renderHarmonic(dt, sim.time, sim.width, sim.height);

                ctx.restore();

                rafId = null;
                if (!destroyed && !document.hidden) {
                    rafId = requestAnimationFrame(animate);
                }
            }

            function start() {
                if (destroyed || rafId !== null || document.hidden) return;
                sim.lastTime = performance.now();
                rafId = requestAnimationFrame(animate);
            }

            function onVisibility() {
                if (document.hidden) {
                    cancelAnimationFrame(rafId);
                    rafId = null;
                } else {
                    start();
                }
            }

            document.addEventListener('visibilitychange', onVisibility);
            applySize(sim.width, sim.height);
            start();

            return {
                setSize(w, h) {
                    applySize(w, h);
                },
                setSpeed(s) {
                    sim.speed = clamp(Number(s) || 1, 0.1, 4);
                },
                setPaused(p) {
                    sim.paused = Boolean(p);
                },
                refreshColors() {
                    targetAccent = readThemeRgb('--accent-hex', '38bdf8');
                    targetSecondary = readThemeRgb('--secondary-hex', '8b5cf6');
                },
                destroy() {
                    destroyed = true;
                    cancelAnimationFrame(rafId);
                    document.removeEventListener('visibilitychange', onVisibility);
                }
            };
        }
export function mountOrosTransitionLab(canvas, sceneEl, options = {}) {
            if (!canvas) {
                return { setType() {}, setDuration() {}, play() {}, reset() {}, scrub() {}, refreshColors() {}, destroy() {} };
            }

            const ctx = canvas.getContext('2d');
            if (!ctx) return { destroy() {} };

            const clamp = (v, min, max) => Math.max(min, Math.min(max, v));
            const lerp = (a, b, t) => a + (b - a) * t;
            const easeOutCubic = (t) => 1 - Math.pow(1 - clamp(t, 0, 1), 3);
            const easeInCubic = (t) => Math.pow(clamp(t, 0, 1), 3);
            const easeInOutCubic = (t) => {
                const x = clamp(t, 0, 1);
                return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
            };
            const easeOutExpo = (t) => (t >= 1 ? 1 : 1 - Math.pow(2, -10 * clamp(t, 0, 1)));
            const easeInExpo = (t) => (t <= 0 ? 0 : Math.pow(2, 10 * clamp(t, 0, 1) - 10));

            function readThemeRgb(name, fallback) {
                const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
                const match = /^#([0-9a-f]{6})$/i.exec(value);
                const hex = match ? match[1] : fallback;
                return [0, 2, 4].map((offset) => parseInt(hex.slice(offset, offset + 2), 16));
            }

            let targetAccent = readThemeRgb('--accent-hex', '38bdf8');
            let targetSecondary = readThemeRgb('--secondary-hex', '8b5cf6');
            let curAccent = targetAccent.slice();
            let curSecondary = targetSecondary.slice();

            const rgba = (rgb, alpha) =>
                `rgba(${Math.round(rgb[0])},${Math.round(rgb[1])},${Math.round(rgb[2])},${clamp(alpha, 0, 1).toFixed(3)})`;

            // Curvas matemáticas de cada transição (também usadas pelo gráfico de curvas)
            const TRANSITION_CURVES = {
                dissolve: {
                    defaultMs: 1200,
                    coreMotion: (u) => easeInOutCubic(u),
                    sceneReveal: (u) => easeOutCubic(clamp((u - 0.18) / 0.78, 0, 1))
                },
                expansion: {
                    defaultMs: 900,
                    coreMotion: (u) => {
                        // Leve antecipação até 0.14 e liberação energética exponencial
                        if (u < 0.14) return (u / 0.14) * 0.08;
                        return 0.08 + 0.92 * easeOutExpo((u - 0.14) / 0.86);
                    },
                    sceneReveal: (u) => easeOutCubic(clamp((u - 0.12) / 0.68, 0, 1))
                },
                collapse: {
                    defaultMs: 700,
                    coreMotion: (u) => easeInCubic(u) * 0.55 + easeInOutCubic(u) * 0.45,
                    sceneReveal: (u) => easeOutCubic(clamp((u - 0.36) / 0.60, 0, 1))
                }
            };

            // 30 filamentos fiéis ao núcleo O.R.O.S.
            const STRANDS = [
                { radiusOffset: -4,  freqA: 3, freqB: 2, freqC: 5, speedA: 0.34,  speedB: -0.44, speedC: 0.64,  phaseA: 0.3, phaseB: 2.1, ampA: 18.5, ampB: 10.5, ampC: 3.6, tilt: 0.25, squash: 0.94, width: 0.72, alpha: 1.18 },
                { radiusOffset: 6,   freqA: 2, freqB: 4, freqC: 3, speedA: -0.36, speedB: 0.50,  speedC: -0.58, phaseA: 1.8, phaseB: 3.9, ampA: 17.0, ampB: 9.8,  ampC: 3.4, tilt: 1.35, squash: 0.93, width: 0.66, alpha: 0.76 },
                { radiusOffset: -11, freqA: 4, freqB: 2, freqC: 5, speedA: 0.30,  speedB: -0.52, speedC: 0.48,  phaseA: 4.1, phaseB: 0.7, ampA: 15.5, ampB: 9.2,  ampC: 3.0, tilt: 2.25, squash: 0.96, width: 0.58, alpha: 0.36 },
                { radiusOffset: 12,  freqA: 3, freqB: 5, freqC: 2, speedA: -0.28, speedB: 0.42,  speedC: -0.46, phaseA: 5.2, phaseB: 2.4, ampA: 14.0, ampB: 8.2,  ampC: 2.8, tilt: 0.82, squash: 0.95, width: 0.54, alpha: 0.22 },
                { radiusOffset: 0,   freqA: 2, freqB: 3, freqC: 4, speedA: 0.24,  speedB: -0.34, speedC: 0.54,  phaseA: 2.9, phaseB: 5.1, ampA: 19.5, ampB: 8.0,  ampC: 2.6, tilt: 1.90, squash: 0.92, width: 0.52, alpha: 0.50 },
                { radiusOffset: 3,   freqA: 3, freqB: 5, freqC: 2, speedA: 0.40,  speedB: -0.58, speedC: 0.46,  phaseA: 1.2, phaseB: 4.0, ampA: 16.5, ampB: 8.5,  ampC: 3.4, tilt: 0.55, squash: 0.95, width: 0.70, alpha: 1.02 },
                { radiusOffset: -7,  freqA: 2, freqB: 4, freqC: 5, speedA: -0.34, speedB: 0.54,  speedC: -0.66, phaseA: 3.3, phaseB: 1.6, ampA: 16.0, ampB: 8.8,  ampC: 3.0, tilt: 1.75, squash: 0.94, width: 0.62, alpha: 0.62 },
                { radiusOffset: 10,  freqA: 4, freqB: 2, freqC: 3, speedA: 0.44,  speedB: -0.42, speedC: 0.60,  phaseA: 2.6, phaseB: 4.9, ampA: 14.5, ampB: 9.0,  ampC: 2.8, tilt: 2.65, squash: 0.96, width: 0.58, alpha: 0.30 },
                { radiusOffset: -12, freqA: 3, freqB: 4, freqC: 5, speedA: -0.42, speedB: 0.60,  speedC: -0.50, phaseA: 0.8, phaseB: 2.8, ampA: 13.5, ampB: 7.5,  ampC: 3.0, tilt: 1.10, squash: 0.95, width: 0.54, alpha: 0.18 },
                { radiusOffset: -15, freqA: 3, freqB: 4, freqC: 2, speedA: 0.29,  speedB: -0.46, speedC: 0.52,  phaseA: 0.9, phaseB: 3.4, ampA: 15.0, ampB: 8.6,  ampC: 2.9, tilt: 0.42, squash: 0.95, width: 0.56, alpha: 0.44 },
                { radiusOffset: 15,  freqA: 2, freqB: 5, freqC: 3, speedA: -0.32, speedB: 0.48,  speedC: -0.56, phaseA: 2.4, phaseB: 5.3, ampA: 16.2, ampB: 8.4,  ampC: 3.1, tilt: 2.05, squash: 0.93, width: 0.52, alpha: 0.28 },
                { radiusOffset: -2,  freqA: 4, freqB: 3, freqC: 5, speedA: 0.38,  speedB: -0.40, speedC: 0.62,  phaseA: 4.7, phaseB: 1.2, ampA: 17.8, ampB: 9.4,  ampC: 3.2, tilt: 1.52, squash: 0.94, width: 0.64, alpha: 0.86 },
                { radiusOffset: 8,   freqA: 3, freqB: 2, freqC: 4, speedA: -0.26, speedB: 0.38,  speedC: -0.48, phaseA: 5.8, phaseB: 2.9, ampA: 18.2, ampB: 7.8,  ampC: 2.7, tilt: 2.88, squash: 0.92, width: 0.60, alpha: 0.68 },
                { radiusOffset: -9,  freqA: 2, freqB: 3, freqC: 5, speedA: 0.42,  speedB: -0.54, speedC: 0.44,  phaseA: 1.5, phaseB: 4.4, ampA: 14.8, ampB: 9.5,  ampC: 2.9, tilt: 0.95, squash: 0.96, width: 0.50, alpha: 0.34 },
                { radiusOffset: 13,  freqA: 4, freqB: 5, freqC: 2, speedA: -0.35, speedB: 0.45,  speedC: -0.52, phaseA: 3.8, phaseB: 0.4, ampA: 13.8, ampB: 8.0,  ampC: 2.5, tilt: 1.22, squash: 0.95, width: 0.48, alpha: 0.20 },
                { radiusOffset: 1,   freqA: 3, freqB: 4, freqC: 3, speedA: 0.31,  speedB: -0.37, speedC: 0.58,  phaseA: 2.1, phaseB: 3.7, ampA: 16.8, ampB: 9.0,  ampC: 3.3, tilt: 2.48, squash: 0.94, width: 0.68, alpha: 0.94 }
            ];

            (function addExtraStrands() {
                let seed = 7;
                const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
                for (let i = 0; i < 14; i++) {
                    const dir = rnd() > 0.5 ? 1 : -1;
                    STRANDS.push({
                        radiusOffset: (rnd() - 0.5) * 32,
                        freqA: 2 + Math.floor(rnd() * 3), freqB: 2 + Math.floor(rnd() * 4), freqC: 2 + Math.floor(rnd() * 4),
                        speedA: dir * (0.24 + rnd() * 0.2), speedB: -dir * (0.34 + rnd() * 0.22), speedC: dir * (0.44 + rnd() * 0.24),
                        phaseA: rnd() * 6.28, phaseB: rnd() * 6.28,
                        ampA: 13 + rnd() * 7, ampB: 7 + rnd() * 3.5, ampC: 2.4 + rnd() * 1.2,
                        tilt: rnd() * 3.14, squash: 0.92 + rnd() * 0.05,
                        width: 0.46 + rnd() * 0.2, alpha: 0.18 + rnd() * 0.5
                    });
                }
            })();

            // Partículas de dispersão para Dissolve / Expansion / Collapse (determinísticas para scrubbing suave)
            const DISPERSE_PARTICLES = Array.from({ length: 160 }, (_, i) => {
                const seedA = (i * 2.399963) % (Math.PI * 2);
                const s1 = Math.sin(i * 12.9898) * 43758.5453;
                const r1 = s1 - Math.floor(s1);
                const s2 = Math.sin(i * 78.233) * 43758.5453;
                const r2 = s2 - Math.floor(s2);
                return {
                    strand: i % STRANDS.length,
                    theta: seedA,
                    driftAngle: seedA + (r1 - 0.5) * 1.8,
                    driftDist: 0.35 + r2 * 1.45,
                    swirl: (r1 - 0.5) * 2.2,
                    delay: r2 * 0.28,
                    size: 0.8 + r1 * 1.85,
                    useAccent: i % 3 !== 0
                };
            });

            // Faíscas residentes no núcleo idle
            const SPARKS = Array.from({ length: 54 }, () => ({
                strand: Math.floor(Math.random() * STRANDS.length),
                theta: Math.random() * Math.PI * 2,
                speed: (0.3 + Math.random() * 0.5) * (Math.random() > 0.5 ? 1 : -1),
                size: 0.85 + Math.random() * 1.5,
                phase: Math.random() * 6.28,
                rate: 1.8 + Math.random() * 4.2
            }));

            const sim = {
                width: 0,
                height: 0,
                dpr: Math.min(window.devicePixelRatio || 1, 2),
                baseRadius: 118,
                scaleFactor: 0.64,
                time: 0,
                waveTime: 0,
                lastTime: performance.now(),
                type: 'dissolve',
                durationMs: 1200,
                playing: false,
                progress: 0, // 0 = núcleo vivo, 1 = 0% opacidade, cena 100% revelada
                clickPulse: 0
            };

            let rafId = null;
            let destroyed = false;
            let resizeObserver = null;

            function resize() {
                const rect = canvas.getBoundingClientRect();
                sim.width = rect.width || 640;
                sim.height = rect.height || 400;
                sim.dpr = Math.min(window.devicePixelRatio || 1, 2);
                canvas.width = Math.floor(sim.width * sim.dpr);
                canvas.height = Math.floor(sim.height * sim.dpr);
                ctx.setTransform(sim.dpr, 0, 0, sim.dpr, 0, 0);

                const minDim = Math.min(sim.width, sim.height);
                sim.baseRadius = clamp(minDim * 0.28, 72, 138);
                sim.scaleFactor = sim.baseRadius / 185;
            }

            function sampleStrand(w, theta, cx, cy, wt, radialScale, waveAmp, radialNoise = 0) {
                const sf = sim.scaleFactor;
                const wA = Math.sin(theta * w.freqA + wt * w.speedA + w.phaseA) * w.ampA * sf;
                const wB = Math.cos(theta * w.freqB + wt * w.speedB + w.phaseB) * w.ampB * sf;
                const wC = Math.sin(theta * w.freqC + wt * w.speedC) * w.ampC * sf * 0.6;

                const r = Math.max(
                    0.5,
                    sim.baseRadius * radialScale +
                    w.radiusOffset * sf * radialScale +
                    (wA + wB + wC) * waveAmp * Math.min(1.5, Math.max(0.2, radialScale)) +
                    radialNoise
                );

                const cosRel = Math.cos(theta - w.tilt);
                const sinRel = Math.sin(theta - w.tilt);
                const lx = cosRel * r;
                const ly = sinRel * r * w.squash;

                const cosT = Math.cos(w.tilt);
                const sinT = Math.sin(w.tilt);
                return {
                    x: cx + (lx * cosT - ly * sinT),
                    y: cy + (lx * sinT + ly * cosT)
                };
            }

            function drawMesh(allPts, cx, cy, t, alphaMult) {
                if (alphaMult <= 0.004 || allPts.length === 0) return;
                const SAMPLES = allPts[0].length;
                const STEP = 3;
                const COLS = Math.floor(SAMPLES / STEP);
                const SUB_RINGS = [0.25, 0.5, 0.75];

                const columns = new Array(COLS);
                for (let c = 0; c < COLS; c++) {
                    const idx = c * STEP;
                    let inner = allPts[0][idx];
                    let outer = allPts[0][idx];
                    let minD2 = Infinity;
                    let maxD2 = -1;
                    for (let s = 0; s < allPts.length; s++) {
                        const p = allPts[s][idx];
                        const d2 = (p.x - cx) * (p.x - cx) + (p.y - cy) * (p.y - cy);
                        if (d2 < minD2) { minD2 = d2; inner = p; }
                        if (d2 > maxD2) { maxD2 = d2; outer = p; }
                    }
                    columns[c] = { inner, outer };
                }

                const alphaBase = 0.32 * alphaMult * (0.9 + 0.1 * Math.sin(t * 1.4));
                ctx.lineCap = 'round';
                ctx.lineJoin = 'round';
                ctx.beginPath();

                for (let c = 0; c < COLS; c++) {
                    const col = columns[c];
                    ctx.moveTo(col.inner.x, col.inner.y);
                    ctx.lineTo(col.outer.x, col.outer.y);
                }

                for (const frac of SUB_RINGS) {
                    for (let c = 0; c < COLS; c++) {
                        const col = columns[c];
                        const x = lerp(col.inner.x, col.outer.x, frac);
                        const y = lerp(col.inner.y, col.outer.y, frac);
                        if (c === 0) ctx.moveTo(x, y);
                        else ctx.lineTo(x, y);
                    }
                    const first = columns[0];
                    ctx.lineTo(lerp(first.inner.x, first.outer.x, frac), lerp(first.inner.y, first.outer.y, frac));
                }

                ctx.strokeStyle = rgba(curSecondary, alphaBase * 0.38);
                ctx.lineWidth = 2.0;
                ctx.stroke();

                ctx.strokeStyle = rgba(curAccent, alphaBase);
                ctx.lineWidth = 0.6;
                ctx.stroke();
            }

            function drawStrands(allPts, t, alphaMult, dashProgress = 0) {
                if (alphaMult <= 0.004) return;
                ctx.lineCap = 'round';
                ctx.lineJoin = 'round';

                // Durante Dissolve, os filamentos se fragmentam suavemente em micro-segmentos luminosos
                if (dashProgress > 0.05) {
                    const seg = Math.max(1.5, 22 * (1 - dashProgress));
                    const gap = 4 + dashProgress * 36;
                    ctx.setLineDash([seg, gap]);
                } else {
                    ctx.setLineDash([]);
                }

                for (let s = 0; s < STRANDS.length; s++) {
                    const w = STRANDS[s];
                    const pts = allPts[s];
                    const n = pts.length;
                    const level = Math.max(0.45, w.alpha) * 1.18 * alphaMult;

                    ctx.beginPath();
                    ctx.moveTo((pts[n - 1].x + pts[0].x) * 0.5, (pts[n - 1].y + pts[0].y) * 0.5);
                    for (let i = 0; i < n; i++) {
                        const p = pts[i];
                        const next = pts[(i + 1) % n];
                        ctx.quadraticCurveTo(p.x, p.y, (p.x + next.x) * 0.5, (p.y + next.y) * 0.5);
                    }
                    ctx.closePath();

                    ctx.strokeStyle = rgba(curSecondary, Math.min(0.32, 0.18 * level));
                    ctx.lineWidth = (3.0 + level * 1.0) * w.width;
                    ctx.stroke();

                    ctx.strokeStyle = rgba(curAccent, Math.min(0.92, 0.68 * level));
                    ctx.lineWidth = (1.0 + level * 0.25) * w.width;
                    ctx.stroke();
                }

                ctx.setLineDash([]);
            }

            // Aplica a revelação visual da cena de destino de acordo com cada transição
            function updateSceneReveal(u) {
                if (!sceneEl) return;
                const spec = TRANSITION_CURVES[sim.type];
                const rev = spec.sceneReveal(u);

                if (rev <= 0.002) {
                    sceneEl.style.opacity = '0';
                    sceneEl.style.clipPath = 'none';
                    sceneEl.style.filter = 'blur(8px)';
                    sceneEl.style.transform = 'scale(0.985)';
                    return;
                }

                sceneEl.style.opacity = rev.toFixed(3);

                if (sim.type === 'dissolve') {
                    const blur = (1 - rev) * 8;
                    sceneEl.style.clipPath = 'none';
                    sceneEl.style.filter = blur > 0.1 ? `blur(${blur.toFixed(2)}px)` : 'none';
                    sceneEl.style.transform = `scale(${lerp(0.985, 1.0, rev).toFixed(4)})`;
                } else if (sim.type === 'expansion') {
                    // Abertura radial acompanhando a expansão do núcleo
                    const pct = (rev * 125).toFixed(2);
                    sceneEl.style.clipPath = rev >= 0.99 ? 'none' : `circle(${pct}% at 50% 50%)`;
                    sceneEl.style.filter = 'none';
                    sceneEl.style.transform = `scale(${lerp(0.96, 1.0, rev).toFixed(4)})`;
                } else {
                    // Collapse: revelação nítida e precisa a partir da concentração
                    const blur = (1 - rev) * 5;
                    sceneEl.style.clipPath = 'none';
                    sceneEl.style.filter = blur > 0.1 ? `blur(${blur.toFixed(2)}px)` : 'none';
                    sceneEl.style.transform = `scale(${lerp(1.025, 1.0, rev).toFixed(4)})`;
                }
            }

            function animate(now) {
                const dt = Math.min(0.05, Math.max(0, (now - sim.lastTime) / 1000));
                sim.lastTime = now;
                sim.time += dt;
                sim.waveTime += dt * 0.55;
                sim.clickPulse = Math.max(0, sim.clickPulse - dt * 1.8);

                // Interpolação suave de cores sem reiniciar a transição
                const kc = 1 - Math.exp(-4.5 * dt);
                for (let i = 0; i < 3; i++) {
                    curAccent[i] = lerp(curAccent[i], targetAccent[i], kc);
                    curSecondary[i] = lerp(curSecondary[i], targetSecondary[i], kc);
                }

                if (sim.playing) {
                    sim.progress = clamp(sim.progress + (dt * 1000) / sim.durationMs, 0, 1);
                    if (sim.progress >= 1) {
                        sim.playing = false;
                        options.onComplete?.(sim.type);
                    }
                }

                const u = sim.progress;
                updateSceneReveal(u);

                ctx.clearRect(0, 0, sim.width, sim.height);

                // Garantia absoluta do Brandbook: opacidade final 0%, nenhum orbe residual
                if (u < 0.998) {
                    const cx = sim.width * 0.5;
                    const cy = sim.height * 0.5;
                    const breath = 1 + Math.sin(sim.time * 1.45) * 0.014 + sim.clickPulse * 0.04;
                    const maxReach = Math.hypot(sim.width * 0.55, sim.height * 0.55);

                    let radialScale = breath;
                    let coreAlpha = 1;
                    let meshAlpha = 1;
                    let waveAmp = 0.84;
                    let dashProgress = 0;

                    if (sim.type === 'dissolve') {
                        // Escala estável, desintegração suave em partículas orgânicas
                        const m = TRANSITION_CURVES.dissolve.coreMotion(u);
                        radialScale = breath * (1 + m * 0.08);
                        coreAlpha = Math.pow(clamp(1 - u / 0.78, 0, 1), 1.45);
                        meshAlpha = Math.pow(clamp(1 - u / 0.58, 0, 1), 1.5);
                        waveAmp = 0.84 + m * 0.65;
                        dashProgress = clamp((u - 0.08) / 0.62, 0, 1);
                    } else if (sim.type === 'expansion') {
                        // Breve compressão seguida por liberação radial externa além da viewport
                        const m = TRANSITION_CURVES.expansion.coreMotion(u);
                        const prePinch = u < 0.14 ? -Math.sin((u / 0.14) * Math.PI) * 0.09 : 0;
                        const maxMult = (maxReach / sim.baseRadius) * 1.32;
                        radialScale = breath * (1 + prePinch + m * maxMult);
                        coreAlpha = Math.pow(clamp(1 - Math.max(0, u - 0.18) / 0.78, 0, 1), 1.6);
                        meshAlpha = Math.pow(clamp(1 - Math.max(0, u - 0.12) / 0.62, 0, 1), 1.5);
                        waveAmp = 0.84 + m * 1.4;
                    } else {
                        // Collapse: concentração radial interna precisa até o ponto zero
                        const m = TRANSITION_CURVES.collapse.coreMotion(u);
                        radialScale = Math.max(0.001, breath * (1 - m));
                        coreAlpha = clamp(1 - easeInExpo(clamp((u - 0.55) / 0.43, 0, 1)), 0, 1);
                        meshAlpha = Math.pow(clamp(1 - u / 0.72, 0, 1), 1.3);
                        waveAmp = 0.84 * (1 - m * 0.7);
                    }

                    ctx.save();
                    ctx.globalCompositeOperation = 'lighter';

                    // Amostragem do núcleo O.R.O.S.
                    const SAMPLES = 126;
                    const allPts = new Array(STRANDS.length);
                    if (coreAlpha > 0.005) {
                        for (let s = 0; s < STRANDS.length; s++) {
                            const w = STRANDS[s];
                            const pts = new Array(SAMPLES);
                            for (let i = 0; i < SAMPLES; i++) {
                                const theta = (i / SAMPLES) * Math.PI * 2;
                                pts[i] = sampleStrand(w, theta, cx, cy, sim.waveTime, radialScale, waveAmp);
                            }
                            allPts[s] = pts;
                        }

                        drawMesh(allPts, cx, cy, sim.time, meshAlpha);
                        drawStrands(allPts, sim.time, coreAlpha, dashProgress);

                        // Faíscas residentes no núcleo
                        for (const sp of SPARKS) {
                            sp.theta = (sp.theta + sp.speed * dt + Math.PI * 2) % (Math.PI * 2);
                            const p = sampleStrand(STRANDS[sp.strand], sp.theta, cx, cy, sim.waveTime, radialScale, waveAmp);
                            const tw = 0.4 + 0.6 * Math.sin(sim.time * sp.rate + sp.phase);
                            const a = tw * coreAlpha * 0.9;
                            const rad = sp.size * 2.8;
                            const g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, rad);
                            g.addColorStop(0, rgba([255, 255, 255], a));
                            g.addColorStop(0.3, rgba(curAccent, a * 0.8));
                            g.addColorStop(1, rgba(curAccent, 0));
                            ctx.fillStyle = g;
                            ctx.beginPath();
                            ctx.arc(p.x, p.y, rad, 0, Math.PI * 2);
                            ctx.fill();
                        }
                    }

                    // Camada de transformação energética específica de cada transição
                    if (u > 0.005) {
                        if (sim.type === 'dissolve') {
                            // Nuvem de partículas desprendendo-se dos filamentos e dissipando no ar
                            for (const pt of DISPERSE_PARTICLES) {
                                const localU = clamp((u - pt.delay * 0.5) / (1 - pt.delay * 0.5), 0, 1);
                                if (localU <= 0 || localU >= 1) continue;

                                const origin = sampleStrand(STRANDS[pt.strand], pt.theta, cx, cy, sim.waveTime, breath, 0.84);
                                const travel = easeOutCubic(localU) * sim.baseRadius * pt.driftDist;
                                const ang = pt.driftAngle + pt.swirl * localU * 0.5;
                                const x = origin.x + Math.cos(ang) * travel;
                                const y = origin.y + Math.sin(ang) * travel - localU * 14;

                                const fadeIn = clamp(localU * 5.0, 0, 1);
                                const fadeOut = Math.pow(1 - localU, 1.7);
                                const alpha = fadeIn * fadeOut * 0.92;
                                if (alpha <= 0.01) continue;

                                const rad = pt.size * (3.2 - localU * 1.6);
                                const rgb = pt.useAccent ? curAccent : curSecondary;
                                const g = ctx.createRadialGradient(x, y, 0, x, y, rad);
                                g.addColorStop(0, rgba([255, 255, 255], alpha));
                                g.addColorStop(0.35, rgba(rgb, alpha * 0.8));
                                g.addColorStop(1, rgba(rgb, 0));
                                ctx.fillStyle = g;
                                ctx.beginPath();
                                ctx.arc(x, y, rad, 0, Math.PI * 2);
                                ctx.fill();
                            }
                        } else if (sim.type === 'expansion') {
                            // Onda de choque harmônica radial e partículas lançadas para fora
                            const m = TRANSITION_CURVES.expansion.coreMotion(u);
                            const ringR = sim.baseRadius * (0.95 + m * (maxReach / sim.baseRadius) * 1.4);
                            const ringAlpha = Math.sin(clamp(u, 0, 1) * Math.PI) * Math.pow(1 - u, 1.15);

                            if (ringAlpha > 0.01) {
                                ctx.beginPath();
                                ctx.arc(cx, cy, ringR, 0, Math.PI * 2);
                                ctx.strokeStyle = rgba(curSecondary, ringAlpha * 0.45);
                                ctx.lineWidth = 10 * ringAlpha + 1;
                                ctx.stroke();

                                ctx.beginPath();
                                ctx.arc(cx, cy, ringR, 0, Math.PI * 2);
                                ctx.strokeStyle = rgba(curAccent, ringAlpha * 0.85);
                                ctx.lineWidth = 1.6;
                                ctx.stroke();
                            }

                            for (const pt of DISPERSE_PARTICLES) {
                                const burst = easeOutExpo(u) * maxReach * (0.65 + pt.driftDist * 0.55);
                                const r = sim.baseRadius + burst;
                                const x = cx + Math.cos(pt.theta) * r;
                                const y = cy + Math.sin(pt.theta) * r;
                                const prevR = Math.max(sim.baseRadius * 0.8, r - 26 * (1 - u));
                                const px = cx + Math.cos(pt.theta) * prevR;
                                const py = cy + Math.sin(pt.theta) * prevR;

                                const alpha = clamp(u * 4, 0, 1) * Math.pow(1 - u, 1.6) * 0.85;
                                if (alpha <= 0.01) continue;

                                ctx.beginPath();
                                ctx.moveTo(px, py);
                                ctx.lineTo(x, y);
                                ctx.strokeStyle = rgba(pt.useAccent ? curAccent : curSecondary, alpha);
                                ctx.lineWidth = pt.size * 0.9;
                                ctx.stroke();
                            }
                        } else {
                            // Collapse: singularidade central concentra luz e extingue-se com precisão em 0%
                            const m = TRANSITION_CURVES.collapse.coreMotion(u);
                            const coreGlow = Math.sin(clamp(u / 0.92, 0, 1) * Math.PI);
                            const extinguish = clamp(1 - Math.max(0, u - 0.78) / 0.20, 0, 1);
                            const singAlpha = coreGlow * extinguish;

                            if (singAlpha > 0.01) {
                                const singR = lerp(sim.baseRadius * 0.55, 18, m) * (0.6 + 0.5 * extinguish);
                                const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, singR);
                                g.addColorStop(0, rgba([255, 255, 255], singAlpha * 0.95));
                                g.addColorStop(0.28, rgba(curAccent, singAlpha * 0.72));
                                g.addColorStop(0.65, rgba(curSecondary, singAlpha * 0.25));
                                g.addColorStop(1, rgba(curSecondary, 0));
                                ctx.fillStyle = g;
                                ctx.beginPath();
                                ctx.arc(cx, cy, singR, 0, Math.PI * 2);
                                ctx.fill();
                            }

                            // Partículas puxadas com precisão para o ponto central
                            for (const pt of DISPERSE_PARTICLES) {
                                const r = sim.baseRadius * (1.15 - easeInCubic(u) * 1.15) * (0.75 + pt.driftDist * 0.25);
                                if (r <= 1) continue;
                                const ang = pt.theta + pt.swirl * m * 0.4;
                                const x = cx + Math.cos(ang) * r;
                                const y = cy + Math.sin(ang) * r;
                                const alpha = clamp(u * 4, 0, 1) * Math.pow(1 - u, 1.35) * 0.78;
                                if (alpha <= 0.01) continue;

                                const rad = pt.size * 2.2 * (1 - u * 0.65);
                                const g = ctx.createRadialGradient(x, y, 0, x, y, rad);
                                g.addColorStop(0, rgba([255, 255, 255], alpha));
                                g.addColorStop(0.4, rgba(curAccent, alpha * 0.7));
                                g.addColorStop(1, rgba(curAccent, 0));
                                ctx.fillStyle = g;
                                ctx.beginPath();
                                ctx.arc(x, y, rad, 0, Math.PI * 2);
                                ctx.fill();
                            }
                        }
                    }

                    ctx.restore();
                }

                options.onFrame?.({
                    progress: u,
                    type: sim.type,
                    durationMs: sim.durationMs,
                    playing: sim.playing
                });

                rafId = null;
                if (!destroyed && !document.hidden) {
                    rafId = requestAnimationFrame(animate);
                }
            }

            function start() {
                if (destroyed || rafId !== null || document.hidden) return;
                sim.lastTime = performance.now();
                rafId = requestAnimationFrame(animate);
            }

            function onPointerDown() {
                if (sim.progress < 0.1) {
                    sim.clickPulse = 1.0;
                }
            }

            function onVisibility() {
                if (document.hidden) {
                    cancelAnimationFrame(rafId);
                    rafId = null;
                } else {
                    start();
                }
            }

            canvas.addEventListener('pointerdown', onPointerDown);
            document.addEventListener('visibilitychange', onVisibility);

            if (typeof ResizeObserver === 'function') {
                resizeObserver = new ResizeObserver(resize);
                resizeObserver.observe(canvas);
            } else {
                window.addEventListener('resize', resize);
            }

            resize();
            start();

            return {
                curves: TRANSITION_CURVES,
                setType(type) {
                    if (!TRANSITION_CURVES[type]) return;
                    sim.type = type;
                    sim.durationMs = TRANSITION_CURVES[type].defaultMs;
                    sim.playing = false;
                    sim.progress = 0;
                    sim.clickPulse = 0.65;
                },
                setDuration(ms) {
                    sim.durationMs = clamp(Number(ms) || 1000, 250, 4000);
                },
                play() {
                    if (sim.progress >= 0.99) sim.progress = 0;
                    sim.playing = true;
                },
                reset() {
                    sim.playing = false;
                    sim.progress = 0;
                    sim.clickPulse = 0.55;
                },
                scrub(u) {
                    sim.playing = false;
                    sim.progress = clamp(Number(u) || 0, 0, 1);
                },
                refreshColors() {
                    targetAccent = readThemeRgb('--accent-hex', '38bdf8');
                    targetSecondary = readThemeRgb('--secondary-hex', '8b5cf6');
                },
                destroy() {
                    destroyed = true;
                    cancelAnimationFrame(rafId);
                    resizeObserver?.disconnect();
                    window.removeEventListener('resize', resize);
                    canvas.removeEventListener('pointerdown', onPointerDown);
                    document.removeEventListener('visibilitychange', onVisibility);
                }
            };
        }

        // =========================================================================
        // ORQUESTRAÇÃO DO BRANDBOOK INTERATIVO
