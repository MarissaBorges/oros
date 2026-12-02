import { FontPairingId } from '../themes/types';

export interface FontPairing {
  id: FontPairingId;
  name: string;
  styleTag: string;
  display: string;
  sans: string;
  mono: string;
  sampleHeading: string;
}

export const FONT_PAIRINGS: Record<FontPairingId, FontPairing> = {
  'space-jetbrains': {
    id: 'space-jetbrains',
    name: 'Space Grotesk + JetBrains Mono',
    styleTag: 'Aerospace Precision',
    display: "'Space Grotesk', sans-serif",
    sans: "'Inter', 'Space Grotesk', sans-serif",
    mono: "'JetBrains Mono', monospace",
    sampleHeading: 'SYNAPSE ORBITAL 01',
  },
  'syne-ibm': {
    id: 'syne-ibm',
    name: 'Syne + IBM Plex Mono',
    styleTag: 'Monolith Editorial',
    display: "'Syne', sans-serif",
    sans: "'Plus Jakarta Sans', sans-serif",
    mono: "'IBM Plex Mono', monospace",
    sampleHeading: 'WE SHAPE WHAT ENDURES',
  },
  'chakra-fira': {
    id: 'chakra-fira',
    name: 'Chakra Petch + Fira Code',
    styleTag: 'Industrial Techno',
    display: "'Chakra Petch', sans-serif",
    sans: "'Chakra Petch', sans-serif",
    mono: "'Fira Code', monospace",
    sampleHeading: 'STRUCTURE OVER CHAOS',
  },
  'outfit-jetbrains': {
    id: 'outfit-jetbrains',
    name: 'Outfit + JetBrains Mono',
    styleTag: 'Spatial Modern',
    display: "'Outfit', sans-serif",
    sans: "'Outfit', sans-serif",
    mono: "'JetBrains Mono', monospace",
    sampleHeading: 'AETHER NEURAL SPACE',
  },
  'jakarta-inter': {
    id: 'jakarta-inter',
    name: 'Plus Jakarta + Inter',
    styleTag: 'Linear Minimal',
    display: "'Plus Jakarta Sans', sans-serif",
    sans: "'Inter', sans-serif",
    mono: "'JetBrains Mono', monospace",
    sampleHeading: 'Clarity & Focus',
  },
};

export const FONT_PAIRING_LIST = Object.values(FONT_PAIRINGS);
