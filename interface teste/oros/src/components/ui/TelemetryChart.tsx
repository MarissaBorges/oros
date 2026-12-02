import React, { useState } from 'react';
import { motion } from 'framer-motion';

interface Series {
  id: string;
  label: string;
  color: string;
  values: number[];
}

const SERIES: Series[] = [
  { id: 'synapse', label: 'Sinapses', color: '#38bdf8', values: [42, 68, 75, 48, 62] },
  { id: 'focus', label: 'Foco Neural', color: '#10b981', values: [72, 74, 38, 36, 54] },
  { id: 'agents', label: 'Agentes IA', color: '#a855f7', values: [45, 32, 28, 34, 60] },
  { id: 'memory', label: 'Cortex Sync', color: '#f59e0b', values: [38, 64, 52, 78, 86] },
];

const LABELS = ['08:00', '10:00', '12:00', '14:00', 'AGORA'];

function buildSmoothPath(points: Array<{ x: number; y: number }>): string {
  if (points.length < 2) return '';
  let d = `M ${points[0].x} ${points[0].y}`;
  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[i];
    const p1 = points[i + 1];
    const cx = (p0.x + p1.x) / 2;
    d += ` C ${cx} ${p0.y}, ${cx} ${p1.y}, ${p1.x} ${p1.y}`;
  }
  return d;
}

export const TelemetryChart: React.FC = () => {
  const [hoveredCol, setHoveredCol] = useState<number | null>(null);
  const width = 460;
  const height = 148;
  const padX = 28;
  const padY = 16;

  const getPoints = (vals: number[]) =>
    vals.map((v, i) => ({
      x: padX + (i / (vals.length - 1)) * (width - padX * 2),
      y: height - padY - (v / 100) * (height - padY * 2),
      v,
    }));

  return (
    <div className="w-full">
      <div className="relative w-full">
        <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-[142px] overflow-visible">
          <defs>
            <filter id="oros-chart-glow" x="-20%" y="-20%" width="140%" height="140%">
              <feGaussianBlur stdDeviation="2.5" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Horizontal gridlines */}
          {[25, 50, 75, 100].map((pct) => {
            const y = height - padY - (pct / 100) * (height - padY * 2);
            return (
              <g key={pct}>
                <line
                  x1={padX}
                  y1={y}
                  x2={width - padX}
                  y2={y}
                  stroke="rgba(255,255,255,0.08)"
                  strokeWidth="0.7"
                />
                <text
                  x={2}
                  y={y + 3}
                  fill="rgba(148,163,184,0.65)"
                  fontSize="8.5"
                  fontFamily="var(--oros-font-mono)"
                >
                  {pct}%
                </text>
              </g>
            );
          })}

          {/* Vertical guides & hover hit zones */}
          {LABELS.map((lbl, idx) => {
            const x = padX + (idx / (LABELS.length - 1)) * (width - padX * 2);
            return (
              <g key={lbl}>
                <line
                  x1={x}
                  y1={padY}
                  x2={x}
                  y2={height - padY}
                  stroke={hoveredCol === idx ? 'rgba(255,255,255,0.28)' : 'rgba(255,255,255,0.06)'}
                  strokeWidth={hoveredCol === idx ? '1' : '0.7'}
                  strokeDasharray={hoveredCol === idx ? 'none' : '2 4'}
                />
                <text
                  x={x}
                  y={height - 2}
                  textAnchor="middle"
                  fill="rgba(148,163,184,0.6)"
                  fontSize="8"
                  fontFamily="var(--oros-font-mono)"
                >
                  {lbl}
                </text>
                <rect
                  x={x - 36}
                  y={0}
                  width={72}
                  height={height}
                  fill="transparent"
                  className="cursor-crosshair"
                  onMouseEnter={() => setHoveredCol(idx)}
                  onMouseLeave={() => setHoveredCol(null)}
                />
              </g>
            );
          })}

          {/* Smooth splines */}
          {SERIES.map((s) => {
            const pts = getPoints(s.values);
            const pathD = buildSmoothPath(pts);
            return (
              <g key={s.id} filter="url(#oros-chart-glow)">
                <motion.path
                  d={pathD}
                  fill="none"
                  stroke={s.color}
                  strokeWidth="1.9"
                  strokeLinecap="round"
                  initial={{ pathLength: 0, opacity: 0.4 }}
                  animate={{ pathLength: 1, opacity: 0.95 }}
                  transition={{ duration: 1.1, ease: [0.16, 1, 0.3, 1] }}
                />
                {pts.map((pt, i) => (
                  <circle
                    key={i}
                    cx={pt.x}
                    cy={pt.y}
                    r={hoveredCol === i ? 4.2 : 2.3}
                    fill={hoveredCol === i ? '#ffffff' : s.color}
                    stroke={s.color}
                    strokeWidth={hoveredCol === i ? 2 : 0}
                    className="transition-all duration-150"
                  />
                ))}
              </g>
            );
          })}
        </svg>
      </div>

      {/* Legend with live hover values */}
      <div className="flex flex-wrap items-center justify-between gap-2 mt-2 pt-2 border-t border-white/[0.06]">
        {SERIES.map((s) => {
          const val = hoveredCol !== null ? s.values[hoveredCol] : s.values[s.values.length - 1];
          return (
            <div key={s.id} className="flex items-center gap-1.5 font-mono-tech text-[10px] text-slate-400">
              <span
                className="w-2 h-2 rounded-full"
                style={{ backgroundColor: s.color, boxShadow: `0 0 8px ${s.color}` }}
              />
              <span>{s.label}</span>
              <span className="text-white font-semibold">{val}%</span>
            </div>
          );
        })}
      </div>
    </div>
  );
};
