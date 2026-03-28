import { useEffect, useRef, useState } from 'react';
import { createSimulationEngine } from './simulation/simulationEngine';
import { SpeedControl } from './components/SpeedControl';
import { WarehouseCanvas } from './components/WarehouseCanvas';
import { MetricsPanel } from './components/MetricsPanel';
import { RackStatusGrid } from './components/RackStatusGrid';
import { EventLog } from './components/EventLog';
import { formatSimTime } from './utils/geometry';

export default function App() {
  const engineRef = useRef(null);
  if (!engineRef.current) {
    engineRef.current = createSimulationEngine();
  }

  const [renderState, setRenderState] = useState(() => engineRef.current.getState());
  const [paused, setPaused] = useState(() => engineRef.current.isPaused());
  const [speed, setSpeed] = useState(() => engineRef.current.getSpeed());

  useEffect(() => {
    let animationFrameId = 0;

    const frame = (timestamp) => {
      setRenderState(engineRef.current.tick(timestamp));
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
    setPaused(false);
    setRenderState(engineRef.current.getState());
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

      <section className="info-bar">
        <span>Sim time: {formatSimTime(renderState.simulationSeconds)}</span>
        <span>Speed: {speed}x</span>
        <span>Packages in: {renderState.metrics.inboundReceived}</span>
        <span>Packages out: {renderState.metrics.outboundCompleted}</span>
        <span>Robots active: {renderState.metrics.robotsActive}</span>
        <span>Inbound queue: {renderState.metrics.queueDepth.inbound}</span>
        <span>Outbound queue: {renderState.metrics.queueDepth.outbound}</span>
      </section>

      <main className="dashboard">
        <section className="simulation-column">
          <section className="canvas-section panel">
            <WarehouseCanvas state={renderState} />
          </section>
          <RackStatusGrid primaryRacks={renderState.primaryRacks} bufferRacks={renderState.bufferRacks} />
        </section>

        <aside className="sidebar">
          <MetricsPanel metrics={renderState.metrics} popularity={renderState.popularity} />
          <EventLog events={renderState.eventLog} />
        </aside>
      </main>
    </div>
  );
}
