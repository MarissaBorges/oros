import React, { useEffect, useRef } from 'react';
import { useCustomization } from '../../store/CustomizationContext';

function hexToRgbTuple(hex: string): [number, number, number] {
  const clean = hex.replace('#', '');
  if (clean.length !== 6) return [0, 240, 255];
  const n = parseInt(clean, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export const AnimatedBackgroundCanvas: React.FC = () => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const { config, activePack, resolvedAccentPrimary, resolvedAccentSecondary } = useCustomization();

  const stateRef = useRef({
    bg: config.background,
    intensity: config.backgroundIntensity,
    speed: config.animationSpeed,
    primary: hexToRgbTuple(resolvedAccentPrimary),
    secondary: hexToRgbTuple(resolvedAccentSecondary),
    voidBg: activePack.palette.bgVoid,
    isLight: activePack.mode === 'light',
    mouseX: 0.5,
    mouseY: 0.5,
  });

  useEffect(() => {
    stateRef.current.bg = config.background;
    stateRef.current.intensity = config.backgroundIntensity;
    stateRef.current.speed = config.animationSpeed;
    stateRef.current.primary = hexToRgbTuple(resolvedAccentPrimary);
    stateRef.current.secondary = hexToRgbTuple(resolvedAccentSecondary);
    stateRef.current.voidBg = activePack.palette.bgVoid;
    stateRef.current.isLight = activePack.mode === 'light';
  }, [
    config.background,
    config.backgroundIntensity,
    config.animationSpeed,
    resolvedAccentPrimary,
    resolvedAccentSecondary,
    activePack.palette.bgVoid,
    activePack.mode,
  ]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let width = window.innerWidth;
    let height = window.innerHeight;
    let dpr = Math.min(window.devicePixelRatio || 1, 2);

    const resize = () => {
      width = window.innerWidth;
      height = window.innerHeight;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    window.addEventListener('resize', resize);

    const onMouseMove = (e: MouseEvent) => {
      stateRef.current.mouseX = e.clientX / Math.max(1, width);
      stateRef.current.mouseY = e.clientY / Math.max(1, height);
    };
    window.addEventListener('mousemove', onMouseMove, { passive: true });

    const stars = Array.from({ length: 160 }, () => ({
      x: (Math.random() - 0.5) * 2,
      y: (Math.random() - 0.5) * 2,
      z: Math.random(),
      size: 0.6 + Math.random() * 1.6,
    }));

    const meshNodes = Array.from({ length: 62 }, () => ({
      x: Math.random(),
      y: Math.random(),
      vx: (Math.random() - 0.5) * 0.00045,
      vy: (Math.random() - 0.5) * 0.00045,
      r: 1.2 + Math.random() * 1.8,
    }));

    let rafId = 0;
    let time = 0;
    let last = performance.now();

    const render = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      const st = stateRef.current;
      time += dt * Math.max(0.1, st.speed);

      const [r1, g1, b1] = st.primary;
      const [r2, g2, b2] = st.secondary;
      const alpha = Math.max(0.08, st.intensity);
      const neutralRgb = st.isLight ? '15,23,42' : '255,255,255';

      ctx.fillStyle = st.voidBg;
      ctx.fillRect(0, 0, width, height);

      const mx = (st.mouseX - 0.5) * 32;
      const my = (st.mouseY - 0.5) * 32;

      if (st.bg === 'void-minimal') {
        const g = ctx.createRadialGradient(
          width * 0.5 + mx,
          height * 0.42 + my,
          10,
          width * 0.5,
          height * 0.5,
          Math.max(width, height) * 0.72
        );
        g.addColorStop(0, `rgba(${r1},${g1},${b1},${0.07 * alpha})`);
        g.addColorStop(0.5, `rgba(${r2},${g2},${b2},${0.03 * alpha})`);
        g.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, width, height);
      } else if (st.bg === 'swiss-dots') {
        const spacing = 32;
        const mousePx = st.mouseX * width;
        const mousePy = st.mouseY * height;
        for (let x = spacing * 0.5; x < width; x += spacing) {
          for (let y = spacing * 0.5; y < height; y += spacing) {
            const dist = Math.hypot(x - mousePx, y - mousePy);
            const ripple = Math.sin(dist * 0.025 - time * 2.4) * 0.5 + 0.5;
            const near = Math.max(0, 1 - dist / 240);
            const radius = 0.9 + near * 1.9 + ripple * 0.35;
            if (near > 0.15) {
              ctx.fillStyle = `rgba(${r1},${g1},${b1},${(0.2 + near * 0.65) * alpha})`;
            } else {
              ctx.fillStyle = `rgba(${neutralRgb},${(st.isLight ? 0.14 : 0.1) * alpha})`;
            }
            ctx.beginPath();
            ctx.arc(x, y, radius, 0, Math.PI * 2);
            ctx.fill();
          }
        }
      } else if (st.bg === 'cyber-horizon') {
        const horizonY = height * 0.46 + my * 0.5;
        // Sunset / horizon glow
        const glow = ctx.createRadialGradient(
          width * 0.5 + mx,
          horizonY,
          10,
          width * 0.5,
          horizonY,
          width * 0.55
        );
        glow.addColorStop(0, `rgba(${r1},${g1},${b1},${0.28 * alpha})`);
        glow.addColorStop(0.5, `rgba(${r2},${g2},${b2},${0.09 * alpha})`);
        glow.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = glow;
        ctx.fillRect(0, 0, width, height);

        // Horizon line
        ctx.strokeStyle = `rgba(${r1},${g1},${b1},${0.55 * alpha})`;
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.moveTo(0, horizonY);
        ctx.lineTo(width, horizonY);
        ctx.stroke();

        // Perspective vertical lines
        const vpX = width * 0.5 + mx * 1.6;
        ctx.strokeStyle = `rgba(${r2},${g2},${b2},${0.22 * alpha})`;
        ctx.lineWidth = 1;
        for (let i = -14; i <= 14; i++) {
          ctx.beginPath();
          ctx.moveTo(vpX + i * 32, horizonY);
          ctx.lineTo(vpX + i * 240, height + 20);
          ctx.stroke();
        }

        // Animated scrolling horizontal perspective lines
        const rows = 14;
        for (let r = 0; r < rows; r++) {
          const p = ((r / rows) + (time * 0.22) % (1 / rows)) % 1;
          const eased = p * p;
          const y = horizonY + eased * (height - horizonY + 20);
          ctx.strokeStyle = `rgba(${r1},${g1},${b1},${(0.08 + eased * 0.34) * alpha})`;
          ctx.beginPath();
          ctx.moveTo(0, y);
          ctx.lineTo(width, y);
          ctx.stroke();
        }
      } else if (st.bg === 'orbital-blueprint') {
        for (let i = 0; i < 95; i++) {
          const s = stars[i];
          const sx = (s.x * 0.5 + 0.5) * width + mx * s.z * 0.4;
          const sy = (s.y * 0.5 + 0.5) * height + my * s.z * 0.4;
          const twinkle = 0.25 + 0.55 * Math.sin(time * 1.4 + i);
          ctx.fillStyle = `rgba(${neutralRgb},${twinkle * 0.42 * alpha})`;
          ctx.beginPath();
          ctx.arc(sx, sy, s.size * 0.75, 0, Math.PI * 2);
          ctx.fill();
        }

        const rad = ctx.createRadialGradient(
          width * 0.55 + mx,
          height * 0.5 + my,
          20,
          width * 0.55,
          height * 0.5,
          Math.max(width, height) * 0.58
        );
        rad.addColorStop(0, `rgba(${r1},${g1},${b1},${0.13 * alpha})`);
        rad.addColorStop(0.45, `rgba(${r2},${g2},${b2},${0.06 * alpha})`);
        rad.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = rad;
        ctx.fillRect(0, 0, width, height);

        const step = 64;
        ctx.strokeStyle = `rgba(${neutralRgb},${0.03 * alpha})`;
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (let x = (mx * 0.25) % step; x < width; x += step) {
          ctx.moveTo(x, 0);
          ctx.lineTo(x, height);
        }
        for (let y = (my * 0.25) % step; y < height; y += step) {
          ctx.moveTo(0, y);
          ctx.lineTo(width, y);
        }
        ctx.stroke();

        const cx = width * 0.56 + mx * 0.6;
        const cy = height * 0.52 + my * 0.6;
        const baseR = Math.min(width, height) * 0.36;

        ctx.save();
        ctx.translate(cx, cy);
        [0.65, 0.92, 1.22, 1.52].forEach((mult, idx) => {
          ctx.save();
          ctx.rotate(time * (idx % 2 === 0 ? 0.08 : -0.055) + idx);
          ctx.strokeStyle =
            idx % 2 === 0
              ? `rgba(${r1},${g1},${b1},${(0.18 - idx * 0.025) * alpha})`
              : `rgba(${r2},${g2},${b2},${(0.16 - idx * 0.02) * alpha})`;
          ctx.lineWidth = idx === 1 ? 1.2 : 0.8;
          if (idx % 2 === 0) ctx.setLineDash([4, 10]);
          else ctx.setLineDash([]);
          ctx.beginPath();
          ctx.ellipse(0, 0, baseR * mult, baseR * mult * (0.58 + idx * 0.08), -0.32, 0, Math.PI * 2);
          ctx.stroke();

          ctx.setLineDash([]);
          ctx.strokeStyle = `rgba(${r1},${g1},${b1},${0.42 * alpha})`;
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.ellipse(0, 0, baseR * mult, baseR * mult * (0.58 + idx * 0.08), -0.32, 0.2, 0.72);
          ctx.stroke();
          ctx.restore();
        });
        ctx.restore();
      } else if (st.bg === 'starfield-warp') {
        const cx = width * 0.5 + mx * 1.8;
        const cy = height * 0.5 + my * 1.8;
        for (let i = 0; i < stars.length; i++) {
          const s = stars[i];
          s.z -= dt * 0.14 * Math.max(0.2, st.speed);
          if (s.z <= 0.02) {
            s.z = 1;
            s.x = (Math.random() - 0.5) * 2;
            s.y = (Math.random() - 0.5) * 2;
          }
          const k = 380 / s.z;
          const px = cx + s.x * k;
          const py = cy + s.y * k;
          if (px < -10 || px > width + 10 || py < -10 || py > height + 10) continue;
          const size = (1 - s.z) * 2.4 * s.size;
          const tint = i % 4 === 0 ? `${r1},${g1},${b1}` : i % 5 === 0 ? `${r2},${g2},${b2}` : neutralRgb;
          ctx.fillStyle = `rgba(${tint},${(1 - s.z) * 0.85 * alpha})`;
          ctx.beginPath();
          ctx.arc(px, py, Math.max(0.5, size), 0, Math.PI * 2);
          ctx.fill();
        }
      } else if (st.bg === 'neural-mesh') {
        const mousePx = st.mouseX * width;
        const mousePy = st.mouseY * height;

        for (let i = 0; i < meshNodes.length; i++) {
          const n = meshNodes[i];
          n.x += n.vx * Math.max(0.3, st.speed) * 60 * dt;
          n.y += n.vy * Math.max(0.3, st.speed) * 60 * dt;
          if (n.x < 0 || n.x > 1) n.vx *= -1;
          if (n.y < 0 || n.y > 1) n.vy *= -1;
        }

        for (let i = 0; i < meshNodes.length; i++) {
          const a = meshNodes[i];
          const ax = a.x * width;
          const ay = a.y * height;

          for (let j = i + 1; j < meshNodes.length; j++) {
            const b = meshNodes[j];
            const bx = b.x * width;
            const by = b.y * height;
            const d = Math.hypot(ax - bx, ay - by);
            if (d < 165) {
              const op = (1 - d / 165) * 0.24 * alpha;
              ctx.strokeStyle = `rgba(${r1},${g1},${b1},${op})`;
              ctx.lineWidth = 0.85;
              ctx.beginPath();
              ctx.moveTo(ax, ay);
              ctx.lineTo(bx, by);
              ctx.stroke();
            }
          }

          const dm = Math.hypot(ax - mousePx, ay - mousePy);
          if (dm < 190) {
            ctx.strokeStyle = `rgba(${r1},${g1},${b1},${(1 - dm / 190) * 0.5 * alpha})`;
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(ax, ay);
            ctx.lineTo(mousePx, mousePy);
            ctx.stroke();
          }

          ctx.fillStyle = `rgba(${i % 3 === 0 ? r1 : r2},${i % 3 === 0 ? g1 : g2},${i % 3 === 0 ? b1 : b2},${0.65 * alpha})`;
          ctx.beginPath();
          ctx.arc(ax, ay, a.r, 0, Math.PI * 2);
          ctx.fill();
        }
      } else if (st.bg === 'topographic-flow') {
        const ember = ctx.createRadialGradient(
          width * 0.62 + mx,
          height * 0.72 + my,
          20,
          width * 0.62,
          height * 0.72,
          Math.max(width, height) * 0.56
        );
        ember.addColorStop(0, `rgba(${r1},${g1},${b1},${0.26 * alpha})`);
        ember.addColorStop(0.45, `rgba(${r2},${g2},${b2},${0.08 * alpha})`);
        ember.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = ember;
        ctx.fillRect(0, 0, width, height);

        const rows = 20;
        for (let row = 0; row < rows; row++) {
          const baseY = (row / (rows - 1)) * height * 1.15 - height * 0.08;
          ctx.beginPath();
          for (let x = 0; x <= width; x += 28) {
            const nx = x / width;
            const wave =
              Math.sin(nx * 5.2 + time * 0.45 + row * 0.42) * 34 +
              Math.cos(nx * 9.1 - time * 0.3 + row * 0.28) * 16;
            const y = baseY + wave + my * 0.3;
            if (x === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
          }
          const highlight = row % 5 === 0;
          ctx.strokeStyle = highlight
            ? `rgba(${r1},${g1},${b1},${0.22 * alpha})`
            : `rgba(${neutralRgb},${0.06 * alpha})`;
          ctx.lineWidth = highlight ? 1.15 : 0.75;
          ctx.stroke();
        }
      } else if (st.bg === 'aurora-plasma') {
        const orbs = [
          { x: 0.25 + Math.sin(time * 0.35) * 0.14, y: 0.28 + Math.cos(time * 0.28) * 0.12, r: 0.46, col: [r1, g1, b1] },
          { x: 0.75 + Math.cos(time * 0.31) * 0.14, y: 0.68 + Math.sin(time * 0.26) * 0.14, r: 0.5, col: [r2, g2, b2] },
          { x: 0.52 + Math.sin(time * 0.22 + 2) * 0.18, y: 0.52 + Math.cos(time * 0.19) * 0.12, r: 0.38, col: [r1, g2, b1] },
        ];
        orbs.forEach((orb) => {
          const ox = orb.x * width + mx * 1.2;
          const oy = orb.y * height + my * 1.2;
          const radius = Math.max(width, height) * orb.r;
          const grad = ctx.createRadialGradient(ox, oy, 10, ox, oy, radius);
          grad.addColorStop(0, `rgba(${orb.col[0]},${orb.col[1]},${orb.col[2]},${0.22 * alpha})`);
          grad.addColorStop(0.55, `rgba(${orb.col[0]},${orb.col[1]},${orb.col[2]},${0.06 * alpha})`);
          grad.addColorStop(1, 'rgba(0,0,0,0)');
          ctx.fillStyle = grad;
          ctx.fillRect(0, 0, width, height);
        });
      } else if (st.bg === 'brutalist-grid') {
        const cell = 48;
        ctx.strokeStyle = `rgba(${neutralRgb},${0.075 * alpha})`;
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (let x = 0; x < width; x += cell) {
          ctx.moveTo(x + 0.5, 0);
          ctx.lineTo(x + 0.5, height);
        }
        for (let y = 0; y < height; y += cell) {
          ctx.moveTo(0, y + 0.5);
          ctx.lineTo(width, y + 0.5);
        }
        ctx.stroke();

        ctx.strokeStyle = `rgba(${r1},${g1},${b1},${0.35 * alpha})`;
        for (let x = cell * 2; x < width; x += cell * 4) {
          for (let y = cell * 2; y < height; y += cell * 4) {
            ctx.beginPath();
            ctx.moveTo(x - 4, y);
            ctx.lineTo(x + 4, y);
            ctx.moveTo(x, y - 4);
            ctx.lineTo(x, y + 4);
            ctx.stroke();
          }
        }

        const scanY = ((time * 95) % (height + 160)) - 80;
        const scanGrad = ctx.createLinearGradient(0, scanY - 45, 0, scanY + 2);
        scanGrad.addColorStop(0, 'rgba(0,0,0,0)');
        scanGrad.addColorStop(1, `rgba(${r1},${g1},${b1},${0.18 * alpha})`);
        ctx.fillStyle = scanGrad;
        ctx.fillRect(0, scanY - 45, width, 47);
        ctx.fillStyle = `rgba(${r1},${g1},${b1},${0.55 * alpha})`;
        ctx.fillRect(0, scanY, width, 1);
      }

      rafId = requestAnimationFrame(render);
    };

    rafId = requestAnimationFrame(render);

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener('resize', resize);
      window.removeEventListener('mousemove', onMouseMove);
    };
  }, []);

  return (
    <>
      <canvas ref={canvasRef} className="fixed inset-0 z-0 pointer-events-none" aria-hidden="true" />
      {config.scanlines && <div className="fixed inset-0 z-[1] oros-scanlines" aria-hidden="true" />}
    </>
  );
};
