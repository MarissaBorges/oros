import { BackgroundId } from '../themes/types';

export interface BackgroundMeta {
  id: BackgroundId;
  name: string;
  description: string;
  vibe: string;
}

export const BACKGROUND_REGISTRY: Record<BackgroundId, BackgroundMeta> = {
  'orbital-blueprint': {
    id: 'orbital-blueprint',
    name: 'Orbital Blueprint',
    description: 'Esquemático aeroespacial giratório, arcos de telemetria e estrelas sutis',
    vibe: 'Artemis-7 HUD',
  },
  'starfield-warp': {
    id: 'starfield-warp',
    name: 'Deep Starfield',
    description: 'Campo estelar 3D com paralaxe reativa ao cursor e poeira espacial',
    vibe: 'Cosmic Void',
  },
  'neural-mesh': {
    id: 'neural-mesh',
    name: 'Neural Mesh',
    description: 'Rede de partículas sinápticas conectadas que reagem à aproximação do mouse',
    vibe: 'Obsidian Graph',
  },
  'topographic-flow': {
    id: 'topographic-flow',
    name: 'Topographic Flow',
    description: 'Curvas de nível vulcânicas orgânicas em movimento lento com luz volumétrica',
    vibe: 'Monolith Studio',
  },
  'aurora-plasma': {
    id: 'aurora-plasma',
    name: 'Aurora Plasma',
    description: 'Orbes de luz líquida flutuantes e gradientes espaciais estilo Arc',
    vibe: 'Arc Nebula',
  },
  'cyber-horizon': {
    id: 'cyber-horizon',
    name: 'Cyber Grid Horizon',
    description: 'Malha de perspectiva 3D futurista com ondas luminosas no horizonte',
    vibe: 'Synth Future',
  },
  'swiss-dots': {
    id: 'swiss-dots',
    name: 'Swiss Dot Matrix',
    description: 'Matriz minimalista de pontos com ondas sutis reativas ao movimento do cursor',
    vibe: 'Minimal / Mono',
  },
  'brutalist-grid': {
    id: 'brutalist-grid',
    name: 'IND.GRID Scanner',
    description: 'Grade arquitetônica 1px com feixe de varredura e coordenadas em tempo real',
    vibe: 'IND.GRID Raw',
  },
  'void-minimal': {
    id: 'void-minimal',
    name: 'Pure Void',
    description: 'Fundo limpo de alto contraste com vinheta radial silenciosa',
    vibe: 'Zero Distraction',
  },
};

export const BACKGROUND_LIST = Object.values(BACKGROUND_REGISTRY);
