import { memo, useEffect, useMemo, useRef, useSyncExternalStore } from 'react';
import { createDashboardShellStore } from './app/createDashboardShellStore.js';
import { createSimulationStore } from './simulation/createSimulationStore.js';
import { SpeedControl } from './components/SpeedControl';
import { WarehouseCanvas } from './components/WarehouseCanvas';
import { MetricsPanel } from './components/MetricsPanel';
import { RobotDiagnosticsPanel } from './components/RobotDiagnosticsPanel';
import { InfluenceTreePanel } from './components/InfluenceTreePanel';
import { RackStatusGrid } from './components/RackStatusGrid';
import { EventLog } from './components/EventLog';
import { OperationsConsole } from './components/OperationsConsole';
import { OperationsBoards } from './components/OperationsBoards';
import { formatSimTime, formatWarehouseClock } from './utils/geometry';

const InfoBar = memo(function InfoBar({ dashboard, status }) {
  return (
    <section className="info-bar">
      <span>Sim time: {formatSimTime(dashboard.simulationSeconds)}</span>
      <span>Warehouse time: {formatWarehouseClock(dashboard.simulationSeconds)}</span>
      <span>Speed: {status.speed}x</span>
      <span>API: {status.connection}</span>
      <span>Packages in: {dashboard.metrics.inboundReceived}</span>
      <span>Packages out: {dashboard.metrics.outboundCompleted}</span>
      <span>Robots active: {dashboard.metrics.robotsActive}</span>
      <span>Charging: {dashboard.metrics.fleetHealthSummary.charging ?? 0}</span>
      <span>Unhealthy: {(dashboard.metrics.fleetHealthSummary.degraded ?? 0) + (dashboard.metrics.fleetHealthSummary.offline ?? 0) + (dashboard.metrics.fleetHealthSummary.low_battery ?? 0) + (dashboard.metrics.fleetHealthSummary.blocked ?? 0) + (dashboard.metrics.fleetHealthSummary.stuck ?? 0)}</span>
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
          Twelve robots coordinate inbound, storage, outbound, charging, and recovery behavior in the current visual
          warehouse demo.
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

      <OperationsConsole
        status={statusState}
        controlSummary={dashboardState.controlSummary}
        analyticsSummary={dashboardState.analyticsSummary}
        onApplyScenario={({ scenarioId, seed }) => {
          void store.applyScenario({ scenarioId, seed });
        }}
        onSetPolicy={(policyId) => {
          void store.setPolicy(policyId);
        }}
        onRunComparison={(request) => {
          void store.runComparison(request);
        }}
        onEnterReplay={() => {
          store.enterReplay();
        }}
        onExitReplay={() => {
          store.exitReplay();
        }}
        onSetReplayIndex={(index) => {
          store.setReplayIndex(index);
        }}
        onToggleReplayPlayback={() => {
          store.toggleReplayPlayback();
        }}
        onStartPrerun={(params) => {
          void store.startPrerun(params);
        }}
        warehouse={dashboardState.warehouse}
        primaryRacks={dashboardState.primaryRacks}
        bufferRacks={dashboardState.bufferRacks}
      />

      <main className="dashboard">
        <section className="dashboard-top-row">
          <section className="simulation-column">
            <section className="canvas-section panel">
              <WarehouseCanvas store={store} />
            </section>
          </section>

          <aside className="operations-sidebar">
            <OperationsBoards
              activeInboundTrucks={dashboardState.activeInboundTrucks}
              waitingInboundTrucks={dashboardState.waitingInboundTrucks}
              outboundBacklogSummary={dashboardState.outboundBacklogSummary}
              activeShippingWaves={dashboardState.activeShippingWaves}
              dockAssignments={dashboardState.dockAssignments}
              simulationSeconds={dashboardState.simulationSeconds}
            />
          </aside>
        </section>

        <section className="dashboard-bottom-row">
          <section className="simulation-column">
            <RackStatusGrid primaryRacks={dashboardState.primaryRacks} bufferRacks={dashboardState.bufferRacks} />
          </section>

          <aside className="sidebar">
            <div className="sidebar-stack">
              <MetricsPanel
                metrics={dashboardState.metrics}
                popularity={dashboardState.popularity}
                primaryRacks={dashboardState.primaryRacks}
                bufferRacks={dashboardState.bufferRacks}
                storagePolicy={dashboardState.storagePolicy}
                ordersSummary={dashboardState.ordersSummary}
                stations={dashboardState.stations}
                workers={dashboardState.workers}
                queueAges={dashboardState.queueAges}
                trafficSummary={dashboardState.trafficSummary}
                safetySummary={dashboardState.safetySummary}
                exceptionSummary={dashboardState.exceptionSummary}
              />
              <RobotDiagnosticsPanel store={store} />
              <InfluenceTreePanel store={store} />
            </div>
            <EventLog events={dashboardState.eventLog} />
          </aside>
        </section>
      </main>
    </div>
  );
}
