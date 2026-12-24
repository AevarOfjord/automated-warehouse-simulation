import { memo, useEffect, useMemo, useRef, useSyncExternalStore } from 'react';
import { createDashboardShellStore } from './app/createDashboardShellStore.js';
import { createSimulationStore } from './simulation/createSimulationStore.js';
import { SpeedControl } from './components/SpeedControl';
import { WarehouseCanvas } from './components/WarehouseCanvas';
import { MetricsPanel } from './components/MetricsPanel';
import { RobotDiagnosticsPanel } from './components/RobotDiagnosticsPanel';
import { InfluenceTreePanel } from './components/InfluenceTreePanel';
import { RackStatusGrid } from './components/RackStatusGrid';
import { DecisionLog } from './components/DecisionLog';
import { EventLog } from './components/EventLog';
import { OperationsConsole } from './components/OperationsConsole';
import { OperationsBoards } from './components/OperationsBoards';
import { formatSimTime } from './utils/geometry';

const InfoBar = memo(function InfoBar({ dashboard, status }) {
  const { metrics } = dashboard;
  const health = metrics.fleetHealthSummary ?? {};
  const needsAttention = ['degraded', 'offline', 'blocked', 'stuck'].reduce((sum, key) => sum + (health[key] ?? 0), 0);
  const items = [
    ['Simulated time', formatSimTime(dashboard.simulationSeconds)],
    ['Packages received', metrics.inboundReceived],
    ['Packages shipped', metrics.outboundCompleted],
    ['Orders on time', metrics.ordersDue > 0 ? `${metrics.onTimeCompletionRate.toFixed(0)}%` : '–'],
    ['Robots on a task', `${metrics.robotsActive} of ${status.fleetSize}`],
    ['Robots charging', health.charging ?? 0],
    ['Blocked or faulted', needsAttention],
    ['Backend', status.connection],
  ];
  return (
    <section className="info-bar" aria-label="Live summary">
      {items.map(([label, value]) => (
        <div key={label} className="info-item">
          <span>{label}</span>
          <strong>{value}</strong>
        </div>
      ))}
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
      <header className="topbar panel">
        <div>
          <h1>Automated Warehouse</h1>
          <p className="hero-copy">
            A fleet of robots receives, stores and ships packages under one control system. Click a robot to drive it yourself.
          </p>
        </div>
        <SpeedControl
          speed={statusState.speed}
          paused={statusState.paused}
          disabled={statusState.replayActive || statusState.prerunLoading}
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
      </header>

      {statusState.connection === 'offline' ? (
        <p className="notice" role="alert">
          Can't reach the simulation backend. Start it with <code>make run</code> or <code>.\run.ps1</code>. This page reconnects by itself.
        </p>
      ) : null}
      {statusState.notice ? <p className="notice" role="alert">{statusState.notice}</p> : null}

      <InfoBar dashboard={dashboardState} status={statusState} />

      <main className="dashboard">
        <section className="dashboard-top-row">
          <section className="canvas-section panel">
            <WarehouseCanvas store={store} />
          </section>
          <aside className="side-stack">
            <InfluenceTreePanel store={store} />
            <DecisionLog entries={dashboardState.decisionLog} />
          </aside>
        </section>

        <OperationsConsole
          status={statusState}
          controlSummary={dashboardState.controlSummary}
          analyticsSummary={dashboardState.analyticsSummary}
          workers={dashboardState.workers}
          onApplyScenario={(request) => {
            void store.applyScenario(request);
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

        <OperationsBoards
          activeInboundTrucks={dashboardState.activeInboundTrucks}
          waitingInboundTrucks={dashboardState.waitingInboundTrucks}
          outboundBacklogSummary={dashboardState.outboundBacklogSummary}
          activeShippingWaves={dashboardState.activeShippingWaves}
          dockAssignments={dashboardState.dockAssignments}
          simulationSeconds={dashboardState.simulationSeconds}
        />

        <section className="dashboard-bottom-row">
          <MetricsPanel
            metrics={dashboardState.metrics}
            primaryRacks={dashboardState.primaryRacks}
            storagePolicy={dashboardState.storagePolicy}
            ordersSummary={dashboardState.ordersSummary}
            queueAges={dashboardState.queueAges}
            trafficSummary={dashboardState.trafficSummary}
          />
          <aside className="side-stack">
            <RobotDiagnosticsPanel store={store} />
            <EventLog events={dashboardState.eventLog} />
          </aside>
        </section>

        <RackStatusGrid primaryRacks={dashboardState.primaryRacks} bufferRacks={dashboardState.bufferRacks} />
      </main>
    </div>
  );
}
