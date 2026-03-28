import { memo, startTransition, useEffect, useRef, useState } from 'react';
import { SIMULATION } from './constants';
import { createSimulationRuntime } from './adapters/simulationRuntime';
import { SpeedControl } from './components/SpeedControl';
import { WarehouseCanvas } from './components/WarehouseCanvas';
import { MetricsPanel } from './components/MetricsPanel';
import { RackStatusGrid } from './components/RackStatusGrid';
import { EventLog } from './components/EventLog';
import { formatSimTime } from './utils/geometry';

const InfoBar = memo(function InfoBar({ state, speed }) {
  return (
    <section className="info-bar">
      <span>Sim time: {formatSimTime(state.simulationSeconds)}</span>
      <span>Speed: {speed}x</span>
      <span>Packages in: {state.metrics.inboundReceived}</span>
      <span>Packages out: {state.metrics.outboundCompleted}</span>
      <span>Robots active: {state.metrics.robotsActive}</span>
      <span>Inbound queue: {state.metrics.queueDepth.inbound}</span>
      <span>Outbound queue: {state.metrics.queueDepth.outbound}</span>
    </section>
  );
});

export default function App() {
  const engineRef = useRef(null);
  const lastDashboardRefreshRef = useRef(0);
  if (!engineRef.current) {
    engineRef.current = createSimulationRuntime();
  }

  const [frameState, setFrameState] = useState(() => engineRef.current.getFrameState());
  const [dashboardState, setDashboardState] = useState(() => engineRef.current.getDashboardState());
  const [paused, setPaused] = useState(() => engineRef.current.isPaused());
  const [speed, setSpeed] = useState(() => engineRef.current.getSpeed());

  useEffect(() => {
    let animationFrameId = 0;

    const frame = (timestamp) => {
      setFrameState(engineRef.current.tick(timestamp));
      if (
        lastDashboardRefreshRef.current === 0 ||
        timestamp - lastDashboardRefreshRef.current >= SIMULATION.DASHBOARD_REFRESH_MS
      ) {
        lastDashboardRefreshRef.current = timestamp;
        startTransition(() => {
          setDashboardState(engineRef.current.getDashboardState());
        });
      }
      animationFrameId = window.requestAnimationFrame(frame);
    };

    animationFrameId = window.requestAnimationFrame(frame);
    return () => window.cancelAnimationFrame(animationFrameId);
  }, []);

  const handleSpeedChange = (nextSpeed) => {
    engineRef.current.setSpeed(nextSpeed);
    setSpeed(nextSpeed);
  };

  const handlePauseToggle = () => {
    const nextPaused = engineRef.current.togglePause();
    setPaused(nextPaused);
  };

  const handleReset = () => {
    engineRef.current.reset();
    engineRef.current.resume();
    lastDashboardRefreshRef.current = 0;
    setPaused(false);
    setFrameState(engineRef.current.getFrameState());
    setDashboardState(engineRef.current.getDashboardState());
  };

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
          speed={speed}
          paused={paused}
          onPauseToggle={handlePauseToggle}
          onReset={handleReset}
          onSpeedChange={handleSpeedChange}
        />
      </section>

      <InfoBar state={dashboardState} speed={speed} />

      <main className="dashboard">
        <section className="simulation-column">
          <section className="canvas-section panel">
            <WarehouseCanvas state={frameState} />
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
