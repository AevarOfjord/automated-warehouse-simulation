import { memo, useEffect, useMemo, useRef, useSyncExternalStore } from 'react';
import { createDashboardShellStore } from './app/createDashboardShellStore.js';
import { createSimulationStore } from './simulation/createSimulationStore.js';
import { SpeedControl } from './components/SpeedControl';
import { WarehouseCanvas } from './components/WarehouseCanvas';
import { MetricsPanel } from './components/MetricsPanel';
import { RackStatusGrid } from './components/RackStatusGrid';
import { EventLog } from './components/EventLog';
import { formatSimTime } from './utils/geometry';

const InfoBar = memo(function InfoBar({ dashboard, status }) {
  return (
    <section className="info-bar">
      <span>Sim time: {formatSimTime(dashboard.simulationSeconds)}</span>
      <span>Speed: {status.speed}x</span>
      <span>API: {status.connection}</span>
      <span>Packages in: {dashboard.metrics.inboundReceived}</span>
      <span>Packages out: {dashboard.metrics.outboundCompleted}</span>
      <span>Robots active: {dashboard.metrics.robotsActive}</span>
      <span>Deliveries queued: {dashboard.metrics.queueDepth.inbound}</span>
      <span>Pickups queued: {dashboard.metrics.queueDepth.outbound}</span>
    </section>
  );
});

export default function App() {
  const storeRef = useRef(null);
  if (!storeRef.current) {
    storeRef.current = createSimulationStore();
  }

  const store = storeRef.current;
  const shellStore = useMemo(() => createDashboardShellStore(store), [store]);
  const shellSnapshot = useSyncExternalStore(shellStore.subscribe, shellStore.getSnapshot, shellStore.getSnapshot);
  const dashboardState = shellSnapshot.dashboard;
  const statusState = shellSnapshot.status;

  useEffect(() => {
    store.start();
    return () => {
      store.stop();
    };
  }, [store]);

  return (
    <div className="app-shell">
      <header className="topbar">
        <h1>Automated Warehouse</h1>
        <p className="hero-copy">
          Ten robots coordinate shared bottom-side truck docks, wider storage aisles, direct pickups, deliveries, and
          replenishment with conflict-free path planning.
        </p>
      </header>

      <section className="controls-row panel">
        <SpeedControl
          speed={statusState.speed}
          paused={statusState.paused}
          onPauseToggle={() => {
            void store.togglePause();
          }}
          onReset={() => {
            void store.reset();
          }}
          onSpeedChange={(nextSpeed) => {
            void store.setSpeed(nextSpeed);
          }}
        />
      </section>

      <InfoBar dashboard={dashboardState} status={statusState} />

      <main className="dashboard">
        <section className="simulation-column">
          <section className="canvas-section panel">
            <WarehouseCanvas store={store} />
          </section>
          <RackStatusGrid primaryRacks={dashboardState.primaryRacks} bufferRacks={dashboardState.bufferRacks} />
        </section>

        <aside className="sidebar">
          <MetricsPanel
            metrics={dashboardState.metrics}
            popularity={dashboardState.popularity}
            primaryRacks={dashboardState.primaryRacks}
            bufferRacks={dashboardState.bufferRacks}
          />
          <EventLog events={dashboardState.eventLog} />
        </aside>
      </main>
    </div>
  );
}
