import { memo, useEffect, useMemo, useState } from 'react';
import { PolicyCompareCanvases } from './PolicyCompareCanvases.jsx';

function formatPercent(value) {
  return `${Number(value ?? 0).toFixed(1)}%`;
}

function formatDelta(metric, delta) {
  const sign = delta > 0 ? '+' : '';
  const suffix = metric.toLowerCase().includes('rate') || metric.toLowerCase().includes('tickspersecond') ? '' : '';
  return `${sign}${delta.toFixed(2)}${suffix}`;
}

function metricValue(report, path, fallback = 0) {
  return path.reduce((value, key) => (value == null ? value : value[key]), report) ?? fallback;
}

export const OperationsConsole = memo(function OperationsConsole({
  status,
  controlSummary,
  analyticsSummary,
  warehouse,
  primaryRacks,
  bufferRacks,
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
  const [prerunMinutes, setPrerunMinutes] = useState('5');
  const [comparisonBaselinePolicyId, setComparisonBaselinePolicyId] = useState(status.policyId ?? scenarioCatalog.defaultPolicyId);
  const [comparisonCandidatePolicyId, setComparisonCandidatePolicyId] = useState(
    (scenarioCatalog.policies.find((policy) => policy.id !== (status.policyId ?? scenarioCatalog.defaultPolicyId))?.id)
      ?? status.policyId
      ?? scenarioCatalog.defaultPolicyId,
  );

  useEffect(() => {
    setSelectedScenarioId(status.scenarioId ?? scenarioCatalog.defaultScenarioId);
    setSelectedPolicyId(status.policyId ?? scenarioCatalog.defaultPolicyId);
    setComparisonBaselinePolicyId(status.policyId ?? scenarioCatalog.defaultPolicyId);
  }, [status.scenarioId, status.policyId, scenarioCatalog.defaultScenarioId, scenarioCatalog.defaultPolicyId]);

  const dockUtilizationEntries = Object.entries(analyticsSummary?.dockUtilization ?? {});
  const stationPerformance = [...(analyticsSummary?.stationPerformance ?? [])]
    .sort((left, right) => right.utilizationPercent - left.utilizationPercent)
    .slice(0, 4);
  const workflowRates = Object.entries(analyticsSummary?.workflowThroughputPerHour ?? {})
    .sort(([, left], [, right]) => Number(right) - Number(left))
    .slice(0, 5);
  const decisionLog = (controlSummary?.decisionLog ?? []).slice(0, 12);
  const replayMax = Math.max(0, (status.replayLength ?? 0) - 1);
  const comparison = status.comparison;
  const comparisonDeltas = comparison?.deltas ?? [];
  const comparisonSummary = useMemo(() => {
    if (!comparison) {
      return null;
    }
    return {
      baselineTicksPerSecond: comparison.baselineReport?.simulation?.ticksPerSecond ?? 0,
      candidateTicksPerSecond: comparison.candidateReport?.simulation?.ticksPerSecond ?? 0,
      baselinePlanningMs: comparison.baselineReport?.planning?.averageMs ?? 0,
      candidatePlanningMs: comparison.candidateReport?.planning?.averageMs ?? 0,
    };
  }, [comparison]);

  return (
    <section className="panel operations-console">
      <div className="panel-header">
        <h2>Operations Console</h2>
        <span className="panel-caption">
          Scenario presets, replay, live analytics, and policy comparison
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
            <select value={selectedScenarioId} onChange={(event) => setSelectedScenarioId(event.target.value)}>
              {(scenarioCatalog.scenarios ?? []).map((scenario) => (
                <option key={scenario.id} value={scenario.id}>{scenario.label}</option>
              ))}
            </select>
          </label>
          <label className="ops-field">
            <span>Seed</span>
            <input value={seed} onChange={(event) => setSeed(event.target.value)} inputMode="numeric" />
          </label>
          <label className="ops-field">
            <span>Live policy</span>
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
          <div className="ops-actions">
            <button
              className="secondary-button"
              type="button"
              onClick={() => {
                void onApplyScenario({ scenarioId: selectedScenarioId, seed });
              }}
            >
              Apply Scenario
            </button>
          </div>
          <p className="small-note">
            Policy: {controlSummary?.currentPolicyLabel ?? 'Balanced'}
          </p>
        </section>

        <section className="ops-card">
          <div className="section-title-row">
            <h3>Replay</h3>
            <span>{status.prerunMode ? 'Pre-run playback' : status.replayActive ? 'Historical view' : 'Live view'}</span>
          </div>
          <div className="ops-field" style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <span style={{ flexShrink: 0 }}>Pre-run</span>
            <input
              type="number"
              min="1"
              max="30"
              step="1"
              value={prerunMinutes}
              onChange={(e) => setPrerunMinutes(e.target.value)}
              disabled={status.prerunLoading}
              style={{ width: '52px' }}
            />
            <span style={{ flexShrink: 0, fontSize: '0.8em', color: 'var(--color-muted, #888)' }}>min</span>
            <button
              className="secondary-button"
              type="button"
              disabled={status.prerunLoading || status.connection !== 'online'}
              onClick={() => onStartPrerun({ minutes: Math.max(1, Math.min(30, Number(prerunMinutes) || 5)) })}
              style={{ marginLeft: 'auto' }}
            >
              {status.prerunLoading ? 'Simulating…' : 'Run'}
            </button>
          </div>
          <div className="ops-actions">
            <button className="secondary-button" type="button" onClick={() => (status.replayActive ? onExitReplay() : onEnterReplay())} disabled={status.prerunLoading}>
              {status.replayActive ? 'Return Live' : 'Open Replay'}
            </button>
            <button className="secondary-button" type="button" onClick={onToggleReplayPlayback} disabled={!status.replayActive || replayMax <= 0}>
              {status.replayPlaying ? 'Pause' : 'Play'}
            </button>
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
            {status.prerunMode
              ? `Pre-run: ${status.replayLength ?? 0} frames | Index: ${Math.max(0, status.replayIndex ?? 0)}`
              : `Frames captured: ${status.replayLength ?? 0} | Index: ${Math.max(0, status.replayIndex ?? 0)}`
            }
          </p>
        </section>

        <section className="ops-card">
          <div className="section-title-row">
            <h3>Policy Compare</h3>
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
              disabled={status.comparisonInFlight}
              onClick={() => {
                void onRunComparison({
                  scenarioId: selectedScenarioId,
                  seed,
                  baselinePolicyId: comparisonBaselinePolicyId,
                  candidatePolicyId: comparisonCandidatePolicyId,
                });
              }}
            >
              Compare Policies
            </button>
          </div>
          {comparison ? (
            <div className="policy-ab-split">
              <div className="policy-ab-column">
                <h4>{comparison.baselinePolicyId}</h4>
                <p>Ticks/s: {comparisonSummary.baselineTicksPerSecond.toFixed(1)}</p>
                <p>Plan avg: {comparisonSummary.baselinePlanningMs.toFixed(2)} ms</p>
                <p>Outbound: {metricValue(comparison.baselineReport, ['summary', 'outboundCompleted'])}</p>
                <p>On-time: {formatPercent(metricValue(comparison.baselineReport, ['summary', 'onTimeCompletionRate']))}</p>
              </div>
              <div className="policy-ab-column">
                <h4>{comparison.candidatePolicyId}</h4>
                <p>Ticks/s: {comparisonSummary.candidateTicksPerSecond.toFixed(1)}</p>
                <p>Plan avg: {comparisonSummary.candidatePlanningMs.toFixed(2)} ms</p>
                <p>Outbound: {metricValue(comparison.candidateReport, ['summary', 'outboundCompleted'])}</p>
                <p>On-time: {formatPercent(metricValue(comparison.candidateReport, ['summary', 'onTimeCompletionRate']))}</p>
              </div>
              <div className="policy-ab-deltas">
                {comparisonDeltas.slice(0, 4).map((delta) => (
                  <p key={delta.metric}>{delta.metric}: {formatDelta(delta.metric, delta.delta)}</p>
                ))}
              </div>
              <PolicyCompareCanvases
                comparison={comparison}
                warehouse={warehouse}
                primaryRacks={primaryRacks}
                bufferRacks={bufferRacks}
              />
              <p className="small-note">Static last-frames from GET /compare (not dual live). Pre-run still uses Replay.</p>
            </div>
          ) : (
            <p className="small-note">Run a seeded comparison to benchmark policies on the same scenario. Two-column metrics plus static canvases — no second live sim.</p>
          )}
        </section>
      </div>

      <div className="operations-grid operations-grid-secondary">
        <section className="ops-card">
          <div className="section-title-row">
            <h3>Dock Utilization</h3>
            <span>Busy time since reset</span>
          </div>
          <div className="ops-metric-stack">
            {dockUtilizationEntries.map(([dockId, utilization]) => (
              <p key={dockId}>{dockId}: {formatPercent(utilization)}</p>
            ))}
          </div>
        </section>

        <section className="ops-card">
          <div className="section-title-row">
            <h3>Station Performance</h3>
            <span>Top utilization</span>
          </div>
          <div className="ops-metric-stack">
            {stationPerformance.map((station) => (
              <p key={station.stationId}>
                {station.label}: {formatPercent(station.utilizationPercent)} | q{station.queueDepth} | {station.laborState}
              </p>
            ))}
          </div>
        </section>

        <section className="ops-card">
          <div className="section-title-row">
            <h3>Workflow Rates</h3>
            <span>Per simulated hour</span>
          </div>
          <div className="ops-metric-stack">
            {workflowRates.map(([stage, rate]) => (
              <p key={stage}>{stage}: {Number(rate).toFixed(1)}/h</p>
            ))}
            <p>Open exceptions: {analyticsSummary?.activeExceptionEvents ?? 0}</p>
            <p>Resolved exceptions: {analyticsSummary?.resolvedExceptionEvents ?? 0}</p>
          </div>
        </section>

        <section className="ops-card ops-card-wide">
          <div className="section-title-row">
            <h3>Control decisions</h3>
            <span>Why the WCS just did that</span>
          </div>
          <div className="ops-metric-stack decision-log">
            {decisionLog.length === 0 ? (
              <p className="small-note">No controller decisions yet — run the sim a few ticks.</p>
            ) : (
              decisionLog.map((entry) => (
                <p key={entry.id} title={JSON.stringify(entry.details ?? {})}>
                  <span className="decision-kind">[{entry.kind}]</span>
                  {' '}t{entry.tick}: {entry.summary}
                </p>
              ))
            )}
          </div>
        </section>
      </div>
    </section>
  );
});
