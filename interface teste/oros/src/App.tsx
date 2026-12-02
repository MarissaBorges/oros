import React, { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { CustomizationProvider, useCustomization } from './store/CustomizationContext';
import { WorkspaceProvider, useWorkspace } from './store/WorkspaceContext';
import { NotificationProvider, useNotifications } from './libraries/notifications/NotificationLayer';
import { AnimatedBackgroundCanvas } from './libraries/backgrounds/AnimatedBackgroundCanvas';
import { BootScreen } from './libraries/loaders/BootScreen';
import { SpatialSidebar } from './components/layout/SpatialSidebar';
import { TopTelemetryBar } from './components/layout/TopTelemetryBar';
import { CommandPalette } from './components/command/CommandPalette';
import { XpBurstLayer } from './components/gamification/XpBurstLayer';
import { DashboardView } from './views/DashboardView';
import { CoreChamberView } from './views/CoreChamberView';
import { MissionsView } from './views/MissionsView';
import { KnowledgeGraphView } from './views/KnowledgeGraphView';
import { CustomizationStudioView } from './views/CustomizationStudioView';

const WorkspaceShell: React.FC = () => {
  const { config, activeMotion, bootPreviewVersion } = useCustomization();
  const { activeView } = useWorkspace();
  const { notify } = useNotifications();

  const [bootVisible, setBootVisible] = useState(
    () => config.identity.showBootOnLoad && config.loader !== 'none'
  );
  const [didGreet, setDidGreet] = useState(false);

  useEffect(() => {
    if (bootPreviewVersion > 0) {
      setBootVisible(true);
    }
  }, [bootPreviewVersion]);

  useEffect(() => {
    if (!bootVisible) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setBootVisible(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [bootVisible]);

  const handleBootComplete = useCallback(() => {
    setBootVisible(false);
    if (!didGreet) {
      setDidGreet(true);
      window.setTimeout(() => {
        notify({
          title: `${config.identity.assistantName} Online`,
          message: `Olá ${config.identity.userName}. Complete quests e conecte sinapses no Cortex Vault para ganhar XP.`,
          level: 'ai',
          code: 'BOOT // READY',
          duration: 5200,
        });
      }, 320);
    }
  }, [didGreet, notify, config.identity.assistantName, config.identity.userName]);

  const renderView = () => {
    switch (activeView) {
      case 'core':
        return <CoreChamberView />;
      case 'missions':
        return <MissionsView />;
      case 'knowledge':
        return <KnowledgeGraphView />;
      case 'studio':
        return <CustomizationStudioView />;
      case 'dashboard':
      default:
        return <DashboardView />;
    }
  };

  return (
    <div className="relative w-screen h-screen overflow-hidden flex">
      <AnimatedBackgroundCanvas />
      <BootScreen visible={bootVisible} onComplete={handleBootComplete} />
      <SpatialSidebar />

      <div className="relative z-10 flex-1 min-w-0 h-full flex flex-col overflow-hidden">
        <TopTelemetryBar />

        <main className="flex-1 min-h-0 relative overflow-hidden">
          <AnimatePresence mode="wait">
            <motion.div
              key={activeView}
              initial={activeMotion.reduced ? { opacity: 1 } : { opacity: 0, y: 12, scale: 0.992 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={activeMotion.reduced ? { opacity: 0 } : { opacity: 0, y: -8, scale: 0.995 }}
              transition={activeMotion.pageTransition}
              className="w-full h-full"
            >
              {renderView()}
            </motion.div>
          </AnimatePresence>
        </main>
      </div>

      <CommandPalette />
      <XpBurstLayer />
    </div>
  );
};

export const App: React.FC = () => {
  return (
    <CustomizationProvider>
      <NotificationProvider>
        <WorkspaceProvider>
          <WorkspaceShell />
        </WorkspaceProvider>
      </NotificationProvider>
    </CustomizationProvider>
  );
};

export default App;
