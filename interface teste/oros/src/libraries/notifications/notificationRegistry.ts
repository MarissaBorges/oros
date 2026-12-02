import { NotificationStyleId } from '../themes/types';

export interface NotificationStyleMeta {
  id: NotificationStyleId;
  name: string;
  description: string;
}

export const NOTIFICATION_STYLES: Record<NotificationStyleId, NotificationStyleMeta> = {
  'aerospace-alert': {
    id: 'aerospace-alert',
    name: 'Aerospace HUD',
    description: 'Cartão translúcido com brilho interno de status, código de telemetria e barra de decaimento',
  },
  'hologram-pill': {
    id: 'hologram-pill',
    name: 'Hologram Pill',
    description: 'Cápsula flutuante luminosa com aura neon e pulso lateral',
  },
  'dynamic-island': {
    id: 'dynamic-island',
    name: 'Dynamic Island',
    description: 'Ilha expansível ultra-suave com efeito elástico e destaque central',
  },
  'brutalist-strip': {
    id: 'brutalist-strip',
    name: 'IND.GRID Strip',
    description: 'Faixa industrial de borda seca, índice numérico e marcação de alerta',
  },
  'minimal-glass': {
    id: 'minimal-glass',
    name: 'Monolith Glass',
    description: 'Vidro fumê editorial ultra-limpo com fio luminoso lateral',
  },
};

export const NOTIFICATION_STYLE_LIST = Object.values(NOTIFICATION_STYLES);
