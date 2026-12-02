import { MotionPresetId } from '../themes/types';

export interface MotionPreset {
  id: MotionPresetId;
  name: string;
  description: string;
  pageTransition: {
    duration: number;
    ease: [number, number, number, number];
  };
  spring: {
    type: 'spring';
    stiffness: number;
    damping: number;
    mass: number;
  };
  hoverLift: number;
  reduced: boolean;
}

export const MOTION_PRESETS: Record<MotionPresetId, MotionPreset> = {
  'fluid-spring': {
    id: 'fluid-spring',
    name: 'Fluid Spring',
    description: 'Molas orgânicas estilo Arc & VisionOS com resposta elástica suave',
    pageTransition: { duration: 0.42, ease: [0.16, 1, 0.3, 1] },
    spring: { type: 'spring', stiffness: 320, damping: 26, mass: 0.9 },
    hoverLift: -3,
    reduced: false,
  },
  'snappy-linear': {
    id: 'snappy-linear',
    name: 'Snappy Linear',
    description: 'Transições ultrarrápidas e cirúrgicas estilo Linear & Raycast',
    pageTransition: { duration: 0.2, ease: [0.22, 1, 0.36, 1] },
    spring: { type: 'spring', stiffness: 520, damping: 36, mass: 0.7 },
    hoverLift: -1.5,
    reduced: false,
  },
  'cinematic-orbital': {
    id: 'cinematic-orbital',
    name: 'Cinematic Orbital',
    description: 'Desaceleração dramática e entrada cinematográfica de painéis',
    pageTransition: { duration: 0.65, ease: [0.19, 1, 0.22, 1] },
    spring: { type: 'spring', stiffness: 200, damping: 24, mass: 1.2 },
    hoverLift: -4,
    reduced: false,
  },
  'reduced-focus': {
    id: 'reduced-focus',
    name: 'Focus Minimal',
    description: 'Animações mínimas e instantâneas para foco absoluto',
    pageTransition: { duration: 0.08, ease: [0, 0, 1, 1] },
    spring: { type: 'spring', stiffness: 700, damping: 50, mass: 0.5 },
    hoverLift: 0,
    reduced: true,
  },
};

export const MOTION_PRESET_LIST = Object.values(MOTION_PRESETS);
