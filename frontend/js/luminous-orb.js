/* Shared filament orb used by dashboard, immersion, and boot welcome. */
export function mountLuminousOrb(svgEl, options = {}) {
    if (!svgEl) return { setState() {}, setAudioLevel() {}, setSpeechLevel() {}, setPreset() {}, refreshColors() {}, syncMotion() {}, resize() {}, ping() {}, burst() {}, destroy() {} };
    const canvas = document.createElement("canvas");
    canvas.className = "oros-core-canvas";
    canvas.style.cssText = "position:absolute;left:50%;top:50%;width:150%;height:150%;transform:translate(-50%,-50%);display:block;touch-action:none;z-index:2;";
    canvas.setAttribute("role", svgEl.getAttribute("role") || "img");
    canvas.setAttribute("aria-label", "Orbe luminoso do O.R.O.S.");
    svgEl.style.display = "none";
    svgEl.parentNode?.insertBefore(canvas, svgEl.nextSibling);
    const ctx = canvas.getContext("2d");
    const frame = canvas.parentElement;
    if (frame) {
        frame.style.background = "none";
        frame.style.border = "none";
        frame.style.overflow = "visible";
        if (getComputedStyle(frame).position === "static") frame.style.position = "relative";
    }
    function themeRgb(name, fallback) {
        const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
        const match = /^#([0-9a-f]{6})$/i.exec(value);
        const hex = match ? match[1] : fallback;
        return [0, 2, 4].map((offset) => parseInt(hex.slice(offset, offset + 2), 16));
    }
    let accent = themeRgb("--accent-hex", "38bdf8");
    let secondary = themeRgb("--secondary-hex", "8b5cf6");
    const color = (rgb, alpha) => `rgba(${rgb.join(",")},${Math.max(0, Math.min(1, alpha)).toFixed(3)})`;
    let curAccent = accent.slice();
    let curSecondary = secondary.slice();
    function targetColors() {
        return { a: accent, b: secondary };
    }
    let rafId = null;
    let destroyed = false;
    let pointerDown = null;
    let observer = null;
    if (!ctx) return { destroy() { canvas.remove(); svgEl.style.display = ""; } };
        // Configurações de dinâmica e velocidade para cada estado cognitivo
        const STATES = {
            idle: {
                speed: 0.45,
                waveAmp: 0.78,
                voiceMod: 0.08,
                speakIntensity: 0.0,
                radiusScale: 0.96,
                glowIntensity: 1.2
            },
            listening: {
                speed: 0.62,
                waveAmp: 0.86,
                voiceMod: 0.24,
                speakIntensity: 0.0,
                radiusScale: 0.98,
                glowIntensity: 1.3
            },
            processing: {
                speed: 1.45,
                waveAmp: 0.96,
                voiceMod: 0.25,
                speakIntensity: 0.0,
                radiusScale: 1.02,
                glowIntensity: 1.4
            },
            speaking: {
                speed: 0.58,
                waveAmp: 0.94,
                voiceMod: 0.65,
                speakIntensity: 1.0,
                radiusScale: 1.0,
                glowIntensity: 1.35
            }
        };

        // Estado global da simulação e valores interpolados
        const sim = {
            width: 0,
            height: 0,
            dpr: Math.min(window.devicePixelRatio || 1, 2),
            baseRadius: 185,
            state: 'idle',
            time: 0,
            waveTime: 0,
            meshWaveTime: 0,
            lastTime: performance.now(),
            clickPulse: 0,
            pointer: { x: 0, y: 0, active: false },
            vocal: { env: 0, formant: 0.5 },
            inputLevel: 0,
            speechLevel: 0,
            targetInputLevel: 0,
            targetSpeechLevel: 0,
            lastInputAt: 0,
            lastSpeechAt: 0,
            pitchHz: 0,
            cur: {
                speed: STATES.idle.speed,
                            waveAmp: STATES.idle.waveAmp,
                voiceMod: STATES.idle.voiceMod,
                speakIntensity: STATES.idle.speakIntensity,
                procIntensity: 0.0,
                radiusScale: STATES.idle.radiusScale,
                glowIntensity: STATES.idle.glowIntensity
            }
        };

        // 16 filamentos ultrafinos e orgânicos com níveis variados de brilho
        const STRANDS = [
            { isLoop: true, radiusOffset: -4,  freqA: 3, freqB: 2, freqC: 5, speedA: 0.34,  speedB: -0.44, speedC: 0.64,  phaseA: 0.3, phaseB: 2.1, ampA: 18.5, ampB: 10.5, ampC: 3.6, tilt: 0.25, squash: 0.94, width: 0.72, alpha: 1.18 },
            { isLoop: true, radiusOffset: 6,   freqA: 2, freqB: 4, freqC: 3, speedA: -0.36, speedB: 0.50,  speedC: -0.58, phaseA: 1.8, phaseB: 3.9, ampA: 17.0, ampB: 9.8,  ampC: 3.4, tilt: 1.35, squash: 0.93, width: 0.66, alpha: 0.76 },
            { isLoop: true, radiusOffset: -11, freqA: 4, freqB: 2, freqC: 5, speedA: 0.30,  speedB: -0.52, speedC: 0.48,  phaseA: 4.1, phaseB: 0.7, ampA: 15.5, ampB: 9.2,  ampC: 3.0, tilt: 2.25, squash: 0.96, width: 0.58, alpha: 0.36 },
            { isLoop: true, radiusOffset: 12,  freqA: 3, freqB: 5, freqC: 2, speedA: -0.28, speedB: 0.42,  speedC: -0.46, phaseA: 5.2, phaseB: 2.4, ampA: 14.0, ampB: 8.2,  ampC: 2.8, tilt: 0.82, squash: 0.95, width: 0.54, alpha: 0.22 },
            { isLoop: true, radiusOffset: 0,   freqA: 2, freqB: 3, freqC: 4, speedA: 0.24,  speedB: -0.34, speedC: 0.54,  phaseA: 2.9, phaseB: 5.1, ampA: 19.5, ampB: 8.0,  ampC: 2.6, tilt: 1.90, squash: 0.92, width: 0.52, alpha: 0.50 },
            { isLoop: false, radiusOffset: 3,  freqA: 3, freqB: 5, freqC: 2, speedA: 0.40,  speedB: -0.58, speedC: 0.46,  phaseA: 1.2, phaseB: 4.0, ampA: 16.5, ampB: 8.5,  ampC: 3.4, tilt: 0.55, squash: 0.95, width: 0.70, alpha: 1.02 },
            { isLoop: false, radiusOffset: -7, freqA: 2, freqB: 4, freqC: 5, speedA: -0.34, speedB: 0.54,  speedC: -0.66, phaseA: 3.3, phaseB: 1.6, ampA: 16.0, ampB: 8.8,  ampC: 3.0, tilt: 1.75, squash: 0.94, width: 0.62, alpha: 0.62 },
            { isLoop: false, radiusOffset: 10, freqA: 4, freqB: 2, freqC: 3, speedA: 0.44,  speedB: -0.42, speedC: 0.60,  phaseA: 2.6, phaseB: 4.9, ampA: 14.5, ampB: 9.0,  ampC: 2.8, tilt: 2.65, squash: 0.96, width: 0.58, alpha: 0.30 },
            { isLoop: false, radiusOffset: -12,freqA: 3, freqB: 4, freqC: 5, speedA: -0.42, speedB: 0.60,  speedC: -0.50, phaseA: 0.8, phaseB: 2.8, ampA: 13.5, ampB: 7.5,  ampC: 3.0, tilt: 1.10, squash: 0.95, width: 0.54, alpha: 0.18 },
            { isLoop: true, radiusOffset: -15, freqA: 3, freqB: 4, freqC: 2, speedA: 0.29,  speedB: -0.46, speedC: 0.52,  phaseA: 0.9, phaseB: 3.4, ampA: 15.0, ampB: 8.6,  ampC: 2.9, tilt: 0.42, squash: 0.95, width: 0.56, alpha: 0.44 },
            { isLoop: true, radiusOffset: 15,  freqA: 2, freqB: 5, freqC: 3, speedA: -0.32, speedB: 0.48,  speedC: -0.56, phaseA: 2.4, phaseB: 5.3, ampA: 16.2, ampB: 8.4,  ampC: 3.1, tilt: 2.05, squash: 0.93, width: 0.52, alpha: 0.28 },
            { isLoop: true, radiusOffset: -2,  freqA: 4, freqB: 3, freqC: 5, speedA: 0.38,  speedB: -0.40, speedC: 0.62,  phaseA: 4.7, phaseB: 1.2, ampA: 17.8, ampB: 9.4,  ampC: 3.2, tilt: 1.52, squash: 0.94, width: 0.64, alpha: 0.86 },
            { isLoop: true, radiusOffset: 8,   freqA: 3, freqB: 2, freqC: 4, speedA: -0.26, speedB: 0.38,  speedC: -0.48, phaseA: 5.8, phaseB: 2.9, ampA: 18.2, ampB: 7.8,  ampC: 2.7, tilt: 2.88, squash: 0.92, width: 0.60, alpha: 0.68 },
            { isLoop: true, radiusOffset: -9,  freqA: 2, freqB: 3, freqC: 5, speedA: 0.42,  speedB: -0.54, speedC: 0.44,  phaseA: 1.5, phaseB: 4.4, ampA: 14.8, ampB: 9.5,  ampC: 2.9, tilt: 0.95, squash: 0.96, width: 0.50, alpha: 0.34 },
            { isLoop: true, radiusOffset: 13,  freqA: 4, freqB: 5, freqC: 2, speedA: -0.35, speedB: 0.45,  speedC: -0.52, phaseA: 3.8, phaseB: 0.4, ampA: 13.8, ampB: 8.0,  ampC: 2.5, tilt: 1.22, squash: 0.95, width: 0.48, alpha: 0.20 },
            { isLoop: true, radiusOffset: 1,   freqA: 3, freqB: 4, freqC: 3, speedA: 0.31,  speedB: -0.37, speedC: 0.58,  phaseA: 2.1, phaseB: 3.7, ampA: 16.8, ampB: 9.0,  ampC: 3.3, tilt: 2.48, squash: 0.94, width: 0.68, alpha: 0.94 }
        ];

        // Filamentos extras (determinísticos) para um fundo mais denso
        (function addExtraStrands() {
            let seed = 7;
            const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
            for (let i = 0; i < 14; i++) {
                const dir = rnd() > 0.5 ? 1 : -1;
                STRANDS.push({
                    isLoop: true,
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

        // Partículas brilhantes que correm pelos filamentos (aceleram ao processar)
        const SPARKS = Array.from({ length: 70 }, (_, i) => ({
            strand: Math.floor(Math.random() * STRANDS.length),
            theta: Math.random() * Math.PI * 2,
            speed: (0.25 + Math.random() * 0.55) * (Math.random() > 0.5 ? 1 : -1),
            size: 0.9 + Math.random() * 1.8,
            phase: Math.random() * 6.28,
            rate: 1.5 + Math.random() * 5
        }));

        function drawSparks(dt, t, radialScale, voicePulse, cx, cy) {
            const boost = 1 + sim.cur.procIntensity * 7;
            for (const sp of SPARKS) {
                sp.theta = (sp.theta + sp.speed * dt * boost + Math.PI * 2) % (Math.PI * 2);
                const p = sampleStrand(STRANDS[sp.strand], sp.theta, cx, cy, sim.time, sim.waveTime, voicePulse, radialScale);
                const tw = Math.pow(0.5 + 0.5 * Math.sin(t * sp.rate + sp.phase), 2.2);
                const a = (0.25 + 0.75 * tw) * Math.min(1.3, sim.cur.glowIntensity);
                const rad = sp.size * (1 + sim.cur.procIntensity * 0.5) * 3.2;
                const g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, rad);
                g.addColorStop(0, color([255, 255, 255], a));
                g.addColorStop(0.25, color(curAccent, a * 0.85));
                g.addColorStop(1, color(curAccent, 0));
                ctx.fillStyle = g;
                ctx.beginPath();
                ctx.arc(p.x, p.y, rad, 0, Math.PI * 2);
                ctx.fill();
            }
        }

        function lerp(a, b, t) {
            return a + (b - a) * t;
        }

        let drawingScale = 1;
        function resize() {
            const width = canvas.clientWidth;
            const height = canvas.clientHeight;
            drawingScale = options.densityReferenceSize
                ? Math.max(1, Math.min(width, height) / options.densityReferenceSize)
                : 1;
            sim.width = width / drawingScale;
            sim.height = height / drawingScale;
            canvas.width = Math.floor(width * sim.dpr);
            canvas.height = Math.floor(height * sim.dpr);
            ctx.setTransform(sim.dpr * drawingScale, 0, 0, sim.dpr * drawingScale, 0, 0);

            const minDim = Math.min(sim.width, sim.height);
            sim.baseRadius = minDim * 0.30;
        }

        // Calcula um ponto (x, y) ao longo de um filamento externo
        function sampleStrand(w, theta, cx, cy, t, wt, voicePulse, radialScale) {
            const ampScale = sim.cur.waveAmp * (1 + voicePulse * 0.45 + sim.clickPulse * 0.28);

            const wA = Math.sin(theta * w.freqA + wt * w.speedA + w.phaseA) * w.ampA;
            const wB = Math.cos(theta * w.freqB + wt * w.speedB + w.phaseB) * w.ampB;
            const wC = Math.sin(theta * w.freqC + wt * w.speedC) * w.ampC * (0.45 + voicePulse * 0.75);

            // Ondulações nas cordas respondem à intensidade e ao tom da fala.
            let timbreWave = 0;
            if (sim.vocal.env > 0.002 || sim.inputLevel > 0.002) {
                const pitchFactor = 0.7 + sim.vocal.formant * 0.9;
                const baseHarm = 7 + (w.freqA % 4) * 2;
                const midHarm = baseHarm + 4 + (w.freqB % 3) * 2;
                const highHarm = midHarm + 6;

                const antinode = 0.28 + 0.72 * Math.pow(0.5 + 0.5 * Math.sin(theta * 2 + w.phaseA + t * 1.5), 1.35);

                const h1 = Math.sin(theta * baseHarm + t * 17.5 * pitchFactor + w.phaseA * 3) * 6.4;
                const h2 = Math.sin(theta * midHarm - t * 26.0 * pitchFactor + w.phaseB * 2) * (3.8 * (0.55 + sim.vocal.formant * 0.75));
                const h3 = Math.cos(theta * highHarm + t * 38.0 * pitchFactor + w.phaseA) * (1.9 * sim.vocal.formant);

                const bandWeight = 0.65 + 0.45 * Math.min(1.2, w.alpha);
                timbreWave = (h1 + h2 + h3) * antinode * bandWeight * Math.max(sim.vocal.env, sim.inputLevel) * 1.25;
            }

            const r = sim.baseRadius * radialScale + w.radiusOffset + (wA + wB + wC) * ampScale + timbreWave;

            const cosRel = Math.cos(theta - w.tilt);
            const sinRel = Math.sin(theta - w.tilt);
            const lx = cosRel * r;
            const ly = sinRel * r * w.squash;

            const cosT = Math.cos(w.tilt);
            const sinT = Math.sin(w.tilt);
            let x = cx + (lx * cosT - ly * sinT);
            let y = cy + (lx * sinT + ly * cosT);

            if (sim.pointer.active) {
                const dx = sim.pointer.x - x;
                const dy = sim.pointer.y - y;
                const dist = Math.hypot(dx, dy);
                if (dist < 145) {
                    const pull = (1 - dist / 145) * 11;
                    x += (dx / (dist || 1)) * pull;
                    y += (dy / (dist || 1)) * pull;
                }
            }

            return { x, y };
        }

        // Malha quadriculada confinada aos arredores, conectando fisicamente as linhas entre si
        function drawGridMesh(allPts, cx, cy, t, glowMult, procIntensity, meshWaveTime) {
            const SAMPLES = allPts[0].length;
            const STEP = 3;
            const COLS = Math.floor(SAMPLES / STEP);
            const SUB_RINGS = [0.2, 0.4, 0.6, 0.8];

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
                columns[c] = { inner, outer };
            }

            const pulse = 0.9 + 0.1 * Math.sin(t * 1.3);
            const alphaBase = Math.min(0.48, 0.31 * glowMult * pulse);

            ctx.lineCap = 'round';
            ctx.lineJoin = 'round';

            ctx.beginPath();
            for (let c = 0; c < COLS; c++) {
                const col = columns[c];
                ctx.moveTo(col.inner.x, col.inner.y);
                ctx.lineTo(col.outer.x, col.outer.y);
            }

            for (let r = 0; r < SUB_RINGS.length; r++) {
                const frac = SUB_RINGS[r];
                for (let c = 0; c < COLS; c++) {
                    const col = columns[c];
                    const x = col.inner.x + (col.outer.x - col.inner.x) * frac;
                    const y = col.inner.y + (col.outer.y - col.inner.y) * frac;
                    if (c === 0) ctx.moveTo(x, y);
                    else ctx.lineTo(x, y);
                }
                const first = columns[0];
                ctx.lineTo(
                    first.inner.x + (first.outer.x - first.inner.x) * frac,
                    first.inner.y + (first.outer.y - first.inner.y) * frac
                );
            }

            ctx.strokeStyle = color(curSecondary, alphaBase * 0.35);
            ctx.lineWidth = 2.2;
            ctx.stroke();

            ctx.strokeStyle = color(curAccent, alphaBase);
            ctx.lineWidth = 0.65;
            ctx.stroke();

            // Onda brilhante de energia percorrendo a malha durante Processando
            if (procIntensity > 0.004) {
                const TWO_PI = Math.PI * 2;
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
                    const theta = (c / COLS) * TWO_PI;
                    const w1 = waveStrengthAt(theta, primaryAngle);
                    const w2 = waveStrengthAt(theta, secondaryAngle) * 0.62;
                    const energy = Math.min(1, Math.max(w1, w2)) * procIntensity;

                    if (energy <= 0.025) continue;

                    const col = columns[c];
                    const nextCol = columns[(c + 1) % COLS];

                    ctx.beginPath();
                    ctx.moveTo(col.inner.x, col.inner.y);
                    ctx.lineTo(col.outer.x, col.outer.y);

                    for (let r = 0; r < SUB_RINGS.length; r++) {
                        const frac = SUB_RINGS[r];
                        const x1 = col.inner.x + (col.outer.x - col.inner.x) * frac;
                        const y1 = col.inner.y + (col.outer.y - col.inner.y) * frac;
                        const x2 = nextCol.inner.x + (nextCol.outer.x - nextCol.inner.x) * frac;
                        const y2 = nextCol.inner.y + (nextCol.outer.y - nextCol.inner.y) * frac;
                        ctx.moveTo(x1, y1);
                        ctx.lineTo(x2, y2);
                    }

                    ctx.strokeStyle = color(curSecondary, energy * 0.42 * glowMult);
                    ctx.lineWidth = 2.6 + energy * 2.4;
                    ctx.stroke();

                    ctx.strokeStyle = color(curAccent, Math.min(1, energy * 1.15 * glowMult));
                    ctx.lineWidth = 1.1 + energy * 1.2;
                    ctx.stroke();
                }
            }
        }

        // Desenha um filamento ultrafino contínuo
        function drawStrand(w, pts, t) {
            const pulse = 0.92 + 0.08 * Math.sin(t * 0.9 + w.phaseA);
            const level = Math.max(0.48, w.alpha) * sim.cur.glowIntensity * pulse;
            const coreLevel = Math.pow(Math.min(1.3, level), 1.45);
            const SAMPLES = pts.length;

            ctx.lineCap = 'round';
            ctx.lineJoin = 'round';

            ctx.beginPath();
            const firstMidX = (pts[SAMPLES - 1].x + pts[0].x) * 0.5;
            const firstMidY = (pts[SAMPLES - 1].y + pts[0].y) * 0.5;
            ctx.moveTo(firstMidX, firstMidY);

            for (let i = 0; i < SAMPLES; i++) {
                const p = pts[i];
                const next = pts[(i + 1) % SAMPLES];
                ctx.quadraticCurveTo(p.x, p.y, (p.x + next.x) * 0.5, (p.y + next.y) * 0.5);
            }
            ctx.closePath();

            ctx.strokeStyle = color(curSecondary, Math.min(0.32, 0.18 * level));
            ctx.lineWidth = (3.4 + level * 1.2) * w.width;
            ctx.stroke();

            ctx.strokeStyle = color(curAccent, Math.min(0.88, 0.64 * level));
            ctx.lineWidth = (1.1 + level * 0.30) * w.width;
            ctx.stroke();

            ctx.strokeStyle = color(curAccent, Math.min(1, 0.95 * coreLevel));
            ctx.lineWidth = 0.52 * w.width;
            ctx.stroke();
        }

        function animate(now) {
            const dt = Math.min(0.05, Math.max(0, (now - sim.lastTime) / 1000));
            sim.lastTime = now;
            sim.time += dt;

            // Amortecimento exponencial suave (~1.5s) para transições orgânicas entre estados
            const smoothSlow = 1 - Math.exp(-1.55 * dt);
            const smoothMed  = 1 - Math.exp(-2.10 * dt);

            const target = STATES[sim.state];
            sim.cur.speed = lerp(sim.cur.speed, target.speed, smoothSlow);
            sim.cur.waveAmp = lerp(sim.cur.waveAmp, target.waveAmp, smoothMed);
            sim.cur.voiceMod = lerp(sim.cur.voiceMod, target.voiceMod, smoothMed);
            sim.cur.speakIntensity = lerp(sim.cur.speakIntensity, target.speakIntensity, smoothMed);
            sim.cur.procIntensity = lerp(sim.cur.procIntensity, sim.state === 'processing' ? 1.0 : 0.0, smoothMed);
            sim.cur.radiusScale = lerp(sim.cur.radiusScale, target.radiusScale, smoothSlow);
            sim.cur.glowIntensity = lerp(sim.cur.glowIntensity, target.glowIntensity, smoothSlow);

            const tc = targetColors();
            const kc = 1 - Math.exp(-3.2 * dt);
            for (let i = 0; i < 3; i++) {
                curAccent[i] = lerp(curAccent[i], tc.a[i], kc);
                curSecondary[i] = lerp(curSecondary[i], tc.b[i], kc);
            }
            sim.clickPulse = Math.max(0, sim.clickPulse - dt * 1.6);
            if (performance.now() - sim.lastInputAt > 180) sim.targetInputLevel = 0;
            if (performance.now() - sim.lastSpeechAt > 180) sim.targetSpeechLevel = 0;
            sim.inputLevel = lerp(sim.inputLevel, sim.targetInputLevel, 1 - Math.exp(-(sim.targetInputLevel > sim.inputLevel ? 24 : 9) * dt));
            sim.speechLevel = lerp(sim.speechLevel, sim.targetSpeechLevel, 1 - Math.exp(-(sim.targetSpeechLevel > sim.speechLevel ? 24 : 9) * dt));

            // Tempos acumulados contínuos (evitam saltos de fase ao trocar de modo)
            sim.waveTime += dt * sim.cur.speed;
            sim.meshWaveTime += dt * (2.6 + sim.cur.procIntensity * 3.2);

            // A amplitude da voz real define a vibração dos filamentos.
            const targetVocalEnv = sim.speechLevel;
            sim.vocal.env = lerp(sim.vocal.env, targetVocalEnv, 1 - Math.exp(-14 * dt));
            const normalizedPitch = sim.pitchHz ? Math.max(0, Math.min(1, (sim.pitchHz - 75) / 375)) : 0.45;
            sim.vocal.formant = lerp(sim.vocal.formant, normalizedPitch, 1 - Math.exp(-10 * dt));
            const inputPulse = sim.state === "listening" ? sim.inputLevel : 0;
            const voicePulse = Math.max(inputPulse, sim.vocal.env);

            const breath = 1 + Math.sin(sim.time * 1.4) * 0.012;
            const radialScale = sim.cur.radiusScale * breath + voicePulse * 0.045 + sim.clickPulse * 0.025;

            const cx = sim.width * 0.5;
            const cy = sim.height * 0.5;

            ctx.clearRect(0, 0, sim.width, sim.height);

            // Calcula os pontos dos 16 filamentos
            const SAMPLES = 180;
            const allPts = new Array(STRANDS.length);
            for (let s = 0; s < STRANDS.length; s++) {
                const w = STRANDS[s];
                const pts = new Array(SAMPLES);
                for (let i = 0; i < SAMPLES; i++) {
                    const theta = (i / SAMPLES) * Math.PI * 2;
                    pts[i] = sampleStrand(w, theta, cx, cy, sim.time, sim.waveTime, voicePulse, radialScale);
                }
                allPts[s] = pts;
            }

            // Linhas e malha em mistura aditiva
            ctx.save();
            ctx.globalCompositeOperation = 'lighter';

            drawGridMesh(allPts, cx, cy, sim.time, sim.cur.glowIntensity, sim.cur.procIntensity, sim.meshWaveTime);

            for (let i = 0; i < STRANDS.length; i++) {
                drawStrand(STRANDS[i], allPts[i], sim.time);
            }
            drawSparks(dt, sim.time, radialScale, voicePulse, cx, cy);


            ctx.restore();

            rafId = null;
            if (!destroyed && !document.hidden) rafId = requestAnimationFrame(animate);
        }

        function setState(newState) {
            if (!STATES[newState]) return;
            sim.state = newState;
            if (newState !== "listening") sim.inputLevel = 0;
            if (newState !== "speaking") sim.speechLevel = 0;
        }


    function start() {
        if (destroyed || rafId !== null || document.hidden) return;
        sim.lastTime = performance.now();
        rafId = requestAnimationFrame(animate);
    }
    function onVisibility() {
        if (document.hidden) { cancelAnimationFrame(rafId); rafId = null; }
        else start();
    }
    function onPointerDown(event) {
        pointerDown = { x: event.clientX, y: event.clientY };
        sim.clickPulse = 1;
    }
    function onPointerUp(event) {
        if (pointerDown && Math.hypot(event.clientX - pointerDown.x, event.clientY - pointerDown.y) < 8) options.onClick?.();
        pointerDown = null;
    }
    function onPointerMove(event) {
        const rect = canvas.getBoundingClientRect();
        sim.pointer.x = (event.clientX - rect.left) * sim.width / (rect.width || canvas.clientWidth || 1);
        sim.pointer.y = (event.clientY - rect.top) * sim.height / (rect.height || canvas.clientHeight || 1);
        sim.pointer.active = event.clientX >= rect.left && event.clientX <= rect.right && event.clientY >= rect.top && event.clientY <= rect.bottom;
    }
    function onVoiceLevel(event) {
        const { source, level, pitchHz } = event.detail || {};
        if (source === "input") setAudioLevel(level);
        if (source === "output") setSpeechLevel(level, pitchHz);
    }
    function setAudioLevel(level) {
        sim.targetInputLevel = sim.state === "listening" ? Math.max(0, Math.min(1, Number(level) || 0)) : 0;
        sim.lastInputAt = performance.now();
    }
    function setSpeechLevel(level, pitchHz = 0) {
        sim.targetSpeechLevel = sim.state === "speaking" ? Math.max(0, Math.min(1, Number(level) || 0)) : 0;
        sim.pitchHz = Math.max(0, Number(pitchHz) || 0);
        sim.lastSpeechAt = performance.now();
    }
    canvas.addEventListener("pointerdown", onPointerDown);
    canvas.addEventListener("pointerup", onPointerUp);
    canvas.addEventListener("pointermove", onPointerMove);
    canvas.addEventListener("pointerleave", () => { sim.pointer.active = false; });
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("oros:voice-level", onVoiceLevel);
    if (typeof ResizeObserver === "function") {
        observer = new ResizeObserver(resize);
        observer.observe(canvas);
    }
    resize();
    const MAP = { communicating: "speaking", speaking: "speaking", thinking: "processing", executing: "processing", listening: "listening" };
    setState(MAP[options.initialState] || "idle");
    curAccent = targetColors().a.slice();
    curSecondary = targetColors().b.slice();
    start();
    return {
        setState(state) { setState(MAP[state] || "idle"); },
        setAudioLevel,
        setSpeechLevel,
        setPreset() {}, refreshColors() {
            accent = themeRgb("--accent-hex", "38bdf8");
            secondary = themeRgb("--secondary-hex", "8b5cf6");
        }, syncMotion: start, resize,
        ping() { sim.clickPulse = 1; }, burst(power = 1) { sim.clickPulse = Math.max(sim.clickPulse, Math.min(1.5, power)); },
        destroy() {
            destroyed = true;
            cancelAnimationFrame(rafId);
            observer?.disconnect();
            document.removeEventListener("visibilitychange", onVisibility);
            window.removeEventListener("oros:voice-level", onVoiceLevel);
            canvas.remove();
            svgEl.style.display = "";
        }
    };
}
