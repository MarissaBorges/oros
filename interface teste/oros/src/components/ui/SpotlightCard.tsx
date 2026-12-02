import React, { useRef, useState } from 'react';
import { useCustomization } from '../../store/CustomizationContext';

export type CardBloom = 'none' | 'amber' | 'rose' | 'cyan' | 'ai' | 'accent';

interface SpotlightCardProps extends React.HTMLAttributes<HTMLDivElement> {
  bloom?: CardBloom;
  interactive?: boolean;
  ticks?: boolean;
  children: React.ReactNode;
}

const BLOOM_CLASS: Record<CardBloom, string> = {
  none: '',
  amber: 'glow-bloom-amber',
  rose: 'glow-bloom-rose',
  cyan: 'glow-bloom-cyan',
  ai: 'glow-bloom-ai',
  accent: 'glow-bloom-accent',
};

export const SpotlightCard: React.FC<SpotlightCardProps> = ({
  bloom = 'none',
  interactive = true,
  ticks,
  className = '',
  children,
  onMouseMove,
  onMouseLeave,
  ...rest
}) => {
  const { config, resolvedAccentPrimary } = useCustomization();
  const ref = useRef<HTMLDivElement | null>(null);
  const [spot, setSpot] = useState<{ x: number; y: number; visible: boolean }>({
    x: 0,
    y: 0,
    visible: false,
  });

  const showTicks = ticks ?? config.cornerTicks;

  const handleMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (config.spotlightCards && ref.current) {
      const rect = ref.current.getBoundingClientRect();
      setSpot({ x: e.clientX - rect.left, y: e.clientY - rect.top, visible: true });
    }
    onMouseMove?.(e);
  };

  const handleLeave = (e: React.MouseEvent<HTMLDivElement>) => {
    if (spot.visible) setSpot((s) => ({ ...s, visible: false }));
    onMouseLeave?.(e);
  };

  return (
    <div
      ref={ref}
      onMouseMove={handleMove}
      onMouseLeave={handleLeave}
      className={`oros-panel relative overflow-hidden ${interactive ? 'oros-panel-interactive' : ''} ${
        showTicks ? 'oros-ticks' : ''
      } ${BLOOM_CLASS[bloom]} ${className}`}
      {...rest}
    >
      {config.spotlightCards && spot.visible && (
        <div
          className="pointer-events-none absolute -inset-px transition-opacity duration-300 z-0"
          style={{
            background: `radial-gradient(280px circle at ${spot.x}px ${spot.y}px, color-mix(in srgb, ${resolvedAccentPrimary} 14%, transparent), transparent 65%)`,
          }}
        />
      )}
      <div className="relative z-[1] h-full">{children}</div>
    </div>
  );
};
