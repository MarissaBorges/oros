import { LoaderStyleId } from '../themes/types';

export interface LoaderMeta {
  id: LoaderStyleId;
  name: string;
  description: string;
  durationMs: number;
}

export const LOADER_REGISTRY: Record<LoaderStyleId, LoaderMeta> = {
  'synaptic-awakening': {
    id: 'synaptic-awakening',
    name: 'Synaptic Awakening',
    description: 'Anéis orbitais concêntricos sincronizam com ignição neural e boas-vindas',
    durationMs: 2600,
  },
  'artemis-telemetry': {
    id: 'artemis-telemetry',
    name: 'Artemis Launch Sequence',
    description: 'Checklist de telemetria aeroespacial, leitura de módulos e barra de prontidão',
    durationMs: 2800,
  },
  'monolith-slice': {
    id: 'monolith-slice',
    name: 'Monolith Reveal',
    description: 'Corte arquitetônico minimalista com luz de brasa e tipografia monumental',
    durationMs: 2400,
  },
  'brutalist-bios': {
    id: 'brutalist-bios',
    name: 'IND.GRID Terminal BIOS',
    description: 'Log de inicialização em grade brutalista com protocolo SECTOR_7',
    durationMs: 2500,
  },
  none: {
    id: 'none',
    name: 'Instantáneo (Sem Tela)',
    description: 'Entra direto no workspace sem animação de inicialização',
    durationMs: 0,
  },
};

export const LOADER_LIST = Object.values(LOADER_REGISTRY);
