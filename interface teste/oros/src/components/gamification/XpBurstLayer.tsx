import React from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { useWorkspace } from '../../store/WorkspaceContext';
import { useCustomization } from '../../store/CustomizationContext';
import { IconNeuralSpark, IconRankBadge } from '../icons/OrosIcons';

export const XpBurstLayer: React.FC = () => {
  const { xpBursts, gamification, dismissLevelUp } = useWorkspace();
  const { resolvedAccentPrimary, resolvedAccentSecondary } = useCustomization();

  return (
    <>
      {/* Floating +XP Bursts (Bottom Center-Right) */}
      <div className="fixed bottom-6 right-6 z-[85] pointer-events-none flex flex-col items-end gap-2">
        <AnimatePresence>
          {xpBursts.map((b) => (
            <motion.div
              key={b.id}
              initial={{ opacity: 0, y: 18, scale: 0.82 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -26, scale: 0.9 }}
              transition={{ type: 'spring', stiffness: 420, damping: 26 }}
              className="flex items-center gap-2.5 px-3.5 py-2 rounded-full border backdrop-blur-xl shadow-2xl"
              style={{
                background: `linear-gradient(135deg, color-mix(in srgb, ${resolvedAccentPrimary} 22%, rgba(8,10,16,0.92)), rgba(8,10,16,0.92))`,
                borderColor: `color-mix(in srgb, ${resolvedAccentPrimary} 55%, transparent)`,
                boxShadow: `0 8px 30px color-mix(in srgb, ${resolvedAccentPrimary} 26%, transparent)`,
              }}
            >
              <IconNeuralSpark className="w-4 h-4 shrink-0" style={{ color: resolvedAccentPrimary }} />
              <span className="font-mono-tech text-xs font-bold" style={{ color: resolvedAccentPrimary }}>
                +{b.amount} XP
              </span>
              <span className="text-[11px] text-slate-200 font-medium">{b.reason}</span>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>

      {/* Holographic LEVEL UP Celebration Banner */}
      <AnimatePresence>
        {gamification.levelUpEvent && (
          <motion.div
            initial={{ opacity: 0, y: -40, scale: 0.9 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -28, scale: 0.94 }}
            transition={{ type: 'spring', stiffness: 300, damping: 24 }}
            onClick={dismissLevelUp}
            className="fixed top-20 left-1/2 -translate-x-1/2 z-[90] cursor-pointer"
          >
            <div
              className="oros-panel oros-ticks px-7 py-4 flex items-center gap-4 backdrop-blur-2xl"
              style={{
                borderColor: resolvedAccentPrimary,
                background: `radial-gradient(120% 140% at 50% 0%, color-mix(in srgb, ${resolvedAccentPrimary} 30%, transparent), rgba(6,8,14,0.94) 72%)`,
                boxShadow: `0 0 60px color-mix(in srgb, ${resolvedAccentPrimary} 38%, transparent)`,
              }}
            >
              <div
                className="w-12 h-12 rounded-2xl flex items-center justify-center shrink-0"
                style={{
                  background: `linear-gradient(135deg, ${resolvedAccentPrimary}, ${resolvedAccentSecondary})`,
                  color: '#000',
                  boxShadow: `0 0 28px ${resolvedAccentPrimary}`,
                }}
              >
                <IconRankBadge className="w-6 h-6" />
              </div>
              <div>
                <div
                  className="font-mono-tech text-[10px] tracking-[0.28em] uppercase font-bold"
                  style={{ color: resolvedAccentPrimary }}
                >
                  LEVEL UP // NEURAL ASCENSION
                </div>
                <div className="font-display text-xl font-bold text-white tracking-wide mt-0.5">
                  NÍVEL {gamification.levelUpEvent.level} · {gamification.levelUpEvent.rank}
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
};
