import { memo, useEffect, useState } from 'react';
import { PolicyCompareCanvases } from './PolicyCompareCanvases.jsx';

function formatPercent(value) {
  return `${Number(value ?? 0).toFixed(1)}%`;
}

const COMPARE_ROWS = [
  { metric: 'outboundCompleted', label: 'Packages shipped', format: (value) => value.toFixed(0) },
  { metric: 'onTimeCompletionRate', label: 'Orders on time', format: (value) => `${value.toFixed(1)}%` },
  { metric: 'waitTicks', label: 'Robot waiting', format: (value) => `${(value / 10).toFixed(0)} s` },
  { metric: 'planningAverageMs', label: 'Average replan time', format: (value) => `${value.toFixed(1)} ms` },
];

const RATE_LABELS = {
  received: 'Received',
  stowReady: 'Ready to store',
  stored: 'Stored',
  picked: 'Picked',
  shipped: 'Shipped',
};

export const OperationsConsole = memo(function OperationsConsole({
  status,
  controlSummary,
  analyticsSummary,
  warehouse,
  primaryRacks,
  bufferRacks,
  workers = [],
  onApplyScenario,
  onSetPolicy,
  onRunComparison,
  onEnterReplay,
  onExitReplay,
  onSetReplayIndex,
  onToggleReplayPlayback,
  onStartPrerun,
}) {
  const scenarioCatalog = status.scenarioCatalog ?? { scenarios: [], policies: [], defaultScenarioId: 'normal_day', defaultPolicyId: 'balanced' };
  const [selectedScenarioId, setSelectedScenarioId] = useState(status.scenarioId ?? scenarioCatalog.defaultScenarioId);
  const [selectedPolicyId, setSelectedPolicyId] = useState(status.policyId ?? scenarioCatalog.defaultPolicyId);
  const [seed, setSeed] = useState(String(status.seed ?? 1337));
  const [fleetSize, setFleetSize] = useState(status.fleetSize ?? 12);
  const [prerunMinutes, setPrerunMinutes] = useState('5');
  const [comparisonBaselinePolicyId, setComparisonBaselinePolicyId] = useState('balanced');
  const [comparisonCandidatePolicyId, setComparisonCandidatePolicyId] = useState('throughput');

  useEffect(() => {
    setSelectedScenarioId(status.scenarioId ?? scenarioCatalog.defaultScenarioId);
  }, [status.scenarioId, scenarioCatalog.defaultScenarioId]);

  useEffect(() => {
    setSelectedPolicyId(status.policyId ?? scenarioCatalog.defaultPolicyId);
  }, [status.policyId, scenarioCatalog.defaultPolicyId]);

  useEffect(() => {
    setFleetSize(status.fleetSize);
  }, [status.fleetSize]);

  const fleetRange = scenarioCatalog.fleetSize ?? { min: 4, max: 24, default: 12 };
  const dockUtilizationEntries = Object.entries(analyticsSummary?.dockUtilization ?? {});
  const workflowRates = Object.entries(RATE_LABELS)
    .map(([stage, label]) => [label, Number(analyticsSummary?.workflowThroughputPerHour?.[stage] ?? 0)]);
  const replayMax = Math.max(0, (status.replayLength ?? 0) - 1);
  const comparison = status.comparison;
  const policies = scenarioCatalog.policies ?? [];
  const policyLabel = (policyId) => policies.find((policy) => policy.id === policyId)?.label ?? policyId;
  const selectedScenario = (scenarioCatalog.scenarios ?? []).find((scenario) => scenario.id === selectedScenarioId);
  const selectedPolicy = policies.find((policy) => policy.id === selectedPolicyId);

  return (
    <section className="panel operations-console">
      <div className="panel-header">
        <h2>Operations console</h2>
        <span className="panel-caption">
          Scenarios, replay and policy comparison
        </span>
      </div>

      <div className="operations-grid">
        <section className="ops-card">
          <div className="section-title-row">
            <h3>Scenario</h3>
            <span>{controlSummary?.currentScenarioLabel ?? 'Normal day'}</span>
          </div>
          <label className="ops-field">
            <span>Preset</span>
            <select value={selectedScenarioId} onChange={(event) => {
              const next = event.target.value;
              setSelectedScenarioId(next);
              const scenario = (scenarioCatalog.scenarios ?? []).find((entry) => entry.id === next);
              if (scenario) {
                setSeed(String(scenario.defaultSeed));
              }
            }}>
              {(scenarioCatalog.scenarios ?? []).map((scenario) => (
                <option key={scenario.id} value={scenario.id}>{scenario.label}</option>
              ))}
            </select>
          </label>
          <p className="small-note">{selectedScenario?.description}</p>
          <label className="ops-field">
            <span>Seed (the same seed repeats the same run)</span>
            <input value={seed} onChange={(event) => setSeed(event.target.value)} inputMode="numeric" />
          </label>
          <label className="ops-field">
            <span>Robots: <strong>{fleetSize}</strong>{fleetSize === status.fleetSize ? '' : ` (now ${status.fleetSize})`}</span>
            <input
              type="range"
              min={fleetRange.min}
              max={fleetRange.max}
              step="1"
              value={fleetSize}
              onChange={(event) => setFleetSize(Number(event.target.value))}
            />
          </label>
          <p className="small-note">Orders stay the same whatever the fleet size, and are sized for {fleetRange.default} robots.</p>
          <div className="ops-actions">
            <button
              className="secondary-button"
              type="button"
              onClick={() => {
                void onApplyScenario({ scenarioId: selectedScenarioId, seed, fleetSize });
              }}
            >
              Restart with these settings
            </button>
          </div>
          <label className="ops-field">
            <span>Control policy (changes the running simulation)</span>
            <select
              value={selectedPolicyId}
              onChange={(event) => {
                const next = event.target.value;
                setSelectedPolicyId(next);
                void onSetPolicy(next);
              }}
            >
              {(scenarioCatalog.policies ?? []).map((policy) => (
                <option key={policy.id} value={policy.id}>{policy.label}</option>
              ))}
            </select>
          </label>
          <p className="small-note">{selectedPolicy?.description}</p>
        </section>

        <section className="ops-card">
          <div className="section-title-row">
            <h3>Replay</h3>
            <span>{status.prerunMode ? 'Pre-run playback' : status.replayActive ? 'Historical view' : 'Live view'}</span>
          </div>
          <label className="ops-field">
            <span>Timeline</span>
            <input
              type="range"
              min="0"
              max={String(replayMax)}
              value={String(Math.max(0, status.replayIndex ?? replayMax))}
              disabled={!status.replayActive || replayMax <= 0}
              onChange={(event) => onSetReplayIndex(Number(event.target.value))}
            />
          </label>
          <p className="small-note">
            {status.replayActive
              ? `Frame ${Math.max(0, status.replayIndex ?? 0) + 1} of ${status.replayLength ?? 0}`
              : 'Rewinds about the last 25 seconds of the live run.'}
          </p>
          <div className="ops-actions">
            <button className="secondary-button" type="button" onClick={() => (status.replayActive ? onExitReplay() : onEnterReplay())} disabled={status.prerunLoading}>
              {status.replayActive ? 'Return to live' : 'Open replay'}
            </button>
            <button className="secondary-button" type="button" onClick={onToggleReplayPlayback} disabled={!status.replayActive || replayMax <= 0}>
              {status.replayPlaying ? 'Pause' : 'Play'}
            </button>
          </div>
          <label className="ops-field ops-field-inline">
            <span>Pre-run, simulated minutes</span>
            <input
              type="number"
              min="1"
              max="30"
              step="1"
              value={prerunMinutes}
              onChange={(e) => setPrerunMinutes(e.target.value)}
              disabled={status.prerunLoading}
            />
            <button
              className="secondary-button"
              type="button"
              disabled={status.prerunLoading || status.connection !== 'online'}
              onClick={() => onStartPrerun({ minutes: Math.max(1, Math.min(30, Number(prerunMinutes) || 5)) })}
            >
              {status.prerunLoading ? 'Simulating…' : 'Run'}
            </button>
          </label>
          <p className="small-note">
            {status.prerunMode
              ? 'The map, summary, trucks and racks follow the timeline. The other panels show the run before it.'
              : 'Restarts the scenario, simulates it as fast as possible, then opens it here to scrub. The live run stays paused at the end.'}
          </p>
        </section>

        <section className="ops-card">
          <div className="section-title-row">
            <h3>Policy compare</h3>
            <span>{status.comparisonInFlight ? 'Running' : 'Ready'}</span>
          </div>
          <label className="ops-field">
            <span>Baseline</span>
            <select value={comparisonBaselinePolicyId} onChange={(event) => setComparisonBaselinePolicyId(event.target.value)}>
              {(scenarioCatalog.policies ?? []).map((policy) => (
                <option key={policy.id} value={policy.id}>{policy.label}</option>
              ))}
            </select>
          </label>
          <label className="ops-field">
            <span>Candidate</span>
            <select value={comparisonCandidatePolicyId} onChange={(event) => setComparisonCandidatePolicyId(event.target.value)}>
              {(scenarioCatalog.policies ?? []).map((policy) => (
                <option key={policy.id} value={policy.id}>{policy.label}</option>
              ))}
            </select>
          </label>
          <div className="ops-actions">
            <button
              className="secondary-button"
              type="button"
              disabled={status.comparisonInFlight || comparisonBaselinePolicyId === comparisonCandidatePolicyId}
              onClick={() => {
                void onRunComparison({
                  scenarioId: selectedScenarioId,
                  seed,
                  fleetSize,
                  baselinePolicyId: comparisonBaselinePolicyId,
                  candidatePolicyId: comparisonCandidatePolicyId,
                });
              }}
            >
              {status.comparisonInFlight ? 'Simulating both…' : 'Compare policies'}
            </button>
          </div>
          {comparison ? (
            <div className="policy-ab-split">
              <table className="compare-table">
                <thead>
                  <tr>
                    <th scope="col">After 2 minutes</th>
                    <th scope="col">{policyLabel(comparison.baselinePolicyId)}</th>
                    <th scope="col">{policyLabel(comparison.candidatePolicyId)}</th>
                  </tr>
                </thead>
                <tbody>
                  {COMPARE_ROWS.map(({ metric, label, format }) => {
                    const row = comparison.deltas.find((entry) => entry.metric === metric);
                    return row ? (
                      <tr key={metric}>
                        <th scope="row">{label}</th>
                        <td>{format(row.baseline)}</td>
                        <td>{format(row.candidate)}</td>
                      </tr>
                    ) : null;
                  })}
                </tbody>
              </table>
              <PolicyCompareCanvases
                baselineLabel={policyLabel(comparison.baselinePolicyId)}
                candidateLabel={policyLabel(comparison.candidatePolicyId)}
                comparison={comparison}
                warehouse={warehouse}
                primaryRacks={primaryRacks}
                bufferRacks={bufferRacks}
              />
              <p className="small-note">Same scenario, seed and {comparison.fleetSize} robots for both. The maps show where the robots ended up. One seed is one sample, so try a few before you pick a policy.</p>
            </div>
          ) : (
            <p className="small-note">Runs the chosen scenario, seed and number of robots for two simulated minutes under each policy. It takes about 15 seconds and doesn't touch the live run.</p>
          )}
        </section>
      </div>

      <div className="operations-grid operations-grid-secondary">
        <section className="ops-card">
          <div className="section-title-row">
            <h3>Dock use</h3>
            <span>Share of time with a truck or wave</span>
          </div>
          <div className="ops-metric-stack">
            {dockUtilizationEntries.map(([dockId, utilization]) => (
              <p key={dockId}>{dockId}: {formatPercent(utilization)}</p>
            ))}
          </div>
        </section>

        <section className="ops-card">
          <div className="section-title-row">
            <h3>Dock workers</h3>
            <span>Share of time busy</span>
          </div>
          <div className="ops-metric-stack">
            {workers.map((worker) => (
              <p key={worker.id}>
                {worker.name} ({worker.stationType}): {formatPercent(worker.utilization)}, {worker.state.replaceAll('_', ' ')}
              </p>
            ))}
          </div>
        </section>

        <section className="ops-card">
          <div className="section-title-row">
            <h3>Workflow rates</h3>
            <span>Packages per simulated hour</span>
          </div>
          <div className="ops-metric-stack">
            {workflowRates.map(([label, rate]) => (
              <p key={label}>{label}: {rate.toFixed(0)}</p>
            ))}
          </div>
        </section>
      </div>
    </section>
  );
});
