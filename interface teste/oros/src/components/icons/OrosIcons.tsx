import React from 'react';

interface IconProps {
  className?: string;
  style?: React.CSSProperties;
}

// Bespoke Dual-Layer Sci-Fi / Geometric Precision Icon Suite for OROS

export const IconCommandDeck: React.FC<IconProps> = ({ className = 'w-5 h-5', style }) => (
  <svg viewBox="0 0 24 24" fill="none" className={className} style={style}>
    <rect x="3" y="3" width="8" height="8" rx="2" fill="currentColor" fillOpacity="0.16" stroke="currentColor" strokeWidth="1.6" />
    <rect x="13" y="3" width="8" height="5" rx="1.8" stroke="currentColor" strokeWidth="1.6" />
    <rect x="13" y="10" width="8" height="11" rx="2" fill="currentColor" fillOpacity="0.12" stroke="currentColor" strokeWidth="1.6" />
    <rect x="3" y="13" width="8" height="8" rx="2" stroke="currentColor" strokeWidth="1.6" />
    <circle cx="7" cy="7" r="1.25" fill="currentColor" />
  </svg>
);

export const IconOrbitalCore: React.FC<IconProps> = ({ className = 'w-5 h-5', style }) => (
  <svg viewBox="0 0 24 24" fill="none" className={className} style={style}>
    <ellipse cx="12" cy="12" rx="9.5" ry="4.2" transform="rotate(-32 12 12)" stroke="currentColor" strokeWidth="1.45" strokeOpacity="0.85" />
    <ellipse cx="12" cy="12" rx="9.5" ry="4.2" transform="rotate(32 12 12)" stroke="currentColor" strokeWidth="1.45" strokeOpacity="0.55" />
    <circle cx="12" cy="12" r="4" fill="currentColor" fillOpacity="0.22" stroke="currentColor" strokeWidth="1.5" />
    <circle cx="12" cy="12" r="1.6" fill="currentColor" />
    <circle cx="19.2" cy="7.4" r="1.2" fill="currentColor" />
  </svg>
);

export const IconMissionsQuest: React.FC<IconProps> = ({ className = 'w-5 h-5', style }) => (
  <svg viewBox="0 0 24 24" fill="none" className={className} style={style}>
    <path
      d="M12 2.5L20 7v10l-8 4.5L4 17V7l8-4.5z"
      fill="currentColor"
      fillOpacity="0.14"
      stroke="currentColor"
      strokeWidth="1.55"
      strokeLinejoin="round"
    />
    <path d="M8.5 12.2l2.3 2.3 4.8-5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

export const IconCortexVault: React.FC<IconProps> = ({ className = 'w-5 h-5', style }) => (
  <svg viewBox="0 0 24 24" fill="none" className={className} style={style}>
    <path d="M12 4.5L5.5 9.5M12 4.5L18.5 9.5M5.5 9.5L8 18.5M18.5 9.5L16 18.5M8 18.5H16M5.5 9.5L16 18.5" stroke="currentColor" strokeWidth="1.35" strokeOpacity="0.65" />
    <circle cx="12" cy="4.5" r="2.2" fill="currentColor" fillOpacity="0.3" stroke="currentColor" strokeWidth="1.5" />
    <circle cx="5.5" cy="9.5" r="2" fill="currentColor" fillOpacity="0.2" stroke="currentColor" strokeWidth="1.5" />
    <circle cx="18.5" cy="9.5" r="2" fill="currentColor" fillOpacity="0.2" stroke="currentColor" strokeWidth="1.5" />
    <circle cx="8" cy="18.5" r="1.9" fill="currentColor" />
    <circle cx="16" cy="18.5" r="1.9" fill="currentColor" fillOpacity="0.25" stroke="currentColor" strokeWidth="1.5" />
  </svg>
);

export const IconThemePrism: React.FC<IconProps> = ({ className = 'w-5 h-5', style }) => (
  <svg viewBox="0 0 24 24" fill="none" className={className} style={style}>
    <path
      d="M12 3L21 19H3L12 3z"
      fill="currentColor"
      fillOpacity="0.14"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinejoin="round"
    />
    <path d="M12 3v16M7.5 11h9" stroke="currentColor" strokeWidth="1.3" strokeOpacity="0.55" />
    <circle cx="12" cy="13.5" r="1.6" fill="currentColor" />
  </svg>
);

export const IconRankBadge: React.FC<IconProps> = ({ className = 'w-5 h-5', style }) => (
  <svg viewBox="0 0 24 24" fill="none" className={className} style={style}>
    <path
      d="M12 2.5l2.7 4.2 4.9 1.1-3.1 4 0.5 5-5-2-5 2 0.5-5-3.1-4 4.9-1.1L12 2.5z"
      fill="currentColor"
      fillOpacity="0.18"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinejoin="round"
    />
    <circle cx="12" cy="11.2" r="2" fill="currentColor" />
  </svg>
);

export const IconFlameStreak: React.FC<IconProps> = ({ className = 'w-4 h-4', style }) => (
  <svg viewBox="0 0 24 24" fill="none" className={className} style={style}>
    <path
      d="M12.3 2.5c.6 3.2-1.8 5.2-1.8 7.5 0 1.4 1 2.4 2.2 2.4 1.5 0 2.5-1.3 2.5-3 2.5 1.8 4.1 4.5 4.1 7.4 0 4-3.3 7.2-7.3 7.2S4.7 20.8 4.7 16.8c0-3.7 2.4-7.1 5.1-10.1.9-1 1.7-2.4 2.5-4.2z"
      fill="currentColor"
      fillOpacity="0.22"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinejoin="round"
    />
  </svg>
);

export const IconNeuralSpark: React.FC<IconProps> = ({ className = 'w-4 h-4', style }) => (
  <svg viewBox="0 0 24 24" fill="none" className={className} style={style}>
    <path
      d="M12 2l2.2 6.8L21 11l-6.8 2.2L12 20l-2.2-6.8L3 11l6.8-2.2L12 2z"
      fill="currentColor"
      fillOpacity="0.2"
      stroke="currentColor"
      strokeWidth="1.55"
      strokeLinejoin="round"
    />
    <circle cx="19" cy="5" r="1.4" fill="currentColor" />
  </svg>
);

export const IconVaultNode: React.FC<IconProps> = ({ className = 'w-4 h-4', style }) => (
  <svg viewBox="0 0 24 24" fill="none" className={className} style={style}>
    <polygon
      points="12,3 20,7.5 20,16.5 12,21 4,16.5 4,7.5"
      fill="currentColor"
      fillOpacity="0.16"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinejoin="round"
    />
    <polygon points="12,8 16,10.2 16,14.8 12,17 8,14.8 8,10.2" fill="currentColor" fillOpacity="0.45" />
  </svg>
);
