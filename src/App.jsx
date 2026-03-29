import { memo, useEffect, useRef, useSyncExternalStore } from 'react';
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
      <span>Inbound queue: {dashboard.metrics.queueDepth.inbound}</span>
      <span>Outbound queue: {dashboard.metrics.queueDepth.outbound}</span>
    </section>
  );
});

export default function App() {
  const storeRef = useRef(null);
  if (!storeRef.current) {
    storeRef.current = createSimulationStore();
  }

  const store = storeRef.current;
  const dashboardState = useSyncExternalStore(store.subscribeDashboard, store.getDashboard, store.getDashboard);
  const statusState = useSyncExternalStore(store.subscribeStatus, store.getStatus, store.getStatus);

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
          Five robots coordinate inbound storage, outbound retrieval, demand-weighted inventory flow, and replenishment with
          conflict-free path planning.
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
          <MetricsPanel metrics={dashboardState.metrics} popularity={dashboardState.popularity} />
          <EventLog events={dashboardState.eventLog} />
        </aside>
      </main>
    </div>
  );
}
