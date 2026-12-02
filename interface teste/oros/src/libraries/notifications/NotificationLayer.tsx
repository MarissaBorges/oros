import React, { createContext, useCallback, useContext, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { AlertTriangle, CheckCircle2, Info, Sparkles, X } from 'lucide-react';
import { useCustomization } from '../../store/CustomizationContext';
import { soundEngine } from '../audio/soundEngine';

export type NotifyLevel = 'info' | 'success' | 'warning' | 'ai';

export interface OrosNotification {
  id: string;
  title: string;
  message: string;
  level: NotifyLevel;
  code?: string;
  duration?: number;
}

interface NotificationContextValue {
  notify: (input: Omit<OrosNotification, 'id'>) => void;
  dismiss: (id: string) => void;
}

const NotificationContext = createContext<NotificationContextValue | null>(null);

export const NotificationProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [items, setItems] = useState<OrosNotification[]>([]);

  const dismiss = useCallback((id: string) => {
    setItems((prev) => prev.filter((n) => n.id !== id));
  }, []);

  const notify = useCallback(
    (input: Omit<OrosNotification, 'id'>) => {
      const id = `n-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
      const duration = input.duration ?? 4500;
      soundEngine.playNotify(input.level);
      setItems((prev) => [{ ...input, id, duration }, ...prev].slice(0, 4));
      if (duration > 0) {
        window.setTimeout(() => dismiss(id), duration);
      }
    },
    [dismiss]
  );

  return (
    <NotificationContext.Provider value={{ notify, dismiss }}>
      {children}
      <NotificationViewport items={items} onDismiss={dismiss} />
    </NotificationContext.Provider>
  );
};

export function useNotifications() {
  const ctx = useContext(NotificationContext);
  if (!ctx) throw new Error('useNotifications must be used within NotificationProvider');
  return ctx;
}

const LEVEL_STYLES: Record<NotifyLevel, { color: string; label: string; icon: React.ReactNode }> = {
  info: { color: 'var(--oros-accent-primary)', label: 'SYS // INFO', icon: <Info className="w-4 h-4" /> },
  success: { color: 'var(--oros-status-success)', label: 'OK // VERIFIED', icon: <CheckCircle2 className="w-4 h-4" /> },
  warning: { color: 'var(--oros-status-warning)', label: 'WARN // ALERT', icon: <AlertTriangle className="w-4 h-4" /> },
  ai: { color: 'var(--oros-status-ai)', label: 'OROS // NEURAL', icon: <Sparkles className="w-4 h-4" /> },
};

const NotificationViewport: React.FC<{
  items: OrosNotification[];
  onDismiss: (id: string) => void;
}> = ({ items, onDismiss }) => {
  const { config, activeMotion } = useCustomization();
  const style = config.notificationStyle;
  const pos = config.notificationPosition;

  const posClasses =
    pos === 'top-center'
      ? 'top-5 left-1/2 -translate-x-1/2 items-center'
      : pos === 'bottom-right'
        ? 'bottom-5 right-5 items-end'
        : 'top-5 right-5 items-end';

  return (
    <div className={`fixed z-[80] flex flex-col gap-2.5 pointer-events-none max-w-[92vw] ${posClasses}`}>
      <AnimatePresence mode="popLayout">
        {items.map((item, idx) => {
          const meta = LEVEL_STYLES[item.level];

          if (style === 'dynamic-island') {
            return (
              <motion.div
                key={item.id}
                layout
                initial={{ opacity: 0, y: -22, scale: 0.78 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: -16, scale: 0.85 }}
                transition={activeMotion.spring}
                className="pointer-events-auto flex items-center gap-3 px-4 py-2.5 rounded-full bg-black/90 border border-white/15 backdrop-blur-2xl shadow-[0_14px_40px_rgba(0,0,0,0.85)] min-w-[290px] max-w-[440px]"
              >
                <span
                  className="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
                  style={{
                    backgroundColor: `color-mix(in srgb, ${meta.color} 20%, transparent)`,
                    color: meta.color,
                    boxShadow: `0 0 18px color-mix(in srgb, ${meta.color} 45%, transparent)`,
                  }}
                >
                  {meta.icon}
                </span>
                <div className="flex-1 min-w-0">
                  <div className="text-xs font-semibold text-white truncate">{item.title}</div>
                  <div className="text-[11px] text-slate-400 truncate">{item.message}</div>
                </div>
                <button
                  onClick={() => onDismiss(item.id)}
                  className="p-1 rounded-full text-slate-500 hover:text-white hover:bg-white/10 transition"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </motion.div>
            );
          }

          if (style === 'brutalist-strip') {
            return (
              <motion.div
                key={item.id}
                layout
                initial={{ opacity: 0, x: 32 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: 32 }}
                transition={{ duration: 0.16 }}
                className="pointer-events-auto w-[340px] bg-[#060606]/95 border border-white/25 backdrop-blur-md shadow-2xl"
              >
                <div className="flex items-center justify-between px-3 py-1.5 border-b border-white/15 font-mono-tech text-[10px]">
                  <span style={{ color: meta.color }} className="font-bold tracking-widest">
                    [{String(idx + 1).padStart(2, '0')}] {item.code ?? meta.label}
                  </span>
                  <button onClick={() => onDismiss(item.id)} className="text-neutral-400 hover:text-white">
                    [X]
                  </button>
                </div>
                <div className="p-3 flex items-start gap-3">
                  <div className="w-1 self-stretch shrink-0" style={{ backgroundColor: meta.color }} />
                  <div className="min-w-0">
                    <div className="font-display font-bold text-xs uppercase tracking-wider text-white">
                      {item.title}
                    </div>
                    <p className="text-[11px] text-neutral-300 mt-0.5 leading-relaxed">{item.message}</p>
                  </div>
                </div>
              </motion.div>
            );
          }

          if (style === 'hologram-pill') {
            return (
              <motion.div
                key={item.id}
                layout
                initial={{ opacity: 0, scale: 0.88, y: -12 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.9, y: -10 }}
                transition={activeMotion.spring}
                className="pointer-events-auto flex items-center gap-3 px-4 py-3 rounded-2xl backdrop-blur-xl border min-w-[300px] max-w-[390px]"
                style={{
                  background: `radial-gradient(120% 140% at 0% 50%, color-mix(in srgb, ${meta.color} 22%, transparent), rgba(8,12,20,0.86) 65%)`,
                  borderColor: `color-mix(in srgb, ${meta.color} 45%, transparent)`,
                  boxShadow: `0 0 28px color-mix(in srgb, ${meta.color} 25%, transparent)`,
                }}
              >
                <div className="relative flex items-center justify-center shrink-0" style={{ color: meta.color }}>
                  {meta.icon}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="text-xs font-semibold text-white">{item.title}</div>
                  <div className="text-[11px] text-slate-300/90 mt-0.5 leading-snug">{item.message}</div>
                </div>
                <button
                  onClick={() => onDismiss(item.id)}
                  className="text-slate-400 hover:text-white transition p-1"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </motion.div>
            );
          }

          if (style === 'minimal-glass') {
            return (
              <motion.div
                key={item.id}
                layout
                initial={{ opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -10 }}
                transition={activeMotion.pageTransition}
                className="pointer-events-auto relative overflow-hidden w-[330px] p-3.5 rounded-xl bg-black/75 border border-white/10 backdrop-blur-xl shadow-2xl"
              >
                <div
                  className="absolute left-0 top-2 bottom-2 w-[2px] rounded-full"
                  style={{ backgroundColor: meta.color, boxShadow: `0 0 12px ${meta.color}` }}
                />
                <div className="pl-2.5 flex items-start justify-between gap-2">
                  <div>
                    <div className="text-xs font-medium tracking-wide text-white">{item.title}</div>
                    <p className="text-[11px] text-slate-400 mt-0.5 leading-relaxed">{item.message}</p>
                  </div>
                  <button
                    onClick={() => onDismiss(item.id)}
                    className="text-slate-500 hover:text-white transition"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              </motion.div>
            );
          }

          // Default: aerospace-alert (Artemis-7 HUD style)
          return (
            <motion.div
              key={item.id}
              layout
              initial={{ opacity: 0, x: 28, scale: 0.96 }}
              animate={{ opacity: 1, x: 0, scale: 1 }}
              exit={{ opacity: 0, x: 24, scale: 0.96 }}
              transition={activeMotion.spring}
              className="pointer-events-auto relative overflow-hidden w-[355px] p-3.5 oros-panel oros-ticks"
              style={{
                background: `radial-gradient(110% 100% at 8% 0%, color-mix(in srgb, ${meta.color} 22%, transparent), var(--oros-surface-glass) 68%)`,
                borderColor: `color-mix(in srgb, ${meta.color} 38%, transparent)`,
              }}
            >
              <div className="flex items-start gap-3">
                <div
                  className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0 border"
                  style={{
                    color: meta.color,
                    backgroundColor: `color-mix(in srgb, ${meta.color} 14%, transparent)`,
                    borderColor: `color-mix(in srgb, ${meta.color} 34%, transparent)`,
                  }}
                >
                  {meta.icon}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className="font-mono-tech text-[9px] uppercase tracking-widest font-semibold"
                      style={{ color: meta.color }}
                    >
                      {item.code ?? meta.label}
                    </span>
                    <button
                      onClick={() => onDismiss(item.id)}
                      className="text-slate-500 hover:text-white transition"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <div className="text-xs font-semibold text-white mt-0.5">{item.title}</div>
                  <p className="text-[11px] text-slate-300/85 mt-0.5 leading-snug">{item.message}</p>
                </div>
              </div>
              {item.duration && item.duration > 0 && (
                <motion.div
                  initial={{ scaleX: 1 }}
                  animate={{ scaleX: 0 }}
                  transition={{ duration: item.duration / 1000, ease: 'linear' }}
                  className="absolute bottom-0 left-0 right-0 h-[2px] origin-left"
                  style={{ backgroundColor: meta.color, opacity: 0.75 }}
                />
              )}
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
};
